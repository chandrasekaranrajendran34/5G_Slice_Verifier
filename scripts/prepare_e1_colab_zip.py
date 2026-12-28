#!/usr/bin/env python3
"""Build a separate E1-only Google Colab reproducibility ZIP."""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "dist"
ARCHIVE = OUTDIR / "5G_Slice_Verifier_Colab_E1.zip"

INCLUDE = [
    "README.md",
    "LICENSE",
    "pyproject.toml",
    "requirements-colab.txt",
    "configs/E1_baseline_comparison.yaml",
    "data/generated",
    "notebooks/Colab_E1_Execution.ipynb",
    "scripts/run_e1_experiment.py",
    "scripts/validate_e1_colab_package.py",
    "src",
    "tests/experiments/test_e1_execution.py",
    "tests/experiments/test_run_e1_experiment.py",
]

EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".pre_pilot_backup", "results", "dist",
}
EXCLUDED_SUFFIXES = {".bak", ".pyc", ".pyo"}
EXCLUDED_NAMES = {".env"}


def files_for(path):
    if path.is_file():
        candidates = [path]
    elif path.is_dir():
        candidates = sorted(
            p for p in path.rglob("*") if p.is_file()
        )
    else:
        raise FileNotFoundError(path)

    for item in candidates:
        relative = item.relative_to(ROOT)

        if any(part in EXCLUDED_DIRS for part in relative.parts):
            continue

        if item.name in EXCLUDED_NAMES or item.suffix in EXCLUDED_SUFFIXES:
            continue

        yield item


def main():
    parser = argparse.ArgumentParser(description="Build E1-only Colab ZIP")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()

    if not args.build:
        parser.print_help()
        print("No archive created. Use --build after GitHub is updated.")
        return 0

    selected = []

    for name in INCLUDE:
        selected.extend(files_for(ROOT / name))

    selected = sorted(set(selected))
    names = {
        p.relative_to(ROOT).as_posix()
        for p in selected
    }

    # Verify required individual files.
    required_files = {
        "README.md",
        "LICENSE",
        "pyproject.toml",
        "requirements-colab.txt",
        "configs/E1_baseline_comparison.yaml",
        "notebooks/Colab_E1_Execution.ipynb",
        "scripts/run_e1_experiment.py",
        "scripts/validate_e1_colab_package.py",
        "tests/experiments/test_e1_execution.py",
        "tests/experiments/test_run_e1_experiment.py",
    }

    missing = sorted(required_files - names)

    if missing:
        raise SystemExit(
            "Missing required package files: " + ", ".join(missing)
        )

    # Verify required directories contribute files.
    for directory in ("data/generated", "src"):
        if not any(name.startswith(directory + "/") for name in names):
            raise SystemExit(
                "Required package directory is empty or missing: " + directory
            )

    forbidden = [
        name for name in names
        if name.startswith((
            "configs/E2",
            "configs/E3",
            "configs/E4",
            "configs/E5",
        ))
        or name == "scripts/run_all_experiments.py"
        or name == "notebooks/Colab_E1_E5_Execution.ipynb"
    ]

    if forbidden:
        raise SystemExit(
            "E1 package contains forbidden workflow files: "
            + ", ".join(forbidden)
        )

    OUTDIR.mkdir(parents=True, exist_ok=True)

    if ARCHIVE.exists():
        raise SystemExit(
            "Refusing to overwrite existing ZIP: {}".format(ARCHIVE)
        )

    with ZipFile(ARCHIVE, "w", ZIP_DEFLATED) as archive:
        for item in selected:
            archive.write(
                item,
                item.relative_to(ROOT).as_posix()
            )

    with ZipFile(ARCHIVE, "r") as archive:
        bad = archive.testzip()

        if bad:
            ARCHIVE.unlink()
            raise RuntimeError("ZIP integrity failure: " + bad)

        archive_names = set(archive.namelist())

        if "scripts/run_all_experiments.py" in archive_names:
            ARCHIVE.unlink()
            raise RuntimeError(
                "E1 ZIP must not include the E1-E5 runner"
            )

    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()

    checksum = ARCHIVE.with_suffix(".zip.sha256")
    checksum.write_text(
        "{}  {}\n".format(digest, ARCHIVE.name),
        encoding="utf-8"
    )

    print("ZIP:", ARCHIVE)
    print("Files:", len(selected))
    print("Bytes:", ARCHIVE.stat().st_size)
    print("SHA256:", digest)
    print("Integrity: PASS")
    print("Scope: E1 only; E1-E5 runner and notebook excluded")


if __name__ == "__main__":
    main()
