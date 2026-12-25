"""
Deterministic Analyst Agent for 5G network-slice requests.

Validates service requests and SLA policies, then produces a
structured compatibility assessment. It does not make admission
decisions or assess available network capacity.
"""

import copy
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from slice_verifier.agents.agent_base import BaseAgent


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = PROJECT_ROOT / "data" / "schemas"

REQUEST_SCHEMA_PATH = SCHEMA_DIR / "service_request.schema.json"
POLICY_SCHEMA_PATH = SCHEMA_DIR / "sla_policy.schema.json"


def _load_schema(path):
    with path.open("r", encoding="utf-8") as handle:
        schema = json.load(handle)

    Draft202012Validator.check_schema(schema)
    return schema


def _check_finite_numbers(value, location="root"):
    if isinstance(value, bool):
        return

    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            raise ValueError(
                "Non-finite numeric value at {}".format(location)
            )
        return

    if isinstance(value, dict):
        for key, item in value.items():
            _check_finite_numbers(item, "{}.{}".format(location, key))

    elif isinstance(value, list):
        for index, item in enumerate(value):
            _check_finite_numbers(
                item, "{}[{}]".format(location, index)
            )


def _validate_record(record, schema, record_name):
    if not isinstance(record, dict):
        raise TypeError("{} must be a dictionary".format(record_name))

    _check_finite_numbers(record, record_name)

    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(record),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )

    if errors:
        details = []
        for error in errors:
            path = ".".join(str(part) for part in error.absolute_path)
            if not path:
                path = record_name
            details.append("{}: {}".format(path, error.message))

        raise ValueError(
            "{} validation failed: {}".format(
                record_name, "; ".join(details)
            )
        )


class AnalystAgent(BaseAgent):

    role = "analyst"
    accepted_message_types = frozenset({"task_assignment"})
    response_message_type = "intent_analysis"

    def __init__(self):
        super().__init__()
        self.request_schema = _load_schema(REQUEST_SCHEMA_PATH)
        self.policy_schema = _load_schema(POLICY_SCHEMA_PATH)

    def analyse(self, service_request, sla_policy):

        request = copy.deepcopy(service_request)
        policy = copy.deepcopy(sla_policy)

        _validate_record(
            request, self.request_schema, "service_request"
        )
        _validate_record(
            policy, self.policy_schema, "sla_policy"
        )

        if request["service_type"] != policy["service_type"]:
            raise ValueError(
                "Service request and SLA policy service types do not match"
            )

        checks = {
            "bandwidth": (
                request["bandwidth_mbps"]
                >= policy["minimum_bandwidth_mbps"]
            ),
            "latency": (
                request["latency_requirement_ms"]
                <= policy["maximum_latency_ms"]
            ),
            "reliability": (
                request["reliability_requirement"]
                >= policy["minimum_reliability"]
            ),
            "compute": (
                request["compute_vcpu"]
                <= policy["maximum_compute_vcpu"]
            ),
            "memory": (
                request["memory_gb"]
                <= policy["maximum_memory_gb"]
            ),
            "isolation": (
                request["isolation_level"]
                in policy["allowed_isolation_levels"]
            ),
        }

        violation_messages = {
            "bandwidth": "Requested bandwidth is below the SLA minimum",
            "latency": "Requested latency exceeds the SLA maximum",
            "reliability": "Requested reliability is below the SLA minimum",
            "compute": "Requested compute exceeds the SLA maximum",
            "memory": "Requested memory exceeds the SLA maximum",
            "isolation": "Requested isolation level is not permitted",
        }

        violations = [
            violation_messages[name]
            for name, passed in checks.items()
            if not passed
        ]

        return {
            "request_id": request["request_id"],
            "tenant_id": request["tenant_id"],
            "policy_id": policy["policy_id"],
            "service_type": request["service_type"],
            "analysis_status": "completed",
            "sla_compatible": all(checks.values()),
            "checks": checks,
            "violated_constraints": violations,
            "counter_offer_allowed": policy["counter_offer_allowed"],
            "requested_requirements": {
                "bandwidth_mbps": request["bandwidth_mbps"],
                "compute_vcpu": request["compute_vcpu"],
                "memory_gb": request["memory_gb"],
                "latency_requirement_ms": request[
                    "latency_requirement_ms"
                ],
                "reliability_requirement": request[
                    "reliability_requirement"
                ],
                "isolation_level": request["isolation_level"],
            },
            "sla_limits": {
                "minimum_bandwidth_mbps": policy[
                    "minimum_bandwidth_mbps"
                ],
                "maximum_latency_ms": policy["maximum_latency_ms"],
                "minimum_reliability": policy[
                    "minimum_reliability"
                ],
                "maximum_compute_vcpu": policy[
                    "maximum_compute_vcpu"
                ],
                "maximum_memory_gb": policy[
                    "maximum_memory_gb"
                ],
                "allowed_isolation_levels": list(
                    policy["allowed_isolation_levels"]
                ),
            },
        }

    def process(self, payload, context):

        if not isinstance(payload, dict):
            raise TypeError("Analyst payload must be a dictionary")

        required = {"service_request", "sla_policy"}

        if set(payload) != required:
            raise ValueError(
                "Analyst payload must contain exactly: "
                "service_request and sla_policy"
            )

        result = self.analyse(
            payload["service_request"],
            payload["sla_policy"],
        )

        if result["request_id"] != context.request_id:
            raise ValueError(
                "Analysed request ID does not match agent context"
            )

        return result
