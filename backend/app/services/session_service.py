from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.application import ApplicationDraft
from app.models.session import ApplicationSession
from app.schemas.session import SessionCreate, SessionResponse, SessionUpdate


def make_session_response(session: ApplicationSession) -> SessionResponse:
    return SessionResponse.model_validate(
        {
            "id": session.id,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "selected_language": session.selected_language,
            "consent_status": session.consent_status,
            "session_status": session.session_status,
            "current_stage": session.current_stage,
        }
    )


def create_session(db: Session, request: SessionCreate) -> ApplicationSession:
    session = ApplicationSession(
        selected_language=request.selected_language,
        current_stage="CONSENT_PENDING",
    )
    session.application = ApplicationDraft()
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session(db: Session, session_id: str) -> ApplicationSession:
    session = db.get(ApplicationSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "session_not_found", "message": "Session was not found."},
        )
    return session


def update_session(
    db: Session,
    session: ApplicationSession,
    request: SessionUpdate,
) -> ApplicationSession:
    changes = request.model_dump(exclude_unset=True, exclude_none=True)
    if "selected_language" in changes:
        session.selected_language = changes["selected_language"]
    db.commit()
    db.refresh(session)
    return session


def reset_session(db: Session, session: ApplicationSession) -> None:
    db.delete(session)
    db.commit()
