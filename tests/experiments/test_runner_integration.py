import json
import os
import tempfile
import unittest

from slice_verifier.experiments.experiment_runner import (
    ExperimentRunner,
    ExperimentExecutionError,
    load_experiment_config,
)


class TestRunnerIntegration(unittest.TestCase):

    def setUp(self):
        self.base_config = load_experiment_config(
            "configs/E1_baseline_comparison.yaml"
        )

        self.base_config["reproducibility"]["seeds"] = [42]
        self.base_config["comparison_arms"] = [
            {"id": "TEST_A", "enabled": True}
        ]

    def run_with_method(self, method):
        temp_dir = tempfile.TemporaryDirectory()
        output = os.path.join(temp_dir.name, "results")

        runner = ExperimentRunner(
            self.base_config,
            method_registry={"TEST_A": method},
            output_root=output,
        )

        result = runner.run(dry_run=False)
        return temp_dir, output, result

    def test_successful_execution_records_all_requests(self):
        def method(**kwargs):
            return {"decision": "admit"}

        temp, output, result = self.run_with_method(method)
        try:
            self.assertEqual(result["status"], "completed")

            path = os.path.join(output, "run_42_TEST_A.json")
            with open(path) as handle:
                data = json.load(handle)

            self.assertEqual(data["metadata"]["completed_requests"], 300)
            self.assertEqual(data["metadata"]["error_count"], 0)
            self.assertEqual(len(data["records"]), 300)
        finally:
            temp.cleanup()

    def test_invalid_decision_is_recorded_as_error(self):
        def method(**kwargs):
            return {"decision": "unknown"}

        temp, output, result = self.run_with_method(method)
        try:
            self.assertEqual(result["status"], "completed_with_errors")

            with open(os.path.join(
                output, "run_42_TEST_A.json"
            )) as handle:
                data = json.load(handle)

            self.assertEqual(data["metadata"]["completed_requests"], 0)
            self.assertEqual(data["metadata"]["error_count"], 300)
        finally:
            temp.cleanup()

    def test_method_failure_is_not_silently_dropped(self):
        def method(**kwargs):
            raise RuntimeError("controlled test failure")

        temp, output, result = self.run_with_method(method)
        try:
            self.assertEqual(result["status"], "completed_with_errors")

            with open(os.path.join(
                output, "run_42_TEST_A.json"
            )) as handle:
                data = json.load(handle)

            self.assertEqual(data["metadata"]["error_count"], 300)
            self.assertEqual(len(data["errors"]), 300)
        finally:
            temp.cleanup()

    def test_existing_output_directory_protected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = os.path.join(temp_dir, "existing")
            os.mkdir(output)

            runner = ExperimentRunner(
                self.base_config,
                method_registry={"TEST_A": lambda **kwargs: {
                    "decision": "admit"
                }},
                output_root=output,
            )

            with self.assertRaises(ExperimentExecutionError):
                runner.run(dry_run=False)

    def test_method_receives_capacity_and_sla(self):
        observed = {"calls": 0}

        def method(**kwargs):
            self.assertIn("capacity_snapshot", kwargs)
            self.assertIn("sla_policy", kwargs)
            self.assertIn("capacity_regime", kwargs)
            observed["calls"] += 1
            return {"decision": "admit"}

        temp, output, result = self.run_with_method(method)
        try:
            self.assertEqual(observed["calls"], 300)
            self.assertEqual(result["status"], "completed")
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
