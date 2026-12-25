"""
Common agent interface and execution context.

This module provides provider-independent agent infrastructure.
It does not perform LLM inference or make infrastructure changes.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import copy
import math

from slice_verifier.agents.agent_message import (
    build_agent_message,
    validate_agent_message,
)


@dataclass
class AgentContext:
    """
    Shared execution context for one agent interaction.

    Identifiers and timestamp are supplied by the caller.
    Metadata is copied to prevent accidental external mutation.
    """

    conversation_id: str
    request_id: str
    correlation_id: str
    timestamp_s: float
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        for field_name in (
            "conversation_id",
            "request_id",
            "correlation_id",
        ):
            value = getattr(self, field_name)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "{} must be a non-empty string".format(field_name)
                )

        if (
            isinstance(self.timestamp_s, bool)
            or not isinstance(self.timestamp_s, (int, float))
            or not math.isfinite(float(self.timestamp_s))
            or self.timestamp_s < 0
        ):
            raise ValueError(
                "timestamp_s must be a finite non-negative number"
            )

        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a dictionary")

        self.timestamp_s = float(self.timestamp_s)
        self.metadata = copy.deepcopy(self.metadata)


class BaseAgent(ABC):
    """
    Abstract base class for all network-slicing agents.

    Subclasses implement process() and declare:
      - role
      - accepted_message_types
      - response_message_type

    The base class handles communication validation and response
    construction. It does not decide admission outcomes.
    """

    role = None
    accepted_message_types = frozenset()
    response_message_type = None

    def __init__(self):
        if not isinstance(self.role, str) or not self.role.strip():
            raise ValueError("Agent role must be configured")

        if not isinstance(self.accepted_message_types, (set, frozenset)):
            raise TypeError(
                "accepted_message_types must be a set or frozenset"
            )

        if not self.accepted_message_types:
            raise ValueError(
                "At least one accepted message type is required"
            )

        if (
            not isinstance(self.response_message_type, str)
            or not self.response_message_type.strip()
        ):
            raise ValueError("response_message_type must be configured")

    @abstractmethod
    def process(self, payload, context):
        """
        Process a validated message payload.

        Must return a dictionary.
        Implementations must not mutate the incoming payload.
        """
        raise NotImplementedError

    def handle(
        self,
        message,
        context,
        response_message_id,
        timestamp_s,
    ):
        """
        Validate an incoming message, process it and build a response.

        The caller supplies the response message ID and timestamp.
        """

        validated = validate_agent_message(message)

        if validated["receiver"] != self.role:
            raise ValueError(
                "Message receiver does not match agent role"
            )

        if validated["message_type"] not in self.accepted_message_types:
            raise ValueError(
                "Agent does not accept message type: {}".format(
                    validated["message_type"]
                )
            )

        if not isinstance(context, AgentContext):
            raise TypeError("context must be an AgentContext")

        if validated["conversation_id"] != context.conversation_id:
            raise ValueError("Conversation ID mismatch")

        if validated["request_id"] != context.request_id:
            raise ValueError("Request ID mismatch")

        if validated["correlation_id"] != context.correlation_id:
            raise ValueError("Correlation ID mismatch")

        if (
            isinstance(timestamp_s, bool)
            or not isinstance(timestamp_s, (int, float))
            or not math.isfinite(float(timestamp_s))
            or timestamp_s < 0
        ):
            raise ValueError(
                "timestamp_s must be a finite non-negative number"
            )

        if not isinstance(response_message_id, str) or not response_message_id.strip():
            raise ValueError(
                "response_message_id must be a non-empty string"
            )

        payload_copy = copy.deepcopy(validated["payload"])
        result = self.process(payload_copy, context)

        if not isinstance(result, dict):
            raise TypeError("Agent process() must return a dictionary")

        return build_agent_message(
            message_id=response_message_id,
            conversation_id=context.conversation_id,
            request_id=context.request_id,
            correlation_id=context.correlation_id,
            sender=self.role,
            receiver=validated["sender"],
            message_type=self.response_message_type,
            payload=result,
            timestamp_s=timestamp_s,
        )
