import unittest

from slice_verifier.agents.provider_admission_agent import (
    ProviderAdmissionAgent,
)
from slice_verifier.llm.mock_provider import MockLLMProvider
from slice_verifier.llm.provider_decision_service import (
    ProviderDecisionService,
)


class TestProviderAdmissionAgent(unittest.TestCase):

    def setUp(self):
        service = ProviderDecisionService(MockLLMProvider())
        self.agent = ProviderAdmissionAgent(service)

        self.request = {
            "request_id": "REQ-001",
            "service_type": "eMBB",
            "bandwidth_mbps": 100,
        }
        self.analyst = {"service_type": "eMBB"}
        self.resources = {"feasible": True}
        self.policy = {"service_type": "eMBB"}

    def test_generates_llm_admission_proposal(self):
        result = self.agent.propose(
            self.request, self.analyst, self.resources, self.policy
        )
        self.assertEqual(result["decision"], "admit")
        self.assertTrue(result["llm_driven"])

    def test_verification_is_required(self):
        result = self.agent.propose(
            self.request, self.analyst, self.resources, self.policy
        )
        self.assertTrue(result["verification_required"])

    def test_does_not_reserve_resources(self):
        result = self.agent.propose(
            self.request, self.analyst, self.resources, self.policy
        )
        self.assertFalse(result["resource_reservation_performed"])

    def test_provider_metadata_is_preserved(self):
        result = self.agent.propose(
            self.request, self.analyst, self.resources, self.policy
        )
        self.assertEqual(result["provider"], "mock")
        self.assertTrue(result["model"])

    def test_evidence_is_preserved(self):
        result = self.agent.propose(
            self.request, self.analyst, self.resources, self.policy
        )
        self.assertEqual(result["evidence"]["service_request"], self.request)
        self.assertEqual(result["evidence"]["resource_assessment"], self.resources)


if __name__ == "__main__":
    unittest.main()


class TestProviderAdmissionFeasibilityGate(unittest.TestCase):

    def setUp(self):
        service = ProviderDecisionService(MockLLMProvider())
        self.agent = ProviderAdmissionAgent(service)

    def test_infeasible_request_receives_rejection(self):
        result = self.agent.propose(
            {"request_id": "REQ-002"},
            {"service_type": "eMBB"},
            {"feasible": False},
            {"service_type": "eMBB"},
        )
        self.assertEqual(result["decision"], "reject")

    def test_feasible_request_can_receive_admission_proposal(self):
        result = self.agent.propose(
            {"request_id": "REQ-003"},
            {"service_type": "eMBB"},
            {"feasible": True},
            {"service_type": "eMBB"},
        )
        self.assertEqual(result["decision"], "admit")
