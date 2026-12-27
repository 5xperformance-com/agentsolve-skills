# Problem Type: Job-Shop Scheduling

Input `4.2.scheduling.jssp.input.v3`, output `4.2.scheduling.jssp.output.v4`.

Use `4.2.scheduling.jssp` when each job is a fixed, ordered chain of
operations, every operation runs on one named machine for an integer
duration, machines process one operation at a time, and the goal is the
shortest makespan — or, with per-job release and due dates, the smallest
total tardiness.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Beyond a first job: [more on this class](details-jssp.md).

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "schedule jobs through machines in a fixed operation order" | `4.2.scheduling.jssp` | Fixed machine and order per operation. |
| "minimize total lateness against job due dates" | `4.2.scheduling.jssp` with `objectives.primary=minimize_total_tardiness` | Per-job due dates and optional release days. |
| "any qualified machine can do this operation" | `4.2.scheduling.jssp` input v3 | Declare per-operation `machine_options` with the duration on each machine; the result names the machine each operation ran on. |
| "late orders differ in how much they cost us" | `4.2.scheduling.jssp` input v3 with `objectives.primary=minimize_total_tardiness` | Declare a per-job `weight`; the payload is rejected when the weighted objective could leave exact integer range. |
| "changeover time depends on what ran before" | typed deferral `jssp_sequence_dependent_setup` | Sequence-dependent setup is not modelled. |

## Formulation Recipe

- `machines`: unique machine identifiers.
- `jobs`: unique job identifiers, each with an ordered `operations` list.
- Each operation names its `machine_id` and integer `duration_days`. The
  field names say days, but any one integer time unit works when every
  duration, release and due value uses it; results come back in that unit.
- An operation that could run elsewhere adds `machine_options`, one entry per
  alternative machine with that machine's own `duration_days`. The declared
  `machine_id` is the default choice and is part of the option set, so a
  machine appears once with one duration. Omit the field for a fixed machine.
- **Operation order is the problem.** The platform sorts jobs and machines
  into a fixed order but never reorders operations; reordering them is a
  different instance and gets a different problem hash.
- Objective: `minimize_makespan` (the default) or `minimize_total_tardiness`.
- Any job may declare an integer `release_day` (default 0) under either
  objective. No operation of a job starts before its release day.
- Under `minimize_total_tardiness` every job declares an integer `due_day`
  and may declare an integer `weight` (default 1). The objective is the exact
  integer sum over jobs of `weight * max(0, completion - due_day)`.
- Operation-count tiers are `S <= 100`, `M <= 450`, and
  `451 <= L <= 6,250,000`. The schema caps jobs and machines at 2,500 and
  operations per job at 2,500. Inspect machine-option count and objective in
  the descriptor when evaluating measured performance.

## Job intents

`job_intent` is a top-level field of `input`; omitted, it is `optimize`.

- `optimize` — build a schedule and return it with its objective.
- `verify_only` — supply `candidate_schedule` (a start day per operation,
  covering every operation exactly once) and get validity plus the exact
  recomputed objective.

## Example Request

```json
{
  "idempotency_key": "quote-jssp-001",
  "problem_type": "4.2.scheduling.jssp",
  "problem_schema_version": "4.2.scheduling.jssp.input.v3",
  "input": {
    "machines": ["cutting", "welding"],
    "jobs": [
      {
        "id": "frame",
        "operations": [
          {"machine_id": "cutting", "duration_days": 2},
          {"machine_id": "welding", "duration_days": 3}
        ]
      },
      {
        "id": "panel",
        "operations": [
          {"machine_id": "welding", "duration_days": 2},
          {"machine_id": "cutting", "duration_days": 1}
        ]
      }
    ],
    "objectives": {"primary": "minimize_makespan"}
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```
