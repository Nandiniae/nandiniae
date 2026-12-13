from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import *
from app.routers.auth import CurrentUser, hash_passphrase, require_admin, require_user

router = APIRouter()


class GuestResponse(BaseModel):
    guest_id: int
    name: str


class InvitationResponse(BaseModel):
    invitation_id: int
    guest: GuestResponse
    reply: int | None = None
    dietary_prefs: int | None = None
    free_text: str | None = None


class EventResponse(BaseModel):
    event_id: int
    name: str
    invitations: list[InvitationResponse]


class MyInvitationResponse(BaseModel):
    invitation_id: int
    reply: int | None = None
    dietary_prefs: int | None = None
    free_text: str | None = None


class GuestEventResponse(BaseModel):
    """Was ein Gast von einem Event sieht: nur seine eigene Einladung."""

    event_id: int
    name: str
    invitation: MyInvitationResponse


class GuestRequest(BaseModel):
    name: str
    passphrase: str


class InvitationRequest(BaseModel):
    guest: GuestRequest | int
    event_id: int
    reply: int | None = None
    dietary_prefs: int | None = None
    free_text: str | None = None


class EventInvitationRequest(BaseModel):
    guest: GuestRequest | int
    reply: int | None = None
    dietary_prefs: int | None = None
    free_text: str | None = None


class EventRequest(BaseModel):
    name: str
    # TODO datetime
    invitations: list[EventInvitationRequest] | None = None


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


@router.get("/get/{event_id}", response_model=EventResponse | GuestEventResponse)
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
    return GuestEventResponse(
        event_id=event.event_id,
        name=event.name,
        invitation=MyInvitationResponse.model_validate(invitation, from_attributes=True),
    )


@router.post("", response_model=EventResponse, dependencies=[Depends(require_admin)])
def create_event(event_request: EventRequest, session: Session = Depends(get_session)):
    with _conflict_as_409(session):
        event = Event(name=event_request.name)
        session.add(event)
        session.flush()
        for invitation in event_request.invitations or []:
            guest = _resolve_guest(session, invitation.guest)
            session.add(
                Invitation(
                    guest_id=guest.guest_id,
                    event_id=event.event_id,
                    **invitation.model_dump(include=INVITATION_FIELDS),
                )
            )
        session.commit()
    session.refresh(event)
    return event


@router.post("/invitation", response_model=InvitationResponse, dependencies=[Depends(require_admin)])
def create_invitation(invitation_request: InvitationRequest, session: Session = Depends(get_session)):
    with _conflict_as_409(session):
        _get_or_404(session, Event, invitation_request.event_id)
        guest = _resolve_guest(session, invitation_request.guest)
        invitation = Invitation(
            guest_id=guest.guest_id,
            event_id=invitation_request.event_id,
            **invitation_request.model_dump(include=INVITATION_FIELDS),
        )
        session.add(invitation)
        session.commit()
    return invitation


@router.post("/guest", response_model=GuestResponse, dependencies=[Depends(require_admin)])
def create_guest(guest_request: GuestRequest, session: Session = Depends(get_session)):
    guest = Guest(passphrase_hash=hash_passphrase(guest_request.passphrase), name=guest_request.name)
    session.add(guest)
    with _conflict_as_409(session):
        session.commit()
    return guest
