# Minimum-Cost Flow: Beyond A First Job

Contents: Deferrals · Result Interpretation

The first page is [problem-type-min-cost-flow.md](problem-type-min-cost-flow.md).

## Deferrals

The quote request answers these with a typed deferral
(`PROBLEM_NOT_SUPPORTED`, `roadmap_status: deferred`) rather than an
approximation:

| Required semantic | Action |
|---|---|
| supplies and demands that do not sum to zero, such as delivering as much as possible when supply falls short | code `flow_supply_demand_imbalance`; nearest supported subset `6.1.min_cost_flow` has balanced supplies and demands. Add a shortfall sink with the missing demand and a penalty cost, and the supplies balance |

Needs that other classes model are not deferrals of this class: several
commodities sharing arcs are a linear program over per-commodity arc
variables (`2.1.lp`), and a fixed charge for using a route needs a binary
decision (`2.2.milp`).

A solver-native payload is refused as `INVALID_PAYLOAD`; submit the canonical
schema instead.

## Result Interpretation

The output cites `6.1.min_cost_flow.output.v1` and carries `solver_status`,
`objective_value`, `arc_flows` (one integer per arc id), `node_potentials`,
`infeasible_cut`, `optimality_gap`, and `best_bound`. Every answer is checked
in exact integer arithmetic: arc bounds, flow conservation at every node, and
the objective recomputed from the flows.

- `established_guarantee` is `global_optimality` with an
  `independent_certificate` for proposition `min_cost_flow.optimality` when the
  engine returns node potentials that certify its flow: every arc with slack
  below its upper bound has non-negative reduced cost and every arc with slack
  above its lower bound has non-positive reduced cost. The potentials are the
  dual solution, and the check is exact.
- `established_guarantee` is `validity` when the engine returns a flow alone:
  the flow is feasible and its objective is recomputed, but no optimality
  proof accompanies it.
- `established_guarantee` is `infeasibility` with an `independent_certificate`
  for proposition `min_cost_flow.infeasibility` when the engine returns a true
  Hoffman cut in `infeasible_cut`: a set of nodes whose required net outflow
  does not fit the capacity of the arcs that cross its boundary. An infeasible answer
  without a cut is unverified and refunded.
- A flow that breaks a bound or a conservation row, or whose reported
  objective differs from the recomputed one, is unverified and refunded.
- Several optimal flows can tie. Any flow whose potentials pass is accepted;
  the verifier does not compare it with a reference flow.

See [formulation-patterns.md](formulation-patterns.md),
[infeasibility-diagnostics.md](infeasibility-diagnostics.md), and
[reference-verification-and-certificates.md](reference-verification-and-certificates.md).
