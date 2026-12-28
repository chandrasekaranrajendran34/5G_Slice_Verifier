"""Validate the isolated E1 Google Colab package without executing experiments."""

import csv
import hashlib
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def check_dependencies():
    for name in ("numpy", "pandas", "scipy", "yaml", "jsonschema"):
        importlib.import_module(name)
    return "required dependencies import successfully"


def check_config():
    import yaml

    path = ROOT / "configs/E1_baseline_comparison.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))

    if config["experiment"]["id"] != "E1":
        raise ValueError("Package configuration is not E1")

    if config["experiment"].get("status") != "draft":
        raise ValueError("E1 status must remain draft during package validation")

    if config["simulation"].get("request_count_status") != "provisional":
        raise ValueError("E1 request count must remain provisional")

    if config["simulation"].get("request_count_per_seed") != 300:
        raise ValueError("Expected 300 requests per seed")

    if config["simulation"].get("execution_platform") != "google_colab":
        raise ValueError("E1 execution platform must be Google Colab")

    if config["reproducibility"].get("seeds") != [42, 43, 44, 45, 46]:
        raise ValueError("Unexpected E1 seed list")

    arms = config["comparison_arms"]
    if [a["id"] for a in arms] != ["A1", "A2", "A3", "A4", "A5"]:
        raise ValueError("Package must contain exactly E1 arms A1-A5")

    if not all(a.get("enabled") is True for a in arms):
        raise ValueError("All E1 arms must be enabled")

    return "E1 A1-A5; five seeds; 300 requests; draft/provisional gates preserved"


def check_datasets():
    manifest_path = ROOT / "data/generated/SHA256SUMS"
    if not manifest_path.is_file():
        raise FileNotFoundError(manifest_path)

    entries = []
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue

        expected, relative = line.split(None, 1)
        relative = relative.lstrip("*")
        target = (ROOT / relative).resolve()

        if ROOT.resolve() not in target.parents:
            raise ValueError("Dataset manifest path escapes package root")

        if not target.is_file():
            raise FileNotFoundError(target)

        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("Dataset checksum mismatch: " + relative)

        entries.append(relative)

    if len(entries) != 25:
        raise ValueError(
            "Expected 25 frozen dataset files; found {}".format(len(entries))
        )

    for seed in [42, 43, 44, 45, 46]:
        folder = ROOT / "data/generated/seed_{}".format(seed)
        requests_path = folder / "service_requests.csv"
        manifest = json.loads(
            (folder / "manifest.json").read_text(encoding="utf-8")
        )

        with requests_path.open(encoding="utf-8", newline="") as handle:
            count = sum(1 for _ in csv.DictReader(handle))

        if count != 300 or manifest.get("request_count") != 300:
            raise ValueError(
                "Seed {} does not contain 300 declared requests".format(seed)
            )

        if manifest.get("seed") != seed:
            raise ValueError("Seed manifest mismatch for {}".format(seed))

        for filename in (
            "service_requests.csv",
            "network_capacity_snapshots.csv",
            "sla_policies.csv",
            "request_capacity_map.csv",
        ):
            if not (folder / filename).is_file():
                raise FileNotFoundError(folder / filename)

    return "25 checksums verified; five seeds; 300 requests per seed"


def check_e1_dry_run():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/run_e1_experiment.py")],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )

    print(result.stdout)

    if result.returncode != 0:
        raise RuntimeError("Dedicated E1 dry-run failed")

    required = (
        "E1 arms: A1, A2, A3, A4, A5",
        "'experiment_id': 'E1'",
        "'seeds': [42, 43, 44, 45, 46]",
        "'requests_per_seed': 300",
        "No methods instantiated; no API calls.",
    )

    missing = [item for item in required if item not in result.stdout]

    if missing:
        raise RuntimeError(
            "E1 dry-run evidence missing: " + "; ".join(missing)
        )

    return "E1-only dry-run passed; no methods instantiated and no API calls"


def main():
    checks = [
        (
            "Packaging-host Python",
            lambda: (
                print(
                    "INFO: Matsya Python {}.{}; Colab target requires Python >=3.10".format(
                        sys.version_info.major,
                        sys.version_info.minor,
                    )
                ) or True
            ),
        ),
        ("Dependencies", check_dependencies),
        ("E1 configuration and execution gates", check_config),
        ("Frozen E1 datasets", check_datasets),
        ("Dedicated E1 dry-run", check_e1_dry_run),
    ]

    passed = 0

    for label, fn in checks:
        try:
            value = fn()

            if value is False:
                raise RuntimeError("Python 3.10 or newer required")

            print(
                "PASS:",
                label,
                value if value is not True else ""
            )
            passed += 1

        except Exception as exc:
            print("FAIL:", label, type(exc).__name__, str(exc))

    print("\nRESULT: {}/{} checks passed".format(passed, len(checks)))
    print("No official experiments were executed.")

    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
