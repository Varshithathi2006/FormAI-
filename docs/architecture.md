# FormAI architecture

## Current request flow

```text
React routes and accessible UI
  ├─ Experience preferences (language, text size, contrast)
  ├─ Session context (backend session id and consent state)
  └─ typed API services
        │ Vite /api proxy
        ▼
FastAPI routes
  ├─ session and consent services
  ├─ centralized savings-account field schema and validation
  ├─ conversation service → Groq (optional) or deterministic keyless demo
  └─ approved-draft PDF service
        ▼
SQLAlchemy models → SQLite (manual local development) or PostgreSQL (Compose)
```

## Frontend

`ExperienceContext` owns user-facing preferences. `SessionContext` restores the
backend session id from `localStorage`, while the browser automatically sends
the backend-issued HttpOnly session cookie. Session-scoped endpoints verify
that cookie against a server-side hash and the requested session id. Unsafe
requests and session reads also validate a CSRF token; the frontend bootstraps
it from `/api/csrf` and keeps it in memory. Draft/application and message
content are not mirrored into local storage. API errors are shown to the user;
there is no success-shaped offline fallback.

The `src/services/api` modules keep HTTP details out of route components.
`VITE_API_BASE_URL` defaults to `/api`, with Vite proxying requests to the local
FastAPI service.

## Backend and persistence

The backend is organized under `backend/app` by API, services, schemas, models,
providers, and database configuration. SQLAlchemy uses portable JSON and
standard relational fields to allow a PostgreSQL URL later. SQLite foreign-key
cascades are enabled.

Tables:

- `application_sessions`: language, consent status, stage, lifecycle timestamps.
- `consent_records`: versioned grant/withdrawal events.
- `conversation_messages`: user/assistant messages, only when a configured
  provider can process them.
- `conversation_extractions`: field/value, evidence, confidence, and update
  status associated with the submitted user message; removed with that message
  when consent is withdrawn.
- `application_drafts`: one draft per session, structured values,
  confirmations, validation status, and approval status.
- `session_credentials`: a per-session authentication-token hash and CSRF-token
  hash and expiry. Raw authentication tokens are only set as HttpOnly cookies;
  reset deletes the credential with the session, and withdrawal revokes it.

The session cookie does not represent a named user or organization. There is no
login/identity system. Session creation and conversation requests have
database-backed IP/session limits and a separate global Groq-call budget;
deterministic demo turns do not consume the external-provider budget.

The backend form definition is published by the application schema endpoint.
The frontend consumes that endpoint rather than maintaining a second field
list. Pydantic remains the request/validation layer; tests check the schema
against the Pydantic application model.

## Conversation and AI provider

`LanguageModelProvider` is a provider-neutral interface. The Groq adapter uses
the OpenAI-compatible Chat Completions API for a response and structured field
extraction. Provider, model, base URL, timeout, and key are loaded from
`backend/.env`; the default model is `openai/gpt-oss-20b`. The key is held as a
secret backend setting and is never returned by the API or written to
application logs. With the default `groq` provider and a blank key, the app
selects a deterministic, rule-based demo provider. It asks for one field at a
time, supports a limited set of explicit phrases and formats, and requests a
spoken confirmation before accepting extracted values. It is not a language
model and does not have general-purpose language understanding. The health
endpoint reports this provider as `demo`. `FORM_AI_LLM_PROVIDER=none` explicitly
disables conversation assistance.

Run `python -m app.providers.llm.check_connection` from the backend directory
to send a minimal test prompt and check the configured Groq connection without
printing the key. When configured, conversation messages and the current
application context are sent to Groq; the local prototype must not be used
with real customer data.

The demo is labeled as a deterministic keyless mode; it is never passed off as
AI. The welcome page's conversation visual remains labeled sample content and
is not connected to application data.

## Local Compose deployment

`docker compose up` builds and launches PostgreSQL, the backend, and the Vite
production bundle served by Nginx. Nginx serves the single-origin frontend and
proxies `/api/*` to FastAPI. The local database is persisted in the
`formai-postgres` named volume. Compose installs Noto core fonts and HarfBuzz
support so generated PDFs can embed fonts and shape Hindi, Tamil, Malayalam,
and Telugu text. The application does not send audio to the backend.

## Speech

The application conversation uses a provider-neutral
`SpeechRecognitionProvider` interface. Its browser adapter uses native
`SpeechRecognition`/`webkitSpeechRecognition` when runtime detection finds it.
`useSpeechRecognition` owns listening, processing, transcript, timeout,
cancellation, and error states. The application page places the recognized
transcript in the same editable message box as typed text; only the normal
explicit Send action calls the existing conversation API. There is no separate
voice AI workflow, audio upload, or audio persistence. Recognition services
may process audio according to browser/platform behavior, and language support
is runtime-dependent. Typing remains available if recognition is unsupported.

## Documents and approval

The draft must be complete, valid, confirmed field-by-field, and explicitly
approved before the PDF endpoint returns a file. The PDF is generated in
memory and includes a prototype/non-submission notice. No bank submission
endpoint exists.

## Local security boundary

CORS defaults are limited to the local Vite development origins and can be
overridden with a comma-separated environment setting. Per-session cookie
authorization protects session-scoped routes, but there is no named-user login
or identity system. Request-size limits and database-backed IP/session, turn,
and provider-call quotas are implemented; production secret management,
edge protections, and operational safeguards must still be configured by the
host. This prototype is not suitable for real customer data or bank deployment.
