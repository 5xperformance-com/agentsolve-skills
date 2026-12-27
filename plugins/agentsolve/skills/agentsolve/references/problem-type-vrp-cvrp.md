# Problem Type: CVRP, Fleet Sizing, And Time Windows

Input `1.2.vrp.cvrp.input.v4`, output `1.2.vrp.cvrp.output.v4`.

Use `1.2.vrp.cvrp` for capacitated fleet routing from one or more depots,
with hard capacities, customer demand, directed travel costs, optional
per-vehicle fixed costs (fleet sizing), optional per-customer vehicle
eligibility, optional paired pickup and delivery, and optional time windows.
A hard window needs service times and travel times; a priced one needs
travel times.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Worked example: [a day's deliveries, from a table](example-two-vans.md).
Only for several depots, pickups or priced lateness:
[more on this class](details-vrp-cvrp.md). It does not help to choose a solver.

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "routes for 5 vans with package weights" | `1.2.vrp.cvrp` | Capacitated routing from the primary `depot`; declare further depots in `depots`. |
| "delivery routes with hard arrival windows and service times" | `1.2.vrp.cvrp` | Declare `time_windows`, `service_times` and static `travel_times`. |
| "pickup from suppliers then deliver to customers" | `1.2.vrp.cvrp` input v4 | Declare `pickup_delivery_pairs`; both stops ride one vehicle, pickup first, and the paired customers declare `demand: 0`. |
| "same customer can be served by several trucks" | typed deferral `split_delivery_vrp` | Each customer is served once. |
| "several depots feed the routes" | `1.2.vrp.cvrp` input v4 | Declare `depots` beside the primary `depot`, and give a vehicle its own `start_depot_id` and `end_depot_id`. |
| "being late costs money rather than being forbidden" | `1.2.vrp.cvrp` input v4 | Declare `soft_time_windows` with `lateness_penalty_per_unit`; a node takes a hard window or a soft one, never both. |
| "each driver has their own shift length" | `1.2.vrp.cvrp` input v4 | Declare a per-vehicle `duration_limit`; where a fleet limit also applies, the tighter binds. |
| "each truck costs money to send out" | `1.2.vrp.cvrp` | Declare per-vehicle `fixed_cost` in distance units; unused vehicles are free. |
| "only certain trucks may serve this site" | `1.2.vrp.cvrp` | Declare `eligible_vehicles` on the restricted customer. |
| "vehicle types or driver skills" | typed deferral `heterogeneous_fleet_vrp` | Declare `fixed_cost` and `eligible_vehicles` instead when those capture the need. |
| "travel time changes during the day" | typed deferral `time_dependent_travel` | Travel data is static. |

## Formulation Recipe

- Required: `id`, `job_intent` (`optimize`), `depot` (an object with an `id`),
  `vehicle_count` (the most to use), `vehicle_capacity`, `customers[]` with `id`
  and `demand`, and complete directed `distances`: an object keyed by node id, each value
  an object giving the distance to every other node (a node's distance to
  itself may be left out).
- The service looks up no roads. Use a table the business has, or a map service:
  it charges for each pair, which can cost many times our price, and may forbid
  passing its figures on. Check before the quote.
- Timed routes: `travel_times` has the shape of `distances`. `time_windows`
  is an object keyed by node id, each value `[start, end]`; `service_times`
  is an object keyed by node id, each value a duration. With windows,
  `travel_times` must be complete and `service_times` must name every node,
  the depot too. A window bounds the start of service: a vehicle that
  arrives early waits until `start`, and must arrive by `end`. The depot's
  window is its opening time.
- **Every vehicle leaves at time 0.** Subtract the start of the shift from clock times:
  with an 8:00 start, 9:00 is 60 minutes. `route_duration_limit` is the latest return on
  that clock, stops and waiting included. It needs `travel_times`, not windows.
- Optional fields: `vehicles[].capacity`, `vehicles[].fixed_cost`, a
  default `vehicle_fixed_cost`, and `customers[].eligible_vehicles`.
- Objective: minimize one scalar total cost — the sum of traversed `distances`
  entries plus the `fixed_cost` of every vehicle that serves at least one
  customer.
- Units: `fixed_cost` shares the unit of `distances`; all times share one unit.
  `demand` and capacities are whole numbers.
- `eligible_vehicles`: only the listed vehicles may serve that customer. Omit it
  when any may.
- Size limits: at most 2,500 nodes (depots included), 1,000 vehicles (`vehicle_count` and `vehicles`), 100 additional
  `depots`, 1,249 `pickup_delivery_pairs`, and 1,000 entries per
  `eligible_vehicles` list.
- Answer: `routes[]`, each with `vehicle_id`, `stops[]` in order, load and distance, and
  `total_distance`. An unused vehicle is not listed.

## Example Request

```json
{
  "idempotency_key": "quote-cvrp-001",
  "problem_type": "1.2.vrp.cvrp",
  "problem_schema_version": "1.2.vrp.cvrp.input.v4",
  "input": {
    "id": "cvrp-small-001",
    "job_intent": "optimize",
    "depot": {"id": "depot"},
    "vehicle_count": 2,
    "vehicle_capacity": 10,
    "vehicle_fixed_cost": 25,
    "customers": [{"id": "c1", "demand": 4}, {"id": "c2", "demand": 6}],
    "distances": {
      "depot": {"depot": 0, "c1": 7, "c2": 9},
      "c1": {"depot": 7, "c1": 0, "c2": 3},
      "c2": {"depot": 9, "c1": 3, "c2": 0}
    }
  },
  "policy": {"max_price_usdc": "0.50"},
  "constraints": {"time_budget_ms": 30000},
  "requested_ttl_seconds": 900
}
```
