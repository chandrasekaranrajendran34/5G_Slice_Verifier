"""
Negotiation Agent.

Delegates all counter-offer validation and tenant-response processing
to the existing deterministic tenant_response_workflow.
"""

import copy
import math

from slice_verifier.agents.agent_base import BaseAgent
from slice_verifier.negotiation.tenant_response_workflow import (
    process_counter_offer,
)


class NegotiationAgent(BaseAgent):
    role = "negotiation"
    accepted_message_types = frozenset({"counter_offer_proposal"})
    response_message_type = "verification_result"

    REQUIRED_FIELDS = frozenset({
        "service_request",
        "counter_offer",
        "current_capacity",
        "sla_policy",
        "tenant_response",
        "negotiation_id",
        "decision_id",
        "attempt_number",
        "event_timestamp_s",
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
                "Invalid negotiation payload; missing={}, extra={}".format(
                    missing, extra
                )
            )

        data = copy.deepcopy(payload)

        for field in (
            "service_request",
            "counter_offer",
            "current_capacity",
            "sla_policy",
        ):
            if not isinstance(data[field], dict):
                raise TypeError("{} must be a dictionary".format(field))

        request_id = data["service_request"].get("request_id")

        if request_id != context.request_id:
            raise ValueError(
                "Service request ID does not match agent context"
            )

        for field in ("negotiation_id", "decision_id"):
            value = data[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "{} must be a non-empty string".format(field)
                )

        attempt = data["attempt_number"]
        if (
            isinstance(attempt, bool)
            or not isinstance(attempt, int)
            or attempt < 1
        ):
            raise ValueError(
                "attempt_number must be a positive integer"
            )

        if data["tenant_response"] not in {
            "pending", "accepted", "rejected"
        }:
            raise ValueError(
                "tenant_response must be pending, accepted or rejected"
            )

        timestamp = data["event_timestamp_s"]
        if (
            isinstance(timestamp, bool)
            or not isinstance(timestamp, (int, float))
            or not math.isfinite(float(timestamp))
            or timestamp < 0
        ):
            raise ValueError(
                "event_timestamp_s must be finite and non-negative"
            )

        result = process_counter_offer(
            service_request=data["service_request"],
            counter_offer=data["counter_offer"],
            current_capacity=data["current_capacity"],
            sla_policy=data["sla_policy"],
            tenant_response=data["tenant_response"],
            negotiation_id=data["negotiation_id"],
            decision_id=data["decision_id"],
            attempt_number=data["attempt_number"],
            event_timestamp_s=float(timestamp),
            tolerance=self.tolerance,
        )

        if not isinstance(result, dict):
            raise TypeError(
                "tenant response workflow must return a dictionary"
            )

        required_result_fields = {
            "outcome",
            "negotiation_record",
            "counter_offer_validation",
            "final_verification_result",
            "resource_reservation_performed",
        }

        if not required_result_fields.issubset(result):
            raise ValueError(
                "Tenant response workflow returned an incomplete result"
            )

        if result["resource_reservation_performed"] is not False:
            raise ValueError(
                "Negotiation Agent must not reserve resources"
            )

        return result
