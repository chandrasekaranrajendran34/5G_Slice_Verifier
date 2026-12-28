import unittest

from slice_verifier.experiments.batch_scheduler import BatchScheduler
from slice_verifier.experiments.workload_context import WorkloadContext


class TestBatchScheduler(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        context = WorkloadContext.load("data/generated", 42)
        cls.items = list(context.iter_requests())

    def test_all_requests_are_processed(self):
        records = BatchScheduler().run(self.items, "A1")
        self.assertEqual(len(records), 300)

    def test_scenarios_remain_separate(self):
        records = BatchScheduler().run(self.items, "A1")
        counts = {}

        for record in records:
            regime = record["capacity_regime"]
            counts[regime] = counts.get(regime, 0) + 1

        self.assertEqual(counts, {
            "normal": 100,
            "near_capacity": 100,
            "overloaded": 100,
        })

    def test_service_starts_at_decision_time(self):
        records = BatchScheduler().run(self.items, "A1")

        for record in records:
            if record["decision"] == "admit":
                self.assertEqual(
                    record["service_start_time_s"],
                    record["decision_time_s"],
                )

    def test_wait_is_nonnegative(self):
        records = BatchScheduler().run(self.items, "A1")

        for record in records:
            self.assertGreaterEqual(
                record["scheduling_wait_s"], 0
            )

    def test_performance_evidence_unavailable(self):
        records = BatchScheduler().run(self.items, "A1")

        self.assertTrue(all(
            r["performance_evidence_status"] == "unavailable"
            for r in records
        ))

    def test_greedy_and_weighted_policies_run(self):
        for policy in ("A2", "A4"):
            records = BatchScheduler().run(self.items, policy)
            self.assertEqual(len(records), 300)

    def test_canonical_verification_evidence_for_all_batch_arms(self):
        for policy in ("A1", "A2", "A4"):
            records = BatchScheduler().run(self.items, policy)

            self.assertEqual(len(records), 300)

            for record in records:
                self.assertEqual(
                    record["resource_feasibility"],
                    record["resource_feasible"],
                )
                self.assertEqual(
                    record["sla_policy_compatibility"],
                    record["sla_compatible"],
                )
                self.assertEqual(
                    record["verification_passed"],
                    (
                        record["resource_feasibility"]
                        and record["sla_policy_compatibility"]
                    ),
                )
                self.assertEqual(
                    record["decision"],
                    "admit" if record["verification_passed"] else "reject",
                )
                self.assertEqual(
                    record["verification_evidence_status"],
                    "available",
                )
                self.assertIsInstance(record["resource_checks"], dict)
                self.assertIsInstance(record["sla_policy_checks"], dict)
                self.assertIsInstance(
                    record["violated_constraints"], list
                )
                self.assertEqual(
                    record["performance_evidence_status"],
                    "unavailable",
                )

    def test_invalid_policy_rejected(self):
        with self.assertRaises(ValueError):
            BatchScheduler().run(self.items, "A3")


if __name__ == "__main__":
    unittest.main()
