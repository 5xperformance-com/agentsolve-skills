# Vehicle Routing: Beyond A First Job

Contents: Timed Routes And Size · Deferrals And Routing Choices · Output And Self-Checks · Common Pitfalls

The first page is [problem-type-vrp-cvrp.md](problem-type-vrp-cvrp.md).

## Timed Routes And Size

- Timed routes (`travel_times` with hard `time_windows`, `service_times` or
  `route_duration_limit`) are offered only to engines that declare them; the
  quote lists the engines that do. On a large timed route an engine can end
  without a first plan within its budget; the job is then refunded with
  `OUTPUT_CONTRACT_VIOLATION`, and a longer budget does not guarantee a plan.
- Size tier (the quote's `complexity_tier`): customer-count tiers are
  `S <= 25`, `M <= 75`, and `L` 76-2,499, excluding the depot. The L tier is
  not a capacity or latency guarantee. Inspect vehicle count, matrix and
  eligibility density, time constraints, pickup-delivery pairs, and depots in
  the quote descriptor.

## Deferrals And Routing Choices

| Required semantic | Action |
|---|---|
| split delivery | code `split_delivery_vrp`, nearest_supported_subset each customer served exactly once, roadmap_status `deferred` |
| vehicle skills or full fleet types | code `heterogeneous_fleet_vrp`, nearest_supported_subset per-vehicle capacity, fixed cost, and explicit eligibility, roadmap_status `deferred` |
| time-varying travel | code `time_dependent_travel`, nearest_supported_subset static matrix routing, roadmap_status `deferred` |

Paired pickup and delivery, several depots, and soft windows are supported
schema fields:

- `pickup_delivery_pairs` names a `pickup_id`, a `delivery_id`, and the
  `quantity` that rides between them. Both customers declare `demand: 0` — the
  pair's quantity is the flow. One vehicle carries the pair, pickup first, and
  capacity bounds what is on board at every stop rather than the route total.
- `depots` names additional depots beside the required `depot`, and a vehicle
  may declare `start_depot_id`, `end_depot_id`, and its own `duration_limit`.
  Omit them and the vehicle works the primary depot under the fleet limit.
- `soft_time_windows` prices lateness instead of forbidding it: a node declares
  `start`, `end`, and `lateness_penalty_per_unit`, and any service starting
  after `end` adds that price per unit to the objective. A node declares either
  a hard window or a soft one, never both. Soft windows, like a per-vehicle
  `duration_limit`, need `travel_times`.

Per-vehicle fixed costs and explicit eligibility are supported schema fields,
not deferrals: model a skill requirement as an explicit `eligible_vehicles`
list when the qualifying vehicles are known.

## Output And Self-Checks

The output cites `1.2.vrp.cvrp.output.v4`. Read `routes[].vehicle_id`,
`routes[].stops[]`, load or cumulative-load values, distance, duration,
top-level `total_distance`, `total_fixed_cost`, and `total_cost`, and
conditional timing fields `arrival_time`, `service_start_time`, and
`service_completion_time` when hard windows are present. A vehicle omitted
from `routes[]` was not deployed and incurs no fixed cost.

Before quote creation, check that total demand does not exceed aggregate
capacity, every customer's demand fits at least one of its eligible vehicles,
every customer appears once, the depot is present, all matrix arcs exist, and
hard windows can be reached under the supplied travel-time matrix. A request
that fails one of these checks is refused with `INVALID_PAYLOAD`; correct it
before retrying.

## Common Pitfalls

Capacity-overflow routes, missing depot arcs, inconsistent
time units, impossible hard windows, too many decimals ([rounding](reference-how-to-buy.md#describe-the-problem)), fixed
costs stated in money units while distances use another unit, an
`eligible_vehicles` list naming undeclared vehicles, and mistaking per-vehicle
capacity for full fleet-type modelling.

For formulation and result-confidence guidance, see
[formulation-patterns.md](formulation-patterns.md),
[infeasibility-diagnostics.md](infeasibility-diagnostics.md), and
[reference-verification-and-certificates.md](reference-verification-and-certificates.md).
