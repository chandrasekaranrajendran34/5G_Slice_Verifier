import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import run_e1_experiment as runner


class TestE1OnlyRunner(unittest.TestCase):

    def setUp(self):
        self.config = runner.load_experiment_config(
            str(runner.CONFIG_PATH)
        )

    def test_accepts_exact_e1_scope(self):
        runner.validate_e1_scope(self.config)

    def test_rejects_non_e1_configuration(self):
        config = copy.deepcopy(self.config)
        config["experiment"]["id"] = "E2"

        with self.assertRaisesRegex(ValueError, "Only E1"):
            runner.validate_e1_scope(config)

    def test_rejects_disabled_e1_arm(self):
        config = copy.deepcopy(self.config)
        config["comparison_arms"][4]["enabled"] = False

        with self.assertRaisesRegex(ValueError, "All five"):
            runner.validate_e1_scope(config)

    def test_dry_run_does_not_instantiate_methods(self):
        calls = []

        factories = {
            arm_id: (
                lambda arm_id=arm_id:
                calls.append(arm_id)
            )
            for arm_id in runner.EXPECTED_ARMS
        }

        with patch.object(
            runner,
            "build_e1_provider_method_registry",
            return_value=factories,
        ), patch.object(sys, "argv", ["run_e1_experiment.py"]):
            result = runner.main()

        self.assertEqual(result, 0)
        self.assertEqual(calls, [])

    def test_draft_configuration_blocks_execution(self):
        with patch.object(
            sys, "argv",
            ["run_e1_experiment.py", "--execute"]
        ), patch("builtins.input") as mocked_input:
            with self.assertRaisesRegex(RuntimeError, "not approved"):
                runner.main()

        mocked_input.assert_not_called()

    def test_existing_output_directory_is_not_overwritten(self):
        config = copy.deepcopy(self.config)
        config["experiment"]["status"] = "approved"
        config["simulation"]["request_count_status"] = "final"

        with tempfile.TemporaryDirectory() as temporary:
            existing = Path(temporary) / "existing_results"
            existing.mkdir()

            factories = {
                arm_id: (lambda: self.fail("Factory must not run"))
                for arm_id in runner.EXPECTED_ARMS
            }

            with patch.object(
                runner,
                "load_experiment_config",
                return_value=config,
            ), patch.object(
                runner,
                "build_e1_provider_method_registry",
                return_value=factories,
            ), patch.object(
                sys, "argv",
                ["run_e1_experiment.py", "--execute",
                 "--output-root", str(existing)]
            ), patch(
                "builtins.input", return_value="RUN-E1"
            ), patch.dict(
                os.environ, {"COLAB_RELEASE_TAG": "test-colab"}, clear=True
            ):
                with self.assertRaisesRegex(
                    RuntimeError, "already exists"
                ):
                    runner.main()


    def test_execution_is_blocked_outside_colab(self):
        config = copy.deepcopy(self.config)
        config["experiment"]["status"] = "approved"
        config["simulation"]["request_count_status"] = "final"

        with patch.object(
            runner, "load_experiment_config", return_value=config
        ), patch.object(
            sys, "argv", ["run_e1_experiment.py", "--execute"]
        ), patch.dict(os.environ, {}, clear=True), patch(
            "builtins.input"
        ) as mocked_input:
            with self.assertRaisesRegex(
                RuntimeError, "only inside Google Colab"
            ):
                runner.main()

        mocked_input.assert_not_called()


if __name__ == "__main__":
    unittest.main()
