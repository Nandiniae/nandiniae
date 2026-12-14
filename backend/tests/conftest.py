"""Gemeinsames Test-Setup.

Jeder Test bekommt eine frische, leere SQLite-Datenbank in einem Temp-Ordner (nie dev.db).
Admin-Logins laufen über den echten /callback, nur die Anfragen an GitHub sind ersetzt,
damit require_admin / require_user genau so geprüft werden wie im Betrieb.
"""

import os
import shutil
import tempfile

# Muss vor jedem Import aus app passieren: database.py und config.py lesen die Variablen beim Import.
_TMP_DIR = tempfile.mkdtemp(prefix="nandiniae-tests-")
ADMIN_GITHUB_ID = 4242
os.environ.update(
    DATABASE_URL=f"sqlite:///{_TMP_DIR}/test.db",
    SESSION_SECRET="test-secret",
    ADMIN_GITHUB_ID=str(ADMIN_GITHUB_ID),
    GITHUB_CLIENT_ID="test-client-id",
    GITHUB_CLIENT_SECRET="test-client-secret",
    GITHUB_REDIRECT_URI="https://testserver/api/auth/callback",
)

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import oauth
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Event, Guest, Invitation
from app.routers.auth import hash_passphrase

BASE_URL = "https://testserver"  # https, weil das Session-Cookie "Secure" ist


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def _fresh_database() -> Iterator[None]:
    Base.metadata.create_all(engine)
    yield
    engine.dispose()
    Base.metadata.drop_all(engine)


@pytest.fixture
def db() -> Iterator[Session]:
    """Eigene Session, um den Zustand der Datenbank direkt zu prüfen.

    Nach einem Request vor dem Lesen `db.expire_all()` aufrufen, sonst liefert die Session
    eventuell Objekte aus ihrem Cache statt aus der Datenbank.
    """
    with SessionLocal() as session:
        yield session


# ---------- Clients ----------


@pytest.fixture
def make_client() -> Callable[[], TestClient]:
    """Erzeugt unabhängige Clients, jeder mit eigenen Cookies (= eigener Browser)."""
    clients: list[TestClient] = []

    def _make() -> TestClient:
        client = TestClient(app, base_url=BASE_URL)
        clients.append(client)
        return client

    yield _make
    for client in clients:
        client.close()


@pytest.fixture
def client(make_client) -> TestClient:
    """Nicht eingeloggt."""
    return make_client()


class FakeGitHub:
    """Ersetzt die zwei Netzwerkaufrufe des GitHub-Logins; der Rest von /callback läuft echt."""

    def __init__(self) -> None:
        self.user_id = ADMIN_GITHUB_ID
        self.token_error: str | None = None
        self.user_status = 200
        self.user_body: bytes | None = None  # gesetzt: rohe Antwort statt {"id": user_id}
        self.token_network_error = False
        self.user_network_error = False

    async def authorize_access_token(self, request):
        if self.token_error:
            raise OAuthError(error=self.token_error)
        if self.token_network_error:
            raise httpx.ConnectError("github.com unreachable")
        return {"access_token": "fake-token", "token_type": "bearer"}

    async def get(self, url, token=None, **kwargs):
        request = httpx.Request("GET", f"https://api.github.com/{url}")
        if self.user_network_error:
            raise httpx.ReadTimeout("timeout", request=request)
        if self.user_body is not None:
            return httpx.Response(self.user_status, content=self.user_body, request=request)
        return httpx.Response(
            self.user_status, json={"id": self.user_id, "login": "someone"}, request=request
        )


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(oauth.github, "authorize_access_token", fake.authorize_access_token)
    monkeypatch.setattr(oauth.github, "get", fake.get)
    return fake


@pytest.fixture
def login_admin(make_client, github) -> Callable[[], TestClient]:
    def _login() -> TestClient:
        client = make_client()
        resp = client.get("/api/auth/callback", follow_redirects=False)
        assert resp.status_code == 307, resp.text
        return client

    return _login


@pytest.fixture
def admin(login_admin) -> TestClient:
    """Über den (gefakten) GitHub-Login eingeloggter Admin."""
    return login_admin()


@pytest.fixture
def login_guest(make_client) -> Callable[[str], TestClient]:
    """Neuer Client, eingeloggt als Gast mit dieser Passphrase."""

    def _login(passphrase: str) -> TestClient:
        client = make_client()
        resp = client.post("/api/auth/login/user", json={"passphrase": passphrase})
        assert resp.status_code == 200, resp.text
        return client

    return _login


# ---------- Testdaten direkt in der Datenbank ----------


def in_days(days: float) -> datetime:
    return datetime.now(UTC) + timedelta(days=days)


@pytest.fixture
def make_guest(db) -> Callable[..., Guest]:
    def _make(name: str = "Anna", passphrase: str | None = None) -> Guest:
        guest = Guest(passphrase_hash=hash_passphrase(passphrase or name.lower()), name=name)
        db.add(guest)
        db.commit()
        return guest

    return _make


@pytest.fixture
def make_event(db) -> Callable[..., Event]:
    def _make(name: str = "Party", starts_at: datetime | None = None, **fields) -> Event:
        event = Event(name=name, starts_at=starts_at or in_days(7), **fields)
        db.add(event)
        db.commit()
        return event

    return _make


@pytest.fixture
def invite(db) -> Callable[..., Invitation]:
    def _invite(guest: Guest, event: Event, **fields) -> Invitation:
        invitation = Invitation(guest_id=guest.guest_id, event_id=event.event_id, **fields)
        db.add(invitation)
        db.commit()
        return invitation

    return _invite
