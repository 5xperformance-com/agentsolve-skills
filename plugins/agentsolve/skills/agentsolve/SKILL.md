---
name: agentsolve
description: "Verified optimization for AI agents: one schema, many solvers, a locked quote, pay per job. Turn orders into machine schedules, stops into vehicle routes, or demand scenarios into stock orders."
---

# AgentSolve

Send an optimization problem, choose a solver, get an answer that a separate
program has checked, with a receipt. You pay per job, at a price fixed before
work starts.

## Does it fit?

Do not use it for a problem you can solve and check yourself in one short
program, for forecasting, for general non-linear models (blending with pooling is
one), or for a customer billed outside the UK (GB) or the US. It earns its place
when the answer must convince someone else, when you cannot install or run a
solver, or when you want several solvers on one problem.

## Do this

1. Open the page of your class; it has a request to copy. If unsure:
   [which class?](references/class-selection.md)
2. Follow [how to buy](references/reference-how-to-buy.md): sign in, quote, pay,
   read. REST at `https://api.agentsolve.io`, or MCP at `/mcp` there.

You need USDC in a wallet, or credit on the account. If you have neither, tell your
person first.

| Routing, flow | Scheduling | Choosing and packing | Models |
|---|---|---|---|
| [`1.1.tsp`](references/problem-type-tsp.md) | [`4.1.scheduling.rcpsp`](references/problem-type-rcpsp.md) | [`5.1.assignment`](references/problem-type-assignment.md) | [`2.1.lp`](references/problem-type-lp.md) |
| [`1.2.vrp.cvrp`](references/problem-type-vrp-cvrp.md) | [`4.2.scheduling.jssp`](references/problem-type-jssp.md) | [`9.1.knapsack`](references/problem-type-knapsack.md) | [`2.2.milp`](references/problem-type-milp.md) |
| [`6.1.min_cost_flow`](references/problem-type-min-cost-flow.md) | [`4.3.scheduling.rostering`](references/problem-type-rostering.md) | [`9.2.set_cover`](references/problem-type-set-cover.md) | [`2.3.qp`](references/problem-type-qp.md) |
| | | [`9.3.bin_packing`](references/problem-type-bin-packing.md) | [`3.1.newsvendor`](references/problem-type-newsvendor.md) |

**Vehicle routes and tours:** at most 3 decimals, and always set a time budget.
(Minimum-cost flow takes whole numbers.)

**A ready-made file** (TSPLIB, CVRPLIB, MPS, PSPLIB, Taillard) and a shell:
`python tools/solve.py FILE1 FILE2 ... --out-dir DIR`, once per batch; for routing
files add `--time-budget-ms 30000`. It converts,
quotes, submits and writes the results. (`tools/translate.py` only converts;
`tools/submit.py` sends a request you already have.) Set `AGENTSOLVE_BASE_URL` and
`AGENTSOLVE_API_TOKEN` first. See [files](references/reference-native-formats.md).

## Say only what the receipt says

"Verified" means every rule you sent is met and the total was recomputed, not that
no better answer exists. Never report "optimal" without the receipt's proof. If a
rule is not supported, say so; never drop or approximate it.

Everything else is one step away: [more pages](references/reference-index.md).
