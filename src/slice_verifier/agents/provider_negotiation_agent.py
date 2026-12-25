"""LLM-generated counter-offers with deterministic policy validation."""

import json
from slice_verifier.agents.counter_offer_validator import CounterOfferValidator


class ProviderNegotiationAgent:

    def __init__(self, decision_service, validator=None):
        if not callable(getattr(decision_service, "propose", None)):
            raise TypeError("decision_service must expose propose().")
        self.decision_service = decision_service

        self.validator = validator or CounterOfferValidator()
    def propose(self, service_request, sla_policy, resource_assessment):
        prompt = (
            "Prepare a counter-offer for the supplied service request. "
            "Return a JSON decision, reason, and complete counter_offer object. "
            "The counter_offer must include bandwidth_mbps, compute_vcpu, "
            "memory_gb, latency_requirement_ms, reliability_requirement, "
            "and isolation_level. Do not claim resource reservation."
        )

        result = self.decision_service.propose(
            task="negotiation",
            prompt=prompt,
            metadata={
                "service_request": service_request,
                "sla_policy": sla_policy,
                "resource_assessment": resource_assessment,
            },
        )

        proposal = result.get("proposal") or {}
        decision = result.get("decision", proposal.get("decision"))
        reason = result.get("reason", proposal.get("reason", ""))

        output = {
            "decision": decision,
            "reason": reason,
            "provider": result.get("provider"),
            "model": result.get("model"),
            "usage": result.get("usage"),
            "llm_driven": True,
            "policy_validation_required": False,
            "counter_offer_validation_passed": False,
            "resource_reservation_performed": False,
            "evidence": result.get("evidence", {}),
        }

        if decision != "counter_offer":
            output["counter_offer"] = None
            output["counter_offer_validation"] = {
                "valid": False,
                "errors": ["Provider did not return a counter_offer decision."],
            }
            output["evidence"].update({
                "service_request": service_request,
                "sla_policy": sla_policy,
                "resource_assessment": resource_assessment,
            })
            return output

        counter_offer = proposal.get("counter_offer")
        if not isinstance(counter_offer, dict):
            output["decision"] = "reject"
            output["counter_offer"] = None
            output["counter_offer_validation"] = {
                "valid": False,
                "errors": ["Missing or malformed counter_offer object."],
            }
            output["reason"] = "Counter-offer rejected: structured offer missing."
            output["evidence"].update({
                "service_request": service_request,
                "sla_policy": sla_policy,
                "resource_assessment": resource_assessment,
            })
            return output

        output["counter_offer"] = counter_offer

        try:
            validation = self.validator.validate(
                service_request,
                sla_policy,
                counter_offer,
            )
        except (ValueError, TypeError, KeyError) as exc:
            validation = {
                "valid": False,
                "errors": [
                    "Validation could not be completed: {}".format(exc)
                ],
            }
            output["counter_offer_validation"] = validation
            output["counter_offer_validation_passed"] = False
            output["policy_validation_required"] = True
            output["validation_status"] = "insufficient_context"
            output["evidence"].update({
                "service_request": service_request,
                "sla_policy": sla_policy,
                "resource_assessment": resource_assessment,
            })
            return output

        valid = (
            validation.get("valid", False)
            if isinstance(validation, dict)
            else bool(validation)
        )

        output["counter_offer_validation"] = validation
        output["counter_offer_validation_passed"] = bool(valid)
        output["validation_status"] = "passed" if valid else "failed"

        if not valid:
            output["decision"] = "reject"
            output["reason"] = (
                "Counter-offer rejected by deterministic SLA policy validation."
            )

        return output
