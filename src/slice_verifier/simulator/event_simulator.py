"""
Deterministic event-driven simulator for 5G slice admission.

Responsibilities:
- Process frozen synthetic service requests by capacity regime.
- Maintain independent resource state for each scenario.
- Support configurable admission-policy implementations.
- Verify proposed allocations using the deterministic verifier.
- Reserve resources only after successful verification.
- Release expired reservations before processing new arrivals.
- Record admission decisions and resource events.

This module does not execute E1-E5 experiments automatically.
It does not modify source datasets.
It does not model achieved latency or reliability.
"""

import copy
import math

from slice_verifier.admission.resource_manager import ResourceManager
from slice_verifier.verification.deterministic_verifier import (
    verify_admission,
)


EXPECTED_REGIMES = (
    "normal",
    "near_capacity",
    "overloaded",
)

ALLOCATION_FIELDS = (
    "bandwidth_mbps",
    "compute_vcpu",
    "memory_gb",
)


def _finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


class AdmissionPolicy:
    """
    Base interface for configurable admission policies.

    Subclasses implement propose_allocation().

    Return:
        dict: Proposed resource allocation.
        None: Policy declines to propose an allocation.
    """

    name = "base_policy"

    def propose_allocation(
        self,
        service_request,
        current_capacity,
        sla_policy,
    ):
        raise NotImplementedError(
            "Admission policy must implement propose_allocation()"
        )


class RequestRequirementsPolicy(AdmissionPolicy):
    """
    Baseline policy proposing the resource requirements in the request.

    This policy does not independently decide admission feasibility.
    The deterministic verifier performs resource and SLA checks.
    """

    name = "request_requirements"

    def propose_allocation(
        self,
        service_request,
        current_capacity,
        sla_policy,
    ):
        return {
            "bandwidth_mbps": service_request["bandwidth_mbps"],
            "compute_vcpu": service_request["compute_vcpu"],
            "memory_gb": service_request["memory_gb"],
        }


def _get_policy_name(policy):
    name = getattr(policy, "name", None)

    if not isinstance(name, str) or not name.strip():
        return policy.__class__.__name__

    return name.strip()


def _propose_allocation(
    policy,
    service_request,
    current_capacity,
    sla_policy,
):
    """
    Obtain an allocation proposal from a policy object or callable.
    """

    if hasattr(policy, "propose_allocation"):
        allocation = policy.propose_allocation(
            copy.deepcopy(service_request),
            copy.deepcopy(current_capacity),
            copy.deepcopy(sla_policy),
        )

    elif callable(policy):
        allocation = policy(
            copy.deepcopy(service_request),
            copy.deepcopy(current_capacity),
            copy.deepcopy(sla_policy),
        )

    else:
        raise TypeError(
            "policy must implement propose_allocation() or be callable"
        )

    if allocation is None:
        return None

    if not isinstance(allocation, dict):
        raise TypeError(
            "Admission policy must return a dictionary or None"
        )

    missing = [
        field
        for field in ALLOCATION_FIELDS
        if field not in allocation
    ]

    if missing:
        raise ValueError(
            "Policy allocation is missing fields: {}".format(
                ", ".join(missing)
            )
        )

    result = {}

    for field in ALLOCATION_FIELDS:
        value = allocation[field]

        if not _finite_number(value) or value <= 0:
            raise ValueError(
                "Policy allocation {} must be finite and positive".format(
                    field
                )
            )

        result[field] = float(value)

    return result


def _validate_dataset_structure(dataset):
    required = (
        "service_requests",
        "capacity_snapshots",
        "request_capacity_map",
        "sla_policies",
    )

    if not isinstance(dataset, dict):
        raise TypeError("dataset must be a dictionary")

    for field in required:
        if field not in dataset:
            raise ValueError(
                "Dataset is missing required field: {}".format(field)
            )

    if not isinstance(dataset["service_requests"], list):
        raise TypeError("service_requests must be a list")

    if not isinstance(dataset["capacity_snapshots"], list):
        raise TypeError("capacity_snapshots must be a list")

    if not isinstance(dataset["request_capacity_map"], list):
        raise TypeError("request_capacity_map must be a list")

    if not isinstance(dataset["sla_policies"], dict):
        raise TypeError("sla_policies must be a dictionary")


def _build_scenario_inputs(dataset, regime):
    """
    Build request and capacity inputs for one independent regime.
    """

    if regime not in EXPECTED_REGIMES:
        raise ValueError("Unsupported capacity regime: {}".format(regime))

    capacity_matches = [
        capacity
        for capacity in dataset["capacity_snapshots"]
        if capacity["capacity_status"] == regime
    ]

    if len(capacity_matches) != 1:
        raise ValueError(
            "Expected exactly one capacity snapshot for {}; found {}".format(
                regime, len(capacity_matches)
            )
        )

    capacity = copy.deepcopy(capacity_matches[0])
    capacity_id = capacity["capacity_snapshot_id"]

    request_by_id = {
        request["request_id"]: request
        for request in dataset["service_requests"]
    }

    mappings = [
        mapping
        for mapping in dataset["request_capacity_map"]
        if mapping["capacity_regime"] == regime
    ]

    selected_requests = []

    for mapping in mappings:
        request_id = mapping["request_id"]

        if request_id not in request_by_id:
            raise ValueError(
                "Mapping references unknown request: {}".format(request_id)
            )

        if mapping["capacity_snapshot_id"] != capacity_id:
            raise ValueError(
                "Mapping references an unexpected capacity snapshot "
                "for request {}".format(request_id)
            )

        selected_requests.append(
            copy.deepcopy(request_by_id[request_id])
        )

    selected_requests.sort(
        key=lambda request: (
            request["arrival_time_s"],
            request["request_id"],
        )
    )

    return capacity, selected_requests


def _release_expired(manager, current_time_s, regime, policy_name):
    """
    Release expired services at their actual expiry timestamps.

    Expired reservations are processed deterministically by expiry
    timestamp and reservation ID.
    """

    active = manager.active_reservations()

    expired = sorted(
        (
            (reservation_id, reservation)
            for reservation_id, reservation in active.items()
            if reservation["end_time_s"] <= current_time_s
        ),
        key=lambda item: (
            item[1]["end_time_s"],
            item[0],
        ),
    )

    events = []

    for reservation_id, reservation in expired:
        expiry_time = float(reservation["end_time_s"])

        released = manager.release(
            reservation_id=reservation_id,
            release_time_s=expiry_time,
        )

        events.append({
            "capacity_regime": regime,
            "policy_name": policy_name,
            "event_type": "release",
            "reservation_id": released["reservation_id"],
            "request_id": released["request_id"],
            "event_time_s": expiry_time,
            "allocation": copy.deepcopy(released["allocation"]),
        })

    return events


def run_scenario(
    dataset,
    regime,
    policy,
    seed=None,
    tolerance=1e-9,
):
    """
    Run one independent capacity-regime simulation.

    Args:
        dataset: Parsed dataset returned by load_seed_dataset().
        regime: normal, near_capacity or overloaded.
        policy: AdmissionPolicy implementation or compatible callable.
        seed: Optional dataset seed identifier.
        tolerance: Numerical tolerance for verification and reservation.

    Returns:
        dict: Scenario decisions, resource events and summary.
    """

    _validate_dataset_structure(dataset)

    if not _finite_number(tolerance) or tolerance < 0:
        raise ValueError(
            "tolerance must be finite and non-negative"
        )

    policy_name = _get_policy_name(policy)

    initial_capacity, requests = _build_scenario_inputs(
        dataset,
        regime,
    )

    manager = ResourceManager(
        initial_capacity=initial_capacity,
        tolerance=tolerance,
    )

    policies = dataset["sla_policies"]

    decisions = []
    resource_events = []

    for request in requests:
        arrival_time = request["arrival_time_s"]

        # Release expired services before processing this arrival.
        resource_events.extend(
            _release_expired(
                manager,
                arrival_time,
                regime,
                policy_name,
            )
        )

        service_type = request["service_type"]

        if service_type not in policies:
            raise ValueError(
                "No SLA policy available for service type {}".format(
                    service_type
                )
            )

        sla_policy = copy.deepcopy(policies[service_type])

        current_capacity = manager.snapshot()

        allocation = _propose_allocation(
            policy,
            request,
            current_capacity,
            sla_policy,
        )

        if allocation is None:
            decisions.append({
                "seed": seed,
                "policy_name": policy_name,
                "capacity_regime": regime,
                "request_id": request["request_id"],
                "tenant_id": request["tenant_id"],
                "arrival_time_s": arrival_time,
                "service_type": service_type,
                "admission_outcome": "policy_declined",
                "verification_passed": None,
                "verification_reason": (
                    "Admission policy did not propose an allocation."
                ),
                "resource_feasibility": None,
                "sla_policy_compatibility": None,
                "performance_evidence_status": "unavailable",
                "violated_constraints": [],
                "proposed_allocation": None,
                "reservation_id": None,
            })

            continue

        verification = verify_admission(
            service_request=request,
            proposed_allocation=allocation,
            current_capacity=current_capacity,
            sla_policy=sla_policy,
            tolerance=tolerance,
        )

        admitted = bool(verification["verification_passed"])
        reservation_id = None

        if admitted:
            reservation_id = "{}-{}".format(
                policy_name,
                request["request_id"],
            )

            end_time = arrival_time + request["duration_s"]

            reservation = manager.reserve(
                reservation_id=reservation_id,
                request_id=request["request_id"],
                allocation=allocation,
                start_time_s=arrival_time,
                end_time_s=end_time,
            )

            resource_events.append({
                "seed": seed,
                "capacity_regime": regime,
                "policy_name": policy_name,
                "event_type": "reservation",
                "reservation_id": reservation["reservation_id"],
                "request_id": reservation["request_id"],
                "event_time_s": reservation["start_time_s"],
                "allocation": copy.deepcopy(
                    reservation["allocation"]
                ),
            })

        decisions.append({
            "seed": seed,
            "policy_name": policy_name,
            "capacity_regime": regime,
            "request_id": request["request_id"],
            "tenant_id": request["tenant_id"],
            "arrival_time_s": arrival_time,
            "service_type": service_type,
            "admission_outcome": (
                "admitted" if admitted else "rejected"
            ),
            "verification_passed": admitted,
            "verification_reason": verification[
                "verification_reason"
            ],
            "resource_feasibility": verification[
                "resource_feasibility"
            ],
            "sla_policy_compatibility": verification[
                "sla_policy_compatibility"
            ],
            "performance_evidence_status": verification[
                "performance_evidence_status"
            ],
            "violated_constraints": copy.deepcopy(
                verification["violated_constraints"]
            ),
            "proposed_allocation": copy.deepcopy(allocation),
            "reservation_id": reservation_id,
        })

    # Release remaining reservations at their actual service expiry.
    active = manager.active_reservations()

    if active:
        final_time = max(
            reservation["end_time_s"]
            for reservation in active.values()
        )

        resource_events.extend(
            _release_expired(
                manager,
                final_time,
                regime,
                policy_name,
            )
        )

    admitted_count = sum(
        1
        for decision in decisions
        if decision["admission_outcome"] == "admitted"
    )

    rejected_count = sum(
        1
        for decision in decisions
        if decision["admission_outcome"] == "rejected"
    )

    policy_declined_count = sum(
        1
        for decision in decisions
        if decision["admission_outcome"] == "policy_declined"
    )

    summary = {
        "seed": seed,
        "policy_name": policy_name,
        "capacity_regime": regime,
        "request_count": len(decisions),
        "admitted_count": admitted_count,
        "rejected_count": rejected_count,
        "policy_declined_count": policy_declined_count,
        "admission_rate": (
            admitted_count / float(len(decisions))
            if decisions else 0.0
        ),
        "reservation_event_count": sum(
            1 for event in resource_events
            if event["event_type"] == "reservation"
        ),
        "release_event_count": sum(
            1 for event in resource_events
            if event["event_type"] == "release"
        ),
        "remaining_active_reservations": len(
            manager.active_reservations()
        ),
        "performance_evidence_status": "unavailable",
    }

    return {
        "seed": seed,
        "policy_name": policy_name,
        "capacity_regime": regime,
        "decisions": decisions,
        "resource_events": resource_events,
        "summary": summary,
        "final_capacity": manager.snapshot(),
    }


def run_simulation(
    dataset,
    policy=None,
    seed=None,
    tolerance=1e-9,
):
    """
    Run all three capacity regimes independently for one seed.

    Each regime receives its own ResourceManager and starts from
    its own original capacity snapshot.

    Args:
        dataset: Parsed dataset returned by load_seed_dataset().
        policy: Configurable admission policy. Defaults to
                RequestRequirementsPolicy.
        seed: Optional seed identifier.
        tolerance: Numerical tolerance.

    Returns:
        dict: Results grouped by capacity regime and aggregate summary.
    """

    _validate_dataset_structure(dataset)

    if policy is None:
        policy = RequestRequirementsPolicy()

    scenario_results = {}

    for regime in EXPECTED_REGIMES:
        scenario_results[regime] = run_scenario(
            dataset=dataset,
            regime=regime,
            policy=policy,
            seed=seed,
            tolerance=tolerance,
        )

    all_decisions = []
    all_events = []

    for regime in EXPECTED_REGIMES:
        all_decisions.extend(
            scenario_results[regime]["decisions"]
        )
        all_events.extend(
            scenario_results[regime]["resource_events"]
        )

    total_requests = len(all_decisions)

    admitted_count = sum(
        1 for decision in all_decisions
        if decision["admission_outcome"] == "admitted"
    )

    rejected_count = sum(
        1 for decision in all_decisions
        if decision["admission_outcome"] == "rejected"
    )

    policy_declined_count = sum(
        1 for decision in all_decisions
        if decision["admission_outcome"] == "policy_declined"
    )

    return {
        "seed": seed,
        "policy_name": _get_policy_name(policy),
        "data_origin": dataset.get("data_origin", "unspecified"),
        "scenario_results": scenario_results,
        "decisions": all_decisions,
        "resource_events": all_events,
        "summary": {
            "seed": seed,
            "policy_name": _get_policy_name(policy),
            "request_count": total_requests,
            "admitted_count": admitted_count,
            "rejected_count": rejected_count,
            "policy_declined_count": policy_declined_count,
            "admission_rate": (
                admitted_count / float(total_requests)
                if total_requests else 0.0
            ),
            "performance_evidence_status": "unavailable",
        },
    }
