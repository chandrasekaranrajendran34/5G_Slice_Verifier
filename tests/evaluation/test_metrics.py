import unittest

from slice_verifier.evaluation.metrics import (
    aggregate_run_metrics,
    aggregate_values,
    calculate_run_metrics,
)


class TestRunMetrics(unittest.TestCase):

    def setUp(self):
        self.records = [
            {
                "decision": "admit",
                "sla_satisfied": True,
                "constraint_violation": False,
                "decision_latency_ms": 10,
                "resource_utilization": 0.5,
                "input_tokens": 20,
                "output_tokens": 10,
            },
            {
                "decision": "reject",
                "sla_satisfied": False,
                "constraint_violation": True,
                "decision_latency_ms": 20,
            },
            {
                "decision": "counter_offer",
            },
        ]

    def test_decision_counts(self):
        result = calculate_run_metrics(self.records)
        self.assertEqual(result["request_count"], 3)
        self.assertEqual(result["admitted_requests"], 1)
        self.assertEqual(result["rejected_requests"], 1)
        self.assertEqual(result["counter_offer_requests"], 1)

    def test_decision_rates(self):
        result = calculate_run_metrics(self.records)
        self.assertAlmostEqual(result["admission_ratio"], 1 / 3)
        self.assertAlmostEqual(result["rejection_rate"], 1 / 3)
        self.assertAlmostEqual(result["counter_offer_rate"], 1 / 3)

    def test_sla_uses_only_explicit_evidence(self):
        result = calculate_run_metrics(self.records)
        self.assertEqual(result["sla_evidence_count"], 2)
        self.assertAlmostEqual(result["sla_satisfaction"], 0.5)

    def test_missing_sla_evidence_is_unavailable(self):
        records = [{"decision": "admit"}]
        result = calculate_run_metrics(records)
        self.assertIsNone(result["sla_satisfaction"])
        self.assertEqual(result["sla_evidence_count"], 0)

    def test_latency_uses_measured_values_only(self):
        result = calculate_run_metrics(self.records)
        self.assertEqual(result["latency_measurement_count"], 2)
        self.assertEqual(result["mean_decision_latency_ms"], 15)

    def test_missing_utilization_is_unavailable(self):
        result = calculate_run_metrics([
            {"decision": "admit"}
        ])
        self.assertIsNone(result["mean_resource_utilization"])

    def test_invalid_decision_rejected(self):
        with self.assertRaises(ValueError):
            calculate_run_metrics([{"decision": "unknown"}])

    def test_empty_records_rejected(self):
        with self.assertRaises(ValueError):
            calculate_run_metrics([])


class TestAggregation(unittest.TestCase):

    def test_mean_and_standard_deviation(self):
        result = aggregate_values([1, 2, 3])
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["mean"], 2)
        self.assertAlmostEqual(result["standard_deviation"], 1)

    def test_five_seed_confidence_interval(self):
        result = aggregate_values([1, 2, 3, 4, 5])
        self.assertIsNotNone(result["confidence_interval"])
        self.assertLess(
            result["confidence_interval"][0],
            result["mean"],
        )
        self.assertGreater(
            result["confidence_interval"][1],
            result["mean"],
        )

    def test_missing_values_are_excluded(self):
        result = aggregate_values([1, None, 3])
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["mean"], 2)

    def test_insufficient_samples_have_no_ci(self):
        result = aggregate_values([5])
        self.assertIsNone(result["confidence_interval"])

    def test_aggregate_decision_and_token_totals(self):
        runs = [
            calculate_run_metrics([
                {
                    "decision": "admit",
                    "input_tokens": 20,
                    "output_tokens": 10,
                },
                {
                    "decision": "counter_offer",
                    "input_tokens": 30,
                    "output_tokens": 15,
                },
            ]),
            calculate_run_metrics([
                {
                    "decision": "reject",
                    "input_tokens": 40,
                    "output_tokens": 20,
                },
                {
                    "decision": "counter_offer",
                    "input_tokens": 10,
                    "output_tokens": 5,
                },
            ]),
        ]

        result = aggregate_run_metrics(runs)

        self.assertEqual(result["counter_offer_requests"], 2)
        self.assertEqual(result["admitted_requests"], 1)
        self.assertEqual(result["rejected_requests"], 1)
        self.assertEqual(result["total_input_tokens"], 100)
        self.assertEqual(result["total_output_tokens"], 50)
        self.assertEqual(result["token_measurement_count"], 4)
        self.assertEqual(result["total_requests"], 4)

    def test_aggregate_run_metrics(self):
        runs = [
            {"admission_ratio": 0.5, "sla_satisfaction": None},
            {"admission_ratio": 0.7, "sla_satisfaction": 0.9},
        ]
        result = aggregate_run_metrics(runs)
        self.assertAlmostEqual(
            result["admission_ratio"]["mean"], 0.6
        )
        self.assertEqual(result["sla_satisfaction"]["n"], 1)


if __name__ == "__main__":
    unittest.main()
