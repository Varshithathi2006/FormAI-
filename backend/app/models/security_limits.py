from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RateLimitCounter(Base):
    __tablename__ = "rate_limit_counters"

    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_expires_at: Mapped[int] = mapped_column(Integer, index=True)
    count: Mapped[int] = mapped_column(Integer)


class SessionTurnQuota(Base):
    __tablename__ = "session_turn_quotas"

    session_id: Mapped[str] = mapped_column(
        ForeignKey("application_sessions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class LLMUsageCounter(Base):
    __tablename__ = "llm_usage_counters"

    counter_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    window_started_at: Mapped[int] = mapped_column(Integer)
    call_count: Mapped[int] = mapped_column(Integer)
