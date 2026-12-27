# Staff Rostering: Beyond A First Job

Contents: Deferrals · Result Interpretation

The first page is [problem-type-rostering.md](problem-type-rostering.md).

## Deferrals

| Required semantic | Action |
|---|---|
| one worker may fill several required roles in one slot | code `rostering_explicit_skill_assignment`; nearest supported subset has one matching role per staff-slot pair, including when substitution makes a member's effective skills cover two required skills in one slot |
| employment contracts or wish lists | code `rostering_contract_model`; nearest supported subset uses explicit hard limits and targets |
| recurring patterns | code `rostering_shift_patterns`; nearest supported subset uses dated slots |
| bidding | code `rostering_preference_bidding`; nearest supported subset has no bids |
| several sites | code `rostering_multi_site`; nearest supported subset has one site |
| on-call states | code `rostering_on_call_states`; nearest supported subset is assigned or unassigned |
| rolling repair across horizons | code `rostering_rolling_rescheduling`; nearest supported subset repairs one fixed horizon using `baseline_roster`, `pinned_assignments`, and `penalties.churn` |

## Result Interpretation

The verifier checks every hard rule and recomputes the exact integer penalty.
That creates `valid_result`, not an independent optimality certificate.
`solver_proved` requires an explicit admitted-solver optimal result.

An infeasible result settles only when the verifier's bounded reference search
confirms it. A size or search limit leaves the claim unconfirmed and invalid.

`verify_only` requires `candidate_roster`; `optimize` forbids it.
