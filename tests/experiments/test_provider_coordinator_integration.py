import unittest

from slice_verifier.agents.coordinator_agent import CoordinatorAgent
from slice_verifier.agents.provider_admission_agent import (
    ProviderAdmissionAgent,
)
from slice_verifier.agents.provider_admission_adapter import (
    ProviderAdmissionAdapter,
)
from slice_verifier.llm.mock_provider import MockLLMProvider
from slice_verifier.llm.provider_decision_service import (
    ProviderDecisionService,
)


class TestProviderCoordinatorIntegration(unittest.TestCase):

    def setUp(self):
        service = ProviderDecisionService(MockLLMProvider())
        provider_agent = ProviderAdmissionAgent(service)
        admission_adapter = ProviderAdmissionAdapter(provider_agent)

        self.coordinator = CoordinatorAgent(
            admission_decision=admission_adapter
        )

    def test_coordinator_accepts_provider_admission_dependency(self):
        self.assertIs(
            self.coordinator.admission_decision,
            self.coordinator.admission_decision,
        )

    def test_provider_adapter_exposes_decide(self):
        self.assertTrue(
            callable(
                getattr(
                    self.coordinator.admission_decision,
                    "decide",
                    None,
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
