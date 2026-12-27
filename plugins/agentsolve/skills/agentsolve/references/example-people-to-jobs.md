# From A Table: Who Does Which Job

Five jobs start at 08:00 on Saturday. Each needs one person, and nobody can be in two
places. To buy it, follow [how to buy](reference-how-to-buy.md). All fields: [assignment](problem-type-assignment.md).

**When not to buy this.** Five people and five jobs are 120 possibilities: try them all
yourself, for nothing. The same table with hundreds of rows is what the service is for.

## The Table

Cost in GBP of sending each person, travel included. A blank means nobody priced it.

| job | aisha | ben | chloe | dev | finn | gus |
|---|---|---|---|---|---|---|
| boiler | 92.00 | | | 118.50 | | 74.00 |
| rewire | 81.50 | 104.00 | 97.25 | | | 90.00 |
| tiling | | 88.00 | 70.00 | | 90.50 | |
| plaster | | | 66.75 | 95.00 | 79.00 | |
| fence | | 73.50 | | 69.25 | 58.00 | |

## Ask First

- Does a blank mean "cannot do it" or "not priced yet"?
- May a job stay undone if that is cheaper? Here: no.
- Who is away, or lacks a certificate the job needs?

## Left Out, Before Buying

Tell the person this list, and go on only when they agree.

- Gus, both rows: on holiday on Saturday.
- Every blank pair: confirmed as "cannot do it".
- Real people: send codes such as `p1`, not names, and keep the list yourself. The names
  on this page are invented.

## The Request

Each allowed pair is a row; a pair that is missing is forbidden. Weights are whole
numbers, so 92.00 GBP is sent as 9200 pence.

```json
{
  "idempotency_key": "saturday-jobs-quote-1",
  "problem_type": "5.1.assignment",
  "problem_schema_version": "5.1.assignment.input.v1",
  "input": {
    "agents": [{"id": "aisha"}, {"id": "ben"}, {"id": "chloe"}, {"id": "dev"}, {"id": "finn"}],
    "tasks": [{"id": "boiler"}, {"id": "rewire"}, {"id": "tiling"}, {"id": "plaster"}, {"id": "fence"}],
    "pairs": [
      {"agent_id": "aisha", "task_id": "boiler", "weight": 9200},
      {"agent_id": "dev", "task_id": "boiler", "weight": 11850},
      {"agent_id": "ben", "task_id": "rewire", "weight": 10400},
      {"agent_id": "aisha", "task_id": "rewire", "weight": 8150},
      {"agent_id": "chloe", "task_id": "rewire", "weight": 9725},
      {"agent_id": "ben", "task_id": "tiling", "weight": 8800},
      {"agent_id": "chloe", "task_id": "tiling", "weight": 7000},
      {"agent_id": "finn", "task_id": "tiling", "weight": 9050},
      {"agent_id": "chloe", "task_id": "plaster", "weight": 6675},
      {"agent_id": "finn", "task_id": "plaster", "weight": 7900},
      {"agent_id": "dev", "task_id": "plaster", "weight": 9500},
      {"agent_id": "ben", "task_id": "fence", "weight": 7350},
      {"agent_id": "finn", "task_id": "fence", "weight": 5800},
      {"agent_id": "dev", "task_id": "fence", "weight": 6925}
    ],
    "sense": "min"
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```

## The Answer, As A Table

| job | person | GBP |
|---|---|---|
| boiler | dev | 118.50 |
| rewire | aisha | 81.50 |
| tiling | ben | 88.00 |
| plaster | chloe | 66.75 |
| fence | finn | 58.00 |
| **total** | | **412.75** |

`objective_value` is 41275 pence. The receipt says `global_optimality`: no other plan for
these numbers costs less.

**What changed against the old plan.** Taking the cheapest person for each job gives
368.25 GBP, and sends Aisha and Chloe to two jobs each at 08:00. It cannot be done. Dev
on the boiler looks expensive alone, and is part of the cheapest plan that works.
