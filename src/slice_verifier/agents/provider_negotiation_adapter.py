from slice_verifier.agents.counter_offer_validator import CounterOfferValidator

"""Adapter connecting provider negotiation to the Coordinator interface."""

class ProviderNegotiationAdapter:
    def __init__(self, provider_agent, validator=None):
        self.provider_agent = provider_agent
        self.validator = (
            validator
            or getattr(provider_agent, "validator", None)
            or CounterOfferValidator()
        )

    def process(self, payload, context):
        required = (
            "service_request",
            "counter_offer",
            "current_capacity",
            "sla_policy",
            "tenant_response",
            "negotiation_id",
            "decision_id",
            "attempt_number",
            "event_timestamp_s",
        )

        missing = [key for key in required if key not in payload]
        if missing:
            return {
                "decision": "reject",
                "reason": "Negotiation payload incomplete.",
                "validation_passed": False,
                "errors": ["Missing fields: {}".format(", ".join(missing))],
                "resource_reservation_performed": False,
            }

        tenant_response = payload["tenant_response"]

        if tenant_response == "accepted":
            counter_offer = payload["counter_offer"]

            if not isinstance(counter_offer, dict):
                return {
                    "decision": "reject",
                    "reason": "Accepted counter-offer is malformed.",
                    "validation_passed": False,
                    "resource_reservation_performed": False,
                }

            try:
                validation = self.validator.validate(
                    payload["service_request"],
                    payload["sla_policy"],
                    counter_offer,
                )
            except (ValueError, TypeError, KeyError) as exc:
                validation = {
                    "valid": False,
                    "errors": ["Validation failed: {}".format(exc)],
                }

            valid = (
                validation.get("valid", False)
                if isinstance(validation, dict)
                else bool(validation)
            )

            return {
                "decision": "accepted" if valid else "reject",
                "reason": (
                    "Tenant-accepted counter-offer passed deterministic "
                    "SLA validation."
                    if valid else
                    "Tenant-accepted counter-offer failed deterministic "
                    "SLA validation."
                ),
                "counter_offer": counter_offer,
                "validation_passed": bool(valid),
                "validation": validation,
                "evidence": {
                    "service_request": payload["service_request"],
                    "sla_policy": payload["sla_policy"],
                    "current_capacity": payload["current_capacity"],
                    "counter_offer": counter_offer,
                    "negotiation_id": payload["negotiation_id"],
                    "decision_id": payload["decision_id"],
                },
                "resource_reservation_performed": False,
            }

        if tenant_response != "pending":
            return {
                "decision": "reject",
                "reason": "Tenant declined or supplied an unsupported response.",
                "validation_passed": False,
                "resource_reservation_performed": False,
            }

        result = self.provider_agent.propose(
            service_request=payload["service_request"],
            sla_policy=payload["sla_policy"],
            resource_assessment={
                "capacity_snapshot": payload["current_capacity"],
                "counter_offer": payload["counter_offer"],
            },
        )

        return {
            "decision": result.get("decision", "reject"),
            "reason": result.get("reason", ""),
            "counter_offer": result.get("counter_offer"),
            "validation_passed": result.get(
                "counter_offer_validation_passed", False
            ),
            "validation": result.get("counter_offer_validation"),
            "provider": result.get("provider"),
            "model": result.get("model"),
            "usage": result.get("usage"),
            "evidence": {
                **(result.get("evidence") or {}),
                "service_request": payload["service_request"],
                "sla_policy": payload["sla_policy"],
                "current_capacity": payload["current_capacity"],
                "resource_assessment": {
                    "capacity_snapshot": payload["current_capacity"],
                    "counter_offer": payload["counter_offer"],
                },
                "negotiation_id": payload["negotiation_id"],
                "decision_id": payload["decision_id"],
                "attempt_number": payload["attempt_number"],
            },
            "resource_reservation_performed": False,
        }
