# FormAI deployment

FormAI is deployed as a public hackathon demo: Cloudflare Pages hosts the
frontend and same-origin API gateway, Render hosts FastAPI, and Neon provides
PostgreSQL. The Pages site is `https://formai-3n8.pages.dev`; the backend is
`https://formai-api.onrender.com`. The live database-backed `/healthz` and
same-origin `/api/health` returned healthy responses in the 2026-11-30 audit.
Direct unauthenticated requests to the Render `/api/health` returned 401, as
expected. The gateway health response reported
`conversation_provider: not_configured`, so the public conversation workflow
is currently unavailable. The Render Blueprint now selects the deterministic
`demo` provider without an API key; apply and verify that configuration before
claiming public end-to-end readiness. Groq remains disabled.

## Readiness boundary

The backend issues a per-session HttpOnly authentication cookie, requires
CSRF validation for session-scoped operations, and now enforces persistent
request and provider-call controls. The session ID is not an authentication
credential. There is no named-user login, identity verification, automated
session cleanup, or account-level authorization. Keep demonstrations limited
to synthetic data; this is not a production banking service.

**FormAI is not a production banking service.** The backend hostname is
publicly routable, but its API requires the gateway secret and direct
unauthenticated API requests are rejected. The controls below do not replace
database migrations, monitoring, or verified restore/retention operations.
Use synthetic information only; do not enter real customer, identity, or
banking data.

## Selected public-demo architecture

The deployed demo uses Cloudflare Pages for the static frontend and same-origin
Pages Function gateway, Render for FastAPI, Neon for PostgreSQL, and Groq
called only by the backend when explicitly enabled. The repository's intended
release configuration uses the deterministic demo provider, not Groq; the
deployed runtime still reports `not_configured` until redeployed:

```text
Public browser
  └─ Cloudflare Pages (HTTPS static assets)
       └─ Pages Function (/api/*; removes/replaces client gateway header)
            └─ Render FastAPI (validates gateway secret)
                 ├─ Neon PostgreSQL (TLS connection string; server-side only)
                 ├─ Deterministic demo provider (no external API)
                 └─ Optional Groq API (backend key only; disabled)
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
- Session creation allows 100 attempts per IP per hour in the Render demo
  configuration (the local application default remains 10).
- Conversation requests default to 30 per IP and 20 per session per 10-minute
  window.
- A session can reserve at most 50 conversation turns over its lifetime.
- The backend reserves at most 200 provider calls per 24-hour window globally.
  Reservations are persistent and atomic across concurrent workers. Failed
  provider requests also consume a reservation to fail closed.
- `FORM_AI_LLM_ENABLED=false` disables provider calls. Set it in the backend
  environment and restart/reload the service to apply the emergency stop.
- The Pages Function replaces the client-supplied `X-FormAI-Client-IP` header
  with Cloudflare's `CF-Connecting-IP`. The backend uses that value only after
  the gateway-secret middleware has authenticated the request; otherwise it
  falls back to the socket peer or explicitly configured trusted proxy.

Counters store hashed IP/session rate-limit identifiers and aggregate counts,
not prompts or application fields. The global counter is a call-count budget:
it does **not** calculate tokens, dollars, or enforce Groq billing limits.
Provider-side spend alerts/limits and an operator response procedure remain
separate requirements.

SQLite uses a busy timeout to tolerate brief write contention and is for local
development only. Production settings reject SQLite. The backend supports
PostgreSQL using psycopg 3; Render's `postgres://` and standard
`postgresql://` connection strings are normalized to SQLAlchemy's psycopg
driver URL. The upsert-based counters use PostgreSQL's native atomic upserts.
The live database-backed `/healthz` endpoint checks Neon connectivity.

The same-origin Cloudflare Pages Function is implemented at
`functions/api/[[path]].js`. It validates an HTTPS backend origin, fails closed
if gateway configuration is missing, removes any client-supplied
`X-FormAI-Gateway-Secret` and forwarded-IP headers, then injects its
server-side gateway secret and a server-derived client IP. It preserves
session cookies and CSRF headers,
enforces a 64 KiB request-body cap, avoids caching API responses, and returns
generic errors if the backend cannot be reached. Automated tests cover the
function and static security headers. The live `/api/health` route succeeded
through Pages, and a direct unauthenticated Render API health request was
rejected. Full public session and conversation behavior still needs a fresh
end-to-end verification after the demo-provider configuration is applied.

Set `FORM_AI_BACKEND_URL` to the Render service's HTTPS origin and
`FORM_AI_GATEWAY_SECRET` to the generated secret in Cloudflare Pages
environment settings. Store the latter as a Pages secret, never in Wrangler
vars, browser code, or a `VITE_*` setting. Configure production and preview
environments deliberately; do not enable public previews with production
secrets. Keep the Render origin protected by the backend check, configure
Cloudflare rate/body rules as an additional layer, and verify direct-origin
requests fail. Production requires the gateway secret even if the LLM is off.

`FORM_AI_PUBLIC_API_LIMITS_CONFIGURED=true` is an operator assertion required
to start production with a Groq key; it does not install or verify edge
controls. Keep Groq disabled until Cloudflare protections and emergency
disablement are verified. The deterministic demo provider does not require an
API key and must not make external model calls. The currently deployed
backend must be redeployed with `FORM_AI_LLM_ENABLED=true` and
`FORM_AI_LLM_PROVIDER=demo` for public conversation requests to work.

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

### Cloudflare Pages setup

The repo includes `wrangler.toml` for the Pages project name and Vite build
output, a root `functions/` API proxy, and `public/_headers` for browser
security headers. Build from the repository root with `npm ci` and
`npm run build`; the output directory is `dist`. Do not select a Python/Vercel
preset or set the Pages root directory to `backend`.

The deployed Pages project is named `formai`. Its non-secret
`FORM_AI_BACKEND_URL` binding is in `wrangler.toml`; the gateway credential is
stored as a production Pages secret, never in Wrangler vars or browser code.
To redeploy after a code change:

1. Keep `FORM_AI_BACKEND_URL` set to the Render HTTPS origin (without `/api`
   or a path).
2. Keep `FORM_AI_GATEWAY_SECRET` synchronized with the backend-generated
   Render secret; never print or commit it.
3. Build and deploy from the repository root with
   `npm run build` and `npx wrangler pages deploy dist --project-name formai`.
4. Verify static security headers, API gateway forwarding, session cookies,
   rate limits, and that direct requests to the Render origin without the
   secret are rejected.

Cloudflare Pages static assets are free; Pages Function requests count toward
the Workers plan. Cloudflare documents a free-plan allowance of 100,000
Workers/Pages Function requests per UTC day. Review current Cloudflare
usage/pricing before exceeding the free allowance.

## Backend

Install `backend/requirements.txt` in the backend runtime environment. It
includes the psycopg 3 binary driver for PostgreSQL and excludes test-only
dependencies; use `backend/requirements-dev.txt` for local development and
test execution. Render runs from the `backend` root directory with:

```sh
uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
```

The platform must provide the `FORM_AI_*` variables below. Do not commit the
real `.env` file or put backend variables in the frontend build environment.
For production, `FORM_AI_ENVIRONMENT=production`,
`FORM_AI_SESSION_COOKIE_SECURE=true`, and a high-entropy
`FORM_AI_GATEWAY_SECRET` are mandatory. Restrict CORS to the deployed app
origin if browser JavaScript calls the backend directly. The preferred
same-origin Pages Function architecture needs no cross-origin allowlist, so
leave `FORM_AI_CORS_ORIGINS` empty in that setup. Production rejects wildcard
and non-HTTPS CORS origins. The gateway secret must be at least 32 characters
and generated randomly. The Groq key is required only when Groq is enabled;
the limits acknowledgement is also required before production startup with a
configured, enabled Groq key.

The committed examples are for local development. In particular,
`FORM_AI_SESSION_COOKIE_SECURE=false`, localhost CORS origins, and SQLite are
development values; production must not copy them unchanged. Development mode
does not require a gateway secret, but production always does.

| Variable | Required/configuration |
|---|---|
| `FORM_AI_ENVIRONMENT` | Set to `production` for a deployment. Production startup fails unless secure session cookies are enabled. |
| `FORM_AI_DATABASE_URL` | Required in production and must be a PostgreSQL connection URL. Set the Neon connection string in Render's backend secret/environment settings; use the pooled Neon URL with TLS (`sslmode=require`). `postgres://` and `postgresql://` are normalized to the psycopg driver. SQLite remains the local-development default and is rejected in production. |
| `FORM_AI_CORS_ORIGINS` | Comma-separated exact HTTPS browser origins, with no path or trailing slash. Leave empty for same-origin Pages Function proxying. Wildcard and HTTP origins are rejected in production. |
| `FORM_AI_SESSION_COOKIE_SECURE` | Must be `true` in production; authentication and CSRF cookies are sent only over HTTPS. |
| `FORM_AI_GATEWAY_SECRET` | Mandatory in production. Random server-side secret shared only between the Pages Function and backend secret stores. |
| `FORM_AI_MAX_REQUEST_BODY_BYTES` | Defaults to `65536` (64 KiB); allowed range is 1 KiB–1 MiB. |
| `FORM_AI_TRUSTED_PROXY_IPS` | Empty by default. Comma-separated trusted proxy IPs/CIDRs. Only when the direct peer matches this list will the configured client-IP header be trusted. |
| `FORM_AI_TRUSTED_PROXY_HEADER` | `cf-connecting-ip` by default; alternatively `x-real-ip`. Only trust it when `FORM_AI_TRUSTED_PROXY_IPS` is correctly configured for the direct proxy. |
| `FORM_AI_SESSION_CREATION_RATE_LIMIT` | Defaults to 10 per IP in local configuration; the Render demo Blueprint sets 100 per IP. |
| `FORM_AI_SESSION_CREATION_RATE_WINDOW_SECONDS` | Defaults to 3600 seconds. |
| `FORM_AI_CONVERSATION_IP_RATE_LIMIT` | Defaults to 30 requests per IP per window. |
| `FORM_AI_CONVERSATION_SESSION_RATE_LIMIT` | Defaults to 20 requests per session per window. |
| `FORM_AI_CONVERSATION_RATE_WINDOW_SECONDS` | Defaults to 600 seconds. |
| `FORM_AI_SESSION_MAX_CONVERSATION_TURNS` | Defaults to 50 lifetime reserved turns per session; starting a new session creates a new allowance. |
| `FORM_AI_GLOBAL_LLM_CALL_LIMIT` | Defaults to 200 provider-call reservations globally per period. This is not a token or cost limit. |
| `FORM_AI_GLOBAL_LLM_PERIOD_SECONDS` | Defaults to 86400 seconds. |
| `FORM_AI_LLM_ENABLED` | Defaults to `true` for local development. The Render Blueprint enables the deterministic `demo` provider; it makes no external model calls. Set `false` and restart/redeploy to stop conversation processing. |
| `FORM_AI_SESSION_COOKIE_SAMESITE` | Defaults to `lax` for same-site/local development. Set to `none` only when frontend and API are cross-site; `none` requires `FORM_AI_SESSION_COOKIE_SECURE=true`. |
| `FORM_AI_PUBLIC_API_LIMITS_CONFIGURED` | Defaults to `false`. A production backend with a configured, enabled Groq provider refuses startup until this is `true`. It is only an operator acknowledgement; it does not enforce or verify Cloudflare rules. |
| `FORM_AI_LLM_PROVIDER` | `demo` for deterministic, keyless conversation; `groq` for the optional external provider; `none` to disable conversation. |
| `FORM_AI_LLM_MODEL` | Defaults to `openai/gpt-oss-20b`. |
| `FORM_AI_LLM_BASE_URL` | Defaults to `https://api.groq.com/openai/v1`. |
| `FORM_AI_LLM_API_KEY` | Required only when using Groq. Supply via the hosting provider's secret manager; never use a `VITE_` variable. The `demo` provider ignores this setting. |
| `FORM_AI_LLM_TIMEOUT_SECONDS` | Defaults to 30 seconds; maximum accepted value is 120 seconds. |
| `FORM_AI_CONSENT_VERSION` | Consent notice version recorded by the backend. |

The Render health check is `GET /healthz` (it checks database connectivity and
returns only readiness status). The protected `GET /api/health` also reports
whether a conversation provider is configured/available without returning a
key. This is a configuration check, not an external Groq authentication test.
Run `python -m app.providers.llm.check_connection` manually only when you
intend to make a real Groq request; it prints a sanitized success or failure.

## Free-tier Render and Neon setup

1. Create a Neon account and a PostgreSQL project on the Free plan. The
   currently published plan is $0/month, requires no credit card, and includes
   1 GB storage per project and 100 compute-hours per project. Compute scales
   to zero after inactivity; free plan recovery history is limited. Treat this
   as hackathon-demo storage only, and use synthetic data.
2. In Neon, copy the pooled connection string for the project's database and
   role. Keep it secret. It must include TLS (`sslmode=require`); do not put it
   in this repository, frontend variables, or browser code.
3. Review `render.yaml` on the intended GitHub branch. It uses the `backend`
   directory, Python `3.14.10`, the FastAPI entry point `app.main:app`, and
   `/healthz`. It defines only the existing free Render web service and does
   not provision a database or Cloudflare resources.
4. Update the existing `formai-api` Render service/Blueprint; do not create
   duplicate cloud resources. Preserve the existing Neon connection string,
   gateway secret, and Cloudflare project configuration.
5. Apply `FORM_AI_LLM_ENABLED=true` and `FORM_AI_LLM_PROVIDER=demo` from the
   reviewed Blueprint, then redeploy the existing backend. This enables only
   the deterministic local provider; it does not call Groq and requires no
   model API key. Keep `FORM_AI_PUBLIC_API_LIMITS_CONFIGURED=false`.
6. Keep Groq disabled until Cloudflare rate/body controls and the emergency
   disable procedure are verified. Do not add a Groq API key for the demo.
7. For the same-origin Pages Function, keep CORS origins empty and cookies
   `Secure`/`HttpOnly` with `SameSite=Lax`. After the backend is healthy,
   verify `/api/health` through Pages reports `conversation_provider: demo`,
   then run the public synthetic workflow.

Render's free web service can sleep after 15 minutes without traffic, causing
roughly one-minute cold starts, and its filesystem is ephemeral. Neon Free is
external PostgreSQL; the backend connects over TLS with the secret
`FORM_AI_DATABASE_URL`. This avoids Render's paid database but does not
provide a private Render-network database connection. Neither free tier
provides production uptime or backup guarantees. Check current provider
limits before deploying; usage beyond free allowances can make service
unavailable or require a paid upgrade.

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

The schema is currently initialized with SQLAlchemy `create_all`; a
PostgreSQL advisory transaction lock serializes startup schema creation if
deployments overlap. This creates missing tables, but it does not alter
existing tables or replace a migration framework. Review every future schema
change and introduce/run a migration before deploying model changes that need
DDL. The session-credentials table is additive, but sessions created before
per-session authentication have no credential and cannot be restored by the
new client. Existing rows are not deleted; those sessions must be replaced
with new sessions unless a separately reviewed migration is designed.

The Neon PostgreSQL project provides remote persistence while it remains
within free-tier limits, but the free tier does not include scheduled
backups/point-in-time restore guarantees. Use only synthetic demo data and
export anything you need to keep. The current schema has no automated
retention cleanup. Do not scale multiple backend workers/instances until
connection-pool sizing, migrations, backups, and concurrency have been
reviewed.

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
  reload the service to stop new provider requests. A `demo` provider makes
  no external model calls. Keep any Groq key in Render's backend secret store
  only, and do not configure one for the public demo.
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
- PostgreSQL is supported by the backend, but a Neon database, production
  migrations, backup/restore, retention cleanup, and monitoring are not
  configured. Do not use real or sensitive data.
- Use synthetic data only. Groq receives submitted conversation text and
  relevant draft context when enabled. Browser speech services may process
  audio separately; FormAI does not store raw audio.
- Monitor `/healthz`, protected `/api/health`, provider errors, database
  storage, and backups without logging request bodies, API keys, gateway
  secrets, transcripts, or application field values.
