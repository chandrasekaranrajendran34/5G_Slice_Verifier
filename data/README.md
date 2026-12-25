# 5G Slice Verifier - Research Dataset

## 1. Purpose

This directory contains synthetic datasets prepared for conference
experiments E1-E5.

The datasets support evaluation of algorithmic admission methods,
LLM-based agent architectures, deterministic verification,
SLA renegotiation and explanation faithfulness.

## 2. Dataset categories

| Dataset | Description |
|---|---|
| service_requests | Incoming 5G slice service requests |
| network_capacity | Available network resources |
| sla_policies | SLA and admission policy definitions |
| admission_decisions | Admission and verifier decisions |
| explanations | Explanation and supporting evidence |

## 3. Service types

The initial dataset covers:

- eMBB: Enhanced Mobile Broadband
- URLLC: Ultra-Reliable Low-Latency Communication
- mMTC: Massive Machine-Type Communication

## 4. Reproducibility

Random seeds:

42, 43, 44, 45, 46

The same underlying request workload must be reused across
comparison methods within each seed.

## 5. Dataset principles

- All generated records must be identified as synthetic.
- Request identifiers must remain stable across experiments.
- Resource requirements must use consistent units.
- SLA constraints must be explicit.
- Network capacity must be consistent with available resources.
- Counter-offers must respect non-negotiable policy constraints.
- Raw generated datasets must not be overwritten by experiment outputs.
- Dataset generation parameters and software versions must be recorded.

## 6. Experiment usage

| Experiment | Dataset usage |
|---|---|
| E1 | Requests, capacity and SLA policies |
| E2 | Common requests and capacity |
| E3 | Requests, capacity and verifier evidence |
| E4 | Requests, capacity, SLA policies and negotiation records |
| E5 | Admission decisions and explanation evidence |

## 7. Data status

The schemas have been created and JSON syntax validated.

Dataset generation and semantic validation are pending.

No experimental results are stored in this directory at this stage.
