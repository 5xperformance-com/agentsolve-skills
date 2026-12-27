# Problem Type: Convex QP

Input `2.3.qp.input.v1`, output `2.3.qp.output.v1`.

Use `2.3.qp` for continuous decision variables with a convex quadratic
objective and linear constraints: a variance or spread to minimize, a
least-squares fit to targets, or a quadratic smoothing penalty over a linear
model. Variables, constraint rows, and metadata use the `2.1.lp` vocabulary;
only the objective function differs. A model with no quadratic term belongs in
`2.1.lp`, whose verifier judges optimality by duality checks within the
declared tolerance.

To buy, follow [how to buy](reference-how-to-buy.md); it says what each field
around `input` does.

Beyond a first job: [more on this class](details-qp.md).

## Customer Phrasing

| Customer phrasing | Decision | Notes |
|---|---|---|
| "quadratic risk minimization / minimize variance subject to linear constraints" | `2.3.qp` | Enter a covariance `Σ` as `coeff_ii = Σ_ii` and `coeff_ij = 2Σ_ij`; do not silently linearize. |
| "constrained least squares / curve fit with bounds" | `2.3.qp` | Expand `‖Nx − t‖²` into quadratic and linear objective terms; the rows stay linear. |
| "smoothing or regularization with a quadratic penalty over a linear model" | `2.3.qp` | The penalty is a convex quadratic objective term; the model's rows stay linear. |
| "use at most K of the options, or pay a fixed charge for using one" | typed deferral `quadratic_integer_variables` | Cardinality limits and fixed charges need integer decisions; `2.3.qp` is continuous. |
| "robust coefficient set / ellipsoidal uncertainty" | typed deferral `quadratic_or_conic_optimization` | A robust counterpart is a conic program; no canonical schema accepts a cone. |
| "non-convex quadratic (indefinite) objective" | typed deferral `nonconvex_quadratic_objective` | `2.3.qp` needs a positive-semidefinite form under `minimize` and a negative-semidefinite one under `maximize`. |
| "quadratic constraint" | typed deferral `quadratic_constraint` | Constraint rows stay linear. |

## Formulation Recipe

- Variables: continuous variables with finite bounds where the domain provides
  them.
- Constraints: linear equalities or inequalities in the `2.1.lp` row shape.
- Objective: `"type": "quadratic"` with `quadratic_terms` (a list of
  `{"x", "y", "coeff"}` monomials), `linear_terms`, and `constant`. The
  objective value is literally
  `Σ coeff·x·y + Σ linear_terms·x + constant`.
- Each unordered pair appears once. Listing both `{"x": "a", "y": "b"}` and
  `{"x": "b", "y": "a"}`, or repeating a pair, is rejected at schema validation
  with the pair named; it is never summed. Terms name declared variables only.
- Direction: `minimize` needs a positive-semidefinite quadratic part and
  `maximize` a negative-semidefinite one. Convexity is decided once, when the
  payload is normalized, within a published tolerance `δ`: `1e-9` times the
  larger of 1 and the largest diagonal magnitude of `M`.
- Size tier (the quote's `complexity_tier`): variable count selects it —
  `S` <= 25, `M` 26–100, `L` 101–10,000. The schema also caps constraints at
  50,000 and quadratic terms at 250,000, and the quadratic terms may span at
  most 2,000 distinct variables. The descriptor adds `quadratic_term_count`,
  `quadratic_support_count`, and `quadratic_coefficient_magnitude_span` to the
  linear features.

## Coefficient Convention

`coeff` is the full polynomial coefficient of the monomial `x·y`; `x == y`
gives `coeff·x²`. In matrix form the objective is `xᵀMx + cᵀx + d` with `M`
symmetric, `M[i,i] = coeff_ii` and `M[i,j] = M[j,i] = coeff_ij / 2`. A
covariance `Σ` therefore enters as `coeff_ii = Σ_ii` and `coeff_ij = 2·Σ_ij`,
each pair once.
Entering `Σ_ij` instead would halve the covariance.

## Example Request

```json
{
  "idempotency_key": "quote-qp-001",
  "problem_type": "2.3.qp",
  "problem_schema_version": "2.3.qp.input.v1",
  "input": {
    "id": "qp-small-001",
    "variables": {
      "a": {"type": "continuous", "lb": 0, "ub": 1},
      "b": {"type": "continuous", "lb": 0, "ub": 1}
    },
    "constraints": [
      {
        "id": "one_batch",
        "function": {"type": "linear", "coefficients": {"a": 1, "b": 1}, "constant": -1},
        "set": {"type": "zeros"}
      }
    ],
    "objective": {
      "id": "min_blend_variance",
      "sense": "minimize",
      "function": {
        "type": "quadratic",
        "quadratic_terms": [
          {"x": "a", "y": "a", "coeff": 0.04},
          {"x": "a", "y": "b", "coeff": 0.012},
          {"x": "b", "y": "b", "coeff": 0.09}
        ],
        "linear_terms": {},
        "constant": 0
      }
    }
  },
  "policy": {"max_price_usdc": "0.50"},
  "requested_ttl_seconds": 900
}
```
