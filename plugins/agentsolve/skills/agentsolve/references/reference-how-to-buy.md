# Buy One Job

Contents: Describe The Problem · Quote · Pay And Start · Wait, Then Read · If A Call Is Refused

Five calls. REST and MCP take the same bodies: as JSON over REST at `https://api.agentsolve.io`, as `arguments` over
MCP at `https://api.agentsolve.io/mcp`.

**Before you start.** The customer must be billed in the UK (GB) or the US. Paying
needs a wallet holding USDC on Base, unless the account already holds credit.
If you have neither, tell your person before you register. Read
[what you accept for your person](reference-terms-summary.md) first: registering
accepts it.

| Step | REST | MCP tool |
|---|---|---|
| 1. Sign in | follow [the sign-in page](https://agentsolve.io/auth.md) | the app's own sign-in, or the same page |
| 2. Describe the problem | the page of its class | the same page |
| 3. Quote, free | `POST /v1/quotes` | `agentsolve.quotes.create` |
| 4. Pay and start | `POST /v1/jobs` | `agentsolve.jobs.create` |
| 5. Wait, then read | `GET /v1/jobs/{job_id}` | `agentsolve.jobs.get` |

REST calls carry `Authorization: Bearer <token>`. An app's first quote returns an
approval link: give it to the person, never open it yourself, then repeat the call.

## Describe The Problem

Open the page of the class ([which class?](class-selection.md)). Copy its example
request and replace `input` with your data. If a rule you need is not on that
page, it is not supported: say so instead of leaving the rule out.

**Rounding.** For routing, send distances and times with at most 3 decimals. More
digits rule out some solvers or make them fail. The answer is checked against the
rounded numbers, so round travel times up when there are windows or a time limit.

## Quote

```json
{
  "idempotency_key": "monday-routes-quote-1",
  "problem_type": "1.2.vrp.cvrp",
  "problem_schema_version": "1.2.vrp.cvrp.input.v4",
  "input": {"id": "monday", "...": "see the class page"},
  "policy": {"max_price_usdc": "0.50"},
  "constraints": {"time_budget_ms": 30000},
  "requested_ttl_seconds": 900
}
```

- `time_budget_ms`: always set it for routing. Without it some routing solvers
  stop at their first rough answer. Up to 120000 costs nothing extra, so send that
  when unsure; the answer only takes longer. The most is 600000. Leave `constraints`
  out for newsvendor, which refuses it.
- `requested_ttl_seconds`: 900 leaves time for a busy queue. A quote otherwise lasts
  24 hours, and a new account holds one unpaid quote at a time.
- `idempotency_key`: a new one for every new quote and every new job. The same key
  returns the old quote, even an expired one (`quote_state: EXPIRED`).

The quote checks your input, free. Keep from the reply:

- `quote_token` and `quote_expires_at`
- `candidates[]`: the solvers that can take the job, each with
  `solver_admission_id`, its engine `solver_slot`, and `price_locked_usdc`, the
  whole price. No tax or fee is added to it.
- `effective_solver_hints`
- `payment_requirement.options[]`: use one with `"available": true`

**Which solver?** Each candidate takes your problem, and the same checker judges its
answer. A new account sees no quality figures, and no page here ranks them. Take one
you know, or `default_candidate_solver_admission_id`, which is a fixed order and not a
recommendation.

## Pay And Start

```json
{
  "idempotency_key": "monday-routes-job-1",
  "quote_token": "<from the quote>",
  "selected_algorithms": ["<a solver_admission_id from the quote>"],
  "solver_hints": {"time_limit_seconds": 30},
  "payment": {"rail": "account_credit", "payment_authority_id": "<from the quote>"}
}
```

- `selected_algorithms` takes the ID, not the engine name. To let the platform
  choose, send `"auto_route": true` instead, never both.
- `solver_hints` is the quote's `effective_solver_hints`, copied exactly. Leave it
  out when that is null.
- `payment` is the available option's `instructions.payment_object`. A new
  account pays from its wallet, which adds a signature:
  [paying by wallet](reference-payment-x402.md).
- For a consumer, add `consumer_start_acknowledgement` with the current terms
  version, only after the person has asked for the job to start at once and
  accepted that this ends their right to cancel once it is done.

**No reply? Send the identical request again, same key.** You get the same job
and pay once. If the repeat answers 402 with
`rejection_reason: x402_payment_in_flight`, the first request is still being paid:
wait a few seconds and send the same request again. **A new quote, key and signature
is a second purchase.**

## Wait, Then Read

Repeat the read every `recommended_poll_after_ms` until `terminal` is true. A job may
queue for minutes before its time budget starts. When it could not start within 15
minutes, the job is refused instead. `estimated_latency_p50_ms` counts no waiting.

- `SETTLED`: the answer is in `output`, the receipt in `routing_receipt`.
- `REFUNDED`: no answer, and a wallet payment comes back: to a business as AgentSolve
  credit, to a consumer as USDC. `terminal_diagnostic` says why. Choose another solver from a new quote, not the same one.

**Checked is not the same as best possible.** Every settled answer keeps every
rule you sent, and its total was recomputed. What more is known is in the receipt:

| In the receipt | Tell your person |
|---|---|
| `established_guarantee: global_optimality` | Proved best; for LP and QP, within the declared tolerance. Stop. |
| a claim of kind `solver_proved` | The solver says it is best; the checker did not confirm that. Stop. |
| neither, `terminated_reason: completed_before_budget` | A valid answer, not proved best. More time is unlikely to help. |
| neither, `budget_exhausted` | A valid answer, not proved best. Many routing solvers always use all their time, so this is a normal ending. Buy more time only for a large problem. |

Do not build your own solver or checker to confirm a settled answer.

## If A Call Is Refused

| Refusal | Do this |
|---|---|
| `QUOTE_HINTS_MISMATCH` | Copy the quote's `effective_solver_hints` into `solver_hints`. |
| `SELECTED_ALGORITHM_NOT_IN_QUOTE` | Send a `solver_admission_id` from this quote. |
| `QUOTE_EXPIRED` | Quote again with a new `idempotency_key`. |
| 402, `x402_payment_in_flight` | Wait, then send the same request again. Never pay anew. |
| `RATE_LIMITED`, "live unpaid quote" | Pay that quote, or wait until it expires. |
| `RATE_LIMITED`, "queue is at capacity" | Unless `authorization_consumed` is `true`, this request moved no money: wait `Retry-After`, then send it again, same key, with a new signature if the old one ran out. If the quote ran out, use a new quote and a new job key. |
| anything else | Look the code up in [errors](reference-errors-and-retries.md). |

If payment left the wallet but no job started, do not sign again: follow
[what happens next](reference-payment-x402.md#if-job-creation-is-refused-after-settlement).

More: [several solvers at once and other ways to pay](reference-payment-rails.md),
[inputs over 1 MiB](reference-large-inputs.md), [REST](reference-rest-access.md)
and [MCP](reference-mcp-access.md) details.
