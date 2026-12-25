import unittest

from slice_verifier.llm.mock_provider import MockLLMProvider
from slice_verifier.llm.provider_decision_service import (
    ProviderDecisionError,
    ProviderDecisionService,
)


class TestProviderDecisionService(unittest.TestCase):

    def setUp(self):
        self.provider = MockLLMProvider()
        self.service = ProviderDecisionService(self.provider)

    def test_admission_proposal(self):
        result = self.service.propose(
            "admission", "Evaluate synthetic request."
        )
        self.assertEqual(result["decision"], "admit")
        self.assertTrue(result["llm_driven"])

    def test_rejection_proposal(self):
        result = self.service.propose(
            "rejection", "Evaluate infeasible request."
        )
        self.assertEqual(result["decision"], "reject")

    def test_negotiation_proposal(self):
        result = self.service.propose(
            "negotiation", "Prepare a counter-offer."
        )
        self.assertEqual(result["decision"], "counter_offer")

    def test_provider_metadata_preserved(self):
        result = self.service.propose(
            "admission", "Evaluate request."
        )
        self.assertEqual(result["provider"], "mock")
        self.assertTrue(result["model"])

    def test_token_usage_recorded(self):
        self.service.propose("admission", "Evaluate request.")
        usage = self.service.get_usage()
        self.assertEqual(usage["llm_calls"], 1)
        self.assertGreater(usage["total_tokens"], 0)

    def test_invalid_task_rejected(self):
        with self.assertRaises(ValueError):
            self.service.propose("unknown", "Test.")

    def test_empty_prompt_rejected(self):
        with self.assertRaises(ValueError):
            self.service.propose("admission", "")

    def test_configured_provider_failure(self):
        provider = MockLLMProvider(failure_tasks={"admission"})
        service = ProviderDecisionService(provider)

        with self.assertRaises(ProviderDecisionError):
            service.propose("admission", "Evaluate request.")

    def test_usage_accumulates(self):
        self.service.propose("admission", "First request.")
        self.service.propose("rejection", "Second request.")
        self.assertEqual(self.service.get_usage()["llm_calls"], 2)



    def test_complete_provider_proposal_is_preserved(self):
        result = self.service.propose(
            "negotiation", "Prepare a counter-offer."
        )
        self.assertIn("decision", result["proposal"])
        self.assertIn("reason", result["proposal"])


if __name__ == "__main__":
    unittest.main()
