from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.conversation import ExtractedField, ProviderConversationResult


def csrf_test_client(application):
    test_client = TestClient(application)
    original_request = test_client.request

    def request_with_csrf(method: str, url, *args, **kwargs):
        if str(url) not in {"/api/csrf", "/csrf", "/api/health", "/health"}:
            csrf_response = original_request("GET", "/api/csrf")
            token = csrf_response.json()["csrf_token"]
            headers = dict(kwargs.pop("headers", {}) or {})
            headers["X-CSRF-Token"] = token
            kwargs["headers"] = headers
        return original_request(method, url, *args, **kwargs)

    test_client.request = request_with_csrf
    return test_client


class TestConversationProvider:
    async def process_message(
        self,
        *,
        message: str,
        language: str,
        application_data: dict[str, object],
        missing_fields: list[str],
        needs_confirmation: list[str],
        conversation_history: list[dict[str, str]],
    ) -> ProviderConversationResult:
        return ProviderConversationResult(
            assistant_response="I noted the name you shared.",
            extracted_fields=[
                ExtractedField(
                    field_name="full_name",
                    value="Lakshmi Devi",
                    confidence=0.96,
                    evidence="My name is Lakshmi Devi",
                    status="new",
                )
            ],
        )


@pytest.fixture
def client(tmp_path: Path):
    database_path = tmp_path / "test-formai.sqlite"
    config = Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        cors_origins="http://localhost:5173",
        consent_version="test-consent-v1",
        llm_provider="none",
    )
    application = create_app(config, conversation_provider=TestConversationProvider())
    with csrf_test_client(application) as test_client:
        yield test_client


@pytest.fixture
def consented_session(client: TestClient) -> str:
    created = client.post("/api/sessions", json={"selected_language": "en"})
    assert created.status_code == 201
    session_id = created.json()["id"]
    consent = client.post(
        f"/api/sessions/{session_id}/consent",
        json={"consent_given": True},
    )
    assert consent.status_code == 201
    return session_id
