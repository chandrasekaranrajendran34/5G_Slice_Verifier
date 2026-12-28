import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from slice_verifier.llm.api_provider import OpenAICompatibleProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class TestOpenAICompatibleProvider(unittest.TestCase):

    def setUp(self):
        self.provider = OpenAICompatibleProvider(
            api_key="test-key",
            model="test-model",
            base_url="https://example.test/v1",
            timeout=30,
        )

    def successful_payload(self):
        return {
            "choices": [
                {
                    "message": {
                        "content": '{"decision": "ADMIT", "reason": "Test"}'
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 25,
                "total_tokens": 125,
            },
        }

    def test_provider_identity(self):
        self.assertEqual(self.provider.provider_name, "openai_compatible")
        self.assertEqual(self.provider.model, "test-model")

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_successful_generation_and_request_configuration(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(self.successful_payload())

        response = self.provider.generate(
            prompt="Test admission request",
            task="admission",
            temperature=0.1,
            max_tokens=256,
        )

        self.assertTrue(response.success)
        self.assertIn("ADMIT", response.content)
        self.assertEqual(response.provider, "openai_compatible")
        self.assertEqual(response.model, "test-model")
        self.assertEqual(response.usage["prompt_tokens"], 100)
        self.assertEqual(response.usage["completion_tokens"], 25)

        mock_urlopen.assert_called_once()
        request = mock_urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://example.test/v1/chat/completions",
        )
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 30)

        usage = self.provider.get_usage()
        self.assertEqual(usage["llm_calls"], 1)
        self.assertEqual(usage["prompt_tokens"], 100)
        self.assertEqual(usage["completion_tokens"], 25)
        self.assertEqual(usage["total_tokens"], 125)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_usage_reset(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(self.successful_payload())

        self.provider.generate("Test prompt")
        self.provider.reset_usage()

        usage = self.provider.get_usage()
        self.assertEqual(usage["llm_calls"], 0)
        self.assertEqual(usage["prompt_tokens"], 0)
        self.assertEqual(usage["completion_tokens"], 0)
        self.assertEqual(usage["total_tokens"], 0)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_http_error_is_reported_safely(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://example.test/v1/chat/completions",
            code=429,
            msg="Rate limited",
            hdrs={},
            fp=io.BytesIO(b"Sensitive server response"),
        )

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertIn("429", response.error)
        self.assertNotIn("Sensitive server response", response.error)
        self.assertNotIn("test-key", response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_connection_error(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError("Connection refused")

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_timeout_error(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("Request timed out")

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_invalid_json_response(self, mock_urlopen):
        class InvalidJSONResponse(FakeResponse):
            def read(self):
                return b"not-valid-json"

        mock_urlopen.return_value = InvalidJSONResponse(None)

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            self.provider.generate("")

    def test_invalid_max_tokens_is_rejected(self):
        with self.assertRaises(ValueError):
            self.provider.generate("Test prompt", max_tokens=0)


    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_malformed_response_structure(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse({
            "choices": [None],
            "usage": {},
        })

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)

    @patch("slice_verifier.llm.api_provider.urllib.request.urlopen")
    def test_empty_choices_returns_failure(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse({
            "choices": [],
            "usage": {},
        })

        response = self.provider.generate("Test prompt")

        self.assertFalse(response.success)
        self.assertTrue(response.error)
        self.assertEqual(self.provider.get_usage()["llm_calls"], 1)


if __name__ == "__main__":
    unittest.main()
