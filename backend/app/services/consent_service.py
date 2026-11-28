from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.consent import ConsentRecord
from app.models.message import ConversationMessage
from app.models.session import ApplicationSession
from app.services.conversation_state import CONSENT_GIVEN, CONSENT_PENDING, transition_session


def record_consent(
    db: Session,
    session: ApplicationSession,
    consent_given: bool,
    settings: Settings,
) -> ConsentRecord:
    record = ConsentRecord(
        session_id=session.id,
        consent_type="application_preparation",
        consent_given=consent_given,
        consent_version=settings.consent_version,
    )
    previous_consent_status = session.consent_status
    session.consent_status = "granted" if consent_given else "withdrawn"
    if not consent_given or previous_consent_status != "granted":
        transition_session(
            session,
            CONSENT_GIVEN if consent_given else CONSENT_PENDING,
        )
    if not consent_given and session.application is not None:
        db.execute(
            delete(ConversationMessage).where(
                ConversationMessage.session_id == session.id
            )
        )
        session.application.application_data = {}
        session.application.confirmed_fields = []
        session.application.validation_status = "incomplete"
        session.application.approval_status = "not_approved"
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_latest_consent(db: Session, session: ApplicationSession) -> ConsentRecord:
    record = db.scalar(
        select(ConsentRecord)
        .where(ConsentRecord.session_id == session.id)
        .order_by(ConsentRecord.timestamp.desc(), ConsentRecord.id.desc())
        .limit(1)
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "consent_not_found", "message": "No consent decision is recorded."},
        )
    return record
