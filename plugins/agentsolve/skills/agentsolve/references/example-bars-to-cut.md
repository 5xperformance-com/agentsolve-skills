# From A Table: Bars To Cut

A workshop cuts 14 pieces from steel bars and wants to spend the least on bars. The same
form fits pipe, timber, cable and rolls cut along one length.
To buy it, follow [how to buy](reference-how-to-buy.md). All fields: [bin packing](problem-type-bin-packing.md).

**When not to buy this.** With this few pieces, cutting the longest first by hand can cost
the same as the best plan, and here it does. Buy when there are many pieces, or when
someone else needs the plan checked.

## The Tables

| piece | length mm | how many |
|---|---|---|
| rail | 2200 | 3 |
| post | 1450 | 4 |
| brace | 900 | 4 |
| foot | 600 | 3 |

| bar | length mm | GBP |
|---|---|---|
| long | 6000 | 18.60 |
| short | 3000 | 10.50 |

## Ask First

- How wide is the saw cut? Here 3 mm.
- Are there enough bars of each length? The form has no limit on their number.
- Are there offcuts to use first? They cannot be sent as a limited stock.

## Left Out, Before Buying

- Two 6400 mm beams: longer than any bar, so they cannot be cut from this stock.
- Offcuts in the rack: use them by hand first, and send only what remains.

## The Request

**The saw cut fits exactly.** Add it once to every piece and once to every bar: a 2200 mm
rail is sent as 2203, a 6000 mm bar as 6003. A bar with four pieces needs three cuts, or
four when an end is left over, and both come out right.

Each piece is its own row, so three rails are `rail-1` to `rail-3`. Prices are in pence.

```json
{
  "idempotency_key": "bars-quote-1",
  "problem_type": "9.3.bin_packing",
  "problem_schema_version": "9.3.bin_packing.input.v3",
  "input": {
    "bin_types": [{"capacity": 6003, "cost": 1860}, {"capacity": 3003, "cost": 1050}],
    "items": [
      {"id": "rail-1", "size": 2203}, {"id": "rail-2", "size": 2203},
      {"id": "rail-3", "size": 2203}, {"id": "post-1", "size": 1453},
      {"id": "post-2", "size": 1453}, {"id": "post-3", "size": 1453},
      {"id": "post-4", "size": 1453}, {"id": "brace-1", "size": 903},
      {"id": "brace-2", "size": 903}, {"id": "brace-3", "size": 903},
      {"id": "brace-4", "size": 903}, {"id": "foot-1", "size": 603},
      {"id": "foot-2", "size": 603}, {"id": "foot-3", "size": 603}
    ]
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```

## The Answer, As A Table

The reply lists the pieces in each bar. The bar to take is the cheapest that holds them.

| bar | pieces | used with cuts, mm |
|---|---|---|
| long | brace-1, brace-2, foot-1, foot-2, post-2, post-4 | 5918 |
| long | brace-3, foot-3, rail-1, rail-3 | 5912 |
| long | post-1, post-3, rail-2 | 5109 |
| short | brace-4 | 903 |

`total_cost` is 6630: **66.30 GBP**. Other cutting plans cost the same.

**What changed against the old plan.** The old plan bought long bars only: four of them,
74.40 GBP. The last bar holds little, so a short one does: 8.10 GBP less.

The receipt says `validity`: every piece is cut once and fits. The solver also reports
`proved_optimal`; the checker did not confirm that part, so name the solver when you say it.
