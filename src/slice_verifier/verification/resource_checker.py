"""
Deterministic resource feasibility checks.

Checks proposed bandwidth, compute and memory allocations against
current available capacity. Does not reserve resources.
"""

import math


RESOURCE_FIELDS = (
    ("bandwidth_mbps", "available_bandwidth_mbps",
     "total_bandwidth_mbps", "BANDWIDTH"),
    ("compute_vcpu", "available_compute_vcpu",
     "total_compute_vcpu", "COMPUTE"),
    ("memory_gb", "available_memory_gb",
     "total_memory_gb", "MEMORY"),
)


def _valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def check_resource_feasibility(
    proposed_allocation,
    current_capacity,
    tolerance=1e-9
):
    """Return deterministic resource feasibility results."""

    if not isinstance(proposed_allocation, dict):
        raise TypeError("proposed_allocation must be a dictionary")

    if not isinstance(current_capacity, dict):
        raise TypeError("current_capacity must be a dictionary")

    if not _valid_number(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")

    checks = {}
    violations = []

    for allocation_key, available_key, total_key, name in RESOURCE_FIELDS:
        allocation = proposed_allocation.get(allocation_key)
        available = current_capacity.get(available_key)
        total = current_capacity.get(total_key)

        if not _valid_number(allocation) or allocation <= 0:
            checks[name + "_ALLOCATION_VALID"] = False
            checks[name + "_FEASIBLE"] = False
            violations.append(name + "_ALLOCATION_INVALID")
            continue

        checks[name + "_ALLOCATION_VALID"] = True

        if (
            not _valid_number(available)
            or not _valid_number(total)
            or total <= 0
            or available < 0
            or available > total + tolerance
        ):
            checks[name + "_CAPACITY_INTEGRITY"] = False
            checks[name + "_FEASIBLE"] = False
            violations.append(name + "_CAPACITY_INVALID")
            continue

        checks[name + "_CAPACITY_INTEGRITY"] = True

        feasible = allocation <= available + tolerance
        checks[name + "_FEASIBLE"] = feasible

        if not feasible:
            violations.append("INSUFFICIENT_" + name)

    return {
        "resource_feasibility": all(
            checks.get(name + "_FEASIBLE", False)
            for name in ("BANDWIDTH", "COMPUTE", "MEMORY")
        ),
        "checks": checks,
        "violated_constraints": violations,
        "tolerance": float(tolerance),
    }
