import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import Settings
from app.core.security import (
    SESSION_COOKIE_NAME,
    clear_session_cookies,
    create_session_credential,
    require_csrf_token,
    require_session_access,
    revoke_session_credential,
    rotate_csrf_token,
    set_session_cookies,
)
from app.schemas.session import (
    ConsentCreate,
    ConsentResponse,
    SessionCreate,
    SessionCreateResponse,
    SessionResetResponse,
    SessionResponse,
    SessionUpdate,
)
from app.services.application_service import get_session_or_404
from app.services.consent_service import get_latest_consent, record_consent
from app.services.session_service import (
    create_session,
    get_session,
    make_session_response,
    reset_session,
    update_session,
)
from app.services.security_limits import (
    client_ip_for_request,
    reserve_window_counter,
    window_counter_diagnostic,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])
logger = logging.getLogger(__name__)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


csrf_router = APIRouter(tags=["security"])


@csrf_router.get("/csrf")
def issue_csrf_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    config: Settings = request.app.state.settings
    csrf_token = rotate_csrf_token(
        db,
        request.cookies.get(SESSION_COOKIE_NAME),
        request.cookies.get("formai_csrf"),
    )
    set_session_cookies(response, config, csrf_token=csrf_token)
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": csrf_token}


@router.post(
    "",
    response_model=SessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_session(
    request: SessionCreate,
    response: Response,
    http_request: Request,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
) -> SessionCreateResponse:
    require_csrf_token(http_request)
    client_ip = client_ip_for_request(http_request, config)
    allowed, retry_after = reserve_window_counter(
        db,
        scope="session_creation",
        subject=client_ip,
        limit=config.session_creation_rate_limit,
        window_seconds=config.session_creation_rate_window_seconds,
    )
    if not allowed:
        database_fingerprint, counter_count, window_expires_at = (
            window_counter_diagnostic(
                db,
                scope="session_creation",
                subject=client_ip,
            )
        )
        logger.warning(
            "session_creation_rate_limited "
            "database_fingerprint=%s counter_count=%s window_expires_at=%s "
            "retry_after=%s",
            database_fingerprint,
            counter_count,
            window_expires_at,
            retry_after,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "session_creation_rate_limited",
                "message": "Too many new sessions were started. Please wait and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    session = create_session(db, request)
    csrf_token = http_request.headers["X-CSRF-Token"]
    session_token = create_session_credential(db, session.id, csrf_token)
    set_session_cookies(response, config, session_token, csrf_token)
    return SessionCreateResponse(
        **make_session_response(session).model_dump(),
        csrf_token=csrf_token,
    )

@router.get(
    "/{session_id}",
    response_model=SessionResponse,
    dependencies=[Depends(require_session_access)],
)
def read_session(session_id: str, db: Session = Depends(get_db)) -> SessionResponse:
    return make_session_response(get_session(db, session_id))


@router.patch(
    "/{session_id}",
    response_model=SessionResponse,
    dependencies=[Depends(require_session_access)],
)
def patch_session(
    session_id: str,
    request: SessionUpdate,
    db: Session = Depends(get_db),
) -> SessionResponse:
    session = get_session(db, session_id)
    return make_session_response(update_session(db, session, request))


@router.post(
    "/{session_id}/reset",
    response_model=SessionResetResponse,
    dependencies=[Depends(require_session_access)],
)
def post_session_reset(
    session_id: str,
    response: Response,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
) -> SessionResetResponse:
    session = get_session(db, session_id)
    reset_session(db, session)
    clear_session_cookies(response, config)
    return SessionResetResponse()


@router.post(
    "/{session_id}/consent",
    response_model=ConsentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_session_access)],
)
def post_consent(
    session_id: str,
    request: ConsentCreate,
    response: Response,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
) -> ConsentResponse:
    session = get_session_or_404(db, session_id)
    consent = record_consent(db, session, request.consent_given, config)
    if not request.consent_given:
        revoke_session_credential(db, session.id)
        clear_session_cookies(response, config)
    return ConsentResponse.model_validate(consent)


@router.get(
    "/{session_id}/consent",
    response_model=ConsentResponse,
    dependencies=[Depends(require_session_access)],
)
def read_consent(session_id: str, db: Session = Depends(get_db)) -> ConsentResponse:
    session = get_session_or_404(db, session_id)
    return ConsentResponse.model_validate(get_latest_consent(db, session))
