# Job-Shop Scheduling: Beyond A First Job

Contents: Due Dates · Deferrals · Result Interpretation · Time budgets

The first page is [problem-type-jssp.md](problem-type-jssp.md).

## Due Dates

For the total-tardiness variant, declare the objective and per-job dates:

```json
{
  "objectives": {"primary": "minimize_total_tardiness"},
  "jobs": [
    {
      "id": "frame",
      "release_day": 1,
      "due_day": 6,
      "operations": [
        {"machine_id": "cutting", "duration_days": 2},
        {"machine_id": "welding", "duration_days": 3}
      ]
    }
  ]
}
```

## Deferrals

| Required semantic | Action |
|---|---|
| eligible machines without a duration for each | typed deferral code `jssp_flexible_machine_choice`; use `machine_options`, which names each machine's own duration |
| changeover times that depend on processing order | typed deferral code `jssp_sequence_dependent_setup` |
| due dates under the makespan objective | typed deferral code `jssp_release_and_due_dates`; declare `minimize_total_tardiness` to use them |
| per-job weights under the makespan objective | typed deferral code `jssp_weighted_tardiness`; makespan counts no job weight |
| interrupting an operation once started | typed deferral code `jssp_preemption` |
| no-wait or blocking transfers between operations | typed deferral code `jssp_no_wait_or_blocking` |
| travel time between machines | typed deferral code `jssp_transport_moves` |

## Result Interpretation

The output cites `4.2.scheduling.jssp.output.v4` with the full `schedule`
(one row per operation, with its machine, start day, and finish day), the
`makespan_days`, and `solver_status`. Total-tardiness results additionally
carry `total_tardiness_days`, the plain sum over jobs; when any job declares a
`weight`, `objective_value` is the weighted sum and `total_weighted_tardiness_days`
repeats it. Makespan results leave both tardiness fields absent or null.

The verifier independently checks machine exclusivity, the per-job precedence
chain, machine assignment, processing durations, and release-date observance,
then recomputes the declared objective — makespan, or total tardiness against
the due dates. A raw `proved_optimal` field is diagnostic. The receipt carries
`solver_proved` only when the engine itself reports a terminal proof: an
`OPTIMAL` status with the gap closed.
Job shop carries no independent optimality certificate.

Published optima for named benchmark instances are regression comparisons,
never certificates.

## Time budgets

Job shop is NP-hard: a large instance can end at its time limit with a valid
schedule and no proof. Use discovered limits and treat a time limit as a
budget, never as an optimality guarantee. A valid incumbent may settle as
feasible without a proof; a result that the verifier cannot validate must
refund.
