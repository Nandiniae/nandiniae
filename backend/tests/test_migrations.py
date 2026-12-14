"""Prüft, dass die Alembic-Migrationen genau das Schema aus models.py erzeugen.

Schlägt fehl, wenn models.py geändert wurde, aber `alembic revision --autogenerate` vergessen wurde.
"""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.database import Base

BACKEND = Path(__file__).resolve().parent.parent


def _alembic(tmp_path, monkeypatch) -> tuple[Config, str]:
    url = f"sqlite:///{tmp_path}/migrations.db"
    monkeypatch.setenv("DATABASE_URL", url)  # env.py liest die URL aus der Umgebung
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    return config, url


def test_migrations_match_models(tmp_path, monkeypatch):
    config, url = _alembic(tmp_path, monkeypatch)
    command.upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()

    assert diff == []


def test_migrations_downgrade_to_base(tmp_path, monkeypatch):
    config, url = _alembic(tmp_path, monkeypatch)
    command.upgrade(config, "head")
    command.downgrade(config, "base")

    engine = create_engine(url)
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    engine.dispose()
