import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, get_provider
from app.core.security import require_consent, require_session_access
from app.models.message import ConversationMessage
from app.providers.llm.base import LanguageModelProvider
from app.providers.llm.demo import DemoConversationProvider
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
from app.services.security_limits import (
    client_ip_for_request,
    reserve_conversation_capacity,
    reserve_window_counter,
)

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
    config = request_context.app.state.settings
    request_id = request_context.state.request_id
    logger.info(
        "conversation_request_received request_id=%s provider=%s message_chars=%d",
        request_id,
        getattr(provider, "mode", config.llm_provider) if provider else "unavailable",
        len(request.content),
    )
    client_ip = client_ip_for_request(request_context, config)
    allowed, retry_after = reserve_window_counter(
        db,
        scope="conversation_ip",
        subject=client_ip,
        limit=config.conversation_ip_rate_limit,
        window_seconds=config.conversation_rate_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "conversation_ip_rate_limited",
                "message": "Too many messages were sent. Please wait a moment and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    allowed, retry_after = reserve_window_counter(
        db,
        scope="conversation_session",
        subject=session_id,
        limit=config.conversation_session_rate_limit,
        window_seconds=config.conversation_rate_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "conversation_session_rate_limited",
                "message": "This conversation is moving too quickly. Please wait before sending another message.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    if not config.llm_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "conversation_disabled",
                "message": "Conversation assistance is temporarily turned off. Your message was not submitted.",
            },
        )
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "conversation_provider_unavailable",
                "message": "Conversation processing is not configured. Your message was not submitted.",
            },
        )
    blocked_reason, retry_after = reserve_conversation_capacity(
        db,
        session_id=session.id,
        session_turn_limit=config.session_max_conversation_turns,
        global_call_limit=config.global_llm_call_limit,
        global_period_seconds=config.global_llm_period_seconds,
        count_global_calls=not isinstance(provider, DemoConversationProvider),
    )
    if blocked_reason == "session_turn_quota":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "session_turn_quota_exceeded",
                "message": "This conversation has reached its message limit. Please start a new session to continue.",
            },
        )
    if blocked_reason == "global_budget":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "llm_usage_limit_reached",
                "message": "Conversation assistance is temporarily at capacity. Please try again later.",
            },
            headers={"Retry-After": str(retry_after)},
        )
    started_at = perf_counter()
    try:
        result = await process_message(
            db,
            session,
            request,
            provider,
            request_id=request_id,
        )
    except GroqProviderError as error:
        logger.warning(
            "conversation_processing_failed request_id=%s stage=provider provider=groq category=%s duration_ms=%.0f",
            request_id,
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
            "conversation_processing_failed request_id=%s stage=processing provider=active category=%s",
            request_id,
            detail.get("code", "request_rejected"),
        )
        raise
    logger.info(
        "conversation_processing_completed request_id=%s provider=active stage=%s extracted_field_count=%d accepted_field_count=%d populated_field_count=%d validation_status=%s state_sync=persisted duration_ms=%.0f",
        request_id,
        result.conversation_stage,
        len(result.extracted_fields),
        len(result.extracted_values),
        sum(
            value not in (None, "")
            for value in result.application.application_data.model_dump(
                mode="json"
            ).values()
        ),
        result.application.validation_status,
        (perf_counter() - started_at) * 1000,
    )
    return result
