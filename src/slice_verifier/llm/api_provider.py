"""OpenAI-compatible API provider. No network call during construction."""

import json
import os
import urllib.error
import urllib.request

from .provider_interface import LLMProvider, LLMResponse
from .token_tracker import TokenTracker


class OpenAICompatibleProvider(LLMProvider):
    provider_name = "openai_compatible"

    def __init__(
        self,
        api_key=None,
        model=None,
        base_url=None,
        timeout=60,
    ):
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        self.model = model or os.getenv("LLM_MODEL")
        self.base_url = (
            base_url or os.getenv(
                "LLM_BASE_URL",
                "https://api.openai.com/v1"
            )
        ).rstrip("/")
        self.timeout = timeout
        self.tracker = TokenTracker()

        if not self.api_key:
            raise ValueError("LLM_API_KEY is not configured")
        if not self.model:
            raise ValueError("LLM_MODEL is not configured")
        if not self.base_url.startswith("https://"):
            raise ValueError("API endpoint must use HTTPS")
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be positive")

    def generate(
        self,
        prompt,
        task="general",
        temperature=0.1,
        max_tokens=1024,
        metadata=None,
    ):
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if not isinstance(max_tokens, int) or max_tokens <= 0:
            raise ValueError("max_tokens must be positive")

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "Perform the following task: {}".format(task),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout
            ) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

            choices = result.get("choices", [])
            if not choices:
                raise ValueError("API returned no completion choices")

            content = choices[0].get("message", {}).get("content")
            if not isinstance(content, str):
                raise ValueError("API returned invalid message content")

            usage = result.get("usage", {})
            prompt_tokens = int(usage.get("prompt_tokens", 0))
            completion_tokens = int(
                usage.get("completion_tokens", 0)
            )

            self.tracker.record(
                prompt_tokens,
                completion_tokens,
            )

            return LLMResponse(
                content=content,
                provider="openai_compatible",
                model=result.get("model", self.model),
                usage={
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                metadata={
                    "execution_mode": "api",
                    "task": task,
                    "request_id": result.get("id"),
                },
            )

        except urllib.error.HTTPError as exc:
            self.tracker.record(calls=1)
            return LLMResponse(
                content="",
                provider="openai_compatible",
                model=self.model,
                success=False,
                error="API HTTP error: {}".format(exc.code),
            )

        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            self.tracker.record(calls=1)
            return LLMResponse(
                content="",
                provider="openai_compatible",
                model=self.model,
                success=False,
                error="API connection failure: {}".format(
                    type(exc).__name__
                ),
            )

        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            self.tracker.record(calls=1)
            return LLMResponse(
                content="",
                provider="openai_compatible",
                model=self.model,
                success=False,
                error="Invalid API response: {}".format(
                    type(exc).__name__
                ),
            )

    def get_usage(self):
        return self.tracker.snapshot()

    def reset_usage(self):
        self.tracker.reset()
