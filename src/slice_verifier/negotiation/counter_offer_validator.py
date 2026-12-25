"""
Deterministic SLA counter-offer policy validator.

This module checks whether a proposed counter-offer is permitted
under the original service request and applicable SLA policy.

It does not:
- Obtain tenant acceptance.
- Reserve resources.
- Perform final admission verification.
- Modify the original request or proposed offer.
"""

import math


def _is_finite_number(value):
    """Return True for finite numeric values, excluding booleans."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def validate_counter_offer(
    service_request,
    counter_offer,
    sla_policy,
    tolerance=1e-9,
):
    """
    Validate a proposed counter-offer against the original request
    and applicable SLA policy.

    Returns:
        dict: Deterministic policy-validation result.

    Raises:
        TypeError: If an input is not a dictionary.
        ValueError: If required fields or numeric values are invalid.
    """

    if not isinstance(service_request, dict):
        raise TypeError("service_request must be a dictionary")

    if not isinstance(counter_offer, dict):
        raise TypeError("counter_offer must be a dictionary")

    if not isinstance(sla_policy, dict):
        raise TypeError("sla_policy must be a dictionary")

    if not _is_finite_number(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite non-negative number")

    request_fields = (
        "request_id",
        "service_type",
        "bandwidth_mbps",
        "compute_vcpu",
        "memory_gb",
        "latency_requirement_ms",
        "reliability_requirement",
        "isolation_level",
    )

    offer_fields = (
        "bandwidth_mbps",
        "latency_requirement_ms",
        "reliability_requirement",
    )

    policy_fields = (
        "policy_id",
        "service_type",
        "minimum_bandwidth_mbps",
        "maximum_latency_ms",
        "minimum_reliability",
        "maximum_compute_vcpu",
        "maximum_memory_gb",
        "allowed_isolation_levels",
        "counter_offer_allowed",
        "maximum_latency_relaxation_percent",
        "maximum_bandwidth_reduction_percent",
    )

    missing_request = [
        field for field in request_fields
        if field not in service_request
    ]
    missing_offer = [
        field for field in offer_fields
        if field not in counter_offer
    ]
    missing_policy = [
        field for field in policy_fields
        if field not in sla_policy
    ]

    if missing_request:
        raise ValueError(
            "service_request missing fields: {}".format(
                ", ".join(sorted(missing_request))
            )
        )

    if missing_offer:
        raise ValueError(
            "counter_offer missing fields: {}".format(
                ", ".join(sorted(missing_offer))
            )
        )

    if missing_policy:
        raise ValueError(
            "sla_policy missing fields: {}".format(
                ", ".join(sorted(missing_policy))
            )
        )

    numeric_values = {
        "request bandwidth": service_request["bandwidth_mbps"],
        "request compute": service_request["compute_vcpu"],
        "request memory": service_request["memory_gb"],
        "request latency": service_request["latency_requirement_ms"],
        "request reliability": service_request["reliability_requirement"],
        "offered bandwidth": counter_offer["bandwidth_mbps"],
        "offered latency": counter_offer["latency_requirement_ms"],
        "offered reliability": counter_offer["reliability_requirement"],
        "policy minimum bandwidth": sla_policy["minimum_bandwidth_mbps"],
        "policy maximum latency": sla_policy["maximum_latency_ms"],
        "policy minimum reliability": sla_policy["minimum_reliability"],
        "policy maximum compute": sla_policy["maximum_compute_vcpu"],
        "policy maximum memory": sla_policy["maximum_memory_gb"],
        "maximum latency relaxation": (
            sla_policy["maximum_latency_relaxation_percent"]
        ),
        "maximum bandwidth reduction": (
            sla_policy["maximum_bandwidth_reduction_percent"]
        ),
    }

    for name, value in numeric_values.items():
        if not _is_finite_number(value):
            raise ValueError(
                "{} must be a finite number".format(name)
            )

    positive_fields = (
        "request bandwidth",
        "request compute",
        "request memory",
        "request latency",
        "offered bandwidth",
        "offered latency",
        "policy minimum bandwidth",
        "policy maximum latency",
        "policy maximum compute",
        "policy maximum memory",
    )

    for name in positive_fields:
        if numeric_values[name] <= 0:
            raise ValueError(
                "{} must be greater than zero".format(name)
            )

    for name in ("request reliability", "offered reliability",
                 "policy minimum reliability"):
        if not 0 < numeric_values[name] <= 1:
            raise ValueError(
                "{} must be greater than zero and at most one".format(name)
            )

    for name in (
        "maximum latency relaxation",
        "maximum bandwidth reduction",
    ):
        if not 0 <= numeric_values[name] <= 100:
            raise ValueError(
                "{} must be between zero and 100".format(name)
            )

    if not isinstance(sla_policy["counter_offer_allowed"], bool):
        raise ValueError("counter_offer_allowed must be a boolean")

    if not isinstance(sla_policy["allowed_isolation_levels"], list):
        raise ValueError("allowed_isolation_levels must be a list")

    if not sla_policy["allowed_isolation_levels"]:
        raise ValueError("allowed_isolation_levels cannot be empty")

    if not all(
        isinstance(level, str)
        for level in sla_policy["allowed_isolation_levels"]
    ):
        raise ValueError(
            "allowed_isolation_levels must contain strings"
        )

    if not isinstance(service_request["service_type"], str):
        raise ValueError("service_request.service_type must be a string")

    if not isinstance(sla_policy["service_type"], str):
        raise ValueError("sla_policy.service_type must be a string")

    if not isinstance(service_request["isolation_level"], str):
        raise ValueError("service_request.isolation_level must be a string")

    violations = []
    checks = {}

    def add_check(name, passed, violation):
        checks[name] = bool(passed)
        if not passed:
            violations.append(violation)

    requested_bandwidth = float(service_request["bandwidth_mbps"])
    offered_bandwidth = float(counter_offer["bandwidth_mbps"])
    requested_latency = float(
        service_request["latency_requirement_ms"]
    )
    offered_latency = float(
        counter_offer["latency_requirement_ms"]
    )
    requested_reliability = float(
        service_request["reliability_requirement"]
    )
    offered_reliability = float(
        counter_offer["reliability_requirement"]
    )

    bandwidth_reduction_percent = (
        (requested_bandwidth - offered_bandwidth)
        / requested_bandwidth
        * 100.0
    )

    latency_relaxation_percent = (
        (offered_latency - requested_latency)
        / requested_latency
        * 100.0
    )

    # A tighter latency offer is not a relaxation.
    latency_relaxation_percent = max(0.0, latency_relaxation_percent)

    add_check(
        "counter_offer_permitted",
        sla_policy["counter_offer_allowed"],
        "COUNTER_OFFER_NOT_PERMITTED",
    )

    add_check(
        "service_type_compatible",
        service_request["service_type"] == sla_policy["service_type"],
        "SERVICE_TYPE_POLICY_MISMATCH",
    )

    add_check(
        "bandwidth_not_increased",
        offered_bandwidth <= requested_bandwidth + tolerance,
        "COUNTER_OFFER_INCREASES_BANDWIDTH",
    )

    add_check(
        "bandwidth_reduction_limit",
        bandwidth_reduction_percent
        <= float(sla_policy["maximum_bandwidth_reduction_percent"])
        + tolerance,
        "MAXIMUM_BANDWIDTH_REDUCTION_EXCEEDED",
    )

    add_check(
        "bandwidth_policy_minimum",
        offered_bandwidth + tolerance
        >= float(sla_policy["minimum_bandwidth_mbps"]),
        "POLICY_MINIMUM_BANDWIDTH_VIOLATED",
    )

    add_check(
        "latency_relaxation_limit",
        latency_relaxation_percent
        <= float(sla_policy["maximum_latency_relaxation_percent"])
        + tolerance,
        "MAXIMUM_LATENCY_RELAXATION_EXCEEDED",
    )

    add_check(
        "latency_policy_maximum",
        offered_latency
        <= float(sla_policy["maximum_latency_ms"]) + tolerance,
        "POLICY_MAXIMUM_LATENCY_EXCEEDED",
    )

    add_check(
        "reliability_not_reduced",
        offered_reliability + tolerance >= requested_reliability,
        "COUNTER_OFFER_REDUCES_RELIABILITY",
    )

    add_check(
        "reliability_policy_minimum",
        offered_reliability + tolerance
        >= float(sla_policy["minimum_reliability"]),
        "POLICY_MINIMUM_RELIABILITY_VIOLATED",
    )

    add_check(
        "compute_policy_maximum",
        float(service_request["compute_vcpu"])
        <= float(sla_policy["maximum_compute_vcpu"]) + tolerance,
        "POLICY_MAXIMUM_COMPUTE_EXCEEDED",
    )

    add_check(
        "memory_policy_maximum",
        float(service_request["memory_gb"])
        <= float(sla_policy["maximum_memory_gb"]) + tolerance,
        "POLICY_MAXIMUM_MEMORY_EXCEEDED",
    )

    add_check(
        "isolation_policy_compatible",
        service_request["isolation_level"]
        in sla_policy["allowed_isolation_levels"],
        "ISOLATION_LEVEL_NOT_ALLOWED",
    )

    violations = sorted(set(violations))
    permitted = not violations

    return {
        "counter_offer_permitted": permitted,
        "checks": checks,
        "violated_constraints": violations,
        "bandwidth_reduction_percent": bandwidth_reduction_percent,
        "latency_relaxation_percent": latency_relaxation_percent,
        "verification_reason": (
            "Counter-offer satisfies all deterministic policy checks."
            if permitted
            else "Counter-offer violates one or more policy constraints."
        ),
        "verification_scope": "counter_offer_policy_compatibility_only",
    }
