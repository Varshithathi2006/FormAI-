import json
import secrets

from starlette.types import ASGIApp, Message, Receive, Scope, Send


async def _json_error(send: Send, status_code: int, code: str, message: str) -> None:
    body = json.dumps(
        {"detail": {"code": code, "message": message}},
        separators=(",", ":"),
    ).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class GatewaySecretMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        environment: str,
        expected_secret: str,
        header_name: bytes = b"x-formai-gateway-secret",
    ) -> None:
        self.app = app
        self.environment = environment
        self.expected_secret = expected_secret
        self.header_name = header_name.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or self.environment != "production"
            or not (
                scope["path"] == "/api"
                or scope["path"].startswith("/api/")
            )
            or scope["method"] == "OPTIONS"
        ):
            await self.app(scope, receive, send)
            return

        values = [
            value
            for name, value in scope.get("headers", [])
            if name.lower() == self.header_name
        ]
        supplied = values[0].decode("latin-1") if len(values) == 1 else ""
        if not self.expected_secret or not secrets.compare_digest(
            supplied.encode("utf-8"),
            self.expected_secret.encode("utf-8"),
        ):
            await _json_error(
                send,
                401,
                "gateway_authentication_failed",
                "This request could not be verified.",
            )
            return
        scope.setdefault("state", {})["formai_gateway_authenticated"] = True
        await self.app(scope, receive, send)


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        lengths = [
            value
            for name, value in scope.get("headers", [])
            if name.lower() == b"content-length"
        ]
        if lengths:
            if len(lengths) != 1:
                await _json_error(
                    send, 400, "invalid_content_length", "The request could not be read."
                )
                return
            try:
                if not lengths[0].isdigit():
                    raise ValueError
                declared_length = int(lengths[0])
            except ValueError:
                declared_length = -1
            if declared_length < 0:
                await _json_error(
                    send, 400, "invalid_content_length", "The request could not be read."
                )
                return
            if declared_length > self.max_body_bytes:
                await self._too_large(send)
                return

        body = bytearray()
        chunk_count = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                async def replay_disconnect() -> Message:
                    return message

                await self.app(scope, replay_disconnect, send)
                return
            if message["type"] != "http.request":
                continue
            chunk_count += 1
            body.extend(message.get("body", b""))
            if (
                len(body) > self.max_body_bytes
                or chunk_count > max(32, min(1024, self.max_body_bytes))
            ):
                await self._too_large(send)
                return
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay_body() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay_body, send)

    async def _too_large(self, send: Send) -> None:
        await _json_error(
            send,
            413,
            "request_body_too_large",
            "This request is too large. Please shorten your message and try again.",
        )
