#!/usr/bin/env python3
"""E1-E5 controlled runner. Dry-run is the default."""
import argparse
import sys
from pathlib import Path

from slice_verifier.experiments.experiment_runner import (
    ExperimentRunner, load_experiment_config
)

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = [
    ROOT / "configs/E1_baseline_comparison.yaml",
    ROOT / "configs/E2_agent_comparison.yaml",
    ROOT / "configs/E3_verifier_ablation.yaml",
    ROOT / "configs/E4_sla_renegotiation.yaml",
    ROOT / "configs/E5_explanation_faithfulness.yaml",
]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()

    if args.execute:
        print("Official experiment execution requested.")
        if input("Type RUN-E1-E5 to confirm: ").strip() != "RUN-E1-E5":
            print("Cancelled.")
            return 2

    failures = []
    for path in CONFIGS:
        print("\n===== {} =====".format(path.name))
        try:
            config = load_experiment_config(str(path))
            result = ExperimentRunner(config).run(dry_run=not args.execute)
            print(result)
            if not args.execute and result.get("status") != "validated_plan":
                failures.append(path.name)
        except Exception as exc:
            print("FAILED:", type(exc).__name__, str(exc))
            failures.append(path.name)

    print("\nExperiments checked:", len(CONFIGS))
    print("Failures:", len(failures))
    if failures:
        print("Failed:", failures)
        return 1
    if not args.execute:
        print("DRY-RUN ONLY: no official experiments executed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
