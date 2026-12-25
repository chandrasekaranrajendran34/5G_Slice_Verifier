"""
Deterministic admission proposal agent.

Combines analyst and resource-assessor outputs to propose ADMIT,
REJECT, or COUNTER_OFFER. It does not reserve resources or perform
final verification.
"""

import copy
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from slice_verifier.agents.agent_base import BaseAgent
from slice_verifier.negotiation.counter_offer_validator import (
    validate_counter_offer,
)


class AdmissionDecisionAgent(BaseAgent):
    role = "admission_decision"
    accepted_message_types = frozenset({"task_assignment"})
    response_message_type = "admission_proposal"

    def __init__(
        self,
        experiment_id="E1",
        method_id="proposed_agent",
        verifier_enabled=True,
        tolerance=1e-9,
        schema_path=None,
    ):
        super().__init__()

        if experiment_id not in {"E1", "E2", "E3", "E4", "E5"}:
            raise ValueError("Unsupported experiment_id")

        if not isinstance(method_id, str) or not method_id.strip():
            raise ValueError("method_id must be a non-empty string")

        if not isinstance(verifier_enabled, bool):
            raise TypeError("verifier_enabled must be boolean")

        if (
            isinstance(tolerance, bool)
            or not isinstance(tolerance, (int, float))
            or not math.isfinite(float(tolerance))
            or tolerance < 0
        ):
            raise ValueError("tolerance must be finite and non-negative")

        self.experiment_id = experiment_id
        self.method_id = method_id
        self.verifier_enabled = verifier_enabled
        self.tolerance = float(tolerance)

        if schema_path is None:
            root = Path(__file__).resolve().parents[3]
            schema_path = (
                root / "data" / "schemas"
                / "admission_decision.schema.json"
            )

        with open(str(schema_path), "r", encoding="utf-8") as handle:
            self.schema = json.load(handle)

        Draft202012Validator.check_schema(self.schema)
        self.schema_validator = Draft202012Validator(self.schema)

    @staticmethod
    def _number(value, field_name):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            raise ValueError(
                "{} must be a finite number".format(field_name)
            )
        return float(value)

    @staticmethod
    def _require_dict(value, field_name):
        if not isinstance(value, dict):
            raise TypeError("{} must be a dictionary".format(field_name))

    def _validate_inputs(
        self,
        request,
        analyst,
        resource,
        policy,
        decision_id,
        timestamp_s,
        decision_latency_ms,
    ):
        self._require_dict(request, "service_request")
        self._require_dict(analyst, "analyst_assessment")
        self._require_dict(resource, "resource_assessment")
        self._require_dict(policy, "sla_policy")

        for name, value in (
            ("decision_id", decision_id),
            ("request_id", request.get("request_id")),
            ("policy_id", policy.get("policy_id")),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("{} must be a non-empty string".format(name))

        if analyst.get("request_id") != request["request_id"]:
            raise ValueError("Analyst request_id does not match request")

        if resource.get("request_id") != request["request_id"]:
            raise ValueError("Resource request_id does not match request")

        if analyst.get("policy_id") != policy["policy_id"]:
            raise ValueError("Analyst policy_id does not match policy")

        if not isinstance(analyst.get("sla_compatible"), bool):
            raise ValueError("analyst sla_compatible must be boolean")

        if not isinstance(resource.get("resource_feasible"), bool):
            raise ValueError("resource_feasible must be boolean")

        if not isinstance(analyst.get("counter_offer_allowed"), bool):
            raise ValueError("counter_offer_allowed must be boolean")

        if not isinstance(resource.get("available_capacity"), dict):
            raise ValueError("available_capacity must be a dictionary")

        for key in (
            "bandwidth_mbps",
            "compute_vcpu",
            "memory_gb",
        ):
            self._number(
                request.get(key),
                "service_request.{}".format(key),
            )
            self._number(
                resource["available_capacity"].get(key),
                "available_capacity.{}".format(key),
            )

        timestamp_s = self._number(timestamp_s, "timestamp_s")
        decision_latency_ms = self._number(
            decision_latency_ms, "decision_latency_ms"
        )

        if timestamp_s < 0 or decision_latency_ms < 0:
            raise ValueError("timestamps and latency must be non-negative")

        return timestamp_s, decision_latency_ms

    def _build_counter_offer(self, request, resource, policy):
        """
        Construct a conservative candidate offer.

        Bandwidth is capped by available capacity. Latency and
        reliability are adjusted only to satisfy the policy limits.
        The existing validator remains authoritative.
        """
        available = resource["available_capacity"]

        compute = self._number(
            request["compute_vcpu"], "compute_vcpu"
        )
        memory = self._number(
            request["memory_gb"], "memory_gb"
        )

        if compute > available["compute_vcpu"] + self.tolerance:
            return None

        if memory > available["memory_gb"] + self.tolerance:
            return None

        requested_bandwidth = self._number(
            request["bandwidth_mbps"], "bandwidth_mbps"
        )
        available_bandwidth = self._number(
            available["bandwidth_mbps"], "available bandwidth"
        )

        offered_bandwidth = min(
            requested_bandwidth, available_bandwidth
        )

        offered_latency = min(
            self._number(
                request["latency_requirement_ms"],
                "latency_requirement_ms",
            ),
            self._number(
                policy["maximum_latency_ms"], "max_latency_ms"
            ),
        )

        offered_reliability = max(
            self._number(
                request["reliability_requirement"],
                "reliability_requirement",
            ),
            self._number(
                policy["minimum_reliability"],
                "min_reliability",
            ),
        )

        if offered_bandwidth <= 0 or offered_latency <= 0:
            return None

        offer = {
            "bandwidth_mbps": offered_bandwidth,
            "latency_requirement_ms": offered_latency,
            "reliability_requirement": offered_reliability,
        }

        validation = validate_counter_offer(
            service_request=request,
            counter_offer=offer,
            sla_policy=policy,
            tolerance=self.tolerance,
        )

        if not validation.get("counter_offer_permitted", False):
            return None

        if offered_bandwidth > available_bandwidth + self.tolerance:
            return None

        return offer

    def decide(
        self,
        service_request,
        analyst_assessment,
        resource_assessment,
        sla_policy,
        decision_id,
        timestamp_s,
        decision_latency_ms=0.0,
    ):
        request = copy.deepcopy(service_request)
        analyst = copy.deepcopy(analyst_assessment)
        resource = copy.deepcopy(resource_assessment)
        policy = copy.deepcopy(sla_policy)

        timestamp_s, decision_latency_ms = self._validate_inputs(
            request,
            analyst,
            resource,
            policy,
            decision_id,
            timestamp_s,
            decision_latency_ms,
        )

        sla_ok = analyst["sla_compatible"]
        resources_ok = resource["resource_feasible"]

        violations = []
        violations.extend(analyst.get("violated_constraints", []))
        violations.extend(resource.get("violated_constraints", []))

        counter_offer = None

        if sla_ok and resources_ok:
            decision = "admit"
            reason = "SLA requirements and resource feasibility checks passed"

        elif analyst["counter_offer_allowed"]:
            counter_offer = self._build_counter_offer(
                request, resource, policy
            )

            if counter_offer is not None:
                decision = "counter_offer"
                reason = (
                    "Original request requires adjustment; "
                    "candidate offer passed deterministic policy validation"
                )
            else:
                decision = "reject"
                reason = (
                    "No policy-compliant and resource-feasible "
                    "counter-offer could be constructed"
                )
        else:
            decision = "reject"
            reason = (
                "Request is infeasible or SLA-incompatible and "
                "counter-offers are not permitted"
            )

        record = {
            "decision_id": decision_id,
            "request_id": request["request_id"],
            "experiment_id": self.experiment_id,
            "method_id": self.method_id,
            "decision": decision,
            "decision_reason": reason,
            "verifier_enabled": self.verifier_enabled,
            "verifier_passed": None,
            "violated_constraints": sorted(
                set(str(item) for item in violations)
            ),
            "decision_latency_ms": decision_latency_ms,
            "timestamp_s": timestamp_s,
            "counter_offer": counter_offer,
        }

        errors = sorted(
            self.schema_validator.iter_errors(record),
            key=lambda error: list(error.path),
        )
        if errors:
            raise ValueError(
                "Admission decision schema validation failed: {}".format(
                    "; ".join(error.message for error in errors)
                )
            )

        return record

    def process(self, payload, context):
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dictionary")

        required = {
            "service_request",
            "analyst_assessment",
            "resource_assessment",
            "sla_policy",
            "decision_id",
        }

        if set(payload) != required:
            raise ValueError(
                "payload must contain exactly: {}".format(
                    ", ".join(sorted(required))
                )
            )

        request = payload["service_request"]

        if (
            not isinstance(request, dict)
            or request.get("request_id") != context.request_id
        ):
            raise ValueError("Request ID does not match agent context")

        return self.decide(
            service_request=request,
            analyst_assessment=payload["analyst_assessment"],
            resource_assessment=payload["resource_assessment"],
            sla_policy=payload["sla_policy"],
            decision_id=payload["decision_id"],
            timestamp_s=context.timestamp_s,
        )
