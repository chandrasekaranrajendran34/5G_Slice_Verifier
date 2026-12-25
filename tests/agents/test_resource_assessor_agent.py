import copy
import unittest

from slice_verifier.agents.resource_assessor_agent import (
    ResourceAssessorAgent,
)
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


def make_capacity(**overrides):
    capacity = {
        "capacity_snapshot_id": "CAP-001",
        "timestamp_s": 0.0,
        "network_id": "synthetic_5g_network_01",
        "total_bandwidth_mbps": 1000.0,
        "available_bandwidth_mbps": 500.0,
        "total_compute_vcpu": 128.0,
        "available_compute_vcpu": 64.0,
        "total_memory_gb": 512.0,
        "available_memory_gb": 256.0,
        "baseline_latency_ms": 15.0,
        "capacity_status": "normal",
    }
    capacity.update(overrides)
    return capacity


def make_context():
    return AgentContext(
        conversation_id="CONV-001",
        request_id="REQ-001",
        correlation_id="CORR-001",
        timestamp_s=10.0,
    )


class TestResourceAssessorAgent(unittest.TestCase):

    def setUp(self):
        self.agent = ResourceAssessorAgent()
        self.request = make_request()
        self.capacity = make_capacity()

    def test_feasible_allocation(self):
        result = self.agent.assess(self.request, self.capacity)
        self.assertTrue(result["resource_feasible"])

    def test_all_three_resource_checks_present(self):
        result = self.agent.assess(self.request, self.capacity)
        for resource in ("BANDWIDTH", "COMPUTE", "MEMORY"):
            self.assertIn(resource + "_FEASIBLE", result["checks"])

    def test_bandwidth_shortfall(self):
        capacity = make_capacity(available_bandwidth_mbps=50.0)
        result = self.agent.assess(self.request, capacity)
        self.assertFalse(result["resource_feasible"])
        self.assertAlmostEqual(
            result["resource_shortfalls"]["bandwidth_mbps"], 50.0
        )

    def test_compute_shortfall(self):
        capacity = make_capacity(available_compute_vcpu=2.0)
        result = self.agent.assess(self.request, capacity)
        self.assertFalse(result["resource_feasible"])
        self.assertAlmostEqual(
            result["resource_shortfalls"]["compute_vcpu"], 2.0
        )

    def test_memory_shortfall(self):
        capacity = make_capacity(available_memory_gb=4.0)
        result = self.agent.assess(self.request, capacity)
        self.assertFalse(result["resource_feasible"])
        self.assertAlmostEqual(
            result["resource_shortfalls"]["memory_gb"], 4.0
        )

    def test_multiple_resource_shortfalls(self):
        capacity = make_capacity(
            available_bandwidth_mbps=50.0,
            available_compute_vcpu=2.0,
            available_memory_gb=4.0,
        )
        result = self.agent.assess(self.request, capacity)
        self.assertFalse(result["resource_feasible"])
        self.assertEqual(len(result["violated_constraints"]), 3)

    def test_exact_capacity_is_feasible(self):
        capacity = make_capacity(
            available_bandwidth_mbps=100.0,
            available_compute_vcpu=4.0,
            available_memory_gb=8.0,
        )
        result = self.agent.assess(self.request, capacity)
        self.assertTrue(result["resource_feasible"])

    def test_overloaded_regime_is_preserved(self):
        capacity = make_capacity(capacity_status="overloaded")
        result = self.agent.assess(self.request, capacity)
        self.assertEqual(result["capacity_status"], "overloaded")

    def test_missing_request_field_rejected(self):
        request = make_request()
        del request["bandwidth_mbps"]
        with self.assertRaises(ValueError):
            self.agent.assess(request, self.capacity)

    def test_missing_capacity_field_rejected(self):
        capacity = make_capacity()
        del capacity["available_memory_gb"]
        with self.assertRaises(ValueError):
            self.agent.assess(self.request, capacity)

    def test_invalid_capacity_above_total_rejected(self):
        capacity = make_capacity(available_bandwidth_mbps=1200.0)
        with self.assertRaises(ValueError):
            self.agent.assess(self.request, capacity)

    def test_non_finite_capacity_rejected(self):
        capacity = make_capacity(
            available_compute_vcpu=float("nan")
        )
        with self.assertRaises(ValueError):
            self.agent.assess(self.request, capacity)

    def test_input_records_are_not_modified(self):
        request = make_request()
        capacity = make_capacity()
        original_request = copy.deepcopy(request)
        original_capacity = copy.deepcopy(capacity)

        self.agent.assess(request, capacity)

        self.assertEqual(request, original_request)
        self.assertEqual(capacity, original_capacity)

    def test_assessment_does_not_reserve_resources(self):
        result = self.agent.assess(self.request, self.capacity)
        self.assertFalse(result["reservation_performed"])

    def test_message_protocol_integration(self):
        message = build_agent_message(
            message_id="MSG-001",
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            sender="coordinator",
            receiver="resource_assessor",
            message_type="task_assignment",
            payload={
                "service_request": self.request,
                "capacity_snapshot": self.capacity,
            },
            timestamp_s=10.0,
        )

        response = self.agent.handle(
            message, make_context(), "MSG-002", 11.0
        )

        self.assertEqual(
            response["message_type"], "resource_assessment"
        )
        self.assertTrue(response["payload"]["resource_feasible"])

    def test_context_request_mismatch_rejected(self):
        message = build_agent_message(
            message_id="MSG-001",
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            sender="coordinator",
            receiver="resource_assessor",
            message_type="task_assignment",
            payload={
                "service_request": self.request,
                "capacity_snapshot": self.capacity,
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

    def test_invalid_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            ResourceAssessorAgent(tolerance=-1)


if __name__ == "__main__":
    unittest.main()
