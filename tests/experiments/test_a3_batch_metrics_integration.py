import unittest

from slice_verifier.experiments.e1_method_registry import A3ArmAdapter
from slice_verifier.experiments.batch_execution import validate_batch_records
from slice_verifier.evaluation.metrics import (
    calculate_run_metrics,
    aggregate_run_metrics,
)


class SolverUnavailableScheduler:
    """Controlled test double; does not invoke a real solver."""

    def run(self, workload_items):
        return [
            {
                "request_id": item["request"]["request_id"],
                "seed": item["seed"],
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
                "performance_evidence_status": "unavailable",
            }
            for item in workload_items
        ]


class TestA3BatchMetricsIntegration(unittest.TestCase):

    def test_solver_unavailable_records_reach_aggregate_metrics(self):
        seed = 42
        workload = [
            {
                "seed": seed,
                "request": {"request_id": "A3-TEST-001"},
            },
            {
                "seed": seed,
                "request": {"request_id": "A3-TEST-002"},
            },
        ]

        adapter = A3ArmAdapter(scheduler=SolverUnavailableScheduler())
        records = adapter.run_batch(workload)

        validate_batch_records(records, workload, "A3", seed)

        self.assertEqual(len(records), 2)
        self.assertTrue(
            all(r["decision"] == "not_evaluated" for r in records)
        )
        self.assertTrue(
            all(r["solver_status"] == "solver_unavailable" for r in records)
        )

        run_metrics = calculate_run_metrics(records)
        aggregate = aggregate_run_metrics([run_metrics])

        self.assertEqual(aggregate["total_requests"], 2)
        self.assertEqual(aggregate["evaluated_request_count"], 0)
        self.assertEqual(aggregate["not_evaluated_requests"], 2)
        self.assertIsNone(aggregate["overall_admission_ratio"])
        self.assertEqual(aggregate["evaluation_coverage"], 0.0)
        self.assertEqual(
            aggregate["solver_status_counts"],
            {"solver_unavailable": 2},
        )


if __name__ == "__main__":
    unittest.main()
