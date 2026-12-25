import unittest

from slice_verifier.agents.agent_base import (
    AgentContext,
    BaseAgent,
)
from slice_verifier.agents.agent_message import build_agent_message


class DummyAgent(BaseAgent):

    role = "analyst"
    accepted_message_types = frozenset({"task_assignment"})
    response_message_type = "intent_analysis"

    def process(self, payload, context):
        return {
            "analysed": True,
            "task": payload["task"],
            "request_id": context.request_id,
        }


def make_context(**overrides):
    values = {
        "conversation_id": "CONV-001",
        "request_id": "REQ-001",
        "correlation_id": "CORR-001",
        "timestamp_s": 10.0,
        "metadata": {"experiment": "E1"},
    }
    values.update(overrides)
    return AgentContext(**values)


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
    return build_agent_message(**values)


class TestAgentContext(unittest.TestCase):

    def test_valid_context(self):
        context = make_context()
        self.assertEqual(context.request_id, "REQ-001")

    def test_empty_request_id_rejected(self):
        with self.assertRaises(ValueError):
            make_context(request_id="")

    def test_negative_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            make_context(timestamp_s=-1)

    def test_non_finite_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            make_context(timestamp_s=float("nan"))

    def test_non_dictionary_metadata_rejected(self):
        with self.assertRaises(TypeError):
            make_context(metadata=[])

    def test_metadata_is_copied(self):
        metadata = {"experiment": {"id": "E1"}}
        context = make_context(metadata=metadata)
        metadata["experiment"]["id"] = "E2"
        self.assertEqual(context.metadata["experiment"]["id"], "E1")


class TestBaseAgent(unittest.TestCase):

    def setUp(self):
        self.agent = DummyAgent()
        self.context = make_context()
        self.message = make_message()

    def test_successful_message_handling(self):
        response = self.agent.handle(
            self.message, self.context, "MSG-002", 11.0
        )
        self.assertEqual(response["sender"], "analyst")
        self.assertEqual(response["receiver"], "coordinator")
        self.assertEqual(response["message_type"], "intent_analysis")
        self.assertTrue(response["payload"]["analysed"])

    def test_response_preserves_request_identifiers(self):
        response = self.agent.handle(
            self.message, self.context, "MSG-002", 11.0
        )
        self.assertEqual(response["conversation_id"], "CONV-001")
        self.assertEqual(response["request_id"], "REQ-001")
        self.assertEqual(response["correlation_id"], "CORR-001")

    def test_wrong_receiver_rejected(self):
        message = make_message(receiver="resource_assessor")
        with self.assertRaises(ValueError):
            self.agent.handle(message, self.context, "MSG-002", 11.0)

    def test_unsupported_message_type_rejected(self):
        message = make_message(message_type="resource_assessment")
        with self.assertRaises(ValueError):
            self.agent.handle(message, self.context, "MSG-002", 11.0)

    def test_context_request_mismatch_rejected(self):
        context = make_context(request_id="REQ-999")
        with self.assertRaises(ValueError):
            self.agent.handle(self.message, context, "MSG-002", 11.0)

    def test_context_conversation_mismatch_rejected(self):
        context = make_context(conversation_id="CONV-999")
        with self.assertRaises(ValueError):
            self.agent.handle(self.message, context, "MSG-002", 11.0)

    def test_invalid_response_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            self.agent.handle(
                self.message, self.context, "MSG-002", float("nan")
            )

    def test_empty_response_message_id_rejected(self):
        with self.assertRaises(ValueError):
            self.agent.handle(
                self.message, self.context, "", 11.0
            )

    def test_process_result_must_be_dictionary(self):

        class InvalidAgent(DummyAgent):
            def process(self, payload, context):
                return "invalid"

        agent = InvalidAgent()
        with self.assertRaises(TypeError):
            agent.handle(
                self.message, self.context, "MSG-002", 11.0
            )


if __name__ == "__main__":
    unittest.main()
