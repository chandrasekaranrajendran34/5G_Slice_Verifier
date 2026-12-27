"""Adapter connecting provider-driven admission to Coordinator."""

from slice_verifier.agents.provider_admission_agent import (
    ProviderAdmissionAgent,
)


class ProviderAdmissionAdapter:

    def __init__(self, provider_agent):
        if not isinstance(provider_agent, ProviderAdmissionAgent):
            raise TypeError("Expected ProviderAdmissionAgent.")
        self.provider_agent = provider_agent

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
        proposal = self.provider_agent.propose(
            service_request=service_request,
            analyst_assessment=analyst_assessment,
            resource_assessment=resource_assessment,
            sla_policy=sla_policy,
        )

        # Preserve the Coordinator's expected decision-agent interface.
        # A proposal is not independently verified by this adapter.
        return {
            "decision": proposal["decision"],
            "reason": proposal["reason"],
            "counter_offer": proposal.get("counter_offer"),
            "decision_id": decision_id,
            "timestamp_s": timestamp_s,
            "decision_latency_ms": decision_latency_ms,
            "llm_driven": True,
            "provider": proposal["provider"],
            "model": proposal["model"],
            "usage": proposal["usage"],
            "verification_required": True,
            "resource_reservation_performed": False,
        }
