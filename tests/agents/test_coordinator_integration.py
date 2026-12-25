"""Controlled end-to-end tests for the six-agent Coordinator workflow."""

import unittest

from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.coordinator_agent import CoordinatorAgent


class FakeAnalyst:
    def __init__(self):
        self.calls = 0

    def analyse(self, service_request, sla_policy):
        self.calls += 1
        return {
            "request_id": service_request["request_id"],
            "policy_id": sla_policy["policy_id"],
            "sla_compatible": True,
        }


class FakeResourceAssessor:
    def __init__(self):
        self.calls = 0

    def assess(self, service_request, capacity_snapshot):
        self.calls += 1
        return {
            "request_id": service_request["request_id"],
            "resource_feasible": True,
        }


class FakeAdmissionDecision:
    def __init__(self, decisions=None):
        self.decisions = list(decisions or ["admit"])
        self.calls = 0
        self.received_decision_ids = []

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
        self.calls += 1
        self.received_decision_ids.append(decision_id)

        decision = self.decisions.pop(0) if self.decisions else "admit"

        result = {
            "decision": decision,
            "decision_reason": "Controlled integration-test proposal",
        }

        if decision == "counter_offer":
            result["counter_offer"] = {
                "bandwidth_mbps": 80,
                "latency_requirement_ms": 60,
                "reliability_requirement": 0.99,
            }

        return result


class FakeNegotiation:
    def __init__(self, outcome="accepted"):
        self.outcome = outcome
        self.calls = 0

    def process(self, payload, context):
        self.calls += 1
        return {
            "outcome": self.outcome,
            "negotiation_record": {
                "negotiation_id": payload["negotiation_id"],
                "tenant_response": payload["tenant_response"],
            },
            "resource_reservation_performed": False,
        }


class FakeVerifier:
    def __init__(self, results=None):
        self.results = list(results or [True])
        self.calls = 0
        self.received_verification_ids = []

    def process(self, payload, context):
        self.calls += 1
        self.received_verification_ids.append(
            payload["verification_id"]
        )

        passed = (
            self.results.pop(0) if len(self.results) > 1
            else self.results[0]
        )

        return {
            "verification_id": payload["verification_id"],
            "request_id": payload["service_request"]["request_id"],
            "verification_passed": passed,
            "final_decision": "admit" if passed else "reject",
            "audit_record": {
                "verification_id": payload["verification_id"],
                "verification_passed": passed,
            },
            "performance_evidence_status": "unavailable",
            "resource_reservation_performed": False,
        }


class CoordinatorIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.analyst = FakeAnalyst()
        self.resource = FakeResourceAssessor()
        self.admission = FakeAdmissionDecision()
        self.negotiation = FakeNegotiation()
        self.verifier = FakeVerifier()

        self.coordinator = CoordinatorAgent(
            analyst=self.analyst,
            resource_assessor=self.resource,
            admission_decision=self.admission,
            negotiation=self.negotiation,
            verifier=self.verifier,
        )

        self.context = AgentContext(
            conversation_id="CONV-INT-001",
            request_id="REQ-INT-001",
            correlation_id="CORR-INT-001",
            timestamp_s=100.0,
        )

        self.request = {
            "request_id": "REQ-INT-001",
            "bandwidth_mbps": 100,
            "compute_vcpu": 4,
            "memory_gb": 8,
            "latency_requirement_ms": 50,
            "reliability_requirement": 0.99,
            "service_type": "eMBB",
            "isolation_level": "standard",
        }

        self.policy = {
            "policy_id": "POL-INT-001",
            "service_type": "eMBB",
        }

        self.capacity = {
            "capacity_snapshot_id": "CAP-INT-001",
            "available_bandwidth_mbps": 500,
        }

    def run_workflow(self, **kwargs):
        return self.coordinator.coordinate(
            service_request=self.request,
            sla_policy=self.policy,
            capacity_snapshot=self.capacity,
            decision_id="DEC-INT-001",
            verification_id="VER-INT-001",
            context=self.context,
            **kwargs
        )

    def test_admission_is_independently_verified(self):
        result = self.run_workflow()

        self.assertEqual(result["final_decision"], "admit")
        self.assertEqual(self.analyst.calls, 1)
        self.assertEqual(self.resource.calls, 1)
        self.assertEqual(self.admission.calls, 1)
        self.assertEqual(self.verifier.calls, 1)

    def test_rejection_does_not_call_verifier(self):
        self.admission = FakeAdmissionDecision(["reject"])
        self.coordinator.admission_decision = self.admission

        result = self.run_workflow()

        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(self.verifier.calls, 0)

    def test_pending_counter_offer_preserves_negotiation(self):
        self.admission = FakeAdmissionDecision(["counter_offer"])
        self.negotiation = FakeNegotiation("pending")
        self.coordinator.admission_decision = self.admission
        self.coordinator.negotiation = self.negotiation

        result = self.run_workflow(
            tenant_response="pending",
            negotiation_id="NEG-INT-001",
        )

        self.assertEqual(result["final_decision"], "pending")
        self.assertIsNotNone(result["negotiation"])
        self.assertEqual(self.verifier.calls, 0)

    def test_rejected_counter_offer_preserves_negotiation(self):
        self.admission = FakeAdmissionDecision(["counter_offer"])
        self.negotiation = FakeNegotiation("rejected")
        self.coordinator.admission_decision = self.admission
        self.coordinator.negotiation = self.negotiation

        result = self.run_workflow(
            tenant_response="rejected",
            negotiation_id="NEG-INT-002",
        )

        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(
            result["negotiation"]["outcome"], "rejected"
        )
        self.assertEqual(self.verifier.calls, 0)

    def test_accepted_counter_offer_is_verified_and_preserved(self):
        self.admission = FakeAdmissionDecision(["counter_offer"])
        self.negotiation = FakeNegotiation("accepted")
        self.coordinator.admission_decision = self.admission
        self.coordinator.negotiation = self.negotiation

        result = self.run_workflow(
            tenant_response="accepted",
            negotiation_id="NEG-INT-003",
        )

        self.assertEqual(result["final_decision"], "admit")
        self.assertEqual(
            result["negotiation"]["outcome"], "accepted"
        )
        self.assertEqual(self.verifier.calls, 1)

    def test_verification_failure_triggers_genuine_reconsideration(self):
        self.verifier = FakeVerifier([False, True])
        self.coordinator.verifier = self.verifier

        result = self.run_workflow()

        self.assertEqual(result["final_decision"], "admit")
        self.assertEqual(result["reconsiderations"], 1)
        self.assertEqual(self.analyst.calls, 2)
        self.assertEqual(self.resource.calls, 2)
        self.assertEqual(self.admission.calls, 2)
        self.assertEqual(self.verifier.calls, 2)
        self.assertEqual(
            self.admission.received_decision_ids,
            ["DEC-INT-001", "DEC-INT-001-R1"],
        )
        self.assertEqual(
            self.verifier.received_verification_ids,
            ["VER-INT-001", "VER-INT-001-R1"],
        )

    def test_persistent_verification_failure_rejects(self):
        self.verifier = FakeVerifier([False, False])
        self.coordinator.verifier = self.verifier

        result = self.run_workflow()

        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["reconsiderations"], 1)
        self.assertEqual(self.verifier.calls, 2)

    def test_reconsidered_rejection_cannot_be_overridden(self):
        self.verifier = FakeVerifier([False, True])
        self.admission = FakeAdmissionDecision(["admit", "reject"])
        self.coordinator.verifier = self.verifier
        self.coordinator.admission_decision = self.admission

        result = self.run_workflow()

        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(result["reconsiderations"], 1)
        self.assertEqual(self.verifier.calls, 1)

    def test_no_resource_reservation_is_performed(self):
        result = self.run_workflow()

        self.assertFalse(result["resource_reservation_performed"])

    def test_performance_evidence_remains_unavailable(self):
        result = self.run_workflow()

        self.assertEqual(
            result["performance_evidence_status"], "unavailable"
        )


if __name__ == "__main__":
    unittest.main()
