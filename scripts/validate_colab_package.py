"""Validate runtime, frozen datasets and all E1-E5 dry-run plans."""
import csv
import json
import yaml
import hashlib
import importlib
import sys
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

def verify_dependencies():
    for name in ("numpy", "pandas", "scipy", "yaml", "jsonschema"):
        importlib.import_module(name)
    return "required imports available"

def verify_checksums():
    manifest = ROOT / "data/generated/SHA256SUMS"
    if not manifest.is_file():
        raise FileNotFoundError(manifest)
    count = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, relative = line.split(None, 1)
        relative = relative.lstrip("*")
        target = ROOT / relative
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("Checksum mismatch: " + relative)
        count += 1
    if count != 25:
        raise ValueError("Expected 25 checksum entries; found {}".format(count))
    return "{} files verified".format(count)

def verify_datasets():
    workload_path = ROOT / "configs/workload_generation.yaml"
    e1_path = ROOT / "configs/E1_baseline_comparison.yaml"

    workload_config = yaml.safe_load(
        workload_path.read_text(encoding="utf-8")
    )
    e1_config = yaml.safe_load(
        e1_path.read_text(encoding="utf-8")
    )

    expected_requests = workload_config["workload"]["requests_per_seed"]
    seeds = workload_config["reproducibility"]["random_seeds"]

    e1_simulation = e1_config["simulation"]
    if e1_simulation["request_count_per_seed"] != expected_requests:
        raise ValueError(
            "E1 request count does not match workload configuration"
        )

    request_count_status = e1_simulation.get("request_count_status")
    if request_count_status != "provisional":
        raise ValueError(
            "Expected E1 request_count_status to remain provisional; "
            "found {!r}".format(request_count_status)
        )

    for seed in seeds:
        seed_dir = ROOT / "data/generated/seed_{}".format(seed)
        path = seed_dir / "service_requests.csv"
        manifest_path = seed_dir / "manifest.json"

        with path.open(encoding="utf-8", newline="") as handle:
            count = sum(1 for _ in csv.DictReader(handle))

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_count = manifest.get("request_count")

        if count != expected_requests:
            raise ValueError(
                "{} has {} requests, expected {}".format(
                    path, count, expected_requests
                )
            )

        if manifest_count != expected_requests:
            raise ValueError(
                "{} declares {} requests, expected {}".format(
                    manifest_path, manifest_count, expected_requests
                )
            )

        if manifest.get("seed") != seed:
            raise ValueError(
                "{} has an incorrect seed declaration".format(manifest_path)
            )

    return (
        "{} seeds; {} requests each; E1 request count remains provisional"
        .format(len(seeds), expected_requests)
    )

def verify_plans():
    runner = ROOT / "scripts/run_all_experiments.py"

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")

    result = subprocess.run(
        [sys.executable, str(runner)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )

    print(result.stdout)

    if result.returncode != 0:
        raise RuntimeError(
            "Main E1-E5 runner failed with exit code {}".format(
                result.returncode
            )
        )

    expected = [
        "Registered arms: A1, A2, A3, A4, A5",
        "Registered arms: B1, B2, B3",
        "Registered arms: C1, C2",
        "Registered arms: D1, D2",
        "Registered arms: E5-A, E5-B",
        "Experiments checked: 5",
        "Failures: 0",
    ]

    missing = [item for item in expected if item not in result.stdout]
    if missing:
        raise RuntimeError(
            "Main runner output missing expected evidence: "
            + "; ".join(missing)
        )

    return "5/5 main-runner dry-runs; all 14 enabled arms registered"


def main():
    checks = [
        ("Python >=3.10", lambda: sys.version_info >= (3, 10)),
        ("Dependencies", verify_dependencies),
        ("Dataset checksums", verify_checksums),
        ("Dataset row counts", verify_datasets),
        ("E1-E5 dry-runs", verify_plans),
    ]
    passed = 0
    for label, fn in checks:
        try:
            value = fn()
            if value is False:
                raise RuntimeError("Python 3.10 or newer required")
            print("PASS:", label, value if value is not True else "")
            passed += 1
        except Exception as exc:
            print("FAIL:", label, type(exc).__name__, str(exc))
    print("\nRESULT:", passed, "/", len(checks), "checks passed")
    print("No official experiments were executed.")
    return 0 if passed == len(checks) else 1

if __name__ == "__main__":
    sys.exit(main())
