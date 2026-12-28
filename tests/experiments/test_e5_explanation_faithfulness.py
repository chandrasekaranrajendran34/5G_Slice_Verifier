import unittest

from slice_verifier.experiments.e5_method_registry import (
    E5ExplanationMethod,
    build_e5_method_registry,
)


class FakeBaseMethod:

    def __init__(self, decision="admit", verified=True):
        self.decision = decision
        self.verified = verified

    def __call__(self, item):
        return {
            "request_id": item.get("request_id", "R1"),
            "seed": item.get("seed", 42),
            "final_decision": self.decision,
            "decision": self.decision,
            "verification_passed": self.verified,
            "verification_result": {"passed": self.verified},
            "audit_record": {"audit_id": "AUDIT-1"},
            "resource_reservation_performed": False,
        }


class TestE5ExplanationFaithfulness(unittest.TestCase):

    def test_registry_has_two_arms(self):
        registry = build_e5_method_registry()
        self.assertEqual(set(registry), {"E5-A", "E5-B"})

    def test_baseline_has_no_explanation(self):
        method = E5ExplanationMethod(
            "E5-A",
            False,
            base_method=FakeBaseMethod(),
        )
        result = method({"request_id": "R1"})

        self.assertIsNone(result["explanation"])
        self.assertIsNone(result["explanation_metrics"])

    def test_grounded_explanation_has_supported_claims(self):
        method = E5ExplanationMethod(
            "E5-B",
            True,
            base_method=FakeBaseMethod(),
        )
        result = method({"request_id": "R1"})
        metrics = result["explanation_metrics"]

        self.assertEqual(metrics["unsupported_claim_count"], 0)
        self.assertEqual(metrics["evidence_coverage"], 1.0)

    def test_explanation_does_not_change_decision(self):
        item = {"request_id": "R1"}

        baseline = E5ExplanationMethod(
            "E5-A",
            False,
            base_method=FakeBaseMethod("admit", True),
        )(item)

        explained = E5ExplanationMethod(
            "E5-B",
            True,
            base_method=FakeBaseMethod("admit", True),
        )(item)

        self.assertEqual(
            baseline["final_decision"],
            explained["final_decision"],
        )

    def test_failed_verification_and_admit_is_flagged(self):
        method = E5ExplanationMethod(
            "E5-B",
            True,
            base_method=FakeBaseMethod("admit", False),
        )
        result = method({"request_id": "R1"})

        self.assertEqual(
            result["explanation_metrics"]["contradiction_count"],
            1,
        )

    def test_rejection_explanation(self):
        method = E5ExplanationMethod(
            "E5-B",
            True,
            base_method=FakeBaseMethod("reject", None),
        )
        result = method({"request_id": "R2"})

        self.assertEqual(result["final_decision"], "reject")
        self.assertEqual(
            result["explanation_metrics"]["unsupported_claim_count"],
            0,
        )

    def test_no_resource_reservation(self):
        method = E5ExplanationMethod(
            "E5-B",
            True,
            base_method=FakeBaseMethod(),
        )
        result = method({"request_id": "R1"})

        self.assertFalse(result["resource_reservation_performed"])



    def test_default_pipeline_provider_usage_isolated_between_requests(self):
        import copy
        from tests.experiments.test_e2_b2_negotiation import (
            TestE2B2Negotiation,
        )

        fixture = TestE2B2Negotiation()
        fixture.setUp()
        item = copy.deepcopy(fixture.item)

        for arm_id in ("E5-A", "E5-B"):
            with self.subTest(arm=arm_id):
                method = build_e5_method_registry()[arm_id]()

                first = method(copy.deepcopy(item))
                second = method(copy.deepcopy(item))

                self.assertGreater(first["usage"]["llm_calls"], 0)
                self.assertGreater(first["usage"]["total_tokens"], 0)
                self.assertEqual(second["usage"], first["usage"])

if __name__ == "__main__":
    unittest.main()
