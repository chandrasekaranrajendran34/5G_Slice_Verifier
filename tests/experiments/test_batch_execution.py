import unittest

from slice_verifier.experiments.batch_execution import (
    validate_batch_records,
)


class TestBatchExecution(unittest.TestCase):

    def setUp(self):
        self.workload = [
            {
                "request": {"request_id": "R1"},
                "seed": 42,
            },
            {
                "request": {"request_id": "R2"},
                "seed": 42,
            },
        ]

        self.records = [
            {
                "request_id": "R1",
                "seed": 42,
                "arm_id": "A1",
                "decision": "admit",
                "decision_latency_ms": 1.5,
                "performance_evidence_status": "unavailable",
            },
            {
                "request_id": "R2",
                "seed": 42,
                "arm_id": "A1",
                "decision": "reject",
                "decision_latency_ms": None,
                "performance_evidence_status": "unavailable",
            },
        ]

    def validate(self, records=None, workload=None, arm="A1"):
        return validate_batch_records(
            self.records if records is None else records,
            self.workload if workload is None else workload,
            arm,
            42,
        )

    def test_valid_batch(self):
        result = self.validate()
        self.assertEqual(len(result), 2)

    def test_original_records_preserved(self):
        self.assertIs(self.validate(), self.records)

    def test_none_latency_preserved(self):
        result = self.validate()
        self.assertIsNone(result[1]["decision_latency_ms"])

    def test_missing_record_rejected(self):
        with self.assertRaisesRegex(ValueError, "count"):
            self.validate(records=self.records[:1])

    def test_duplicate_record_rejected(self):
        duplicate = [self.records[0], dict(self.records[0])]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.validate(records=duplicate)

    def test_unknown_request_id_rejected(self):
        records = [dict(r) for r in self.records]
        records[1]["request_id"] = "UNKNOWN"

        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.validate(records=records)

    def test_wrong_seed_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["seed"] = 43

        with self.assertRaisesRegex(ValueError, "seed mismatch"):
            self.validate(records=records)

    def test_wrong_arm_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["arm_id"] = "A2"

        with self.assertRaisesRegex(ValueError, "arm_id mismatch"):
            self.validate(records=records)

    def test_invalid_decision_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["decision"] = "unknown"

        with self.assertRaisesRegex(ValueError, "Invalid decision"):
            self.validate(records=records)

    def test_negative_latency_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["decision_latency_ms"] = -1

        with self.assertRaisesRegex(ValueError, "latency"):
            self.validate(records=records)

    def test_boolean_latency_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["decision_latency_ms"] = True

        with self.assertRaisesRegex(ValueError, "latency"):
            self.validate(records=records)

    def test_infinite_latency_rejected(self):
        records = [dict(r) for r in self.records]
        records[0]["decision_latency_ms"] = float("inf")

        with self.assertRaisesRegex(ValueError, "latency"):
            self.validate(records=records)

    def test_a3_not_evaluated_accepted(self):
        records = [
            {
                "request_id": "R1",
                "seed": 42,
                "arm_id": "A3",
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
                "decision_latency_ms": None,
            },
            {
                "request_id": "R2",
                "seed": 42,
                "arm_id": "A3",
                "decision": "not_evaluated",
                "solver_status": "solver_unavailable",
                "decision_latency_ms": None,
            },
        ]

        result = self.validate(records=records, arm="A3")
        self.assertEqual(result[0]["decision"], "not_evaluated")

    def test_not_evaluated_rejected_for_other_arm(self):
        records = [dict(r) for r in self.records]
        records[0].update({
            "decision": "not_evaluated",
            "solver_status": "solver_unavailable",
        })

        with self.assertRaisesRegex(ValueError, "not_evaluated"):
            self.validate(records=records)

    def test_a3_not_evaluated_requires_solver_status(self):
        records = [
            {
                "request_id": "R1",
                "seed": 42,
                "arm_id": "A3",
                "decision": "not_evaluated",
            },
            {
                "request_id": "R2",
                "seed": 42,
                "arm_id": "A3",
                "decision": "reject",
            },
        ]

        with self.assertRaisesRegex(ValueError, "solver_status"):
            self.validate(records=records, arm="A3")

    def test_duplicate_input_ids_rejected(self):
        workload = [self.workload[0], self.workload[0]]

        with self.assertRaisesRegex(ValueError, "input workload"):
            self.validate(workload=workload)

    def test_wrong_input_seed_rejected(self):
        workload = [dict(item) for item in self.workload]
        workload[0] = {
            "request": workload[0]["request"],
            "seed": 43,
        }

        with self.assertRaisesRegex(ValueError, "Workload seed"):
            self.validate(workload=workload)


if __name__ == "__main__":
    unittest.main()
