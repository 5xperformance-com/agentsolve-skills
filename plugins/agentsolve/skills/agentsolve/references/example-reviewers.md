# From A Table: Reviewers To Entries

Contents: The Table · Ask First · Left Out, Before Buying · The Request · The Answer, As A Table

Six entries each need two different reviewers. Nobody reviews a friend's work, and
everyone has a limit. The same form fits examiners, inspectors and mentors.
To buy it, follow [how to buy](reference-how-to-buy.md). All fields: [minimum-cost flow](problem-type-min-cost-flow.md).

**When not to buy this.** Six entries fit on one sheet of paper. Sixty with conflicts do not.

## The Table

How well each person fits the entry: 0 expert, 1 knows the field, 2 can judge it.

| entry | kim | lars | mina | noor | omar |
|---|---|---|---|---|---|
| E1 | 0 | 1 | conflict | 2 | |
| E2 | 0 | conflict | 1 | | 2 |
| E3 | 0 | 0 | 2 | | |
| E4 | 0 | | | 1 | 1 |
| E5 | | 1 | 0 | 2 | |
| E6 | 1 | | 0 | 1 | 2 |
| **at most** | 3 | 3 | 3 | 3 | 2 |

## Ask First

- Is the list of conflicts complete? Friends, co-authors, the same employer.
- Is a blank "cannot judge it" or "not asked yet"?
- Must everyone get at least some? Then set `lower` on their `limit-` arc.

## Left Out, Before Buying

- Mina for E1 and Lars for E2: conflicts, so those arcs do not exist.
- Every blank: confirmed as "cannot judge it".
- Real people: send codes such as `p1`, not names, and keep the list yourself. The names
  on this page are invented.

## The Request

One unit is one review. It flows from `pool` through a person to an entry.

- `pool` supplies 12 reviews, six entries times two. Each entry has supply -2.
- The arc `pool` to a person has `upper` equal to that person's limit.
- The arc person to entry has `upper` 1. **That is what makes the two reviewers
  different people.** The assignment class cannot say this: it could give both to one.

```json
{
  "idempotency_key": "reviewers-quote-1",
  "problem_type": "6.1.min_cost_flow",
  "problem_schema_version": "6.1.min_cost_flow.input.v1",
  "input": {
    "id": "reviewers-2027",
    "nodes": [
      {"id": "pool", "supply": 12}, {"id": "kim", "supply": 0}, {"id": "lars", "supply": 0},
      {"id": "mina", "supply": 0}, {"id": "noor", "supply": 0}, {"id": "omar", "supply": 0},
      {"id": "E1", "supply": -2}, {"id": "E2", "supply": -2}, {"id": "E3", "supply": -2},
      {"id": "E4", "supply": -2}, {"id": "E5", "supply": -2}, {"id": "E6", "supply": -2}
    ],
    "arcs": [
      {"id": "limit-kim", "from": "pool", "to": "kim", "upper": 3, "cost": 0},
      {"id": "limit-lars", "from": "pool", "to": "lars", "upper": 3, "cost": 0},
      {"id": "limit-mina", "from": "pool", "to": "mina", "upper": 3, "cost": 0},
      {"id": "limit-noor", "from": "pool", "to": "noor", "upper": 3, "cost": 0},
      {"id": "limit-omar", "from": "pool", "to": "omar", "upper": 2, "cost": 0},
      {"id": "kim-E1", "from": "kim", "to": "E1", "upper": 1, "cost": 0},
      {"id": "lars-E1", "from": "lars", "to": "E1", "upper": 1, "cost": 1},
      {"id": "noor-E1", "from": "noor", "to": "E1", "upper": 1, "cost": 2},
      {"id": "kim-E2", "from": "kim", "to": "E2", "upper": 1, "cost": 0},
      {"id": "mina-E2", "from": "mina", "to": "E2", "upper": 1, "cost": 1},
      {"id": "omar-E2", "from": "omar", "to": "E2", "upper": 1, "cost": 2},
      {"id": "kim-E3", "from": "kim", "to": "E3", "upper": 1, "cost": 0},
      {"id": "lars-E3", "from": "lars", "to": "E3", "upper": 1, "cost": 0},
      {"id": "mina-E3", "from": "mina", "to": "E3", "upper": 1, "cost": 2},
      {"id": "kim-E4", "from": "kim", "to": "E4", "upper": 1, "cost": 0},
      {"id": "noor-E4", "from": "noor", "to": "E4", "upper": 1, "cost": 1},
      {"id": "omar-E4", "from": "omar", "to": "E4", "upper": 1, "cost": 1},
      {"id": "lars-E5", "from": "lars", "to": "E5", "upper": 1, "cost": 1},
      {"id": "mina-E5", "from": "mina", "to": "E5", "upper": 1, "cost": 0},
      {"id": "noor-E5", "from": "noor", "to": "E5", "upper": 1, "cost": 2},
      {"id": "kim-E6", "from": "kim", "to": "E6", "upper": 1, "cost": 1},
      {"id": "mina-E6", "from": "mina", "to": "E6", "upper": 1, "cost": 0},
      {"id": "noor-E6", "from": "noor", "to": "E6", "upper": 1, "cost": 1},
      {"id": "omar-E6", "from": "omar", "to": "E6", "upper": 1, "cost": 2}
    ]
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```

## The Answer, As A Table

An arc with flow 1 is a review.

| entry | reviewers | fit |
|---|---|---|
| E1 | kim, lars | 0 + 1 |
| E2 | kim, mina | 0 + 1 |
| E3 | kim, lars | 0 + 0 |
| E4 | noor, omar | 1 + 1 |
| E5 | lars, mina | 1 + 0 |
| E6 | mina, noor | 0 + 1 |

`objective_value` is 6. What the receipt says depends on the solver: `global_optimality`, no
allowed plan fits better, or `validity`, checked but not proved best. Say which one it is.

**What changed against the old plan.** Giving every entry its two best people asks Kim for
four reviews, one above the limit. Here Kim does three, Noor and Omar take E4, and the
load is 3, 3, 3, 2 and 1.
