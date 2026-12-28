"""E1-only construction of the real provider-backed A5 agent hierarchy.

Provider construction is deferred until the A5 arm is instantiated.
This module must not be imported by E2-E5 execution paths.
"""

from slice_verifier.agents.coordinator_agent import CoordinatorAgent
from slice_verifier.agents.provider_analyst_agent import ProviderAnalystAgent
from slice_verifier.agents.provider_admission_agent import ProviderAdmissionAgent
from slice_verifier.agents.provider_admission_adapter import ProviderAdmissionAdapter
from slice_verifier.agents.provider_negotiation_agent import ProviderNegotiationAgent
from slice_verifier.agents.provider_negotiation_adapter import ProviderNegotiationAdapter
from slice_verifier.agents.resource_assessor_agent import ResourceAssessorAgent
from slice_verifier.agents.verifier_agent import VerifierAgent
from slice_verifier.experiments.a5_agentic_method import A5AgenticMethod
from slice_verifier.llm.api_provider import OpenAICompatibleProvider
from slice_verifier.llm.provider_decision_service import ProviderDecisionService


def build_e1_provider_backed_a5(
    temperature=0.1,
    max_tokens=1024,
    timeout_seconds=60,
):
    """Build A5 using one shared, real API provider instance.

    No request is sent here. Network access occurs only when an agent
    invokes provider.generate() during an explicitly started run.
    """
    provider = OpenAICompatibleProvider(timeout=timeout_seconds)

    decision_service = ProviderDecisionService(
        provider=provider,
        temperature=temperature,
        max_tokens=max_tokens,
    )

    coordinator = CoordinatorAgent(
        analyst=ProviderAnalystAgent(provider),
        resource_assessor=ResourceAssessorAgent(),
        admission_decision=ProviderAdmissionAdapter(
            ProviderAdmissionAgent(decision_service)
        ),
        negotiation=ProviderNegotiationAdapter(
            ProviderNegotiationAgent(decision_service)
        ),
        verifier=VerifierAgent(),
    )

    return A5AgenticMethod(
        coordinator=coordinator,
        provider=provider,
    )
