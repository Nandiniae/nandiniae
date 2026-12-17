"""Tests für /api/auth: Gast-Login, Logout, GitHub-Admin-Login und die Session-Prüfung."""

import base64
import json
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner

from app.models import Guest
from app.routers.auth import hash_passphrase, safe_next
from tests.conftest import ADMIN_GITHUB_ID

MINE = "/api/event/mine"  # braucht require_user
ADMIN_ONLY = "/api/event/list"  # braucht require_admin


def forge_session(client: TestClient, data: dict, secret: str = "test-secret") -> None:
    """Setzt ein Session-Cookie so, wie Starlettes SessionMiddleware es signiert."""
    payload = base64.b64encode(json.dumps(data).encode())
    set_session_cookie(client, TimestampSigner(secret).sign(payload).decode())


def set_session_cookie(client: TestClient, value: str) -> None:
    # clear() statt nur set(): set() würde ein zweites Cookie neben das echte legen.
    # httpx speichert Cookies für "testserver" unter der Domain "testserver.local".
    client.cookies.clear()
    client.cookies.set("session", value, domain="testserver.local")


# ---------- hash_passphrase / safe_next ----------


def test_hash_passphrase_is_deterministic_sha256_hex():
    assert hash_passphrase("anna") == hash_passphrase("anna")
    assert hash_passphrase("anna") != hash_passphrase("Anna")
    assert len(hash_passphrase("anna")) == 64
    int(hash_passphrase("anna"), 16)  # reines Hex


@pytest.mark.parametrize("target", ["/", "/geburtstag", "/geburtstag?x=1#top", "/a/b/c"])
def test_safe_next_keeps_local_paths(target):
    assert safe_next(target) == target


@pytest.mark.parametrize(
    "target",
    [
        "",
        "evil.example",
        "https://evil.example",
        "//evil.example",
        "/\\evil.example",
        "\\\\evil.example",
        "/foo\\bar",
        "javascript:alert(1)",
    ],
)
def test_safe_next_rejects_foreign_targets(target):
    assert safe_next(target) == "/"


# ---------- POST /login/user ----------


def test_guest_login_success(client, make_guest):
    guest = make_guest("Anna", "geheim")

    resp = client.post("/api/auth/login/user", json={"passphrase": "geheim"})

    assert resp.status_code == 200
    assert resp.json() == {"guest_id": guest.guest_id, "name": "Anna"}
    assert "session" in client.cookies
    assert client.get(MINE).status_code == 200


def test_guest_login_response_does_not_leak_internals(client, make_guest):
    make_guest("Anna", "geheim")
    body = client.post("/api/auth/login/user", json={"passphrase": "geheim"}).json()
    assert set(body) == {"guest_id", "name"}


@pytest.mark.parametrize("passphrase", ["falsch", "", "GEHEIM", "geheim ", " geheim"])
def test_guest_login_wrong_passphrase(client, make_guest, passphrase):
    make_guest("Anna", "geheim")

    resp = client.post("/api/auth/login/user", json={"passphrase": passphrase})

    assert resp.status_code == 401
    assert resp.json() == {"detail": "Unknown passphrase"}
    assert client.get(MINE).status_code == 401


def test_guest_login_with_unicode_passphrase(client, make_guest):
    make_guest("Zoë", "Grüße-🎂-Ω")
    assert client.post("/api/auth/login/user", json={"passphrase": "Grüße-🎂-Ω"}).status_code == 200


def test_guest_login_without_any_guests(client):
    assert client.post("/api/auth/login/user", json={"passphrase": "x"}).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"passphrase": None},
        {"passphrase": 1234},
        {"passphrase": ["a"]},
        {"passphrase": {"x": 1}},
        {"pass": "geheim"},
        [],
        "geheim",
    ],
)
def test_guest_login_validation(client, make_guest, body):
    make_guest("Anna", "geheim")
    resp = client.post("/api/auth/login/user", json=body)
    assert resp.status_code == 422
    assert client.get(MINE).status_code == 401


def test_guest_login_rejects_non_json_body(client):
    resp = client.post(
        "/api/auth/login/user", content="passphrase=geheim", headers={"content-type": "text/plain"}
    )
    assert resp.status_code == 422


def test_guest_login_ignores_extra_fields(client, make_guest):
    make_guest("Anna", "geheim")
    resp = client.post("/api/auth/login/user", json={"passphrase": "geheim", "role": "admin"})
    assert resp.status_code == 200
    assert client.get(ADMIN_ONLY).status_code == 401


def test_guest_login_switches_guest(client, make_guest):
    anna = make_guest("Anna")
    ben = make_guest("Ben")
    client.post("/api/auth/login/user", json={"passphrase": "anna"})

    resp = client.post("/api/auth/login/user", json={"passphrase": "ben"})

    assert resp.json()["guest_id"] == ben.guest_id != anna.guest_id


def test_failed_login_keeps_existing_session(client, make_guest):
    make_guest("Anna")
    client.post("/api/auth/login/user", json={"passphrase": "anna"})

    assert client.post("/api/auth/login/user", json={"passphrase": "falsch"}).status_code == 401
    assert client.get(MINE).status_code == 200


def test_guest_login_replaces_admin_session(admin, make_guest):
    make_guest("Anna")
    assert admin.get(ADMIN_ONLY).status_code == 200

    assert admin.post("/api/auth/login/user", json={"passphrase": "anna"}).status_code == 200

    assert admin.get(ADMIN_ONLY).status_code == 401


# ---------- POST /logout ----------


def test_logout_guest(login_guest, make_guest):
    make_guest("Anna")
    client = login_guest("anna")

    resp = client.post("/api/auth/logout")

    assert resp.status_code == 204
    assert resp.content == b""
    assert client.get(MINE).status_code == 401


def test_logout_admin(admin):
    assert admin.post("/api/auth/logout").status_code == 204
    assert admin.get(ADMIN_ONLY).status_code == 401


def test_logout_without_session(client):
    assert client.post("/api/auth/logout").status_code == 204


def test_logout_only_affects_own_client(login_guest, make_guest):
    make_guest("Anna")
    phone = login_guest("anna")
    laptop = login_guest("anna")

    phone.post("/api/auth/logout")

    assert laptop.get(MINE).status_code == 200


def test_logout_get_not_allowed(client):
    assert client.get("/api/auth/logout").status_code == 405


# ---------- Session-Prüfung in require_user / require_admin ----------


def test_no_session_is_401(client):
    assert client.get(MINE).status_code == 401
    assert client.get(ADMIN_ONLY).status_code == 401


def test_untampered_cookie_roundtrip_works(login_guest, make_guest):
    """Gegenprobe: dasselbe Cookie neu gesetzt funktioniert, also misst der nächste Test wirklich die Manipulation."""
    make_guest("Anna")
    client = login_guest("anna")
    set_session_cookie(client, client.cookies["session"])
    assert client.get(MINE).status_code == 200


def test_tampered_cookie_is_ignored(login_guest, make_guest):
    make_guest("Anna")
    client = login_guest("anna")
    cookie = client.cookies["session"]
    set_session_cookie(client, cookie[:-3] + ("AAA" if not cookie.endswith("AAA") else "BBB"))

    assert client.get(MINE).status_code == 401


def test_cookie_signed_with_other_secret_is_ignored(client):
    forge_session(client, {"user": {"origin": "github", "id": ADMIN_GITHUB_ID, "role": "admin"}}, "anders")
    assert client.get(ADMIN_ONLY).status_code == 401


def test_validly_signed_admin_session_is_accepted(client):
    """Gegenprobe zu den Fälschungen unten: das Hilfsmittel forge_session funktioniert."""
    forge_session(client, {"user": {"origin": "github", "id": ADMIN_GITHUB_ID, "role": "admin"}})
    assert client.get(ADMIN_ONLY).status_code == 200


@pytest.mark.parametrize(
    "user",
    [
        {"origin": "local", "id": ADMIN_GITHUB_ID, "role": "admin"},
        {"origin": "github", "id": ADMIN_GITHUB_ID + 1, "role": "admin"},
        {"origin": "github", "id": str(ADMIN_GITHUB_ID), "role": "admin"},
        {"origin": "github", "id": ADMIN_GITHUB_ID, "role": "guest"},
        {"origin": "github", "id": ADMIN_GITHUB_ID},
        {"id": ADMIN_GITHUB_ID, "role": "admin"},
        {},
    ],
)
def test_admin_requires_exact_github_admin_session(client, user):
    forge_session(client, {"user": user})
    assert client.get(ADMIN_ONLY).status_code == 401


def test_guest_session_cannot_reach_admin_routes(login_guest, make_guest):
    make_guest("Anna")
    assert login_guest("anna").get(ADMIN_ONLY).status_code == 401


@pytest.mark.parametrize(
    "user",
    [
        {"origin": "local", "id": 1, "role": "admin", "session_version": 1},
        {"origin": "github", "id": 1, "role": "guest", "session_version": 1},
        {"origin": "local", "id": 1, "role": "guest"},
        {"origin": "local", "id": 1, "role": "guest", "session_version": 2},
        {"origin": "local", "id": 1, "role": "guest", "session_version": None},
        {"origin": "local", "id": 999, "role": "guest", "session_version": 1},
        {"origin": "local", "role": "guest", "session_version": 1},
        {"origin": "local", "id": None, "role": "guest", "session_version": 1},
        {"origin": "local", "id": "1", "role": "guest", "session_version": 1},
        {"origin": "local", "id": True, "role": "guest", "session_version": 1},
        {"origin": "local", "id": [1], "role": "guest", "session_version": 1},
    ],
)
def test_invalid_guest_sessions_are_rejected(client, make_guest, user):
    assert make_guest("Anna").guest_id == 1
    forge_session(client, {"user": user})
    assert client.get(MINE).status_code == 401


def test_valid_forged_guest_session_is_accepted(client, make_guest):
    """Gegenprobe zu oben: mit passender id und session_version kommt man durch."""
    make_guest("Anna")
    forge_session(client, {"user": {"origin": "local", "id": 1, "role": "guest", "session_version": 1}})
    assert client.get(MINE).status_code == 200


def test_bumped_session_version_logs_guest_out(login_guest, make_guest, db):
    make_guest("Anna")
    client = login_guest("anna")

    guest = db.get(Guest, 1)
    guest.session_version += 1
    db.commit()

    assert client.get(MINE).status_code == 401
    # Die Session wurde geleert: auch nach dem Zurücksetzen der Version bleibt der Client ausgeloggt
    guest.session_version -= 1
    db.commit()
    assert client.get(MINE).status_code == 401
    # Neuer Login funktioniert mit der aktuellen Version
    assert client.post("/api/auth/login/user", json={"passphrase": "anna"}).status_code == 200
    assert client.get(MINE).status_code == 200


def test_deleted_guest_is_logged_out(login_guest, make_guest, db):
    make_guest("Anna")
    client = login_guest("anna")

    db.delete(db.get(Guest, 1))
    db.commit()

    assert client.get(MINE).status_code == 401


# ---------- GET /login/github ----------


def test_login_github_redirects_to_github(client):
    resp = client.get("/api/auth/login/github", follow_redirects=False)

    assert resp.status_code == 302
    url = urlparse(resp.headers["location"])
    assert (url.scheme, url.netloc, url.path) == ("https", "github.com", "/login/oauth/authorize")
    query = parse_qs(url.query)
    assert query["client_id"] == ["test-client-id"]
    assert query["redirect_uri"] == ["https://testserver/api/auth/callback"]
    assert "scope" not in query  # nur öffentliche Profildaten, keine extra Rechte
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"][0]


@pytest.mark.parametrize(
    ("next_param", "expected"),
    [
        (None, "/"),
        ("/geburtstag", "/geburtstag"),
        ("/geburtstag?tab=gaeste", "/geburtstag?tab=gaeste"),
        ("//evil.example", "/"),
        ("/\\evil.example", "/"),
        ("https://evil.example", "/"),
    ],
)
def test_login_github_then_callback_redirects_to_safe_next(client, github, next_param, expected):
    params = {} if next_param is None else {"next": next_param}
    client.get("/api/auth/login/github", params=params, follow_redirects=False)

    resp = client.get("/api/auth/callback", follow_redirects=False)

    assert resp.status_code == 307
    assert resp.headers["location"] == expected
    assert client.get(ADMIN_ONLY).status_code == 200


# ---------- GET /callback ----------


def test_callback_without_prior_login_redirects_home(admin):
    # admin-Fixture ruft /callback direkt auf
    assert admin.get(ADMIN_ONLY).status_code == 200


def test_callback_wrong_github_user_is_403(client, github):
    github.user_id = ADMIN_GITHUB_ID + 1

    resp = client.get("/api/auth/callback", follow_redirects=False)

    assert resp.status_code == 403
    assert client.get(ADMIN_ONLY).status_code == 401


@pytest.mark.parametrize("error", ["access_denied", "mismatching_state"])
def test_callback_oauth_error_is_401(client, github, error):
    github.token_error = error

    resp = client.get("/api/auth/callback", follow_redirects=False)

    assert resp.status_code == 401
    assert resp.json() == {"detail": f"GitHub login failed: {error}"}
    assert client.get(ADMIN_ONLY).status_code == 401


@pytest.mark.parametrize(
    "setup",
    [
        {"user_status": 500},
        {"user_status": 401},
        {"user_status": 403},
        {"user_body": b"<html>kaputt</html>"},
        {"user_body": b'{"login": "ohne-id"}'},
        {"user_network_error": True},
    ],
)
def test_callback_github_api_error_is_502(client, github, setup):
    for attr, value in setup.items():
        setattr(github, attr, value)

    resp = client.get("/api/auth/callback", follow_redirects=False)

    assert resp.status_code == 502
    assert resp.json() == {"detail": "GitHub API request failed"}
    assert client.get(ADMIN_ONLY).status_code == 401


def test_callback_github_unreachable_is_502(client, github):
    github.token_network_error = True

    resp = client.get("/api/auth/callback", follow_redirects=False)

    assert resp.status_code == 502
    assert resp.json() == {"detail": "GitHub is not reachable"}
    assert client.get(ADMIN_ONLY).status_code == 401


def test_callback_replaces_guest_session(login_guest, make_guest, github):
    make_guest("Anna")
    client = login_guest("anna")
    assert client.get(MINE).json() is not None

    client.get("/api/auth/callback", follow_redirects=False)

    assert client.get(ADMIN_ONLY).status_code == 200
    assert client.get(MINE).json() == []  # Admin hat keine eigenen Einladungen


# ---------- /me ----------

ME = "/api/auth/me"


def test_me_anonymous_is_null(client):
    resp = client.get(ME)
    assert resp.status_code == 200
    assert resp.json() is None


def test_me_guest(login_guest, make_guest):
    guest = make_guest("Anna")
    assert login_guest("anna").get(ME).json() == {"role": "guest", "guest_id": guest.guest_id, "name": "Anna"}


def test_me_admin(admin):
    assert admin.get(ME).json() == {"role": "admin", "guest_id": None, "name": None}


def test_me_after_logout_is_null(admin):
    admin.post("/api/auth/logout")
    assert admin.get(ME).json() is None


def test_me_deleted_guest_is_null(login_guest, make_guest, db):
    guest = make_guest("Anna")
    client = login_guest("anna")
    db.delete(guest)
    db.commit()

    assert client.get(ME).json() is None
    assert client.get(MINE).status_code == 401
