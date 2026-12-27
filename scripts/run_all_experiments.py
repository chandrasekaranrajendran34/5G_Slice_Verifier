#!/usr/bin/env python3
"""E1-E5 controlled runner. Dry-run is the default."""

import argparse
import sys
from pathlib import Path

from slice_verifier.experiments.experiment_runner import (
    ExperimentRunner,
    load_experiment_config,
)

from slice_verifier.experiments.e1_method_registry import (
    build_e1_method_registry,
)
from slice_verifier.experiments.e2_method_registry import (
    build_e2_method_registry,
)
from slice_verifier.experiments.e3_method_registry import (
    build_e3_method_registry,
)
from slice_verifier.experiments.e4_method_registry import (
    build_e4_method_registry,
)
from slice_verifier.experiments.e5_method_registry import (
    build_e5_method_registry,
)

ROOT = Path(__file__).resolve().parents[1]

CONFIGS = [
    ROOT / "configs/E1_baseline_comparison.yaml",
    ROOT / "configs/E2_agent_comparison.yaml",
    ROOT / "configs/E3_verifier_ablation.yaml",
    ROOT / "configs/E4_sla_renegotiation.yaml",
    ROOT / "configs/E5_explanation_faithfulness.yaml",
]

REGISTRY_BUILDERS = {
    "E1": build_e1_method_registry,
    "E2": build_e2_method_registry,
    "E3": build_e3_method_registry,
    "E4": build_e4_method_registry,
    "E5": build_e5_method_registry,
}


def instantiate_enabled_methods(config):
    experiment_id = config["experiment"]["id"]

    if experiment_id not in REGISTRY_BUILDERS:
        raise ValueError(
            "No method registry builder for {}".format(experiment_id)
        )

    factories = REGISTRY_BUILDERS[experiment_id]()

    enabled_ids = [
        arm["id"]
        for arm in config["comparison_arms"]
        if arm["enabled"]
    ]

    missing = [arm_id for arm_id in enabled_ids if arm_id not in factories]
    if missing:
        raise ValueError(
            "{} registry is missing enabled arms: {}".format(
                experiment_id, ", ".join(missing)
            )
        )

    methods = {}
    for arm_id in enabled_ids:
        method = factories[arm_id]()

        if not (
            callable(method)
            or callable(getattr(method, "run_batch", None))
        ):
            raise TypeError(
                "{} {} factory returned neither a callable method "
                "nor a run_batch() adapter".format(experiment_id, arm_id)
            )

        methods[arm_id] = method

    return methods


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()

    if args.execute:
        print("Official experiment execution requested.")
        if input("Type RUN-E1-E5 to confirm: ").strip() != "RUN-E1-E5":
            print("Cancelled.")
            return 2

        print(
            "WARNING: E2-E5 registry builders currently default to "
            "MockLLMProvider. Do not interpret mock-provider runs as "
            "official real-LLM experiment evidence."
        )
        print(
            "Execution is blocked pending explicit real-provider "
            "configuration and approval."
        )
        return 2

    failures = []

    for path in CONFIGS:
        print("\n===== {} =====".format(path.name))
        try:
            config = load_experiment_config(str(path))
            methods = instantiate_enabled_methods(config)

            runner = ExperimentRunner(
                config,
                method_registry=methods,
            )
            result = runner.run(dry_run=True)

            print("Registered arms:", ", ".join(methods))
            print(result)

            if result.get("status") != "validated_plan":
                failures.append(path.name)

        except Exception as exc:
            print("FAILED:", type(exc).__name__, str(exc))
            failures.append(path.name)

    print("\nExperiments checked:", len(CONFIGS))
    print("Failures:", len(failures))

    if failures:
        print("Failed:", failures)
        return 1

    print("DRY-RUN ONLY: no official experiments executed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
