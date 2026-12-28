import unittest
from unittest.mock import patch

from slice_verifier.experiments.e1_execution import E1BatchExecutor


def make_items(seed=42):
    return [
        {
            "request": {"request_id": "r1"},
            "capacity_snapshot": {},
            "sla_policy": {},
            "capacity_regime": "normal",
            "seed": seed,
        },
        {
            "request": {"request_id": "r2"},
            "capacity_snapshot": {},
            "sla_policy": {},
            "capacity_regime": "near_capacity",
            "seed": seed,
        },
    ]


class FakeBatchMethod:
    def __init__(self, arm_id, behaviour=None):
        self.arm_id = arm_id
        self.behaviour = behaviour
        self.received_items = None

    def run_batch(self, items):
        self.received_items = items

        if self.behaviour == "missing":
            items = items[:1]
        elif self.behaviour == "duplicate":
            items = items + [items[0]]
        elif self.behaviour == "wrong_seed":
            return [
                {
                    "request_id": item["request"]["request_id"],
                    "seed": 99,
                    "arm_id": self.arm_id,
                    "decision": "admit",
                }
                for item in items
            ]
        elif self.behaviour == "wrong_arm":
            return [
                {
                    "request_id": item["request"]["request_id"],
                    "seed": item["seed"],
                    "arm_id": "WRONG",
                    "decision": "admit",
                }
                for item in items
            ]

        return [
            {
                "request_id": item["request"]["request_id"],
                "seed": item["seed"],
                "arm_id": self.arm_id,
                "decision": "admit",
            }
            for item in items
        ]


class TestE1BatchExecutor(unittest.TestCase):

    def make_executor(self, behaviour=None, arms=("A1", "A2")):
        instances = {}

        def factory(arm_id):
            def create():
                instance = FakeBatchMethod(arm_id, behaviour)
                instances[arm_id] = instance
                return instance
            return create

        registry = {arm: factory(arm) for arm in arms}
        executor = E1BatchExecutor(
            method_registry=registry,
            expected_requests=2,
        )
        return executor, instances

    def test_all_arms_receive_matched_workload(self):
        executor, instances = self.make_executor()

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            result = executor.run_seed(42)

        self.assertEqual(result["request_count"], 2)
        self.assertTrue(result["matched_workloads"])
        self.assertEqual(set(result["arms"]), {"A1", "A2"})
        self.assertIs(
            instances["A1"].received_items,
            instances["A2"].received_items,
        )

    def test_selected_arm_execution(self):
        executor, instances = self.make_executor()

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            result = executor.run_seed(42, ["A2"])

        self.assertEqual(set(result["arms"]), {"A2"})
        self.assertNotIn("A1", instances)

    def test_missing_request_is_rejected(self):
        executor, _ = self.make_executor("missing")

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            with self.assertRaisesRegex(ValueError, "workload mismatch"):
                executor.run_seed(42, ["A1"])

    def test_duplicate_request_is_rejected(self):
        executor, _ = self.make_executor("duplicate")

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                executor.run_seed(42, ["A1"])

    def test_incorrect_seed_is_rejected(self):
        executor, _ = self.make_executor("wrong_seed")

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            with self.assertRaisesRegex(ValueError, "incorrect seed"):
                executor.run_seed(42, ["A1"])

    def test_incorrect_arm_id_is_rejected(self):
        executor, _ = self.make_executor("wrong_arm")

        with patch.object(
            executor, "load_seed_workload", return_value=make_items()
        ):
            with self.assertRaisesRegex(ValueError, "incorrect arm ID"):
                executor.run_seed(42, ["A1"])

    def test_unknown_arm_is_rejected(self):
        executor, _ = self.make_executor()

        with self.assertRaisesRegex(ValueError, "Unknown E1 arms"):
            executor.run_seed(42, ["A9"])

    def test_empty_arm_selection_is_rejected(self):
        executor, _ = self.make_executor()

        with self.assertRaisesRegex(ValueError, "No E1 arms"):
            executor.run_seed(42, [])

    def test_duplicate_arm_selection_is_rejected(self):
        executor, _ = self.make_executor()

        with self.assertRaisesRegex(ValueError, "Duplicate E1 arm"):
            executor.run_seed(42, ["A1", "A1"])




if __name__ == "__main__":
    unittest.main()


class TestE1DecisionRecordValidation(unittest.TestCase):

    def test_a5_inconsistent_total_token_accounting_is_rejected(self):
        usage = {
            "prompt_tokens": 120,
            "completion_tokens": 35,
            "total_tokens": 154,
            "llm_calls": 2,
        }
        record = self.make_record(
            arm_id="A5",
            llm_driven=True,
            api_execution=True,
            provider="openai_compatible",
            model="test-model",
            llm_usage=usage,
            input_tokens=120,
            output_tokens=35,
        )
        with self.assertRaisesRegex(
            ValueError, "total token accounting mismatch"
        ):
            E1BatchExecutor._validate_record(record, "A5", 42)



    def make_record(self, **overrides):
        record = {
            "request_id": "r1",
            "decision": "admit",
            "decision_latency_ms": 1.5,
            "seed": 42,
            "arm_id": "A1",
        }
        record.update(overrides)
        return record

    def test_valid_admission_record(self):
        E1BatchExecutor._validate_record(
            self.make_record(), "A1", 42
        )

    def test_unavailable_latency_is_preserved(self):
        record = self.make_record(decision_latency_ms=None)
        E1BatchExecutor._validate_record(record, "A1", 42)
        self.assertIsNone(record["decision_latency_ms"])

    def test_negative_latency_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid decision latency"):
            E1BatchExecutor._validate_record(
                self.make_record(decision_latency_ms=-1), "A1", 42
            )

    def test_infinite_latency_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid decision latency"):
            E1BatchExecutor._validate_record(
                self.make_record(decision_latency_ms=float("inf")), "A1", 42
            )

    def test_boolean_latency_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid decision latency"):
            E1BatchExecutor._validate_record(
                self.make_record(decision_latency_ms=True), "A1", 42
            )

    def test_unknown_decision_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported decision"):
            E1BatchExecutor._validate_record(
                self.make_record(decision="unknown"), "A1", 42
            )

    def test_a3_invalid_solution_remains_not_evaluated(self):
        record = self.make_record(
            decision="not_evaluated",
            solver_status="invalid_solution",
            arm_id="A3",
            decision_latency_ms=None,
        )
        E1BatchExecutor._validate_record(record, "A3", 42)
        self.assertEqual(record["decision"], "not_evaluated")

    def test_not_evaluated_without_solver_status_rejected(self):
        record = self.make_record(
            decision="not_evaluated",
            arm_id="A3",
        )
        with self.assertRaisesRegex(ValueError, "A3 solver status"):
            E1BatchExecutor._validate_record(record, "A3", 42)

    def test_a5_without_api_provenance_is_rejected(self):
        record = self.make_record(arm_id="A5", llm_driven=True)
        with self.assertRaisesRegex(ValueError, "real API execution"):
            E1BatchExecutor._validate_record(record, "A5", 42)

    def test_a5_with_complete_api_provenance_is_accepted(self):
        usage = {
            "prompt_tokens": 120,
            "completion_tokens": 35,
            "total_tokens": 155,
            "llm_calls": 2,
        }
        record = self.make_record(
            arm_id="A5",
            llm_driven=True,
            api_execution=True,
            provider="openai_compatible",
            model="test-model",
            llm_usage=usage,
            input_tokens=120,
            output_tokens=35,
        )
        E1BatchExecutor._validate_record(record, "A5", 42)

    def test_a5_inconsistent_token_accounting_is_rejected(self):
        usage = {
            "prompt_tokens": 120,
            "completion_tokens": 35,
            "total_tokens": 155,
            "llm_calls": 2,
        }
        record = self.make_record(
            arm_id="A5",
            llm_driven=True,
            api_execution=True,
            provider="openai_compatible",
            model="test-model",
            llm_usage=usage,
            input_tokens=121,
            output_tokens=35,
        )
        with self.assertRaisesRegex(ValueError, "input token provenance"):
            E1BatchExecutor._validate_record(record, "A5", 42)
