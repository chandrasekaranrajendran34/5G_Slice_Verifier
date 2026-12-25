import unittest

from slice_verifier.agents.provider_analyst_agent import (
    ProviderAnalystAgent,
)
from slice_verifier.llm.mock_provider import MockLLMProvider


class TestProviderAnalystAgent(unittest.TestCase):

    def setUp(self):
        self.agent = ProviderAnalystAgent(MockLLMProvider())

    def test_returns_analysis(self):
        result = self.agent.analyse(
            {"request_id": "REQ-101", "service_type": "eMBB"},
            {"service_type": "eMBB"},
        )
        self.assertTrue(result["intent_summary"])

    def test_preserves_service_type(self):
        result = self.agent.analyse(
            {"request_id": "REQ-102", "service_type": "URLLC"},
            {"service_type": "URLLC"},
        )
        self.assertEqual(result["service_type"], "URLLC")

    def test_preserves_sla_policy(self):
        policy = {"service_type": "eMBB", "minimum_reliability": 0.99}
        result = self.agent.analyse(
            {"request_id": "REQ-103", "service_type": "eMBB"},
            policy,
        )
        self.assertEqual(result["sla_requirements"], policy)

    def test_provider_metadata(self):
        result = self.agent.analyse(
            {"request_id": "REQ-104", "service_type": "eMBB"},
            {"service_type": "eMBB"},
        )
        self.assertEqual(result["provider"], "mock")
        self.assertTrue(result["model"])

    def test_mock_limitation_is_reported(self):
        result = self.agent.analyse(
            {"request_id": "REQ-105", "service_type": "eMBB"},
            {"service_type": "eMBB"},
        )
        self.assertTrue(result["mock_schema_limited"])


if __name__ == "__main__":
    unittest.main()
