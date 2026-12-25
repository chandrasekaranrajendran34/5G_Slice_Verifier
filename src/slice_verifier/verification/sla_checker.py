"""
Deterministic SLA policy compatibility checks.

Checks declared request and proposed allocation requirements
against the applicable service-specific SLA policy.

Does not estimate achieved latency or reliability.
"""

import math


def _valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def check_sla_compatibility(
    service_request,
    proposed_allocation,
    sla_policy,
    tolerance=1e-9
):
    """Return deterministic SLA policy compatibility results."""

    if not isinstance(service_request, dict):
        raise TypeError("service_request must be a dictionary")

    if not isinstance(proposed_allocation, dict):
        raise TypeError("proposed_allocation must be a dictionary")

    if not isinstance(sla_policy, dict):
        raise TypeError("sla_policy must be a dictionary")

    if not _valid_number(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")

    checks = {}
    violations = []

    def compare_numeric(check_name, actual, limit, condition):
        if not _valid_number(actual) or not _valid_number(limit):
            checks[check_name] = False
            violations.append(check_name + "_INVALID")
            return

        passed = condition(float(actual), float(limit), tolerance)
        checks[check_name] = passed

        if not passed:
            violations.append(check_name)

    # Service type must match the applicable policy.
    request_type = service_request.get("service_type")
    policy_type = sla_policy.get("service_type")

    checks["SERVICE_TYPE_MATCH"] = (
        isinstance(request_type, str)
        and isinstance(policy_type, str)
        and request_type == policy_type
    )

    if not checks["SERVICE_TYPE_MATCH"]:
        violations.append("SERVICE_TYPE_MISMATCH")

    # Proposed bandwidth must satisfy the policy minimum.
    compare_numeric(
        "BANDWIDTH_MINIMUM",
        proposed_allocation.get("bandwidth_mbps"),
        sla_policy.get("minimum_bandwidth_mbps"),
        lambda actual, limit, tol: actual + tol >= limit,
    )

    # Proposed compute and memory must not exceed policy limits.
    compare_numeric(
        "COMPUTE_MAXIMUM",
        proposed_allocation.get("compute_vcpu"),
        sla_policy.get("maximum_compute_vcpu"),
        lambda actual, limit, tol: actual <= limit + tol,
    )

    compare_numeric(
        "MEMORY_MAXIMUM",
        proposed_allocation.get("memory_gb"),
        sla_policy.get("maximum_memory_gb"),
        lambda actual, limit, tol: actual <= limit + tol,
    )

    # Declared request latency target must be policy-compatible.
    compare_numeric(
        "LATENCY_POLICY_COMPATIBILITY",
        service_request.get("latency_requirement_ms"),
        sla_policy.get("maximum_latency_ms"),
        lambda actual, limit, tol: actual <= limit + tol,
    )

    # Declared request reliability target must meet policy minimum.
    compare_numeric(
        "RELIABILITY_POLICY_COMPATIBILITY",
        service_request.get("reliability_requirement"),
        sla_policy.get("minimum_reliability"),
        lambda actual, limit, tol: actual + tol >= limit,
    )

    # Requested isolation must be explicitly allowed.
    requested_isolation = service_request.get("isolation_level")
    allowed_isolation = sla_policy.get("allowed_isolation_levels")

    isolation_valid = (
        isinstance(allowed_isolation, (list, tuple))
        and len(allowed_isolation) > 0
        and all(isinstance(item, str) for item in allowed_isolation)
        and isinstance(requested_isolation, str)
    )

    isolation_passed = (
        isolation_valid
        and requested_isolation in allowed_isolation
    )

    checks["ISOLATION_ALLOWED"] = isolation_passed

    if not isolation_passed:
        violations.append("ISOLATION_NOT_ALLOWED")

    return {
        "sla_policy_compatibility": all(checks.values()),
        "checks": checks,
        "violated_constraints": violations,
        "performance_evidence_status": "unavailable",
        "tolerance": float(tolerance),
    }
