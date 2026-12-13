from app.config import ADMIN_GITHUB_ID, REDIRECT_URI, oauth
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

router = APIRouter()


@router.get("/login")
async def login(request: Request, next: str = "/"):
    request.session["uri"] = "/" + next.lstrip("/")
    return await oauth.github.authorize_redirect(request, REDIRECT_URI)


@router.get("/callback")
async def auth_callback(request: Request):
    token = await oauth.github.authorize_access_token(request)
    resp = await oauth.github.get("user", token=token)
    resp.raise_for_status()
    if resp.json()["id"] != ADMIN_GITHUB_ID:
        raise HTTPException(status_code=403)
    uri = request.session.get("uri", "/")
    request.session.clear()
    request.session["user"] = {
        "origin": "github",
        "id": ADMIN_GITHUB_ID,
        "role": "admin",
    }
    return RedirectResponse(uri)


def require_admin(request: Request):
    user = request.session.get("user")
    if (
        user is None
        or user["role"] != "admin"
        or user["origin"] != "github"
        or user["id"] != ADMIN_GITHUB_ID
    ):
        raise HTTPException(status_code=401)
