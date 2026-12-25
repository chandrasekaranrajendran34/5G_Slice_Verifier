import unittest

from slice_verifier.experiments.experiment_runner import ExperimentRunner


class SuccessfulBatchMethod:
    def run_batch(self, items):
        return [
            {
                "request_id": item["request"]["request_id"],
                "seed": item["seed"],
                "arm_id": "A1",
                "decision": "admit",
                "decision_latency_ms": None,
                "performance_evidence_status": "unavailable",
            }
            for item in items
        ]


class FailedBatchMethod:
    def run_batch(self, items):
        raise RuntimeError("controlled batch failure")


class InvalidBatchMethod:
    def run_batch(self, items):
        return []


class TestExperimentRunnerBatchHelper(unittest.TestCase):

    def setUp(self):
        self.runner = object.__new__(ExperimentRunner)
        self.items = [
            {"request": {"request_id": "R1"}, "seed": 42},
            {"request": {"request_id": "R2"}, "seed": 42},
        ]

    def test_successful_batch(self):
        records, errors, outcomes = self.runner._execute_batch(
            SuccessfulBatchMethod(), self.items, "A1", 42
        )

        self.assertEqual(len(records), 2)
        self.assertEqual(errors, [])
        self.assertEqual(
            outcomes,
            [("R1", "admit"), ("R2", "admit")],
        )

    def test_batch_failure_records_each_request(self):
        records, errors, outcomes = self.runner._execute_batch(
            FailedBatchMethod(), self.items, "A1", 42
        )

        self.assertEqual(records, [])
        self.assertEqual(len(errors), 2)
        self.assertEqual(
            [error["request_id"] for error in errors],
            ["R1", "R2"],
        )
        self.assertTrue(
            all(error["error_type"] == "RuntimeError" for error in errors)
        )
        self.assertEqual(
            outcomes,
            [("R1", "error"), ("R2", "error")],
        )

    def test_invalid_batch_records_entire_batch_as_failed(self):
        records, errors, outcomes = self.runner._execute_batch(
            InvalidBatchMethod(), self.items, "A1", 42
        )

        self.assertEqual(records, [])
        self.assertEqual(len(errors), 2)
        self.assertTrue(
            all(error["error_type"] == "ValueError" for error in errors)
        )
        self.assertEqual(
            outcomes,
            [("R1", "error"), ("R2", "error")],
        )

    def test_batch_does_not_modify_input_workload(self):
        original_ids = [
            item["request"]["request_id"] for item in self.items
        ]

        self.runner._execute_batch(
            SuccessfulBatchMethod(), self.items, "A1", 42
        )

        self.assertEqual(
            [item["request"]["request_id"] for item in self.items],
            original_ids,
        )


    def test_reversed_batch_output_is_reordered_to_workload_order(self):
        class ReversedBatchMethod:
            def run_batch(self, items):
                return [
                    {
                        "request_id": "R2",
                        "seed": 42,
                        "arm_id": "A1",
                        "decision": "reject",
                        "decision_latency_ms": None,
                    },
                    {
                        "request_id": "R1",
                        "seed": 42,
                        "arm_id": "A1",
                        "decision": "admit",
                        "decision_latency_ms": None,
                    },
                ]

        records, errors, outcomes = self.runner._execute_batch(
            ReversedBatchMethod(), self.items, "A1", 42
        )

        self.assertEqual(
            [record["request_id"] for record in records],
            ["R1", "R2"],
        )
        self.assertEqual(
            outcomes,
            [("R1", "admit"), ("R2", "reject")],
        )
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
