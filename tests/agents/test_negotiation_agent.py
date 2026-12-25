import copy
import unittest
from unittest.mock import patch

from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.agent_message import build_agent_message
from slice_verifier.agents.negotiation_agent import NegotiationAgent


def make_payload():
    return {
        "service_request": {
            "request_id": "REQ-NEG-001",
            "tenant_id": "TENANT-001",
        },
        "counter_offer": {
            "bandwidth_mbps": 80.0,
            "latency_requirement_ms": 100.0,
            "reliability_requirement": 0.99,
        },
        "current_capacity": {
            "available_bandwidth_mbps": 100.0,
            "available_compute_vcpu": 16.0,
            "available_memory_gb": 32.0,
        },
        "sla_policy": {
            "policy_id": "POL-001",
        },
        "tenant_response": "pending",
        "negotiation_id": "NEG-001",
        "decision_id": "DEC-001",
        "attempt_number": 1,
        "event_timestamp_s": 20.0,
    }


def make_result():
    return {
        "outcome": "pending",
        "negotiation_record": {
            "negotiation_id": "NEG-001",
            "request_id": "REQ-NEG-001",
        },
        "counter_offer_validation": {
            "counter_offer_permitted": True,
        },
        "final_verification_result": None,
        "resource_reservation_performed": False,
    }


class TestNegotiationAgent(unittest.TestCase):

    def setUp(self):
        self.agent = NegotiationAgent()
        self.context = AgentContext(
            conversation_id="CONV-001",
            request_id="REQ-NEG-001",
            correlation_id="CORR-001",
            timestamp_s=20.0,
        )
        self.payload = make_payload()

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_pending_response_calls_existing_workflow(self, workflow):
        workflow.return_value = make_result()

        result = self.agent.process(self.payload, self.context)

        self.assertEqual(result["outcome"], "pending")
        workflow.assert_called_once()

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_accepted_response_calls_existing_workflow(self, workflow):
        self.payload["tenant_response"] = "accepted"
        expected = make_result()
        expected["outcome"] = "accepted"
        workflow.return_value = expected

        result = self.agent.process(self.payload, self.context)

        self.assertEqual(result["outcome"], "accepted")
        self.assertEqual(
            workflow.call_args.kwargs["tenant_response"], "accepted"
        )

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_rejected_response_calls_existing_workflow(self, workflow):
        self.payload["tenant_response"] = "rejected"
        expected = make_result()
        expected["outcome"] = "rejected"
        workflow.return_value = expected

        result = self.agent.process(self.payload, self.context)

        self.assertEqual(result["outcome"], "rejected")

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_workflow_receives_tolerance(self, workflow):
        workflow.return_value = make_result()
        agent = NegotiationAgent(tolerance=1e-7)

        agent.process(self.payload, self.context)

        self.assertEqual(
            workflow.call_args.kwargs["tolerance"], 1e-7
        )

    def test_non_dictionary_payload_rejected(self):
        with self.assertRaises(TypeError):
            self.agent.process([], self.context)

    def test_missing_payload_field_rejected(self):
        payload = copy.deepcopy(self.payload)
        del payload["decision_id"]

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_extra_payload_field_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["unexpected"] = True

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_request_id_mismatch_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["service_request"]["request_id"] = "OTHER"

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_invalid_tenant_response_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["tenant_response"] = "unknown"

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_invalid_attempt_number_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["attempt_number"] = 0

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_boolean_attempt_number_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["attempt_number"] = True

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_invalid_event_timestamp_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["event_timestamp_s"] = float("nan")

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_invalid_negotiation_id_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["negotiation_id"] = ""

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_input_payload_not_mutated(self):
        original = copy.deepcopy(self.payload)

        with patch(
            "slice_verifier.agents.negotiation_agent.process_counter_offer",
            return_value=make_result(),
        ):
            self.agent.process(self.payload, self.context)

        self.assertEqual(self.payload, original)

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_resource_reservation_must_remain_false(self, workflow):
        result = make_result()
        result["resource_reservation_performed"] = True
        workflow.return_value = result

        with self.assertRaises(ValueError):
            self.agent.process(self.payload, self.context)

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_incomplete_workflow_result_rejected(self, workflow):
        workflow.return_value = {"outcome": "pending"}

        with self.assertRaises(ValueError):
            self.agent.process(self.payload, self.context)

    @patch(
        "slice_verifier.agents.negotiation_agent.process_counter_offer"
    )
    def test_handle_uses_agent_message_protocol(self, workflow):
        workflow.return_value = make_result()

        message = build_agent_message(
            message_id="MSG-001",
            conversation_id=self.context.conversation_id,
            request_id=self.context.request_id,
            correlation_id=self.context.correlation_id,
            sender="coordinator",
            receiver="negotiation",
            message_type="counter_offer_proposal",
            payload=self.payload,
            timestamp_s=20.0,
        )

        response = self.agent.handle(
            message,
            self.context,
            response_message_id="MSG-002",
            timestamp_s=20.0,
        )

        self.assertEqual(response["sender"], "negotiation")
        self.assertEqual(response["receiver"], "coordinator")
        self.assertEqual(
            response["message_type"], "verification_result"
        )
        self.assertEqual(
            response["payload"]["outcome"], "pending"
        )


if __name__ == "__main__":
    unittest.main()
