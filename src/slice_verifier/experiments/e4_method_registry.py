"""E4: controlled SLA renegotiation comparison."""

from slice_verifier.experiments.e2_method_registry import (
    _components, _record, _verify
)
from slice_verifier.llm.mock_provider import MockLLMProvider


def _apply_counter_offer(request, offer):
    effective = dict(request)
    for key in (
        "bandwidth_mbps", "compute_vcpu", "memory_gb",
        "latency_requirement_ms", "reliability_requirement",
        "isolation_level",
    ):
        if key in offer:
            effective[key] = offer[key]
    return effective


class E4SlaRenegotiationMethod:
    def __init__(self, arm_id, negotiation_enabled, provider=None):
        if arm_id not in ("D1", "D2"):
            raise ValueError("Unsupported E4 arm")
        self.arm_id = arm_id
        self.negotiation_enabled = bool(negotiation_enabled)
        self.components = _components(provider)

    def __call__(self, item):
        c = self.components
        provider = c["provider"]
        if hasattr(provider, "reset_usage"):
            provider.reset_usage()

        request = item["request"]
        capacity = item["capacity_snapshot"]
        sla = item["sla_policy"]

        analyst = c["analyst"].analyse(request, sla)
        resources = c["resource"].assess(request, capacity)
        proposal = c["admission"].propose(
            request, analyst, resources, sla
        )

        verification = None
        negotiation_evidence = None
        decision = proposal.get("decision")

        if decision == "admit":
            verification = _verify(
                request, capacity, sla, resources,
                self.arm_id, item.get("seed", 0)
            )
            final = (
                "admit" if verification.get("verification_passed") is True
                else "reject"
            )

        elif decision == "counter_offer" or (
            decision == "reject"
            and self.negotiation_enabled
            and sla.get("counter_offer_allowed") is True
        ):
            if not self.negotiation_enabled:
                final = "reject"
                negotiation_evidence = {
                    "status": "disabled",
                    "reason": "Negotiation disabled in D1",
                }
            else:
                tenant_response = item.get("tenant_response", "pending")

                # D2 must invoke the dedicated negotiation agent.
                # The admission proposal is passed as context, not accepted
                # as the final negotiated counter-offer.
                negotiation_input = dict(resources)
                negotiation_input["capacity_snapshot"] = capacity
                negotiation_input["counter_offer"] = proposal.get(
                    "counter_offer"
                )

                negotiation_proposal = c["negotiation_agent"].propose(
                    request, sla, negotiation_input
                )

                offer = (
                    negotiation_proposal.get("counter_offer")
                    if isinstance(negotiation_proposal, dict)
                    else None
                )

                if not isinstance(offer, dict):
                    final = "reject"
                    negotiation_evidence = {"status": "invalid"}
                else:
                    validation = c["negotiation_adapter"].validator.validate(
                        request, sla, offer
                    )

                    if not validation.get("valid", False):
                        final = "reject"
                        negotiation_evidence = {
                            "status": "invalid",
                            "validation": validation,
                            "counter_offer": offer,
                        }

                    elif tenant_response == "pending":
                        final = "counter_offer"
                        negotiation_evidence = {
                            "status": "pending",
                            "validation": validation,
                            "counter_offer": offer,
                        }

                    elif tenant_response == "rejected":
                        final = "reject"
                        negotiation_evidence = {
                            "status": "rejected",
                            "validation": validation,
                            "counter_offer": offer,
                        }

                    elif tenant_response == "accepted":
                        effective = _apply_counter_offer(request, offer)
                        revised = c["resource"].assess(effective, capacity)

                        negotiation_evidence = {
                            "status": "accepted",
                            "validation": validation,
                            "counter_offer": offer,
                            "reassessment": revised,
                        }

                        # ResourceAssessorAgent uses resource_feasible;
                        # retain feasible as a compatibility fallback for tests.
                        revised_feasible = revised.get(
                            "resource_feasible",
                            revised.get("feasible", False)
                        )

                        if revised_feasible is not True:
                            final = "reject"
                        else:
                            verification = _verify(
                                effective, capacity, sla, revised,
                                self.arm_id, item.get("seed", 0)
                            )
                            final = (
                                "admit"
                                if verification.get("verification_passed") is True
                                else "reject"
                            )
                    else:
                        final = "reject"
                        negotiation_evidence = {
                            "status": "invalid_tenant_response"
                        }
        else:
            final = "reject"

        evidence = {
            "negotiation": negotiation_evidence,
            "reconsiderations": 0,
            "coordinator_final_decision": final,
        }

        return _record(
            item, self.arm_id, proposal, final, verification,
            provider, coordinator_result=evidence
        )

    def run_batch(self, items):
        return [self(item) for item in items]


def build_e4_method_registry(provider_factory=None):
    factory = provider_factory or MockLLMProvider
    return {
        "D1": lambda: E4SlaRenegotiationMethod("D1", False, factory()),
        "D2": lambda: E4SlaRenegotiationMethod("D2", True, factory()),
    }
