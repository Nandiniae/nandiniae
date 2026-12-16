"""Tests für /api/event: Rechte, Validierung, Datenbankzustand und Fehlerantworten."""

from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.models import DietaryPrefs, Event, Guest, Invitation, Reply
from tests.conftest import in_days

API = "/api/event"


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def count(db, model) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model))


def iso(dt: datetime) -> str:
    return dt.isoformat()


@dataclass
class Party:
    event: Event
    anna: Guest
    ben: Guest
    cem: Guest
    anna_inv: Invitation
    ben_inv: Invitation


@pytest.fixture
def party(make_event, make_guest, invite) -> Party:
    """Event in 7 Tagen; Anna und Ben eingeladen, Cem nicht."""
    event = make_event("Party", location="Garten", description="Grillen")
    anna, ben, cem = make_guest("Anna"), make_guest("Ben"), make_guest("Cem")
    anna_inv = invite(
        anna, event, reply=Reply.ACCEPTED, dietary_prefs=DietaryPrefs.VEGAN, free_text="Anna privat"
    )
    ben_inv = invite(ben, event, reply=Reply.DECLINED, free_text="Ben privat")
    return Party(event, anna, ben, cem, anna_inv, ben_inv)


def new_event_body(**overrides) -> dict:
    return {"name": "Neu", "starts_at": iso(in_days(10)), **overrides}


# ====================================================================================
# Rechte: jede Admin-Route lehnt Anonyme und Gäste ab und ändert dabei nichts
# ====================================================================================

ADMIN_ROUTES = [
    ("GET", "/list", None),
    ("POST", "", {"name": "X", "starts_at": "2030-01-01T00:00:00Z"}),
    ("POST", "/guest", {"name": "X", "passphrase": "x" * 16}),
    ("PATCH", "/guest/1", {"name": "X", "passphrase": "neue-passphrase-1"}),
    ("DELETE", "/guest/1", None),
    ("DELETE", "/1", None),
]
# Admin und Hosts des Events; normale Gäste bekommen 403 (bzw. 404 bei Einladungs-IDs)
HOST_ROUTES = [
    ("POST", "/1/invitations", [{"guest": 3}], 403),
    ("GET", "/guest/list", None, 403),
    ("PATCH", "/1", {"name": "X"}, 403),
    ("DELETE", "/invitation/2", None, 404),
]
USER_ROUTES = [
    ("GET", "/mine", None),
    ("GET", "/1", None),
    ("PATCH", "/invitation/1", {"reply": 0}),
]
HOST_ROUTES_NO_STATUS = [route[:3] for route in HOST_ROUTES]


def _snapshot(db) -> tuple:
    db.expire_all()
    return (
        [(e.event_id, e.name) for e in db.scalars(select(Event))],
        [(g.guest_id, g.name, g.passphrase_hash, g.session_version) for g in db.scalars(select(Guest))],
        [(i.invitation_id, i.reply, i.free_text) for i in db.scalars(select(Invitation))],
    )


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ROUTES + HOST_ROUTES_NO_STATUS)
def test_admin_routes_reject_anonymous(client, party, db, method, path, body):
    before = _snapshot(db)
    resp = client.request(method, API + path, json=body)
    assert resp.status_code == 401
    assert _snapshot(db) == before


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ROUTES)
def test_admin_routes_reject_guests(login_guest, party, db, method, path, body):
    before = _snapshot(db)
    resp = login_guest("anna").request(method, API + path, json=body)
    assert resp.status_code == 401
    assert _snapshot(db) == before


@pytest.mark.parametrize(("method", "path", "body", "status"), HOST_ROUTES)
def test_host_routes_reject_normal_guests(login_guest, party, db, method, path, body, status):
    before = _snapshot(db)
    resp = login_guest("anna").request(method, API + path, json=body)
    assert resp.status_code == status
    assert _snapshot(db) == before


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ROUTES + HOST_ROUTES_NO_STATUS + USER_ROUTES)
def test_admin_can_reach_every_route(admin, party, method, path, body):
    assert admin.request(method, API + path, json=body).status_code in (200, 204)


@pytest.mark.parametrize(("method", "path", "body"), USER_ROUTES)
def test_user_routes_reject_anonymous(client, party, db, method, path, body):
    before = _snapshot(db)
    assert client.request(method, API + path, json=body).status_code == 401
    assert _snapshot(db) == before


# ====================================================================================
# GET /list
# ====================================================================================


def test_list_events_empty(admin):
    assert admin.get(f"{API}/list").json() == []


def test_list_events_full_view(admin, party, make_event):
    make_event("Brunch")

    events = admin.get(f"{API}/list").json()

    assert [e["name"] for e in events] == ["Party", "Brunch"]
    party_json = events[0]
    assert party_json["location"] == "Garten"
    assert party_json["description"] == "Grillen"
    by_name = {inv["guest"]["name"]: inv for inv in party_json["invitations"]}
    assert set(by_name) == {"Anna", "Ben"}
    assert by_name["Anna"] == {
        "invitation_id": party.anna_inv.invitation_id,
        "guest": {"guest_id": party.anna.guest_id, "name": "Anna", "icon_version": None},
        "reply": Reply.ACCEPTED,
        "dietary_prefs": DietaryPrefs.VEGAN,
        "free_text": "Anna privat",
        "is_host": False,
    }
    assert events[1]["invitations"] == []


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("Party", ["Party"]),
        ("%a%", ["Party", "Brunch am Sonntag"]),
        ("Brunch%", ["Brunch am Sonntag"]),
        ("party", ["Party"]),  # SQLite-LIKE ignoriert Groß/Klein bei ASCII
        ("Part", []),  # ohne % nur exakte Treffer
        ("%gibtsnicht%", []),
        ("", ["Party", "Brunch am Sonntag"]),  # leerer Filter = kein Filter
    ],
)
def test_list_events_like_filter(admin, make_event, pattern, expected):
    make_event("Party")
    make_event("Brunch am Sonntag")
    resp = admin.get(f"{API}/list", params={"like_event_name": pattern})
    assert [e["name"] for e in resp.json()] == expected


# ====================================================================================
# GET /mine
# ====================================================================================


def test_mine_lists_only_own_events_sorted_by_start(login_guest, make_guest, make_event, invite):
    anna, ben = make_guest("Anna"), make_guest("Ben")
    later = make_event("Später", starts_at=in_days(30))
    sooner = make_event("Bald", starts_at=in_days(2))
    other = make_event("Nur Ben")
    invite(anna, later)
    invite(anna, sooner)
    invite(ben, other)

    events = login_guest("anna").get(f"{API}/mine").json()

    assert [e["name"] for e in events] == ["Bald", "Später"]


def test_mine_guest_view_hides_other_guests_details(login_guest, party):
    [event] = login_guest("anna").get(f"{API}/mine").json()

    assert event["event_id"] == party.event.event_id
    assert event["replies_open"] is True
    assert event["invitation"]["free_text"] == "Anna privat"
    assert event["invitation"]["dietary_prefs"] == DietaryPrefs.VEGAN
    others = {inv["guest"]["name"]: inv for inv in event["invitations"]}
    assert others["Ben"] == {
        "guest": {"guest_id": party.ben.guest_id, "name": "Ben", "icon_version": None},
        "reply": Reply.DECLINED,
        "dietary_prefs": None,
        "is_host": False,
    }
    # Essenswünsche sehen alle Gäste
    assert others["Anna"]["dietary_prefs"] == DietaryPrefs.VEGAN
    assert "Ben privat" not in str(event)


def test_mine_without_invitations(login_guest, party):
    assert login_guest("cem").get(f"{API}/mine").json() == []


def test_mine_for_admin_is_empty(admin, party):
    assert admin.get(f"{API}/mine").json() == []


def test_mine_past_event_replies_closed(login_guest, make_guest, make_event, invite):
    invite(make_guest("Anna"), make_event("Vorbei", starts_at=in_days(-1)))
    [event] = login_guest("anna").get(f"{API}/mine").json()
    assert event["replies_open"] is False


# ====================================================================================
# POST "" (Event anlegen)
# ====================================================================================


def test_create_event_minimal(admin, db):
    resp = admin.post(API, json={"name": "Party", "starts_at": "2030-06-01T18:00:00Z"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Party"
    assert body["location"] is None
    assert body["description"] is None
    assert body["invitations"] == []
    event = db.get(Event, body["event_id"])
    assert event.name == "Party"
    assert event.starts_at == datetime(2030, 6, 1, 18, tzinfo=UTC)


def test_create_event_converts_timezone_to_utc(admin, db):
    body = admin.post(API, json={"name": "Party", "starts_at": "2030-06-01T20:00:00+02:00"}).json()

    assert parse_dt(body["starts_at"]) == datetime(2030, 6, 1, 18, tzinfo=UTC)
    assert parse_dt(body["starts_at"]).utcoffset().total_seconds() == 0
    assert db.get(Event, body["event_id"]).starts_at == datetime(2030, 6, 1, 18, tzinfo=UTC)


def test_create_event_with_all_fields_and_invitations(admin, make_guest, db, login_guest):
    existing = make_guest("Anna")

    resp = admin.post(
        API,
        json=new_event_body(
            location="Garten",
            description="Grillen",
            invitations=[
                {"guest": existing.guest_id, "reply": Reply.ACCEPTED, "dietary_prefs": DietaryPrefs.VEGAN},
                {"guest": {"name": "Ben", "passphrase": "bens-passphrase-1"}, "free_text": "bringt Kuchen"},
            ],
        ),
    )

    assert resp.status_code == 200
    body = resp.json()
    assert (body["location"], body["description"]) == ("Garten", "Grillen")
    invs = {inv["guest"]["name"]: inv for inv in body["invitations"]}
    assert invs["Anna"]["reply"] == Reply.ACCEPTED
    assert invs["Anna"]["dietary_prefs"] == DietaryPrefs.VEGAN
    assert invs["Ben"]["free_text"] == "bringt Kuchen"
    assert invs["Ben"]["reply"] is None
    assert count(db, Guest) == 2
    assert count(db, Invitation) == 2
    # der neu angelegte Gast kann sich mit seiner Passphrase einloggen
    assert login_guest("bens-passphrase-1").get(f"{API}/mine").json()[0]["name"] == "Neu"


def test_create_event_invitations_null(admin):
    assert admin.post(API, json=new_event_body(invitations=None)).json()["invitations"] == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "Party"},
        {"starts_at": "2030-06-01T18:00:00Z"},
        {"name": None, "starts_at": "2030-06-01T18:00:00Z"},
        {"name": 5, "starts_at": "2030-06-01T18:00:00Z"},
        {"name": "Party", "starts_at": None},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00"},  # ohne Zeitzone
        {"name": "Party", "starts_at": "2030-06-01"},
        {"name": "Party", "starts_at": "morgen"},
        {"name": "Party", "starts_at": "2030-13-01T18:00:00Z"},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": {"guest": 1}},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": [{}]},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": [{"guest": {"name": "B"}}]},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": [{"guest": "Ben"}]},
        {"name": "", "starts_at": "2030-06-01T18:00:00Z"},
        {"name": " ", "starts_at": "2030-06-01T18:00:00Z"},
        {
            "name": "Party",
            "starts_at": "2030-06-01T18:00:00Z",
            "invitations": [{"guest": {"name": "", "passphrase": "b"}}],
        },
        {
            "name": "Party",
            "starts_at": "2030-06-01T18:00:00Z",
            "invitations": [{"guest": {"name": "B", "passphrase": ""}}],
        },
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": [{"guest": 1, "reply": 5}]},
        {"name": "Party", "starts_at": "2030-06-01T18:00:00Z", "invitations": [{"guest": 1, "reply": "yes"}]},
        {
            "name": "Party",
            "starts_at": "2030-06-01T18:00:00Z",
            "invitations": [{"guest": 1, "dietary_prefs": 3}],
        },
        {
            "name": "Party",
            "starts_at": "2030-06-01T18:00:00Z",
            "invitations": [{"guest": 1, "free_text": "x" * 2001}],
        },
    ],
)
def test_create_event_validation(admin, make_guest, db, body):
    make_guest("Anna")
    resp = admin.post(API, json=body)
    assert resp.status_code == 422
    assert count(db, Event) == 0
    assert count(db, Guest) == 1


@pytest.mark.parametrize("reply", list(Reply))
def test_create_event_accepts_every_reply(admin, make_guest, reply):
    guest = make_guest("Anna")
    body = admin.post(
        API, json=new_event_body(invitations=[{"guest": guest.guest_id, "reply": reply}])
    ).json()
    assert body["invitations"][0]["reply"] == reply


@pytest.mark.parametrize("prefs", list(DietaryPrefs))
def test_create_event_accepts_every_dietary_pref(admin, make_guest, prefs):
    guest = make_guest("Anna")
    body = admin.post(
        API, json=new_event_body(invitations=[{"guest": guest.guest_id, "dietary_prefs": prefs}])
    ).json()
    assert body["invitations"][0]["dietary_prefs"] == prefs


def test_create_event_free_text_at_limit(admin, make_guest):
    guest = make_guest("Anna")
    resp = admin.post(
        API, json=new_event_body(invitations=[{"guest": guest.guest_id, "free_text": "x" * 2000}])
    )
    assert resp.status_code == 200
    assert len(resp.json()["invitations"][0]["free_text"]) == 2000


@pytest.mark.parametrize("guest_id", [999, 0, -1])
def test_create_event_unknown_guest_is_404_and_atomic(admin, db, guest_id):
    resp = admin.post(
        API,
        json=new_event_body(
            invitations=[{"guest": {"name": "Ben", "passphrase": "bens-passphrase-1"}}, {"guest": guest_id}]
        ),
    )

    assert resp.status_code == 404
    assert resp.json() == {"detail": f"Guest {guest_id} not found"}
    assert count(db, Event) == 0
    assert count(db, Guest) == 0  # Ben wurde schon geflusht, aber nicht committet


@pytest.mark.parametrize(
    "invitations",
    [
        [{"guest": {"name": "Neu", "passphrase": "annas-passphrase"}}],  # Passphrase gehört schon Anna
        [
            {"guest": {"name": "B1", "passphrase": "x" * 16}},
            {"guest": {"name": "B2", "passphrase": "x" * 16}},
        ],
        [{"guest": 1}, {"guest": 1}],  # gleicher Gast doppelt
    ],
)
def test_create_event_conflicts_are_409_and_atomic(admin, make_guest, db, invitations):
    make_guest("Anna", "annas-passphrase")

    resp = admin.post(API, json=new_event_body(invitations=invitations))

    assert resp.status_code == 409
    assert resp.json() == {"detail": "Passphrase already in use or guest already invited"}
    assert count(db, Event) == 0
    assert count(db, Guest) == 1
    assert count(db, Invitation) == 0


def test_create_event_ignores_unknown_fields(admin, db):
    resp = admin.post(API, json=new_event_body(event_id=99, foo="bar"))
    assert resp.status_code == 200
    assert resp.json()["event_id"] != 99


# ====================================================================================
# POST /{event_id}/invitations
# ====================================================================================


def test_add_invitations(admin, party, db):
    resp = admin.post(
        f"{API}/{party.event.event_id}/invitations",
        json=[
            {"guest": party.cem.guest_id, "reply": Reply.MAYBE},
            {"guest": {"name": "Dora", "passphrase": "doras-passphrase"}, "free_text": "hi"},
        ],
    )

    assert resp.status_code == 200
    body = resp.json()
    assert [inv["guest"]["name"] for inv in body] == ["Cem", "Dora"]
    assert body[0]["reply"] == Reply.MAYBE
    assert body[1]["free_text"] == "hi"
    assert count(db, Invitation) == 4
    assert count(db, Guest) == 4


def test_add_invitations_empty_list(admin, party, db):
    assert admin.post(f"{API}/{party.event.event_id}/invitations", json=[]).json() == []
    assert count(db, Invitation) == 2


def test_add_invitations_unknown_event_is_404_and_atomic(admin, party, db):
    resp = admin.post(
        f"{API}/999/invitations", json=[{"guest": {"name": "Dora", "passphrase": "doras-passphrase"}}]
    )
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Event 999 not found"}
    assert count(db, Guest) == 3


def test_add_invitations_already_invited_is_409_and_atomic(admin, party, db):
    resp = admin.post(
        f"{API}/{party.event.event_id}/invitations",
        json=[{"guest": party.cem.guest_id}, {"guest": party.anna.guest_id}],
    )
    assert resp.status_code == 409
    assert count(db, Invitation) == 2  # Cem wurde nicht eingeladen


@pytest.mark.parametrize("body", [{"guest": 1}, None, [{"guest": None}], [{"guest": 1, "reply": 9}]])
def test_add_invitations_validation(admin, party, db, body):
    assert admin.post(f"{API}/{party.event.event_id}/invitations", json=body).status_code == 422
    assert count(db, Invitation) == 2


def test_add_invitations_non_int_event_id(admin):
    assert admin.post(f"{API}/abc/invitations", json=[]).status_code == 422


# ====================================================================================
# GET /guest/list und POST /guest
# ====================================================================================


def test_guest_list_sorted_and_without_secrets(admin, make_guest):
    make_guest("Ben")
    make_guest("Anna")

    body = admin.get(f"{API}/guest/list").json()

    assert [g["name"] for g in body] == ["Anna", "Ben"]
    assert all(set(g) == {"guest_id", "name", "icon_version"} for g in body)


@pytest.mark.parametrize(
    ("pattern", "expected"), [("A%", ["Anna"]), ("%n%", ["Anna", "Ben"]), ("", ["Anna", "Ben"])]
)
def test_guest_list_like_filter(admin, make_guest, pattern, expected):
    make_guest("Ben")
    make_guest("Anna")
    resp = admin.get(f"{API}/guest/list", params={"like_guest_name": pattern})
    assert [g["name"] for g in resp.json()] == expected


def test_create_guest(admin, db, login_guest):
    resp = admin.post(f"{API}/guest", json={"name": "Anna", "passphrase": "geheime-passphrase"})

    assert resp.status_code == 200
    assert set(resp.json()) == {"guest_id", "name", "icon_version"}
    guest = db.get(Guest, resp.json()["guest_id"])
    assert guest.name == "Anna"
    assert guest.session_version == 1
    assert guest.passphrase_hash != "geheime-passphrase"
    login_guest("geheime-passphrase")


def test_create_guest_duplicate_passphrase_is_409(admin, make_guest, db):
    make_guest("Anna", "geheime-passphrase")
    resp = admin.post(f"{API}/guest", json={"name": "Anna 2", "passphrase": "geheime-passphrase"})
    assert resp.status_code == 409
    assert count(db, Guest) == 1


def test_create_guest_same_name_is_allowed(admin, make_guest, db):
    make_guest("Anna", "erste-passphrase")
    assert (
        admin.post(f"{API}/guest", json={"name": "Anna", "passphrase": "zweite-passphrase"}).status_code
        == 200
    )
    assert count(db, Guest) == 2


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "Anna"},
        {"passphrase": "x"},
        {"name": None, "passphrase": "x"},
        {"name": "A", "passphrase": 1},
        {"name": "", "passphrase": "x"},
        {"name": "   ", "passphrase": "x"},
        {"name": "Anna", "passphrase": ""},
        {"name": "Anna", "passphrase": "x" * 15},  # Passphrasen brauchen mindestens 16 Zeichen
    ],
)
def test_create_guest_validation(admin, db, body):
    assert admin.post(f"{API}/guest", json=body).status_code == 422
    assert count(db, Guest) == 0


# ====================================================================================
# PATCH /invitation/{invitation_id}
# ====================================================================================


def test_guest_updates_own_invitation(login_guest, party, db):
    resp = login_guest("anna").patch(
        f"{API}/invitation/{party.anna_inv.invitation_id}",
        json={"reply": Reply.DECLINED, "free_text": "doch nicht"},
    )

    assert resp.status_code == 200
    assert resp.json()["reply"] == Reply.DECLINED
    db.expire_all()
    inv = db.get(Invitation, party.anna_inv.invitation_id)
    assert (inv.reply, inv.free_text) == (Reply.DECLINED, "doch nicht")
    assert inv.dietary_prefs == DietaryPrefs.VEGAN  # nicht mitgeschickt -> unverändert


def test_update_invitation_explicit_null_resets_field(login_guest, party, db):
    login_guest("anna").patch(f"{API}/invitation/{party.anna_inv.invitation_id}", json={"free_text": None})
    db.expire_all()
    inv = db.get(Invitation, party.anna_inv.invitation_id)
    assert inv.free_text is None
    assert inv.reply == Reply.ACCEPTED


def test_update_invitation_empty_body_changes_nothing(login_guest, party, db):
    before = _snapshot(db)
    assert (
        login_guest("anna").patch(f"{API}/invitation/{party.anna_inv.invitation_id}", json={}).status_code
        == 200
    )
    assert _snapshot(db) == before


def test_update_invitation_cannot_move_to_other_guest_or_event(login_guest, party, make_event, db):
    other = make_event("Andere")
    login_guest("anna").patch(
        f"{API}/invitation/{party.anna_inv.invitation_id}",
        json={"guest_id": party.cem.guest_id, "event_id": other.event_id, "invitation_id": 99},
    )
    db.expire_all()
    inv = db.get(Invitation, party.anna_inv.invitation_id)
    assert (inv.guest_id, inv.event_id) == (party.anna.guest_id, party.event.event_id)


def test_guest_cannot_update_foreign_invitation(login_guest, party, db):
    before = _snapshot(db)
    resp = login_guest("anna").patch(
        f"{API}/invitation/{party.ben_inv.invitation_id}", json={"reply": Reply.ACCEPTED}
    )
    assert resp.status_code == 404
    assert resp.json() == {"detail": f"Invitation {party.ben_inv.invitation_id} not found"}
    assert _snapshot(db) == before


def test_uninvited_guest_gets_same_404_as_for_missing_invitation(login_guest, party):
    cem = login_guest("cem")
    foreign = cem.patch(f"{API}/invitation/{party.anna_inv.invitation_id}", json={"reply": 1})
    missing = cem.patch(f"{API}/invitation/999", json={"reply": 1})
    assert foreign.status_code == missing.status_code == 404


def test_guest_cannot_update_after_event_started(login_guest, make_guest, make_event, invite, db):
    inv = invite(make_guest("Anna"), make_event("Vorbei", starts_at=in_days(-0.01)), reply=Reply.ACCEPTED)

    resp = login_guest("anna").patch(f"{API}/invitation/{inv.invitation_id}", json={"reply": Reply.DECLINED})

    assert resp.status_code == 403
    assert resp.json() == {"detail": "Event has already started, replies are closed"}
    db.expire_all()
    assert db.get(Invitation, inv.invitation_id).reply == Reply.ACCEPTED


def test_admin_can_update_any_invitation_even_after_start(admin, make_guest, make_event, invite, db):
    inv = invite(make_guest("Anna"), make_event("Vorbei", starts_at=in_days(-1)))
    resp = admin.patch(f"{API}/invitation/{inv.invitation_id}", json={"reply": Reply.ACCEPTED})
    assert resp.status_code == 200
    db.expire_all()
    assert db.get(Invitation, inv.invitation_id).reply == Reply.ACCEPTED


@pytest.mark.parametrize(
    "body",
    [{"reply": 2}, {"reply": "ja"}, {"dietary_prefs": -1}, {"free_text": "x" * 2001}, {"free_text": 5}, []],
)
def test_update_invitation_validation(login_guest, party, db, body):
    before = _snapshot(db)
    assert (
        login_guest("anna").patch(f"{API}/invitation/{party.anna_inv.invitation_id}", json=body).status_code
        == 422
    )
    assert _snapshot(db) == before


def test_update_invitation_missing_is_404(admin):
    assert admin.patch(f"{API}/invitation/999", json={"reply": 1}).status_code == 404


# ====================================================================================
# DELETE /invitation/{invitation_id}
# ====================================================================================


def test_delete_invitation(admin, party, db, login_guest):
    resp = admin.delete(f"{API}/invitation/{party.anna_inv.invitation_id}")

    assert resp.status_code == 204
    assert resp.content == b""
    assert count(db, Invitation) == 1
    assert count(db, Guest) == 3
    assert count(db, Event) == 1
    assert login_guest("anna").get(f"{API}/{party.event.event_id}").status_code == 404


def test_delete_invitation_missing_is_404(admin, party, db):
    assert admin.delete(f"{API}/invitation/999").status_code == 404
    assert count(db, Invitation) == 2


# ====================================================================================
# PATCH /guest/{guest_id}
# ====================================================================================


def test_rename_guest_keeps_sessions(admin, party, login_guest, db):
    anna = login_guest("anna")

    resp = admin.patch(f"{API}/guest/{party.anna.guest_id}", json={"name": "Anna B."})

    assert resp.json() == {"guest_id": party.anna.guest_id, "name": "Anna B.", "icon_version": None}
    db.expire_all()
    assert db.get(Guest, party.anna.guest_id).session_version == 1
    assert anna.get(f"{API}/mine").status_code == 200


def test_change_passphrase_logs_guest_out(admin, party, login_guest, client, db):
    anna = login_guest("anna")

    resp = admin.patch(f"{API}/guest/{party.anna.guest_id}", json={"passphrase": "neue-passphrase-1"})

    assert resp.status_code == 200
    db.expire_all()
    guest = db.get(Guest, party.anna.guest_id)
    assert guest.session_version == 2
    assert guest.name == "Anna"
    assert anna.get(f"{API}/mine").status_code == 401
    assert client.post("/api/auth/login/user", json={"passphrase": "anna"}).status_code == 401
    assert client.post("/api/auth/login/user", json={"passphrase": "neue-passphrase-1"}).status_code == 200


def test_change_passphrase_to_taken_one_is_409_and_atomic(admin, party, make_guest, login_guest, db):
    make_guest("Dora", "doras-passphrase")
    anna = login_guest("anna")
    before = _snapshot(db)

    resp = admin.patch(
        f"{API}/guest/{party.anna.guest_id}", json={"name": "X", "passphrase": "doras-passphrase"}
    )

    assert resp.status_code == 409
    assert _snapshot(db) == before
    assert anna.get(f"{API}/mine").status_code == 200


def test_update_guest_empty_body_and_nulls_change_nothing(admin, party, db):
    before = _snapshot(db)
    assert admin.patch(f"{API}/guest/{party.anna.guest_id}", json={}).status_code == 200
    assert (
        admin.patch(f"{API}/guest/{party.anna.guest_id}", json={"name": None, "passphrase": None}).status_code
        == 200
    )
    assert _snapshot(db) == before


def test_update_guest_missing_is_404(admin):
    assert admin.patch(f"{API}/guest/999", json={"name": "X"}).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"name": 5},
        {"passphrase": ["x"]},
        [],
        {"name": ""},
        {"name": " "},
        {"passphrase": ""},
        {"passphrase": "x" * 15},
    ],
)
def test_update_guest_validation(admin, party, db, body):
    before = _snapshot(db)
    assert admin.patch(f"{API}/guest/{party.anna.guest_id}", json=body).status_code == 422
    assert _snapshot(db) == before


# ====================================================================================
# DELETE /guest/{guest_id}
# ====================================================================================


def test_delete_guest_cascades_to_invitations(admin, party, login_guest, db):
    anna = login_guest("anna")

    resp = admin.delete(f"{API}/guest/{party.anna.guest_id}")

    assert resp.status_code == 204
    assert count(db, Guest) == 2
    assert count(db, Event) == 1
    db.expire_all()
    assert [i.guest_id for i in db.scalars(select(Invitation))] == [party.ben.guest_id]
    assert anna.get(f"{API}/mine").status_code == 401


def test_delete_guest_missing_is_404(admin, party, db):
    assert admin.delete(f"{API}/guest/999").status_code == 404
    assert count(db, Guest) == 3


# ====================================================================================
# GET /{event_id}
# ====================================================================================


def test_get_event_admin_full_view(admin, party):
    body = admin.get(f"{API}/{party.event.event_id}").json()
    assert set(body) == {
        "view",
        "event_id",
        "name",
        "starts_at",
        "location",
        "description",
        "icon_version",
        "replies_open",
        "invitations",
    }
    assert body["view"] == "full"
    assert {inv["free_text"] for inv in body["invitations"]} == {"Anna privat", "Ben privat"}


def test_get_event_guest_view(login_guest, party):
    body = login_guest("anna").get(f"{API}/{party.event.event_id}").json()

    assert set(body) == {
        "view",
        "event_id",
        "name",
        "starts_at",
        "location",
        "description",
        "icon_version",
        "replies_open",
        "invitation",
        "invitations",
    }
    assert body["view"] == "guest"
    assert body["replies_open"] is True
    assert body["invitation"]["invitation_id"] == party.anna_inv.invitation_id
    assert body["invitation"]["free_text"] == "Anna privat"
    assert all(set(inv) == {"guest", "reply", "dietary_prefs", "is_host"} for inv in body["invitations"])
    assert "Ben privat" not in str(body)


def test_get_event_uninvited_guest_gets_same_404_as_missing(login_guest, party):
    cem = login_guest("cem")
    uninvited = cem.get(f"{API}/{party.event.event_id}")
    missing = cem.get(f"{API}/999")
    assert uninvited.status_code == missing.status_code == 404
    assert uninvited.json() == {"detail": f"Event {party.event.event_id} not found"}


def test_get_event_past_replies_closed(login_guest, make_guest, make_event, invite):
    event = make_event("Vorbei", starts_at=in_days(-1))
    invite(make_guest("Anna"), event)
    assert login_guest("anna").get(f"{API}/{event.event_id}").json()["replies_open"] is False


@pytest.mark.parametrize("event_id", ["abc", "1.5", "list2"])
def test_get_event_non_int_id_is_422(admin, event_id):
    assert admin.get(f"{API}/{event_id}").status_code == 422


def test_static_routes_are_not_read_as_event_id(admin, party):
    assert admin.get(f"{API}/list").status_code == 200
    assert admin.get(f"{API}/mine").status_code == 200
    assert admin.get(f"{API}/guest/list").status_code == 200


# ====================================================================================
# PATCH /{event_id}
# ====================================================================================


def test_update_event_partial(admin, party, db):
    resp = admin.patch(f"{API}/{party.event.event_id}", json={"name": "Grillparty", "location": None})

    assert resp.status_code == 200
    body = resp.json()
    assert (body["name"], body["location"], body["description"]) == ("Grillparty", None, "Grillen")
    assert len(body["invitations"]) == 2
    db.expire_all()
    event = db.get(Event, party.event.event_id)
    assert (event.name, event.location, event.description) == ("Grillparty", None, "Grillen")


def test_update_event_starts_at_converted_to_utc(admin, party, db):
    admin.patch(f"{API}/{party.event.event_id}", json={"starts_at": "2031-01-01T01:00:00+01:00"})
    db.expire_all()
    assert db.get(Event, party.event.event_id).starts_at == datetime(2031, 1, 1, 0, tzinfo=UTC)


def test_moving_event_into_past_closes_replies(admin, party, login_guest):
    admin.patch(f"{API}/{party.event.event_id}", json={"starts_at": iso(in_days(-1))})
    resp = login_guest("anna").patch(f"{API}/invitation/{party.anna_inv.invitation_id}", json={"reply": 0})
    assert resp.status_code == 403


def test_update_event_empty_body_changes_nothing(admin, party, db):
    before = _snapshot(db)
    assert admin.patch(f"{API}/{party.event.event_id}", json={}).status_code == 200
    assert _snapshot(db) == before


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"name": ""},
        {"name": "  "},
        {"starts_at": None},
        {"starts_at": "2030-06-01T18:00:00"},
        {"starts_at": "bald"},
        {"name": 1},
        [],
    ],
)
def test_update_event_validation(admin, party, db, body):
    before = _snapshot(db)
    assert admin.patch(f"{API}/{party.event.event_id}", json=body).status_code == 422
    assert _snapshot(db) == before


def test_update_event_missing_is_404(admin):
    assert admin.patch(f"{API}/999", json={"name": "X"}).status_code == 404


# ====================================================================================
# DELETE /{event_id}
# ====================================================================================


def test_delete_event_cascades_to_invitations_but_keeps_guests(admin, party, login_guest, db):
    resp = admin.delete(f"{API}/{party.event.event_id}")

    assert resp.status_code == 204
    assert resp.content == b""
    assert count(db, Event) == 0
    assert count(db, Invitation) == 0
    assert count(db, Guest) == 3
    assert login_guest("anna").get(f"{API}/mine").json() == []


def test_delete_event_missing_is_404(admin, party, db):
    assert admin.delete(f"{API}/999").status_code == 404
    assert count(db, Event) == 1


# ====================================================================================
# Namen und Passphrasen
# ====================================================================================


def test_names_are_stripped(admin, party, db):
    guest = admin.post(f"{API}/guest", json={"name": "  Dora  ", "passphrase": "doras-passphrase"}).json()
    event = admin.post(API, json=new_event_body(name="  Brunch ")).json()
    renamed = admin.patch(f"{API}/guest/{party.anna.guest_id}", json={"name": " Anna B. "}).json()

    assert (guest["name"], event["name"], renamed["name"]) == ("Dora", "Brunch", "Anna B.")
    db.expire_all()
    assert db.get(Guest, guest["guest_id"]).name == "Dora"


def test_passphrase_is_not_stripped(admin, client):
    admin.post(f"{API}/guest", json={"name": "Dora", "passphrase": " mit leerzeichen "})

    assert client.post("/api/auth/login/user", json={"passphrase": "mit leerzeichen"}).status_code == 401
    assert client.post("/api/auth/login/user", json={"passphrase": " mit leerzeichen "}).status_code == 200
