"""Scenario-isolated, time-aware batch admission scheduler."""

from collections import defaultdict
import math

from slice_verifier.admission.resource_manager import ResourceManager
from slice_verifier.verification.resource_checker import (
    check_resource_feasibility,
)
from slice_verifier.verification.sla_checker import (
    check_sla_compatibility,
)


class BatchScheduler:

    VALID_POLICIES = {"A1", "A2", "A4"}

    def __init__(self, window_seconds=60.0):
        if not math.isfinite(window_seconds) or window_seconds <= 0:
            raise ValueError("window_seconds must be positive and finite")

        self.window_seconds = float(window_seconds)

    @staticmethod
    def _resource_efficiency(request, capacity):
        ratios = [
            request["bandwidth_mbps"] /
            max(capacity["total_bandwidth_mbps"], 1e-12),
            request["compute_vcpu"] /
            max(capacity["total_compute_vcpu"], 1e-12),
            request["memory_gb"] /
            max(capacity["total_memory_gb"], 1e-12),
        ]
        return 1.0 - min(1.0, sum(ratios) / 3.0)

    @staticmethod
    def _resource_balance(request, capacity):
        ratios = [
            request["bandwidth_mbps"] /
            max(capacity["total_bandwidth_mbps"], 1e-12),
            request["compute_vcpu"] /
            max(capacity["total_compute_vcpu"], 1e-12),
            request["memory_gb"] /
            max(capacity["total_memory_gb"], 1e-12),
        ]
        return 1.0 - min(1.0, max(ratios) - min(ratios))

    def _rank(self, items, policy, capacity):
        if policy == "A1":
            return sorted(
                items,
                key=lambda x: (
                    x["request"]["arrival_time_s"],
                    x["request"]["request_id"],
                ),
            )

        if policy == "A2":
            return sorted(
                items,
                key=lambda x: (
                    -x["request"]["priority"],
                    -self._resource_efficiency(
                        x["request"], capacity
                    ),
                    x["request"]["request_id"],
                ),
            )

        if policy == "A4":
            def raw_components(item):
                request = item["request"]

                priority = (request["priority"] - 1.0) / 4.0

                ratios = [
                    request["bandwidth_mbps"] /
                    max(capacity["total_bandwidth_mbps"], 1e-12),
                    request["compute_vcpu"] /
                    max(capacity["total_compute_vcpu"], 1e-12),
                    request["memory_gb"] /
                    max(capacity["total_memory_gb"], 1e-12),
                ]

                efficiency = 1.0 - min(1.0, sum(ratios) / 3.0)
                balance = 1.0 - min(
                    1.0, max(ratios) - min(ratios)
                )

                return priority, efficiency, balance

            components = {
                item["request"]["request_id"]: raw_components(item)
                for item in items
            }

            def normalise(values):
                low = min(values.values())
                high = max(values.values())

                if abs(high - low) <= 1e-12:
                    return {key: 0.5 for key in values}

                return {
                    key: (value - low) / (high - low)
                    for key, value in values.items()
                }

            priorities = {
                key: values[0]
                for key, values in components.items()
            }
            efficiencies = normalise({
                key: values[1]
                for key, values in components.items()
            })
            balances = normalise({
                key: values[2]
                for key, values in components.items()
            })

            scores = {
                key: (
                    0.40 * priorities[key]
                    + 0.35 * efficiencies[key]
                    + 0.25 * balances[key]
                )
                for key in components
            }

            return sorted(
                items,
                key=lambda item: (
                    -scores[item["request"]["request_id"]],
                    item["request"]["request_id"],
                ),
            )

        raise ValueError("Unsupported policy: {}".format(policy))

    def run(self, workload_items, policy):
        if policy not in self.VALID_POLICIES:
            raise ValueError("Unsupported policy: {}".format(policy))

        scenarios = defaultdict(list)

        for item in workload_items:
            scenarios[item["capacity_regime"]].append(item)

        records = []

        for regime in sorted(scenarios):
            items = scenarios[regime]
            capacity = items[0]["capacity_snapshot"]

            signatures = {
                (
                    x["capacity_snapshot"]["capacity_snapshot_id"],
                    x["capacity_snapshot"]["available_bandwidth_mbps"],
                    x["capacity_snapshot"]["available_compute_vcpu"],
                    x["capacity_snapshot"]["available_memory_gb"],
                )
                for x in items
            }

            if len(signatures) != 1:
                raise ValueError(
                    "Inconsistent capacity snapshots in {}".format(regime)
                )

            manager = ResourceManager(capacity)
            windows = defaultdict(list)

            for item in items:
                arrival = float(item["request"]["arrival_time_s"])
                window_id = int(arrival // self.window_seconds)
                windows[window_id].append(item)

            for window_id in sorted(windows):
                decision_time = (window_id + 1) * self.window_seconds

                manager.release_expired(decision_time)

                ranked = self._rank(
                    windows[window_id],
                    policy,
                    capacity,
                )

                for item in ranked:
                    request = item["request"]
                    allocation = {
                        "bandwidth_mbps": request["bandwidth_mbps"],
                        "compute_vcpu": request["compute_vcpu"],
                        "memory_gb": request["memory_gb"],
                    }

                    resource_result = check_resource_feasibility(
                        allocation,
                        manager.snapshot(),
                    )

                    sla_result = check_sla_compatibility(
                        request,
                        allocation,
                        item["sla_policy"],
                    )

                    feasible = (
                        resource_result["resource_feasibility"]
                        and sla_result["sla_policy_compatibility"]
                    )

                    reservation = None

                    if feasible:
                        reservation = manager.reserve(
                            reservation_id="{}-{}-{}".format(
                                policy,
                                regime,
                                request["request_id"],
                            ),
                            request_id=request["request_id"],
                            allocation=allocation,
                            start_time_s=decision_time,
                            end_time_s=(
                                decision_time + request["duration_s"]
                            ),
                        )

                    records.append({
                        "request_id": request["request_id"],
                        "seed": item["seed"],
                        "capacity_regime": regime,
                        "policy": policy,
                        "decision": "admit" if feasible else "reject",
                        "arrival_time_s": request["arrival_time_s"],
                        "decision_time_s": decision_time,
                        "service_start_time_s": (
                            decision_time if feasible else None
                        ),
                        "scheduling_wait_s": (
                            decision_time - request["arrival_time_s"]
                        ),
                        "decision_latency_ms": None,
                        # Legacy fields retained for compatibility.
                        "resource_feasible": (
                            resource_result["resource_feasibility"]
                        ),
                        "sla_compatible": (
                            sla_result["sla_policy_compatibility"]
                        ),

                        # Canonical deterministic verification evidence.
                        "resource_feasibility": (
                            resource_result["resource_feasibility"]
                        ),
                        "sla_policy_compatibility": (
                            sla_result["sla_policy_compatibility"]
                        ),
                        "verification_passed": feasible,
                        "verification_evidence_status": "available",
                        "resource_checks": resource_result["checks"],
                        "sla_policy_checks": sla_result["checks"],
                        "violated_constraints": (
                            resource_result["violated_constraints"]
                            + sla_result["violated_constraints"]
                        ),

                        "allocation": allocation,
                        "reservation": reservation,
                        "performance_evidence_status": "unavailable",
                    })

        return sorted(
            records,
            key=lambda x: (
                x["capacity_regime"],
                x["arrival_time_s"],
                x["request_id"],
            ),
        )
