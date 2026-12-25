import copy
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from slice_verifier.agents.agent_base import BaseAgent
from slice_verifier.verification.resource_checker import (
    check_resource_feasibility,
)


def _contains_non_finite(value):
    if isinstance(value, float):
        return not math.isfinite(value)
    if isinstance(value, dict):
        return any(_contains_non_finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_non_finite(v) for v in value)
    return False


def _load_schema(filename):
    root = Path(__file__).resolve().parents[3]
    path = root / "data" / "schemas" / filename

    if not path.is_file():
        raise FileNotFoundError("Schema not found: {}".format(path))

    with path.open("r", encoding="utf-8") as handle:
        schema = json.load(handle)

    Draft202012Validator.check_schema(schema)
    return schema


class ResourceAssessorAgent(BaseAgent):
    """Deterministic resource feasibility assessment; no reservation."""

    role = "resource_assessor"
    accepted_message_types = ("task_assignment",)
    response_message_type = "resource_assessment"

    def __init__(self, tolerance=1e-9):
        if (
            isinstance(tolerance, bool)
            or not isinstance(tolerance, (int, float))
            or not math.isfinite(float(tolerance))
            or tolerance < 0
        ):
            raise ValueError(
                "tolerance must be finite and non-negative"
            )

        self.tolerance = float(tolerance)
        self.request_validator = Draft202012Validator(
            _load_schema("service_request.schema.json")
        )
        self.capacity_validator = Draft202012Validator(
            _load_schema("network_capacity.schema.json")
        )

    @staticmethod
    def _validate(record, validator, name):
        if not isinstance(record, dict):
            raise ValueError("{} must be a dictionary".format(name))

        if _contains_non_finite(record):
            raise ValueError(
                "{} contains a non-finite number".format(name)
            )

        errors = sorted(
            validator.iter_errors(record),
            key=lambda error: str(error.absolute_path),
        )

        if errors:
            details = "; ".join(
                "{}: {}".format(
                    ".".join(str(x) for x in error.absolute_path)
                    or "<root>",
                    error.message,
                )
                for error in errors
            )
            raise ValueError("Invalid {}: {}".format(name, details))

    def assess(self, service_request, capacity_snapshot):
        request = copy.deepcopy(service_request)
        capacity = copy.deepcopy(capacity_snapshot)

        self._validate(request, self.request_validator, "service_request")
        self._validate(
            capacity, self.capacity_validator, "capacity_snapshot"
        )

        allocation = {
            "bandwidth_mbps": request["bandwidth_mbps"],
            "compute_vcpu": request["compute_vcpu"],
            "memory_gb": request["memory_gb"],
        }

        checker_capacity = {
            "available_bandwidth_mbps":
                capacity["available_bandwidth_mbps"],
            "total_bandwidth_mbps":
                capacity["total_bandwidth_mbps"],
            "available_compute_vcpu":
                capacity["available_compute_vcpu"],
            "total_compute_vcpu":
                capacity["total_compute_vcpu"],
            "available_memory_gb":
                capacity["available_memory_gb"],
            "total_memory_gb":
                capacity["total_memory_gb"],
        }

        result = check_resource_feasibility(
            allocation,
            checker_capacity,
            tolerance=self.tolerance,
        )

        integrity_errors = [
            key for key, passed in result["checks"].items()
            if key.endswith("_CAPACITY_INTEGRITY") and not passed
        ]

        if integrity_errors:
            raise ValueError(
                "Invalid capacity integrity: {}".format(
                    ", ".join(integrity_errors)
                )
            )

        available = {
            "bandwidth_mbps": capacity["available_bandwidth_mbps"],
            "compute_vcpu": capacity["available_compute_vcpu"],
            "memory_gb": capacity["available_memory_gb"],
        }

        shortfalls = {
            "bandwidth_mbps": max(
                0.0, allocation["bandwidth_mbps"]
                - available["bandwidth_mbps"]
            ),
            "compute_vcpu": max(
                0.0, allocation["compute_vcpu"]
                - available["compute_vcpu"]
            ),
            "memory_gb": max(
                0.0, allocation["memory_gb"]
                - available["memory_gb"]
            ),
        }

        feasible = result["resource_feasibility"]

        return {
            "request_id": request["request_id"],
            "capacity_snapshot_id": capacity["capacity_snapshot_id"],
            "network_id": capacity["network_id"],
            "capacity_status": capacity["capacity_status"],
            "assessment_status": (
                "feasible" if feasible else "infeasible"
            ),
            "resource_feasible": feasible,
            "checks": result["checks"],
            "violated_constraints": result["violated_constraints"],
            "requested_allocation": allocation,
            "available_capacity": available,
            "resource_shortfalls": shortfalls,
            "tolerance": result["tolerance"],
            "reservation_performed": False,
        }

    def process(self, payload, context):
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dictionary")

        if set(payload) != {"service_request", "capacity_snapshot"}:
            raise ValueError(
                "payload must contain exactly service_request "
                "and capacity_snapshot"
            )

        request = payload["service_request"]

        if not isinstance(request, dict):
            raise ValueError("service_request must be a dictionary")

        if request.get("request_id") != context.request_id:
            raise ValueError(
                "service_request request_id does not match context"
            )

        return self.assess(request, payload["capacity_snapshot"])
