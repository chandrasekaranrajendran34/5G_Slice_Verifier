import copy
import unittest

from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.agent_message import build_agent_message
from slice_verifier.agents.verifier_agent import VerifierAgent


def make_payload():
    return {
        "verification_id": "VERIFY-001",
        "service_request": {
            "request_id": "REQ-VER-001",
            "tenant_id": "TENANT-001",
            "arrival_time_s": 10.0,
            "service_type": "eMBB",
            "bandwidth_mbps": 50.0,
            "compute_vcpu": 4.0,
            "memory_gb": 8.0,
            "latency_requirement_ms": 50.0,
            "reliability_requirement": 0.995,
            "priority": 3,
            "duration_s": 600.0,
            "isolation_level": "standard",
        },
        "allocation": {
            "bandwidth_mbps": 50.0,
            "compute_vcpu": 4.0,
            "memory_gb": 8.0,
        },
        "capacity_snapshot": {
            "capacity_snapshot_id": "CAP-VER-001",
            "timestamp_s": 0.0,
            "network_id": "NETWORK-001",
            "total_bandwidth_mbps": 1000.0,
            "available_bandwidth_mbps": 800.0,
            "total_compute_vcpu": 128.0,
            "available_compute_vcpu": 100.0,
            "total_memory_gb": 512.0,
            "available_memory_gb": 400.0,
            "baseline_latency_ms": 10.0,
            "capacity_status": "normal",
        },
        "sla_policy": {
            "policy_id": "SLA-EMBB-001",
            "service_type": "eMBB",
            "minimum_bandwidth_mbps": 40.0,
            "maximum_latency_ms": 100.0,
            "minimum_reliability": 0.99,
            "maximum_compute_vcpu": 8.0,
            "maximum_memory_gb": 16.0,
            "allowed_isolation_levels": ["standard", "dedicated"],
            "counter_offer_allowed": True,
            "maximum_latency_relaxation_percent": 10.0,
            "maximum_bandwidth_reduction_percent": 20.0,
        },
    }


class TestVerifierAgent(unittest.TestCase):

    def setUp(self):
        self.agent = VerifierAgent()
        self.context = AgentContext(
            conversation_id="CONV-VER-001",
            request_id="REQ-VER-001",
            correlation_id="CORR-VER-001",
            timestamp_s=25.0,
        )
        self.payload = make_payload()

    def test_valid_admission_passes(self):
        result = self.agent.process(self.payload, self.context)
        self.assertTrue(result["verification_passed"])
        self.assertEqual(result["final_decision"], "admit")

    def test_audit_record_is_created(self):
        result = self.agent.process(self.payload, self.context)
        audit = result["audit_record"]
        self.assertEqual(audit["verification_id"], "VERIFY-001")
        self.assertEqual(audit["request_id"], "REQ-VER-001")
        self.assertTrue(audit["verification_passed"])

    def test_audit_timestamp_comes_from_context(self):
        result = self.agent.process(self.payload, self.context)
        self.assertEqual(result["audit_record"]["timestamp_s"], 25.0)

    def test_insufficient_capacity_rejects(self):
        payload = copy.deepcopy(self.payload)
        payload["capacity_snapshot"]["available_bandwidth_mbps"] = 40.0
        result = self.agent.process(payload, self.context)
        self.assertFalse(result["verification_passed"])
        self.assertEqual(result["final_decision"], "reject")

    def test_sla_violation_rejects(self):
        payload = copy.deepcopy(self.payload)
        payload["allocation"]["bandwidth_mbps"] = 30.0
        result = self.agent.process(payload, self.context)
        self.assertFalse(result["verification_passed"])
        self.assertFalse(
            result["verification_result"]["sla_policy_compatibility"]
        )

    def test_performance_evidence_unavailable(self):
        result = self.agent.process(self.payload, self.context)
        self.assertEqual(
            result["performance_evidence_status"], "unavailable"
        )

    def test_no_resource_reservation(self):
        result = self.agent.process(self.payload, self.context)
        self.assertFalse(result["resource_reservation_performed"])

    def test_request_id_mismatch_rejected(self):
        context = AgentContext(
            conversation_id="CONV-VER-001",
            request_id="OTHER",
            correlation_id="CORR-VER-001",
            timestamp_s=25.0,
        )
        with self.assertRaises(ValueError):
            self.agent.process(self.payload, context)

    def test_missing_payload_field_rejected(self):
        payload = copy.deepcopy(self.payload)
        del payload["allocation"]
        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_extra_payload_field_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["claimed_verification_passed"] = True
        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_non_dictionary_payload_rejected(self):
        with self.assertRaises(TypeError):
            self.agent.process([], self.context)

    def test_invalid_verification_id_rejected(self):
        payload = copy.deepcopy(self.payload)
        payload["verification_id"] = ""
        with self.assertRaises(ValueError):
            self.agent.process(payload, self.context)

    def test_input_payload_not_mutated(self):
        original = copy.deepcopy(self.payload)
        self.agent.process(self.payload, self.context)
        self.assertEqual(self.payload, original)

    def test_handle_uses_agent_message_protocol(self):
        message = build_agent_message(
            message_id="MSG-VER-001",
            conversation_id=self.context.conversation_id,
            request_id=self.context.request_id,
            correlation_id=self.context.correlation_id,
            sender="coordinator",
            receiver="verifier",
            message_type="verification_request",
            payload=self.payload,
            timestamp_s=25.0,
        )

        response = self.agent.handle(
            message,
            self.context,
            response_message_id="MSG-VER-002",
            timestamp_s=25.0,
        )

        self.assertEqual(response["sender"], "verifier")
        self.assertEqual(response["receiver"], "coordinator")
        self.assertEqual(
            response["message_type"], "verification_result"
        )
        self.assertTrue(response["payload"]["verification_passed"])

    def test_custom_tolerance(self):
        agent = VerifierAgent(tolerance=1e-7)
        result = agent.process(self.payload, self.context)
        self.assertEqual(
            result["verification_result"]["tolerance"], 1e-7
        )

    def test_invalid_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            VerifierAgent(tolerance=-1)


if __name__ == "__main__":
    unittest.main()
