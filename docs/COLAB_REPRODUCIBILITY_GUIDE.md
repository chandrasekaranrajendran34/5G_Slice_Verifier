# E1-E5 Google Colab Reproducibility Guide

## Purpose
This package supports reproducible execution of conference experiments E1-E5.

## Local preparation
1. Preserve the frozen files under `data/generated/`.
2. Verify `data/generated/SHA256SUMS`.
3. Validate all five experiment configurations using the dry-run runner.
4. Commit and push approved source changes to GitHub.
5. Build the ZIP using `scripts/prepare_reproducibility_zip.py`.

## Google Colab
1. Open the notebook `notebooks/Colab_E1_E5_Execution.ipynb`.
2. Upload the generated ZIP when prompted.
3. Extract the archive.
4. Install `requirements-colab.txt`.
5. Run the package validator and unit tests.
6. Review the experiment plans and output locations.
7. Execute E1-E5 only after explicit research approval.

## Reproducibility controls
- Seeds: 42, 43, 44, 45, 46.
- Matched workloads across comparison arms.
- 300 frozen requests per seed.
- Frozen data is verified using SHA-256.
- Existing result directories must not be overwritten.
- Do not regenerate frozen datasets.
- Record runtime, package versions, configuration and execution metadata.

## Scope and limitations
This package covers E1-E5 only. E6 is excluded.
E5 structural evidence checks are not human-rated semantic faithfulness.
No network-level performance or SLA gains should be claimed without corresponding evidence.
