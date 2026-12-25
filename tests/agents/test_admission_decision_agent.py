import copy
import unittest

from slice_verifier.agents.admission_decision_agent import (
    AdmissionDecisionAgent,
)
from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.agent_message import build_agent_message


def make_request():
    return {
        "request_id": "REQ-001",
        "tenant_id": "TENANT-001",
        "service_type": "eMBB",
        "bandwidth_mbps": 100.0,
        "compute_vcpu": 4.0,
        "memory_gb": 8.0,
        "latency_requirement_ms": 50.0,
        "reliability_requirement": 0.995,
        "priority": 3,
        "duration_s": 600.0,
        "isolation_level": "standard",
    }


def make_policy():
    return {
        "policy_id": "POL-001",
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


def make_analyst(request=None, policy=None, compatible=True):
    request = request or make_request()
    policy = policy or make_policy()
    return {
        "request_id": request["request_id"],
        "tenant_id": request["tenant_id"],
        "policy_id": policy["policy_id"],
        "service_type": request["service_type"],
        "analysis_status": "completed",
        "sla_compatible": compatible,
        "checks": {},
        "violated_constraints": (
            [] if compatible else ["SLA compatibility failed"]
        ),
        "counter_offer_allowed": policy["counter_offer_allowed"],
        "requested_requirements": {},
        "sla_limits": {},
    }


def make_resource(request=None, feasible=True, available=None):
    request = request or make_request()
    available = available or {
        "bandwidth_mbps": 200.0,
        "compute_vcpu": 16.0,
        "memory_gb": 32.0,
    }
    return {
        "request_id": request["request_id"],
        "capacity_snapshot_id": "CAP-001",
        "network_id": "NETWORK-001",
        "capacity_status": "normal",
        "assessment_status": "feasible" if feasible else "infeasible",
        "resource_feasible": feasible,
        "checks": {},
        "violated_constraints": (
            [] if feasible else ["INSUFFICIENT_BANDWIDTH"]
        ),
        "requested_allocation": {},
        "available_capacity": available,
        "resource_shortfalls": {},
        "tolerance": 1e-9,
        "reservation_performed": False,
    }


class TestAdmissionDecisionAgent(unittest.TestCase):

    def setUp(self):
        self.agent = AdmissionDecisionAgent()
        self.request = make_request()
        self.policy = make_policy()
        self.analyst = make_analyst(self.request, self.policy)
        self.resource = make_resource(self.request)

    def decide(self, **overrides):
        values = {
            "service_request": self.request,
            "analyst_assessment": self.analyst,
            "resource_assessment": self.resource,
            "sla_policy": self.policy,
            "decision_id": "DEC-001",
            "timestamp_s": 10.0,
        }
        values.update(overrides)
        return self.agent.decide(**values)

    def test_admit_when_sla_and_resources_pass(self):
        result = self.decide()
        self.assertEqual(result["decision"], "admit")
        self.assertIsNone(result["counter_offer"])

    def test_reject_when_counter_offer_disabled(self):
        policy = copy.deepcopy(self.policy)
        policy["counter_offer_allowed"] = False
        analyst = make_analyst(
            self.request, policy, compatible=False
        )
        result = self.decide(
            sla_policy=policy,
            analyst_assessment=analyst,
        )
        self.assertEqual(result["decision"], "reject")

    def test_counter_offer_for_bandwidth_shortage(self):
        available = {
            "bandwidth_mbps": 90.0,
            "compute_vcpu": 16.0,
            "memory_gb": 32.0,
        }
        resource = make_resource(
            self.request, feasible=False, available=available
        )
        result = self.decide(resource_assessment=resource)
        self.assertEqual(result["decision"], "counter_offer")
        self.assertEqual(
            result["counter_offer"]["bandwidth_mbps"], 90.0
        )

    def test_reject_when_compute_exceeds_capacity(self):
        available = {
            "bandwidth_mbps": 200.0,
            "compute_vcpu": 2.0,
            "memory_gb": 32.0,
        }
        resource = make_resource(
            self.request, feasible=False, available=available
        )
        result = self.decide(resource_assessment=resource)
        self.assertEqual(result["decision"], "reject")

    def test_reject_when_memory_exceeds_capacity(self):
        available = {
            "bandwidth_mbps": 200.0,
            "compute_vcpu": 16.0,
            "memory_gb": 4.0,
        }
        resource = make_resource(
            self.request, feasible=False, available=available
        )
        result = self.decide(resource_assessment=resource)
        self.assertEqual(result["decision"], "reject")

    def test_reject_when_bandwidth_offer_violates_policy_minimum(self):
        available = {
            "bandwidth_mbps": 20.0,
            "compute_vcpu": 16.0,
            "memory_gb": 32.0,
        }
        resource = make_resource(
            self.request, feasible=False, available=available
        )
        result = self.decide(resource_assessment=resource)
        self.assertEqual(result["decision"], "reject")

    def test_counter_offer_can_correct_latency_requirement(self):
        request = copy.deepcopy(self.request)
        request["latency_requirement_ms"] = 120.0
        analyst = make_analyst(
            request, self.policy, compatible=False
        )
        result = self.decide(
            service_request=request,
            analyst_assessment=analyst,
        )
        self.assertEqual(result["decision"], "counter_offer")
        self.assertEqual(
            result["counter_offer"]["latency_requirement_ms"], 100.0
        )

    def test_counter_offer_can_correct_reliability_requirement(self):
        request = copy.deepcopy(self.request)
        request["reliability_requirement"] = 0.98
        analyst = make_analyst(
            request, self.policy, compatible=False
        )
        result = self.decide(
            service_request=request,
            analyst_assessment=analyst,
        )
        self.assertEqual(result["decision"], "counter_offer")
        self.assertEqual(
            result["counter_offer"]["reliability_requirement"], 0.99
        )

    def test_request_id_mismatch_is_rejected(self):
        analyst = copy.deepcopy(self.analyst)
        analyst["request_id"] = "OTHER"
        with self.assertRaises(ValueError):
            self.decide(analyst_assessment=analyst)

    def test_policy_id_mismatch_is_rejected(self):
        analyst = copy.deepcopy(self.analyst)
        analyst["policy_id"] = "OTHER"
        with self.assertRaises(ValueError):
            self.decide(analyst_assessment=analyst)

    def test_invalid_analyst_boolean_is_rejected(self):
        analyst = copy.deepcopy(self.analyst)
        analyst["sla_compatible"] = "yes"
        with self.assertRaises(ValueError):
            self.decide(analyst_assessment=analyst)

    def test_invalid_resource_boolean_is_rejected(self):
        resource = copy.deepcopy(self.resource)
        resource["resource_feasible"] = 1
        with self.assertRaises(ValueError):
            self.decide(resource_assessment=resource)

    def test_negative_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            self.decide(timestamp_s=-1)

    def test_negative_latency_is_rejected(self):
        with self.assertRaises(ValueError):
            self.decide(decision_latency_ms=-1)

    def test_input_objects_are_not_mutated(self):
        request = copy.deepcopy(self.request)
        analyst = copy.deepcopy(self.analyst)
        resource = copy.deepcopy(self.resource)
        policy = copy.deepcopy(self.policy)

        before = copy.deepcopy((request, analyst, resource, policy))

        self.agent.decide(
            request,
            analyst,
            resource,
            policy,
            "DEC-002",
            20.0,
        )

        self.assertEqual(
            (request, analyst, resource, policy), before
        )

    def test_output_passes_schema(self):
        result = self.decide()
        self.agent.schema_validator.validate(result)

    def test_process_checks_context_request_id(self):
        context = AgentContext(
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            timestamp_s=10.0,
        )
        payload = {
            "service_request": self.request,
            "analyst_assessment": self.analyst,
            "resource_assessment": self.resource,
            "sla_policy": self.policy,
            "decision_id": "DEC-003",
        }
        result = self.agent.process(payload, context)
        self.assertEqual(result["decision"], "admit")

    def test_handle_uses_agent_message_protocol(self):
        context = AgentContext(
            conversation_id="CONV-002",
            request_id="REQ-001",
            correlation_id="CORR-002",
            timestamp_s=15.0,
        )
        message = build_agent_message(
            message_id="MSG-001",
            conversation_id=context.conversation_id,
            request_id=context.request_id,
            correlation_id=context.correlation_id,
            sender="coordinator",
            receiver="admission_decision",
            message_type="task_assignment",
            payload={
                "service_request": self.request,
                "analyst_assessment": self.analyst,
                "resource_assessment": self.resource,
                "sla_policy": self.policy,
                "decision_id": "DEC-004",
            },
            timestamp_s=15.0,
        )
        response = self.agent.handle(
            message,
            context,
            response_message_id="MSG-002",
            timestamp_s=15.0,
        )
        self.assertEqual(response["sender"], "admission_decision")
        self.assertEqual(response["receiver"], "coordinator")
        self.assertEqual(
            response["payload"]["decision"], "admit"
        )


if __name__ == "__main__":
    unittest.main()
