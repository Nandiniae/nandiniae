"""Tests für Hosts, Icons und PATCH /guest/me."""

import base64
from dataclasses import dataclass

import pytest

from app.models import DietaryPrefs, Event, Guest, Invitation, Reply
from tests.conftest import in_days

API = "/api/event"

# kleinstmögliche gültige Dateien (nur die Signatur zählt)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8L" + b"\x00" * 8


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@dataclass
class HostedParty:
    event: Event
    other_event: Event
    hanna: Guest  # Host von event
    anna: Guest
    ben: Guest
    hanna_inv: Invitation
    anna_inv: Invitation
    other_inv: Invitation


@pytest.fixture
def hosted(make_event, make_guest, invite) -> HostedParty:
    event = make_event("Party")
    other = make_event("Andere")
    hanna, anna, ben = make_guest("Hanna"), make_guest("Anna"), make_guest("Ben")
    hanna_inv = invite(hanna, event, is_host=True, reply=Reply.ACCEPTED)
    anna_inv = invite(anna, event, free_text="Anna privat", dietary_prefs=DietaryPrefs.VEGAN)
    other_inv = invite(anna, other)
    invite(hanna, other)  # in other nur normaler Gast
    return HostedParty(event, other, hanna, anna, ben, hanna_inv, anna_inv, other_inv)


# ---------- Hosts ----------


def test_host_gets_full_view(login_guest, hosted):
    body = login_guest("hanna").get(f"{API}/{hosted.event.event_id}").json()
    assert body["view"] == "full"
    assert "Anna privat" in str(body)
    assert {inv["guest"]["name"]: inv["is_host"] for inv in body["invitations"]} == {
        "Hanna": True,
        "Anna": False,
    }


def test_host_is_normal_guest_in_other_events(login_guest, hosted):
    body = login_guest("hanna").get(f"{API}/{hosted.other_event.event_id}").json()
    assert body["view"] == "guest"


def test_guests_see_who_hosts(login_guest, hosted):
    [event, _] = login_guest("anna").get(f"{API}/mine").json()
    assert {inv["guest"]["name"]: inv["is_host"] for inv in event["invitations"]} == {
        "Hanna": True,
        "Anna": False,
    }


def test_host_updates_event(login_guest, hosted, db):
    resp = login_guest("hanna").patch(f"{API}/{hosted.event.event_id}", json={"name": "Neu"})
    assert resp.status_code == 200
    db.expire_all()
    assert db.get(Event, hosted.event.event_id).name == "Neu"


def test_host_cannot_update_other_event(login_guest, hosted):
    resp = login_guest("hanna").patch(f"{API}/{hosted.other_event.event_id}", json={"name": "Neu"})
    assert resp.status_code == 403


def test_host_invites_existing_and_new_guests(login_guest, hosted, client):
    resp = login_guest("hanna").post(
        f"{API}/{hosted.event.event_id}/invitations",
        json=[
            {"guest": hosted.ben.guest_id},
            {"guest": {"name": "Cem", "passphrase": "cems-passphrase-1", "icon": b64(PNG)}},
        ],
    )
    assert resp.status_code == 200
    names = {inv["guest"]["name"]: inv for inv in resp.json()}
    assert set(names) == {"Ben", "Cem"}
    assert names["Cem"]["guest"]["icon_version"] is not None
    assert client.post("/api/auth/login/user", json={"passphrase": "cems-passphrase-1"}).status_code == 200


def test_only_admin_chooses_hosts_when_inviting(login_guest, admin, hosted):
    path = f"{API}/{hosted.event.event_id}/invitations"
    body = [{"guest": hosted.ben.guest_id, "is_host": True}]
    assert login_guest("hanna").post(path, json=body).status_code == 403
    resp = admin.post(path, json=body)
    assert resp.status_code == 200
    assert resp.json()[0]["is_host"] is True


def test_host_edits_guest_invitation_even_after_start(login_guest, make_event, hosted, invite, db):
    hanna = login_guest("hanna")
    resp = hanna.patch(f"{API}/invitation/{hosted.anna_inv.invitation_id}", json={"reply": Reply.MAYBE})
    assert resp.status_code == 200

    hosted.event.starts_at = in_days(-1)
    db.commit()
    resp = hanna.patch(f"{API}/invitation/{hosted.anna_inv.invitation_id}", json={"reply": Reply.DECLINED})
    assert resp.status_code == 200


def test_host_cannot_edit_invitations_of_other_event(login_guest, hosted):
    resp = login_guest("hanna").patch(f"{API}/invitation/{hosted.other_inv.invitation_id}", json={"reply": 1})
    assert resp.status_code == 404


def test_only_admin_changes_is_host(login_guest, admin, hosted, db):
    path = f"{API}/invitation/{hosted.anna_inv.invitation_id}"
    assert login_guest("hanna").patch(path, json={"is_host": True}).status_code == 403
    assert login_guest("anna").patch(path, json={"is_host": True}).status_code == 403
    assert admin.patch(path, json={"is_host": True}).json()["is_host"] is True
    assert admin.patch(path, json={"is_host": None}).status_code == 422


def test_host_removes_guests_but_not_hosts(login_guest, admin, hosted, invite, make_guest):
    hanna = login_guest("hanna")
    co_host = invite(make_guest("Co"), hosted.event, is_host=True)
    assert hanna.delete(f"{API}/invitation/{co_host.invitation_id}").status_code == 403
    assert hanna.delete(f"{API}/invitation/{hosted.anna_inv.invitation_id}").status_code == 204
    assert admin.delete(f"{API}/invitation/{co_host.invitation_id}").status_code == 204


def test_guest_list_for_hosts_only(login_guest, hosted):
    assert login_guest("hanna").get(f"{API}/guest/list").status_code == 200
    assert login_guest("anna").get(f"{API}/guest/list").status_code == 403


def test_host_cannot_delete_event(login_guest, hosted):
    assert login_guest("hanna").delete(f"{API}/{hosted.event.event_id}").status_code == 401


# ---------- PATCH /guest/me ----------


def test_guest_renames_self(login_guest, hosted, db):
    resp = login_guest("anna").patch(f"{API}/guest/me", json={"name": "  Anna B. "})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Anna B."
    db.expire_all()
    assert db.get(Guest, hosted.anna.guest_id).name == "Anna B."


def test_guest_sets_and_removes_own_icon(login_guest, hosted):
    anna = login_guest("anna")
    version = anna.patch(f"{API}/guest/me", json={"icon": b64(PNG)}).json()["icon_version"]
    assert version is not None

    icon = anna.get(f"{API}/guest/{hosted.anna.guest_id}/icon")
    assert icon.status_code == 200
    assert icon.content == PNG
    assert icon.headers["content-type"] == "image/png"

    assert anna.patch(f"{API}/guest/me", json={"icon": None}).json()["icon_version"] is None
    assert anna.get(f"{API}/guest/{hosted.anna.guest_id}/icon").status_code == 404


def test_guest_me_empty_body_changes_nothing(login_guest, hosted):
    assert login_guest("anna").patch(f"{API}/guest/me", json={}).json()["name"] == "Anna"


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"name": "   "},
        {"icon": "kein base64!"},
        {"icon": b64(b"GIF-nicht-wirklich")},
        {"icon": b64(PNG + b"\x00" * 256 * 1024)},
    ],
)
def test_guest_me_validation(login_guest, hosted, body):
    assert login_guest("anna").patch(f"{API}/guest/me", json=body).status_code == 422


def test_guest_me_accepts_data_url(login_guest, hosted):
    resp = login_guest("anna").patch(f"{API}/guest/me", json={"icon": "data:image/webp;base64," + b64(WEBP)})
    assert resp.status_code == 200


def test_guest_me_not_for_admin_or_anonymous(admin, client):
    assert admin.patch(f"{API}/guest/me", json={"name": "X"}).status_code == 403
    assert client.patch(f"{API}/guest/me", json={"name": "X"}).status_code == 401


# ---------- Icons ----------


def test_event_icon_lifecycle(admin, login_guest, hosted):
    path = f"{API}/{hosted.event.event_id}"
    assert admin.patch(path, json={"icon": b64(WEBP)}).json()["icon_version"] is not None

    anna = login_guest("anna")
    icon = anna.get(f"{path}/icon")
    assert icon.content == WEBP
    assert icon.headers["content-type"] == "image/webp"

    assert login_guest("ben").get(f"{path}/icon").status_code == 404  # nicht eingeladen
    assert admin.patch(path, json={"icon": None}).json()["icon_version"] is None
    assert anna.get(f"{path}/icon").status_code == 404


def test_create_event_with_icon(admin):
    body = admin.post(API, json={"name": "X", "starts_at": "2030-01-01T00:00:00Z", "icon": b64(PNG)}).json()
    assert body["icon_version"] is not None
    assert admin.get(f"{API}/{body['event_id']}/icon").content == PNG


def test_icons_need_login(client, hosted):
    assert client.get(f"{API}/guest/{hosted.anna.guest_id}/icon").status_code == 401
    assert client.get(f"{API}/{hosted.event.event_id}/icon").status_code == 401


def test_admin_sets_guest_icon(admin, hosted):
    resp = admin.patch(f"{API}/guest/{hosted.ben.guest_id}", json={"icon": b64(PNG)})
    assert resp.json()["icon_version"] is not None
