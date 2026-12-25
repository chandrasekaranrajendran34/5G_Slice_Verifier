"""Provider-independent LLM interface. Compatible with Python 3.9."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    success: bool = True
    error: Optional[str] = None


class LLMProvider(ABC):
    """Common contract for mock and real LLM providers."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        task: str = "general",
        temperature: float = 0.1,
        max_tokens: int = 1024,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        raise NotImplementedError

    @abstractmethod
    def get_usage(self) -> Dict[str, int]:
        raise NotImplementedError

    @abstractmethod
    def reset_usage(self) -> None:
        raise NotImplementedError
