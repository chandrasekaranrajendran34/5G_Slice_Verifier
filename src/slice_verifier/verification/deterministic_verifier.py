"""
Integrated deterministic verifier for 5G slice admission.

Verification stages:
1. JSON Schema input validation
2. Resource feasibility
3. SLA policy compatibility

Achieved latency and reliability modelling is deliberately deferred.
This module does not reserve resources or execute admission.
"""

from .input_validator import validate_verification_inputs
from .resource_checker import check_resource_feasibility
from .sla_checker import check_sla_compatibility


def verify_admission(
    service_request,
    proposed_allocation,
    current_capacity,
    sla_policy,
    tolerance=1e-9,
):
    """
    Validate and verify a proposed 5G slice admission.

    Raises:
        ValueError: If any input fails JSON Schema validation.
        TypeError: If tolerance or checker arguments have invalid types.
        FileNotFoundError: If a required JSON Schema is missing.

    Returns:
        dict: Deterministic verification result.
    """

    # Stage 1: Validate all inputs against JSON Schemas.
    validate_verification_inputs(
        service_request=service_request,
        proposed_allocation=proposed_allocation,
        current_capacity=current_capacity,
        sla_policy=sla_policy,
    )

    # Stage 2: Check resource feasibility.
    resource_result = check_resource_feasibility(
        proposed_allocation=proposed_allocation,
        current_capacity=current_capacity,
        tolerance=tolerance,
    )

    # Stage 3: Check SLA policy compatibility.
    sla_result = check_sla_compatibility(
        service_request=service_request,
        proposed_allocation=proposed_allocation,
        sla_policy=sla_policy,
        tolerance=tolerance,
    )

    violations = (
        resource_result["violated_constraints"]
        + sla_result["violated_constraints"]
    )

    verification_passed = (
        resource_result["resource_feasibility"]
        and sla_result["sla_policy_compatibility"]
    )

    return {
        "verification_passed": verification_passed,
        "verification_scope": (
            "resource_and_policy_compatibility_only"
        ),
        "resource_feasibility": resource_result[
            "resource_feasibility"
        ],
        "sla_policy_compatibility": sla_result[
            "sla_policy_compatibility"
        ],
        "performance_evidence_status": "unavailable",
        "checks": {
            "resource": resource_result["checks"],
            "sla": sla_result["checks"],
        },
        "violated_constraints": violations,
        "verification_reason": (
            "All resource and SLA policy compatibility checks passed."
            if verification_passed
            else "One or more deterministic feasibility checks failed."
        ),
        "tolerance": float(tolerance),
    }
