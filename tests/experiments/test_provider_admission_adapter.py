import unittest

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


class TestProviderAdmissionAdapter(unittest.TestCase):

    def setUp(self):
        service = ProviderDecisionService(MockLLMProvider())
        agent = ProviderAdmissionAgent(service)
        self.adapter = ProviderAdmissionAdapter(agent)

    def test_decide_interface(self):
        result = self.adapter.decide(
            {"request_id": "REQ-001"},
            {"service_type": "eMBB"},
            {"feasible": True},
            {"service_type": "eMBB"},
            "DEC-001",
            100.0,
        )
        self.assertEqual(result["decision"], "admit")
        self.assertTrue(result["llm_driven"])

    def test_decision_id_preserved(self):
        result = self.adapter.decide(
            {}, {}, {}, {}, "DEC-002", 100.0
        )
        self.assertEqual(result["decision_id"], "DEC-002")

    def test_verification_required(self):
        result = self.adapter.decide(
            {}, {}, {}, {}, "DEC-003", 100.0
        )
        self.assertTrue(result["verification_required"])

    def test_no_resource_reservation(self):
        result = self.adapter.decide(
            {}, {}, {}, {}, "DEC-004", 100.0
        )
        self.assertFalse(result["resource_reservation_performed"])


if __name__ == "__main__":
    unittest.main()
