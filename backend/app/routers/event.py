from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import DietaryPrefs, Event, Guest, Invitation, Reply
from app.routers.auth import CurrentUser, hash_passphrase, require_admin, require_user

router = APIRouter()

FreeText = Annotated[str, Field(max_length=2000)]
# Namen ohne Leerzeichen am Rand und nie leer
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Passphrasen bleiben unverändert (der Login vergleicht exakt) und brauchen mindestens 16 Zeichen
Passphrase = Annotated[str, Field(min_length=16)]


class GuestResponse(BaseModel):
    guest_id: int
    name: str


class InvitationResponse(BaseModel):
    invitation_id: int
    guest: GuestResponse
    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: str | None = None


class EventResponse(BaseModel):
    event_id: int
    name: str
    starts_at: datetime
    location: str | None = None
    description: str | None = None
    invitations: list[InvitationResponse]


class GuestInvitationResponse(BaseModel):
    """Was ein Gast von den Einladungen der anderen sieht: Name und Zu-/Absage."""

    guest: GuestResponse
    reply: Reply | None = None


class GuestEventResponse(BaseModel):
    """Was ein Gast von einem Event sieht: seine eigene Einladung komplett, von allen anderen nur die Antwort."""

    event_id: int
    name: str
    starts_at: datetime
    location: str | None = None
    description: str | None = None
    # False, sobald das Event begonnen hat: dann kann der Gast seine Einladung nicht mehr ändern
    replies_open: bool
    invitation: InvitationResponse
    invitations: list[GuestInvitationResponse]


class GuestRequest(BaseModel):
    name: Name
    passphrase: Passphrase


class InvitationRequest(BaseModel):
    guest: GuestRequest | int
    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: FreeText | None = None


class EventRequest(BaseModel):
    name: Name
    starts_at: AwareDatetime
    location: str | None = None
    description: str | None = None
    invitations: list[InvitationRequest] | None = None


class InvitationUpdateRequest(BaseModel):
    """Nur mitgeschickte Felder werden geändert; explizites null setzt ein Feld zurück."""

    reply: Reply | None = None
    dietary_prefs: DietaryPrefs | None = None
    free_text: FreeText | None = None


class EventUpdateRequest(BaseModel):
    """Nur mitgeschickte Felder werden geändert; location und description lassen sich mit null leeren."""

    name: Name | None = None
    starts_at: AwareDatetime | None = None
    location: str | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _required_fields_not_null(self):
        for field in ("name", "starts_at"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class GuestUpdateRequest(BaseModel):
    name: Name | None = None
    passphrase: Passphrase | None = None


INVITATION_FIELDS = {"reply", "dietary_prefs", "free_text"}


def _get_or_404(session: Session, model, pk: int):
    obj = session.get(model, pk)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"{model.__name__} {pk} not found")
    return obj


def _resolve_guest(session: Session, guest: GuestRequest | int) -> Guest:
    if isinstance(guest, int):
        return _get_or_404(session, Guest, guest)
    new_guest = Guest(passphrase_hash=hash_passphrase(guest.passphrase), name=guest.name)
    session.add(new_guest)
    session.flush()
    return new_guest


def _add_invitations(session: Session, event_id: int, requests: list[InvitationRequest]) -> list[Invitation]:
    invitations = []
    for request in requests:
        guest = _resolve_guest(session, request.guest)
        invitation = Invitation(
            guest_id=guest.guest_id,
            event_id=event_id,
            **request.model_dump(include=INVITATION_FIELDS),
        )
        session.add(invitation)
        invitations.append(invitation)
    return invitations


def _replies_open(event: Event) -> bool:
    """Gäste können antworten, bis das Event beginnt."""
    return datetime.now(UTC) < event.starts_at


def _guest_view(event: Event, invitation: Invitation) -> GuestEventResponse:
    return GuestEventResponse(
        event_id=event.event_id,
        name=event.name,
        starts_at=event.starts_at,
        location=event.location,
        description=event.description,
        replies_open=_replies_open(event),
        invitation=InvitationResponse.model_validate(invitation, from_attributes=True),
        invitations=[
            GuestInvitationResponse.model_validate(inv, from_attributes=True) for inv in event.invitations
        ],
    )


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


@router.get("/list", response_model=list[EventResponse], dependencies=[Depends(require_admin)])
def get_events(like_event_name: str | None = None, session: Session = Depends(get_session)):
    query = select(Event)
    if like_event_name:
        query = query.where(Event.name.like(like_event_name))
    return session.scalars(query).all()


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
        event = Event(**event_request.model_dump(exclude={"invitations"}))
        session.add(event)
        session.flush()
        _add_invitations(session, event.event_id, event_request.invitations or [])
        session.commit()
    session.refresh(event)
    return event


@router.post(
    "/{event_id}/invitations",
    response_model=list[InvitationResponse],
    dependencies=[Depends(require_admin)],
)
def add_invitations(
    event_id: int, requests: list[InvitationRequest], session: Session = Depends(get_session)
):
    """Lädt mehrere (bestehende oder neue) Gäste auf einmal zu einem bestehenden Event ein."""
    with _conflict_as_409(session):
        _get_or_404(session, Event, event_id)
        invitations = _add_invitations(session, event_id, requests)
        session.commit()
    return invitations


@router.get("/guest/list", response_model=list[GuestResponse], dependencies=[Depends(require_admin)])
def get_guests(like_guest_name: str | None = None, session: Session = Depends(get_session)):
    query = select(Guest).order_by(Guest.name)
    if like_guest_name:
        query = query.where(Guest.name.like(like_guest_name))
    return session.scalars(query).all()


@router.post("/guest", response_model=GuestResponse, dependencies=[Depends(require_admin)])
def create_guest(guest_request: GuestRequest, session: Session = Depends(get_session)):
    guest = Guest(passphrase_hash=hash_passphrase(guest_request.passphrase), name=guest_request.name)
    session.add(guest)
    with _conflict_as_409(session):
        session.commit()
    return guest


@router.patch("/invitation/{invitation_id}", response_model=InvitationResponse)
def update_invitation(
    invitation_id: int,
    update: InvitationUpdateRequest,
    session: Session = Depends(get_session),
    user: CurrentUser = Depends(require_user),
):
    """Gäste dürfen nur ihre eigene Einladung ändern, der Admin jede."""
    invitation = session.get(Invitation, invitation_id)
    if invitation is None or (not user.is_admin and invitation.guest_id != user.guest.guest_id):
        # 404 statt 403, damit Gäste nicht herausfinden, welche Einladungs-IDs es gibt
        raise HTTPException(status_code=404, detail=f"Invitation {invitation_id} not found")
    if not user.is_admin and not _replies_open(invitation.event):
        raise HTTPException(status_code=403, detail="Event has already started, replies are closed")
    for field, value in update.model_dump(include=INVITATION_FIELDS, exclude_unset=True).items():
        setattr(invitation, field, value)
    session.commit()
    return invitation


@router.delete("/invitation/{invitation_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_invitation(invitation_id: int, session: Session = Depends(get_session)):
    session.delete(_get_or_404(session, Invitation, invitation_id))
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
    event = _get_or_404(session, Event, event_id)
    if user.is_admin:
        return event
    invitation = session.scalar(
        select(Invitation).where(Invitation.event_id == event_id, Invitation.guest_id == user.guest.guest_id)
    )
    if invitation is None:
        # 404 statt 403, damit Gäste nicht herausfinden, welche Event-IDs es gibt
        raise HTTPException(status_code=404, detail=f"Event {event_id} not found")
    return _guest_view(event, invitation)


@router.patch("/{event_id}", response_model=EventResponse, dependencies=[Depends(require_admin)])
def update_event(event_id: int, update: EventUpdateRequest, session: Session = Depends(get_session)):
    event = _get_or_404(session, Event, event_id)
    for field, value in update.model_dump(exclude_unset=True).items():
        setattr(event, field, value)
    session.commit()
    return event


@router.delete("/{event_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_event(event_id: int, session: Session = Depends(get_session)):
    # Einladungen hängen per cascade="all, delete-orphan" am Event
    session.delete(_get_or_404(session, Event, event_id))
    session.commit()
    return Response(status_code=204)
