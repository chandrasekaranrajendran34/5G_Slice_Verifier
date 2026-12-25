import copy
import unittest

from slice_verifier.agents.agent_message import (
    build_agent_message,
    validate_agent_message,
)


def make_message(**overrides):
    values = {
        "message_id": "MSG-001",
        "conversation_id": "CONV-001",
        "request_id": "REQ-001",
        "correlation_id": "CORR-001",
        "sender": "coordinator",
        "receiver": "analyst",
        "message_type": "task_assignment",
        "payload": {"task": "analyse_request"},
        "timestamp_s": 10.0,
    }
    values.update(overrides)
    return values


class TestAgentMessage(unittest.TestCase):

    def test_valid_message_creation(self):
        message = build_agent_message(**make_message())
        self.assertEqual(message["sender"], "coordinator")
        self.assertEqual(message["receiver"], "analyst")

    def test_payload_is_deep_copied(self):
        payload = {"details": {"bandwidth": 50}}
        message = build_agent_message(**make_message(payload=payload))
        payload["details"]["bandwidth"] = 100
        self.assertEqual(message["payload"]["details"]["bandwidth"], 50)

    def test_message_validation(self):
        message = build_agent_message(**make_message())
        validated = validate_agent_message(message)
        self.assertEqual(validated, message)

    def test_invalid_sender_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(**make_message(sender="unknown"))

    def test_invalid_receiver_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(**make_message(receiver="unknown"))

    def test_same_sender_and_receiver_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(
                **make_message(sender="analyst", receiver="analyst")
            )

    def test_invalid_message_type_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(**make_message(message_type="unknown"))

    def test_non_dictionary_payload_rejected(self):
        with self.assertRaises(TypeError):
            build_agent_message(**make_message(payload=[]))

    def test_negative_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(**make_message(timestamp_s=-1))

    def test_non_finite_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            build_agent_message(**make_message(timestamp_s=float("nan")))

    def test_missing_message_field_rejected(self):
        message = build_agent_message(**make_message())
        del message["correlation_id"]
        with self.assertRaises(ValueError):
            validate_agent_message(message)

    def test_original_payload_is_not_modified(self):
        payload = {"task": "analyse_request"}
        original = copy.deepcopy(payload)
        build_agent_message(**make_message(payload=payload))
        self.assertEqual(payload, original)


if __name__ == "__main__":
    unittest.main()
