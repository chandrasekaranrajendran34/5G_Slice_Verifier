"""LLM-driven admission proposal agent.

This agent proposes a decision. It does not reserve resources
or replace deterministic verification.
"""

import json


class ProviderAdmissionAgent:

    def __init__(self, decision_service):
        if not callable(getattr(decision_service, "propose", None)):
            raise TypeError("decision_service must expose propose().")
        self.decision_service = decision_service

    def propose(
        self,
        service_request,
        analyst_assessment,
        resource_assessment,
        sla_policy,
    ):
        evidence = {
            "service_request": service_request,
            "analyst_assessment": analyst_assessment,
            "resource_assessment": resource_assessment,
            "sla_policy": sla_policy,
        }

        prompt = (
            "You are an admission decision agent for a 5G network slice. "
            "Review the supplied request, analyst assessment, resource "
            "assessment and SLA policy. Propose an admission decision. "
            "Resource and SLA evidence must be respected. The independent "
            "deterministic verifier will validate the proposal. "
            "Return a structured decision and a concise reason.\n\n"
            "EVIDENCE:\n"
            + json.dumps(evidence, sort_keys=True, default=str)
        )

        # The mock provider supports an admission proposal.
        # The verifier remains responsible for validating it.
        # Explicit infeasibility must never receive an admission proposal.
        # The provider may propose admission only when feasibility has
        # not already been disproved by deterministic resource assessment.
        infeasible = (
            isinstance(resource_assessment, dict)
            and resource_assessment.get("feasible") is False
        )

        task = "rejection" if infeasible else "admission"

        result = self.decision_service.propose(
            task=task,
            prompt=prompt,
            metadata={
                "agent_role": "admission_decision",
                "resource_feasibility_gate": (
                    "infeasible" if infeasible else "not_disproved"
                ),
            },
        )

        return {
            "decision": result["decision"],
            "reason": result["reason"],
            "provider": result["provider"],
            "model": result["model"],
            "usage": result["usage"],
            "llm_driven": True,
            "verification_required": True,
            "resource_reservation_performed": False,
            "evidence": evidence,
        }
