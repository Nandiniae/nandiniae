import base64
import binascii
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import notify
from app.database import get_session
from app.models import DietaryPrefs, Event, Guest, Invitation, Reply
from app.routers.auth import CurrentUser, hash_passphrase, require_admin, require_user

router = APIRouter()

FreeText = Annotated[str, Field(max_length=2000)]
# Namen ohne Leerzeichen am Rand und nie leer
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Passphrasen bleiben unverändert (der Login vergleicht exakt) und brauchen mindestens 16 Zeichen
Passphrase = Annotated[str, Field(min_length=16)]

# ---- Icons ----

ICON_MAX_BYTES = 256 * 1024


def icon_media_type(data: bytes) -> str | None:
    """Erkennt das Bildformat an den ersten Bytes; None für alles andere."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _check_icon(value: str) -> str:
    # Data-URLs ("data:image/png;base64,...") direkt aus dem Browser sind auch erlaubt
    if value.startswith("data:"):
        value = value.partition(",")[2]
    try:
        data = base64.b64decode(value, validate=True)
    except binascii.Error as e:
        raise ValueError("icon must be base64 encoded") from e
    if len(data) > ICON_MAX_BYTES:
        raise ValueError(f"icon must be at most {ICON_MAX_BYTES // 1024} KiB")
    if icon_media_type(data) is None:
        raise ValueError("icon must be a PNG, JPEG, WebP or GIF image")
    return value


IconData = Annotated[
    str,
    Field(description="Base64 (oder Data-URL) eines PNG/JPEG/WebP/GIF, höchstens 256 KiB"),
    AfterValidator(_check_icon),
]


def _set_icon(obj: Guest | Event, value: str | None) -> None:
    """Setzt oder entfernt (None) das Icon; die neue Version macht alte URLs im Browser-Cache ungültig."""
    if value is None:
        obj.icon = None
        obj.icon_version = None
    else:
        obj.icon = base64.b64decode(value)
        obj.icon_version = time.time_ns() // 1_000_000


def _icon_response(data: bytes | None) -> Response:
    if data is None:
        raise HTTPException(status_code=404, detail="No icon")
    # Die URL enthält ?v=icon_version, daher darf der Browser für immer cachen
    return Response(
        content=data,
        media_type=icon_media_type(data),
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


# ---- Schemas ----


class ResponseModel(BaseModel):
    # Felder mit Default sind in Antworten trotzdem immer da -> im OpenAPI-Schema "required"
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class GuestResponse(ResponseModel):
    guest_id: int
    name: str
    # None = kein Icon; sonst /api/event/guest/{guest_id}/icon?v={icon_version}
    icon_version: int | None = None


class InvitationResponse(ResponseModel):
    invitation_id: int
    guest: GuestResponse
    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: str | None = None
    is_host: bool = False


class EventResponse(ResponseModel):
    """Alles über ein Event: für den Admin und die Hosts des Events."""

    view: Literal["full"] = "full"
    event_id: int
    name: str
    starts_at: datetime
    location: str | None = None
    description: str | None = None
    # None = kein Icon; sonst /api/event/{event_id}/icon?v={icon_version}
    icon_version: int | None = None
    replies_open: bool
    invitations: list[InvitationResponse]


class GuestInvitationResponse(ResponseModel):
    """Was ein Gast von den Einladungen der anderen sieht: Name, Icon, Zu-/Absage, Essen und wer Host ist."""

    guest: GuestResponse
    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    is_host: bool = False


class GuestEventResponse(ResponseModel):
    """Was ein Gast von einem Event sieht: seine eigene Einladung komplett, von allen anderen weniger."""

    view: Literal["guest"] = "guest"
    event_id: int
    name: str
    starts_at: datetime
    location: str | None = None
    description: str | None = None
    icon_version: int | None = None
    # False, sobald das Event begonnen hat: dann kann der Gast seine Einladung nicht mehr ändern
    replies_open: bool
    invitation: InvitationResponse
    invitations: list[GuestInvitationResponse]


class GuestRequest(BaseModel):
    name: Name
    passphrase: Passphrase
    icon: IconData | None = None


class InvitationRequest(BaseModel):
    guest: GuestRequest | int
    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: FreeText | None = None
    # nur der Admin darf Hosts festlegen
    is_host: bool = False


class EventRequest(BaseModel):
    name: Name
    starts_at: AwareDatetime
    location: str | None = None
    description: str | None = None
    icon: IconData | None = None
    invitations: list[InvitationRequest] | None = None


class InvitationUpdateRequest(BaseModel):
    """Nur mitgeschickte Felder werden geändert; explizites null setzt ein Feld zurück (außer is_host)."""

    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: FreeText | None = None
    # nur der Admin
    is_host: bool | None = None

    @model_validator(mode="after")
    def _is_host_not_null(self):
        if "is_host" in self.model_fields_set and self.is_host is None:
            raise ValueError("is_host must not be null")
        return self


class EventUpdateRequest(BaseModel):
    """Nur mitgeschickte Felder werden geändert; location, description und icon lassen sich mit null leeren."""

    name: Name | None = None
    starts_at: AwareDatetime | None = None
    location: str | None = None
    description: str | None = None
    icon: IconData | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self):
        for field in ("name", "starts_at"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class GuestUpdateRequest(BaseModel):
    """name und passphrase: null ändert nichts. icon: explizites null entfernt das Icon."""

    name: Name | None = None
    passphrase: Passphrase | None = None
    icon: IconData | None = None


class GuestSelfUpdateRequest(BaseModel):
    """Was Gäste an sich selbst ändern dürfen. icon: explizites null entfernt das Icon."""

    name: Name | None = None
    icon: IconData | None = None

    @model_validator(mode="after")
    def _name_not_null(self):
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name must not be null")
        return self


INVITATION_FIELDS = {"reply", "dietary_prefs", "free_text"}


# ---- Helfer ----


def _get_or_404(session: Session, model, pk: int):
    obj = session.get(model, pk)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} {pk} not found")
    return obj


def _is_host(session: Session, user: CurrentUser, event_id: int | None = None) -> bool:
    """Ist der Gast Host dieses Events (bzw. mit event_id=None: irgendeines Events)?"""
    if user.is_admin:
        return False
    query = select(Invitation.invitation_id).where(
        Invitation.guest_id == user.guest.guest_id, Invitation.is_host.is_(True)
    )
    if event_id is not None:
        query = query.where(Invitation.event_id == event_id)
    return session.scalar(query.limit(1)) is not None


def _can_manage(session: Session, user: CurrentUser, event_id: int) -> bool:
    return user.is_admin or _is_host(session, user, event_id)


def _require_manager(session: Session, user: CurrentUser, event_id: int) -> Event:
    """Admin oder Host des Events, sonst 403. Gibt das Event zurück."""
    # Rechte zuerst prüfen, damit Gäste nicht über 404/403 herausfinden, welche Event-IDs es gibt
    if not _can_manage(session, user, event_id):
        raise HTTPException(status_code=403, detail="Only the admin and the event's hosts may do this")
    return _get_or_404(session, Event, event_id)


def _resolve_guest(session: Session, guest: GuestRequest | int) -> Guest:
    if isinstance(guest, int):
        return _get_or_404(session, Guest, guest)
    new_guest = Guest(passphrase_hash=hash_passphrase(guest.passphrase), name=guest.name)
    if guest.icon is not None:
        _set_icon(new_guest, guest.icon)
    session.add(new_guest)
    session.flush()
    return new_guest


def _add_invitations(
    session: Session, event_id: int, requests: list[InvitationRequest], user: CurrentUser
) -> list[Invitation]:
    if not user.is_admin and any(request.is_host for request in requests):
        raise HTTPException(status_code=403, detail="Only the admin may choose hosts")
    invitations = []
    for request in requests:
        guest = _resolve_guest(session, request.guest)
        invitation = Invitation(
            guest_id=guest.guest_id,
            event_id=event_id,
            is_host=request.is_host,
            **request.model_dump(include=INVITATION_FIELDS),
        )
        session.add(invitation)
        invitations.append(invitation)
    return invitations


def _guest_view(event: Event, invitation: Invitation) -> GuestEventResponse:
    return GuestEventResponse(
        event_id=event.event_id,
        name=event.name,
        starts_at=event.starts_at,
        location=event.location,
        description=event.description,
        icon_version=event.icon_version,
        replies_open=event.replies_open,
        invitation=InvitationResponse.model_validate(invitation, from_attributes=True),
        invitations=[
            GuestInvitationResponse.model_validate(inv, from_attributes=True) for inv in event.invitations
        ],
    )


def _full_view(event: Event) -> EventResponse:
    return EventResponse.model_validate(event, from_attributes=True)


@contextmanager
def _conflict_as_409(session: Session):
    """Rollt bei Unique-Verletzungen zurück und antwortet mit 409 statt 500."""
    try:
        yield
    except IntegrityError as e:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Passphrase already in use or guest already invited"
        ) from e


# ---- Routen ----


@router.get("/list", response_model=list[EventResponse], dependencies=[Depends(require_admin)])
def get_events(like_event_name: str | None = None, session: Session = Depends(get_session)):
    query = select(Event).order_by(Event.starts_at)
    if like_event_name:
        query = query.where(Event.name.like(like_event_name))
    return [_full_view(event) for event in session.scalars(query)]


@router.get("/mine", response_model=list[GuestEventResponse])
def get_my_events(user: CurrentUser = Depends(require_user)):
    """Alle Events, zu denen der eingeloggte Gast eingeladen ist (für den Admin leer)."""
    if user.is_admin:
        return []
    invitations = sorted(user.guest.invitations, key=lambda inv: inv.event.starts_at)
    return [_guest_view(inv.event, inv) for inv in invitations]


@router.post("", response_model=EventResponse, dependencies=[Depends(require_admin)])
def create_event(event_request: EventRequest, session: Session = Depends(get_session)):
    with _conflict_as_409(session):
        event = Event(**event_request.model_dump(exclude={"invitations", "icon"}))
        if event_request.icon is not None:
            _set_icon(event, event_request.icon)
        session.add(event)
        session.flush()
        _add_invitations(session, event.event_id, event_request.invitations or [], CurrentUser(is_admin=True))
        session.commit()
    session.refresh(event)
    return _full_view(event)


@router.post("/{event_id}/invitations", response_model=list[InvitationResponse])
def add_invitations(
    event_id: int,
    requests: list[InvitationRequest],
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Lädt mehrere (bestehende oder neue) Gäste auf einmal ein. Admin und Hosts des Events."""
    with _conflict_as_409(session):
        _require_manager(session, user, event_id)
        invitations = _add_invitations(session, event_id, requests, user)
        session.commit()
    return invitations


@router.get("/guest/list", response_model=list[GuestResponse])
def get_guests(
    like_guest_name: str | None = None,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Alle Gäste. Für den Admin und alle, die irgendwo Host sind (zum Einladen)."""
    if not user.is_admin and not _is_host(session, user):
        raise HTTPException(status_code=403, detail="Only the admin and hosts may list guests")
    query = select(Guest).order_by(Guest.name)
    if like_guest_name:
        query = query.where(Guest.name.like(like_guest_name))
    return session.scalars(query).all()


@router.post("/guest", response_model=GuestResponse, dependencies=[Depends(require_admin)])
def create_guest(guest_request: GuestRequest, session: Session = Depends(get_session)):
    guest = Guest(passphrase_hash=hash_passphrase(guest_request.passphrase), name=guest_request.name)
    if guest_request.icon is not None:
        _set_icon(guest, guest_request.icon)
    session.add(guest)
    with _conflict_as_409(session):
        session.commit()
    return guest


@router.patch("/guest/me", response_model=GuestResponse)
def update_me(
    update: GuestSelfUpdateRequest,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Gäste ändern ihren eigenen Namen und ihr Icon."""
    if user.is_admin:
        raise HTTPException(status_code=403, detail="The admin has no guest profile")
    guest = session.get(Guest, user.guest.guest_id)
    if update.name is not None:
        guest.name = update.name
    if "icon" in update.model_fields_set:
        _set_icon(guest, update.icon)
    session.commit()
    return guest


@router.get("/guest/{guest_id}/icon", response_class=Response, dependencies=[Depends(require_user)])
def get_guest_icon(guest_id: int, session: Session = Depends(get_session)):
    return _icon_response(_get_or_404(session, Guest, guest_id).icon)


@router.patch("/invitation/{invitation_id}", response_model=InvitationResponse)
def update_invitation(
    invitation_id: int,
    update: InvitationUpdateRequest,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Gäste ändern ihre eigene Einladung, Hosts alle ihres Events, der Admin jede. is_host nur der Admin."""
    invitation = session.get(Invitation, invitation_id)
    is_own = invitation is not None and not user.is_admin and invitation.guest_id == user.guest.guest_id
    can_manage = invitation is not None and _can_manage(session, user, invitation.event_id)
    if invitation is None or not (is_own or can_manage):
        # 404 statt 403, damit Gäste nicht herausfinden, welche Einladungs-IDs es gibt
        raise HTTPException(status_code=404, detail=f"Invitation {invitation_id} not found")
    if "is_host" in update.model_fields_set and not user.is_admin:
        raise HTTPException(status_code=403, detail="Only the admin may choose hosts")
    if not can_manage and not invitation.event.replies_open:
        raise HTTPException(status_code=403, detail="Event has already started, replies are closed")
    old_reply = invitation.reply
    for field, value in update.model_dump(include=INVITATION_FIELDS, exclude_unset=True).items():
        setattr(invitation, field, value)
    if update.is_host is not None:
        invitation.is_host = update.is_host
    if is_own:
        # nur was Gäste selbst ändern, kommt in die Sammelmail an den Admin
        notify.record_reply_change(session, invitation, old_reply)
    session.commit()
    return invitation


@router.delete("/invitation/{invitation_id}", status_code=204)
def delete_invitation(
    invitation_id: int,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Admin: jede Einladung. Hosts: Einladungen ihres Events, außer die anderer Hosts."""
    invitation = session.get(Invitation, invitation_id)
    if invitation is None or not _can_manage(session, user, invitation.event_id):
        raise HTTPException(status_code=404, detail=f"Invitation {invitation_id} not found")
    if invitation.is_host and not user.is_admin:
        raise HTTPException(status_code=403, detail="Only the admin may remove hosts")
    session.delete(invitation)
    session.commit()
    return Response(status_code=204)


@router.patch("/guest/{guest_id}", response_model=GuestResponse, dependencies=[Depends(require_admin)])
def update_guest(guest_id: int, update: GuestUpdateRequest, session: Session = Depends(get_session)):
    guest = _get_or_404(session, Guest, guest_id)
    if update.name is not None:
        guest.name = update.name
    if update.passphrase is not None:
        guest.passphrase_hash = hash_passphrase(update.passphrase)
        # alte Sessions mit der vorherigen Passphrase ungültig machen
        guest.session_version += 1
    if "icon" in update.model_fields_set:
        _set_icon(guest, update.icon)
    with _conflict_as_409(session):
        session.commit()
    return guest


@router.delete("/guest/{guest_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_guest(guest_id: int, session: Session = Depends(get_session)):
    # Einladungen hängen per cascade="all, delete-orphan" am Gast
    session.delete(_get_or_404(session, Guest, guest_id))
    session.commit()
    return Response(status_code=204)


# Routen mit /{event_id} stehen am Ende, damit /list, /mine, /guest/... nicht als Event-ID gelesen werden
@router.get("/{event_id}", response_model=EventResponse | GuestEventResponse)
def get_event(
    event_id: int, session: Session = Depends(get_session), user: CurrentUser = Depends(require_user)
):
    """Admin und Hosts bekommen alles (view "full"), andere Gäste ihre Sicht (view "guest")."""
    if _can_manage(session, user, event_id):
        return _full_view(_get_or_404(session, Event, event_id))
    invitation = session.scalar(
        select(Invitation).where(Invitation.event_id == event_id, Invitation.guest_id == user.guest.guest_id)
    )
    if invitation is None:
        # 404 statt 403, damit Gäste nicht herausfinden, welche Event-IDs es gibt
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
    return _guest_view(invitation.event, invitation)


@router.get("/{event_id}/icon", response_class=Response)
def get_event_icon(
    event_id: int, session: Session = Depends(get_session), user: CurrentUser = Depends(require_user)
):
    if not user.is_admin:
        invited = session.scalar(
            select(Invitation.invitation_id).where(
                Invitation.event_id == event_id, Invitation.guest_id == user.guest.guest_id
            )
        )
        if invited is None:
            raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
    return _icon_response(_get_or_404(session, Event, event_id).icon)


@router.patch("/{event_id}", response_model=EventResponse)
def update_event(
    event_id: int,
    update: EventUpdateRequest,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Admin und Hosts des Events."""
    event = _require_manager(session, user, event_id)
    for field, value in update.model_dump(exclude_unset=True, exclude={"icon"}).items():
        setattr(event, field, value)
    if "icon" in update.model_fields_set:
        _set_icon(event, update.icon)
    session.commit()
    return _full_view(event)


@router.delete("/{event_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_event(event_id: int, session: Session = Depends(get_session)):
    # Einladungen hängen per cascade="all, delete-orphan" am Event
    session.delete(_get_or_404(session, Event, event_id))
    session.commit()
    return Response(status_code=204)
