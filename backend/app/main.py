from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.config import SESSION_SECRET
from app.routers import auth, event, wol

app = FastAPI(
    title="nandiniae.de",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    https_only=True,
    same_site="lax",
    max_age=60 * 60 * 24 * 7,
)

app.include_router(wol.router, prefix="/api/wol", tags=["wol"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(event.router, prefix="/api/event", tags=["events"])
