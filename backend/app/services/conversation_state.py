from fastapi import HTTPException, status

from app.models.session import ApplicationSession

CONSENT_PENDING = "CONSENT_PENDING"
CONSENT_GIVEN = "CONSENT_GIVEN"
APPLICATION_IN_PROGRESS = "APPLICATION_IN_PROGRESS"
CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
APPROVAL_PENDING = "APPROVAL_PENDING"
APPROVED = "APPROVED"
COMPLETED = "COMPLETED"

_LEGACY_STAGES = {
    "consent": CONSENT_PENDING,
    "application": CONSENT_GIVEN,
    "review": REVIEW_REQUIRED,
    "completion": COMPLETED,
}

_ALLOWED_TRANSITIONS = {
    CONSENT_PENDING: {CONSENT_PENDING, CONSENT_GIVEN},
    CONSENT_GIVEN: {
        CONSENT_PENDING,
        APPLICATION_IN_PROGRESS,
        CLARIFICATION_REQUIRED,
        REVIEW_REQUIRED,
    },
    APPLICATION_IN_PROGRESS: {
        CONSENT_PENDING,
        APPLICATION_IN_PROGRESS,
        CLARIFICATION_REQUIRED,
        REVIEW_REQUIRED,
    },
    CLARIFICATION_REQUIRED: {
        CONSENT_PENDING,
        APPLICATION_IN_PROGRESS,
        CLARIFICATION_REQUIRED,
        REVIEW_REQUIRED,
    },
    REVIEW_REQUIRED: {
        CONSENT_PENDING,
        APPLICATION_IN_PROGRESS,
        CLARIFICATION_REQUIRED,
        REVIEW_REQUIRED,
        APPROVAL_PENDING,
        APPROVED,
    },
    APPROVAL_PENDING: {CONSENT_PENDING, REVIEW_REQUIRED, APPROVED},
    APPROVED: {CONSENT_PENDING, APPROVED, COMPLETED},
    COMPLETED: {CONSENT_PENDING, COMPLETED},
}


def normalize_stage(stage: str) -> str:
    return _LEGACY_STAGES.get(stage, stage)


def transition_session(session: ApplicationSession, next_stage: str) -> None:
    current_stage = normalize_stage(session.current_stage)
    allowed = _ALLOWED_TRANSITIONS.get(current_stage, set())
    if next_stage not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "invalid_conversation_transition",
                "message": "This session cannot move to that workflow stage.",
                "current_stage": current_stage,
                "requested_stage": next_stage,
            },
        )
    session.current_stage = next_stage
