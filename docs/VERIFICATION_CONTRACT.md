# Deterministic Verification Contract

**Project:** 5G_Slice_Verifier
**Version:** 1.0-draft
**Scope:** E1-E5
**Status:** Draft

## 1. Purpose

This contract defines the deterministic verification requirements
for proposed 5G network-slice admission decisions.

The verifier is an independent software component. It must not rely
on LLM-generated claims as evidence of resource or SLA feasibility.

Identical structured inputs and configuration must produce identical
verification results.

## 2. Verification Inputs

The verifier receives:

1. Service request.
2. Applicable SLA policy.
3. Current resource state.
4. Proposed resource allocation.
5. Proposed admission decision.
6. Optional simulator-derived performance estimates.

The service request, capacity and SLA records must conform to the
corresponding JSON schemas.

## 3. Resource Feasibility

### 3.1 Bandwidth

The proposed allocation must be positive and must not exceed the
currently available bandwidth.

The requested bandwidth must also satisfy the SLA minimum.

### 3.2 Compute

The requested compute allocation must not exceed available compute
capacity or the SLA maximum compute allowance.

### 3.3 Memory

The requested memory allocation must not exceed available memory
capacity or the SLA maximum memory allowance.

### 3.4 Capacity Integrity

Available resources must be non-negative and must not exceed total
resources.

A proposed admission must not cause resource over-allocation.

## 4. SLA Policy Compatibility

The verifier checks:

- Request bandwidth >= minimum SLA bandwidth.
- Request latency requirement <= maximum SLA latency.
- Request reliability requirement >= minimum SLA reliability.
- Request compute <= maximum SLA compute.
- Request memory <= maximum SLA memory.
- Requested isolation belongs to allowed isolation levels.

The request service type must match the applicable SLA policy.

These checks establish declared request-policy compatibility.

## 5. Actual SLA Performance

Actual or simulated SLA satisfaction requires evidence of achieved
service performance.

The current input schemas provide baseline network latency and
requested reliability, but do not independently establish achieved
per-request latency or reliability.

Therefore:

- Baseline latency must not be presented as achieved service latency.
- Requested reliability must not be presented as achieved reliability.
- Actual latency satisfaction requires a defined simulator-derived
  latency estimate or measurement.
- Actual reliability satisfaction requires a defined simulator-derived
  reliability estimate or measurement.

The simulator performance model must be documented and fixed before
experiment execution.

## 6. Isolation Verification

The requested isolation level must be present in the SLA policy's
allowed isolation levels.

An unsupported isolation request must fail policy verification.

## 7. Admission Decision Authority

An admission proposal may be admitted only when all required
deterministic feasibility checks pass.

A failed verification must prevent admission.

A verifier failure must be recorded with explicit violated constraint
identifiers.

The verifier must not silently modify a proposed allocation to make
it appear feasible.

## 8. Counter-offer Workflow

Counter-offers are permitted only when the applicable SLA policy
allows them.

A counter-offer must remain separate from final admission.

The workflow is:

1. Generate a permitted alternative offer.
2. Record the offered terms.
3. Obtain tenant acceptance or rejection.
4. Re-evaluate accepted terms.
5. Perform final deterministic verification.
6. Admit only after successful final verification.

Rejected or pending counter-offers must not consume resources.

## 9. Resource State Management

Each comparison arm must start from an independent copy of the
same initial capacity state.

After successful admission, the simulator reserves the allocated
bandwidth, compute and memory.

Rejected requests must not consume resources.

Resource state must be updated consistently and recorded after each
decision.

Resource release must follow the request duration and the common
simulation-time policy.

## 10. Verification Result

The verifier should return a structured result containing:

- verification_passed
- resource_feasibility
- sla_policy_compatibility
- performance_evidence_status
- isolation_compliance
- violated_constraints
- verification_reason
- verification_latency_ms

Actual SLA performance status must distinguish verified performance
from unavailable evidence.

## 11. Required Audit Information

Every verification record must retain:

- Request ID
- Experiment ID
- Method ID
- Seed
- Capacity snapshot ID
- Proposed allocation
- Verification outcome
- Violated constraints
- Resource state before and after decision
- Verification latency
- Simulator performance evidence, when available

## 12. Common Experiment Rules

The verifier implementation and verification rules must be identical
across comparison arms wherever the experiment requires a common
verifier.

E1-E5 must use the same definitions for shared resource and policy
constraints.

E3 may intentionally disable verification in an ablation arm.
Such decisions must be clearly identified and must not be confused
with verified admission.

## 13. Open Design Decisions

The following details require finalisation before experiment execution:

1. Simulator-derived latency model.
2. Simulator-derived reliability model.
3. Resource reservation and release semantics.
4. Handling of requests whose duration overlaps later arrivals.
5. Numerical tolerance for floating-point comparisons.
6. Exact counter-offer feasibility and relaxation rules.
7. Verification result schema and implementation tests.

## 14. Status

This document defines the proposed verification contract.

It does not indicate that the verifier has been implemented,
unit-tested or experimentally validated.

No E1-E5 experiment execution is authorised by this document.
