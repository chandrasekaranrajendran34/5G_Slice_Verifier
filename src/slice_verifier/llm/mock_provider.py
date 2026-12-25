"""Deterministic mock LLM provider for local software testing."""

import json

from .provider_interface import LLMProvider, LLMResponse
from .token_tracker import TokenTracker


class MockLLMProvider(LLMProvider):
    def __init__(self, model="deterministic-mock-v1", failure_tasks=None):
        self.model = model
        self.failure_tasks = set(failure_tasks or [])
        self.tracker = TokenTracker()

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
            raise ValueError("max_tokens must be a positive integer")
        if task in self.failure_tasks:
            self.tracker.record(calls=1)
            return LLMResponse(
                content="",
                provider="mock",
                model=self.model,
                success=False,
                error="Configured mock provider failure",
                metadata={"execution_mode": "mock", "task": task},
            )

        responses = {
            "admission": {
                "decision": "admit",
                "reason": "Mock admission proposal; requires deterministic verification."
            },
            "rejection": {
                "decision": "reject",
                "reason": "Mock rejection proposal; requires deterministic verification."
            },
            "negotiation": {
                "decision": "counter_offer",
                "reason": "Mock counter-offer proposal; requires policy validation.",
                "counter_offer": {
                    "bandwidth_mbps": 80,
                    "compute_vcpu": 8,
                    "memory_gb": 16,
                    "latency_requirement_ms": 21,
                    "reliability_requirement": 0.99,
                    "isolation_level": "standard"
                }
            },
            "explanation": {
                "explanation": "Mock explanation for software testing only.",
                "basis": ["synthetic request attributes", "mock decision"]
            },
            "general": {
                "message": "Deterministic mock response for software testing."
            },
        }

        result = responses.get(task, responses["general"])
        content = json.dumps(result, sort_keys=True)

        prompt_tokens = max(1, len(prompt.split()))
        completion_tokens = max(1, len(content.split()))

        self.tracker.record(prompt_tokens, completion_tokens)

        return LLMResponse(
            content=content,
            provider="mock",
            model=self.model,
            usage={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
            metadata={
                "execution_mode": "mock",
                "task": task,
                "temperature": temperature,
                "mock_response": True,
            },
        )

    def get_usage(self):
        return self.tracker.snapshot()

    def reset_usage(self):
        self.tracker.reset()
