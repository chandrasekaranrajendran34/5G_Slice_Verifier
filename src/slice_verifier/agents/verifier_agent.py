"""Independent deterministic Verifier Agent."""

import copy
import math

from slice_verifier.agents.agent_base import BaseAgent
from slice_verifier.verification.deterministic_verifier import (
    verify_admission,
)
from slice_verifier.verification.audit_result import (
    build_verification_audit,
)


class VerifierAgent(BaseAgent):
    role = "verifier"
    accepted_message_types = frozenset({"verification_request"})
    response_message_type = "verification_result"

    REQUIRED_FIELDS = frozenset({
        "verification_id",
        "service_request",
        "allocation",
        "capacity_snapshot",
        "sla_policy",
    })

    def __init__(self, tolerance=1e-9):
        super().__init__()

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

    def process(self, payload, context):
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dictionary")

        if set(payload) != self.REQUIRED_FIELDS:
            missing = sorted(self.REQUIRED_FIELDS - set(payload))
            extra = sorted(set(payload) - self.REQUIRED_FIELDS)
            raise ValueError(
                "Invalid verification payload: missing={}, extra={}".format(
                    missing, extra
                )
            )

        data = copy.deepcopy(payload)

        for field in (
            "service_request",
            "allocation",
            "capacity_snapshot",
            "sla_policy",
        ):
            if not isinstance(data[field], dict):
                raise TypeError("{} must be a dictionary".format(field))

        verification_id = data["verification_id"]
        if (
            not isinstance(verification_id, str)
            or not verification_id.strip()
        ):
            raise ValueError(
                "verification_id must be a non-empty string"
            )

        request_id = data["service_request"].get("request_id")
        if request_id != context.request_id:
            raise ValueError(
                "Service request ID does not match agent context"
            )

        result = verify_admission(
            data["service_request"],
            data["allocation"],
            data["capacity_snapshot"],
            data["sla_policy"],
            tolerance=self.tolerance,
        )

        audit = build_verification_audit(
            verification_id=verification_id,
            timestamp_s=context.timestamp_s,
            service_request=data["service_request"],
            sla_policy=data["sla_policy"],
            verification_result=result,
        )

        passed = result["verification_passed"]

        return {
            "verification_id": verification_id,
            "request_id": request_id,
            "verification_passed": passed,
            "final_decision": "admit" if passed else "reject",
            "verification_result": result,
            "audit_record": audit,
            "performance_evidence_status": (
                result["performance_evidence_status"]
            ),
            "resource_reservation_performed": False,
        }
