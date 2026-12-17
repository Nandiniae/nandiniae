"""Mail an den Admin, wenn Gäste ihre Zu-/Absage ändern.

Jede Änderung landet sofort als ReplyChange in der Datenbank (überlebt also Neustarts).
Ein Hintergrund-Task schaut jede Minute nach: Ist die älteste offene Änderung mindestens
NOTIFY_BATCH_MINUTES alt, gehen alle offenen Änderungen zusammen in einer Mail raus.

Ohne NOTIFY_EMAIL und SMTP_HOST ist das Ganze abgeschaltet und es wird nichts gespeichert.
"""

import asyncio
import logging
import os
import smtplib
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.database import SessionLocal
from app.models import Invitation, Reply, ReplyChange

log = logging.getLogger(__name__)

NOTIFY_EMAIL = os.environ.get("NOTIFY_EMAIL", "").strip()
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT") or 587)
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM") or SMTP_USER or NOTIFY_EMAIL
BATCH_DELAY = timedelta(minutes=float(os.environ.get("NOTIFY_BATCH_MINUTES") or 15))
CHECK_INTERVAL_SECONDS = 60

REPLY_LABELS = {
    None: "keine Antwort",
    Reply.ACCEPTED: "Zusage",
    Reply.MAYBE: "Vielleicht",
    Reply.DECLINED: "Absage",
}


def enabled() -> bool:
    return bool(NOTIFY_EMAIL and SMTP_HOST)


def record_reply_change(session: Session, invitation: Invitation, old_reply: int | None) -> None:
    """Merkt sich eine geänderte Zu-/Absage für die nächste Sammelmail (commit macht der Aufrufer)."""
    if not enabled() or old_reply == invitation.reply:
        return
    session.add(
        ReplyChange(
            invitation_id=invitation.invitation_id,
            old_reply=old_reply,
            new_reply=invitation.reply,
            changed_at=datetime.now(UTC),
        )
    )


def _label(reply: int | None) -> str:
    return REPLY_LABELS[None if reply is None else Reply(reply)]


def build_message(changes: list[ReplyChange]) -> EmailMessage | None:
    """Fasst mehrere Änderungen derselben Einladung zu "vorher → zuletzt" zusammen.

    None, wenn sich unterm Strich nichts geändert hat (z. B. Zusage → Absage → Zusage).
    """
    per_invitation: dict[int, list[ReplyChange]] = defaultdict(list)
    for change in sorted(changes, key=lambda c: (c.changed_at, c.reply_change_id)):
        per_invitation[change.invitation_id].append(change)

    per_event: dict[tuple, list[str]] = defaultdict(list)
    for history in per_invitation.values():
        old, new = history[0].old_reply, history[-1].new_reply
        if old == new:
            continue
        invitation = history[0].invitation
        event = invitation.event
        per_event[(event.starts_at, event.event_id, event.name)].append(
            f"  • {invitation.guest.name}: {_label(old)} → {_label(new)}"
        )
    if not per_event:
        return None

    count = sum(len(lines) for lines in per_event.values())
    blocks = [f"{name}\n" + "\n".join(sorted(lines)) for (_, _, name), lines in sorted(per_event.items())]

    message = EmailMessage()
    message["Subject"] = (
        "nandiniae: 1 geänderte Rückmeldung" if count == 1 else f"nandiniae: {count} geänderte Rückmeldungen"
    )
    message["From"] = SMTP_FROM
    message["To"] = NOTIFY_EMAIL
    message.set_content("\n\n".join(blocks) + "\n")
    return message


def send_message(message: EmailMessage) -> None:
    if SMTP_PORT == 465:
        smtp = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30)
    else:
        smtp = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30)
    with smtp:
        if SMTP_PORT != 465:
            smtp.starttls()
        if SMTP_USER:
            smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(message)


def flush_due(now: datetime | None = None) -> bool:
    """Schickt alle offenen Änderungen, sobald die älteste BATCH_DELAY alt ist. True, wenn verschickt."""
    now = now or datetime.now(UTC)
    with SessionLocal() as session:
        changes = session.scalars(
            select(ReplyChange).options(
                selectinload(ReplyChange.invitation).selectinload(Invitation.guest),
                selectinload(ReplyChange.invitation).selectinload(Invitation.event),
            )
        ).all()
        if not changes or min(c.changed_at for c in changes) > now - BATCH_DELAY:
            return False
        message = build_message(changes)
        if message is not None:
            send_message(message)  # wirft bei Fehlern: dann bleiben die Änderungen für den nächsten Versuch
        ids = [c.reply_change_id for c in changes]
        session.execute(delete(ReplyChange).where(ReplyChange.reply_change_id.in_(ids)))
        session.commit()
        return message is not None


async def run_forever() -> None:
    while True:
        try:
            await asyncio.to_thread(flush_due)
        except Exception:
            log.exception("Sending reply notification failed, retrying in %ss", CHECK_INTERVAL_SECONDS)
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
