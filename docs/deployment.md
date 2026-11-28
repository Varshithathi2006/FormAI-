# FormAI deployment preparation

This document describes the local implementation and remaining deployment
requirements. No hosting provider has been configured and no deployment has
been performed.

## Readiness boundary

The backend issues a per-session HttpOnly authentication cookie, requires
CSRF validation for session-scoped operations, and now enforces persistent
request and provider-call controls. The session ID is not an authentication
credential. There is no named-user login, identity verification, automated
session cleanup, or account-level authorization. Keep demonstrations limited
to synthetic data; this is not a production banking service.

**The backend is not ready for unrestricted public deployment.** The controls
below are backend protections, not a substitute for the planned Cloudflare
gateway, edge configuration, PostgreSQL migration, monitoring, and verified
restore/retention operations. The public API must not be reachable directly
from the internet.

## Selected public-demo architecture (not yet implemented)

The selected target is Cloudflare Pages for the static frontend and same-origin
Pages Function gateway, Render for FastAPI and managed PostgreSQL, and Groq
called only by the backend. None of these services has been configured:

```text
Public browser
  └─ Cloudflare Pages (HTTPS static assets)
       └─ Pages Function (/api/*; removes/replaces client gateway header)
            └─ Render FastAPI (validates gateway secret)
                 ├─ Render PostgreSQL (private connection)
                 └─ Groq API (backend key only)
```

Keep the backend unreachable except through the HTTPS edge. Prefer a same-
origin `/api` route so session cookies can use `Secure`, `HttpOnly`, and
`SameSite=Lax`, with no broad credentialed CORS policy. If separate origins
are necessary, allow only the exact frontend origin, use HTTPS and
`SameSite=None; Secure`, and test browser third-party-cookie restrictions.
Never use wildcard origins with credentials.

Backend controls implemented in this phase:

- Production API requests require `X-FormAI-Gateway-Secret`; development does
  not require a gateway. Secret comparisons are constant-time and failures
  use the same response. Never send this value from browser JavaScript.
- Request bodies are capped at 64 KiB by default, including chunked requests
  without `Content-Length`.
- Session creation defaults to 10 attempts per IP per hour.
- Conversation requests default to 30 per IP and 20 per session per 10-minute
  window.
- A session can reserve at most 50 conversation turns over its lifetime.
- The backend reserves at most 200 provider calls per 24-hour window globally.
  Reservations are persistent and atomic across concurrent workers. Failed
  provider requests also consume a reservation to fail closed.
- `FORM_AI_LLM_ENABLED=false` disables provider calls. Set it in the backend
  environment and restart/reload the service to apply the emergency stop.

Counters store hashed IP/session rate-limit identifiers and aggregate counts,
not prompts or application fields. The global counter is a call-count budget:
it does **not** calculate tokens, dollars, or enforce Groq billing limits.
Provider-side spend alerts/limits and an operator response procedure remain
separate requirements.

SQLite uses a busy timeout to tolerate brief write contention, but SQLite is
not the recommended multi-instance production database. The upsert-based
counters are compatible with SQLite and PostgreSQL; PostgreSQL migration,
schema migration tooling, backups, and tested restore are still required.

The Cloudflare Pages Function is not implemented yet. It must remove any
client-supplied `X-FormAI-Gateway-Secret` header, then overwrite it with its
own value from a server-side secret. Keep the Render origin protected by that
check, configure Cloudflare rate/body rules as an additional layer, and verify
direct-origin requests fail. Production requires the gateway secret even if
the LLM is off.

`FORM_AI_PUBLIC_API_LIMITS_CONFIGURED=true` is still an operator assertion
required to start production with a Groq key; it does not install or verify
edge controls. Do not set it until the gateway and Cloudflare protections are
configured and tested. Keep deployments private until then.

## Frontend

Build the static frontend with:

```sh
npm ci
npm run build
```

The output is in `dist/`; serve it through a static host or web server with
single-page-application fallback to `index.html` for React Router routes. There
is no Node production server or `npm start` script.

`VITE_API_BASE_URL` is a frontend build-time setting and is public in the
resulting JavaScript. It must contain only the API base URL, never a secret.
For a same-origin reverse proxy, set it to `/api`. For separate origins, set
it to the public backend URL with `/api`, such as
`https://api.example.invalid/api`; replace that example with the actual
deployment URL before building.

## Backend

Install `backend/requirements.txt` in the backend runtime environment. This
file excludes test-only dependencies; use `backend/requirements-dev.txt` for
local development and test execution. Run from the `backend` directory with a
production ASGI server command like:

```sh
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

The platform must provide the `FORM_AI_*` variables below. Do not commit the
real `.env` file or put backend variables in the frontend build environment.
For production, `FORM_AI_ENVIRONMENT=production`,
`FORM_AI_SESSION_COOKIE_SECURE=true`, and a high-entropy
`FORM_AI_GATEWAY_SECRET` are mandatory. Restrict CORS to the deployed app
origin. The gateway secret must be at least 32 characters and generated
randomly. The Groq key is required only when Groq is enabled; the limits
acknowledgement is also required before production startup with a configured,
enabled Groq key.

The committed examples are for local development. In particular,
`FORM_AI_SESSION_COOKIE_SECURE=false`, localhost CORS origins, and SQLite are
development values; production must not copy them unchanged. Development mode
does not require a gateway secret, but production always does.

| Variable | Required/configuration |
|---|---|
| `FORM_AI_ENVIRONMENT` | Set to `production` for a deployment. Production startup fails unless secure session cookies are enabled. |
| `FORM_AI_DATABASE_URL` | Required for durable production storage. The default is relative SQLite (`sqlite:///./formai.db`), which resolves against the process working directory. Use an explicitly mounted persistent path for a single-instance SQLite demo. |
| `FORM_AI_CORS_ORIGINS` | Comma-separated exact browser origins, including scheme and host, with no trailing slash. Set the deployed frontend origin; local defaults are for development only. |
| `FORM_AI_SESSION_COOKIE_SECURE` | Must be `true` in production; authentication and CSRF cookies are sent only over HTTPS. |
| `FORM_AI_GATEWAY_SECRET` | Mandatory in production. Random server-side secret shared only between the Pages Function and backend secret stores. |
| `FORM_AI_MAX_REQUEST_BODY_BYTES` | Defaults to `65536` (64 KiB); allowed range is 1 KiB–1 MiB. |
| `FORM_AI_TRUSTED_PROXY_IPS` | Empty by default. Comma-separated trusted proxy IPs/CIDRs. Only when the direct peer matches this list will the configured client-IP header be trusted. |
| `FORM_AI_TRUSTED_PROXY_HEADER` | `cf-connecting-ip` by default; alternatively `x-real-ip`. Only trust it when `FORM_AI_TRUSTED_PROXY_IPS` is correctly configured for the direct proxy. |
| `FORM_AI_SESSION_CREATION_RATE_LIMIT` | Defaults to 10 per IP. |
| `FORM_AI_SESSION_CREATION_RATE_WINDOW_SECONDS` | Defaults to 3600 seconds. |
| `FORM_AI_CONVERSATION_IP_RATE_LIMIT` | Defaults to 30 requests per IP per window. |
| `FORM_AI_CONVERSATION_SESSION_RATE_LIMIT` | Defaults to 20 requests per session per window. |
| `FORM_AI_CONVERSATION_RATE_WINDOW_SECONDS` | Defaults to 600 seconds. |
| `FORM_AI_SESSION_MAX_CONVERSATION_TURNS` | Defaults to 50 lifetime reserved turns per session; starting a new session creates a new allowance. |
| `FORM_AI_GLOBAL_LLM_CALL_LIMIT` | Defaults to 200 provider-call reservations globally per period. This is not a token or cost limit. |
| `FORM_AI_GLOBAL_LLM_PERIOD_SECONDS` | Defaults to 86400 seconds. |
| `FORM_AI_LLM_ENABLED` | Defaults to `true`. Set `false` in the backend environment and restart/reload to stop new calls. |
| `FORM_AI_SESSION_COOKIE_SAMESITE` | Defaults to `lax` for same-site/local development. Set to `none` only when frontend and API are cross-site; `none` requires `FORM_AI_SESSION_COOKIE_SECURE=true`. |
| `FORM_AI_PUBLIC_API_LIMITS_CONFIGURED` | Defaults to `false`. A production backend with a configured, enabled Groq provider refuses startup until this is `true`. It is only an operator acknowledgement; it does not enforce or verify Cloudflare rules. |
| `FORM_AI_LLM_PROVIDER` | `groq` to enable conversation or `none` to disable it. |
| `FORM_AI_LLM_MODEL` | Defaults to `openai/gpt-oss-20b`. |
| `FORM_AI_LLM_BASE_URL` | Defaults to `https://api.groq.com/openai/v1`. |
| `FORM_AI_LLM_API_KEY` | Groq secret. Supply via the hosting provider's secret manager; never use a `VITE_` variable. |
| `FORM_AI_LLM_TIMEOUT_SECONDS` | Defaults to 30 seconds; maximum accepted value is 120 seconds. |
| `FORM_AI_CONSENT_VERSION` | Consent notice version recorded by the backend. |

The platform readiness endpoint is `GET /healthz` (it returns only service
readiness and database connectivity). The protected `GET /api/health` checks
database connectivity and
reports whether the conversation provider is configured/available without
returning a key. This is a configuration check, not an external Groq
authentication test. Run `python -m app.providers.llm.check_connection`
manually only when you intend to make a real Groq request; it prints a
sanitized success or failure.

Configure TLS/HTTPS at the hosting edge and redirect HTTP to HTTPS. Browser
microphone access generally requires HTTPS; localhost is the development
exception. Web Speech API is commonly available in some Chromium-based browser
versions, but there is no guaranteed browser/OS matrix: support and locale
coverage must be detected and tested on the actual device. The speech service
may process audio according to browser/platform behavior, and users must retain
the typed-text fallback. See [privacy.md](./privacy.md).

## Database and data persistence

Local development uses SQLite and creates the database relative to the backend
process working directory. The documented local command starts from `backend`,
so the file is `backend/formai.db`. Containers and many free hosting services
have ephemeral filesystems; a restart/redeploy can delete SQLite data unless a
persistent volume is mounted and the database URL points into that volume.

The schema is currently created with SQLAlchemy `create_all`; no migration
framework or migration history is present. The session-credentials table is
additive, but sessions created before per-session authentication have no
credential and cannot be restored by the new client. Existing rows are not
deleted; those sessions must be replaced with new sessions unless a separately
reviewed migration is designed. SQLite is appropriate only for a
single-instance demonstration with persistent storage. Do not scale multiple
backend workers/instances against a local SQLite file. A managed database
requires an appropriate SQLAlchemy driver, production configuration, backups,
and a migration strategy; those have not been set up or verified here.

## Minimum platform safeguards for a controlled demo

- Keep the Render backend network-restricted where possible. Production
  `/api/*` requests require the gateway secret, but this is not a network
  firewall: protect the Render origin and verify direct-origin requests fail.
- Configure the Pages Function to remove and overwrite the incoming
  `X-FormAI-Gateway-Secret` header with its own server-side value. Never set
  the secret as a `VITE_*` variable or expose it to browser JavaScript.
- Configure Cloudflare's edge rate/body rules and verify they are active.
  Backend limits still apply if a request reaches FastAPI without triggering
  an edge rule. The current backend body cap is 64 KiB; the Cloudflare rule is
  an additional layer, not a replacement.
- Set `FORM_AI_TRUSTED_PROXY_IPS` only to verified direct proxy IP/CIDR ranges.
  The selected `cf-connecting-ip` or `x-real-ip` header is ignored unless the
  direct peer is in that list. Ensure the trusted proxy overwrites that header.
  If the app sees only a shared gateway peer and it is not configured as
  trusted, per-IP quotas may be shared across visitors; per-session and global
  quotas continue to apply.
- Set `FORM_AI_LLM_ENABLED=false` in the backend environment and restart or
  reload the service to stop new provider requests. Keep the provider key in
  Render's backend secret store only.
- The global provider guard counts reservations, not tokens or dollars. It is
  not a Groq financial spending cap. Configure provider-side spend controls
  and alerts separately; verify the disable/recovery procedure before demo.
- Configure credentialed CORS only for the exact frontend origin. For the
  planned same-origin Pages setup, keep `VITE_API_BASE_URL=/api` and
  `SameSite=Lax`; any cross-site alternative requires HTTPS,
  `SameSite=None; Secure`, and browser cookie testing.
- Session authentication uses a random HttpOnly cookie with a 30-day
  server-validated expiry. Expired credentials cannot continue conversation
  requests, but session/application data has no automatic retention cleanup.
  The raw token is not stored in `localStorage`; the CSRF token is held in
  frontend memory.
- PostgreSQL, production migrations, backup/restore, retention cleanup, and
  monitoring are not configured. Do not start a public demo until these
  deployment requirements are addressed.
- Use synthetic data only. Groq receives submitted conversation text and
  relevant draft context when enabled. Browser speech services may process
  audio separately; FormAI does not store raw audio.
- Monitor `/healthz`, protected `/api/health`, provider errors, database
  storage, and backups without logging request bodies, API keys, gateway
  secrets, transcripts, or application field values.
