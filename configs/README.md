# Experiment Configurations

This directory contains the version-controlled configuration files for
experiments E1–E6.

## Reproducibility rules

- Use random seeds: 42, 43, 44, 45, 46.
- Use matched workloads when comparing methods.
- Keep experiment parameters fixed across comparison arms unless the
  experiment explicitly studies that parameter.
- Record model name, model version, inference settings and runtime.
- Do not overwrite previously generated experiment results.
- Record configuration changes in the project decision log.

## Experiments

| ID | Experiment | Main objective |
|---|---|---|
| E1 | Baseline comparison | Compare admission strategies |
| E2 | Agent comparison | Compare single-agent and multi-agent approaches |
| E3 | Verifier ablation | Measure the effect of deterministic verification |
| E4 | SLA renegotiation | Evaluate feasible counter-offers |
| E5 | Explanation faithfulness | Evaluate explanation correctness |
| E6 | Latency and robustness | Evaluate runtime and decision stability |
