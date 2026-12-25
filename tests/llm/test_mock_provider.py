import unittest

from slice_verifier.llm import (
    MockLLMProvider,
    parse_json_response,
    require_fields,
)


class TestMockLLMProvider(unittest.TestCase):

    def setUp(self):
        self.provider = MockLLMProvider()

    def test_admission_response(self):
        response = self.provider.generate("Test", task="admission")
        self.assertTrue(response.success)
        self.assertEqual(
            parse_json_response(response.content)["decision"],
            "admit"
        )

    def test_rejection_response(self):
        response = self.provider.generate("Test", task="rejection")
        self.assertEqual(
            parse_json_response(response.content)["decision"],
            "reject"
        )

    def test_negotiation_response(self):
        response = self.provider.generate("Test", task="negotiation")
        self.assertEqual(
            parse_json_response(response.content)["decision"],
            "counter_offer"
        )

    def test_explanation_response(self):
        response = self.provider.generate("Test", task="explanation")
        self.assertIn(
            "explanation",
            parse_json_response(response.content)
        )

    def test_deterministic_response(self):
        first = self.provider.generate("Same prompt", task="admission")
        second = self.provider.generate("Same prompt", task="admission")
        self.assertEqual(first.content, second.content)

    def test_usage_tracking(self):
        self.provider.generate("Test", task="admission")
        usage = self.provider.get_usage()
        self.assertEqual(usage["llm_calls"], 1)
        self.assertGreater(usage["total_tokens"], 0)

    def test_usage_reset(self):
        self.provider.generate("Test")
        self.provider.reset_usage()
        self.assertEqual(self.provider.get_usage()["llm_calls"], 0)

    def test_configured_failure(self):
        provider = MockLLMProvider(failure_tasks=["admission"])
        response = provider.generate("Test", task="admission")
        self.assertFalse(response.success)
        self.assertIsNotNone(response.error)

    def test_empty_prompt_rejected(self):
        with self.assertRaises(ValueError):
            self.provider.generate("")

    def test_invalid_json_rejected(self):
        with self.assertRaises(ValueError):
            parse_json_response("not-json")

    def test_required_fields(self):
        result = require_fields(
            {"decision": "admit", "reason": "test"},
            ["decision", "reason"]
        )
        self.assertEqual(result["decision"], "admit")

    def test_missing_fields_rejected(self):
        with self.assertRaises(ValueError):
            require_fields({"decision": "admit"}, ["decision", "reason"])


if __name__ == "__main__":
    unittest.main()
