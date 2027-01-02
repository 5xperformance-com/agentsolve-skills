# REST Access

Beyond [how to buy](reference-how-to-buy.md): registering, renewing, and the
parts of a job a first purchase does not need. The address is
`https://api.agentsolve.io`; bodies are JSON.

## Registering

`GET /auth.md` is the page to follow. Its last step is one call:

```json
{"principal_type": "business", "billing_country": "GB",
 "terms_version": "<from /auth.md>", "privacy_version": "<from /auth.md>",
 "x402_remedy_version": "<from /auth.md>",
 "data_processing_version": "<from /auth.md>"}
```

sent to `POST /v1/identity/bootstrap`. `principal_type` is `business` or
`consumer`. A US billing address also needs `billing_state` and
`billing_postal_code`. On a new registration, a version that is not current is refused with
`INVALID_PAYLOAD`, naming the policy and its current version. Do not guess
registration or token endpoints: `GET /.well-known/oauth-protected-resource`
names the issuer.

## Identity And Renewal

REST and MCP share one identity; MCP has no separate bootstrap tool. Bootstrap
returns stable subject, account and credential IDs. The exact same call again
returns those IDs without showing the one-time recovery code again; changed
declarations fail with `IDENTITY_BOOTSTRAP_CONFLICT`. A token lasts about a day.
To renew, exchange the assertion again and repeat the same bootstrap body, with the
policy versions you first sent, even when `/auth.md` now names newer ones; until then the new token answers 401.
No person is needed. After a person claims the account, the agent is first moved to a
registration of its own and then renews the same way. Renew once a day: past 30 new
tokens in 24 hours the bootstrap answers 429
`RATE_LIMITED`, with the wait in `Retry-After`, and the last token goes on working.

An unclaimed account pays for each job in USDC from its own wallet, 0.01 to 5.00
USDC a job. A person claiming the account adds card payments and funded credit, which the
agent spends within a limit that person gives it. That is not open to new customers yet.

## Choosing The Solver

There is no default. A job names exactly one of: `selected_algorithms` with one
ID, `selected_algorithms` with 2 to 10 different IDs for a portfolio, or `auto_route: true`.
Auto-route runs the class's catalog default when it is an eligible candidate; only
when it is not are the others ranked by trust, then quality, then latency, then
price.

## The Quote, The Job And The Receipt

- `default_candidate_solver_admission_id` names the solver auto-route would try
  first. A quote with `requires_payment=false` takes a job without `payment`.
- Anything sent under `constraints`, including `time_budget_ms`, makes
  `effective_solver_hints` non-null. A job may leave it out; one that sends something
  else is refused with `QUOTE_HINTS_MISMATCH`. `requested_ttl_seconds` is 60 at the least.
- A consumer's job without `consumer_start_acknowledgement` is refused before
  payment as `INVALID_PAYLOAD` with `express_consumer_request_required`;
  `details.extra.terms_version` names the version to send.
- There is no event stream: polling `GET /v1/jobs/{job_id}` is the only way to
  learn that a job is done. Final states are `SETTLED`, `REFUNDED`, `DISPUTED` and
  `SUPERSEDED`.
- `output` holds the same bytes as `GET /v1/jobs/{job_id}/output`. Pass
  `include_output=false` to leave it out while polling a large job.
- On the receipt, `established_guarantee` is `global_optimality`, `validity`
  (checked, not proved best), `infeasibility` or `unverified`.
  `attestation.claims` is a list of `{kind, source, payload}`, where kind
  `solver_proved` is the engine's own proof. `price_locked_usdc` and `receipt_id`
  are there too.

Scopes, idempotency rules, every endpoint and body limits are in
[reference-rest-endpoints.md](reference-rest-endpoints.md).
