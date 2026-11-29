import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.config import Settings
from app.core.middleware import GatewaySecretMiddleware, RequestBodyLimitMiddleware
from app.models.session_credential import SessionCredential
from app.main import create_app
from app.schemas.conversation import ProviderConversationResult
from app.services.security_limits import (
    client_ip_for_request,
    reserve_conversation_capacity,
)


class CountingProvider:
    def __init__(self) -> None:
        self.call_count = 0

    async def process_message(self, **kwargs) -> ProviderConversationResult:
        del kwargs
        self.call_count += 1
        return ProviderConversationResult(assistant_response="I can help with that.")


def create_config(database_path: Path, **settings: object) -> Settings:
    return Settings(
        database_url=f"sqlite:///{database_path.as_posix()}",
        cors_origins="http://localhost:5173",
        llm_provider="none",
        **settings,
    )


def create_csrf_client(application) -> TestClient:
    client = TestClient(application)
    original_request = client.request

    def request_with_csrf(method: str, url, *args, **kwargs):
        if str(url) not in {"/api/csrf", "/csrf", "/api/health", "/health"}:
            csrf_response = original_request("GET", "/api/csrf")
            headers = dict(kwargs.pop("headers", {}) or {})
            headers["X-CSRF-Token"] = csrf_response.json()["csrf_token"]
            kwargs["headers"] = headers
        return original_request(method, url, *args, **kwargs)

    client.request = request_with_csrf
    return client


def create_consented_session(client: TestClient) -> str:
    created = client.post("/api/sessions", json={"selected_language": "en"})
    assert created.status_code == 201
    session_id = created.json()["id"]
    consent = client.post(
        f"/api/sessions/{session_id}/consent",
        json={"consent_given": True},
    )
    assert consent.status_code == 201
    return session_id


def send_message(client: TestClient, session_id: str, content: str = "Hello"):
    return client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": content},
    )


def test_production_gateway_secret_is_required_and_compared_without_detail(
    tmp_path: Path,
) -> None:
    config = create_config(
        tmp_path / "gateway.sqlite",
        session_cookie_secure=True,
        gateway_secret="server-only-secret-with-at-least-32-characters",
    )
    config = config.model_copy(update={"environment": "production"})
    with TestClient(create_app(config)) as client:
        missing = client.get("/api/health")
        incorrect = client.get(
            "/api/health",
            headers={
                "X-FormAI-Gateway-Secret": "server-only-secret-with-at-least-32-charactex"
            },
        )
        valid = client.get(
            "/api/health",
            headers={
                "X-FormAI-Gateway-Secret": "server-only-secret-with-at-least-32-characters"
            },
        )

    assert missing.status_code == incorrect.status_code == 401
    assert missing.json() == incorrect.json()
    assert "server-only-secret-with-at-least-32-characters" not in missing.text
    assert valid.status_code == 200


def test_production_configuration_requires_gateway_secret(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="gateway secret"):
        create_config(
            tmp_path / "missing-gateway.sqlite",
            environment="production",
            session_cookie_secure=True,
        )


def test_development_api_does_not_require_gateway_secret(tmp_path: Path) -> None:
    config = create_config(tmp_path / "development.sqlite")
    with TestClient(create_app(config)) as client:
        response = client.get("/api/health")
    assert response.status_code == 200


def test_forwarded_ip_is_used_only_for_configured_trusted_proxy(
    tmp_path: Path,
) -> None:
    config = create_config(
        tmp_path / "trusted-proxy.sqlite",
        trusted_proxy_ips="10.0.0.0/8",
    )
    untrusted = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"cf-connecting-ip", b"203.0.113.9")],
            "client": ("198.51.100.5", 443),
        }
    )
    trusted = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"cf-connecting-ip", b"203.0.113.9")],
            "client": ("10.0.0.4", 443),
        }
    )

    assert client_ip_for_request(untrusted, config) == "198.51.100.5"
    assert client_ip_for_request(trusted, config) == "203.0.113.9"


def test_gateway_client_ip_is_trusted_only_after_gateway_authentication(
    tmp_path: Path,
) -> None:
    config = create_config(tmp_path / "gateway-client-ip.sqlite")
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-formai-client-ip", b"203.0.113.9")],
        "client": ("198.51.100.5", 443),
        "state": {"formai_gateway_authenticated": True},
    }

    assert client_ip_for_request(Request(scope), config) == "203.0.113.9"

    scope["state"] = {}
    assert client_ip_for_request(Request(scope), config) == "198.51.100.5"


def test_gateway_middleware_authenticates_before_using_forwarded_client_ip(
    tmp_path: Path,
) -> None:
    config = create_config(tmp_path / "authenticated-gateway-ip.sqlite")
    forwarded_ips: list[str] = []
    gateway_secret = "server-only-secret-with-at-least-32-characters"

    async def next_app(scope, receive, send) -> None:
        del receive, send
        forwarded_ips.append(client_ip_for_request(Request(scope), config))

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message) -> None:
        del message

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/test-client-ip",
        "headers": [
            (b"x-formai-gateway-secret", gateway_secret.encode()),
            (b"x-formai-client-ip", b"203.0.113.9"),
        ],
        "client": ("198.51.100.5", 443),
    }

    middleware = GatewaySecretMiddleware(
        next_app,
        environment="production",
        expected_secret=gateway_secret,
    )
    asyncio.run(middleware(scope, receive, send))

    assert forwarded_ips == ["203.0.113.9"]


def test_request_body_limit_accepts_normal_json_and_rejects_oversized_body(
    tmp_path: Path,
) -> None:
    config = create_config(
        tmp_path / "body-size.sqlite",
        max_request_body_bytes=1024,
    )
    with create_csrf_client(create_app(config)) as client:
        normal = client.post("/api/sessions", json={"selected_language": "en"})
        oversized = client.post(
            "/api/sessions",
            content=b"x" * 1025,
            headers={"Content-Type": "application/json"},
        )

    assert normal.status_code == 201
    assert oversized.status_code == 413
    assert oversized.json()["detail"]["code"] == "request_body_too_large"


@pytest.mark.parametrize(
    "headers",
    [
        [(b"content-length", b"1")],
        [(b"transfer-encoding", b"chunked")],
        [],
    ],
)
def test_request_size_limit_counts_chunked_and_misleading_body_lengths(
    headers: list[tuple[bytes, bytes]],
) -> None:
    downstream_called = False
    messages = iter(
        [
            {"type": "http.request", "body": b"x" * 700, "more_body": True},
            {"type": "http.request", "body": b"y" * 400, "more_body": False},
        ]
    )
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        del scope, receive, send
        downstream_called = True

    middleware = RequestBodyLimitMiddleware(downstream, max_body_bytes=1024)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/sessions",
        "headers": headers,
    }

    asyncio.run(middleware(scope, receive, send))

    assert not downstream_called
    assert sent[0]["status"] == 413


def test_session_creation_rate_limit_returns_retry_after(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    config = create_config(
        tmp_path / "session-rate.sqlite",
        session_creation_rate_limit=1,
    )
    with create_csrf_client(create_app(config)) as client:
        first = client.post("/api/sessions", json={"selected_language": "en"})
        second = client.post("/api/sessions", json={"selected_language": "en"})

    assert first.status_code == 201
    assert second.status_code == 429
    assert second.headers["Retry-After"].isdigit()
    assert second.json()["detail"]["code"] == "session_creation_rate_limited"
    assert "session_creation_rate_limited" in caplog.text
    assert "database_fingerprint=" in caplog.text
    assert "counter_count=1" in caplog.text
    assert "window_expires_at=" in caplog.text
    assert "127.0.0.1" not in caplog.text


def test_conversation_ip_rate_limit_returns_retry_after(tmp_path: Path) -> None:
    provider = CountingProvider()
    config = create_config(
        tmp_path / "conversation-ip.sqlite",
        conversation_ip_rate_limit=1,
    )
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        first = send_message(client, session_id)
        second = send_message(client, session_id)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["Retry-After"].isdigit()
    assert second.json()["detail"]["code"] == "conversation_ip_rate_limited"
    assert provider.call_count == 1


def test_conversation_session_rate_limit_is_separate_from_ip_limit(
    tmp_path: Path,
) -> None:
    provider = CountingProvider()
    config = create_config(
        tmp_path / "conversation-session-rate.sqlite",
        conversation_session_rate_limit=1,
    )
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        first = send_message(client, session_id)
        second = send_message(client, session_id)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "conversation_session_rate_limited"
    assert provider.call_count == 1


def test_session_turn_quota_is_lifetime_and_does_not_call_provider_after_limit(
    tmp_path: Path,
) -> None:
    provider = CountingProvider()
    config = create_config(
        tmp_path / "turn-quota.sqlite",
        session_max_conversation_turns=1,
    )
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        first = send_message(client, session_id)
        second = send_message(client, session_id)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "session_turn_quota_exceeded"
    assert "start a new session" in second.json()["detail"]["message"]
    assert provider.call_count == 1


def test_global_llm_call_budget_fails_closed(tmp_path: Path) -> None:
    provider = CountingProvider()
    config = create_config(
        tmp_path / "global-budget.sqlite",
        global_llm_call_limit=1,
    )
    with create_csrf_client(create_app(config, provider)) as client:
        first_session = create_consented_session(client)
        first = send_message(client, first_session)
        second_session = create_consented_session(client)
        second = send_message(client, second_session)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"]["code"] == "llm_usage_limit_reached"
    assert second.headers["Retry-After"].isdigit()
    assert provider.call_count == 1


def test_llm_can_be_disabled_without_fabricating_a_response(tmp_path: Path) -> None:
    provider = CountingProvider()
    config = create_config(tmp_path / "llm-disabled.sqlite", llm_enabled=False)
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        response = send_message(client, session_id)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "conversation_disabled"
    assert "not submitted" in response.json()["detail"]["message"]
    assert provider.call_count == 0


def test_turn_quota_persists_across_application_restart(tmp_path: Path) -> None:
    database_path = tmp_path / "restart.sqlite"
    config = create_config(database_path, session_max_conversation_turns=1)
    provider = CountingProvider()
    app = create_app(config, provider)
    with create_csrf_client(app) as first_client:
        session_id = create_consented_session(first_client)
        first_response = send_message(first_client, session_id)
        saved_cookies = {
            cookie.name: cookie.value for cookie in first_client.cookies.jar
        }
    assert first_response.status_code == 200

    restarted_app = create_app(config, CountingProvider())
    with create_csrf_client(restarted_app) as restarted_client:
        restarted_client.cookies.update(saved_cookies)
        second_response = send_message(restarted_client, session_id)

    assert second_response.status_code == 429
    assert second_response.json()["detail"]["code"] == "session_turn_quota_exceeded"


def test_expired_session_cannot_continue_using_conversation_quota(
    tmp_path: Path,
) -> None:
    provider = CountingProvider()
    config = create_config(tmp_path / "expired-session.sqlite")
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        with client.app.state.session_factory() as db:
            credential = db.get(SessionCredential, session_id)
            assert credential is not None
            credential.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        response = send_message(client, session_id)

    assert response.status_code == 401
    assert provider.call_count == 0


def test_concurrent_requests_cannot_exceed_session_or_global_quota(
    tmp_path: Path,
) -> None:
    config = create_config(tmp_path / "concurrent.sqlite")
    app = create_app(config)
    with create_csrf_client(app) as client:
        session_id = create_consented_session(client)

    def reserve():
        with app.state.session_factory() as db:
            return reserve_conversation_capacity(
                db,
                session_id=session_id,
                session_turn_limit=1,
                global_call_limit=10,
                global_period_seconds=86400,
            )

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(reserve) for _ in range(8)]
        outcomes = [future.result() for future in futures]

    assert outcomes.count((None, 0)) == 1
    assert all(reason == "session_turn_quota" for reason, _ in outcomes if reason)


def test_concurrent_sessions_cannot_exceed_global_llm_budget(tmp_path: Path) -> None:
    config = create_config(tmp_path / "concurrent-global.sqlite")
    app = create_app(config)
    with create_csrf_client(app) as client:
        session_ids = [create_consented_session(client) for _ in range(8)]

    def reserve(session_id: str):
        with app.state.session_factory() as db:
            return reserve_conversation_capacity(
                db,
                session_id=session_id,
                session_turn_limit=50,
                global_call_limit=1,
                global_period_seconds=86400,
            )

    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes = list(executor.map(reserve, session_ids))

    assert outcomes.count((None, 0)) == 1
    assert all(reason == "global_budget" for reason, _ in outcomes if reason)


def test_rate_limit_errors_and_logs_do_not_contain_message_content(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = CountingProvider()
    config = create_config(
        tmp_path / "privacy.sqlite",
        conversation_session_rate_limit=1,
    )
    private_marker = "synthetic-private-marker-do-not-log"
    with create_csrf_client(create_app(config, provider)) as client:
        session_id = create_consented_session(client)
        send_message(client, session_id, private_marker)
        limited = send_message(client, session_id, private_marker)

    assert limited.status_code == 429
    assert private_marker not in limited.text
    assert private_marker not in caplog.text
