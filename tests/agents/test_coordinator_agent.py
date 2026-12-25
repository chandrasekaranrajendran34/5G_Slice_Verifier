"""Unit tests for Coordinator Agent input validation and construction."""

import unittest

from slice_verifier.agents.coordinator_agent import CoordinatorAgent
from slice_verifier.agents.agent_base import AgentContext


class CoordinatorAgentTests(unittest.TestCase):

    def setUp(self):
        self.agent = CoordinatorAgent()

        self.context = AgentContext(
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            timestamp_s=10.0,
        )

    def test_role(self):
        self.assertEqual(self.agent.role, "coordinator")

    def test_message_type(self):
        self.assertEqual(
            self.agent.response_message_type,
            "final_decision",
        )

    def test_maximum_reconsiderations_is_one(self):
        self.assertEqual(self.agent.maximum_reconsiderations, 1)

    def test_requires_context(self):
        with self.assertRaises(TypeError):
            self.agent.coordinate(
                {}, {}, {}, "DEC-1", "VER-1", None
            )

    def test_rejects_invalid_tenant_response(self):
        with self.assertRaises(ValueError):
            self.agent.coordinate(
                {}, {}, {}, "DEC-1", "VER-1",
                self.context,
                tenant_response="unknown",
            )

    def test_rejects_missing_decision_id(self):
        with self.assertRaises(ValueError):
            self.agent.coordinate(
                {}, {}, {}, "", "VER-1", self.context
            )

    def test_rejects_missing_verification_id(self):
        with self.assertRaises(ValueError):
            self.agent.coordinate(
                {}, {}, {}, "DEC-1", "", self.context
            )

    def test_rejects_request_context_mismatch(self):
        request = {"request_id": "OTHER-REQUEST"}

        with self.assertRaises(ValueError):
            self.agent.coordinate(
                request,
                {},
                {},
                "DEC-1",
                "VER-1",
                self.context,
            )

    def test_effective_request_preserves_original(self):
        original = {
            "request_id": "REQ-001",
            "bandwidth_mbps": 100,
            "latency_requirement_ms": 50,
            "reliability_requirement": 0.99,
        }

        offer = {
            "bandwidth_mbps": 80,
            "latency_requirement_ms": 60,
        }

        effective = self.agent._effective_request(original, offer)

        self.assertEqual(effective["bandwidth_mbps"], 80)
        self.assertEqual(effective["latency_requirement_ms"], 60)
        self.assertEqual(original["bandwidth_mbps"], 100)

    def test_allocation_contains_resource_fields(self):
        allocation = self.agent._allocation({
            "bandwidth_mbps": 100,
            "compute_vcpu": 4,
            "memory_gb": 8,
        })

        self.assertEqual(
            allocation,
            {
                "bandwidth_mbps": 100,
                "compute_vcpu": 4,
                "memory_gb": 8,
            },
        )

    def test_process_rejects_missing_payload_fields(self):
        with self.assertRaises(ValueError):
            self.agent.process({}, self.context)

    def test_process_rejects_extra_payload_fields(self):
        payload = {
            "service_request": {},
            "sla_policy": {},
            "capacity_snapshot": {},
            "decision_id": "DEC-1",
            "verification_id": "VER-1",
            "unexpected": True,
        }

        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)


if __name__ == "__main__":
    unittest.main()
