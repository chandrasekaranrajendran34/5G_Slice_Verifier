import json
import tempfile
import unittest
from pathlib import Path

from slice_verifier.experiments.experiment_runner import ExperimentRunner


class MockBatchMethod:
    def __init__(self, arm_id, decision="admit", fail=False,
                 reverse_output=False):
        self.arm_id = arm_id
        self.decision = decision
        self.fail = fail
        self.reverse_output = reverse_output
        self.calls = []

    def __call__(self, **kwargs):
        request = kwargs.get("request", {})
        return {
            "request_id": request.get("request_id"),
            "decision": self.decision,
            "decision_latency_ms": None,
        }

    def run_batch(self, workload_items):
        self.calls.append(list(workload_items))

        if self.fail:
            raise RuntimeError("controlled batch failure")

        records = [
            {
                "request_id": item["request"]["request_id"],
                "seed": item["seed"],
                "arm_id": self.arm_id,
                "decision": self.decision,
                "decision_latency_ms": None,
                "performance_evidence_status": "unavailable",
            }
            for item in workload_items
        ]

        if self.reverse_output:
            records.reverse()

        return records


class TestExperimentRunnerBatchIntegration(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_root = Path(self.temp_dir.name) / "results"

        self.items = [
            {
                "request": {"request_id": "REQ-001"},
                "seed": 42,
                "capacity_regime": "normal",
                "service_request": {"request_id": "REQ-001"},
                "capacity_snapshot": {},
                "sla_policy": {},
            },
            {
                "request": {"request_id": "REQ-002"},
                "seed": 42,
                "capacity_regime": "normal",
                "service_request": {"request_id": "REQ-002"},
                "capacity_snapshot": {},
                "sla_policy": {},
            },
            {
                "request": {"request_id": "REQ-003"},
                "seed": 42,
                "capacity_regime": "normal",
                "service_request": {"request_id": "REQ-003"},
                "capacity_snapshot": {},
                "sla_policy": {},
            },
        ]

        self.arm_ids = ["A1", "A2", "A3", "A4", "A5"]
        self.methods = {
            arm_id: MockBatchMethod(arm_id)
            for arm_id in self.arm_ids
        }

        self.config = {
            "experiment": {"id": "E1_BATCH_TEST"},
            "reproducibility": {
                "seeds": [42],
                "matched_workloads": True,
                "preserve_raw_results": True,
            },
            "simulation": {"request_count_per_seed": 3},
            "comparison_arms": [
                {"id": arm_id, "enabled": True}
                for arm_id in self.arm_ids
            ],
            "outputs": {
                "root_directory": str(self.output_root),
                "save_raw_decisions": True,
                "save_aggregate_metrics": True,
                "save_run_metadata": True,
            },
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_runner(self, items=None, methods=None):
        # WorkloadContext.load is replaced only within this test.
        from unittest.mock import patch

        workload = list(items if items is not None else self.items)

        class FakeWorkloadContext:
            def iter_requests(self):
                return iter(workload)

        patcher = patch(
            "slice_verifier.experiments.experiment_runner.WorkloadContext.load",
            return_value=FakeWorkloadContext(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        return ExperimentRunner(
            config=self.config,
            data_root="unused-test-data",
            method_registry=(methods if methods is not None else self.methods),
            output_root=str(self.output_root),
        )

    def test_batch_called_once_per_arm_and_seed(self):
        runner = self.make_runner()
        result = runner.run(dry_run=False)

        self.assertEqual(result["status"], "completed")

        for arm_id in self.arm_ids:
            self.assertEqual(len(self.methods[arm_id].calls), 1)
            self.assertEqual(len(self.methods[arm_id].calls[0]), 3)

    def test_all_arms_receive_matched_workloads(self):
        runner = self.make_runner()
        runner.run(dry_run=False)

        expected_ids = ["REQ-001", "REQ-002", "REQ-003"]

        for method in self.methods.values():
            received_ids = [
                item["request"]["request_id"] for item in method.calls[0]
            ]
            self.assertEqual(received_ids, expected_ids)

    def test_reversed_batch_results_are_saved_in_workload_order(self):
        self.methods["A1"] = MockBatchMethod(
            "A1", reverse_output=True
        )

        runner = self.make_runner()
        runner.run(dry_run=False)

        path = self.output_root / "run_42_A1.json"
        data = json.loads(path.read_text())

        result_ids = [
            record["request_id"] for record in data["records"]
        ]
        self.assertEqual(
            result_ids, ["REQ-001", "REQ-002", "REQ-003"]
        )

    def test_raw_results_and_aggregate_file_are_created(self):
        runner = self.make_runner()
        runner.run(dry_run=False)

        for arm_id in self.arm_ids:
            path = self.output_root / "run_42_{}.json".format(arm_id)
            self.assertTrue(path.is_file())

            data = json.loads(path.read_text())
            self.assertEqual(len(data["records"]), 3)
            self.assertEqual(data["errors"], [])

        self.assertTrue(
            (self.output_root / "aggregate_metrics.json").is_file()
        )

    def test_a3_not_evaluated_records_are_preserved(self):
        self.methods["A3"] = MockBatchMethod(
            "A3", decision="not_evaluated"
        )

        # The runner's batch validator requires solver_status for A3.
        original = self.methods["A3"]

        class A3UnavailableMethod:
            def __init__(self):
                self.calls = []

            def __call__(self, **kwargs):
                request = kwargs.get("request", {})
                return {
                    "request_id": request.get("request_id"),
                    "decision": "not_evaluated",
                    "solver_status": "solver_unavailable",
                }

            def run_batch(self, workload_items):
                self.calls.append(list(workload_items))
                return [
                    {
                        "request_id": item["request"]["request_id"],
                        "seed": 42,
                        "arm_id": "A3",
                        "decision": "not_evaluated",
                        "solver_status": "solver_unavailable",
                        "decision_latency_ms": None,
                    }
                    for item in workload_items
                ]

        self.methods["A3"] = A3UnavailableMethod()

        runner = self.make_runner()
        runner.run(dry_run=False)

        data = json.loads(
            (self.output_root / "run_42_A3.json").read_text()
        )

        self.assertEqual(len(data["records"]), 3)
        self.assertTrue(all(
            r["decision"] == "not_evaluated"
            and r["solver_status"] == "solver_unavailable"
            for r in data["records"]
        ))

        aggregate_path = self.output_root / "aggregate_metrics.json"
        aggregate_data = json.loads(aggregate_path.read_text())

        self.assertTrue(aggregate_path.exists())
        self.assertIn("A3", aggregate_data["aggregate_metrics"])

    def test_batch_failure_is_recorded_for_every_request(self):
        self.methods["A1"] = MockBatchMethod("A1", fail=True)

        runner = self.make_runner()
        result = runner.run(dry_run=False)

        path = self.output_root / "run_42_A1.json"
        data = json.loads(path.read_text())

        self.assertEqual(len(data["errors"]), 3)
        self.assertEqual(len(data["records"]), 0)
        self.assertEqual(result["status"], "completed_with_errors")

    def test_complete_batch_failure_is_counted_in_aggregate(self):
        self.methods["A1"] = MockBatchMethod("A1", fail=True)

        runner = self.make_runner()
        result = runner.run(dry_run=False)

        aggregate = result["summary"]["aggregate_metrics"]["A1"]
        run_data = json.loads(
            (self.output_root / "run_42_A1.json").read_text()
        )

        self.assertEqual(run_data["metadata"]["attempted_requests"], 3)
        self.assertEqual(run_data["metadata"]["completed_requests"], 0)
        self.assertEqual(run_data["metadata"]["error_count"], 3)

        self.assertEqual(aggregate["attempted_requests"], 3)
        self.assertEqual(aggregate["completed_requests"], 0)
        self.assertEqual(aggregate["execution_error_count"], 3)
        self.assertEqual(aggregate["total_requests"], 3)
        self.assertEqual(aggregate["request_count"], 0)
        self.assertEqual(aggregate["evaluation_coverage"], 0.0)

    def test_partial_per_request_failure_is_counted_in_aggregate(self):
        def partially_failing_method(**kwargs):
            request_id = kwargs["request"]["request_id"]
            if request_id == "REQ-002":
                raise RuntimeError("controlled request failure")
            return {
                "request_id": request_id,
                "decision": "admit",
                "decision_latency_ms": None,
            }

        methods = dict(self.methods)
        methods["A1"] = partially_failing_method

        runner = self.make_runner(methods=methods)
        result = runner.run(dry_run=False)

        aggregate = result["summary"]["aggregate_metrics"]["A1"]
        run_data = json.loads(
            (self.output_root / "run_42_A1.json").read_text()
        )

        self.assertEqual(len(run_data["records"]), 2)
        self.assertEqual(len(run_data["errors"]), 1)

        self.assertEqual(aggregate["attempted_requests"], 3)
        self.assertEqual(aggregate["completed_requests"], 2)
        self.assertEqual(aggregate["execution_error_count"], 1)
        self.assertEqual(aggregate["total_requests"], 3)
        self.assertEqual(aggregate["request_count"], 2)
        self.assertAlmostEqual(
            aggregate["evaluation_coverage"], 2 / 3
        )

    def test_batch_output_with_unknown_request_is_rejected(self):
        class InvalidBatchMethod:
            def __call__(self, **kwargs):
                request = kwargs.get("request", {})
                return {
                    "request_id": request.get("request_id"),
                    "decision": "admit",
                }

            def run_batch(self, workload_items):
                return [{
                    "request_id": "UNKNOWN",
                    "seed": 42,
                    "arm_id": "A1",
                    "decision": "admit",
                }]

        methods = dict(self.methods)
        methods["A1"] = InvalidBatchMethod()

        runner = self.make_runner(methods=methods)
        result = runner.run(dry_run=False)

        data = json.loads(
            (self.output_root / "run_42_A1.json").read_text()
        )

        self.assertEqual(len(data["records"]), 0)
        self.assertEqual(len(data["errors"]), 3)
        self.assertEqual(result["status"], "completed_with_errors")


if __name__ == "__main__":
    unittest.main()
