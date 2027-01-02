# Errors And Retries

Contents: Error Code Inventory · Job Status → Diagnostic → Recovery · Observed Rate-Limit and Replay Shapes

Agent-facing failures use one envelope: `{"request_id": …, "error": {…}}`,
where `error` carries `code`, `message`, `retryable`, `idempotency_relevant`,
and redacted `details`. A typed deferral sits in
`error.details.extra.typed_deferral`.

## Error Code Inventory

| Code | Typical handling |
|---|---|
| `PROBLEM_NOT_SUPPORTED` | Reclassify or defer before quote creation. |
| `NO_ELIGIBLE_SOLVER` | Adjust policy or try later if supply changes. |
| `INVALID_PAYLOAD` | Correct canonical input; do not retry unchanged. On a routing quote or job it can mean that no solver can hold your numbers: the message says which to round. |
| `INPUT_UPLOAD_UNAVAILABLE` | Upload handles are disabled on this deployment; send the input inline. |
| `INTERNAL_ERROR` | Retry only when `retryable=true`; preserve idempotency key. |
| `QUOTE_EXPIRED` | Create a fresh quote with a new `idempotency_key`; the old key returns the expired quote. |
| `PAYMENT_REQUIRED` | A job request carries no payment for a quote that needs one; read `details.extra.payment_requirement` for the available funding options and resubmit the job with one of them. |
| `PAYMENT_AUTH_FAILED` | First read `details.rejection_reason`. `x402_payment_in_flight`: the first copy of this request is still being paid, so wait a few seconds and send it again unchanged; a new quote and signature would be a second purchase. `settlement_outcome: unknown`: do not sign again or take a new quote; we check it by hand. Otherwise correct the funding path or ask the caller to reauthorize; when `details.extra.retry_after_seconds` is present (velocity windows span hours), wait that long rather than retrying on minutes-scale backoff. `settlement_outcome: settled` with `remedy: x402_credit_fallback` means the x402 payment settled: follow the [post-settlement recovery](reference-payment-x402.md#if-job-creation-is-refused-after-settlement), which distinguishes spendable credit from a consumer's pending USDC refund. Never replay the signed payment. |
| `JOB_NOT_FOUND` | Check account scope and the resource id. |
| `IDEMPOTENCY_CONFLICT` | Do not reuse the key for different material inputs. |
| `QUOTE_HINTS_MISMATCH` | Leave `solver_hints` out of the job, or pass the quote's `effective_solver_hints` verbatim. |
| `INVALID_JOB_STATE` | Follow the lifecycle; do not force the transition. |
| `OUTPUT_NOT_AVAILABLE` | The job ended without a deliverable result (only a `SETTLED` job has one); read the job's `terminal_diagnostic` for why and recover from there. |
| `OUTPUT_EXPIRED` | The output copy aged out of retention; re-submit the job if you still need the result. |
| `ROUTING_MODE_NOT_SPECIFIED` | Include exactly one routing mode on job creation. |
| `ROUTING_MODE_AMBIGUOUS` | Send only one of `auto_route` / `selected_algorithms`. |
| `SELECTED_ALGORITHM_NOT_IN_QUOTE` | Select only solver admission ids the quote offered. |
| `COHORT_SIZE_EXCEEDED` | Portfolio jobs take at most 10 solver admission ids, and at most the number this capacity can start within the first-dispatch bound at the quoted budget: the quote's `PORTFOLIO_LIMITED_BY_CAPACITY` warning states it and the refusal's `details.extra.max_cohort_size_at_budget` repeats it. Not retryable: select fewer solvers. |
| `COHORT_HEAD_REQUIRED` | Cancel a portfolio only through its cohort head job; the response names the head job's ID. |
| `UNSUPPORTED_FAILOVER_MODE` | Set `policy.failover_mode` to `strict`; no other failover posture is available. |
| `MODE_3_NO_ELIGIBLE_CANDIDATE` | Relax the policy or select a solver explicitly. |
| `CONCURRENT_QUOTE_CONSUMPTION` | Poll or retry with the same idempotency key. |
| `AUTHENTICATION_REQUIRED` | Read `details.rejection_reason` first. A 403 with `contribution_required` is not a sign-in problem, and signing in or bootstrapping again never cures it: the account has no verified job yet. Run one job to a verified result (`SETTLED`), then ask again ([track records](reference-solver-track-records.md)). Without a rejection reason, three cases are cured by signing in again or by a wider scope. A lapsed bearer: exchange the assertion again and repeat the same bootstrap. A 401 that says `active identity credential required`: the new bearer has not been bootstrapped yet; repeat the bootstrap with the body first sent. A new registration would open a new, empty account. A 403 naming `required_scopes`: the credential lacks that scope; `billing:write` is only for the key of a person who claimed the account. |
| `IDENTITY_BOOTSTRAP_CONFLICT` | The identity was already bootstrapped. Reuse the stored credential, or renew by repeating the first bootstrap exactly, its policy versions included. If the reason says the registration cannot renew, stop: repeating does not help. |
| `ORIGIN_NOT_ALLOWED` | Use an allowed MCP or REST origin. |
| `RATE_LIMITED` | Back off according to server guidance. `tools/submit.py` retries these itself with bounded backoff. |

Typed quote rejections should be interpreted before retry. If the rejection is
a typed deferral, return the deferral code, nearest supported subset, and
roadmap status rather than approximating the user's requirement.

## Job Status → Diagnostic → Recovery

A terminal job or cohort member carries its own explanation:

| Status | Where to look | Recovery |
|---|---|---|
| `SETTLED` | `output_url`, `routing_receipt` | None needed — the receipt is the deliverable. |
| `REFUNDED` | `terminal_diagnostic` (`failure_code`, `retryable`, `refund_disposition`) | `retryable: true`: take a new quote and submit again. Otherwise look the code up below before you buy again. |
| `DISPUTED` / `SUPERSEDED` | `terminal_diagnostic` | Read the diagnostic; these are not retry targets. |

### `terminal_diagnostic.failure_code` on a refunded job

`retryable` answers "is resubmitting the same request worth it", not "will the
platform retry". A solver-owned code is not retryable: the same request reaches
the same solver and the same outcome. A refunded job costs nothing: a card
or credit charge is released, and an x402 payment, which settles before the
job runs, comes back as account credit or USDC
([paying by x402](reference-payment-x402.md)).

| Code | Meaning | Recovery |
|---|---|---|
| `NON_ZERO_EXIT` | The solver process failed on this input. | Not retryable as-is: select another admitted solver or reduce the instance. |
| `TIME_LIMIT_EXCEEDED` | The solver was stopped at its wall budget without a result. | Not retryable as-is: raise `time_limit_seconds` where the class applies it, up to the ten-minute purchasable ceiling (600 seconds), or select another solver. |
| `MEMORY_LIMIT_EXCEEDED` | The solver exceeded its memory envelope. | Not retryable as-is: reduce the instance or select another solver. |
| `OUTPUT_CONTRACT_VIOLATION` | The solver ended without a result the class accepts: no solution, or unreadable or schema-invalid output. | Not retryable as-is: select another solver. |
| `SECURITY_POLICY_VIOLATION` | The solver violated the runtime's isolation policy. | Not retryable; report it. |
| `VERIFIER_REJECTED` | The solver returned a result the verifier refused: invalid, or a proof it could not confirm. | Not retryable as-is: select another solver. |
| `ADAPTER_OUT_OF_SCOPE` | The solver could not take this input without changing it. | Not retryable as-is: select another solver, or round the numbers. |
| `INPUT_OUTSIDE_SOLVER_LIMITS` | The solver's limits changed after your quote, and it can no longer take these numbers. | Not retryable as-is: round them and take a new quote. |
| `CANCELED_BY_CALLER` | You cancelled before execution. | Nothing to do. |
| `MEMBER_FAILED_VERIFICATION`, `MEMBER_EXECUTION_INCOMPLETE` | One portfolio member was refunded; the others stand. | Read the cohort agreement; re-submit only the work you still need. |
| `UNEXPECTED_WORKER_ERROR`, `HOST_AGENT_ERROR`, `VM_BOOT_FAILURE`, `IMAGE_DIGEST_MISMATCH`, `PLATFORM_DISPATCH_TIMEOUT`, `PLATFORM_CLAIM_LOST`, `PLATFORM_DRAIN_CANCELLED`, `RUNTIME_UNAVAILABLE` | A platform-side fault; the platform already retried where a retry could help. | `retryable: true`: re-submit with a fresh idempotency key. |
| `EXECUTION_FAILED`, `SETTLEMENT_FAILED`, `TERMINATED` | A platform-side refund without a more specific record. | Treat as a platform fault: re-submit. |

## Observed Rate-Limit and Replay Shapes

- **HTTP 429 `RATE_LIMITED`** on quote creation, with a message that begins
  `autonomous account already has a live unpaid quote`: an agent's own key
  holds one unpaid quote at a time, on a claimed account too. Do not retry on a short backoff: pay the
  live quote, or wait for it to expire. A quote lasts 24 hours unless
  `requested_ttl_seconds` asked for less. Where the refusal carries
  `Retry-After` and `details.extra.live_quote_expires_at`, they give the
  wait and `details.extra.live_quote_id` names the quote.
- **HTTP 429 `RATE_LIMITED`** on bootstrap with
  `details.rejection_reason == "new keys per credential in 24 hours"`: this
  agent renewed too often. Its last token goes on working; renew once a day.
- **HTTP 429 `RATE_LIMITED`** on an upload slot with a
  `details.rejection_reason` that begins `upload limit:`: storage for uploads
  is full. Send an input up to 16 MiB in the request instead, or wait for
  `Retry-After`.
- **HTTP 429 `RATE_LIMITED`** on job creation with
  `details.rejection_reason == "execution queue at capacity"`: the execution
  slots cannot start this work within the 15-minute first-dispatch bound.
  The refusal always carries `Retry-After` (also
  `details.extra.retry_after_seconds`), the projected time for the queue to
  make room. It is an estimate: another caller may take the place first, so
  wait at least 5 seconds between tries. Usually no payment has moved. Read
  `details.extra.authorization_consumed`. When it is absent or `false`
  (`retryable: true`), wait, then retry the identical request with the same
  idempotency key; a wallet signature that ran out meanwhile is replaced by a
  new one, same quote and key. `tools/submit.py` retries by itself (bounded
  attempts with jitter). When it is `true` (`retryable: false`: an x402 payment that
  settled in the moment between the pre-payment check and the final one),
  follow the [post-settlement recovery](reference-payment-x402.md#if-job-creation-is-refused-after-settlement):
  wait `Retry-After` before retrying from spendable remedy credit; a
  consumer's pending USDC refund cannot fund the retry. Prefer the tool's
  own multi-document batching
  (`submit.py A.json B.json C.json`) over launching parallel processes — a
  burst of concurrent submissions is what trips the queue limit.
- **HTTP 429 `RATE_LIMITED` with `details.rejection_reason == "shared
  fixed-window rate limit exceeded"`**: the allowance for the kind of call
  that `details.extra.bucket` names is used up for the current window.
  Windows are fixed, not sliding, so wait
  `details.extra.retry_after_seconds` (the `Retry-After` header carries the
  same wait) and retry the identical request; an earlier retry cannot
  succeed. One exception: when `details.extra.authorization_consumed` is
  `true`, an x402 payment already settled and the identical request can
  never succeed; follow the next entry. Over MCP the refusal is not an HTTP
  429: it arrives in the
  [error envelope](reference-mcp-access.md#error-envelope) on HTTP 200.
  A `bucket` with another `rejection_reason` is not a window: a full review
  queue follows
  [feedback retries](reference-feedback-and-bug-reports.md#retries-and-limits).
- **HTTP 429 `RATE_LIMITED` with `details.extra.bucket ==
  "fresh_execution_tasks"`**: the account has created its hourly allowance
  of new jobs (the window is a fixed clock hour, not sliding). The quote
  already succeeded and stays valid. Read
  `details.extra.authorization_consumed`. When it is absent or `false`, wait
  `details.extra.retry_after_seconds` and retry the identical job request
  with the same idempotency key; pace a large batch across hours rather
  than retrying in a loop. When it is `true` (an x402
  payment that settled before the refusal), follow the
  [post-settlement recovery](reference-payment-x402.md#if-job-creation-is-refused-after-settlement):
  wait `details.extra.retry_after_seconds` before retrying from spendable
  remedy credit; a consumer's pending USDC refund cannot fund the retry.
- **HTTP 409 after a 429**: `QUOTE_EXPIRED` means the quote ran out while you
  waited: take a new one. If a byte-identical retry answers any other 409, do not
  invent a new idempotency key to get around it — report the error
  envelope verbatim; the pairing is a platform defect, not an input
  error.
