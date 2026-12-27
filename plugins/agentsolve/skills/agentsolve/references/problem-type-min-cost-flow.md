# Problem Type: Minimum-Cost Flow

Input `6.1.min_cost_flow.input.v1`, output `6.1.min_cost_flow.output.v1`.

Use `6.1.min_cost_flow` when one commodity moves through a directed network
from nodes that supply it to nodes that demand it, every arc has a capacity
and a per-unit cost, and the goal is the cheapest way to meet every supply and
demand in full: plants to customers through depots, goods through a
transshipment network, a transportation problem with contractual minimum
shipments. Quantities and costs are integers and the arithmetic is exact. The
optimum is certified when the engine returns node potentials; a flow alone is
certified valid.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Worked example: [reviewers to entries, from a table](example-reviewers.md).

Beyond a first job: [more on this class](details-min-cost-flow.md).

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "ship goods from plants to customers through depots at least cost" | `6.1.min_cost_flow` | Supplies positive, demands negative, sum zero; costs per unit in declared fixed-precision units. |
| "transportation or transshipment problem" | `6.1.min_cost_flow` | Supplies positive, demands negative, sum zero; costs per unit in declared fixed-precision units. |
| "a depot can handle at most X units" | `6.1.min_cost_flow` | Split the node: in-node → out-node arc with `upper` X. |
| "several products share the same trucks or pipes" | `2.1.lp` | Multi-commodity flow is a linear program over per-commodity arc variables. |
| "a route costs a fixed amount to open" | `2.2.milp` | Binary open decisions make it MILP. |
| "deliver as much as possible when supply falls short" | typed deferral `flow_supply_demand_imbalance` | Add a shortfall sink with the missing demand and a penalty cost, then the supplies balance. |

## Formulation Recipe

- Nodes: each node has an `id` and a signed integer `supply`. Positive supply
  is available at the node, negative supply is demand, and zero marks a pure
  transshipment point. The supplies must sum to zero.
- Arcs: each arc has an `id`, a directed `from` and `to` that name declared
  nodes, an integer `lower` (default 0), an integer `upper` with
  `lower <= upper`, and a signed integer `cost` per unit of flow. Parallel arcs
  between the same pair are allowed; an arc from a node to itself is rejected.
- Maximisation: negate the costs. A route that earns revenue per unit gets a
  negative cost, and the objective comes back negated.
- Node capacities: a node that can handle at most `X` units is split into an
  in-node and an out-node joined by one arc with `upper = X`. Arcs that entered
  the node enter the in-node; arcs that left it leave the out-node.
- Minimum shipments: set `lower` on the arc. A contract that guarantees a
  route at least 10 units is `"lower": 10`.
- Size tier (the quote's `complexity_tier`): arc count selects it — `S` up to
  500 arcs, `M` 501–5,000, `L` 5,001–150,000; a network has at most 100,000
  nodes.

## Units and Integers

Every quantity and cost is an integer in declared fixed-precision units.
`units.quantity_decimals` and `units.cost_decimals` (both default 0, at most 6)
say what the integers mean: with `cost_decimals: 2`, a `cost` of `325` is 3.25
per unit, and with `quantity_decimals: 1`, a flow of `25` is 2.5 units. The
objective comes back in the same scaled units: an `objective_value` of `13400`
with two cost decimals is 134.00.

Enter data already scaled. A fractional number such as `3.25` is rejected with
the field named; it is never rounded.

## Example Request

```json
{
  "idempotency_key": "quote-min-cost-flow-001",
  "problem_type": "6.1.min_cost_flow",
  "problem_schema_version": "6.1.min_cost_flow.input.v1",
  "input": {
    "id": "mcf-small-001",
    "nodes": [
      {"id": "plant", "supply": 7},
      {"id": "depot", "supply": 0},
      {"id": "shop", "supply": -7}
    ],
    "arcs": [
      {"id": "plant_depot", "from": "plant", "to": "depot", "upper": 10, "cost": 1},
      {"id": "depot_shop", "from": "depot", "to": "shop", "upper": 10, "cost": 1},
      {
        "id": "plant_shop",
        "from": "plant",
        "to": "shop",
        "lower": 2,
        "upper": 4,
        "cost": 5
      }
    ],
    "units": {"quantity_decimals": 0, "cost_decimals": 0}
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```
