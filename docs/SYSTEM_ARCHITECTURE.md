# System Architecture
## Verifier-Grounded LLM Agents for Explainable 5G Slice Admission and SLA Renegotiation

**Project:** 5G_Slice_Verifier  
**Architecture version:** 1.0-draft  
**Research scope:** E1–E5  
**Execution environment:** Google Colab  
**Dataset:** Frozen synthetic workload, version 1.0

---

## 1. Architecture Objective

The proposed framework provides an explainable and policy-governed
approach to 5G network-slice admission and SLA renegotiation.

It combines algorithmic admission methods, LLM-based agent reasoning,
independent deterministic verification, and an auditable evaluation
framework.

The central design principle is:

**LLM agents may propose decisions, but deterministic verification
controls whether a proposed admission is feasible.**

The current evaluation uses synthetic workloads and a simulated
resource-allocation environment. It does not claim operational
validation on a real 5G operator network.

## 2. High-Level Architecture

The framework consists of six logical layers:

1. Input and context layer
2. Admission decision layer
3. Agent coordination layer
4. Deterministic verification layer
5. Decision and audit layer
6. Evaluation and reproducibility layer

### 2.1 Input and Context Layer

Inputs include:

- Tenant service request
- Service type: eMBB, URLLC or mMTC
- Bandwidth requirement
- Compute requirement
- Memory requirement
- Latency requirement
- Reliability requirement
- Isolation requirement
- Applicable SLA policy
- Network capacity snapshot

The input records are loaded from the frozen synthetic dataset.

### 2.2 Admission Decision Layer

The decision layer supports five E1 comparison methods:

| ID | Method | Category |
|---|---|---|
| A1 | Threshold-based admission | Rule-based |
| A2 | Greedy admission | Heuristic |
| A3 | MILP admission optimisation | Mathematical optimisation |
| A4 | Weighted multi-criteria scoring | Decision algorithm |
| A5 | LLM multi-agent framework | Proposed framework |

All comparison methods receive matched workloads and equivalent
initial resource conditions.

### 2.3 Agent Coordination Layer

The proposed A5 framework uses the following logical components:

**Analyst Agent**
- Interprets the service request.
- Extracts relevant service and SLA requirements.
- Identifies missing or ambiguous information.
- Produces a structured request representation.

**Negotiator Agent**
- Evaluates admission options.
- Proposes an admission or rejection recommendation.
- May propose an SLA counter-offer when the experiment permits it.
- Provides the reasoning and supporting evidence.

**Decision Coordinator**
- Collects agent outputs.
- Checks required fields and decision consistency.
- Sends proposed decisions to the deterministic verifier.
- Records the final decision workflow.

The agent components must not independently override deterministic
verification results.

### 2.4 Deterministic Verification Layer

The verifier is an independent, deterministic software component.

It evaluates:

1. Resource capacity feasibility.
2. SLA compliance.
3. Policy compliance.
4. Isolation requirements.
5. Validity of the proposed decision.

The verifier must not depend on LLM-generated claims as proof of
feasibility.

It must use structured input records and explicit validation rules.

A proposed admission that fails verification cannot be admitted.

### 2.5 Decision and Audit Layer

The framework supports these decision outcomes:

- ADMIT
- REJECT
- COUNTER_OFFER

A counter-offer is not a final admission.

The counter-offer workflow requires:

1. A feasible and policy-permitted alternative proposal.
2. Tenant acceptance or rejection.
3. Final deterministic verification of accepted terms.
4. Admission only after successful final verification.

All decisions must retain an auditable record containing:

- Request identifier
- Experiment identifier
- Method identifier
- Proposed decision
- Final decision
- Verification result
- Violated constraints
- Decision latency
- Relevant explanation and evidence
- Experiment seed and run metadata

### 2.6 Evaluation and Reproducibility Layer

The evaluation layer records common metrics across experiment arms.

Network and resource metrics include:

- Admission ratio
- SLA satisfaction
- Bandwidth utilisation
- Compute utilisation
- Memory utilisation
- Constraint violation rate

Decision and AI metrics include:

- Decision latency
- LLM invocation count
- Token consumption
- Counter-offer rate
- Explanation quality and faithfulness
- Verification outcomes

Metric definitions must be shared across comparison arms wherever
applicable.

## 3. Common Verification Contract

Every admission method must provide a structured proposed decision.

The verifier receives:

- Service request
- SLA policy
- Current resource state
- Proposed allocation
- Proposed decision

The verifier returns:

- Verification pass or fail
- Feasibility status
- Violated constraint identifiers
- Resource validation results
- SLA validation results
- Policy validation results
- Isolation validation results

A failed verification must prevent admission.

The verifier must be deterministic: identical structured inputs and
configuration must produce identical verification results.

## 4. Resource State Management

Each comparison arm must begin from an independent copy of the same
initial capacity state.

Resource consumption must be updated consistently after successful
admission.

Rejected requests must not consume resources.

Counter-offers must not consume resources before acceptance and final
verification.

The implementation must prevent resource over-allocation and must
record the resource state before and after each admission decision.

## 5. Experiment Mapping

### E1 - Baseline Admission Comparison

Compares A1, A2, A3, A4 and A5 under matched workloads.

### E2 - Agent Architecture Comparison

Compares:

- B1: Single LLM agent with verifier.
- B2: Analyst and negotiator agents with verifier.
- B3: Complete proposed agent framework with verifier.

The verifier implementation and feasibility rules must remain
consistent across comparison arms.

### E3 - Verifier Ablation

Measures the contribution of deterministic verification by comparing
appropriate verifier-enabled and verifier-disabled conditions.

Safety implications and feasibility violations must be explicitly
reported.

### E4 - SLA Renegotiation

Evaluates counter-offer generation, tenant responses, final
verification and successful renegotiation outcomes.

### E5 - Explanation Faithfulness

Evaluates whether explanations are supported by actual decision
records, verified constraints and available evidence.

## 6. Reproducibility Requirements

The current frozen dataset uses:

- Seeds: 42, 43, 44, 45, 46
- Requests per seed: 300
- Total requests: 1,500
- Service types: eMBB, URLLC, mMTC
- Capacity regimes: normal, near-capacity, overloaded

All experiment runs must:

- Use matched workloads where applicable.
- Preserve raw results.
- Record configuration hashes.
- Record software and model versions.
- Record model inference settings.
- Preserve run metadata.
- Avoid overwriting previous experiment results.

The frozen input dataset and its SHA-256 checksum record must remain
unchanged.

## 7. Execution Environment and Scope

The current E1-E5 experiments are designed for Google Colab.

Local development and dataset preparation are performed separately
from experimental execution.

Synthetic simulation results must not be described as real-world
operator measurements.

Open5GS and UERANSIM integration is outside the current experimental
scope unless separately approved.

## 8. Design Decisions Requiring Finalisation

The following details must be frozen before experiment execution:

1. Exact resource allocation and release rules.
2. Request ordering and tie-breaking rules.
3. Threshold values for A1.
4. Greedy selection strategy for A2.
5. MILP objective and solver configuration for A3.
6. Normalisation and weights for A4.
7. Agent prompts, model and inference settings for A5.
8. Exact SLA evaluation rules.
9. Counter-offer treatment in E1 versus E4.
10. Statistical tests and multiple-comparison procedures.

These decisions must be documented in experiment-specific protocols.

## 9. Architecture Status

**Status:** Draft

This document defines the shared logical architecture. It does not
mean that all components have been implemented or experimentally
validated.

No E1-E5 experiment execution is authorised by this document.

