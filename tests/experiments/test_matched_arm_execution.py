import os
import tempfile
import unittest

from slice_verifier.experiments.experiment_runner import ExperimentRunner
from slice_verifier.experiments.experiment_runner import load_experiment_config


class TestMatchedArmExecution(unittest.TestCase):

    def test_two_arms_receive_identical_workloads(self):
        config = load_experiment_config(
            "configs/E1_baseline_comparison.yaml"
        )

        config["reproducibility"]["seeds"] = [42]
        config["comparison_arms"] = [
            {"id": "ARM_A", "enabled": True},
            {"id": "ARM_B", "enabled": True},
        ]

        received = {"ARM_A": [], "ARM_B": []}

        def make_method(arm_id):
            def method(**kwargs):
                received[arm_id].append(
                    kwargs["request"]["request_id"]
                )
                return {"decision": "admit"}
            return method

        with tempfile.TemporaryDirectory() as temp_dir:
            runner = ExperimentRunner(
                config,
                method_registry={
                    "ARM_A": make_method("ARM_A"),
                    "ARM_B": make_method("ARM_B"),
                },
                output_root=os.path.join(temp_dir, "results"),
            )

            result = runner.run(dry_run=False)

            self.assertEqual(result["status"], "completed")
            self.assertEqual(len(received["ARM_A"]), 300)
            self.assertEqual(len(received["ARM_B"]), 300)
            self.assertEqual(
                received["ARM_A"],
                received["ARM_B"],
            )

    def test_failure_in_one_arm_does_not_stop_other_arm(self):
        config = load_experiment_config(
            "configs/E1_baseline_comparison.yaml"
        )

        config["reproducibility"]["seeds"] = [42]
        config["comparison_arms"] = [
            {"id": "ARM_FAIL", "enabled": True},
            {"id": "ARM_OK", "enabled": True},
        ]

        calls = {"ARM_FAIL": 0, "ARM_OK": 0}

        def failing_method(**kwargs):
            calls["ARM_FAIL"] += 1
            raise RuntimeError("controlled failure")

        def working_method(**kwargs):
            calls["ARM_OK"] += 1
            return {"decision": "admit"}

        with tempfile.TemporaryDirectory() as temp_dir:
            runner = ExperimentRunner(
                config,
                method_registry={
                    "ARM_FAIL": failing_method,
                    "ARM_OK": working_method,
                },
                output_root=os.path.join(temp_dir, "results"),
            )

            result = runner.run(dry_run=False)

            self.assertEqual(result["status"], "completed_with_errors")
            self.assertEqual(calls["ARM_FAIL"], 300)
            self.assertEqual(calls["ARM_OK"], 300)


if __name__ == "__main__":
    unittest.main()
