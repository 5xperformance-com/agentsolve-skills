# Native instance formats

Contents: Coverage · Format rules worth knowing · What a silent file means · Identifier fidelity · Native solution files · Run translated instances

`tools/translate.py` deterministically translates common native optimization
file formats into canonical submission documents on the client side. The
quote API accepts canonical input only; translation always happens before the
quote, never inside it. Dialects outside the accepted subset are rejected
with a named error, never approximated — when a file is rejected, write the
canonical payload directly using the matching problem-type reference.

## Coverage

| Format id | File types | Problem class | Accepted subset |
| --- | --- | --- | --- |
| `tsplib` | `.tsp` | `1.1.tsp` | `EDGE_WEIGHT_TYPE` `EUC_2D`, `GEO`, or `EXPLICIT` with `FULL_MATRIX` or `LOWER_DIAG_ROW` |
| `tsplib` | `.atsp` | `1.1.tsp` | `EXPLICIT` with `FULL_MATRIX` (asymmetric distances preserved) |
| `cvrplib` | `.vrp` | `1.2.vrp.cvrp` | `EUC_2D` or `EXPLICIT` with `LOWER_ROW`; exactly one depot |
| `mps` | `.mps`, `.mps.gz` | `2.1.lp` or `2.2.milp` | `NAME`/`ROWS`/`COLUMNS`/`RHS`/`BOUNDS`/`ENDATA`; one objective row; linear `L`/`E`/`G` rows; integer markers; `LI`/`UP` bounds only (any other bound type is refused; `LI` also makes its variable integer) |
| `psplib-sm` | `.sm` | `4.1.scheduling.rcpsp` | single-mode instances whose resources are all renewable |
| `taillard` | header-sniffed text | `4.2.scheduling.jssp` | standard Taillard job-shop files; pick one instance with `--instance-index` |

Files with other extensions are recognized by header sniffing; pass
`--format` to override detection.

Active input schema versions written by the translator: `1.1.tsp.input.v1`,
`1.2.vrp.cvrp.input.v4`, `2.1.lp.input.v2`, `2.2.milp.input.v2`,
`4.1.scheduling.rcpsp.input.v3`, `4.2.scheduling.jssp.input.v3`.

## Format rules worth knowing

- TSPLIB distance semantics follow the published specification: `EUC_2D`
  rounds to the nearest integer and `GEO` uses the published geographical
  formula, so translated objectives match published optima.
- CVRPLIB vehicle count is taken from the `VEHICLES` header, then a
  `No of trucks` comment, then an explicit `--vehicle-count`; it is never
  guessed. A file with none of the three is rejected.
- MPS routes to `2.2.milp` when any variable is integer and to `2.1.lp`
  otherwise; sections outside the accepted subset (for example `RANGES`)
  are rejected.
- Taillard files may hold several instances; translation targets exactly one.

## What a silent file means

A right answer to a misread file is a wrong answer. So a file that common
readers take differently, or that states something not read here, is rejected
with the line and what to change. Ask your person when the file's source does
not say which meaning is right.

| File | When the file does not say | Rejected, because it would change the problem |
| --- | --- | --- |
| MPS | Direction: minimize. Limits: 0 and up. Right-hand side: 0 | An integer variable with no bound stated; a `*SENSE:Maximize` comment, which PuLP writes and readers skip; names that start with `*`; sections out of order; an `UP` bound before the variable's `LI` bound |
| TSPLIB | The tour starts at the first node | Fixed edges, and any other section or header not in the table above |
| CVRPLIB | Vehicle count: asked for, never guessed. `EUC_2D` distances are rounded to whole numbers; some readers do not round | Time windows, service times, route limits, and any other section or header not read |
| PSPLIB | Due dates and tardiness costs are ignored; the goal is the shortest project | Two rows for one job |
| Taillard | The first instance, unless you name one | Anything but the standard layout |

## Identifier fidelity

Source identifiers become canonical identifiers at translate time, so results
read back in source terms without a mapping file: MPS column and row names,
PSPLIB job numbers, and Taillard job and operation order are preserved
(Taillard machine ids convert from 1-based to `m0..`). TSPLIB and CVRPLIB
nodes are numbered `n1..nDIM` in file order, and the submission document's
`node_numbering` field records that order.

## Native solution files

`tools/submit.py` names outputs after the source instance recorded in the
submission document (`berlin52.tsp` -> `berlin52.result.json`) and writes
them to `--out-dir` (default: the document's directory) — point it at the
directory your task expects. For `1.1.tsp` it additionally writes a TSPLIB
`berlin52.tour`, and for `1.2.vrp.cvrp` a CVRPLIB `berlin52.sol`, using the
submission document's `node_numbering`. Other classes read their results
from the `result.json` in the identifier terms above. The Stripe fallback
requires an already-confirmed PaymentIntent
(`AGENTSOLVE_STRIPE_PAYMENT_INTENT_ID`); an unconfirmed preflight intent
stops with an explicit confirmation handoff instead of submitting.

The other classes have no dominant community interchange format;
write their canonical payloads directly from the problem-type references.

## Run translated instances

`python tools/solve.py FILE1 FILE2 ... --out-dir DIR` translates TSPLIB
`.tsp`/`.atsp`, CVRPLIB `.vrp`, MPS `.mps`/`.mps.gz`, PSPLIB `.sm`, and
Taillard files in the supported dialects. It rejects unknown dialects, then for accepted inputs it quotes,
pays, submits, polls, and writes `FILE.result.json` (plus a TSP `.tour` or
CVRP `.sol`) in ONE foreground call ending in a receipt-backed answer block. Submit
every document in that one invocation: it absorbs rate-limit backoff, and
parallel processes trip queue limits. The block states best objective,
engine, certificate, validity, price and receipt id: never re-read
artifacts, receipts or logs for them. For a routing file add `--time-budget-ms 30000`:
without it some solvers stop at their first rough answer. Solution values
and the receipt are in `FILE.result.json` under `job.output` and
`job.routing_receipt`.

- x402: the tools sign nothing. They write the quote's payment template to
  `STEM.x402.json` beside the results and exit with status 3. Have your
  wallet sign `payment_object.payment_payload` in it, then re-run the same
  command with `--x402-payment STEM.x402.json`. The file also holds the quote's
  expiry and the request key. Sign and re-run without a pause: the signature
  lasts `maxTimeoutSeconds` at most, and the quote must still be open.
- Routing: default is the quote's default engine. `--portfolio` runs every
  eligible candidate, at the sum of their prices; `--select` takes quoted
  `solver_admission_id` values, not engine names; `--auto-route` is the
  other explicit mode.
- See `python tools/solve.py --help` for other flags. `tools/submit.py` drives
  already-canonical documents and `tools/translate.py` translates without
  submitting; in a network-restricted sandbox, allow the AgentSolve base
  URL.
