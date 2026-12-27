# From A Table: Repair A Published Roster

Contents: The Table · Ask First · Left Out, Before Buying · The Request · The Answer, As A Table

The week is published. Ben is now ill on Wednesday and Thursday. Fill the gaps, keep what
is promised, and move as few people as possible.
To buy it, follow [how to buy](reference-how-to-buy.md). All fields: [rostering](problem-type-rostering.md).

**When not to buy this.** Two gaps and five people can be settled by reading the table.
Buy it when many people, skills and rest rules meet.

## The Table

Every shift is 09:00 to 17:00 and needs two people.

| | Mon | Tue | Wed | Thu | Fri | Sat | Sun | most shifts |
|---|---|---|---|---|---|---|---|---|
| ana | x | x | | | | | | 3 |
| ben | x | | x | x | | | | 3 |
| cho | | x | | | x | x | | 4 |
| dee | | | x | x | | | x | 3 |
| eli | | | | | x | x | x | 4 |

## Ask First

- Which shifts are confirmed and must not move? Cho: Friday and Saturday.
- Who else is away? Eli, on Wednesday.
- Whom would you rather not ask, without forbidding it? Ana on Thursday, Cho midweek.
- Is it worse to move someone or to leave a shift one short? Here nobody may be short.

## Left Out, Before Buying

- Fay, a trainee: not signed off to work a shift alone, so she is not in `staff`.
- Ben's Wednesday and Thursday, and Eli's Wednesday: declared as `unavailable`.
- Real people: send codes such as `p1`, not names, and keep the list yourself. The names
  on this page are invented.

## The Request

- `baseline_roster` is the published plan, and `penalties.churn` is the price of each
  difference from it. One swap is two differences: one person off, one person on.
- `pinned_assignments` are the confirmed shifts.
- `assignment_costs` make a shift unwelcome, not forbidden. They stay well below
  `churn`, so they only decide between equal repairs.
- The most shifts someone may work become `max_hours`, eight hours each.
- Times are UTC. In February that is also the time in London; in summer it is not.

```json
{
  "idempotency_key": "roster-repair-quote-1",
  "problem_type": "4.3.scheduling.rostering",
  "problem_schema_version": "4.3.scheduling.rostering.input.v3",
  "input": {
    "site_timezone": "Europe/London",
    "staff": [
      {"id": "ana", "skills": ["counter"], "max_hours": 24},
      {
        "id": "ben",
        "skills": ["counter"],
        "max_hours": 24,
        "unavailable": [
          {"start_utc": "2027-02-03T00:00:00Z", "end_utc": "2027-02-03T23:59:00Z"},
          {"start_utc": "2027-02-04T00:00:00Z", "end_utc": "2027-02-04T23:59:00Z"}
        ]
      },
      {"id": "cho", "skills": ["counter"], "max_hours": 32},
      {"id": "dee", "skills": ["counter"], "max_hours": 24},
      {
        "id": "eli",
        "skills": ["counter"],
        "max_hours": 32,
        "unavailable": [{"start_utc": "2027-02-03T00:00:00Z", "end_utc": "2027-02-03T23:59:00Z"}]
      }
    ],
    "slots": [
      {
        "id": "mon",
        "start_utc": "2027-02-01T09:00:00Z",
        "end_utc": "2027-02-01T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "tue",
        "start_utc": "2027-02-02T09:00:00Z",
        "end_utc": "2027-02-02T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "wed",
        "start_utc": "2027-02-03T09:00:00Z",
        "end_utc": "2027-02-03T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "thu",
        "start_utc": "2027-02-04T09:00:00Z",
        "end_utc": "2027-02-04T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "fri",
        "start_utc": "2027-02-05T09:00:00Z",
        "end_utc": "2027-02-05T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "sat",
        "start_utc": "2027-02-06T09:00:00Z",
        "end_utc": "2027-02-06T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      },
      {
        "id": "sun",
        "start_utc": "2027-02-07T09:00:00Z",
        "end_utc": "2027-02-07T17:00:00Z",
        "requirements": [{"skill": "counter", "min_headcount": 2, "target_headcount": 2}]
      }
    ],
    "baseline_roster": [
      {"staff_id": "ana", "slot_id": "mon"}, {"staff_id": "ben", "slot_id": "mon"},
      {"staff_id": "ana", "slot_id": "tue"}, {"staff_id": "cho", "slot_id": "tue"},
      {"staff_id": "ben", "slot_id": "wed"}, {"staff_id": "dee", "slot_id": "wed"},
      {"staff_id": "ben", "slot_id": "thu"}, {"staff_id": "dee", "slot_id": "thu"},
      {"staff_id": "cho", "slot_id": "fri"}, {"staff_id": "eli", "slot_id": "fri"},
      {"staff_id": "cho", "slot_id": "sat"}, {"staff_id": "eli", "slot_id": "sat"},
      {"staff_id": "dee", "slot_id": "sun"}, {"staff_id": "eli", "slot_id": "sun"}
    ],
    "pinned_assignments": [{"staff_id": "cho", "slot_id": "fri"}, {"staff_id": "cho", "slot_id": "sat"}],
    "assignment_costs": [
      {"staff_id": "ana", "slot_id": "thu", "cost": 3},
      {"staff_id": "cho", "slot_id": "wed", "cost": 2},
      {"staff_id": "cho", "slot_id": "thu", "cost": 2}
    ],
    "penalties": {
      "under_target": 100,
      "over_target": 100,
      "weekend_deviation": 0,
      "night_deviation": 0,
      "hours_deviation": 0,
      "churn": 10
    }
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```

## The Answer, As A Table

| | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| ana | x | x | **new** | | | | |
| ben | x | | off | off | | | |
| cho | | x | | | x | x | |
| dee | | | x | x | | | x |
| eli | | | | **new** | x | x | x |

**What changed against the old plan.** Two shifts: Ana takes Ben's Wednesday, Eli takes
his Thursday. Everyone else keeps their week, and Cho keeps Friday and Saturday.
`objective_value` is 40: four differences at 10 each, and no unwelcome shift.

The receipt says `validity`: every rule is kept and the total was recomputed. The solver may
add that no roster is better; the checker did not confirm that, so name the solver if you
say it.
