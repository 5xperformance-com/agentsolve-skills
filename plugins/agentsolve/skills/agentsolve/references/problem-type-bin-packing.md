# Problem Type: Variable-Sized Bin Packing

Input `9.3.bin_packing.input.v3`, output `9.3.bin_packing.output.v2`.

Use `9.3.bin_packing` to partition indivisible, positive-integer-size items into
priced bins drawn from one or more bin types, minimizing the total cost of the
bins used, optionally keeping conflicting item pairs in separate bins.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Worked example: [bars to cut, from a table](example-bars-to-cut.md).

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "pack indivisible items into the fewest bins" | `9.3.bin_packing` | Declare `bin_types`; a single unit-cost type gives minimum-count packing, `conflicts` keeps item pairs apart. |
| "keep incompatible items in separate bins" | `9.3.bin_packing` | Set `conflicts` to the item pairs that may not share a bin. |
| "items have several sizes or capacities" | typed deferral `bin_packing_multidimensional` | One size dimension only. |
| "bins have different capacities or costs" | `9.3.bin_packing` | Declare each `{capacity, cost}` in `bin_types`; a used bin is priced at the cheapest type that holds it. |

## Formulation Recipe

- `bin_types` is a non-empty list of `{capacity, cost}` bin types, each a
  positive integer capacity (1 through 1,000,000) and a positive integer cost
  (1 through 1,000,000,000). Supply unlimited bins of each type. Use a single
  unit-cost type for ordinary minimum-count packing.
- `items` has 1–1000 unique identifiers.
- `conflicts` is an optional list of two-element item-id pairs that may not
  share a bin (incompatible goods, hazardous-material separation). Omit it for
  ordinary packing.
- Every item must fit the largest bin type; an oversized item is rejected before
  execution. A used bin is priced at the cheapest type that holds its contents.
- The objective is the total cost of the bins used.
- `candidate_bins` is accepted only with `verify_only` and must be an exact
  partition.

## Example Request

```json
{
  "idempotency_key": "quote-bin-packing-001",
  "problem_type": "9.3.bin_packing",
  "problem_schema_version": "9.3.bin_packing.input.v3",
  "input": {
    "bin_types": [{"capacity": 5, "cost": 1}, {"capacity": 12, "cost": 3}],
    "items": [
      {"id": "a", "size": 8},
      {"id": "b", "size": 4},
      {"id": "c", "size": 3},
      {"id": "d", "size": 3}
    ]
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```

## Deferrals

| Required semantic | Action |
|---|---|
| several size dimensions | code `bin_packing_multidimensional`; nearest supported subset has one size |
| item-specific bins | code `bin_packing_item_bin_eligibility`; nearest supported subset lets every item use every bin |
| a limited number of bins of a type | code `bin_packing_limited_bin_supply`; nearest supported subset has unlimited bins of every declared type |
| repeated demand cut from stock lengths | code `bin_packing_cutting_stock`; nearest supported subset packs each declared item once, so list every piece as an item of its own |
| split items | code `bin_packing_splittable_items`; nearest supported subset has indivisible items |
| several objectives | code `bin_packing_multiobjective`; nearest supported subset minimizes total cost |

## Result Interpretation

The verifier checks exact item membership, bin capacity, conflicts, and total
cost. Its exact-proof envelope covers one-bin-type instances through 16 items
and heterogeneous-bin instances through 12 items; that predicate is separate
from the size tier (`S` item_count <= 16, `M` 17–80, `L` 81–1,000). Outside
the exact-proof envelope, meeting the exact integer volume lower bound proves
the proposition `bin_packing.volume_lower_bound_optimality`, because every
packing costs at least `ceil(total_size * min(cost / capacity))`. A reported
bound or approximate equality alone does not create a proof.
