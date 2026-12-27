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


    def _run_counter_offer_case(self, tenant_response, invalid=False):
        class TrackingVerifier:
            def __init__(self):
                self.called = False

            def process(self, payload, context):
                self.called = True
                return {"verification_passed": True, "decision": "admit"}

        class TestAdmissionAgent(AdmissionAgent):
            def decide(self, *args, **kwargs):
                result = super().decide(*args, **kwargs)
                if invalid:
                    result["counter_offer"]["bandwidth_mbps"] = 40
                return result

        from slice_verifier.agents.agent_base import AgentContext

        verifier = TrackingVerifier()
        coordinator = CoordinatorAgent(
            analyst=ProviderAgent(),
            resource_assessor=ResourceAgent(),
            admission_decision=TestAdmissionAgent(),
            negotiation=ProviderNegotiationAdapter(
                ProviderNegotiationAgent()
            ),
            verifier=verifier,
        )

        context = AgentContext(
            conversation_id="CONV-NEGATIVE-001",
            request_id="REQ-NEGATIVE-001",
            correlation_id="CORR-NEGATIVE-001",
            timestamp_s=100.0,
        )

        result = coordinator.coordinate(
            service_request={
                "request_id": "REQ-NEGATIVE-001",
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
            decision_id="DEC-NEGATIVE-001",
            verification_id="VER-NEGATIVE-001",
            context=context,
            tenant_response=tenant_response,
            negotiation_id="NEG-NEGATIVE-001",
            event_timestamp_s=100.0,
        )

        return result, verifier

    def test_rejected_counter_offer_does_not_reach_verifier(self):
        result, verifier = self._run_counter_offer_case("rejected")

        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(verifier.called)
        self.assertFalse(result["resource_reservation_performed"])

    def test_invalid_counter_offer_fails_closed(self):
        result, verifier = self._run_counter_offer_case(
            "accepted", invalid=True
        )

        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(verifier.called)
        self.assertFalse(result["negotiation"]["validation_passed"])
        self.assertFalse(result["resource_reservation_performed"])


    def _run_verification_failure_case(self, verification_results):
        class TrackingVerifier:
            def __init__(self, results):
                self.results = list(results)
                self.calls = 0

            def process(self, payload, context):
                self.calls += 1
                passed = self.results.pop(0)
                return {
                    "verification_passed": passed,
                    "decision": "admit" if passed else "reject",
                }

        from slice_verifier.agents.agent_base import AgentContext

        verifier = TrackingVerifier(verification_results)
        coordinator = CoordinatorAgent(
            analyst=ProviderAgent(),
            resource_assessor=ResourceAgent(),
            admission_decision=type(
                "DirectAdmissionAgent",
                (),
                {
                    "decide": lambda self, service_request,
                    analyst_assessment, resource_assessment, sla_policy,
                    decision_id, timestamp_s, decision_latency_ms=0.0: {
                        "decision": "admit",
                        "reason": "Verification lifecycle test",
                        "decision_id": decision_id,
                        "timestamp_s": timestamp_s,
                    },
                },
            )(),
            negotiation=ProviderNegotiationAdapter(
                ProviderNegotiationAgent()
            ),
            verifier=verifier,
        )

        context = AgentContext(
            conversation_id="CONV-VERIFY-001",
            request_id="REQ-VERIFY-001",
            correlation_id="CORR-VERIFY-001",
            timestamp_s=100.0,
        )

        result = coordinator.coordinate(
            service_request={
                "request_id": "REQ-VERIFY-001",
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
            decision_id="DEC-VERIFY-001",
            verification_id="VER-VERIFY-001",
            context=context,
            tenant_response="pending",
            negotiation_id="NEG-VERIFY-001",
            event_timestamp_s=100.0,
        )

        return result, verifier

    def test_verification_failure_triggers_one_reconsideration(self):
        result, verifier = self._run_verification_failure_case(
            [False, True]
        )

        self.assertEqual(verifier.calls, 2)
        self.assertEqual(result["reconsiderations"], 1)
        self.assertEqual(result["final_decision"], "admit")
        self.assertTrue(result["verification_passed"])
        self.assertFalse(result["resource_reservation_performed"])

    def test_second_verification_failure_rejects_request(self):
        result, verifier = self._run_verification_failure_case(
            [False, False]
        )

        self.assertEqual(verifier.calls, 2)
        self.assertEqual(result["reconsiderations"], 1)
        self.assertEqual(result["final_decision"], "reject")
        self.assertFalse(result["verification_passed"])
        self.assertFalse(result["resource_reservation_performed"])


if __name__ == "__main__":
    unittest.main()
