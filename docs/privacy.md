# FormAI privacy and data handling

FormAI is a local prototype for preparing a savings-account application draft.
It does not open bank accounts, verify identity, or submit applications to
banks. It is not approved for real customer data.

## Consent and data lifecycle

- The consent screen explains the local prototype's limits before asking for
  an explicit choice.
- A session is created only after the user agrees to continue.
- Each grant or withdrawal creates a consent event tagged with the configured
  consent version.
- Withdrawing consent deletes saved conversation messages and clears the
  application data and field confirmations, then revokes that session's
  authentication credential. The session and withdrawal event remain in the
  database, but the client starts a new session to continue.
- “Delete session” removes the session and its associated data by database
  cascade.
- The SQLite database persists across refreshes and process restarts. Data
  remains until withdrawal/reset or manual database deletion; no automatic
  retention timer is implemented.
- The session identifier is kept in browser `localStorage`; it is not an
  authentication credential. The backend issues a per-session HttpOnly cookie,
  while the CSRF token is kept in a cookie and transient frontend memory.
  Application data is fetched from the backend and is not copied into browser
  storage.

## Minimized information

The initial draft schema includes name, date of birth, mobile number, address,
city, state, occupation, and account type. It deliberately excludes Aadhaar,
PAN, bank credentials, passwords, PINs, and OTPs. The interface tells users not
to provide these identifiers.

The backend rejects detected prohibited identifiers or credential patterns in
manual application-field updates. It redacts conversation text before storage
and provider submission, validates provider-extracted values, and withholds
detected sensitive legacy field values from provider context. Pattern matching
cannot identify every possible secret or misspelling; users must not enter
these values.

The consent notice tells users that the application conversation accepts
typed text and, when available, speech recognized by the browser's native Web
Speech API. FormAI does not create,
upload, or persist an audio recording. The browser/platform speech service may
process microphone audio outside FormAI; its handling depends on the browser,
operating system, and service provider. The interface discloses this before
recording, and only the transcript the user reviews and explicitly sends enters
the FormAI conversation workflow. Canceling recognition discards its
transcript.

Speech recognition is feature-detected at runtime and requires microphone
permission and a secure context (HTTPS, or localhost for development). Browser
support is inconsistent: it is commonly available in some Chromium-based
browsers, but browser versions and platform policies differ; FormAI does not
guarantee support based on a browser name. Runtime feature detection is
authoritative; if the API is missing, the microphone control is unavailable
and typing remains available. English (`en-IN`), Tamil (`ta-IN`), Hindi
(`hi-IN`), Malayalam (`ml-IN`), and Telugu (`te-IN`) are the prioritized
locales passed to the browser speech service. The service may not accept all
locales, and availability can vary by device; a failed/unsupported locale is
reported to the user. Typing remains available as a fallback.

Typed text, and a transcript only after the user sends it, plus current
application context are sent to Groq only when the backend explicitly uses the
`groq` provider and a key is configured. The API key remains on the backend
and is never sent to the browser. The explicit `demo` provider handles only
its supported guided field-collection flow, makes no external model calls, and
does not have general-purpose language understanding. Set
`FORM_AI_LLM_PROVIDER=none` or `FORM_AI_LLM_ENABLED=false` to disable
conversation processing.

## Logs and third parties

Application values and conversation bodies are not written to application
logs. HTTP logs contain request method, path, status, and timing metadata.
No external LLM request can be made until the local Groq API key is configured.
When configured, Groq is a third-party processor for conversation text and
current draft context. FormAI does not configure a separate speech service, analytics service, or bank
integration; the browser's own speech service may process audio as described
above.

## Security limitations

This prototype has per-session cookie authorization but no named-user identity,
account-level access controls, encryption-at-rest configuration, or a formal
independent security assessment. The backend implements exact-origin
production CORS validation, request-size limits, database-backed IP/session
rate limits, a per-session conversation-turn quota, and a global provider-call
count limit. These controls are not a substitute for edge protections,
provider spend limits, monitoring, backups, or operational incident response.
Local SQLite permissions depend on the machine and account. Do not treat the
prototype as a secure storage service and do not enter real customer data.
