# FormAI deployment preparation

This document describes configuration only. No hosting provider is selected
and no deployment has been performed.

## Readiness boundary

The backend now issues a per-session HttpOnly authentication cookie and
requires CSRF validation for session-scoped operations. The session ID is not
an authentication credential. There is still no named-user login, identity
verification, abuse/rate limiting, or account-level authorization. Keep a
hackathon demonstration limited to synthetic data and preferably restrict
access at the network/hosting layer; this is not a production banking service.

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

| Variable | Required/configuration |
|---|---|
| `FORM_AI_DATABASE_URL` | Required for durable production storage. The default is relative SQLite (`sqlite:///./formai.db`), which resolves against the process working directory. Use an explicitly mounted persistent path for a single-instance SQLite demo. |
| `FORM_AI_CORS_ORIGINS` | Comma-separated exact browser origins, including scheme and host, with no trailing slash. Set the deployed frontend origin; local defaults are for development only. |
| `FORM_AI_SESSION_COOKIE_SECURE` | Set to `true` in production so authentication and CSRF cookies are sent only over HTTPS. |
| `FORM_AI_SESSION_COOKIE_SAMESITE` | Defaults to `lax` for same-site/local development. Set to `none` only when frontend and API are cross-site; `none` requires `FORM_AI_SESSION_COOKIE_SECURE=true`. |
| `FORM_AI_LLM_PROVIDER` | `groq` to enable conversation or `none` to disable it. |
| `FORM_AI_LLM_MODEL` | Defaults to `openai/gpt-oss-20b`. |
| `FORM_AI_LLM_BASE_URL` | Defaults to `https://api.groq.com/openai/v1`. |
| `FORM_AI_LLM_API_KEY` | Groq secret. Supply via the hosting provider's secret manager; never use a `VITE_` variable. |
| `FORM_AI_LLM_TIMEOUT_SECONDS` | Defaults to 30 seconds; maximum accepted value is 120 seconds. |
| `FORM_AI_CONSENT_VERSION` | Consent notice version recorded by the backend. |

The health endpoint is `GET /api/health`. It checks database connectivity and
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

- Keep the backend private or network-restricted; the app has no user
  authentication, authorization, or rate limiting.
- Set an inbound request/body-size limit and rate limits at the reverse proxy.
  The application bounds conversation text to 4,000 characters, but does not
  impose a global HTTP body-size cap.
- Configure credentialed CORS only for the exact frontend origin. For a
  cross-site frontend/API deployment, use HTTPS, `SameSite=None`, secure
  cookies, and verify browser third-party-cookie behavior.
- Authentication uses a random per-session HttpOnly cookie with a 30-day
  server-validated expiry. The raw
  authentication token is not stored in `localStorage`; a CSRF token is
  returned from `/api/csrf` and kept in frontend memory. Do not remove the
  `X-CSRF-Token` allowed header or credentialed CORS support.
- Configure exact CORS origins, HTTPS, persistent storage, backups, and secret
  injection before starting the service.
- Do not use real identity, banking, or customer data. Groq receives submitted
  conversation text and current draft context when enabled. The browser
  speech service may separately process audio.
- Monitor `/api/health`, provider errors, database storage, and backups without
  logging request bodies, API keys, or sensitive application field values.
