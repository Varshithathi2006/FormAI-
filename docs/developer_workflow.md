# Developer workflow: Wispr Flow

## Role separation

Wispr Flow is a developer productivity/dictation tool, not a FormAI runtime
speech provider. It must not be added as a dependency of the FormAI app, used
to transcribe customer audio, or treated as a substitute for the speech
provider abstraction under `src/services/speech`.

## Investigation in this environment

- No Wispr-specific MCP tools or server-configuration tool were exposed in the
  current Copilot/VS Code agent session.
- A read-only fetch of the provided `https://api.wisprflow.ai/connect/mcp`
  endpoint returned HTTP 405 for GET. That does not establish which MCP
  methods the service supports.
- An unauthenticated MCP `initialize` POST to the same endpoint returned
  HTTP 401 with `invalid_token`. No credentials were available in this
  session, so an authenticated initialize or `tools/list` exchange was not
  performed.
- No authenticated MCP `initialize`/`tools/list` exchange could be verified
  in this agent session. Therefore available Wispr tool names, dictation
  workflows, authentication requirements, and supported capabilities remain
  unverified; this project does not claim the integration works.
- VS Code versions that support MCP can configure MCP servers through their
  user/workspace MCP configuration, but this session does not expose a Wispr
  connection or configure it. Do not paste credentials into this repository.

## Recommended manual workflow

Until the MCP server's capabilities and authentication are verified, use
Wispr's desktop dictation in the normal developer workflow: dictate an
instruction, debugging report, documentation draft, or test scenario into the
editor/chat input, review the transcription, then submit it. Keep dictated
customer data and secrets out of development prompts.

If you want to test the MCP connection, use Wispr's own application
instructions and a VS Code client that explicitly supports remote HTTP MCP
servers. Authenticate and approve the connection in that client, then inspect
the server's advertised tools before using them. Do not assume the endpoint
offers transcription APIs or that it can control this Copilot agent.

## Why it stays separate

Developer dictation is a human-to-development-tool workflow. FormAI speech is
a customer-facing runtime capability with its own locale handling, consent,
microphone permissions, errors, and data lifecycle. Keeping these systems
separate prevents an editor integration from becoming an undocumented runtime
dependency or collecting customer audio.
