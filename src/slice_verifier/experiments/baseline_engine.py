"""Shared deterministic resource and SLA admission engine."""

from slice_verifier.admission.resource_manager import ResourceManager
from slice_verifier.verification.resource_checker import (
    check_resource_feasibility,
)
from slice_verifier.verification.sla_checker import (
    check_sla_compatibility,
)


class BaselineEngine:

    def __init__(self, capacity_snapshot):
        self.manager = ResourceManager(capacity_snapshot)
        self.decisions = []

    @staticmethod
    def allocation_for(request):
        return {
            "bandwidth_mbps": request["bandwidth_mbps"],
            "compute_vcpu": request["compute_vcpu"],
            "memory_gb": request["memory_gb"],
        }

    def evaluate(self, request, sla_policy):
        allocation = self.allocation_for(request)
        current_capacity = self.manager.snapshot()

        resource_result = check_resource_feasibility(
            allocation,
            current_capacity,
        )

        sla_result = check_sla_compatibility(
            request,
            allocation,
            sla_policy,
        )

        feasible = (
            resource_result["resource_feasibility"]
            and sla_result["sla_policy_compatibility"]
        )

        return {
            "allocation": allocation,
            "resource_result": resource_result,
            "sla_result": sla_result,
            "feasible": feasible,
            "capacity_before": current_capacity,
        }

    def decide(self, request, sla_policy, method_id):
        arrival = request["arrival_time_s"]
        duration = request["duration_s"]

        self.manager.release_expired(arrival)

        evaluation = self.evaluate(request, sla_policy)

        if not evaluation["feasible"]:
            decision = "reject"
            reservation = None
            reason = "resource_or_sla_infeasible"
        else:
            reservation_id = "{}-{}".format(
                method_id,
                request["request_id"],
            )

            reservation = self.manager.reserve(
                reservation_id=reservation_id,
                request_id=request["request_id"],
                allocation=evaluation["allocation"],
                start_time_s=arrival,
                end_time_s=arrival + duration,
            )

            decision = "admit"
            reason = "resource_and_sla_compatible"

        record = {
            "request_id": request["request_id"],
            "decision": decision,
            "decision_reason": reason,
            "allocation": evaluation["allocation"],
            "resource_feasible": evaluation["resource_result"][
                "resource_feasibility"
            ],
            "sla_compatible": evaluation["sla_result"][
                "sla_policy_compatibility"
            ],
            "resource_violations": evaluation["resource_result"][
                "violated_constraints"
            ],
            "sla_violations": evaluation["sla_result"][
                "violated_constraints"
            ],
            "performance_evidence_status": "unavailable",
            "reservation": reservation,
            "capacity_before": evaluation["capacity_before"],
            "capacity_after": self.manager.snapshot(),
        }

        self.decisions.append(record)
        return record
