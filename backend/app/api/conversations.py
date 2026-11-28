import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, get_provider
from app.core.security import require_consent, require_session_access
from app.models.session import ApplicationSession
from app.models.message import ConversationMessage
from app.providers.llm.base import LanguageModelProvider
from app.providers.llm.groq import GroqProviderError
from app.schemas.conversation import (
    ConversationHistory,
    ConversationResult,
    MessageCreate,
    MessageResponse,
)
from app.services.application_service import get_session_or_404
from app.services.conversation_service import process_message
from app.services.privacy_service import redact_sensitive_content

router = APIRouter(
    prefix="/sessions/{session_id}/messages",
    tags=["conversation"],
    dependencies=[Depends(require_session_access)],
)
logger = logging.getLogger(__name__)


@router.get("", response_model=ConversationHistory)
def get_messages(session_id: str, db: Session = Depends(get_db)) -> ConversationHistory:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    messages = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.session_id == session.id)
        .order_by(ConversationMessage.created_at, ConversationMessage.id)
    ).all()
    return ConversationHistory(
        messages=[
            MessageResponse.model_validate(message).model_copy(
                update={
                    "content": redact_sensitive_content(message.content)[0],
                }
            )
            for message in messages
        ]
    )


@router.post("", response_model=ConversationResult)
async def post_message(
    request_context: Request,
    session_id: str,
    request: MessageCreate,
    db: Session = Depends(get_db),
    provider: LanguageModelProvider | None = Depends(get_provider),
) -> ConversationResult:
    session = get_session_or_404(db, session_id)
    require_consent(session.consent_status)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "conversation_provider_unavailable",
                "message": "Conversation processing is not configured. Your message was not submitted.",
            },
        )
    started_at = perf_counter()
    request_id = request_context.state.request_id
    try:
        result = await process_message(db, session, request, provider)
    except GroqProviderError as error:
        logger.warning(
            "conversation_processing_failed request_id=%s session_id=%s provider=groq category=%s duration_ms=%.0f",
            request_id,
            session_id,
            error.code,
            (perf_counter() - started_at) * 1000,
        )
        raise HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        ) from error
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {}
        logger.warning(
            "conversation_processing_failed request_id=%s session_id=%s provider=active category=%s duration_ms=%.0f",
            request_id,
            session_id,
            detail.get("code", "request_rejected"),
            (perf_counter() - started_at) * 1000,
        )
        raise
    logger.info(
        "conversation_processing_completed request_id=%s session_id=%s provider=active stage=%s duration_ms=%.0f",
        request_id,
        session_id,
        result.conversation_stage,
        (perf_counter() - started_at) * 1000,
    )
    return result
