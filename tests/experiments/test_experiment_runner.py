import os
import tempfile
import unittest

import yaml

from slice_verifier.experiments.experiment_runner import (
    ExperimentConfigurationError,
    ExperimentRunner,
    load_experiment_config,
)


class TestExperimentRunner(unittest.TestCase):

    def setUp(self):
        self.config_path = "configs/E1_baseline_comparison.yaml"
        self.config = load_experiment_config(self.config_path)

    def test_load_e1_configuration(self):
        self.assertEqual(self.config["experiment"]["id"], "E1")

    def test_load_e2_configuration(self):
        config = load_experiment_config(
            "configs/E2_agent_comparison.yaml"
        )
        self.assertEqual(config["experiment"]["id"], "E2")

    def test_dry_run_plan(self):
        runner = ExperimentRunner(self.config)
        result = runner.run(dry_run=True)

        self.assertEqual(result["status"], "validated_plan")
        self.assertEqual(result["plan"]["seeds"], [42, 43, 44, 45, 46])
        self.assertEqual(result["plan"]["requests_per_seed"], 300)
        self.assertEqual(
            result["plan"]["enabled_arms"],
            ["A1", "A2", "A3", "A4", "A5"],
        )

    def test_dry_run_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = os.path.join(temp_dir, "not_created")
            runner = ExperimentRunner(
                self.config,
                output_root=output,
            )
            runner.run(dry_run=True)
            self.assertFalse(os.path.exists(output))

    def test_missing_method_is_detected_before_execution(self):
        runner = ExperimentRunner(self.config, method_registry={})

        with self.assertRaises(ExperimentConfigurationError):
            runner.run(dry_run=False)

    def test_duplicate_arm_ids_rejected(self):
        config = dict(self.config)
        config["comparison_arms"] = [
            dict(self.config["comparison_arms"][0]),
            dict(self.config["comparison_arms"][0]),
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as handle:
            yaml.safe_dump(config, handle)
            path = handle.name

        try:
            with self.assertRaises(ExperimentConfigurationError):
                load_experiment_config(path)
        finally:
            os.unlink(path)

    def test_invalid_seed_configuration_rejected(self):
        config = dict(self.config)
        config["reproducibility"] = dict(
            self.config["reproducibility"]
        )
        config["reproducibility"]["seeds"] = [42, 42]

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as handle:
            yaml.safe_dump(config, handle)
            path = handle.name

        try:
            with self.assertRaises(ExperimentConfigurationError):
                load_experiment_config(path)
        finally:
            os.unlink(path)

    def test_unmatched_workloads_rejected(self):
        config = dict(self.config)
        config["reproducibility"] = dict(
            self.config["reproducibility"]
        )
        config["reproducibility"]["matched_workloads"] = False

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as handle:
            yaml.safe_dump(config, handle)
            path = handle.name

        try:
            with self.assertRaises(ExperimentConfigurationError):
                load_experiment_config(path)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
