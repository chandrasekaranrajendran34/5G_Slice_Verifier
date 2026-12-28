"""A3 time-window batch preparation and reservation-aware MILP execution."""

import math
from collections import defaultdict

from slice_verifier.admission.resource_manager import ResourceManager
from slice_verifier.experiments.a3_milp_model import build_a3_model
from slice_verifier.experiments.a3_solver import solve_a3_milp
from slice_verifier.verification.sla_checker import check_sla_compatibility
from slice_verifier.experiments.a3_solution_validator import validate_a3_solution


RESOURCE_KEYS = (
    "bandwidth_mbps",
    "compute_vcpu",
    "memory_gb",
)


class A3BatchScheduler:

    def __init__(self, window_seconds=60.0, solver_function=None):
        self.window_seconds = float(window_seconds)
        if not math.isfinite(self.window_seconds) or self.window_seconds <= 0:
            raise ValueError("window_seconds must be finite and positive")
        self.solver_function = solver_function

    @staticmethod
    def _allocation(request):
        return {
            "bandwidth_mbps": float(request["bandwidth_mbps"]),
            "compute_vcpu": float(request["compute_vcpu"]),
            "memory_gb": float(request["memory_gb"]),
        }

    @staticmethod
    def _capacity(snapshot):
        return {
            "bandwidth_mbps": float(snapshot["available_bandwidth_mbps"]),
            "compute_vcpu": float(snapshot["available_compute_vcpu"]),
            "memory_gb": float(snapshot["available_memory_gb"]),
        }

    @staticmethod
    def _manager_capacity(capacity):
        result = {}
        for resource in RESOURCE_KEYS:
            result["total_" + resource] = capacity[resource]
            result["available_" + resource] = capacity[resource]
        return result

    def _solve(self, model):
        if self.solver_function is None:
            return solve_a3_milp(model)
        return solve_a3_milp(
            model, milp_function=self.solver_function
        )

    def run(self, workload_items):
        if not isinstance(workload_items, (list, tuple)):
            raise ValueError("workload_items must be a list or tuple")

        scenarios = defaultdict(list)
        seen = set()

        for item in workload_items:
            request = item["request"]
            request_id = request["request_id"]

            if request_id in seen:
                raise ValueError("duplicate request_id: " + request_id)
            seen.add(request_id)

            arrival = float(request["arrival_time_s"])
            if not math.isfinite(arrival) or arrival < 0:
                raise ValueError("invalid arrival_time_s")

            regime = item["capacity_regime"]
            seed = item["seed"]
            window_id = int(arrival // self.window_seconds)
            scenarios[(seed, regime, window_id)].append(item)

        managers = {}
        scenario_capacities = {}
        output = []

        for seed, regime, window_id in sorted(scenarios):
            items = scenarios[(seed, regime, window_id)]
            items.sort(key=lambda x: (
                float(x["request"]["arrival_time_s"]),
                x["request"]["request_id"],
            ))

            scenario_key = (seed, regime)
            decision_time = (window_id + 1) * self.window_seconds

            first_snapshot = items[0]["capacity_snapshot"]
            capacity = self._capacity(first_snapshot)

            for item in items[1:]:
                if self._capacity(item["capacity_snapshot"]) != capacity:
                    raise ValueError(
                        "capacity snapshot differs within scenario window"
                    )

            if scenario_key not in managers:
                managers[scenario_key] = ResourceManager(
                    self._manager_capacity(capacity)
                )
                scenario_capacities[scenario_key] = capacity
            elif scenario_capacities[scenario_key] != capacity:
                raise ValueError(
                    "capacity snapshot differs across scenario windows"
                )

            manager = managers[scenario_key]

            # Release reservations whose end time has passed.
            manager.release_expired(decision_time)

            active_reservations = list(
                manager.active_reservations().values()
            )

            candidates = []
            compatibility = {}
            sla_evidence = {}

            for item in items:
                request = item["request"]
                policy = item["sla_policy"]
                allocation = self._allocation(request)

                sla_result = check_sla_compatibility(
                    request, allocation, policy
                )
                compatible = bool(
                    sla_result.get("sla_policy_compatibility", False)
                    if isinstance(sla_result, dict) else sla_result
                )
                compatibility[request["request_id"]] = compatible
                sla_evidence[request["request_id"]] = (
                    sla_result if isinstance(sla_result, dict) else {}
                )

                duration = float(request["duration_s"])
                if not math.isfinite(duration) or duration <= 0:
                    raise ValueError("invalid service duration")

                candidates.append({
                    "request_id": request["request_id"],
                    "priority": float(request["priority"]),
                    "allocation": allocation,
                    "start_time_s": decision_time,
                    "end_time_s": decision_time + duration,
                    "eligible": compatible,
                })

            model = build_a3_model(
                candidates,
                scenario_capacities[scenario_key],
                existing_reservations=active_reservations,
            )

            result = self._solve(model)
            status = result.get("status", "solver_error")
            selected = set(result.get("selected_request_ids", []))

            # Whole-solution validation is distinct from per-request
            # resource feasibility.
            solution_validation_status = "not_run"
            solution_validation_errors = []
            solution_validation_passed = None

            # Reserve only after a confirmed optimal solver result.
            if status == "optimal":
                valid_ids = {x["request_id"] for x in candidates}
                if not selected.issubset(valid_ids):
                    raise ValueError("solver returned unknown request IDs")

                existing_for_validation = (
                list(active_reservations.values())
                if isinstance(active_reservations, dict)
                else list(active_reservations)
            )
                validation = validate_a3_solution(
                    candidates=candidates,
                    capacity=model['capacity'],
                    selected_request_ids=selected,
                    existing_reservations=existing_for_validation,
                )
                solution_validation_errors = validation["errors"]
                solution_validation_passed = validation["valid"]
                solution_validation_status = (
                    "passed" if validation["valid"] else "failed"
                )
                if not validation["valid"]:
                    status = "invalid_solution"
                    selected = set()
                for request_id in sorted(selected):
                    candidate = next(
                        x for x in candidates
                        if x["request_id"] == request_id
                    )
                    if not candidate["eligible"]:
                        raise ValueError(
                            "solver selected SLA-ineligible request"
                        )

                    manager.reserve(
                        reservation_id="A3-{}-{}-{}".format(
                            seed, regime, request_id
                        ),
                        request_id=request_id,
                        allocation=candidate["allocation"],
                        start_time_s=candidate["start_time_s"],
                        end_time_s=candidate["end_time_s"],
                    )

            for item in items:
                request = item["request"]
                request_id = request["request_id"]
                compatible = compatibility[request_id]

                if status == "optimal":
                    decision = (
                        "admit" if request_id in selected else "reject"
                    )
                else:
                    decision = "not_evaluated"

                output.append({
                    "request_id": request_id,
                    "seed": seed,
                    "capacity_regime": regime,
                    "policy": "A3",
                    "window_id": window_id,
                    "decision_time_s": decision_time,
                    "service_start_time_s": decision_time,
                    "scheduling_wait_s": (
                        decision_time -
                        float(request["arrival_time_s"])
                    ),
                    # Legacy SLA field retained for compatibility.
                    "sla_compatible": compatible,

                    # Canonical per-request SLA evidence.
                    "sla_policy_compatibility": compatible,
                    "sla_policy_checks": sla_evidence[request_id].get(
                        "checks", {}
                    ),
                    "sla_violated_constraints": sla_evidence[
                        request_id
                    ].get("violated_constraints", []),

                    # Individual resource feasibility is not evaluated
                    # by the whole-solution A3 validator.
                    "resource_feasibility": None,
                    "verification_passed": None,
                    "verification_evidence_status": "partial",

                    # Evidence applies to the complete MILP solution.
                    "solution_validation_status": (
                        solution_validation_status
                    ),
                    "solution_validation_passed": (
                        solution_validation_passed
                    ),
                    "solution_validation_errors": (
                        solution_validation_errors
                    ),

                    "decision": decision,
                    "solver_status": status,
                    "solver": result.get("solver"),
                    "solver_objective_value": result.get(
                        "objective_value"
                    ),
                    "existing_reservation_count": len(
                        active_reservations
                    ),
                    "performance_evidence_status": "unavailable",
                })

        return sorted(
            output,
            key=lambda x: (
                x["seed"],
                x["capacity_regime"],
                x["window_id"],
                x["request_id"],
            ),
        )
