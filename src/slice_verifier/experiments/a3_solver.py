"""Production MILP solver adapter for A3."""

from slice_verifier.experiments.a3_milp_model import (
    A3ModelError,
    RESOURCES,
)


def solve_a3_milp(model, milp_function=None):
    """Solve an A3 model with SciPy MILP or an injected compatible solver.

    The injected solver is intended for controlled testing.
    No heuristic or exhaustive fallback is used.
    """
    if milp_function is None:
        try:
            from scipy.optimize import milp as milp_function
            from scipy.optimize import Bounds, LinearConstraint
        except ImportError:
            return {
                "status": "solver_unavailable",
                "solver": "scipy.optimize.milp",
                "message": "SciPy MILP is not installed",
                "selected_request_ids": [],
                "objective_value": None,
                "optimal": False,
            }
    else:
        try:
            from scipy.optimize import Bounds, LinearConstraint
        except ImportError:
            # Injected solver tests can provide a function accepting the
            # documented SciPy-style keyword arguments. Bounds and
            # LinearConstraint are represented by simple local objects.
            Bounds = None
            LinearConstraint = None

    candidates = model["candidates"]
    n = len(candidates)

    if n == 0:
        return {
            "status": "optimal",
            "solver": "scipy.optimize.milp",
            "selected_request_ids": [],
            "objective_value": 0.0,
            "optimal": True,
        }

    try:
        import numpy as np
    except ImportError:
        return {
            "status": "solver_unavailable",
            "solver": "scipy.optimize.milp",
            "message": "NumPy is required by the MILP adapter",
            "selected_request_ids": [],
            "objective_value": None,
            "optimal": False,
        }

    rows = []
    upper = []

    for constraint in model["constraints"]:
        for resource in RESOURCES:
            row = [0.0] * n
            for index in constraint["candidate_indices"]:
                row[index] = candidates[index]["allocation"][resource]
            rows.append(row)
            upper.append(constraint["residual_capacity"][resource])

    if Bounds is None:
        class Bounds:
            def __init__(self, lb, ub):
                self.lb, self.ub = lb, ub

        class LinearConstraint:
            def __init__(self, A, lb, ub):
                self.A, self.lb, self.ub = A, lb, ub

    constraints = []
    if rows:
        constraints.append(
            LinearConstraint(
                np.asarray(rows, dtype=float),
                np.full(len(rows), -np.inf),
                np.asarray(upper, dtype=float),
            )
        )

    objective = -np.asarray(model["objective_coefficients"], dtype=float)

    try:
        result = milp_function(
            c=objective,
            integrality=np.ones(n, dtype=int),
            bounds=Bounds(
                np.zeros(n),
                np.asarray(model["upper_bounds"], dtype=float),
            ),
            constraints=constraints if constraints else None,
            options={"presolve": True},
        )
    except Exception as exc:
        return {
            "status": "solver_error",
            "solver": "scipy.optimize.milp",
            "message": "{}: {}".format(type(exc).__name__, exc),
            "selected_request_ids": [],
            "objective_value": None,
            "optimal": False,
        }

    if getattr(result, "x", None) is None:
        return {
            "status": "no_solution",
            "solver": "scipy.optimize.milp",
            "message": str(getattr(result, "message", "No solution returned")),
            "selected_request_ids": [],
            "objective_value": None,
            "optimal": False,
        }

    selected = [
        candidates[i]["request_id"]
        for i, value in enumerate(result.x)
        if value >= 0.5
    ]

    return {
        "status": "optimal" if result.status == 0 else "non_optimal",
        "solver": "scipy.optimize.milp",
        "message": str(getattr(result, "message", "")),
        "selected_request_ids": selected,
        "objective_value": -float(result.fun) if result.fun is not None else None,
        "optimal": result.status == 0,
    }
