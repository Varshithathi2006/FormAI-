from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import re
from uuid import uuid4
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import applications, conversations, documents, health, sessions
from app.core.config import Settings, settings
from app.core.logging import configure_logging
from app.core.middleware import GatewaySecretMiddleware, RequestBodyLimitMiddleware
from app.db.database import Base, create_database_engine, create_session_factory
from app.models import (
    ApplicationDraft,
    ApplicationSession,
    ConsentRecord,
    ConversationExtraction,
    ConversationMessage,
)
from app.providers.llm.base import LanguageModelProvider
from app.providers.llm.provider_factory import create_llm_provider

configure_logging()


def create_app(
    config: Settings | None = None,
    conversation_provider: LanguageModelProvider | None = None,
) -> FastAPI:
    app_config = config or settings
    engine = create_database_engine(app_config.database_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if app_config.database_url.startswith("sqlite:///"):
            database_file = app_config.database_url.removeprefix("sqlite:///")
            if database_file != ":memory:" and not database_file.startswith("file:"):
                Path(database_file).parent.mkdir(parents=True, exist_ok=True)
        with engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                connection.execute(
                    text("SELECT pg_advisory_xact_lock(731205418269)")
                )
            Base.metadata.create_all(bind=connection)
        yield
        engine.dispose()

    application = FastAPI(
        title="FormAI API",
        description=(
            "Local development API for preparing a savings account application draft. "
            "This API does not submit applications to banks."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.session_factory = session_factory
    application.state.settings = app_config
    application.state.conversation_provider = (
        conversation_provider
        if conversation_provider is not None
        else create_llm_provider(app_config)
        if app_config.llm_enabled
        else None
    )

    @application.middleware("http")
    async def attach_request_id(request, call_next):
        requested_id = request.headers.get("x-request-id", "")
        request_id = (
            requested_id
            if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", requested_id)
            else str(uuid4())
        )
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_config.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    application.add_middleware(
        GatewaySecretMiddleware,
        environment=app_config.environment,
        expected_secret=app_config.gateway_secret.get_secret_value(),
    )
    application.add_middleware(
        RequestBodyLimitMiddleware,
        max_body_bytes=app_config.max_request_body_bytes,
    )
    application.add_api_route(
        "/healthz",
        health.readiness,
        methods=["GET"],
        include_in_schema=False,
    )
    application.include_router(health.router, prefix="/api")
    application.include_router(sessions.csrf_router, prefix="/api")
    application.include_router(sessions.router, prefix="/api")
    application.include_router(conversations.router, prefix="/api")
    application.include_router(applications.router, prefix="/api")
    application.include_router(documents.router, prefix="/api")
    return application


app = create_app()
