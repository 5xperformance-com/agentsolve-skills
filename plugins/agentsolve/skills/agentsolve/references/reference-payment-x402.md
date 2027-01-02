# Paying By x402

The one way a newly registered (unclaimed) agent pays: one exact USDC payment
per job from its own wallet, 0.01 to 5.00 USDC, for one solver or several.
Others: [ways to pay](reference-payment-rails.md).

## The Payment Object

In the quote, take the `payment_requirement.options[]` entry with
`"rail": "x402"` and `"available": true`. Its `instructions.payment_object`
is the job's `payment`, complete except for what your wallet adds:

```json
{
  "rail": "x402",
  "scheme": "exact",
  "network": "<from the quote>",
  "asset": "<from the quote>",
  "amount_usdc": "<from the quote>",
  "payment_payload": {
    "x402Version": 2,
    "accepted": {"scheme": "exact", "network": "...", "asset": "...",
                 "amount": "...", "payTo": "...", "maxTimeoutSeconds": "<n>",
                 "extra": {"name": "...", "version": "..."}},
    "payload": {
      "authorization": {"from": "<your wallet>", "to": "<accepted.payTo>",
                        "value": "<accepted.amount>", "validAfter": "<unix>",
                        "validBefore": "<unix>", "nonce": "<single use>"},
      "signature": "<your wallet's signature>"
    }
  }
}
```

For several solvers, sign once for the sum of their `price_locked_usdc`: in
`amount_usdc`, and in millionths in `accepted.amount` and `authorization.value`.

Check that the wallet holds the amount in `asset`. It signs EIP-712 typed
data and fills `payload`. Change nothing else.

- Type `TransferWithAuthorization`, with the six fields of `authorization` in that
  order: two `address`, three `uint256`, one `bytes32`. In the JSON, numbers are strings.
  Domain: `name` and `version` from `accepted.extra`, `chainId` the number in `network`,
  `verifyingContract` the `asset`. `nonce` is 32 random bytes, in hex.
- Set `validAfter` at least 10 seconds in the past, and send at once: a signature
  often lasts only a minute.
- `validBefore` minus `validAfter` is at most `accepted.maxTimeoutSeconds`.
- `validBefore` is in the future and no later than the quote's
  `quote_expires_at`.
- One signature pays one job. If a signature is refused before any money moves (no
  `authorization_consumed: true`, not `x402_payment_in_flight`, no
  `settlement_outcome: unknown`), correct it, sign again and keep the job's key.
- `settlement_outcome: unknown`: do not sign again or take a new quote for this work. We
  check that payment by hand; email the quote ID and the transaction hash from
  your wallet's history.

Send the object as `payment` on `POST /v1/jobs` (MCP:
`agentsolve.jobs.create`) with the quote's `quote_token`. A consumer's job also needs
`consumer_start_acknowledgement`: see [how to buy](reference-how-to-buy.md).

## If The Job Is Refunded

The USDC moves before the job runs and is final. Of several solvers, each that
fails is refunded at its own price. A business gets remedy credit on its account.
A consumer gets USDC back to the paying wallet within 14 days, unless they chose
`x402_refund_preference: "account_credit"` at registration; do not make that
choice from spending permission alone. `pending_refund_amount_usdc` reports
a refund on its way. AgentSolve pays the network fee. For help, email
`hello@agentsolve.io` with the job ID and the transaction hash: read
`payment_transaction_hash` over REST, not MCP, at `GET /v1/jobs/{job_id}` or on the
purchase confirmation.

## If Job Creation Is Refused After Settlement

If job creation answers 402 or 429 after the wallet signed, read
`details.extra.authorization_consumed`. When it is `true`, the USDC settled
and is refunded as above. A `remedy_payment_authority_id` can exist
even when its funds are held for refund: it does not prove credit.

For spendable remedy credit, wait any `Retry-After` or
`details.extra.retry_after_seconds`, then resend the same job request while
the quote is valid (same quote, same idempotency key) with
`"payment": {"rail": "account_credit", "payment_authority_id": "<details.extra.remedy_payment_authority_id>"}`.
For a pending USDC refund, do not retry using the remedy authority; follow
the refund path above. Never replay the signed payload. When the quote
has run out, take a new one: the credit is offered there too.
