from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.security import require_consent, require_session_access
from app.services.application_service import get_session_or_404
from app.services.conversation_state import COMPLETED, transition_session
from app.services.document_service import generate_approved_draft_pdf

router = APIRouter(
    prefix="/sessions/{session_id}/documents",
    tags=["documents"],
    dependencies=[Depends(require_session_access)],
)


@router.post("/pdf")
def create_pdf(session_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    pdf = generate_approved_draft_pdf(db, session)
    transition_session(session, COMPLETED)
    session.session_status = "completed"
    db.commit()
    return StreamingResponse(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="formai-application-draft.pdf"',
            "Cache-Control": "no-store",
        },
    )
