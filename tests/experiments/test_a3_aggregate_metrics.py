import unittest

from slice_verifier.evaluation.metrics import (
    calculate_run_metrics,
    aggregate_run_metrics,
)


class TestA3AggregateMetrics(unittest.TestCase):

    def test_mixed_evaluated_and_unevaluated_requests(self):
        records = [
            {"request_id": "A3-001", "decision": "admit",
             "solver_status": "optimal"},
            {"request_id": "A3-002", "decision": "reject",
             "solver_status": "optimal"},
            {"request_id": "A3-003", "decision": "not_evaluated",
             "solver_status": "solver_unavailable"},
        ]

        run = calculate_run_metrics(records)
        result = aggregate_run_metrics([run])

        self.assertEqual(result["total_requests"], 3)
        self.assertEqual(result["evaluated_request_count"], 2)
        self.assertEqual(result["not_evaluated_requests"], 1)
        self.assertEqual(result["admitted_requests"], 1)
        self.assertEqual(result["rejected_requests"], 1)
        self.assertEqual(result["overall_admission_ratio"], 0.5)
        self.assertAlmostEqual(result["evaluation_coverage"], 2 / 3)
        self.assertEqual(
            result["solver_status_counts"],
            {"optimal": 2, "solver_unavailable": 1},
        )

    def test_all_requests_unevaluated(self):
        records = [
            {"request_id": "A3-004", "decision": "not_evaluated",
             "solver_status": "solver_unavailable"}
        ]

        result = aggregate_run_metrics([calculate_run_metrics(records)])

        self.assertEqual(result["total_requests"], 1)
        self.assertEqual(result["evaluated_request_count"], 0)
        self.assertEqual(result["not_evaluated_requests"], 1)
        self.assertEqual(result["admitted_requests"], 0)
        self.assertEqual(result["rejected_requests"], 0)
        self.assertIsNone(result["overall_admission_ratio"])
        self.assertEqual(result["evaluation_coverage"], 0.0)

    def test_aggregation_across_five_seed_runs(self):
        runs = []

        for seed in range(42, 47):
            records = [
                {"request_id": "REQ-{}-1".format(seed),
                 "decision": "admit", "solver_status": "optimal"},
                {"request_id": "REQ-{}-2".format(seed),
                 "decision": "not_evaluated",
                 "solver_status": "solver_unavailable"},
            ]
            runs.append(calculate_run_metrics(records))

        result = aggregate_run_metrics(runs)

        self.assertEqual(result["total_requests"], 10)
        self.assertEqual(result["evaluated_request_count"], 5)
        self.assertEqual(result["not_evaluated_requests"], 5)
        self.assertEqual(result["admitted_requests"], 5)
        self.assertEqual(result["rejected_requests"], 0)
        self.assertEqual(result["overall_admission_ratio"], 1.0)
        self.assertEqual(result["evaluation_coverage"], 0.5)


if __name__ == "__main__":
    unittest.main()
