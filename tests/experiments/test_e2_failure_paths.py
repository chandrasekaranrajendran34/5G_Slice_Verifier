import unittest
from unittest.mock import patch

from slice_verifier.experiments.workload_context import WorkloadContext
from slice_verifier.experiments.e2_method_registry import build_e2_method_registry


class TestE2FailurePaths(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        workload = WorkloadContext.load("data/generated", 42, 300)
        cls.item = list(workload.iter_requests())[0]

    def forced_verification_failure(self, payload, context):
        return {
            "verification_id": payload.get("verification_id"),
            "request_id": payload["service_request"]["request_id"],
            "verification_passed": False,
            "final_decision": "reject",
            "verification_result": {
                "verification_passed": False,
                "verification_scope": "resource_and_policy_compatibility_only",
                "resource_feasibility": False,
                "sla_policy_compatibility": True,
                "performance_evidence_status": "unavailable",
                "checks": {},
                "violated_constraints": ["TEST_FORCED_VERIFICATION_FAILURE"],
                "verification_reason": "Controlled test failure.",
            },
            "audit_record": {
                "verification_passed": False,
                "violated_constraints": ["TEST_FORCED_VERIFICATION_FAILURE"],
            },
            "performance_evidence_status": "unavailable",
            "resource_reservation_performed": False,
        }

    def test_all_arms_fail_closed_when_verifier_fails(self):
        with patch(
            "slice_verifier.agents.verifier_agent.VerifierAgent.process",
            new=self.forced_verification_failure,
        ):
            registry = build_e2_method_registry()

            for arm_id in ("B1", "B2", "B3"):
                with self.subTest(arm=arm_id):
                    result = registry[arm_id]()(self.item)

                    self.assertEqual(result["final_decision"], "reject")
                    self.assertFalse(result["verification_passed"])
                    self.assertIsNotNone(result["verification_result"])
                    self.assertIsNotNone(result["audit_record"])
                    self.assertFalse(result["resource_reservation_performed"])
                    self.assertEqual(
                        result["performance_evidence_status"],
                        "unavailable",
                    )

    def test_failure_evidence_is_preserved(self):
        with patch(
            "slice_verifier.agents.verifier_agent.VerifierAgent.process",
            new=self.forced_verification_failure,
        ):
            result = build_e2_method_registry()["B1"]()(self.item)

        evidence = result["verification_result"]
        self.assertIn(
            "TEST_FORCED_VERIFICATION_FAILURE",
            evidence["violated_constraints"],
        )


if __name__ == "__main__":
    unittest.main()
