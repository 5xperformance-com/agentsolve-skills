# Problem Type: Staff Rostering

Input `4.3.scheduling.rostering.input.v3`, output `4.3.scheduling.rostering.output.v2`.

Use `4.3.scheduling.rostering` for one-site dated staff-slot assignment with
hard skill coverage, availability, overlap, rest, hours, and consecutive-day
rules, minimizing exact integer target and fairness penalties.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Worked example: [repair a published roster, from a table](example-roster-repair.md).

Beyond a first job: [more on this class](details-rostering.md).

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "roster staff to shifts meeting coverage and fairness" | `4.3.scheduling.rostering` | Dated slots, skill coverage, hard limits, and integer penalties. |
| "a senior can also cover a junior's shift" | `4.3.scheduling.rostering` | Declare `skill_substitution` `[from, to]` pairs; each member's effective skills expand by one hop. |
| "one worker can cover several required roles in the same shift" | typed deferral `rostering_explicit_skill_assignment` | Assignments do not carry an explicit role, including when substitution makes one member cover two required skills in a slot. |
| "staff prefer some shifts to others" | `4.3.scheduling.rostering` input v3 | Declare `assignment_costs` per staff and slot; they price the roster rather than forbidding anything. |
| "employees bid for the shifts they want" | typed deferral `rostering_preference_bidding` | Bidding is not modelled. Declare `assignment_costs` when graded preference is what the bid really expresses. |
| "these people are already promised these shifts" | `4.3.scheduling.rostering` input v3 | Declare `pinned_assignments` and `forbidden_assignments`; both are hard and are validated as eligible and available. |
| "rebuild the roster but change as little as possible" | `4.3.scheduling.rostering` input v3 | Declare `baseline_roster` and a `penalties.churn` weight; the penalty prices every difference from the baseline. |
| "everyone has contracted minimum hours" | `4.3.scheduling.rostering` input v3 | Declare `min_hours` per staff member beside the existing `max_hours`. |

## Formulation Recipe

- `site_timezone` is an IANA zone used for local-day and weekend attribution.
- Slot instants are UTC; durations are instant differences, with partial hours
  rounded up for hours-based rules.
- `is_night` is caller-declared.
- `skill_substitution` is an optional list of `[from, to]` pairs declaring that
  a member holding `from` can also cover `to`. Substitution is one-hop and
  directional, so each member's effective skills are their own skills plus the
  skills directly substitutable from them. Omit it for exact-skill coverage.
- A `(staff_id, slot_id)` assignment covers the one slot requirement matching
  that member's effective skills.
- Because assignments do not name a role, every member may match at most one
  required skill in a slot, so coverage stays keyed on a single skill per
  staff-slot pair and the roster remains an exact integer model.
- `min_headcount` is hard; `target_headcount` and staff targets are soft.
- `min_hours` is a contracted-hours floor beside the `max_hours` cap: hours a
  member must reach, not only hours they may not exceed.
- Repairing a published roster: `pinned_assignments` must appear in the result,
  `forbidden_assignments` must not, `baseline_roster` names the plan being
  revised, and `penalties.churn` prices each difference from it in either
  direction. A pin the hard rules already forbid is rejected as an infeasible
  instance rather than treated as a hint.
- `assignment_costs` charges an integer cost when a `(staff_id, slot_id)` pair
  is assigned, so an unwelcome-but-legal shift can be priced instead of banned.
- The size tier uses `staff_count * slot_count` — `S` <= 750,
  `M` 751–12,000, `L` 12,001–1,000,000 — but measured evidence also depends on
  eligible-pair and skill density, coverage structure, and potential rest
  conflicts. The L tier is not a capacity claim across that range.
- Size limits: at most 2,000 staff, 5,000 slots, and 1,000,000 staff-slot
  pairs; 50 skills and 500 unavailable intervals per member; 20 requirements
  per slot; and 1,000,000 entries in each assignment list. Larger rosters are
  refused as schema errors.

## Example Request

```json
{
  "idempotency_key": "quote-rostering-001",
  "problem_type": "4.3.scheduling.rostering",
  "problem_schema_version": "4.3.scheduling.rostering.input.v3",
  "input": {
    "site_timezone": "Europe/London",
    "staff": [
      {"id": "sam", "skills": ["senior_nurse"], "max_hours": 8},
      {"id": "jules", "skills": ["junior_nurse"], "max_hours": 8}
    ],
    "skill_substitution": [["senior_nurse", "junior_nurse"]],
    "slots": [
      {
        "id": "monday-day",
        "start_utc": "2026-07-27T08:00:00Z",
        "end_utc": "2026-07-27T16:00:00Z",
        "requirements": [{"skill": "junior_nurse", "min_headcount": 1, "target_headcount": 2}]
      }
    ],
    "penalties": {
      "under_target": 100,
      "over_target": 10,
      "weekend_deviation": 0,
      "night_deviation": 0,
      "hours_deviation": 0
    }
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```
