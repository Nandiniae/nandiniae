from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Guest(Base):
    __tablename__ = "guest"

    guest_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    passphrase_hash: Mapped[str] = mapped_column(Text, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    session_version: Mapped[int] = mapped_column(default=1, server_default="1")


class Event(Base):
    __tablename__ = "event"

    event_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    name: Mapped[str] = mapped_column(String)

    invitations: Mapped[list["Invitation"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        default_factory=list,
        init=False,
        repr=False,
    )


class Invitation(Base):
    __tablename__ = "invitation"
    __table_args__ = (UniqueConstraint("guest_id", "event_id"),)

    invitation_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guest.guest_id", ondelete="CASCADE"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.event_id", ondelete="CASCADE"), index=True)
    reply: Mapped[int | None] = mapped_column(default=None)
    dietary_prefs: Mapped[int | None] = mapped_column(default=None)
    free_text: Mapped[str | None] = mapped_column(String, default=None)

    guest: Mapped[Guest] = relationship(init=False, repr=False)
    event: Mapped[Event] = relationship(back_populates="invitations", init=False, repr=False)
