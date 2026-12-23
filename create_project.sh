#!/usr/bin/env bash

set -euo pipefail

# ==========================================
# 5G Slice Verifier
# Run from inside the project root
# ==========================================

ROOT="."

echo "Creating project structure in current directory..."

DIRS=(
    "configs"
    "docs"

    "src/slice_verifier"
    "src/slice_verifier/agents"
    "src/slice_verifier/simulator"
    "src/slice_verifier/admission"
    "src/slice_verifier/negotiation"
    "src/slice_verifier/explainability"
    "src/slice_verifier/evaluation"

    "experiments/E1_baseline_comparison"
    "experiments/E2_agent_comparison"
    "experiments/E3_verifier_ablation"
    "experiments/E4_sla_renegotiation"
    "experiments/E5_explanation_faithfulness"
    "experiments/E6_latency_robustness"

    "notebooks"
    "scripts"
    "tests"

    "data/schemas"
    "data/samples"

    "results"
    "figures"
)

for DIR in "${DIRS[@]}"; do
    mkdir -p "$DIR"
    echo "[OK] $DIR"
done

INIT_FILES=(
    "src/slice_verifier/__init__.py"
    "src/slice_verifier/agents/__init__.py"
    "src/slice_verifier/simulator/__init__.py"
    "src/slice_verifier/admission/__init__.py"
    "src/slice_verifier/negotiation/__init__.py"
    "src/slice_verifier/explainability/__init__.py"
    "src/slice_verifier/evaluation/__init__.py"
)

for FILE in "${INIT_FILES[@]}"; do
    if [[ ! -f "$FILE" ]]; then
        touch "$FILE"
        echo "[OK] $FILE"
    fi
done

echo
echo "======================================"
echo "PROJECT STRUCTURE READY"
echo "======================================"

if command -v tree >/dev/null 2>&1; then
    tree -a -I '.git'
else
    find . -not -path './.git*' -print | sort
fi

