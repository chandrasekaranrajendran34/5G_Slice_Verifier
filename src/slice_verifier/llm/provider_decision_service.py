"""Provider-driven decision proposals for the A5 agent workflow."""

import json
from threading import Lock


class ProviderDecisionError(RuntimeError):
    """Raised when an LLM provider cannot produce a valid proposal."""


class ProviderDecisionService:

    VALID_TASKS = {
        "admission": {"admit", "reject"},
        "rejection": {"reject"},
        "negotiation": {"counter_offer"},
    }

    def __init__(self, provider, temperature=0.1, max_tokens=1024):
        if not callable(getattr(provider, "generate", None)):
            raise TypeError("Provider must expose generate().")

        self.provider = provider
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._usage = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "llm_calls": 0,
        }
        self._lock = Lock()

    def propose(self, task, prompt, metadata=None):
        if task not in self.VALID_TASKS:
            raise ValueError("Unsupported provider task: {}".format(task))

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt must be a non-empty string.")

        response = self.provider.generate(
            prompt=prompt,
            task=task,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            metadata=metadata,
        )

        if not getattr(response, "success", False):
            raise ProviderDecisionError(
                getattr(response, "error", None) or
                "Provider returned an unsuccessful response."
            )

        content = getattr(response, "content", None)

        try:
            parsed = json.loads(content)
        except (TypeError, ValueError) as exc:
            raise ProviderDecisionError(
                "Provider returned invalid JSON."
            ) from exc

        if not isinstance(parsed, dict):
            raise ProviderDecisionError(
                "Provider response must be a JSON object."
            )

        decision = parsed.get("decision")
        if decision not in self.VALID_TASKS[task]:
            raise ProviderDecisionError(
                "Invalid decision for task {}.".format(task)
            )

        reason = parsed.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ProviderDecisionError(
                "Provider response requires a non-empty reason."
            )

        usage = getattr(response, "usage", None) or {}
        if not isinstance(usage, dict):
            usage = {}

        with self._lock:
            for key in (
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
            ):
                value = usage.get(key, 0)
                if isinstance(value, int) and not isinstance(value, bool):
                    if value >= 0:
                        self._usage[key] += value

            self._usage["llm_calls"] += 1

        return {
            "decision": decision,
            "reason": reason.strip(),
            "proposal": dict(parsed),
            "provider": getattr(response, "provider", None),
            "model": getattr(response, "model", None),
            "usage": dict(usage),
            "metadata": getattr(response, "metadata", None) or {},
            "llm_driven": True,
        }

    def get_usage(self):
        with self._lock:
            return dict(self._usage)
