from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.application import ApplicationDraft
from app.models.session import ApplicationSession
from app.schemas.application import ApplicationData, ApplicationResponse, FieldStatus
from app.schemas.form_fields import APPLICATION_FIELD_IDS, REQUIRED_FIELD_IDS
from app.services.conversation_state import (
    APPLICATION_IN_PROGRESS,
    APPROVAL_PENDING,
    APPROVED,
    CLARIFICATION_REQUIRED,
    REVIEW_REQUIRED,
    transition_session,
)
from app.services.privacy_service import redact_sensitive_content
from app.services.validation_service import (
    MOBILE_NUMBER_PATTERN,
    validate_application,
)


def get_session_or_404(db: Session, session_id: str) -> ApplicationSession:
    application_session = db.get(ApplicationSession, session_id)
    if application_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "session_not_found", "message": "Session was not found."},
        )
    return application_session


def get_draft_or_404(db: Session, session: ApplicationSession) -> ApplicationDraft:
    if session.application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "application_not_found", "message": "Application draft was not found."},
        )
    return session.application


def make_application_response(draft: ApplicationDraft) -> ApplicationResponse:
    statuses, missing_fields, errors = validate_application(
        draft.application_data or {},
        draft.confirmed_fields or [],
    )
    valid = not missing_fields and not errors
    draft.validation_status = "valid" if valid else ("invalid" if errors else "incomplete")
    return ApplicationResponse(
        id=draft.id,
        session_id=draft.session_id,
        form_type=draft.form_type,
        application_data=ApplicationData.model_validate(draft.application_data or {}),
        confirmed_fields=draft.confirmed_fields or [],
        field_status=statuses,
        missing_fields=missing_fields,
        validation_errors=errors,
        validation_status=draft.validation_status,
        approval_status=draft.approval_status,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def update_application(
    db: Session,
    session: ApplicationSession,
    data: dict[str, Any],
    confirmed_fields: list[str] | None,
) -> ApplicationResponse:
    draft = get_draft_or_404(db, session)
    unknown_fields = set(data) - APPLICATION_FIELD_IDS
    if unknown_fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "unknown_fields",
                "message": "One or more application fields are not supported.",
                "fields": sorted(unknown_fields),
            },
        )
    normalized_data = {
        field_id: None if isinstance(value, str) and not value.strip() else value
        for field_id, value in data.items()
    }
    merged = {**(draft.application_data or {}), **normalized_data}
    try:
        validated = ApplicationData.model_validate(merged)
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "invalid_application_data",
                "message": "One or more application values are invalid.",
                "errors": [
                    {
                        "field": ".".join(str(part) for part in item["loc"]),
                        "message": item["msg"],
                        "type": item["type"],
                    }
                    for item in error.errors()
                ],
            },
        ) from error
    sensitive_fields = [
        field_id
        for field_id, value in validated.model_dump(mode="json").items()
        if isinstance(value, str)
        and not (
            field_id == "mobile_number"
            and MOBILE_NUMBER_PATTERN.fullmatch(value)
        )
        and redact_sensitive_content(value)[1]
    ]
    if sensitive_fields:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "sensitive_information_not_allowed",
                "message": (
                    "Remove identity numbers and banking credentials from "
                    "application fields before saving."
                ),
                "fields": sensitive_fields,
            },
        )
    draft.application_data = validated.model_dump(mode="json", exclude_none=True)
    if confirmed_fields is not None:
        unknown_confirmed = set(confirmed_fields) - APPLICATION_FIELD_IDS
        if unknown_confirmed:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "unknown_fields",
                    "message": "One or more confirmed fields are not supported.",
                    "fields": sorted(unknown_confirmed),
                },
            )
        draft.confirmed_fields = sorted(set(confirmed_fields))
    draft.approval_status = "not_approved"
    draft.updated_at = datetime.now(timezone.utc)
    response = make_application_response(draft)
    if response.missing_fields:
        next_stage = APPLICATION_IN_PROGRESS
    elif response.validation_errors or REQUIRED_FIELD_IDS - set(draft.confirmed_fields or []):
        next_stage = CLARIFICATION_REQUIRED
    else:
        next_stage = REVIEW_REQUIRED
    transition_session(session, next_stage)
    db.commit()
    db.refresh(draft)
    return response


def validate_draft(db: Session, session: ApplicationSession) -> ApplicationResponse:
    draft = get_draft_or_404(db, session)
    response = make_application_response(draft)
    db.commit()
    db.refresh(draft)
    return response


def approve_draft(db: Session, session: ApplicationSession) -> ApplicationResponse:
    draft = get_draft_or_404(db, session)
    response = make_application_response(draft)
    unconfirmed = REQUIRED_FIELD_IDS - set(draft.confirmed_fields or [])
    if response.missing_fields or response.validation_errors or unconfirmed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "application_not_ready",
                "message": "Complete, validate, and confirm every required field before approval.",
                "missing_fields": response.missing_fields,
                "unconfirmed_fields": sorted(unconfirmed),
                "validation_errors": response.validation_errors,
            },
        )
    draft.approval_status = "approved"
    draft.updated_at = datetime.now(timezone.utc)
    transition_session(session, REVIEW_REQUIRED)
    transition_session(session, APPROVAL_PENDING)
    transition_session(session, APPROVED)
    db.commit()
    db.refresh(draft)
    return make_application_response(draft)
