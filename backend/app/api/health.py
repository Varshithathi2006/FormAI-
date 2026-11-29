from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.providers.llm.demo import DemoConversationProvider
from app.providers.llm.groq import GroqProvider

router = APIRouter(tags=["health"])


def readiness(_request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/health")
def health(request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    provider = request.app.state.conversation_provider
    provider_status = (
        "not_configured"
        if provider is None
        else "configured"
        if isinstance(provider, GroqProvider)
        else "demo"
        if isinstance(provider, DemoConversationProvider)
        else "available"
    )
    return {
        "status": "ok",
        "database": "ok",
        "conversation_provider": provider_status,
    }
