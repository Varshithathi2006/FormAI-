import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.providers.llm.groq import GroqProvider, GroqProviderError
from app.providers.llm.provider_factory import create_llm_provider


def test_groq_defaults_are_configurable_and_api_key_is_secret() -> None:
    config = Settings(_env_file=None)
    assert config.llm_provider == "groq"
    assert config.llm_model == "openai/gpt-oss-20b"
    assert config.llm_base_url == "https://api.groq.com/openai/v1"
    assert config.llm_timeout_seconds == 30
    assert not config.has_llm_api_key
    assert create_llm_provider(config) is None

    configured = Settings(_env_file=None, llm_api_key="test-groq-key")
    assert configured.has_llm_api_key
    assert "test-groq-key" not in repr(configured)
    assert isinstance(create_llm_provider(configured), GroqProvider)


def test_production_requires_secure_session_cookies() -> None:
    with pytest.raises(ValidationError, match="Production requires secure session cookies"):
        Settings(_env_file=None, environment="production")

    secure = Settings(
        _env_file=None,
        environment="production",
        session_cookie_secure=True,
        gateway_secret="test-gateway-secret-with-at-least-32-characters",
    )
    assert secure.session_cookie_secure


def test_production_groq_requires_explicit_public_api_limits_acknowledgement() -> None:
    with pytest.raises(
        ValidationError,
        match="Production Groq access requires verified public API abuse controls",
    ):
        Settings(
            _env_file=None,
            environment="production",
            session_cookie_secure=True,
            gateway_secret="test-gateway-secret-with-at-least-32-characters",
            llm_api_key="test-groq-key",
        )

    restricted = Settings(
        _env_file=None,
        environment="production",
        session_cookie_secure=True,
        gateway_secret="test-gateway-secret-with-at-least-32-characters",
        llm_provider="none",
        llm_api_key="test-groq-key",
    )
    assert restricted.llm_provider == "none"

    enabled_after_controls = Settings(
        _env_file=None,
        environment="production",
        session_cookie_secure=True,
        gateway_secret="test-gateway-secret-with-at-least-32-characters",
        public_api_limits_configured=True,
        llm_api_key="test-groq-key",
    )
    assert enabled_after_controls.public_api_limits_configured


def test_groq_provider_sends_configured_model_and_parses_structured_output() -> None:
    request_details: dict[str, object] = {}

    def handle_request(request: httpx.Request) -> httpx.Response:
        request_details["url"] = str(request.url)
        request_details["authorization_matches"] = any(
            name.lower() == b"authorization"
            and value == b"Bearer test-groq-key"
            for name, value in request.headers.raw
        )
        request_details["payload"] = request.read().decode("utf-8")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"assistant_response":"I noted your name.",'
                                '"language_supported":true,"intent":"form",'
                                '"extracted_fields":[{"field_name":"full_name",'
                                '"value":"Lakshmi Devi","confidence":0.95,'
                                '"evidence":"My name is Lakshmi Devi",'
                                '"status":"new","needs_clarification":false}]}'
                            )
                        }
                    }
                ]
            },
        )

    config = Settings(
        _env_file=None,
        llm_api_key="test-groq-key",
        llm_model="openai/gpt-oss-20b",
    )
    provider = GroqProvider(config, transport=httpx.MockTransport(handle_request))
    result = asyncio.run(
        provider.process_message(
            message="My name is Lakshmi Devi.",
            language="en",
            application_data={},
            missing_fields=["full_name"],
            needs_confirmation=[],
            conversation_history=[],
        )
    )

    assert request_details["url"] == (
        "https://api.groq.com/openai/v1/chat/completions"
    )
    assert request_details["authorization_matches"] is True
    payload = json.loads(str(request_details["payload"]))
    assert payload["model"] == "openai/gpt-oss-20b"
    assert payload["response_format"] == {"type": "json_object"}
    assert result.assistant_response == "I noted your name."
    assert result.extracted_fields[0].field_name == "full_name"
    assert result.extracted_fields[0].value == "Lakshmi Devi"
    assert result.extracted_fields[0].confidence == 0.95


def test_groq_connection_check_sends_minimal_prompt() -> None:
    def handle_request(request: httpx.Request) -> httpx.Response:
        payload = request.read().decode("utf-8")
        assert "test-groq-key" not in payload
        assert "single word OK" in payload
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "OK"}}]},
        )

    provider = GroqProvider(
        Settings(_env_file=None, llm_api_key="test-groq-key"),
        transport=httpx.MockTransport(handle_request),
    )
    asyncio.run(provider.check_connection())


def test_groq_retries_one_transient_server_error() -> None:
    attempts = 0

    def handle_request(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "OK"}}]},
        )

    provider = GroqProvider(
        Settings(_env_file=None, llm_api_key="test-groq-key"),
        transport=httpx.MockTransport(handle_request),
    )
    asyncio.run(provider.check_connection())
    assert attempts == 2


def test_groq_auth_error_is_sanitized_and_does_not_expose_api_key() -> None:
    def handle_request(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "secret leaked"}})

    provider = GroqProvider(
        Settings(_env_file=None, llm_api_key="test-groq-key"),
        transport=httpx.MockTransport(handle_request),
    )
    with pytest.raises(GroqProviderError) as raised:
        asyncio.run(provider.check_connection())

    assert raised.value.code == "llm_authentication_failed"
    assert "test-groq-key" not in str(raised.value)
    assert "secret leaked" not in str(raised.value)
