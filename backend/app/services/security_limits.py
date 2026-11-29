import ipaddress
from hashlib import sha256
from math import ceil
from time import time

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.security_limits import (
    LLMUsageCounter,
    RateLimitCounter,
    SessionTurnQuota,
    utc_now,
)
from starlette.requests import Request


def _insert_for_dialect(db: Session, model):
    dialect_name = db.get_bind().dialect.name
    if dialect_name == "sqlite":
        return sqlite_insert(model)
    if dialect_name == "postgresql":
        return postgresql_insert(model)
    raise RuntimeError(
        f"Persistent security counters do not support database dialect {dialect_name!r}."
    )


def _counter_key(scope: str, subject: str) -> str:
    return sha256(f"{scope}:{subject}".encode("utf-8")).hexdigest()


def window_counter_diagnostic(
    db: Session,
    *,
    scope: str,
    subject: str,
) -> tuple[str, int | None, int | None]:
    bucket_key = _counter_key(scope, subject)
    row = db.execute(
        select(RateLimitCounter.count, RateLimitCounter.window_expires_at).where(
            RateLimitCounter.bucket_key == bucket_key
        )
    ).one_or_none()
    database_url = db.get_bind().url
    database_fingerprint = sha256(
        f"{database_url.host or 'local'}:{database_url.database or ''}".encode(
            "utf-8"
        )
    ).hexdigest()[:16]
    return (
        database_fingerprint,
        row[0] if row else None,
        row[1] if row else None,
    )


def client_ip_for_request(request: Request, config: Settings) -> str:
    peer_ip = request.client.host if request.client else "unknown"
    if request.scope.get("state", {}).get("formai_gateway_authenticated"):
        gateway_client_ip = request.headers.get("x-formai-client-ip", "").strip()
        try:
            return str(ipaddress.ip_address(gateway_client_ip))
        except ValueError:
            pass

    try:
        peer = ipaddress.ip_address(peer_ip)
    except ValueError:
        return peer_ip

    trusted = False
    for configured in config.trusted_proxy_ips.split(","):
        candidate = configured.strip()
        if not candidate:
            continue
        network = ipaddress.ip_network(candidate, strict=False)
        if peer in network:
            trusted = True
            break
    if trusted:
        forwarded_ip = request.headers.get(config.trusted_proxy_header, "").strip()
        try:
            return str(ipaddress.ip_address(forwarded_ip))
        except ValueError:
            pass
    return str(peer)


def reserve_window_counter(
    db: Session,
    *,
    scope: str,
    subject: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int]:
    now = int(time())
    bucket_key = _counter_key(scope, subject)
    db.execute(
        delete(RateLimitCounter).where(RateLimitCounter.window_expires_at <= now)
    )
    insert = _insert_for_dialect(db, RateLimitCounter).values(
        bucket_key=bucket_key,
        window_expires_at=now + window_seconds,
        count=1,
    )
    expired = RateLimitCounter.window_expires_at <= now
    statement = insert.on_conflict_do_update(
        index_elements=[RateLimitCounter.bucket_key],
        set_={
            "window_expires_at": case(
                (expired, now + window_seconds),
                else_=RateLimitCounter.window_expires_at,
            ),
            "count": case(
                (expired, 1),
                else_=RateLimitCounter.count + 1,
            ),
        },
        where=or_(expired, RateLimitCounter.count < limit),
    )
    result = db.execute(statement.returning(RateLimitCounter.bucket_key))
    allowed = result.scalar_one_or_none() is not None
    if allowed:
        db.commit()
        return True, 0

    window_expiration = db.scalar(
        select(RateLimitCounter.window_expires_at).where(
            RateLimitCounter.bucket_key == bucket_key
        )
    )
    db.rollback()
    retry_after = max(1, ceil((window_expiration or now) - now))
    return False, retry_after


def reserve_conversation_capacity(
    db: Session,
    *,
    session_id: str,
    session_turn_limit: int,
    global_call_limit: int,
    global_period_seconds: int,
) -> tuple[str | None, int]:
    now = int(time())
    global_insert = _insert_for_dialect(db, LLMUsageCounter).values(
        counter_id="global",
        window_started_at=now,
        call_count=1,
    )
    global_expired = (
        LLMUsageCounter.window_started_at <= now - global_period_seconds
    )
    global_statement = global_insert.on_conflict_do_update(
        index_elements=[LLMUsageCounter.counter_id],
        set_={
            "window_started_at": case(
                (global_expired, now),
                else_=LLMUsageCounter.window_started_at,
            ),
            "call_count": case(
                (global_expired, 1),
                else_=LLMUsageCounter.call_count + 1,
            ),
        },
        where=or_(
            global_expired,
            LLMUsageCounter.call_count < global_call_limit,
        ),
    )
    global_result = db.execute(global_statement)
    if global_result.rowcount != 1:
        window_start = db.scalar(
            select(LLMUsageCounter.window_started_at).where(
                LLMUsageCounter.counter_id == "global"
            )
        )
        db.rollback()
        retry_after = max(
            1,
            ceil((window_start or now) + global_period_seconds - now),
        )
        return "global_budget", retry_after

    session_insert = _insert_for_dialect(db, SessionTurnQuota).values(
        session_id=session_id,
        turn_count=1,
        updated_at=utc_now(),
    )
    session_statement = session_insert.on_conflict_do_update(
        index_elements=[SessionTurnQuota.session_id],
        set_={
            "turn_count": SessionTurnQuota.turn_count + 1,
            "updated_at": utc_now(),
        },
        where=SessionTurnQuota.turn_count < session_turn_limit,
    )
    session_result = db.execute(session_statement)
    if session_result.rowcount != 1:
        db.rollback()
        return "session_turn_quota", 0

    db.commit()
    return None, 0
