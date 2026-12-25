"""
Tenant response and final verification workflow for SLA counter-offers.

Processes pending, rejected and accepted tenant responses.
Final deterministic verification is performed only after acceptance.
No resource reservation or live network admission is performed.
"""

import copy
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from slice_verifier.negotiation.counter_offer_validator import (
    validate_counter_offer,
)
from slice_verifier.verification.deterministic_verifier import (
    verify_admission,
)


VALID_TENANT_RESPONSES = ("pending", "accepted", "rejected")


def _default_negotiation_schema_path():
    repository_root = Path(__file__).resolve().parents[3]
    return (
        repository_root
        / "data"
        / "schemas"
        / "negotiation.schema.json"
    )


def _load_negotiation_schema(schema_path=None):
    if schema_path is None:
        schema_path = _default_negotiation_schema_path()
    else:
        schema_path = Path(schema_path)

    if not schema_path.is_file():
        raise FileNotFoundError(
            "Negotiation schema not found: {}".format(schema_path)
        )

    with schema_path.open("r", encoding="utf-8") as schema_file:
        schema = json.load(schema_file)

    Draft202012Validator.check_schema(schema)
    return schema


def _validate_negotiation_record(record, schema_path=None):
    schema = _load_negotiation_schema(schema_path)
    validator = Draft202012Validator(schema)

    errors = sorted(
        validator.iter_errors(record),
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
            if location == "/":
                location = "(root)"

            messages.append(
                "{}: {}".format(location, error.message)
            )

        raise ValueError(
            "Negotiation record schema validation failed: "
            + "; ".join(messages)
        )


def process_counter_offer(
    service_request,
    counter_offer,
    current_capacity,
    sla_policy,
    tenant_response,
    negotiation_id,
    decision_id,
    attempt_number,
    event_timestamp_s,
    tolerance=1e-9,
    negotiation_schema_path=None,
):
    """Process a tenant response and, if accepted, verify the offer."""

    if tenant_response not in VALID_TENANT_RESPONSES:
        raise ValueError(
            "tenant_response must be one of: {}".format(
                ", ".join(VALID_TENANT_RESPONSES)
            )
        )

    for field_name, value in (
        ("negotiation_id", negotiation_id),
        ("decision_id", decision_id),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "{} must be a non-empty string".format(field_name)
            )

    if (
        isinstance(attempt_number, bool)
        or not isinstance(attempt_number, int)
        or attempt_number < 1
    ):
        raise ValueError("attempt_number must be a positive integer")

    if (
        isinstance(event_timestamp_s, bool)
        or not isinstance(event_timestamp_s, (int, float))
        or not math.isfinite(float(event_timestamp_s))
        or event_timestamp_s < 0
    ):
        raise ValueError(
            "event_timestamp_s must be a finite non-negative number"
        )

    if (
        isinstance(tolerance, bool)
        or not isinstance(tolerance, (int, float))
        or not math.isfinite(float(tolerance))
        or tolerance < 0
    ):
        raise ValueError(
            "tolerance must be a finite non-negative number"
        )

    offer_validation = validate_counter_offer(
        service_request=service_request,
        counter_offer=counter_offer,
        sla_policy=sla_policy,
        tolerance=tolerance,
    )

    if not offer_validation["counter_offer_permitted"]:
        raise ValueError(
            "Counter-offer is not permitted: {}".format(
                ", ".join(offer_validation["violated_constraints"])
            )
        )

    negotiation_record = {
        "negotiation_id": negotiation_id,
        "request_id": service_request["request_id"],
        "decision_id": decision_id,
        "attempt_number": attempt_number,
        "offered_bandwidth_mbps": float(
            counter_offer["bandwidth_mbps"]
        ),
        "offered_latency_ms": float(
            counter_offer["latency_requirement_ms"]
        ),
        "offered_reliability": float(
            counter_offer["reliability_requirement"]
        ),
        "tenant_response": tenant_response,
        "final_verification_status": (
            "pending"
            if tenant_response == "pending"
            else "not_required"
        ),
        "event_timestamp_s": float(event_timestamp_s),
        "record_origin": "synthetic",
        "negotiation_reason": (
            "Awaiting tenant response."
            if tenant_response == "pending"
            else (
                "Tenant rejected the counter-offer."
                if tenant_response == "rejected"
                else "Tenant accepted the counter-offer."
            )
        ),
        "evaluator_notes": None,
    }

    final_verification_result = None

    if tenant_response == "pending":
        outcome = "pending"

    elif tenant_response == "rejected":
        outcome = "rejected"

    else:
        effective_request = copy.deepcopy(service_request)
        effective_request["bandwidth_mbps"] = float(
            counter_offer["bandwidth_mbps"]
        )
        effective_request["latency_requirement_ms"] = float(
            counter_offer["latency_requirement_ms"]
        )
        effective_request["reliability_requirement"] = float(
            counter_offer["reliability_requirement"]
        )

        proposed_allocation = {
            "bandwidth_mbps": float(
                counter_offer["bandwidth_mbps"]
            ),
            "compute_vcpu": float(
                effective_request["compute_vcpu"]
            ),
            "memory_gb": float(
                effective_request["memory_gb"]
            ),
        }

        final_verification_result = verify_admission(
            service_request=effective_request,
            proposed_allocation=proposed_allocation,
            current_capacity=copy.deepcopy(current_capacity),
            sla_policy=copy.deepcopy(sla_policy),
            tolerance=tolerance,
        )

        if final_verification_result["verification_passed"]:
            outcome = "eligible_for_admission"
            negotiation_record["final_verification_status"] = "passed"
            negotiation_record["negotiation_reason"] = (
                "Tenant accepted the offer and final deterministic "
                "verification passed. No resources have been reserved."
            )
        else:
            outcome = "verification_failed"
            negotiation_record["final_verification_status"] = "failed"
            negotiation_record["negotiation_reason"] = (
                "Tenant accepted the offer, but final deterministic "
                "verification failed."
            )

    _validate_negotiation_record(
        negotiation_record,
        schema_path=negotiation_schema_path,
    )

    return {
        "outcome": outcome,
        "negotiation_record": negotiation_record,
        "counter_offer_validation": offer_validation,
        "final_verification_result": final_verification_result,
        "resource_reservation_performed": False,
    }
