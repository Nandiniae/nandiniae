import hashlib
from dataclasses import dataclass
from typing import Literal

import httpx2
from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ADMIN_GITHUB_ID, REDIRECT_URI, oauth
from app.database import get_session
from app.models import Guest

router = APIRouter()


class LoginRequest(BaseModel):
    passphrase: str


class LoginResponse(BaseModel):
    guest_id: int
    name: str


def hash_passphrase(passphrase: str) -> str:
    return hashlib.sha256(passphrase.encode()).hexdigest()


def safe_next(next: str) -> str:
    """Nur relative Pfade auf dieser Seite, sonst "/" (verhindert Redirects auf fremde Seiten)."""
    if not next.startswith("/") or next.startswith("//") or "\\" in next:
        return "/"
    return next


@router.post("/login/user", response_model=LoginResponse)
def login_user(request: Request, login: LoginRequest, session: Session = Depends(get_session)):
    guest = session.scalar(select(Guest).where(Guest.passphrase_hash == hash_passphrase(login.passphrase)))
    if guest is None:
        raise HTTPException(status_code=401, detail="Unknown passphrase")
    request.session.clear()
    request.session["user"] = {
        "origin": "local",
        "id": guest.guest_id,
        "role": "guest",
        "session_version": guest.session_version,
    }
    return guest


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()


# ---- GitHub Admin Auth ----


@router.get("/login/github")
async def login_github(request: Request, next: str = "/"):
    request.session["uri"] = safe_next(next)
    return await oauth.github.authorize_redirect(request, REDIRECT_URI)


@router.get("/callback")
async def auth_callback(request: Request):
    try:
        token = await oauth.github.authorize_access_token(request)
    except OAuthError as e:
        # z. B. "access_denied" (auf GitHub abgebrochen) oder "mismatching_state" (Session-Cookie fehlt)
        request.session.pop("uri", None)
        raise HTTPException(status_code=401, detail=f"GitHub login failed: {e.error}") from e
    except httpx2.HTTPError as e:
        # GitHub nicht erreichbar
        raise HTTPException(status_code=502, detail="GitHub is not reachable") from e
    try:
        resp = await oauth.github.get("user", token=token)
        resp.raise_for_status()
        github_id = resp.json()["id"]
    except (httpx2.HTTPError, ValueError, KeyError) as e:
        # Netzwerkfehler, Fehlerstatus oder unerwartete Antwort von der GitHub-API
        raise HTTPException(status_code=502, detail="GitHub API request failed") from e
    if github_id != ADMIN_GITHUB_ID:
        raise HTTPException(status_code=403)
    uri = request.session.get("uri", "/")
    request.session.clear()
    request.session["user"] = {
        "origin": "github",
        "id": ADMIN_GITHUB_ID,
        "role": "admin",
    }
    return RedirectResponse(uri)


def _is_admin(user: dict | None) -> bool:
    return (
        user is not None
        and user.get("role") == "admin"
        and user.get("origin") == "github"
        and user.get("id") == ADMIN_GITHUB_ID
    )


def require_admin(request: Request):
    if not _is_admin(request.session.get("user")):
        raise HTTPException(status_code=401)


@dataclass
class CurrentUser:
    """Admin (guest ist None) oder ein eingeloggter Gast."""

    is_admin: bool
    guest: Guest | None = None


def get_current_user(request: Request, session: Session = Depends(get_session)) -> CurrentUser | None:
    """Wer eingeloggt ist, oder None. Ungültige Gast-Sessions werden dabei gelöscht."""
    user = request.session.get("user")
    if _is_admin(user):
        return CurrentUser(is_admin=True)
    if user is None or user.get("origin") != "local" or user.get("role") != "guest":
        return None
    guest_id = user.get("id")
    # bool ist in Python ein int, soll hier aber nicht als ID durchgehen
    if not isinstance(guest_id, int) or isinstance(guest_id, bool):
        request.session.clear()
        return None
    guest = session.get(Guest, guest_id)
    # Gast gelöscht oder session_version hochgezählt -> alte Session ist ungültig
    if guest is None or guest.session_version != user.get("session_version"):
        request.session.clear()
        return None
    return CurrentUser(is_admin=False, guest=guest)


def require_user(user: CurrentUser | None = Depends(get_current_user)) -> CurrentUser:
    if user is None:
        raise HTTPException(status_code=401)
    return user


class MeResponse(BaseModel):
    role: Literal["admin", "guest"]
    guest_id: int | None = None
    name: str | None = None


@router.get("/me", response_model=MeResponse | None)
def me(user: CurrentUser | None = Depends(get_current_user)):
    """Aktuell eingeloggter Nutzer, null wenn niemand eingeloggt ist."""
    if user is None:
        return None
    if user.is_admin:
        return MeResponse(role="admin")
    return MeResponse(role="guest", guest_id=user.guest.guest_id, name=user.guest.name)
