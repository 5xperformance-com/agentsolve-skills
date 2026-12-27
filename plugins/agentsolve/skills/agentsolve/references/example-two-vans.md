# From A Table: A Day's Deliveries, Two Vans

Contents: Where Distances Come From · The Tables · Ask First · Left Out, Before Buying · The Request · The Answer, As A Table

Seven orders, two vans that hold 26 crates each, and the shortest total distance.
To buy it, follow [how to buy](reference-how-to-buy.md). All fields: [vehicle routing](problem-type-vrp-cvrp.md).

**When not to buy this.** An agent can try every split of seven stops itself. With
dozens of stops it cannot.

## Where Distances Come From

The service does not look up roads. You send the distance from every stop to every other
stop, in both directions. Settle this before the quote:

- **A table the business already has** and may use. This example starts there.
- **A map service.** It charges for each pair: 50 stops and a depot are 2,550 pairs. A fresh table can
  cost many times what the solving costs, and some services do not allow the figures to be
  stored or passed on. Read their terms, and tell the person the cost first.
- **Straight lines from coordinates.** Free, and shorter than any road. Say so in the
  answer: the order of stops may still be useful, the kilometres are not real.

## The Tables

| order | 101 | 102 | 103 | 104 | 105 | 106 | 107 | 108 |
|---|---|---|---|---|---|---|---|---|
| crates | 5 | 8 | 6 | 4 | 7 | 5 | 6 | 3 |

The distance table has a row and a column for the depot and each order, in km. It is
copied whole into `distances` below.

## Ask First

- Do both vans start and end at the depot? Has every order one drop?
- Are there delivery times or driver hours? They need travel times as well.
- Is shortest distance the goal, or fewest vans?

## Left Out, Before Buying

- Order 108: its address is not in the distance table. It is not in this plan, and
  someone must decide who takes it.
- Customer names and addresses: send order numbers.

## The Request

```json
{
  "idempotency_key": "thursday-vans-quote-1",
  "problem_type": "1.2.vrp.cvrp",
  "problem_schema_version": "1.2.vrp.cvrp.input.v4",
  "input": {
    "id": "thursday",
    "job_intent": "optimize",
    "depot": {"id": "depot"},
    "vehicle_count": 2,
    "vehicle_capacity": 26,
    "customers": [
      {"id": "101", "demand": 5}, {"id": "102", "demand": 8}, {"id": "103", "demand": 6},
      {"id": "104", "demand": 4}, {"id": "105", "demand": 7}, {"id": "106", "demand": 5},
      {"id": "107", "demand": 6}
    ],
    "distances": {
      "depot": {
        "depot": 0,
        "101": 6.2,
        "102": 9.1,
        "103": 12.4,
        "104": 7.7,
        "105": 10.3,
        "106": 5.1,
        "107": 11.8
      },
      "101": {
        "depot": 6.4,
        "101": 0,
        "102": 4.0,
        "103": 9.3,
        "104": 12.1,
        "105": 14.6,
        "106": 9.9,
        "107": 7.5
      },
      "102": {
        "depot": 9.0,
        "101": 4.2,
        "102": 0,
        "103": 6.1,
        "104": 14.8,
        "105": 17.2,
        "106": 13.0,
        "107": 5.6
      },
      "103": {
        "depot": 12.7,
        "101": 9.1,
        "102": 6.0,
        "103": 0,
        "104": 16.9,
        "105": 19.4,
        "106": 16.6,
        "107": 3.9
      },
      "104": {
        "depot": 7.5,
        "101": 12.3,
        "102": 14.9,
        "103": 17.1,
        "104": 0,
        "105": 4.4,
        "106": 5.8,
        "107": 18.0
      },
      "105": {
        "depot": 10.1,
        "101": 14.4,
        "102": 17.0,
        "103": 19.6,
        "104": 4.3,
        "105": 0,
        "106": 6.7,
        "107": 20.2
      },
      "106": {
        "depot": 5.3,
        "101": 9.7,
        "102": 13.1,
        "103": 16.4,
        "104": 5.6,
        "105": 6.9,
        "106": 0,
        "107": 15.5
      },
      "107": {
        "depot": 11.6,
        "101": 7.7,
        "102": 5.4,
        "103": 3.8,
        "104": 18.2,
        "105": 20.0,
        "106": 15.3,
        "107": 0
      }
    }
  },
  "policy": {"max_price_usdc": "0.50"},
  "constraints": {"time_budget_ms": 30000},
  "requested_ttl_seconds": 900
}
```

## The Answer, As A Table

| van | stops in order | crates | km |
|---|---|---|---|
| 1 | 101, 102, 103, 107 | 25 of 26 | 31.8 |
| 2 | 106, 105, 104 | 16 of 26 | 23.8 |
| **total** | | 41 | **55.6** |

**What changed against the old plan.** Driving in order number, 101 to 104 and then 105 to
107, is 84.8 km. The new plan moves 107 to the first van and 104 to the second.

The receipt says `validity`: every order is served once, no van is overloaded, and the
kilometres add up in the table you sent. It does not say the roads are that long, or that
no shorter plan exists.
