# FormAI

### Walk In. Speak. Apply.

FormAI is an accessibility-first prototype that helps people prepare a
savings-account application draft through a guided conversation. People can
type or, where the browser supports it, speak naturally; they can review and
correct the information before approving a local draft.

> **Prototype notice:** FormAI does not open bank accounts, verify identity, or
> submit applications to banks. Do not enter real customer, identity, or
> banking information.
>
> **Public deployment notice:** FormAI remains a hackathon prototype and is
> **not a production banking service**. A public demo is hosted at
> `https://formai-3n8.pages.dev` with a same-origin Cloudflare Pages gateway,
> FastAPI on Render, and PostgreSQL on Neon. On 2026-11-30, the frontend,
> backend readiness endpoint, and same-origin gateway health route responded
> successfully; direct unauthenticated access to the backend API was rejected.
> The deployed backend reported `conversation_provider: not_configured`, so
> conversation submission is not currently ready on the public deployment.
> Groq remains disabled. Use only synthetic information; do not enter real
> customer, identity, or banking data.

## The problem

Banking forms can be difficult to navigate for older adults, first-time bank
customers, people with limited literacy, and people who have visual or motor
access needs. FormAI explores a simpler way to prepare an application draft:
start with a conversation, make the captured information visible, and let the
person review it before anything is finalized.

## Features

- Guided savings-account application conversation with persistent sessions.
- A deterministic, keyless demo conversation for local and hackathon use; it
  asks one question at a time and makes no claim to be AI.
- English, Tamil, Hindi, Malayalam, and Telugu as the prioritized UI and
  conversation languages. Browser speech-recognition availability varies.
- Optional browser speech recognition with an editable transcript and typed
  text fallback.
- Live application summary with field status, editing, and clearing.
- Consent and privacy notice before beginning the conversation.
- Review, correction, and explicit draft confirmation before local PDF
  generation.
- Large, accessible controls, language preference, text-size controls, and
  high-contrast mode.
- FastAPI backend with a provider interface and optional Groq configuration.
- Per-session HttpOnly authentication cookie and CSRF validation.
- Backend request-size, IP/session rate, session-turn, and global LLM-call
  protections (see [deployment notes](docs/deployment.md)).

The welcome-page conversation illustration is sample content. It is not a
live AI response or extracted application data.

## How FormAI works

1. **Choose and consent:** Start a session, choose a preferred language, and
   review the prototype's privacy notice.
2. **Have a conversation:** Type a message or use browser speech recognition
   where available. The browser/platform speech service may process audio;
   the transcript is editable and is sent only after the user chooses Send.
3. **Review the draft:** With no Groq key, a deterministic local provider guides
   the user through the required fields. When configured, Groq can respond and
   extract structured fields. The user can edit or clear fields, confirm
   conversational read-backs, review missing information, and approve the draft.
4. **Create a local document:** After approval, FormAI can generate a PDF draft.
   It is not transmitted to a bank.

## Technology

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, React Router, Lucide,
  Vitest, and Testing Library.
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, SQLite for local
  development, and PostgreSQL for Compose and the Render/Neon deployment.
- **AI provider:** Provider-neutral interface with configurable Groq
  integration using the OpenAI-compatible API.
- **Speech:** Browser-native Web Speech API when available; no audio upload or
  audio storage by FormAI.

## Architecture overview

```text
User's browser
  └─ Cloudflare Pages (HTTPS)
       ├─ React app: accessible forms, session state, and speech adapter
       └─ Typed API services → Pages Function /api/*
                                (server-only gateway secret)
                                  └─ FastAPI on Render
                                       ├─ Sessions, consent, CSRF, abuse controls
                                       ├─ Conversation → Groq (optional)
                                       ├─ Application validation
                                       └─ Approved PDF draft
                                              │
                                              ▼
                                        SQLAlchemy → PostgreSQL
```

The frontend uses `VITE_API_BASE_URL` for the public API base URL; its default
is `/api`, with Vite proxying local requests to the backend. The backend owns
the Groq key and other server configuration. See
[docs/architecture.md](docs/architecture.md) for request flow and data
boundaries.

## Requirements

- Node.js 22 or newer and npm.
- Python 3.11 or newer.

## Installation and local setup

### One-command Docker Compose setup

Requirements: Docker Desktop with the Compose plugin. From a clean clone, run
in PowerShell:

```powershell
docker compose up --build
```

Compose builds and starts PostgreSQL, the FastAPI backend, and the production
Vite/Nginx frontend. Open <http://localhost:8080>. The app API is available at
<http://localhost:8080/api/health>. Without a Groq key, the app uses the
deterministic keyless demo. Only synthetic information should be used.

To stop the app, press `Ctrl+C`, then run `docker compose down`. The local
PostgreSQL volume is retained; `docker compose down -v` removes that data.
Change `POSTGRES_PASSWORD` and `FORMAI_PORT` in `.env` only for local testing.
Never use these local defaults for a public deployment.

To enable Groq locally, put a valid `FORM_AI_LLM_API_KEY` in the untracked root
`.env` file. The key is passed only to the backend container and is never part
of the Vite build. Do not enter real customer information.

### Manual development setup

Run these commands from the project root in PowerShell:

```powershell
npm ci
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

The root `.env` is for frontend build-time settings. The backend reads
`backend/.env`. Both actual environment files are ignored by Git; the committed
examples contain no credentials.

### Configure the optional Groq provider

The backend defaults are:

```text
FORM_AI_LLM_PROVIDER=groq
FORM_AI_LLM_MODEL=openai/gpt-oss-20b
FORM_AI_LLM_BASE_URL=https://api.groq.com/openai/v1
```

Add a valid key only to `FORM_AI_LLM_API_KEY` in `backend/.env` (or the local
root `.env` when using Compose). Never put it in frontend variables, source
files, screenshots, logs, or commits. Without a key, the deterministic local
provider collects supported values and asks for confirmation; it is not an AI
model and does not provide general-purpose language understanding. Set
`FORM_AI_LLM_PROVIDER=none` to explicitly disable conversation assistance.

To explicitly test the real connection, run from the backend directory:

```powershell
..\.venv\Scripts\python.exe -m app.providers.llm.check_connection
```

This sends a minimal test prompt to Groq. It reports a sanitized result and
does not print the key. Conversation text and relevant draft context are sent
to Groq when the provider is enabled; use synthetic data only.

## Run frontend and backend

Open two terminals.

Backend, in the first terminal:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in the second terminal from the project root:

```powershell
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8000`. The local SQLite
database is created at `backend/formai.db` when the backend starts from its
directory. Useful endpoints are `http://127.0.0.1:8000/api/health` and
`http://127.0.0.1:8000/docs`.

## Testing

From the project root:

```powershell
npm test
npm run build
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

`backend/requirements-dev.txt` includes the backend test dependencies;
`backend/requirements.txt` is for runtime installation.
GitHub Actions runs the frontend tests/build and backend test suite on pushes
and pull requests.

Full-stack browser tests require Docker Compose to be running at
`http://127.0.0.1:8080`. Install Playwright's Chromium browser once with
`npx playwright install chromium`, then run:

```powershell
npm run test:e2e
```

The browser suite uses synthetic values and simulated browser speech events.
It verifies transcript-to-API-to-draft integration but does not test a
physical microphone or an external browser/platform speech service.

## Privacy and security

- FormAI is a prototype, not a bank service. It does not verify identity or
  submit applications.
- The application draft is stored by the backend. Local SQLite data is not
  encrypted by FormAI and remains until reset/withdrawal or manual deletion;
  no automatic retention period is implemented.
- Session-scoped API access uses a random HttpOnly cookie and CSRF checks. This
  is not named-user login or account-level identity.
- Production API routes require a server-side gateway secret. The future
  Cloudflare Pages Function removes any client-supplied gateway header and
  injects the secret from server-side configuration. The backend rejects
  direct unauthenticated API requests.
- Rate/usage counts are stored in the application database. The global LLM
  limit counts reserved calls, not tokens or dollars, and is not a hard
  financial spending cap.
- The Groq key is server-side only. Groq receives submitted conversation text
  and relevant draft context when configured.
- FormAI does not upload or persist audio. Browser/platform speech services
  may process microphone audio under their own behavior and policies. Speech
  availability and supported locales vary; typed input is always the fallback.
- The draft schema excludes Aadhaar, PAN, passwords, PINs, OTPs, and bank
  credentials. Do not provide these or real customer information.

Read [docs/privacy.md](docs/privacy.md) and
[docs/deployment.md](docs/deployment.md) before sharing or hosting the app.

## Current limitations

- Live Groq authentication and responses depend on a valid backend key and
  have not been verified by this repository setup.
- Browser speech recognition support and language coverage depend on the
  browser, operating system, locale, and speech service; there is no universal
  support guarantee.
- SQLite is for local/single-instance development. Persistent storage,
  migration tooling, backups, and multi-instance operation are not configured.
- There is no named-user login, automated session cleanup, or production
  operational monitoring. SQLite remains the local development database and
  does not support a multi-instance deployment.
- The gateway forwards health checks and direct unauthenticated backend API
  access is rejected, but Cloudflare edge rate/body rules have not been
  independently verified. Do not enable Groq publicly until those controls
  and the emergency disable procedure are verified. The current public
  deployment's conversation provider is not configured; see
  [deployment notes](docs/deployment.md).
- No bank integration or real application submission exists.
- The public deployment is not currently verified end-to-end for conversation,
  review, approval, or PDF generation.

## Future improvements

- Enable and verify the deterministic demo provider on the existing public
  backend, then retest the end-to-end flow through the public gateway.
- Add a reviewed migration strategy, durable persistence, backup, restore, and
  retention procedures before any use beyond a hackathon demo.
- Test browser speech behavior and language availability on target devices;
  evaluate optional speech providers only with an explicit privacy review.
- Improve field guidance and language coverage with accessibility testing from
  intended users.
- Conduct an independent security and privacy assessment before handling
  sensitive or real customer data.
