"""Sammelmail an den Admin, wenn Gäste ihre Zu-/Absage ändern."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import notify
from app.models import Reply, ReplyChange

API = "/api/event"


@pytest.fixture
def sent(monkeypatch) -> list:
    """Schaltet die Benachrichtigung ein und fängt Mails ab, statt sie zu verschicken."""
    monkeypatch.setattr(notify, "NOTIFY_EMAIL", "admin@example.com")
    monkeypatch.setattr(notify, "SMTP_HOST", "smtp.example.com")
    messages = []
    monkeypatch.setattr(notify, "send_message", messages.append)
    return messages


@pytest.fixture
def setup(make_event, make_guest, invite, login_guest):
    event = make_event("Party")
    anna, ben = make_guest("Anna"), make_guest("Ben")
    anna_inv = invite(anna, event, reply=Reply.ACCEPTED)
    ben_inv = invite(ben, event)
    return {
        "anna": login_guest("anna"),
        "ben": login_guest("ben"),
        "anna_inv": anna_inv.invitation_id,
        "ben_inv": ben_inv.invitation_id,
    }


def later(minutes: float) -> datetime:
    return datetime.now(UTC) + timedelta(minutes=minutes)


def pending(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(ReplyChange))


def set_reply(client, invitation_id, reply):
    resp = client.patch(f"{API}/invitation/{invitation_id}", json={"reply": reply})
    assert resp.status_code == 200, resp.text


def test_batches_changes_after_delay(sent, setup, db):
    set_reply(setup["anna"], setup["anna_inv"], Reply.DECLINED)
    set_reply(setup["ben"], setup["ben_inv"], Reply.MAYBE)
    assert pending(db) == 2

    assert notify.flush_due(later(14)) is False
    assert sent == []

    assert notify.flush_due(later(16)) is True
    assert len(sent) == 1
    body = sent[0].get_content()
    assert sent[0]["Subject"] == "nandiniae: 2 geänderte Rückmeldungen"
    assert sent[0]["To"] == "admin@example.com"
    assert "Party" in body
    assert "Anna: Zusage → Absage" in body
    assert "Ben: keine Antwort → Vielleicht" in body
    assert pending(db) == 0

    # nichts mehr offen: keine zweite Mail
    assert notify.flush_due(later(60)) is False
    assert len(sent) == 1


def test_multiple_changes_collapse(sent, setup, db):
    for reply in (Reply.MAYBE, Reply.DECLINED):
        set_reply(setup["anna"], setup["anna_inv"], reply)
    notify.flush_due(later(16))
    assert "Anna: Zusage → Absage" in sent[0].get_content()


def test_net_zero_change_sends_nothing(sent, setup, db):
    set_reply(setup["anna"], setup["anna_inv"], Reply.DECLINED)
    set_reply(setup["anna"], setup["anna_inv"], Reply.ACCEPTED)
    assert notify.flush_due(later(16)) is False
    assert sent == []
    assert pending(db) == 0


def test_only_reply_changes_by_guest_count(sent, setup, admin, db):
    # gleiche Antwort, anderes Feld und Änderungen durch den Admin lösen nichts aus
    set_reply(setup["anna"], setup["anna_inv"], Reply.ACCEPTED)
    resp = setup["anna"].patch(f"{API}/invitation/{setup['anna_inv']}", json={"free_text": "hi"})
    assert resp.status_code == 200
    set_reply(admin, setup["ben_inv"], Reply.ACCEPTED)
    assert pending(db) == 0


def test_failed_send_keeps_changes(sent, setup, db, monkeypatch):
    set_reply(setup["anna"], setup["anna_inv"], Reply.DECLINED)

    def broken(_):
        raise OSError("smtp down")

    monkeypatch.setattr(notify, "send_message", broken)
    with pytest.raises(OSError):
        notify.flush_due(later(16))
    assert pending(db) == 1


def test_disabled_records_nothing(setup, db):
    set_reply(setup["anna"], setup["anna_inv"], Reply.DECLINED)
    assert pending(db) == 0


def test_deleted_invitation_drops_changes(sent, setup, admin, db):
    set_reply(setup["anna"], setup["anna_inv"], Reply.DECLINED)
    assert admin.delete(f"{API}/invitation/{setup['anna_inv']}").status_code == 204
    assert pending(db) == 0
