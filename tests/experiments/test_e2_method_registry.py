import unittest

from slice_verifier.experiments.workload_context import WorkloadContext
from slice_verifier.experiments.e2_method_registry import (
    build_e2_method_registry,
    B1SingleAgentMethod,
    B2MultiAgentMethod,
    B3HierarchicalMethod,
)


class TestE2MethodRegistry(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        workload = WorkloadContext.load(
            data_root="data/generated",
            seed=42,
            expected_requests=300,
        )
        cls.item = list(workload.iter_requests())[0]

    def setUp(self):
        self.registry = build_e2_method_registry()

    def test_registry_contains_three_arms(self):
        self.assertEqual(
            sorted(self.registry.keys()),
            ["B1", "B2", "B3"],
        )

    def test_registry_factories_create_distinct_methods(self):
        expected = {
            "B1": B1SingleAgentMethod,
            "B2": B2MultiAgentMethod,
            "B3": B3HierarchicalMethod,
        }
        for arm_id, method_class in expected.items():
            with self.subTest(arm=arm_id):
                self.assertIsInstance(
                    self.registry[arm_id](),
                    method_class,
                )

    def test_all_arms_produce_required_record_fields(self):
        required = {
            "request_id",
            "seed",
            "arm_id",
            "proposed_decision",
            "decision",
            "final_decision",
            "verification_passed",
            "resource_reservation_performed",
            "performance_evidence_status",
        }

        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)
                self.assertTrue(required.issubset(result.keys()))
                self.assertEqual(result["arm_id"], arm_id)
                self.assertEqual(
                    result["request_id"],
                    self.item["request"]["request_id"],
                )

    def test_all_arms_do_not_reserve_resources(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)
                self.assertIs(
                    result["resource_reservation_performed"],
                    False,
                )

    def test_all_arms_mark_performance_evidence_unavailable(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)
                self.assertEqual(
                    result["performance_evidence_status"],
                    "unavailable",
                )

    def test_provider_usage_is_recorded(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)
                usage = result["usage"]
                self.assertIsInstance(usage, dict)
                self.assertIn("llm_calls", usage)
                self.assertGreater(usage["llm_calls"], 0)
                self.assertIn("total_tokens", usage)

    def test_batch_execution_returns_one_record_per_item(self):
        items = [self.item]
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                method = self.registry[arm_id]()
                records = method.run_batch(items)
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["arm_id"], arm_id)

    def test_successful_admission_has_verification_evidence(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)

                if result["final_decision"] == "admit":
                    self.assertTrue(result["verification_passed"])
                    self.assertIsNotNone(result["verification_result"])

    def test_records_identify_mock_provider(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                result = self.registry[arm_id]()(self.item)
                self.assertEqual(result["provider"], "mock")
                self.assertEqual(
                    result["model"],
                    "deterministic-mock-v1",
                )


    def test_provider_usage_does_not_accumulate_between_requests(self):
        for arm_id in ("B1", "B2", "B3"):
            with self.subTest(arm=arm_id):
                method = self.registry[arm_id]()

                first = method(self.item)
                second = method(self.item)

                self.assertGreater(first["usage"]["llm_calls"], 0)
                self.assertEqual(
                    second["usage"],
                    first["usage"],
                    "Usage accumulated across requests for {}".format(arm_id),
                )

if __name__ == "__main__":
    unittest.main()
