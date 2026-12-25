"""Solver-independent A3 binary admission optimisation model."""

from itertools import combinations
import math

RESOURCES = ("bandwidth_mbps", "compute_vcpu", "memory_gb")


class A3ModelError(ValueError):
    pass


def _number(value, name):
    if isinstance(value, bool):
        raise A3ModelError("{} must be numeric".format(name))
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise A3ModelError("{} must be numeric".format(name))
    if not math.isfinite(value) or value < 0:
        raise A3ModelError("{} must be finite and non-negative".format(name))
    return value


def build_a3_model(candidates, capacity, existing_reservations=None):
    """Build binary variables and time-indexed resource constraints."""
    existing_reservations = existing_reservations or []

    if not isinstance(candidates, (list, tuple)):
        raise A3ModelError("candidates must be a list or tuple")
    if not isinstance(capacity, dict):
        raise A3ModelError("capacity must be a dictionary")

    limits = {r: _number(capacity.get(r), r) for r in RESOURCES}
    normalised = []
    seen = set()

    for item in candidates:
        if not isinstance(item, dict):
            raise A3ModelError("candidate must be a dictionary")

        rid = item.get("request_id")
        if not isinstance(rid, str) or not rid:
            raise A3ModelError("request_id must be non-empty")
        if rid in seen:
            raise A3ModelError("duplicate request_id: " + rid)
        seen.add(rid)

        allocation = item.get("allocation")
        if not isinstance(allocation, dict):
            raise A3ModelError("allocation must be a dictionary")

        allocation = {
            r: _number(allocation.get(r), rid + "." + r)
            for r in RESOURCES
        }
        start = _number(item.get("start_time_s"), "start_time_s")
        end = _number(item.get("end_time_s"), "end_time_s")
        if end <= start:
            raise A3ModelError("end_time_s must exceed start_time_s")

        eligible = item.get("eligible", True)
        if not isinstance(eligible, bool):
            raise A3ModelError("eligible must be boolean")

        normalised.append({
            "request_id": rid,
            "priority": _number(item.get("priority"), "priority"),
            "allocation": allocation,
            "start_time_s": start,
            "end_time_s": end,
            "eligible": eligible,
        })

    reservations = []
    for item in existing_reservations:
        allocation = item.get("allocation")
        if not isinstance(allocation, dict):
            raise A3ModelError("reservation allocation must be a dictionary")

        allocation = {
            r: _number(allocation.get(r), "reservation." + r)
            for r in RESOURCES
        }
        start = _number(item.get("start_time_s"), "reservation start")
        end = _number(item.get("end_time_s"), "reservation end")
        if end <= start:
            raise A3ModelError("reservation end must exceed start")

        reservations.append({
            "allocation": allocation,
            "start_time_s": start,
            "end_time_s": end,
        })

    boundaries = sorted(set(
        [t for x in normalised
         for t in (x["start_time_s"], x["end_time_s"])] +
        [t for x in reservations
         for t in (x["start_time_s"], x["end_time_s"])]
    ))

    constraints = []
    for left, right in zip(boundaries, boundaries[1:]):
        midpoint = (left + right) / 2.0
        active = [
            i for i, x in enumerate(normalised)
            if x["start_time_s"] <= midpoint < x["end_time_s"]
        ]
        if not active:
            continue

        residual = {}
        for resource in RESOURCES:
            used = sum(
                x["allocation"][resource] for x in reservations
                if x["start_time_s"] <= midpoint < x["end_time_s"]
            )
            residual[resource] = limits[resource] - used
            if residual[resource] < -1e-9:
                raise A3ModelError(
                    "existing reservations exceed " + resource
                )

        constraints.append({
            "interval_start_s": left,
            "interval_end_s": right,
            "candidate_indices": active,
            "residual_capacity": residual,
        })

    return {
        "model_type": "binary_time_indexed_admission",
        "candidates": normalised,
        "variable_names": [x["request_id"] for x in normalised],
        "objective_coefficients": [x["priority"] for x in normalised],
        "upper_bounds": [int(x["eligible"]) for x in normalised],
        "capacity": limits,
        "constraints": constraints,
        "existing_reservation_count": len(reservations),
    }


def solve_a3_exact(model, max_candidates=24):
    """Exact exhaustive solver for small tests, not production MILP."""
    candidates = model["candidates"]
    count = len(candidates)

    if count > max_candidates:
        raise A3ModelError(
            "test solver supports at most {} candidates".format(max_candidates)
        )

    best_score = -1.0
    best_bits = None

    for size in range(count + 1):
        for chosen in combinations(range(count), size):
            selected = set(chosen)
            if any(model["upper_bounds"][i] == 0 for i in selected):
                continue

            feasible = True
            for constraint in model["constraints"]:
                for resource in RESOURCES:
                    used = sum(
                        candidates[i]["allocation"][resource]
                        for i in constraint["candidate_indices"]
                        if i in selected
                    )
                    if used > constraint["residual_capacity"][resource] + 1e-9:
                        feasible = False
                        break
                if not feasible:
                    break

            if not feasible:
                continue

            score = sum(candidates[i]["priority"] for i in chosen)
            bits = tuple(int(i in selected) for i in range(count))

            if (score > best_score + 1e-12 or
                (abs(score - best_score) <= 1e-12 and
                 (best_bits is None or bits > best_bits))):
                best_score = score
                best_bits = bits

    if best_bits is None:
        best_bits = tuple(0 for _ in candidates)

    return {
        "selected_request_ids": [
            candidates[i]["request_id"]
            for i, bit in enumerate(best_bits) if bit
        ],
        "decision_by_request_id": {
            x["request_id"]: ("admit" if best_bits[i] else "reject")
            for i, x in enumerate(candidates)
        },
        "objective_value": best_score,
        "solver": "exact_enumeration_test_only",
        "optimal": True,
    }
