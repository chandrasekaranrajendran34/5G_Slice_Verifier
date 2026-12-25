import unittest

from slice_verifier.evaluation.metrics import calculate_run_metrics


class TestNotEvaluatedMetrics(unittest.TestCase):

    def test_mixed_evaluated_and_unevaluated_requests(self):
        records = [
            {"request_id": "R1", "decision": "admit"},
            {"request_id": "R2", "decision": "reject"},
            {
                "request_id": "R3",
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
            },
        ]

        metrics = calculate_run_metrics(records)

        self.assertEqual(metrics["request_count"], 3)
        self.assertEqual(metrics["evaluated_request_count"], 2)
        self.assertEqual(metrics["not_evaluated_requests"], 1)
        self.assertEqual(metrics["admitted_requests"], 1)
        self.assertEqual(metrics["rejected_requests"], 1)
        self.assertEqual(metrics["admission_ratio"], 0.5)
        self.assertEqual(metrics["rejection_rate"], 0.5)

    def test_all_requests_unevaluated(self):
        records = [
            {
                "request_id": "R1",
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
            },
            {
                "request_id": "R2",
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
            },
        ]

        metrics = calculate_run_metrics(records)

        self.assertEqual(metrics["request_count"], 2)
        self.assertEqual(metrics["evaluated_request_count"], 0)
        self.assertEqual(metrics["not_evaluated_requests"], 2)
        self.assertIsNone(metrics["admission_ratio"])
        self.assertIsNone(metrics["rejection_rate"])
        self.assertIsNone(metrics["counter_offer_rate"])

    def test_existing_decisions_keep_previous_rates(self):
        records = [
            {"request_id": "R1", "decision": "admit"},
            {"request_id": "R2", "decision": "reject"},
            {"request_id": "R3", "decision": "counter_offer"},
        ]

        metrics = calculate_run_metrics(records)

        self.assertEqual(metrics["evaluated_request_count"], 3)
        self.assertEqual(metrics["not_evaluated_requests"], 0)
        self.assertAlmostEqual(metrics["admission_ratio"], 1 / 3)
        self.assertAlmostEqual(metrics["rejection_rate"], 1 / 3)
        self.assertAlmostEqual(metrics["counter_offer_rate"], 1 / 3)


if __name__ == "__main__":
    unittest.main()
