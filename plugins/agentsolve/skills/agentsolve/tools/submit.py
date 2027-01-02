#!/usr/bin/env python3
"""Submit translated canonical documents through quote -> job -> poll.

Reads one or more submission documents written by tools/translate.py, creates
a quote, resolves helper-supported funding (account-credit authority, trial
credit, eligible Stripe, then enrolled faucet fallback), creates
the job, polls to a terminal state, and writes results named after the source
instance (`foo.tsp` -> `foo.result.json`, plus a TSPLIB `foo.tour` for
`1.1.tsp` and a CVRPLIB `foo.sol` for `1.2.vrp.cvrp`). Use `--out-dir` to
write them where your task expects (for example `--out-dir solutions`); the
default is the document's own directory.

The quote remains authoritative for every rail. The tool signs nothing: when
x402 is the only way to pay, it writes the quote's payment template to
`STEM.x402.json` and exits with status 3; have your wallet sign it and re-run
the same command with `--x402-payment FILE`. The template asks for the summed
price of the solvers this run picks. Review-gated rails require their
documented quote payloads; this helper never invents them.

Every quote asks for a 15-minute lifetime (`--quote-ttl-seconds`): an
unclaimed account holds one unpaid quote at a time, so a failed run must not
leave a day-long one behind.

On completion stdout is one receipt-backed answer block per document: best
objective and winning engine, certificate status (proof language only when
a receipt certifies it), verified validity, price, receipt id, and one
winner line with stop/runtime/admission, plus one line per cohort member with
its selectable admission id. The block carries
every decision-relevant fact from the result artifacts, so nothing needs
to be re-read or re-verified; `--json` remains the machine summary.

Routing: the default runs the quote's default candidate solver — one engine,
one price. When the task asks for the best achievable answer, pass
`--portfolio` to run every eligible candidate on the quote (up to the cohort
cap of 10); the tool polls until the whole cohort finishes (reporting N/M
progress), obtains every settled member's result separately — one attributed
artifact per solver (`foo.<solver_admission_id>.result.json`, carrying that
member's own receipt), so a portfolio doubles as a benchmarking sweep — and
additionally emits the best result by the problem's objective sense as the
headline answer. `--select ADMISSION_ID [ADMISSION_ID ...]` takes ids from
the quote, never engine names, and
`--auto-route` uses the platform's deterministic catalog-default selection.
`--settled-threshold N` stops waiting once N members have settled and ranks
exactly the first N responses by settlement order — receipt timestamps, so
"call ten, keep the best of the first three" holds even when more members
finish between polls; the remaining members keep running server-side
(portfolio cancellation is all-or-none, so nothing is cancelable once any
member starts). If the cohort terminalizes with fewer than N settled
members, or any ranked member's evidence cannot be written, the command
fails without a headline answer: a "best" drawn from a silently reduced
subset is not evidence. The job price multiplies by the cohort size, and
portfolio jobs pay by x402 (one signature for the sum), account credit or
trial credit; the Stripe rail rejects portfolios by design.

Quote constraints: `--time-budget-ms N` buys the engines a solve-time
budget (the quote echoes the effective hints it bound), and
`--constraints JSON` passes any other quote constraint object. Both are
part of the idempotency key: re-quoting the same document with a larger
budget executes a fresh paid job instead of silently replaying the cheap
one. `--rerun` deliberately re-executes an identical submission (a paid
re-roll); without it, re-running the same command replays the previous
result at no extra cost. The polling deadline follows the purchased
budget automatically — the tool never sells a solve longer than its own
patience — and `--poll-timeout` overrides it.

`--quote-only` prices the submission without creating a job: a compact
table (engine, admission id, price, ceiling, rails) on stdout, with a
summary of the quote written to `STEM.quote.json` beside the results (or on
stdout under `--json`). `--detach` creates the
job and exits immediately, printing the job id and the exact resume
command; `--resume JOB_ID` (with the same document) polls an existing
job to completion and writes results. `--receipts-dir` separates the
per-member receipt artifacts from the deliverables directory.

Usage:
    python tools/submit.py DOC.canonical.json [MORE.canonical.json ...]
        [--portfolio | --select ADMISSION_ID [ADMISSION_ID ...] | --auto-route]
        [--settled-threshold N]
        [--time-budget-ms N] [--constraints JSON] [--rerun]
        [--quote-only | --detach | --resume JOB_ID]
        [--max-price-usdc X] [--max-concurrency N] [--quiet | --json]
        [--x402-payment FILE] [--quote-ttl-seconds N]
        [--base-url URL] [--out-dir DIR] [--receipts-dir DIR]
        [--poll-timeout SECONDS]

Environment: AGENTSOLVE_BASE_URL, AGENTSOLVE_API_TOKEN, AGENTSOLVE_DEV_SCOPES,
AGENTSOLVE_TRIAL_CREDIT_CODE, AGENTSOLVE_STRIPE_PAYMENT_INTENT_ID (an already
confirmed intent for the Stripe rail), AGENTSOLVE_MAX_PRICE_USDC (the price
ceiling per quote — default "1.00"; a portfolio's total is the SUM of member
prices and is checked against this same ceiling at job creation, so raise it
for large cohorts or pass --max-price-usdc).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import random
import re
import sys
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

try:
    from translate import NativeFormatError, write_sol, write_tour
except ModuleNotFoundError:  # imported from outside tools/ (wrappers, tests)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from translate import NativeFormatError, write_sol, write_tour

TERMINAL_STATUSES = {"SETTLED", "REFUNDED", "DISPUTED", "SUPERSEDED"}
CAPTURABLE_INTENT_STATUSES = {"requires_capture", "succeeded"}
COHORT_CAP = 10
MAX_REQUEST_ATTEMPTS = 4
HEARTBEAT_SECONDS = 30.0
# An unpaid quote blocks an unclaimed account's next quote until it expires,
# so the tool never leaves a day-long one behind.
DEFAULT_QUOTE_TTL_SECONDS = 900
MIN_QUOTE_TTL_SECONDS = 60
# Exit status when the only thing a run still needs is an x402 signature.
X402_HANDOFF_EXIT_CODE = 3
# On chain, USDC amounts are whole numbers of a millionth of a USDC.
USDC_BASE_UNITS = 1_000_000
# Refusals that mean account credit is too small for this purchase.
_CREDIT_TOO_SMALL = re.compile(
    r"insufficient_available_account_credit|\w+_cap_exceeded(?::[\d.]+)?"
)


class FundingError(SystemExit):
    """No payment option was fundable; the message enumerates recoveries."""


class X402PaymentRequired(SystemExit):
    """Only x402 can pay for this run; the caller's wallet must sign."""

    def __init__(
        self,
        message: str = "",
        *,
        quote: dict[str, Any] | None = None,
        option: dict[str, Any] | None = None,
        key: str | None = None,
    ) -> None:
        super().__init__(message)
        self.quote = quote or {}
        self.option = option or {}
        self.key = key


def _live_unpaid_quote_refusal(detail: str) -> dict[str, Any] | None:
    """The error object of a 429 that is the one-unpaid-quote rule, else None."""
    try:
        parsed = json.loads(detail)
    except json.JSONDecodeError:
        return None
    error = parsed.get("error") if isinstance(parsed, dict) else None
    if not isinstance(error, dict):
        return None
    details = error.get("details") if isinstance(error.get("details"), dict) else {}
    if details.get("rejection_reason") == "live_unpaid_quote" or (
        "already has a live unpaid quote" in str(error.get("message", ""))
    ):
        return error
    return None


def _live_unpaid_quote_message(
    method: str, url: str, error: dict[str, Any], retry_after: str | None
) -> str:
    details = error.get("details") if isinstance(error.get("details"), dict) else {}
    extra = details.get("extra") if isinstance(details.get("extra"), dict) else {}
    live = ""
    if extra.get("live_quote_id"):
        live = f" (quote {extra['live_quote_id']}"
        if extra.get("live_quote_expires_at"):
            live += f", which expires at {extra['live_quote_expires_at']}"
        live += ")"
    wait = f" The API says to wait {retry_after} seconds." if retry_after else ""
    return (
        f"{method} {url} was refused with HTTP 429: an unclaimed account holds "
        f"one unpaid quote at a time, and one is live{live}. Pay that quote, "
        "or wait for it to expire, then re-run; a short retry cannot help."
        f"{wait} Quotes from this tool last {DEFAULT_QUOTE_TTL_SECONDS // 60} "
        "minutes unless --quote-ttl-seconds says otherwise."
    )


def _retryable_rate_limit(status: int, detail: str) -> bool:
    """A 429 whose body does not explicitly say retryable=false, unless the
    body says the payment authorization was already consumed — replaying
    that request would retry a payment, not just a queue admission — or it
    is the one-unpaid-quote rule, which only paying or waiting clears."""
    if status != 429:
        return False
    if _live_unpaid_quote_refusal(detail) is not None:
        return False
    try:
        parsed = json.loads(detail)
    except json.JSONDecodeError:
        return True

    def find(node: Any, key: str) -> bool | None:
        if isinstance(node, dict):
            if key in node:
                return bool(node[key])
            for value in node.values():
                found = find(value, key)
                if found is not None:
                    return found
        return None

    if find(parsed, "authorization_consumed"):
        return False
    found = find(parsed, "retryable")
    return True if found is None else found


def request_json(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    from urllib import error, request

    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"} if body is not None else {}
    token = os.environ.get("AGENTSOLVE_API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    scopes = os.environ.get("AGENTSOLVE_DEV_SCOPES")
    if scopes:
        headers["x-agentsolve-scopes"] = scopes
    attempt = 0
    while True:
        attempt += 1
        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=60) as response:
                return json.loads(response.read().decode())
        except error.HTTPError as exc:
            detail = exc.read().decode()
            if _retryable_rate_limit(exc.code, detail) and attempt < MAX_REQUEST_ATTEMPTS:
                retry_after = exc.headers.get("Retry-After")
                try:
                    delay = float(retry_after) if retry_after else float(2**attempt)
                except ValueError:
                    delay = float(2**attempt)
                delay = min(delay, 30.0) + random.uniform(0.0, 0.5)
                print(
                    f"HTTP 429 on {method} {url}; retrying in {delay:.1f}s "
                    f"(attempt {attempt}/{MAX_REQUEST_ATTEMPTS})",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue
            live_quote = _live_unpaid_quote_refusal(detail) if exc.code == 429 else None
            if live_quote is not None:
                raise SystemExit(
                    _live_unpaid_quote_message(
                        method, url, live_quote, exc.headers.get("Retry-After")
                    )
                ) from exc
            raise SystemExit(f"{method} {url} failed with HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise SystemExit(
                f"{method} {url} failed before any HTTP response: {exc.reason}. "
                "If this runs in a network-restricted sandbox, allow access to "
                "the AgentSolve base URL and re-run."
            ) from exc


def load_document(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    for field in ("problem_type", "problem_schema_version", "payload"):
        if field not in document:
            raise SystemExit(f"{path}: submission document lacks {field!r}")
    return document


def source_stem(path: Path, document: dict[str, Any]) -> str:
    """The source instance's name without its native suffix (foo.tsp -> foo)."""
    name = document.get("source_file")
    if not isinstance(name, str) or not name:
        name = path.name
        if name.endswith(".canonical.json"):
            name = name[: -len(".canonical.json")]
    if name.endswith(".gz"):
        name = name[: -len(".gz")]
    stem, _, suffix = name.rpartition(".")
    return stem if stem and suffix else name


def routing_signature(routing: argparse.Namespace) -> str:
    if routing.auto_route:
        return "auto-route"
    if routing.select:
        return "select:" + ",".join(routing.select)
    if routing.portfolio:
        return "portfolio"
    return "default"


def quote_constraints(routing: argparse.Namespace) -> dict[str, Any] | None:
    """The quote constraints object this invocation asks for."""
    constraints: dict[str, Any] = {}
    extra = getattr(routing, "constraints", None)
    if isinstance(extra, dict):
        constraints.update(extra)
    time_budget_ms = getattr(routing, "time_budget_ms", None)
    if time_budget_ms is not None:
        constraints["time_budget_ms"] = time_budget_ms
    return constraints or None


DEFAULT_POLL_TIMEOUT_SECONDS = 900.0


def effective_poll_timeout(routing: argparse.Namespace) -> float:
    """The polling deadline this invocation waits out.

    An explicit ``--poll-timeout`` always wins. Otherwise the deadline
    follows what the invocation bought: the purchased solve budget plus
    the platform's first-dispatch bound (a queued job may lawfully wait
    up to 900 seconds before any worker picks it up, and verification
    and settlement ride inside that same headroom) — the tool must never
    sell a solve longer than its own patience. Budget-less submissions
    keep the flat default.
    """
    explicit = getattr(routing, "poll_timeout", None)
    if explicit is not None:
        return float(explicit)
    budget_ms = (quote_constraints(routing) or {}).get("time_budget_ms")
    if isinstance(budget_ms, (int, float)) and budget_ms > 0:
        return float(budget_ms) / 1000.0 + DEFAULT_POLL_TIMEOUT_SECONDS
    return DEFAULT_POLL_TIMEOUT_SECONDS


def resolved_max_price_usdc(routing: argparse.Namespace) -> str:
    """The price ceiling this invocation quotes under, flag over env."""
    return (
        getattr(routing, "max_price_usdc", None)
        or os.environ.get("AGENTSOLVE_MAX_PRICE_USDC")
        or "1.00"
    )


def stable_key(path: Path, document: dict[str, Any], routing: argparse.Namespace) -> str:
    """Deterministic per (document, constraints, price ceiling, routing).

    The idempotency key covers everything that changes what the platform
    is asked to do, so re-running an identical command replays the
    previous result while changing the time budget, constraints, price
    ceiling, or routing mode executes fresh. Nothing about the client-side
    filename enters the key — renaming a file must not buy a
    re-execution — so the readable prefix is the problem type, not the
    stem. --rerun salts the key for a deliberate paid re-roll of an
    identical submission.
    """
    del path
    hashed_document = {k: v for k, v in document.items() if k != "source_file"}
    parts = [
        json.dumps(hashed_document, sort_keys=True, separators=(",", ":")),
        json.dumps(quote_constraints(routing) or {}, sort_keys=True, separators=(",", ":")),
        resolved_max_price_usdc(routing),
        routing_signature(routing),
    ]
    if getattr(routing, "rerun", False):
        parts.append(f"rerun-{time.time_ns()}")
    digest = hashlib.sha256("\x00".join(parts).encode()).hexdigest()
    return f"{document['problem_type']}-{digest[:16]}"


def objective_sense(document: dict[str, Any]) -> str:
    """The direction "best" means for this document's objective_value.

    Each canonical class declares its direction its own way: LP/MILP carry
    ``objective.sense``, assignment a top-level ``sense``, newsvendor an
    ``objective`` string that starts with min/max; knapsack maximizes by
    definition, and every other launch class minimizes. Getting this wrong
    deliberately selects the worst solver in a portfolio.
    """
    payload = document.get("payload") or {}
    objective = payload.get("objective")
    if isinstance(objective, dict):
        sense = str(objective.get("sense", "")).lower()
        if sense in {"minimize", "min"}:
            return "min"
        if sense in {"maximize", "max"}:
            return "max"
    if isinstance(objective, str):
        if objective.startswith("max"):
            return "max"
        if objective.startswith("min"):
            return "min"
    payload_sense = str(payload.get("sense", "")).lower()
    if payload_sense == "max":
        return "max"
    if payload_sense == "min":
        return "min"
    if document.get("problem_type") == "9.1.knapsack":
        return "max"
    return "min"


def quote_ttl_seconds(routing: argparse.Namespace) -> int:
    """The quote lifetime this invocation asks for, flag over default."""
    return getattr(routing, "quote_ttl_seconds", None) or DEFAULT_QUOTE_TTL_SECONDS


def _quote_input(document: dict[str, Any]) -> Any:
    """The canonical input to quote.

    The MPS translator writes ``job_intent`` into every document, and the
    LP schema refuses the field, so it is left out for that class only.
    """
    payload = document["payload"]
    if (
        document.get("problem_type") == "2.1.lp"
        and isinstance(payload, dict)
        and "job_intent" in payload
    ):
        return {name: value for name, value in payload.items() if name != "job_intent"}
    return payload


def quote_body(
    key: str,
    document: dict[str, Any],
    *,
    constraints: dict[str, Any] | None = None,
    max_price_usdc: str | None = None,
    faucet_program_id: str | None = None,
    requested_ttl_seconds: int | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "idempotency_key": (
            f"{key}-faucet-{faucet_program_id}" if faucet_program_id else f"{key}-quote"
        ),
        "problem_type": document["problem_type"],
        "problem_schema_version": document["problem_schema_version"],
        "input": _quote_input(document),
        "policy": {
            "max_price_usdc": (
                max_price_usdc or os.environ.get("AGENTSOLVE_MAX_PRICE_USDC", "1.00")
            ),
        },
    }
    if requested_ttl_seconds is not None:
        body["requested_ttl_seconds"] = requested_ttl_seconds
    if constraints:
        body["constraints"] = constraints
    if faucet_program_id:
        body["funding_mode"] = "faucet"
        body["faucet_program_id"] = faucet_program_id
    return body


def routing_fields(quote: dict[str, Any], routing: argparse.Namespace) -> dict[str, Any]:
    """The explicit routing mode for POST /v1/jobs.

    Default: the quote's default candidate — one engine, one price. The
    --portfolio flag submits every eligible candidate on the quote so a
    best-solution-seeking task compares engines instead of trusting one.
    """
    if routing.auto_route:
        return {"auto_route": True}
    if routing.select:
        selected = list(routing.select)
        if len(selected) > COHORT_CAP:
            raise SystemExit(f"--select accepts at most {COHORT_CAP} admission ids")
        if len(selected) != len(set(selected)):
            raise SystemExit("--select admission ids must be unique")
        candidates = [
            candidate
            for candidate in quote.get("candidates", [])
            if isinstance(candidate, dict)
        ]
        allowed = {
            candidate.get("solver_admission_id")
            for candidate in candidates
            if candidate.get("solver_admission_id")
        }
        unknown = [candidate_id for candidate_id in selected if candidate_id not in allowed]
        if unknown:
            mapping = "\n".join(
                f"  {_quote_candidate_label(candidate)} -> "
                f"{candidate.get('solver_admission_id')}"
                for candidate in candidates
                if candidate.get("solver_admission_id")
            ) or "  (the quote lists no selectable candidates)"
            raise SystemExit(
                "--select accepts solver_admission_id values from this quote; "
                "engine names are not accepted\n"
                f"unrecognized: {', '.join(unknown)}\n"
                "allowed engine -> solver_admission_id:\n"
                f"{mapping}"
            )
        return {"selected_algorithms": selected}
    if routing.portfolio:
        candidate_ids = [
            candidate["solver_admission_id"]
            for candidate in quote.get("candidates", [])
            if isinstance(candidate, dict) and candidate.get("solver_admission_id")
        ]
        if not candidate_ids:
            raise SystemExit("--portfolio: the quote lists no candidates")
        if len(candidate_ids) > COHORT_CAP:
            print(
                f"--portfolio: quote lists {len(candidate_ids)} candidates; "
                f"submitting the first {COHORT_CAP} (cohort cap)",
                file=sys.stderr,
            )
            candidate_ids = candidate_ids[:COHORT_CAP]
        return {"selected_algorithms": candidate_ids}
    default_candidate = quote.get("default_candidate_solver_admission_id")
    if isinstance(default_candidate, str) and default_candidate:
        return {"selected_algorithms": [default_candidate]}
    return {"auto_route": True}


def _quote_candidate_label(candidate: dict[str, Any]) -> str:
    """The quote's human engine label, distinct from its selectable id."""
    slot = candidate.get("solver_slot") or candidate.get("engine_lineage_id")
    version = candidate.get("solver_version")
    if slot and version:
        return f"{slot} v{version}"
    if slot:
        return str(slot)
    return str(candidate.get("solver_admission_id") or "?")


def resolve_stripe_payment(base: str, key: str, quote: dict[str, Any]) -> dict[str, Any]:
    preconfirmed = os.environ.get("AGENTSOLVE_STRIPE_PAYMENT_INTENT_ID")
    if preconfirmed:
        return {"rail": "stripe", "payment_intent_id": preconfirmed}
    intent = request_json(
        "POST",
        f"{base}/v1/payments/stripe/payment-intents",
        {
            "quote_token": quote["quote_token"],
            "job_idempotency_key": f"{key}-job",
            "idempotency_key": f"{key}-pi",
        },
    )
    status = str(intent.get("status"))
    if status in CAPTURABLE_INTENT_STATUSES:
        return {"rail": "stripe", "payment_intent_id": intent["payment_intent_id"]}
    # FundingError, not a plain exit: an unconfirmed intent must not block
    # the faucet fallback when the account is enrolled in one.
    raise FundingError(
        f"Stripe PaymentIntent {intent.get('payment_intent_id')} is "
        f"{status!r} and cannot fund a job yet: it must be confirmed on the "
        "Stripe side first (client_secret "
        f"{intent.get('client_secret')!r}). Complete that confirmation, then "
        "re-run with AGENTSOLVE_STRIPE_PAYMENT_INTENT_ID set to the "
        "confirmed intent id."
    )


def funding_failure_message(
    requirement: dict[str, Any],
    available: dict[str, Any],
    *,
    cohort_size: int,
) -> str:
    """Only recoveries this caller can actually take, from this quote."""
    lines = [
        "no fundable payment option; quote offered " + json.dumps(sorted(available))
    ]
    guidance = requirement.get("funding_guidance")
    if guidance:
        lines.append(f"quote guidance: {guidance}")
    options = {
        str(option.get("rail")): option
        for option in requirement.get("options", [])
        if isinstance(option, dict)
    }
    account_credit_reason = (options.get("account_credit") or {}).get("unavailable_reason")
    if account_credit_reason == "payment_authority_expired":
        lines.append(
            "recovery (requires the billing:write scope): the spend "
            "authority expired — create a fresh one "
            "(POST /v1/payments/authorities) and re-run"
        )
    elif account_credit_reason == "payment_authority_revoked":
        lines.append(
            "recovery (requires the billing:write scope): the spend "
            "authority was revoked — create a fresh one "
            "(POST /v1/payments/authorities) and re-run"
        )
    elif account_credit_reason:
        lines.append(f"account_credit unavailable: {account_credit_reason}")
    if "trial_credit" in available:
        lines.append(
            "recovery: the quote lists trial_credit as available — set "
            "AGENTSOLVE_TRIAL_CREDIT_CODE to a held code and re-run"
        )
    if cohort_size > 1 and "stripe" in available:
        lines.append(
            "portfolio jobs pay by x402, account credit or trial credit; the "
            "Stripe rail rejects portfolios by design — pay by one of those "
            "or submit a single candidate"
        )
    return "\n".join(lines)


def _available_x402_option(quote: dict[str, Any]) -> dict[str, Any] | None:
    requirement = quote.get("payment_requirement")
    if not isinstance(requirement, dict):
        return None
    for option in requirement.get("options", []):
        if isinstance(option, dict) and option.get("rail") == "x402" and option.get("available"):
            return option
    return None


def with_x402_total(quote: dict[str, Any], routing_body: dict[str, Any]) -> dict[str, Any]:
    """The quote, its x402 option asking for what the chosen solvers cost.

    The option is written for one solver at the quote's price. The server
    accepts only the exact sum of the chosen solvers' locked prices.
    """
    chosen = routing_body.get("selected_algorithms") or []
    prices = {
        candidate.get("solver_admission_id"): candidate.get("price_locked_usdc")
        for candidate in quote.get("candidates", [])
        if isinstance(candidate, dict)
    }
    if not chosen or any(prices.get(admission_id) is None for admission_id in chosen):
        return quote
    total = _usdc_sum([prices[admission_id] for admission_id in chosen])
    if total is None:
        return quote
    priced = copy.deepcopy(quote)
    option = _available_x402_option(priced)
    payment = ((option or {}).get("instructions") or {}).get("payment_object")
    if isinstance(payment, dict):
        units = str(int(Decimal(total) * USDC_BASE_UNITS))
        payload = payment.get("payment_payload") or {}
        payment["amount_usdc"] = total
        if isinstance(payload.get("accepted"), dict):
            payload["accepted"]["amount"] = units
        authorization = (payload.get("payload") or {}).get("authorization")
        if isinstance(authorization, dict):
            authorization["value"] = units
    return priced


def signed_x402_file(routing: argparse.Namespace) -> Path | None:
    """Where the caller's signed x402 payment is, flag over environment."""
    supplied = getattr(routing, "x402_payment", None) or os.environ.get(
        "AGENTSOLVE_X402_PAYMENT_FILE"
    )
    return Path(supplied) if supplied else None


def _read_x402_payment(payment_file: Path) -> Any:
    try:
        return json.loads(payment_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"{payment_file}: cannot read the x402 payment: {exc}") from exc


def supplied_x402_payment(
    payment_file: Path, option: dict[str, Any] | None
) -> dict[str, Any]:
    """The job's x402 payment, from the payload the caller's wallet signed.

    The file is the tool's own ``STEM.x402.json`` with its payment signed in
    place, the whole payment object, or the signed ``payment_payload``
    alone. The tool adds nothing of its own: for a bare payload the other
    fields come from the quote's x402 option.
    """
    if option is None:
        raise FundingError(
            "an x402 payment was supplied, but this quote does not offer x402"
        )
    supplied = _read_x402_payment(payment_file)
    if isinstance(supplied, dict) and isinstance(supplied.get("payment_object"), dict):
        return supplied["payment_object"]
    if isinstance(supplied, dict) and supplied.get("rail") == "x402":
        return supplied
    if isinstance(supplied, dict) and "x402Version" in supplied:
        template = (option.get("instructions") or {}).get("payment_object") or {}
        return {**template, "payment_payload": supplied}
    raise SystemExit(
        f"{payment_file}: expected the signed STEM.x402.json, the whole x402 "
        "payment object, or the signed payment_payload"
    )


def resolve_payment(
    base: str,
    key: str,
    quote: dict[str, Any],
    *,
    cohort_size: int = 1,
    x402_payment_file: Path | None = None,
) -> dict[str, Any] | None:
    requirement = quote.get("payment_requirement")
    if not isinstance(requirement, dict) or requirement.get("requires_payment") is False:
        return None
    available = {
        str(option.get("rail")): option
        for option in requirement.get("options", [])
        if isinstance(option, dict) and option.get("available")
    }
    if x402_payment_file is not None:
        return supplied_x402_payment(x402_payment_file, available.get("x402"))
    if "account_credit" in available:
        option = available["account_credit"]
        payment_object = (option.get("instructions") or {}).get("payment_object") or {}
        validated = payment_object.get("payment_authority_id")
        # The quote validated this specific authority for the caller, class,
        # and amount; guessing another one from the account-wide list can
        # submit an authority the server rejects.
        if (
            isinstance(validated, str)
            and validated.startswith("pauth_")
            and "..." not in validated
        ):
            return {"rail": "account_credit", "payment_authority_id": validated}
        listing = request_json("GET", f"{base}/v1/payments/authorities")
        for authority in listing.get("authorities", []):
            if authority.get("status") == "active" and "account_credit" in (
                authority.get("rails") or []
            ):
                return {
                    "rail": "account_credit",
                    "payment_authority_id": authority["payment_authority_id"],
                }
    trial_code = os.environ.get("AGENTSOLVE_TRIAL_CREDIT_CODE")
    if "trial_credit" in available and trial_code:
        return {"rail": "trial_credit", "trial_credit_code": trial_code}
    if "stripe" in available and cohort_size <= 1:
        return resolve_stripe_payment(base, key, quote)
    raise FundingError(
        funding_failure_message(requirement, available, cohort_size=cohort_size)
    )


def _drawable(program: dict[str, Any]) -> bool:
    try:
        return float(program.get("remaining_grant_usdc") or 0) > 0
    except (TypeError, ValueError):
        return False


def discover_faucet_programs(
    base: str,
    problem_type: str,
    quote: dict[str, Any],
) -> list[str]:
    """Drawable faucet programs to try in order: the quote's advertisement
    first (already filtered to this problem type), then the account listing."""
    program_ids: list[str] = []
    requirement = quote.get("payment_requirement")
    if isinstance(requirement, dict):
        for program in requirement.get("faucet_programs") or []:
            if isinstance(program, dict) and program.get("program_id") and _drawable(program):
                program_ids.append(str(program["program_id"]))
    try:
        listing = request_json("GET", f"{base}/v1/payments/faucet-programs")
    except SystemExit:
        listing = {}
    for program in listing.get("programs", []):
        if not isinstance(program, dict) or not program.get("program_id"):
            continue
        allowed = program.get("allowed_problem_types")
        if allowed is not None and problem_type not in allowed:
            continue
        if not _drawable(program):
            continue
        if str(program["program_id"]) not in program_ids:
            program_ids.append(str(program["program_id"]))
    return program_ids


def job_body(
    key: str,
    quote: dict[str, Any],
    routing_body: dict[str, Any],
    payment: dict[str, Any] | None,
    *,
    faucet_program_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "idempotency_key": (
            f"{key}-faucet-{faucet_program_id}-job" if faucet_program_id else f"{key}-job"
        ),
        "quote_token": quote["quote_token"],
    }
    acknowledgement = os.environ.get("AGENTSOLVE_CONSUMER_START_TERMS_VERSION", "").strip()
    if acknowledgement:
        body["consumer_start_acknowledgement"] = acknowledgement
    body.update(routing_body)
    effective_hints = quote.get("effective_solver_hints")
    if effective_hints:
        body["solver_hints"] = effective_hints
    if payment is not None:
        body["payment"] = payment
    return body


def poll_job(
    base: str,
    job: dict[str, Any],
    timeout_seconds: float,
    *,
    settled_threshold: int | None = None,
    label: str = "job",
    quiet: bool = False,
) -> dict[str, Any]:
    """Poll until the whole request is finished.

    ``terminal`` is the aggregate signal: a portfolio head can be SETTLED
    while siblings still run, so status alone must never stop the poll when
    ``terminal`` is present. Progress lines are labelled with the instance
    so concurrent submissions stay legible, a heartbeat reports elapsed
    time during silent stretches, and the settled threshold stops the wait
    once at least N members have settled (the remaining members keep
    running server-side; portfolio cancellation is all-or-none). A poll
    may observe more than N settlements at once — ranking to exactly the
    first N by settlement order happens downstream from receipt
    timestamps.
    """

    def note(message: str) -> None:
        if not quiet:
            print(f"{label}: {message}", file=sys.stderr)

    job_id = job.get("job_id") or job.get("id")
    if not job_id:
        raise SystemExit("job response did not include job_id")
    started = time.monotonic()
    deadline = started + timeout_seconds
    observed = job
    last_progress: tuple[int, int, int] | None = None
    last_note = started

    def finished(final: dict[str, Any]) -> dict[str, Any]:
        members = final.get("cohort_members") or []
        if members:
            terminal_count = sum(1 for member in members if member.get("terminal"))
            settled_count = sum(
                1 for member in members if member.get("status") == "SETTLED"
            )
            note(
                f"cohort complete: {terminal_count}/{len(members)} members "
                f"terminal ({settled_count} settled)"
            )
        return final

    while time.monotonic() < deadline:
        terminal = observed.get("terminal")
        if terminal is True:
            return finished(observed)
        if terminal is None and str(observed.get("status")) in TERMINAL_STATUSES:
            return finished(observed)
        members = observed.get("cohort_members") or []
        now = time.monotonic()
        if members:
            terminal_count = sum(1 for member in members if member.get("terminal"))
            settled_count = sum(
                1 for member in members if member.get("status") == "SETTLED"
            )
            progress = (terminal_count, settled_count, len(members))
            if progress != last_progress:
                note(
                    f"cohort progress: {terminal_count}/{len(members)} members "
                    f"terminal ({settled_count} settled)"
                )
                last_progress = progress
                last_note = now
            if settled_threshold is not None and settled_count >= settled_threshold:
                note(
                    f"settled threshold reached ({settled_count}/{len(members)}); "
                    "ranking the first settled responses now — unfinished "
                    "members keep running server-side"
                )
                return observed
        if now - last_note >= HEARTBEAT_SECONDS:
            note(
                f"still waiting on {job_id} ({int(now - started)}s elapsed, "
                f"status {observed.get('status')})"
            )
            last_note = now
        wait_ms = int(observed.get("recommended_poll_after_ms") or 1000)
        time.sleep(max(wait_ms, 100) / 1000)
        observed = request_json("GET", f"{base}/v1/jobs/{job_id}")
    raise SystemExit(f"job {job_id} did not reach a terminal state within {timeout_seconds}s")


def _engine_label(receipt: dict[str, Any] | None) -> str | None:
    """The engine's human name off a receipt: backend and version, with
    the admission id as the fallback identity."""
    if not isinstance(receipt, dict):
        return None
    backend = receipt.get("solver_backend")
    version = receipt.get("solver_version")
    if backend and version:
        return f"{backend}-{version}"
    if backend:
        return str(backend)
    identity = (
        receipt.get("solver_slot")
        or receipt.get("engine_lineage_id")
        or receipt.get("solver_admission_id")
    )
    return str(identity) if identity else None


def _solver_label(member: dict[str, Any]) -> str:
    receipt = member.get("routing_receipt")
    if isinstance(receipt, dict):
        label = _engine_label(receipt)
        if label:
            return label
    return str(member.get("job_id"))


def _filename_safe(label: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "-" for char in label)


def _settlement_order_key(member: dict[str, Any]) -> tuple[str, int]:
    """Settlement order: receipt timestamp first, advertisement order as the
    tie-break; a member without a timestamp sorts last."""
    receipt = member.get("routing_receipt")
    recorded_at = (
        str(receipt.get("recorded_at")) if isinstance(receipt, dict) and receipt.get("recorded_at")
        else "9999"
    )
    position = member.get("cohort_position")
    return (recorded_at, position if position is not None else 0)


def collect_member_results(
    base: str,
    members: list[dict[str, Any]],
    document: dict[str, Any],
    stem: str,
    destination: Path,
    sense: str,
    *,
    settled_threshold: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], str | None, list[str]]:
    """Obtain every ranked member's result separately, then rank them.

    Each settled member in scope has its output fetched on its own and
    written as its own artifact (`{stem}.{engine}.result.json`, named by
    the engine off the member's own receipt), attributed via that receipt
    — a portfolio is a benchmarking sweep, and a result that is not
    separately recorded and attributed is lost to the comparison. With a
    settled threshold the scope is exactly the first N members by
    settlement order (receipt timestamps), even when more settled between
    polls; without one it is every settled member. The best ranked result
    by objective sense additionally becomes the headline answer. A
    refunded member contributes nothing. A ranked member whose evidence
    cannot be written is a failure the caller must see — silently
    incomplete benchmark evidence is worse than none.
    """
    summaries: list[dict[str, Any]] = []
    best_output: dict[str, Any] = {}
    best_job_id: str | None = None
    failures: list[str] = []
    ordered = sorted(
        members,
        key=lambda member: (
            member.get("cohort_position") if member.get("cohort_position") is not None else 0
        ),
    )
    settled = [member for member in ordered if member.get("status") == "SETTLED"]
    if settled_threshold is not None:
        ranked = sorted(settled, key=_settlement_order_key)[:settled_threshold]
    else:
        ranked = settled
    ranked_ids = {member.get("job_id") for member in ranked}
    for member in ordered:
        receipt = member.get("routing_receipt")
        entry: dict[str, Any] = {
            "job_id": member.get("job_id"),
            "status": member.get("status"),
            "solver_admission_id": (
                receipt.get("solver_admission_id") if isinstance(receipt, dict) else None
            ),
            "engine": _solver_label(member) if isinstance(receipt, dict) else None,
            "execution_time_ms": (
                receipt.get("execution_time_ms") if isinstance(receipt, dict) else None
            ),
            "ranked": member.get("job_id") in ranked_ids,
        }
        summaries.append(entry)
        if not entry["ranked"]:
            continue
        output_url = member.get("output_url")
        if not output_url:
            failures.append(
                f"{member.get('job_id')}: settled but advertises no output_url"
            )
            continue
        try:
            output = request_json("GET", f"{base}{output_url}")
        except SystemExit as exc:
            failures.append(f"{member.get('job_id')}: output not readable: {exc}")
            continue
        member_path = destination / (
            f"{stem}.{_filename_safe(_solver_label(member))}.result.json"
        )
        member_path.write_text(
            json.dumps(
                {
                    "problem_type": document["problem_type"],
                    "problem_schema_version": document["problem_schema_version"],
                    "job_id": member.get("job_id"),
                    "status": member.get("status"),
                    "solver_admission_id": entry["solver_admission_id"],
                    "routing_receipt": receipt,
                    "output": output,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        entry["result"] = str(member_path)
        value = output.get("objective_value")
        entry["objective_value"] = value
        if best_job_id is None:
            best_output, best_job_id = output, member.get("job_id")
            continue
        incumbent = best_output.get("objective_value")
        if value is None:
            continue
        if incumbent is None or (value > incumbent if sense == "max" else value < incumbent):
            best_output, best_job_id = output, member.get("job_id")
    return summaries, best_output, best_job_id, failures


def _integral(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def write_native_solution(
    document: dict[str, Any],
    output: dict[str, Any],
    stem: str,
    out_dir: Path,
) -> str | None:
    numbering = document.get("node_numbering")
    if not numbering:
        return None
    problem_type = document["problem_type"]
    if problem_type == "1.1.tsp" and isinstance(output.get("route"), list):
        tour_path = out_dir / f"{stem}.tour"
        tour_path.write_text(
            write_tour(output["route"], tuple(numbering), stem), encoding="utf-8"
        )
        return str(tour_path)
    if problem_type == "1.2.vrp.cvrp" and isinstance(output.get("routes"), list):
        routes = [
            [stop["node_id"] for stop in route.get("stops", [])]
            for route in output["routes"]
        ]
        sol_path = out_dir / f"{stem}.sol"
        sol_path.write_text(
            write_sol(routes, tuple(numbering), _integral(output.get("objective_value"))),
            encoding="utf-8",
        )
        return str(sol_path)
    return None


def _create_job_with_funding(
    base: str,
    key: str,
    document: dict[str, Any],
    quote: dict[str, Any],
    routing: argparse.Namespace,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Resolve funding and create the job, falling back across every
    drawable faucet program when no ordinary rail is fundable.

    Returns (job, active quote, routing body, funding rail). Each faucet
    program gets its own quote and job idempotency keys, and a quote or
    job failure against one program moves on to the next instead of
    ending the command.
    """
    routing_body = routing_fields(quote, routing)
    cohort_size = len(routing_body.get("selected_algorithms", [])) or 1
    if routing.settled_threshold is not None and routing.settled_threshold >= cohort_size:
        raise SystemExit(
            f"--settled-threshold {routing.settled_threshold} must be below "
            f"the cohort size ({cohort_size}); omit it to wait for the whole "
            "cohort"
        )
    quote = with_x402_total(quote, routing_body)
    signed_x402 = signed_x402_file(routing)
    try:
        payment = resolve_payment(
            base,
            key,
            quote,
            cohort_size=cohort_size,
            x402_payment_file=signed_x402,
        )
    except FundingError as unresolved:
        attempts: list[str] = []
        for program_id in discover_faucet_programs(base, document["problem_type"], quote):
            try:
                candidate = request_json(
                    "POST",
                    f"{base}/v1/quotes",
                    quote_body(
                        key,
                        document,
                        constraints=quote_constraints(routing),
                        max_price_usdc=getattr(routing, "max_price_usdc", None),
                        faucet_program_id=program_id,
                        requested_ttl_seconds=quote_ttl_seconds(routing),
                    ),
                )
            except SystemExit as exc:
                attempts.append(f"{program_id}: quote failed: {exc}")
                continue
            requirement = candidate.get("payment_requirement") or {}
            if requirement.get("requires_payment") is not False:
                attempts.append(f"{program_id}: quote still requires payment")
                continue
            # The faucet quote has its own candidate set; re-resolve the
            # cohort against it and revalidate the threshold — a program
            # that restricts solver families can shrink the cohort below N.
            try:
                faucet_routing = routing_fields(candidate, routing)
            except SystemExit as exc:
                attempts.append(f"{program_id}: routing incompatible: {exc}")
                continue
            faucet_cohort = len(faucet_routing.get("selected_algorithms", [])) or 1
            if (
                routing.settled_threshold is not None
                and routing.settled_threshold >= faucet_cohort
            ):
                attempts.append(
                    f"{program_id}: cohort resolves to {faucet_cohort} "
                    f"candidate(s), not above --settled-threshold "
                    f"{routing.settled_threshold}"
                )
                continue
            try:
                job = request_json(
                    "POST",
                    f"{base}/v1/jobs",
                    job_body(
                        key,
                        candidate,
                        faucet_routing,
                        None,
                        faucet_program_id=program_id,
                    ),
                )
            except SystemExit as exc:
                attempts.append(f"{program_id}: job creation failed: {exc}")
                continue
            print(
                f"funding fell back to faucet program {program_id}",
                file=sys.stderr,
            )
            return job, candidate, faucet_routing, f"faucet ({program_id})"
        x402_option = _available_x402_option(quote)
        if x402_option is not None and signed_x402 is None:
            # The quote is payable, only not by this tool: hand the exact
            # payment to the caller's wallet instead of failing.
            raise X402PaymentRequired(
                quote=quote, option=x402_option, key=key
            ) from unresolved
        detail = (
            "; ".join(attempts)
            if attempts
            else "no drawable faucet enrollment covers this problem type"
        )
        raise SystemExit(f"{unresolved}\nfaucet fallback: {detail}") from unresolved
    try:
        job = request_json(
            "POST", f"{base}/v1/jobs", job_body(key, quote, routing_body, payment)
        )
    except SystemExit as exc:
        if "QUOTE_EXPIRED" in str(exc):
            raise SystemExit(
                f"{exc}\nrecovery: the quote expired before the job was "
                "created, and nothing was charged. Re-run with --rerun to "
                "take a fresh quote; when paying by x402, sign the new "
                "STEM.x402.json and pass that file to --x402-payment"
            ) from exc
        if "portfolio_total_exceeds_price_ceiling" in str(exc):
            raise SystemExit(
                f"{exc}\nrecovery: a portfolio's price is the SUM of its "
                "member prices, checked against the quote's max_price_usdc "
                "ceiling at job creation — re-run with --max-price-usdc at or "
                "above the cohort total (or export AGENTSOLVE_MAX_PRICE_USDC; "
                "default 1.00), or narrow the cohort with --select"
            ) from exc
        # The quote checks credit against one solver's price, so credit it
        # offers can still be too small for the solvers this run chose.
        too_small = _CREDIT_TOO_SMALL.search(str(exc))
        x402_option = _available_x402_option(quote)
        if (
            too_small is not None
            and x402_option is not None
            and (payment or {}).get("rail") == "account_credit"
        ):
            raise X402PaymentRequired(
                "account credit does not cover this purchase "
                f"({too_small.group()}), and nothing was charged",
                quote=quote,
                option=x402_option,
                key=key,
            ) from exc
        raise
    rail = payment["rail"] if payment else "none required (requires_payment=false)"
    return job, quote, routing_body, rail


def write_x402_handoff(
    handoff: X402PaymentRequired, destination: Path, stem: str, path: Path
) -> X402PaymentRequired:
    """Write the quote's x402 payment template and say how to come back.

    Signing needs a wallet key, which never enters this tool: the caller's
    wallet completes the template and the next run submits it.
    """
    instructions = handoff.option.get("instructions") or {}
    handoff_path = destination / f"{stem}.x402.json"
    expires_at = handoff.quote.get("quote_expires_at")
    handoff_path.write_text(
        json.dumps(
            {
                "input_document": str(path),
                # The next run replays this exact quote under this key.
                "idempotency_key": handoff.key,
                "quote_id": handoff.quote.get("quote_id"),
                "quote_expires_at": expires_at,
                "payment_object": instructions.get("payment_object"),
                "note": instructions.get("note"),
                "next_step": (
                    "Have your wallet sign the USDC transfer authorization in "
                    "payment_object.payment_payload, write the signed "
                    "payload back into this file, and re-run the same "
                    "command with --x402-payment pointing at it, before the "
                    "quote expires."
                ),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    reason = str(handoff) or "this quote is payable by x402 only"
    return X402PaymentRequired(
        f"{stem}: {reason}. This tool does not sign payments. The payment "
        f"template is in {handoff_path}. Have your wallet sign the USDC "
        "transfer authorization it describes, valid for no longer than its "
        "maxTimeoutSeconds and ending before the quote "
        f"expires ({expires_at}). Write the signed payment_payload back into "
        "that file, then re-run the same command with --x402-payment "
        f"{handoff_path}.",
        quote=handoff.quote,
        option=handoff.option,
        key=handoff.key,
    )


def _print_warnings(label: str, container: dict[str, Any], quiet: bool) -> None:
    """Job and quote warnings reach the console when they matter, not
    buried at the tail of a result blob."""
    if quiet:
        return
    for warning in container.get("warnings") or []:
        if isinstance(warning, dict):
            print(
                f"{label}: warning {warning.get('code')}: {warning.get('message')}",
                file=sys.stderr,
            )


def _quote_summary(path: Path, quote: dict[str, Any]) -> dict[str, Any]:
    """Price an experiment before buying it: candidates with engine names
    and per-member prices, the ceiling, and the payment options."""
    requirement = quote.get("payment_requirement") or {}
    return {
        "input_document": str(path),
        "quote_id": quote.get("quote_id"),
        "complexity_tier": quote.get("complexity_tier"),
        "price_ceiling_usdc": quote.get("price_ceiling_usdc"),
        "effective_solver_hints": quote.get("effective_solver_hints"),
        "candidates": [
            {
                "solver_admission_id": candidate.get("solver_admission_id"),
                "engine": (
                    f"{candidate.get('solver_slot')}"
                    + (
                        f" v{candidate['solver_version']}"
                        if candidate.get("solver_version")
                        else ""
                    )
                ),
                "price_locked_usdc": candidate.get("price_locked_usdc"),
            }
            for candidate in quote.get("candidates") or []
            if isinstance(candidate, dict)
        ],
        "default_candidate_solver_admission_id": quote.get(
            "default_candidate_solver_admission_id"
        ),
        "requires_payment": requirement.get("requires_payment"),
        "payment_options": [
            {"rail": option.get("rail"), "available": option.get("available")}
            for option in requirement.get("options") or []
            if isinstance(option, dict)
        ],
        "warnings": quote.get("warnings") or [],
    }


def _objective_spread_note(
    stem: str, cohort: list[dict[str, Any]], quiet: bool
) -> None:
    ranked = [
        entry
        for entry in cohort
        if entry.get("ranked") and entry.get("objective_value") is not None
    ]
    if quiet or len(ranked) < 2:
        return
    values = [entry["objective_value"] for entry in ranked]
    parts = ", ".join(
        f"{entry.get('engine') or entry.get('solver_admission_id')}="
        f"{entry['objective_value']}"
        for entry in ranked
    )
    print(
        f"{stem}: cohort objectives: {parts} "
        f"(spread {max(values) - min(values)})",
        file=sys.stderr,
    )


def submit_one(
    base: str,
    path: Path,
    timeout_seconds: float,
    out_dir: Path | None,
    routing: argparse.Namespace,
) -> dict[str, Any]:
    document = load_document(path)
    stem = source_stem(path, document)
    destination = out_dir if out_dir is not None else path.parent
    destination.mkdir(parents=True, exist_ok=True)
    receipts_dir = getattr(routing, "receipts_dir", None)
    receipts_destination = receipts_dir if receipts_dir is not None else destination
    receipts_destination.mkdir(parents=True, exist_ok=True)
    quiet = bool(getattr(routing, "quiet", False))
    resume_job_id = getattr(routing, "resume", None)
    funding_rail: str | None = None
    if resume_job_id:
        job: dict[str, Any] = {"job_id": resume_job_id}
    else:
        key = stable_key(path, document, routing)
        signed_x402 = signed_x402_file(routing)
        if signed_x402 is not None:
            supplied = _read_x402_payment(signed_x402)
            if isinstance(supplied, dict) and isinstance(supplied.get("idempotency_key"), str):
                # The signed hand-off file names the quote it pays for, so
                # the run replays that quote whatever else changed.
                key = supplied["idempotency_key"]
        quote = request_json(
            "POST",
            f"{base}/v1/quotes",
            quote_body(
                key,
                document,
                constraints=quote_constraints(routing),
                max_price_usdc=getattr(routing, "max_price_usdc", None),
                requested_ttl_seconds=quote_ttl_seconds(routing),
            ),
        )
        if not (quote.get("quote_id") or quote.get("id")):
            raise SystemExit(f"{path}: quote response did not include quote_id")
        _print_warnings(stem, quote, quiet)
        if getattr(routing, "quote_only", False):
            quote_summary = _quote_summary(path, quote)
            if not getattr(routing, "json", False):
                quote_path = destination / f"{stem}.quote.json"
                quote_path.write_text(
                    json.dumps(quote_summary, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                quote_summary["quote_file"] = str(quote_path)
            return quote_summary
        try:
            job, quote, _, funding_rail = _create_job_with_funding(
                base, key, document, quote, routing
            )
        except X402PaymentRequired as handoff:
            raise write_x402_handoff(handoff, destination, stem, path) from handoff
        if not quiet:
            print(
                f"{stem}: funding rail {funding_rail}; "
                f"price_locked_usdc {job.get('price_locked_usdc')}",
                file=sys.stderr,
            )
        if getattr(routing, "detach", False):
            return {
                "input_document": str(path),
                "job_id": job.get("job_id"),
                "status": job.get("status"),
                "funding_rail": funding_rail,
                "price_locked_usdc": job.get("price_locked_usdc"),
                "detached": True,
                "resume": (
                    f"python tools/submit.py {path} --resume {job.get('job_id')}"
                    + (f" --out-dir {out_dir}" if out_dir is not None else "")
                ),
            }
    observed = poll_job(
        base,
        job,
        timeout_seconds,
        settled_threshold=routing.settled_threshold,
        label=stem,
        quiet=quiet,
    )
    _print_warnings(stem, observed, quiet)
    advisory = observed.get("improvement_advisory")
    if advisory and not quiet:
        print(f"{stem}: {advisory}", file=sys.stderr)

    members = observed.get("cohort_members") or []
    selected_job_id: str | None = observed.get("job_id")
    settled_members: str | None = None
    cohort: list[dict[str, Any]] = []
    failures: list[str] = []
    if members:
        cohort, output, selected_job_id, failures = collect_member_results(
            base,
            members,
            document,
            stem,
            receipts_destination,
            objective_sense(document),
            settled_threshold=routing.settled_threshold,
        )
        settled_count = sum(1 for entry in cohort if entry.get("status") == "SETTLED")
        settled_members = f"{settled_count}/{len(members)}"
        if (
            routing.settled_threshold is not None
            and settled_count < routing.settled_threshold
        ):
            failures.append(
                f"cohort terminalized with {settled_count} settled member(s); "
                f"--settled-threshold {routing.settled_threshold} cannot be "
                "satisfied"
            )
        if routing.settled_threshold is None and settled_count < len(members):
            # A partial cohort without an explicit threshold is a loud
            # failure, never a bare SETTLED headline from the remnant.
            shortfall = ", ".join(
                f"{member.get('job_id')} {member.get('status')}"
                + (
                    f" ({(member.get('terminal_diagnostic') or {}).get('failure_code')})"
                    if isinstance(member.get("terminal_diagnostic"), dict)
                    and (member.get("terminal_diagnostic") or {}).get("failure_code")
                    else ""
                )
                for member in members
                if member.get("status") != "SETTLED"
            )
            failures.append(
                f"cohort delivered {settled_count}/{len(members)} settled "
                f"members without --settled-threshold; non-settled: "
                f"{shortfall}"
            )
            if settled_count:
                failures.append(
                    "free recovery: rerun this document with the same routing, "
                    f"without --rerun, and add --settled-threshold {settled_count}"
                )
    else:
        output = observed.get("output") if isinstance(observed.get("output"), dict) else {}
        if str(observed.get("status")) != "SETTLED":
            diagnostic = observed.get("terminal_diagnostic")
            code = (
                diagnostic.get("failure_code") if isinstance(diagnostic, dict) else None
            )
            failures.append(
                f"job {observed.get('job_id')} terminalized "
                f"{observed.get('status')}" + (f" ({code})" if code else "")
            )
    # No headline or native answer on incomplete evidence: a "best" chosen
    # from a silently reduced subset looks like a normal result and is
    # worse than an explicit failure. A previous run's headline files are
    # removed too — a stale answer surviving a failed rerun reads as
    # current. Attributed member artifacts written above are preserved.
    if failures:
        for stale in (
            destination / f"{stem}.result.json",
            destination / f"{stem}.tour",
            destination / f"{stem}.sol",
        ):
            stale.unlink(missing_ok=True)
        raise SystemExit(
            f"{path}: cohort evidence incomplete — "
            + "; ".join(failures)
            + f"; attributed member artifacts remain in {receipts_destination}; no "
            "headline answer exists for this instance"
        )
    _objective_spread_note(stem, cohort, quiet)
    result_path = destination / f"{stem}.result.json"
    record = {
        "input_document": str(path),
        "problem_type": document["problem_type"],
        "problem_schema_version": document["problem_schema_version"],
        "status": observed.get("status"),
        # The headline number at the top level — no nested archaeology.
        "objective_value": (output or {}).get("objective_value"),
        "job": observed,
    }
    if members:
        # The headline answer is the selected member's output, not the
        # cohort head's, and the selected member's own receipt attests it.
        record["output"] = output
        record["selected_job_id"] = selected_job_id
        record["selected_member_receipt"] = next(
            (
                member.get("routing_receipt")
                for member in members
                if member.get("job_id") == selected_job_id
            ),
            None,
        )
        record["settled_members"] = settled_members
        record["cohort"] = cohort
    result_path.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    native_solution: str | None = None
    try:
        native_solution = write_native_solution(document, output or {}, stem, destination)
    except NativeFormatError as exc:
        print(f"{path}: native solution not written: {exc}", file=sys.stderr)
    summary = {
        "input_document": str(path),
        "status": observed.get("status"),
        "objective_value": (output or {}).get("objective_value"),
        "result": str(result_path),
        "native_solution": native_solution,
        "price_locked_usdc": observed.get("price_locked_usdc"),
    }
    if funding_rail is not None:
        summary["funding_rail"] = funding_rail
    if advisory:
        summary["improvement_advisory"] = advisory
    if members:
        summary["selected_job_id"] = selected_job_id
        summary["settled_members"] = settled_members
        summary["cohort"] = cohort
    return summary


def _certificate_note(receipt: dict[str, Any] | None, objective: Any) -> str:
    """Receipt-gated certificate vocabulary.

    Proof language requires the receipt's own certification —
    ``proved_optimal`` AND ``optimality_certified`` AND
    ``verified_validity`` — at gap zero with a bound equal to the
    delivered objective; a raw proof flag alone never creates the claim.
    "Verified" likewise requires ``verified_validity``; anything else is
    said plainly as unverified or no answer.
    """
    if objective is None:
        return "no answer recorded — nothing to certify"
    if not isinstance(receipt, dict):
        return "unverified (no receipt recorded for the selected answer)"
    if receipt.get("verified_validity") is not True:
        return "unverified (verified_validity is not true on the receipt)"
    bound = receipt.get("best_bound")
    gap = receipt.get("optimality_gap")
    if _receipt_certifies_objective(receipt, objective):
        return (
            f"proved optimal (bound {_integral(bound)}, gap 0) — terminal: "
            "no further round at any budget can improve it"
        )
    if receipt.get("proved_optimal") is True:
        return (
            "verified best-found (the receipt's proof claim does not "
            "certify this objective)"
        )
    if isinstance(gap, (int, float)) and gap > 0:
        return f"verified best-found (engine-reported gap {gap:.1%}, not a proof)"
    return "verified best-found (no optimality certificate)"


def _receipt_certifies_objective(receipt: Any, objective: Any) -> bool:
    if not isinstance(receipt, dict) or objective is None:
        return False
    bound = receipt.get("best_bound")
    gap = receipt.get("optimality_gap")
    return (
        receipt.get("proved_optimal") is True
        and receipt.get("optimality_certified") is True
        and receipt.get("verified_validity") is True
        and isinstance(gap, (int, float))
        and float(gap) == 0.0
        and isinstance(bound, (int, float))
        and float(bound) == float(objective)
    )


def _tied_proof_receipt(
    record: dict[str, Any], objective: Any, selected_receipt: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Prefer the selected receipt, then any ranked member proving the tie."""
    if _receipt_certifies_objective(selected_receipt, objective):
        return selected_receipt
    members = {
        member.get("job_id"): member.get("routing_receipt")
        for member in (record.get("job") or {}).get("cohort_members") or []
        if isinstance(member, dict)
    }
    for entry in record.get("cohort") or []:
        if (
            not isinstance(entry, dict)
            or entry.get("ranked") is False
            or entry.get("status") != "SETTLED"
            or entry.get("objective_value") != objective
        ):
            continue
        receipt = members.get(entry.get("job_id"))
        if _receipt_certifies_objective(receipt, objective):
            return receipt
    return None


def _usdc_sum(values: list[Any]) -> str | None:
    from decimal import Decimal, InvalidOperation

    total = Decimal("0")
    seen = False
    for value in values:
        if value is None:
            continue
        try:
            total += Decimal(str(value))
        except InvalidOperation:
            return None
        seen = True
    return str(total) if seen else None


def _member_lines(record: dict[str, Any]) -> list[str]:
    reasons = {
        member.get("job_id"): (member.get("routing_receipt") or {}).get(
            "terminated_reason"
        )
        for member in (record.get("job") or {}).get("cohort_members") or []
        if isinstance(member.get("routing_receipt"), dict)
    }
    lines = []
    for entry in record.get("cohort") or []:
        engine = entry.get("engine") or entry.get("solver_admission_id") or "?"
        objective = entry.get("objective_value")
        runtime_ms = entry.get("execution_time_ms")
        lines.append(
            "    {engine:<26} {objective:>12}  {status}  {reason}  {runtime}  "
            "id={admission}".format(
                engine=engine,
                objective="-" if objective is None else str(_integral(objective)),
                status=entry.get("status"),
                reason=reasons.get(entry.get("job_id")) or "-",
                runtime=(
                    f"{runtime_ms / 1000:.1f}s"
                    if isinstance(runtime_ms, (int, float))
                    else "-"
                ),
                admission=entry.get("solver_admission_id") or "-",
            )
        )
    return lines


def _stop_hint(record: dict[str, Any], receipt: dict[str, Any] | None) -> str | None:
    """Heuristic stop guidance from receipt facts — reasoning, not proof.

    "All settled members agree" may only be said when every settled
    member was actually examined: under a settled threshold, unranked
    settled members have unfetched objectives, so the hint stays silent.
    """
    if isinstance(receipt, dict) and receipt.get("terminated_reason") is None:
        return (
            "  stop hint: the winning receipt records no budget-exhaustion "
            "evidence; it does not indicate a larger-budget re-run."
        )
    objective = record.get("objective_value")
    settled = [
        entry
        for entry in record.get("cohort") or []
        if entry.get("status") == "SETTLED"
    ]
    if not settled or any(
        not entry.get("ranked") or entry.get("objective_value") is None
        for entry in settled
    ):
        return None
    if (
        len(settled) >= 2
        and objective is not None
        and all(entry["objective_value"] == objective for entry in settled)
        and isinstance(receipt, dict)
        and receipt.get("terminated_reason") == "completed_before_budget"
    ):
        return (
            "  stop hint: all settled members agree at "
            f"{_integral(objective)} and the winning engine finished inside "
            "its budget — a larger-budget re-run is unlikely to improve; buy "
            "another round only if a certificate is required."
        )
    return None


def _quote_block(summary: dict[str, Any]) -> str | None:
    """The compact price table for one --quote-only summary."""
    quote_file = summary.get("quote_file")
    candidates = summary.get("candidates")
    if not isinstance(quote_file, str) or not isinstance(candidates, list):
        return None
    stem = Path(quote_file).name.removesuffix(".quote.json")
    total = _usdc_sum(
        [candidate.get("price_locked_usdc") for candidate in candidates]
    )
    header = f"{stem}: quote {summary.get('quote_id')}"
    tier = summary.get("complexity_tier")
    if tier:
        header += f" (tier {tier})"
    header += f" — {len(candidates)} candidate" + ("s" if len(candidates) != 1 else "")
    if total is not None:
        header += f", portfolio total {total} USDC"
    ceiling = summary.get("price_ceiling_usdc")
    if ceiling is not None:
        header += f", ceiling {ceiling}"
    lines = [header, "  engine | solver_admission_id | USDC"]
    for candidate in candidates:
        lines.append(
            "    {engine} | {admission} | {price}".format(
                engine=candidate.get("engine")
                or candidate.get("solver_admission_id")
                or "?",
                admission=candidate.get("solver_admission_id") or "-",
                price=candidate.get("price_locked_usdc") or "-",
            )
        )
    rails = [
        str(option.get("rail"))
        for option in summary.get("payment_options") or []
        if option.get("available")
    ]
    if rails:
        lines.append("  payment rails available: " + ", ".join(rails))
    for warning in summary.get("warnings") or []:
        if isinstance(warning, dict):
            lines.append(
                f"  warning {warning.get('code')}: {warning.get('message')}"
            )
    lines.append(
        f"  quote summary: {quote_file}; submit by re-running without --quote-only"
    )
    return "\n".join(lines)


def _answer_block(summary: dict[str, Any]) -> str | None:
    """The compact receipt-backed answer for one submitted document."""
    result_path = summary.get("result")
    if not isinstance(result_path, str):
        return None
    try:
        record = json.loads(Path(result_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    job = record.get("job") or {}
    receipt = record.get("selected_member_receipt") or job.get("routing_receipt")
    receipt = receipt if isinstance(receipt, dict) else None
    objective = record.get("objective_value")
    members = job.get("cohort_members") or []
    if members:
        engine = next(
            (
                entry.get("engine") or entry.get("solver_admission_id")
                for entry in record.get("cohort") or []
                if entry.get("job_id") == record.get("selected_job_id")
            ),
            None,
        )
        price = _usdc_sum(
            [
                (member.get("routing_receipt") or {}).get("price_locked_usdc")
                for member in members
                if isinstance(member.get("routing_receipt"), dict)
            ]
        )
    else:
        engine = _engine_label(receipt)
        price = (receipt or {}).get("price_locked_usdc") or job.get("price_locked_usdc")
    name = Path(result_path).name
    stem = name.removesuffix(".result.json")
    headline = f"{stem}: {record.get('status')}"
    if objective is not None:
        headline += f" — best objective {_integral(objective)}"
        if engine:
            headline += f" by {engine}"
    proof_receipt = _tied_proof_receipt(record, objective, receipt)
    certificate_receipt = proof_receipt or receipt
    certificate = _certificate_note(certificate_receipt, objective)
    if proof_receipt and (
        not receipt or proof_receipt.get("receipt_id") != receipt.get("receipt_id")
    ):
        certificate += f" via {_engine_label(proof_receipt) or 'tied member'}"
        if proof_receipt.get("receipt_id"):
            certificate += f" ({proof_receipt['receipt_id']})"
    lines = [headline, f"  certificate: {certificate}"]
    facts = []
    if isinstance(receipt, dict) and receipt.get("verified_validity") is not None:
        facts.append(f"verified_validity={str(receipt['verified_validity']).lower()}")
    if price is not None:
        facts.append(f"{'cohort price' if members else 'price'} {price} USDC")
    if isinstance(receipt, dict) and receipt.get("receipt_id"):
        facts.append(f"receipt {receipt['receipt_id']}")
    if facts:
        lines.append("  " + "; ".join(facts))
    if isinstance(receipt, dict):
        decision = []
        reason = receipt.get("terminated_reason")
        runtime_ms = receipt.get("execution_time_ms")
        admission = receipt.get("solver_admission_id")
        decision.append(f"stop={reason or 'not_recorded'}")
        if isinstance(runtime_ms, (int, float)):
            decision.append(f"runtime={runtime_ms / 1000:.1f}s")
        if admission:
            decision.append(f"select={admission}")
        if decision:
            lines.append("  winner: " + "; ".join(decision))
    if members:
        settled = record.get("settled_members")
        lines.append(
            f"  members ({settled} settled; engine objective status stop runtime id):"
            if settled
            else "  members (engine objective status stop runtime id):"
        )
        lines.extend(_member_lines(record))
    hint = None
    if not proof_receipt:
        hint = _stop_hint(record, receipt)
    if hint:
        lines.append(hint)
    advisory = summary.get("improvement_advisory")
    if advisory:
        lines.append(f"  advisory: {advisory}")
    files = [result_path]
    if summary.get("native_solution"):
        files.append(str(summary["native_solution"]))
    lines.append("  files: " + ", ".join(files))
    return "\n".join(lines)


_ANSWER_FOOTER = (
    "The facts above are read from the result artifacts and the receipts "
    "recorded in them; the .result.json files add each member's full receipt and "
    "solution payload, and native solutions are already written. "
    "Re-reading them changes nothing above. Machine dump: --json."
)


def render_summaries(summaries: list[dict[str, Any]], *, machine: bool) -> str:
    """The final stdout: one compact line for machines, else one
    receipt-backed answer block per document."""
    if machine:
        return json.dumps(summaries, sort_keys=True, separators=(",", ":"))
    blocks: list[str] = []
    rendered_answer = False
    for summary in summaries:
        if summary.get("x402_payment_required"):
            blocks.append(
                f"PAYMENT NEEDED {summary.get('input_document')}: {summary['next_step']}"
            )
            continue
        if summary.get("error"):
            blocks.append(f"FAILED {summary.get('input_document')}: {summary['error']}")
            continue
        if summary.get("detached"):
            blocks.append(
                f"detached: {summary.get('job_id')} ({summary.get('status')}); "
                f"resume with: {summary.get('resume')}"
            )
            continue
        block = _quote_block(summary)
        if block is not None:
            blocks.append(block)
            continue
        block = _answer_block(summary)
        if block is None:
            blocks.append(json.dumps(summary, indent=2, sort_keys=True))
        else:
            blocks.append(block)
            rendered_answer = True
    if rendered_answer:
        blocks.append(_ANSWER_FOOTER)
    return "\n\n".join(blocks)


def _price_total(summaries: list[dict[str, Any]]) -> str | None:
    from decimal import Decimal, InvalidOperation

    total = Decimal("0")
    seen = False
    for summary in summaries:
        price = summary.get("price_locked_usdc")
        if price is None:
            continue
        try:
            total += Decimal(str(price))
        except InvalidOperation:
            return None
        seen = True
    return str(total) if seen else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Submit translated canonical documents through quote -> job -> "
            "poll. Routing default: the quote's default candidate (one "
            "engine, one price); --portfolio runs every eligible candidate "
            "(up to 10), polls the whole cohort with N/M progress, writes "
            "one attributed result per settled member, and emits the best "
            "by objective sense, at cohort-size times the price."
        )
    )
    parser.add_argument("documents", nargs="+", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--portfolio",
        action="store_true",
        help=(
            "run every eligible candidate on the quote (cohort cap 10), "
            "write one attributed result artifact per settled member, and "
            "emit the best by objective sense; price multiplies by cohort "
            "size. Pays by x402, account credit or trial credit."
        ),
    )
    mode.add_argument(
        "--select",
        nargs="+",
        metavar="ADMISSION_ID",
        help=(
            "run an explicit candidate cohort using solver_admission_id values "
            "copied from this quote, never engine names (1 id for a single "
            "engine, 2-10 for a portfolio)"
        ),
    )
    mode.add_argument(
        "--auto-route",
        action="store_true",
        help="use the platform's deterministic catalog-default selection",
    )
    parser.add_argument(
        "--settled-threshold",
        type=int,
        default=None,
        metavar="N",
        help=(
            "stop waiting once N cohort members have settled and rank "
            "exactly the first N responses by settlement order; unfinished "
            "members keep running server-side (portfolio cancellation is "
            "all-or-none). Requires a multi-member cohort and N below the "
            "cohort size."
        ),
    )
    parser.add_argument(
        "--time-budget-ms",
        type=int,
        default=None,
        metavar="N",
        help=(
            "quote constraint: solve-time budget in milliseconds, folded "
            "into the engines' effective hints (the quote echoes what it "
            "bound). Part of the idempotency key: a changed budget executes "
            "a fresh paid job instead of replaying"
        ),
    )
    parser.add_argument(
        "--constraints",
        type=str,
        default=None,
        metavar="JSON",
        help=(
            "additional quote constraints as a JSON object (merged with "
            "--time-budget-ms, which wins on conflict); part of the "
            "idempotency key"
        ),
    )
    parser.add_argument(
        "--rerun",
        action="store_true",
        help=(
            "deliberately re-execute an identical submission as a fresh "
            "PAID job (salts the idempotency key); without it, re-running "
            "the same command replays the previous result at no extra cost"
        ),
    )
    lifecycle = parser.add_mutually_exclusive_group()
    lifecycle.add_argument(
        "--quote-only",
        action="store_true",
        help=(
            "price the submission and stop, without creating a job: a "
            "compact table of candidates with engine names, selectable "
            "admission ids, per-member prices, the ceiling, and payment "
            "rails; a summary of the quote "
            "lands in STEM.quote.json (stdout under --json)"
        ),
    )
    lifecycle.add_argument(
        "--detach",
        action="store_true",
        help=(
            "create the job and exit immediately, printing the job id and "
            "the exact --resume command; poll later instead of blocking"
        ),
    )
    lifecycle.add_argument(
        "--resume",
        type=str,
        default=None,
        metavar="JOB_ID",
        help=(
            "poll an existing job to completion and write results (pass the "
            "same document the job was created from; exactly one document)"
        ),
    )
    parser.add_argument(
        "--max-price-usdc",
        type=str,
        default=None,
        metavar="X",
        help=(
            "price ceiling for the quote (default: AGENTSOLVE_MAX_PRICE_USDC "
            "or 1.00). A portfolio's total is the SUM of member prices and "
            "is checked against this same ceiling at job creation — raise "
            "it for large cohorts"
        ),
    )
    parser.add_argument(
        "--x402-payment",
        type=Path,
        default=None,
        metavar="FILE",
        help=(
            "pay this one document's quote by x402: FILE holds the "
            "payment_payload your wallet signed from STEM.x402.json (or the "
            "whole payment object). Also read from "
            "AGENTSOLVE_X402_PAYMENT_FILE. The tool signs nothing itself"
        ),
    )
    parser.add_argument(
        "--quote-ttl-seconds",
        type=int,
        default=None,
        metavar="N",
        help=(
            "how long the quote stays open (default "
            f"{DEFAULT_QUOTE_TTL_SECONDS}, minimum {MIN_QUOTE_TTL_SECONDS}). "
            "An unclaimed account holds one unpaid quote at a time, so a "
            "short lifetime keeps a failed run from blocking the next quote"
        ),
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=3,
        metavar="N",
        help=(
            "process up to N documents concurrently inside this one "
            "process (default 3; 1 = strictly serial). Progress lines are "
            "instance-labelled, and in-tool batching avoids the rate-limit "
            "collisions of parallel processes"
        ),
    )
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument(
        "--quiet",
        action="store_true",
        help=(
            "suppress progress and heartbeat lines; stdout keeps the "
            "answer blocks"
        ),
    )
    output_mode.add_argument(
        "--json",
        action="store_true",
        help=(
            "machine mode: stdout is exactly one compact JSON line (the "
            "summary), with all progress, heartbeat, and price chatter "
            "suppressed"
        ),
    )
    parser.add_argument("--base-url", default=os.environ.get("AGENTSOLVE_BASE_URL"))
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="directory for result/native-solution files (default: beside each document)",
    )
    parser.add_argument(
        "--receipts-dir",
        type=Path,
        default=None,
        help=(
            "directory for per-member receipt artifacts "
            "({stem}.{engine}.result.json); default: the deliverables "
            "directory. Keeps graded output directories pristine"
        ),
    )
    parser.add_argument(
        "--poll-timeout",
        type=float,
        default=None,
        help=(
            "seconds to poll before giving up; default: the purchased "
            "time budget plus 900s of dispatch-and-verification headroom "
            "(900s flat without a budget), so the poll always outlasts "
            "the solve it paid for"
        ),
    )
    return parser


def run(args: argparse.Namespace) -> int:
    if not args.base_url:
        raise SystemExit("set AGENTSOLVE_BASE_URL or pass --base-url")
    if args.settled_threshold is not None:
        if args.settled_threshold < 1:
            raise SystemExit("--settled-threshold must be at least 1")
        if not args.portfolio and not (args.select and len(args.select) > 1):
            raise SystemExit(
                "--settled-threshold applies to multi-member cohorts; pass "
                "--portfolio or --select with two or more ids"
            )
    if args.constraints is not None:
        try:
            parsed_constraints = json.loads(args.constraints)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"--constraints is not valid JSON: {exc}") from exc
        if not isinstance(parsed_constraints, dict):
            raise SystemExit("--constraints must be a JSON object")
        args.constraints = parsed_constraints
    if args.resume and len(args.documents) != 1:
        raise SystemExit("--resume polls one job: pass exactly one document")
    if args.max_concurrency < 1:
        raise SystemExit("--max-concurrency must be at least 1")
    requested_ttl = getattr(args, "quote_ttl_seconds", None)
    if requested_ttl is not None and requested_ttl < MIN_QUOTE_TTL_SECONDS:
        raise SystemExit(f"--quote-ttl-seconds must be at least {MIN_QUOTE_TTL_SECONDS}")
    if (
        getattr(args, "x402_payment", None) or os.environ.get("AGENTSOLVE_X402_PAYMENT_FILE")
    ) and len(args.documents) != 1:
        raise SystemExit(
            "an x402 payment pays one quote: pass exactly one document with it"
        )
    args.quiet = args.quiet or args.json
    base = args.base_url.rstrip("/")

    def run_one(path: Path) -> dict[str, Any]:
        return submit_one(base, path, effective_poll_timeout(args), args.out_dir, args)

    failures: list[str] = []
    handoffs = 0

    def unfinished(path: Path, exc: SystemExit) -> dict[str, Any]:
        nonlocal handoffs
        failures.append(str(exc))
        if isinstance(exc, X402PaymentRequired):
            handoffs += 1
            return {
                "input_document": str(path),
                "x402_payment_required": True,
                "next_step": str(exc),
            }
        return {"input_document": str(path), "error": str(exc)}

    if len(args.documents) == 1 or args.max_concurrency == 1:
        summaries: list[dict[str, Any]] = []
        for path in args.documents:
            try:
                summaries.append(run_one(path))
            except SystemExit as exc:
                summaries.append(unfinished(path, exc))
    else:
        from concurrent.futures import ThreadPoolExecutor

        workers = min(args.max_concurrency, len(args.documents))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run_one, path) for path in args.documents]
            summaries = []
            for path, future in zip(args.documents, futures):
                try:
                    summaries.append(future.result())
                except SystemExit as exc:
                    summaries.append(unfinished(path, exc))
    print(render_summaries(summaries, machine=args.json))
    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        # Nothing failed if every document only waits for its x402 signature.
        return X402_HANDOFF_EXIT_CODE if handoffs == len(failures) else 1
    if not args.quiet and not args.quote_only and not args.detach:
        total = _price_total(summaries)
        if total is not None:
            print(
                f"total price_locked_usdc across {len(summaries)} "
                f"document(s): {total}",
                file=sys.stderr,
            )
    return 0


def main() -> int:
    return run(build_parser().parse_args())


if __name__ == "__main__":
    sys.exit(main())
