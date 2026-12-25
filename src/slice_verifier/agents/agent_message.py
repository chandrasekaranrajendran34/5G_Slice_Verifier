"""
Structured communication protocol for 5G slice admission agents.

Messages are plain, validated Python records. This module does not
perform LLM inference or execute admission decisions.
"""

import copy
import math


VALID_AGENT_ROLES = {
    "coordinator",
    "analyst",
    "resource_assessor",
    "admission_decision",
    "negotiation",
    "verifier",
}

VALID_MESSAGE_TYPES = {
    "task_assignment",
    "intent_analysis",
    "resource_assessment",
    "admission_proposal",
    "counter_offer_proposal",
    "verification_request",
    "verification_result",
    "reconsideration_request",
    "final_decision",
    "error",
}


def _require_string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            "{} must be a non-empty string".format(field)
        )


def _require_timestamp(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or value < 0
    ):
        raise ValueError(
            "timestamp_s must be a finite non-negative number"
        )


def build_agent_message(
    message_id,
    conversation_id,
    request_id,
    correlation_id,
    sender,
    receiver,
    message_type,
    payload,
    timestamp_s,
):
    """
    Construct a validated immutable-by-copy agent message.

    The returned dictionary contains a deep copy of the payload.
    """

    for field, value in (
        ("message_id", message_id),
        ("conversation_id", conversation_id),
        ("request_id", request_id),
        ("correlation_id", correlation_id),
    ):
        _require_string(value, field)

    if sender not in VALID_AGENT_ROLES:
        raise ValueError("Unsupported sender role: {}".format(sender))

    if receiver not in VALID_AGENT_ROLES:
        raise ValueError("Unsupported receiver role: {}".format(receiver))

    if sender == receiver:
        raise ValueError("Sender and receiver must be different")

    if message_type not in VALID_MESSAGE_TYPES:
        raise ValueError(
            "Unsupported message type: {}".format(message_type)
        )

    if not isinstance(payload, dict):
        raise TypeError("payload must be a dictionary")

    _require_timestamp(timestamp_s)

    return {
        "message_id": message_id,
        "conversation_id": conversation_id,
        "request_id": request_id,
        "correlation_id": correlation_id,
        "sender": sender,
        "receiver": receiver,
        "message_type": message_type,
        "payload": copy.deepcopy(payload),
        "timestamp_s": float(timestamp_s),
    }


def validate_agent_message(message):
    """Validate an existing agent message dictionary."""

    if not isinstance(message, dict):
        raise TypeError("message must be a dictionary")

    required = {
        "message_id",
        "conversation_id",
        "request_id",
        "correlation_id",
        "sender",
        "receiver",
        "message_type",
        "payload",
        "timestamp_s",
    }

    if set(message) != required:
        raise ValueError(
            "Message fields do not match the communication protocol"
        )

    validated = build_agent_message(**message)

    return validated
