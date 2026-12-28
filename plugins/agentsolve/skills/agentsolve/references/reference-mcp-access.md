# MCP Access

Beyond [how to buy](reference-how-to-buy.md): connecting a client, approval, and
what the server does not do. Each tool takes the REST request body as its
`arguments` and returns the REST response: `agentsolve.quotes.create`,
`agentsolve.jobs.create`, `agentsolve.jobs.get`. Only REST shows a job's
`payment_transaction_hash`.

## Connecting And Approval

Add `https://api.agentsolve.io/mcp` to the client. A client that signs in through
the browser needs one approval per app. Its first tool call is refused 403 with an
approval link: give the person that link, ask them to approve within 15 minutes,
then repeat the call. Never open or approve it yourself. A consumer account cannot
create jobs through a client approved this way. To disconnect a client, the person
opens `/connect/apps` on the API origin and signs in.

A client without a browser registers over HTTP as `GET /auth.md` says, ending with
`POST /v1/identity/bootstrap`, then sends the bearer. MCP has no registration or
bootstrap tool.

## Lifecycle Setup

AgentSolve uses Streamable HTTP at `/mcp` with JSON-RPC POST requests. External MCP
clients perform `initialize`, send `notifications/initialized`, then use
`tools/list` and `tools/call`; `ping` is answered for liveness. Those
lifecycle POSTs, `ping` and `tools/list` answer without a bearer, and a
signed-out `tools/list` shows the nine tools needed to buy; after a sign-in it shows
every tool your scopes allow.
Signed out, `agentsolve.problems.list`, `agentsolve.schemas.get`, `agentsolve.menus.get` and
`agentsolve.payments.capabilities` answer too. Any other signed-out `tools/call` is answered
401 with a `WWW-Authenticate` header naming
`/.well-known/oauth-protected-resource/mcp`.

Lifecycle is connection setup only. AgentSolve does not issue
`MCP-Session-Id`, does not expose MCP resources or prompts, does not provide
server-push progress streams, and does not ship a stdio package. Use ordinary
job polling for product state. Official Streamable HTTP clients should send
`Accept: application/json, text/event-stream`; the server remains tolerant of
older client headers.

## Polling-First Behavior

`agentsolve.jobs.create` returns `job_id`, `status`, `terminal`,
`recommended_poll_after_ms`, `poll_tool`, and `poll_url` where relevant. Use
`agentsolve.jobs.get` until terminal. Do not hide long-running solve work inside
one tool call.

## Error Envelope

MCP JSON-RPC failures place the stable typed error envelope under
`error.data.agentsolve_error`. Read `code`, `message`, `retryable`,
`idempotency_relevant`, and redacted `details`.

A connected client already lists its tools. The full tool list, scopes,
idempotency rules and solver hints are in
[reference-mcp-tools.md](reference-mcp-tools.md).
