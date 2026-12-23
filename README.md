# Verifier-Grounded LLM Agents for Explainable 5G Slice Admission and SLA Renegotiation

## 1. Project Overview

This research project investigates a verifier-grounded, multi-agent Large
Language Model (LLM) framework for explainable 5G network slice admission
and Service Level Agreement (SLA) renegotiation.

The framework moves beyond conventional binary admission decisions by
supporting three possible outcomes:

1. ADMIT
2. REJECT
3. COUNTER_OFFER

When an incoming network slice request cannot be satisfied as originally
requested, the framework attempts to generate a feasible alternative SLA
counter-offer.

A deterministic verification component checks all proposed decisions
against predefined network capacity, SLA, policy and isolation constraints.

The LLM is responsible for reasoning, recommendation and explanation.
It is not the authority for determining network feasibility.

## 2. Research Objectives

The primary objectives are:

- Develop an LLM-based multi-agent framework for 5G slice admission.
- Implement deterministic verification of admission decisions.
- Support tenant-facing SLA renegotiation through feasible counter-offers.
- Generate explanations grounded in actual network constraints.
- Evaluate explanation faithfulness.
- Compare the proposed framework against conventional admission baselines.
- Evaluate decision latency and robustness.

## 3. Proposed Architecture

The framework contains three primary agents.

### 3.1 Analyst Agent

Responsibilities:

- Interpret incoming service requests.
- Extract requested SLA parameters.
- Analyse available network resources.
- Prepare structured request and network-state information.

### 3.2 Negotiator Agent

Responsibilities:

- Recommend admission, rejection or counter-offer.
- Generate alternative SLA proposals.
- Explain the proposed trade-offs.
- Coordinate with the deterministic verification component.

### 3.3 Verifier Agent

Responsibilities:

- Verify resource feasibility.
- Validate SLA constraints.
- Check network isolation and policy constraints.
- Reject invalid proposals.
- Record verification evidence.

The Verifier must use deterministic logic rather than relying on
LLM-generated assertions.

## 4. Experimental Plan

Six experiments are planned.

| ID | Experiment | Main Objective |
|----|------------|----------------|
| E1 | Baseline Comparison | Compare admission strategies |
| E2 | Agent Comparison | Compare single-agent and multi-agent approaches |
| E3 | Verifier Ablation | Evaluate deterministic verification |
| E4 | SLA Renegotiation | Evaluate feasible counter-offers |
| E5 | Explanation Faithfulness | Measure explanation correctness |
| E6 | Latency and Robustness | Evaluate execution performance |

Default random seeds:

42, 43, 44, 45, 46.

Matched workloads should be used wherever possible.

## 5. Technology Stack

| Component | Technology |
|-----------|------------|
| Programming | Python |
| Simulation | NumPy, Pandas |
| LLM | Qwen / Llama |
| Agent orchestration | LangGraph |
| Optimisation | SciPy |
| Machine Learning | Scikit-learn |
| Explainability | SHAP |
| Visualisation | Matplotlib |
| Statistics | SciPy |
| Experiment platform | Google Colab |
| Version control | Git / GitHub |

Optional dependencies will be installed only when required.

## 6. Repository Structure

```text
5G_Slice_Verifier/
|
|-- configs/
|-- docs/
|-- src/
|   |-- slice_verifier/
|       |-- agents/
|       |-- simulator/
|       |-- admission/
|       |-- negotiation/
|       |-- explainability/
|       |-- evaluation/
|
|-- experiments/
|   |-- E1_baseline_comparison/
|   |-- E2_agent_comparison/
|   |-- E3_verifier_ablation/
|   |-- E4_sla_renegotiation/
|   |-- E5_explanation_faithfulness/
|   |-- E6_latency_robustness/
|
|-- notebooks/
|-- scripts/
|-- tests/
|-- data/
|   |-- schemas/
|   |-- samples/
|
|-- results/
|-- figures/
|
|-- README.md
|-- requirements.txt
|-- pyproject.toml
|-- CHANGELOG.md
|-- .gitignore
