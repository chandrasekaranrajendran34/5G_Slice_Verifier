"""Track LLM calls and token usage."""

from threading import Lock


class TokenTracker:
    def __init__(self):
        self._lock = Lock()
        self.reset()

    def record(self, prompt_tokens=0, completion_tokens=0, calls=1):
        values = (prompt_tokens, completion_tokens, calls)
        if any(not isinstance(v, int) or v < 0 for v in values):
            raise ValueError("Usage values must be non-negative integers")

        with self._lock:
            self._prompt_tokens += prompt_tokens
            self._completion_tokens += completion_tokens
            self._calls += calls

    def snapshot(self):
        with self._lock:
            return {
                "prompt_tokens": self._prompt_tokens,
                "completion_tokens": self._completion_tokens,
                "total_tokens": self._prompt_tokens + self._completion_tokens,
                "llm_calls": self._calls,
            }

    def reset(self):
        with self._lock:
            self._prompt_tokens = 0
            self._completion_tokens = 0
            self._calls = 0
