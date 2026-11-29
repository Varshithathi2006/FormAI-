import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.security import require_consent, require_session_access
from app.schemas.application import (
    ApplicationApproval,
    ApplicationResponse,
    ApplicationUpdate,
    FieldDefinition,
    ValidationResponse,
)
from app.schemas.form_fields import APPLICATION_FIELDS
from app.services.application_service import (
    approve_draft,
    get_draft_or_404,
    get_session_or_404,
    make_application_response,
    update_application,
    validate_draft,
)

router = APIRouter(
    prefix="/sessions/{session_id}/application",
    tags=["applications"],
    dependencies=[Depends(require_session_access)],
)
logger = logging.getLogger(__name__)


@router.get("/schema", response_model=list[FieldDefinition])
def get_form_schema() -> list[FieldDefinition]:
    return APPLICATION_FIELDS


@router.get("", response_model=ApplicationResponse)
def get_application(session_id: str, db: Session = Depends(get_db)) -> ApplicationResponse:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    return make_application_response(get_draft_or_404(db, session))


@router.patch("", response_model=ApplicationResponse)
def patch_application(
    session_id: str,
    request: ApplicationUpdate,
    http_request: Request,
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    request_id = http_request.state.request_id
    try:
        application = update_application(
            db,
            session,
            request.data,
            request.confirmed_fields,
        )
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {}
        logger.warning(
            "application_update_failed request_id=%s stage=validation category=%s",
            request_id,
            detail.get("code", "request_rejected"),
        )
        raise
    logger.info(
        "application_update_completed request_id=%s stage=persistence input_field_count=%d populated_field_count=%d validation_status=%s state_sync=persisted",
        request_id,
        len(request.data),
        sum(
            value not in (None, "")
            for value in application.application_data.model_dump(mode="json").values()
        ),
        application.validation_status,
    )
    return application


@router.post("/validate", response_model=ValidationResponse)
def validate_application(
    session_id: str,
    db: Session = Depends(get_db),
) -> ValidationResponse:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    response = validate_draft(db, session)
    return ValidationResponse(
        valid=not response.missing_fields and not response.validation_errors,
        missing_fields=response.missing_fields,
        validation_errors=response.validation_errors,
        field_status=response.field_status,
    )


@router.post("/approve", response_model=ApplicationResponse)
def approve_application(
    session_id: str,
    request: ApplicationApproval,
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    return approve_draft(db, session)
