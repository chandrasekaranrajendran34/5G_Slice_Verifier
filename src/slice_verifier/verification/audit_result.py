"""
Build and validate structured audit records for admission verification.

This module formats an existing verifier result.
It does not perform admission verification.
"""

import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator


def _schema_path():
    repository_root = Path(__file__).resolve().parents[3]
    return (
        repository_root
        / "data"
        / "schemas"
        / "verification_result.schema.json"
    )


def _load_schema():
    path = _schema_path()

    if not path.is_file():
        raise FileNotFoundError(
            "Verification-result schema not found: {}".format(path)
        )

    with path.open("r", encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    Draft202012Validator.check_schema(schema)
    return schema


def build_verification_audit(
    verification_id,
    timestamp_s,
    service_request,
    sla_policy,
    verification_result,
):
    """Build a schema-validated verification audit record."""

    if not isinstance(verification_id, str) or not verification_id.strip():
        raise ValueError("verification_id must be a non-empty string")

    if (
        isinstance(timestamp_s, bool)
        or not isinstance(timestamp_s, (int, float))
        or not math.isfinite(float(timestamp_s))
        or timestamp_s < 0
    ):
        raise ValueError(
            "timestamp_s must be a finite non-negative number"
        )

    if not isinstance(service_request, dict):
        raise TypeError("service_request must be a dictionary")

    if not isinstance(sla_policy, dict):
        raise TypeError("sla_policy must be a dictionary")

    if not isinstance(verification_result, dict):
        raise TypeError("verification_result must be a dictionary")

    required_fields = (
        "verification_scope",
        "verification_passed",
        "resource_feasibility",
        "sla_policy_compatibility",
        "performance_evidence_status",
        "checks",
        "violated_constraints",
        "verification_reason",
        "tolerance",
    )

    missing_fields = [
        field for field in required_fields
        if field not in verification_result
    ]

    if missing_fields:
        raise ValueError(
            "verification_result is missing fields: {}".format(
                ", ".join(sorted(missing_fields))
            )
        )

    request_id = service_request.get("request_id")
    policy_id = sla_policy.get("policy_id")

    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("service_request.request_id is invalid")

    if not isinstance(policy_id, str) or not policy_id.strip():
        raise ValueError("sla_policy.policy_id is invalid")

    audit_record = {
        "verification_id": verification_id,
        "request_id": request_id,
        "policy_id": policy_id,
        "timestamp_s": float(timestamp_s),
        "verification_scope": verification_result["verification_scope"],
        "verification_passed": verification_result["verification_passed"],
        "resource_feasibility": verification_result["resource_feasibility"],
        "sla_policy_compatibility": verification_result[
            "sla_policy_compatibility"
        ],
        "performance_evidence_status": verification_result[
            "performance_evidence_status"
        ],
        "checks": verification_result["checks"],
        "violated_constraints": verification_result[
            "violated_constraints"
        ],
        "verification_reason": verification_result["verification_reason"],
        "tolerance": verification_result["tolerance"],
    }

    schema = _load_schema()
    validator = Draft202012Validator(schema)

    errors = sorted(
        validator.iter_errors(audit_record),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )

    if errors:
        messages = []

        for error in errors:
            location = "/" + "/".join(
                str(part) for part in error.absolute_path
            )
            messages.append(
                "{}: {}".format(location, error.message)
            )

        raise ValueError(
            "Audit record schema validation failed: "
            + "; ".join(messages)
        )

    return audit_record
