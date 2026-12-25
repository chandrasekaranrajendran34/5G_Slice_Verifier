import unittest

from slice_verifier.agents.coordinator_agent import CoordinatorAgent
from slice_verifier.agents.provider_negotiation_adapter import (
    ProviderNegotiationAdapter,
)


class ProviderAgent:
    def analyse(self, service_request, sla_policy):
        return {
            "intent_summary": "Synthetic service request",
            "service_type": service_request.get("service_type", "eMBB"),
        }


class ResourceAgent:
    def assess(self, service_request, capacity_snapshot):
        return {"feasible": True}


class AdmissionAgent:
    def decide(
        self,
        service_request,
        analyst_assessment,
        resource_assessment,
        sla_policy,
        decision_id,
        timestamp_s,
        decision_latency_ms=0.0,
    ):
        return {
            "decision": "counter_offer",
            "reason": "Negotiation required",
            "counter_offer": {
                "bandwidth_mbps": 80,
                "compute_vcpu": 8,
                "memory_gb": 16,
                "latency_requirement_ms": 21,
                "reliability_requirement": 0.99,
                "isolation_level": "standard",
            },
            "decision_id": decision_id,
            "timestamp_s": timestamp_s,
        }


class ProviderNegotiationAgent:
    def __init__(self):
        self.called = False

    def propose(self, service_request, sla_policy, resource_assessment):
        self.called = True
        return {
            "decision": "counter_offer",
            "reason": "Integration test structured counter-offer",
            "counter_offer": {
                "bandwidth_mbps": 80,
                "compute_vcpu": 8,
                "memory_gb": 16,
                "latency_requirement_ms": 21,
                "reliability_requirement": 0.99,
                "isolation_level": "standard",
            },
            "counter_offer_validation_passed": True,
            "counter_offer_validation": {"valid": True, "errors": []},
            "provider": "test",
            "model": "test",
            "usage": {},
            "evidence": {},
        }


class TestProviderCoordinatorIntegration(unittest.TestCase):
    def test_coordinator_accepts_provider_negotiation_dependency(self):
        adapter = ProviderNegotiationAdapter(ProviderNegotiationAgent())

        coordinator = CoordinatorAgent(
            analyst=ProviderAgent(),
            resource_assessor=ResourceAgent(),
            admission_decision=AdmissionAgent(),
            negotiation=adapter,
        )

        self.assertIs(coordinator.negotiation, adapter)
        self.assertTrue(callable(coordinator.negotiation.process))


    def test_coordinator_invokes_provider_negotiation(self):
        provider = ProviderNegotiationAgent()
        adapter = ProviderNegotiationAdapter(provider)

        coordinator = CoordinatorAgent(
            analyst=ProviderAgent(),
            resource_assessor=ResourceAgent(),
            admission_decision=AdmissionAgent(),
            negotiation=adapter,
        )

        from slice_verifier.agents.agent_base import AgentContext

        context = AgentContext(
            conversation_id="CONV-001",
            request_id="REQ-001",
            correlation_id="CORR-001",
            timestamp_s=100.0,
        )

        result = coordinator.coordinate(
            service_request={
                "request_id": "REQ-001",
                "service_type": "eMBB",
                "bandwidth_mbps": 100,
            },
            sla_policy={
                "counter_offer_allowed": True,
                "maximum_bandwidth_reduction_percent": 30,
                "minimum_bandwidth_mbps": 50,
                "maximum_compute_vcpu": 16,
                "maximum_memory_gb": 32,
                "maximum_latency_relaxation_percent": 20,
                "minimum_reliability": 0.98,
                "allowed_isolation_levels": ["standard"],
            },
            capacity_snapshot={
                "available_bandwidth_mbps": 500,
                "available_compute_vcpu": 32,
                "available_memory_gb": 128,
            },
            decision_id="DEC-001",
            verification_id="VER-001",
            context=context,
            tenant_response="pending",
            negotiation_id="NEG-001",
            event_timestamp_s=100.0,
        )

        self.assertTrue(provider.called)
        self.assertIsInstance(result, dict)
        self.assertIn("final_decision", result)
        self.assertIn("negotiation", result)
        self.assertFalse(result["resource_reservation_performed"])


    def test_accepted_counter_offer_reaches_verifier(self):
        class TrackingVerifier:
            def __init__(self):
                self.called = False

            def process(self, payload, context):
                self.called = True
                return {
                    "verification_passed": True,
                    "decision": "admit",
                }

        verifier = TrackingVerifier()
        coordinator = CoordinatorAgent(
            analyst=ProviderAgent(),
            resource_assessor=ResourceAgent(),
            admission_decision=AdmissionAgent(),
            negotiation=ProviderNegotiationAdapter(
                ProviderNegotiationAgent()
            ),
            verifier=verifier,
        )

        from slice_verifier.agents.agent_base import AgentContext

        context = AgentContext(
            conversation_id="CONV-ACCEPT-001",
            request_id="REQ-ACCEPT-001",
            correlation_id="CORR-ACCEPT-001",
            timestamp_s=100.0,
        )

        result = coordinator.coordinate(
            service_request={
                "request_id": "REQ-ACCEPT-001",
                "service_type": "eMBB",
                "bandwidth_mbps": 100,
                "compute_vcpu": 12,
                "memory_gb": 24,
                "latency_requirement_ms": 20,
                "reliability_requirement": 0.99,
                "isolation_level": "standard",
            },
            sla_policy={
                "counter_offer_allowed": True,
                "maximum_bandwidth_reduction_percent": 30,
                "minimum_bandwidth_mbps": 50,
                "maximum_compute_vcpu": 16,
                "maximum_memory_gb": 32,
                "maximum_latency_relaxation_percent": 20,
                "minimum_reliability": 0.98,
                "allowed_isolation_levels": ["standard"],
            },
            capacity_snapshot={
                "available_bandwidth_mbps": 500,
                "available_compute_vcpu": 32,
                "available_memory_gb": 128,
            },
            decision_id="DEC-ACCEPT-001",
            verification_id="VER-ACCEPT-001",
            context=context,
            tenant_response="accepted",
            negotiation_id="NEG-ACCEPT-001",
            event_timestamp_s=100.0,
        )

        self.assertTrue(verifier.called)
        self.assertTrue(result["verification_passed"])
        self.assertEqual(result["final_decision"], "admit")
        self.assertFalse(result["resource_reservation_performed"])


if __name__ == "__main__":
    unittest.main()
