from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ApplicationSession(Base):
    __tablename__ = "application_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    selected_language: Mapped[str] = mapped_column(String(8), default="en", index=True)
    consent_status: Mapped[str] = mapped_column(String(16), default="pending")
    session_status: Mapped[str] = mapped_column(String(16), default="active")
    current_stage: Mapped[str] = mapped_column(String(32), default="CONSENT_PENDING")

    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )
    consents: Mapped[list["ConsentRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )
    application: Mapped["ApplicationDraft | None"] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )
