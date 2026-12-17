"""Bringt die Datenbank beim Container-Start auf den neuesten Alembic-Stand.

Steht eine Migration an und existiert die Datenbank schon, wird vorher eine Kopie nach
<db-ordner>/backups/ geschrieben (die letzten BACKUP_KEEP Stück bleiben liegen).
"""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parent
BACKUP_KEEP = int(os.environ.get("BACKUP_KEEP", "10"))


def main() -> None:
    url = os.environ["DATABASE_URL"]
    config = Config(str(BACKEND / "alembic.ini"))
    head = ScriptDirectory.from_config(config).get_current_head()

    db_path = Path(make_url(url).database or "")
    if db_path.is_file():
        engine = create_engine(url)
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        engine.dispose()
        if current == head:
            print(f"Datenbank ist aktuell ({head})")
            return
        backup(db_path, current)

    print(f"Migriere Datenbank auf {head}")
    command.upgrade(config, "head")


def backup(db_path: Path, revision: str | None) -> None:
    backup_dir = db_path.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{db_path.stem}-{stamp}-{revision or 'none'}.db"
    # sqlite3-Backup-API: konsistente Kopie, auch mit WAL-Dateien
    with closing(sqlite3.connect(db_path)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    print(f"Backup vor Migration: {target}")

    backups = sorted(backup_dir.glob(f"{db_path.stem}-*.db"))
    for old in backups[:-BACKUP_KEEP]:
        old.unlink()


if __name__ == "__main__":
    main()
