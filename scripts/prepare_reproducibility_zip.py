#!/usr/bin/env python3
"""Build a clean Colab ZIP without environments, backups or prior results."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / "dist"
ARCHIVE = OUTDIR / "5G_Slice_Verifier_Colab_E1-E5.zip"

INCLUDE = [
    "README.md", "LICENSE", "CHANGELOG.md", "pyproject.toml",
    "requirements.txt", "requirements-colab.txt", ".env.example",
    "configs", "data/generated", "data/schemas", "docs",
    "experiments", "figures", "notebooks", "scripts", "src", "tests",
]

EXCLUDED_DIRS = {".git", ".venv", "venv", ".pre_pilot_backup", "__pycache__", ".pytest_cache",
                 ".mypy_cache", "results", "dist"}
EXCLUDED_SUFFIXES = {".bak", ".pyc", ".pyo"}
EXCLUDED_NAMES = {".env"}

def files_for(path):
    if path.is_file():
        candidates = [path]
    elif path.is_dir():
        candidates = sorted(p for p in path.rglob("*") if p.is_file())
    else:
        raise FileNotFoundError(path)

    for p in candidates:
        rel = p.relative_to(ROOT)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if p.name in EXCLUDED_NAMES or p.suffix in EXCLUDED_SUFFIXES:
            continue
        yield p

def main():
    parser = argparse.ArgumentParser(
        description="Build the E1-E5 Google Colab reproducibility ZIP."
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Explicitly build and verify the reproducibility ZIP."
    )
    args = parser.parse_args()

    if not args.build:
        parser.print_help()
        print("\\nNo archive created. Use --build after GitHub is updated.")
        return 0

    OUTDIR.mkdir(parents=True, exist_ok=True)
    selected = []
    for name in INCLUDE:
        selected.extend(files_for(ROOT / name))
    selected = sorted(set(selected))

    required = [
        "requirements-colab.txt",
        "scripts/run_all_experiments.py",
        "scripts/validate_colab_package.py",
        "notebooks/Colab_E1_E5_Execution.ipynb",
        "data/generated/SHA256SUMS",
    ]
    present = {p.relative_to(ROOT).as_posix() for p in selected}
    missing = [name for name in required if name not in present]
    if missing:
        raise SystemExit("Missing required package files: " + ", ".join(missing))

    if ARCHIVE.exists():
        ARCHIVE.unlink()

    with ZipFile(ARCHIVE, "w", ZIP_DEFLATED) as zf:
        for p in selected:
            zf.write(p, p.relative_to(ROOT).as_posix())

    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    checksum_file = ARCHIVE.with_suffix(".zip.sha256")
    checksum_file.write_text("{}  {}\n".format(digest, ARCHIVE.name),
                             encoding="utf-8")

    with ZipFile(ARCHIVE, "r") as zf:
        bad = zf.testzip()
        if bad:
            raise RuntimeError("ZIP integrity failure: " + bad)

    print("ZIP:", ARCHIVE)
    print("Files:", len(selected))
    print("Bytes:", ARCHIVE.stat().st_size)
    print("SHA256:", digest)
    print("Integrity: PASS")
    print("Note: build only after approved changes have been committed and pushed.")

if __name__ == "__main__":
    main()
