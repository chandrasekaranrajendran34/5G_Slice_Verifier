import unittest
from unittest.mock import patch

from slice_verifier.experiments.workload_context import WorkloadContext
from slice_verifier.experiments.e2_method_registry import build_e2_method_registry


class TestE2RejectionPaths(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        workload = WorkloadContext.load("data/generated", 42, 300)
        cls.item = list(workload.iter_requests())[0]

    def rejected_proposal(self, service_request, analyst_assessment,
                          resource_assessment, sla_policy):
        return {
            "decision": "reject",
            "reason": "Controlled provider rejection test.",
            "llm_driven": True,
            "provider": "test",
            "model": "rejection-test",
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15,
                "llm_calls": 1,
            },
            "verification_required": True,
            "resource_reservation_performed": False,
        }

    def test_all_arms_respect_provider_rejection(self):
        with patch(
            "slice_verifier.agents.provider_admission_agent.ProviderAdmissionAgent.propose",
            new=self.rejected_proposal,
        ), patch(
            "slice_verifier.agents.verifier_agent.VerifierAgent.process"
        ) as verifier:
            registry = build_e2_method_registry()

            for arm_id in ("B1", "B2", "B3"):
                with self.subTest(arm=arm_id):
                    result = registry[arm_id]()(self.item)

                    self.assertEqual(result["final_decision"], "reject")
                    self.assertFalse(
                        result["resource_reservation_performed"]
                    )
                    self.assertEqual(
                        result["performance_evidence_status"],
                        "unavailable",
                    )

            verifier.assert_not_called()


if __name__ == "__main__":
    unittest.main()
