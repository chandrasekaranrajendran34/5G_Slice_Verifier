import copy
import unittest

from slice_verifier.agents.analyst_agent import AnalystAgent
from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.agent_message import build_agent_message


def make_request(**overrides):
    request = {
        "request_id": "REQ-001",
        "tenant_id": "TENANT-001",
        "arrival_time_s": 10.0,
        "service_type": "eMBB",
        "bandwidth_mbps": 100.0,
        "compute_vcpu": 4.0,
        "memory_gb": 8.0,
        "latency_requirement_ms": 50.0,
        "reliability_requirement": 0.995,
        "priority": 3,
        "duration_s": 600.0,
        "isolation_level": "dedicated",
    }
    request.update(overrides)
    return request


def make_policy(**overrides):
    policy = {
        "policy_id": "SLA_EMBB_001",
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
    }
    policy.update(overrides)
    return policy


def make_context():
    return AgentContext(
        conversation_id="CONV-001",
        request_id="REQ-001",
        correlation_id="CORR-001",
        timestamp_s=10.0,
    )


class TestAnalystAgent(unittest.TestCase):

    def setUp(self):
        self.agent = AnalystAgent()
        self.request = make_request()
        self.policy = make_policy()

    def test_compatible_request(self):
        result = self.agent.analyse(self.request, self.policy)
        self.assertTrue(result["sla_compatible"])
        self.assertEqual(len(result["violated_constraints"]), 0)

    def test_all_six_checks_present(self):
        result = self.agent.analyse(self.request, self.policy)
        expected = {
            "bandwidth", "latency", "reliability",
            "compute", "memory", "isolation",
        }
        self.assertEqual(set(result["checks"]), expected)

    def test_bandwidth_violation(self):
        result = self.agent.analyse(
            make_request(bandwidth_mbps=20.0), self.policy
        )
        self.assertFalse(result["checks"]["bandwidth"])
        self.assertFalse(result["sla_compatible"])

    def test_latency_violation(self):
        result = self.agent.analyse(
            make_request(latency_requirement_ms=150.0), self.policy
        )
        self.assertFalse(result["checks"]["latency"])

    def test_reliability_violation(self):
        result = self.agent.analyse(
            make_request(reliability_requirement=0.98), self.policy
        )
        self.assertFalse(result["checks"]["reliability"])

    def test_compute_violation(self):
        result = self.agent.analyse(
            make_request(compute_vcpu=10.0), self.policy
        )
        self.assertFalse(result["checks"]["compute"])

    def test_memory_violation(self):
        result = self.agent.analyse(
            make_request(memory_gb=20.0), self.policy
        )
        self.assertFalse(result["checks"]["memory"])

    def test_isolation_violation(self):
        result = self.agent.analyse(
            make_request(isolation_level="strict"), self.policy
        )
        self.assertFalse(result["checks"]["isolation"])

    def test_multiple_violations_reported(self):
        request = make_request(
            bandwidth_mbps=10.0,
            compute_vcpu=10.0,
            memory_gb=20.0,
        )
        result = self.agent.analyse(request, self.policy)
        self.assertEqual(len(result["violated_constraints"]), 3)

    def test_service_type_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            self.agent.analyse(
                self.request, make_policy(service_type="URLLC")
            )

    def test_missing_request_field_rejected(self):
        request = make_request()
        del request["priority"]
        with self.assertRaises(ValueError):
            self.agent.analyse(request, self.policy)

    def test_additional_request_field_rejected(self):
        with self.assertRaises(ValueError):
            self.agent.analyse(
                make_request(unexpected_field="invalid"), self.policy
            )

    def test_non_finite_request_value_rejected(self):
        with self.assertRaises(ValueError):
            self.agent.analyse(
                make_request(bandwidth_mbps=float("nan")), self.policy
            )

    def test_missing_policy_field_rejected(self):
        policy = make_policy()
        del policy["policy_id"]
        with self.assertRaises(ValueError):
            self.agent.analyse(self.request, policy)

    def test_input_records_are_not_modified(self):
        request = make_request()
        policy = make_policy()
        original_request = copy.deepcopy(request)
        original_policy = copy.deepcopy(policy)

        self.agent.analyse(request, policy)

        self.assertEqual(request, original_request)
        self.assertEqual(policy, original_policy)

    def test_message_protocol_integration(self):
        message = build_agent_message(
            message_id="MSG-001",
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            sender="coordinator",
            receiver="analyst",
            message_type="task_assignment",
            payload={
                "service_request": self.request,
                "sla_policy": self.policy,
            },
            timestamp_s=10.0,
        )

        response = self.agent.handle(
            message, make_context(), "MSG-002", 11.0
        )

        self.assertEqual(response["message_type"], "intent_analysis")
        self.assertTrue(response["payload"]["sla_compatible"])

    def test_context_request_mismatch_rejected(self):
        message = build_agent_message(
            message_id="MSG-001",
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            sender="coordinator",
            receiver="analyst",
            message_type="task_assignment",
            payload={
                "service_request": self.request,
                "sla_policy": self.policy,
            },
            timestamp_s=10.0,
        )

        context = AgentContext(
            conversation_id="CONV-001",
            request_id="REQ-999",
            correlation_id="CORR-001",
            timestamp_s=10.0,
        )

        with self.assertRaises(ValueError):
            self.agent.handle(message, context, "MSG-002", 11.0)


if __name__ == "__main__":
    unittest.main()
