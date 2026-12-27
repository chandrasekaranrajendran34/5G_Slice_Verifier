"""Validate runtime, frozen datasets and all E1-E5 dry-run plans."""
import csv
import hashlib
import importlib
import sys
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
    for seed in (42, 43, 44, 45, 46):
        path = ROOT / "data/generated/seed_{}/service_requests.csv".format(seed)
        with path.open(encoding="utf-8", newline="") as handle:
            count = sum(1 for _ in csv.DictReader(handle))
        if count != 300:
            raise ValueError("{} has {} requests, expected 300".format(path, count))
    return "5 seeds; 300 requests each"

def verify_plans():
    from slice_verifier.experiments.experiment_runner import (
        ExperimentRunner, load_experiment_config
    )
    names = [
        "E1_baseline_comparison.yaml",
        "E2_agent_comparison.yaml",
        "E3_verifier_ablation.yaml",
        "E4_sla_renegotiation.yaml",
        "E5_explanation_faithfulness.yaml",
    ]
    for name in names:
        config = load_experiment_config(str(ROOT / "configs" / name))
        result = ExperimentRunner(config).run(dry_run=True)
        if result.get("status") != "validated_plan":
            raise ValueError("{} failed dry-run: {}".format(name, result))
    return "5/5 dry-run plans validated"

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
