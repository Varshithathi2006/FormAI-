from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.session import utc_now


class ApplicationDraft(Base):
    __tablename__ = "application_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    session_id: Mapped[str] = mapped_column(
        ForeignKey("application_sessions.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    form_type: Mapped[str] = mapped_column(String(40), default="savings_account")
    application_data: Mapped[dict[str, str | None]] = mapped_column(JSON, default=dict)
    confirmed_fields: Mapped[list[str]] = mapped_column(JSON, default=list)
    validation_status: Mapped[str] = mapped_column(String(24), default="incomplete")
    approval_status: Mapped[str] = mapped_column(String(24), default="not_approved")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    session: Mapped["ApplicationSession"] = relationship(back_populates="application")
