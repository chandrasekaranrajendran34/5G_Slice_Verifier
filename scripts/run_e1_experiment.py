#!/usr/bin/env python3
"""Dedicated E1-only runner. Dry-run is the default."""

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from slice_verifier.experiments.experiment_runner import (
    ExperimentRunner,
    load_experiment_config,
)
from slice_verifier.experiments.e1_method_registry import (
    build_e1_provider_method_registry,
)

CONFIG_PATH = ROOT / "configs/E1_baseline_comparison.yaml"
EXPECTED_ARMS = ["A1", "A2", "A3", "A4", "A5"]
EXPECTED_SEEDS = [42, 43, 44, 45, 46]


def validate_e1_scope(config):
    if config["experiment"].get("id") != "E1":
        raise ValueError("Only E1 is permitted.")

    arms = config["comparison_arms"]
    if [arm["id"] for arm in arms] != EXPECTED_ARMS:
        raise ValueError("E1 must contain exactly A1-A5.")

    if not all(arm["enabled"] is True for arm in arms):
        raise ValueError("All five E1 arms must be enabled.")

    if config["reproducibility"]["seeds"] != EXPECTED_SEEDS:
        raise ValueError("E1 seeds must be exactly 42-46.")

    if config["simulation"].get("request_count_per_seed") != 300:
        raise ValueError("E1 requires 300 requests per seed.")

    if config["simulation"].get("execution_platform") != "google_colab":
        raise ValueError("Official E1 target must be Google Colab.")


def main():
    parser = argparse.ArgumentParser(description="E1 A1-A5 runner")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--output-root", default=None)
    args = parser.parse_args()

    config = load_experiment_config(str(CONFIG_PATH))
    validate_e1_scope(config)

    factories = build_e1_provider_method_registry()
    if list(factories) != EXPECTED_ARMS:
        raise ValueError("Provider registry does not match E1 A1-A5.")

    if not args.execute:
        runner = ExperimentRunner(config, method_registry={})
        result = runner.run(dry_run=True)
        print("E1 arms:", ", ".join(EXPECTED_ARMS))
        print("Dry-run:", result)
        print("No methods instantiated; no API calls.")
        return 0

    if config["experiment"].get("status") != "approved":
        raise RuntimeError("Execution blocked: E1 status is not approved.")

    if config["simulation"].get("request_count_status") != "final":
        raise RuntimeError("Execution blocked: request count is provisional.")

    if not os.environ.get("COLAB_RELEASE_TAG"):
        raise RuntimeError(
            "Execution blocked: official E1 execution is permitted only inside Google Colab."
        )

    if input("Type RUN-E1 to confirm: ").strip() != "RUN-E1":
        print("Cancelled.")
        return 2

    if args.output_root:
        output_root = Path(args.output_root)
        if not output_root.is_absolute():
            output_root = ROOT / output_root
    else:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output_root = ROOT / "results" / "E1" / ("run_" + timestamp)

    if output_root.exists():
        raise RuntimeError("Output directory already exists: {}".format(output_root))

    methods = {arm_id: factories[arm_id]() for arm_id in EXPECTED_ARMS}

    runner = ExperimentRunner(
        config,
        method_registry=methods,
        output_root=str(output_root),
    )

    print("Starting E1 execution:", output_root)
    result = runner.run(dry_run=False)
    print("Execution status:", result.get("status"))
    return 0 if result.get("status") == "completed" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("E1 RUNNER ERROR:", type(exc).__name__, str(exc))
        sys.exit(1)
