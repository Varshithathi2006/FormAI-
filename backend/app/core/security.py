import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.api.dependencies import get_db
from app.models.session_credential import SessionCredential


SESSION_COOKIE_NAME = "formai_session"
CSRF_COOKIE_NAME = "formai_csrf"
SESSION_COOKIE_MAX_AGE = 60 * 60 * 24 * 30


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create_session_credential(
    db: Session,
    session_id: str,
    csrf_token: str,
) -> str:
    raw_token = secrets.token_urlsafe(32)
    db.add(
        SessionCredential(
            session_id=session_id,
            token_hash=_digest(raw_token),
            csrf_token_hash=_digest(csrf_token),
            expires_at=datetime.now(timezone.utc)
            + timedelta(seconds=SESSION_COOKIE_MAX_AGE),
        )
    )
    db.commit()
    return raw_token


def rotate_csrf_token(
    db: Session,
    session_cookie: str | None,
    current_csrf_token: str | None,
) -> str:
    token = current_csrf_token or ""
    if session_cookie:
        credential = db.scalar(
            select(SessionCredential).where(
                SessionCredential.token_hash == _digest(session_cookie)
            )
        )
        if credential:
            if _is_expired(credential):
                db.delete(credential)
                db.commit()
                credential = None
        if credential:
            if token and secrets.compare_digest(
                credential.csrf_token_hash,
                _digest(token),
            ):
                return token
            token = secrets.token_urlsafe(32)
            credential.csrf_token_hash = _digest(token)
            db.commit()
            return token
    if not token:
        token = secrets.token_urlsafe(32)
    return token


def revoke_session_credential(db: Session, session_id: str) -> None:
    credential = db.get(SessionCredential, session_id)
    if credential:
        db.delete(credential)
        db.commit()


def _is_expired(credential: SessionCredential) -> bool:
    expiry = credential.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry <= datetime.now(timezone.utc)


def set_session_cookies(
    response: Response,
    config: Settings,
    session_token: str | None = None,
    csrf_token: str | None = None,
) -> None:
    cookie_options = {
        "path": "/api",
        "secure": config.session_cookie_secure,
        "samesite": config.session_cookie_samesite,
        "max_age": SESSION_COOKIE_MAX_AGE,
    }
    if session_token:
        response.set_cookie(
            SESSION_COOKIE_NAME,
            session_token,
            httponly=True,
            **cookie_options,
        )
    if csrf_token:
        response.set_cookie(
            CSRF_COOKIE_NAME,
            csrf_token,
            httponly=False,
            **cookie_options,
        )


def clear_session_cookies(response: Response, config: Settings) -> None:
    cookie_options = {
        "path": "/api",
        "secure": config.session_cookie_secure,
        "samesite": config.session_cookie_samesite,
    }
    response.delete_cookie(SESSION_COOKIE_NAME, **cookie_options)
    response.delete_cookie(CSRF_COOKIE_NAME, **cookie_options)


def require_session_access(
    session_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> None:
    session_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
    csrf_header = request.headers.get("X-CSRF-Token", "")
    credential = db.get(SessionCredential, session_id)
    if (
        not credential
        or not session_token
        or _is_expired(credential)
        or not secrets.compare_digest(credential.token_hash, _digest(session_token))
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "session_authentication_required",
                "message": "A valid session is required to access this resource.",
            },
        )
    if (
        not csrf_cookie
        or not csrf_header
        or not secrets.compare_digest(csrf_cookie, csrf_header)
        or not secrets.compare_digest(credential.csrf_token_hash, _digest(csrf_header))
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "csrf_validation_failed",
                "message": "This request could not be verified. Reload the page and try again.",
            },
        )


def require_csrf_token(request: Request) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_token = request.headers.get("X-CSRF-Token", "")
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "csrf_validation_failed",
                "message": "This request could not be verified. Reload the page and try again.",
            },
        )


def require_consent(consent_status: str) -> None:
    if consent_status != "granted":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "consent_required",
                "message": "Current consent is required before using this feature.",
            },
        )
