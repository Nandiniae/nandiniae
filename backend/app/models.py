from datetime import UTC, datetime
from enum import IntEnum

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, Text, TypeDecorator, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NamedIntEnum(IntEnum):
    """IntEnum, dessen Membernamen als x-enum-varnames in der OpenAPI-Spec landen (orval baut daraus die TS-Namen)."""

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema, handler):
        json_schema = handler.resolve_ref_schema(handler(core_schema))
        json_schema["x-enum-varnames"] = [member.name for member in cls]
        return json_schema


class Reply(NamedIntEnum):
    DECLINED = -1
    MAYBE = 0
    ACCEPTED = 1


class DietaryPrefs(NamedIntEnum):
    OMNIVORE = 0
    VEGETARIAN = 1
    VEGAN = 2


class UTCDateTime(TypeDecorator):
    """Speichert Zeitpunkte als naives UTC (SQLite kennt keine Zeitzonen) und gibt sie mit tzinfo=UTC zurück."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("UTCDateTime needs a timezone-aware datetime")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


class Guest(Base):
    __tablename__ = "guest"

    guest_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    passphrase_hash: Mapped[str] = mapped_column(Text, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    session_version: Mapped[int] = mapped_column(default=1, server_default="1")
    # Bild als Bytes (PNG/JPEG/WebP/GIF); deferred, damit Listen es nicht mitladen.
    # icon_version zählt bei jeder Änderung hoch (Cache-Busting im Frontend), None = kein Icon.
    icon: Mapped[bytes | None] = mapped_column(LargeBinary, default=None, deferred=True, repr=False)
    icon_version: Mapped[int | None] = mapped_column(default=None)

    invitations: Mapped[list["Invitation"]] = relationship(
        back_populates="guest",
        cascade="all, delete-orphan",
        passive_deletes=True,
        default_factory=list,
        init=False,
        repr=False,
    )


class Event(Base):
    __tablename__ = "event"

    event_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    name: Mapped[str] = mapped_column(String)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime)
    location: Mapped[str | None] = mapped_column(String, default=None)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    icon: Mapped[bytes | None] = mapped_column(LargeBinary, default=None, deferred=True, repr=False)
    icon_version: Mapped[int | None] = mapped_column(default=None)

    invitations: Mapped[list["Invitation"]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        default_factory=list,
        init=False,
        repr=False,
    )

    @property
    def replies_open(self) -> bool:
        """Gäste können antworten, bis das Event beginnt."""
        return datetime.now(UTC) < self.starts_at


class Invitation(Base):
    __tablename__ = "invitation"
    __table_args__ = (UniqueConstraint("guest_id", "event_id"),)

    invitation_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    guest_id: Mapped[int] = mapped_column(ForeignKey("guest.guest_id", ondelete="CASCADE"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.event_id", ondelete="CASCADE"), index=True)
    # Werte siehe Reply / DietaryPrefs; in der DB bleiben es einfache Integer
    reply: Mapped[int | None] = mapped_column(default=None)
    dietary_prefs: Mapped[int | None] = mapped_column(default=None)
    free_text: Mapped[str | None] = mapped_column(String, default=None)
    # Hosts sehen und bearbeiten alles an ihrem Event; nur der Admin legt fest, wer Host ist
    is_host: Mapped[bool] = mapped_column(default=False, server_default="0")

    guest: Mapped[Guest] = relationship(back_populates="invitations", init=False, repr=False)
    event: Mapped[Event] = relationship(back_populates="invitations", init=False, repr=False)


class ReplyChange(Base):
    """Noch nicht per Mail gemeldete Änderung einer Zu-/Absage; wird nach dem Versand gelöscht."""

    __tablename__ = "reply_change"

    reply_change_id: Mapped[int] = mapped_column(primary_key=True, init=False)
    invitation_id: Mapped[int] = mapped_column(
        ForeignKey("invitation.invitation_id", ondelete="CASCADE"), index=True
    )
    old_reply: Mapped[int | None]
    new_reply: Mapped[int | None]
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime)

    invitation: Mapped[Invitation] = relationship(init=False, repr=False)
