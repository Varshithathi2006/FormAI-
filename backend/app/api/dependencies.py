from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.providers.llm.base import LanguageModelProvider


def get_db(request: Request) -> Generator[Session, None, None]:
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_provider(request: Request) -> LanguageModelProvider | None:
    provider = request.app.state.conversation_provider
    return provider
