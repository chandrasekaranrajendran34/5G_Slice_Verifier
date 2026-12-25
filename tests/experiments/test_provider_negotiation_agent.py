import unittest

from slice_verifier.agents.provider_negotiation_agent import (
    ProviderNegotiationAgent,
)
from slice_verifier.llm.mock_provider import MockLLMProvider
from slice_verifier.llm.provider_decision_service import (
    ProviderDecisionService,
)


class TestProviderNegotiationAgent(unittest.TestCase):

    def setUp(self):
        self.agent = ProviderNegotiationAgent(
            ProviderDecisionService(MockLLMProvider())
        )

    def test_generates_counter_offer_proposal(self):
        result = self.agent.propose(
            {"request_id": "REQ-201"},
            {"service_type": "eMBB"},
            {"feasible": False},
        )
        self.assertEqual(result["decision"], "counter_offer")

    def test_policy_validation_required(self):
        result = self.agent.propose({}, {}, {})
        self.assertTrue(result["policy_validation_required"])

    def test_does_not_reserve_resources(self):
        result = self.agent.propose({}, {}, {})
        self.assertFalse(result["resource_reservation_performed"])

    def test_provider_metadata_preserved(self):
        result = self.agent.propose({}, {}, {})
        self.assertEqual(result["provider"], "mock")
        self.assertTrue(result["model"])

    def test_evidence_preserved(self):
        request = {"request_id": "REQ-202"}
        result = self.agent.propose(request, {}, {})
        self.assertEqual(result["evidence"]["service_request"], request)


    def test_structured_counter_offer_passes_validation(self):
        request = {
            "bandwidth_mbps": 100,
            "compute_vcpu": 12,
            "memory_gb": 24,
            "latency_requirement_ms": 20,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }
        policy = {
            "counter_offer_allowed": True,
            "maximum_bandwidth_reduction_percent": 30,
            "minimum_bandwidth_mbps": 50,
            "maximum_compute_vcpu": 16,
            "maximum_memory_gb": 32,
            "maximum_latency_relaxation_percent": 20,
            "minimum_reliability": 0.98,
            "allowed_isolation_levels": ["standard"],
        }

        result = self.agent.propose(request, policy, {"feasible": True})

        self.assertEqual(result["decision"], "counter_offer")
        self.assertTrue(result["counter_offer_validation_passed"])
        self.assertEqual(result["validation_status"], "passed")

    def test_structured_counter_offer_fails_isolation_policy(self):
        request = {
            "bandwidth_mbps": 100,
            "compute_vcpu": 12,
            "memory_gb": 24,
            "latency_requirement_ms": 20,
            "reliability_requirement": 0.99,
            "isolation_level": "standard",
        }
        policy = {
            "counter_offer_allowed": True,
            "maximum_bandwidth_reduction_percent": 30,
            "minimum_bandwidth_mbps": 50,
            "maximum_compute_vcpu": 16,
            "maximum_memory_gb": 32,
            "maximum_latency_relaxation_percent": 20,
            "minimum_reliability": 0.98,
            "allowed_isolation_levels": ["strict"],
        }

        result = self.agent.propose(request, policy, {"feasible": True})

        self.assertEqual(result["decision"], "reject")
        self.assertFalse(result["counter_offer_validation_passed"])
        self.assertEqual(result["validation_status"], "failed")


    def test_missing_counter_offer_fails_closed(self):
        class MissingOfferService:
            def propose(self, task, prompt, metadata=None):
                return {
                    "decision": "counter_offer",
                    "reason": "Incomplete proposal",
                    "proposal": {
                        "decision": "counter_offer",
                        "reason": "Incomplete proposal",
                    },
                    "provider": "test",
                    "model": "test",
                    "usage": {},
                }

        from slice_verifier.agents.provider_negotiation_agent import (
            ProviderNegotiationAgent,
        )

        agent = ProviderNegotiationAgent(MissingOfferService())
        result = agent.propose({}, {}, {})

        self.assertEqual(result["decision"], "reject")
        self.assertFalse(result["counter_offer_validation_passed"])
        self.assertIsNone(result["counter_offer"])

    def test_malformed_counter_offer_fails_closed(self):
        class MalformedOfferService:
            def propose(self, task, prompt, metadata=None):
                return {
                    "decision": "counter_offer",
                    "reason": "Malformed proposal",
                    "proposal": {
                        "decision": "counter_offer",
                        "reason": "Malformed proposal",
                        "counter_offer": "invalid",
                    },
                    "provider": "test",
                    "model": "test",
                    "usage": {},
                }

        from slice_verifier.agents.provider_negotiation_agent import (
            ProviderNegotiationAgent,
        )

        agent = ProviderNegotiationAgent(MalformedOfferService())
        result = agent.propose({}, {}, {})

        self.assertEqual(result["decision"], "reject")
        self.assertFalse(result["counter_offer_validation_passed"])
        self.assertIsNone(result["counter_offer"])


if __name__ == "__main__":
    unittest.main()
