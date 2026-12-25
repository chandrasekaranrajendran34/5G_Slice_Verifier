# CSV Data Dictionary
## 5G Slice Verifier - E1 to E5

All generated input records are synthetic.

## 1. service_requests.csv

One row represents one incoming service request.

| Column | Type | Description |
|---|---|---|
| request_id | string | Unique request identifier |
| tenant_id | string | Synthetic tenant identifier |
| arrival_time_s | float | Request arrival time in seconds |
| service_type | string | eMBB, URLLC or mMTC |
| bandwidth_mbps | float | Requested bandwidth in Mbps |
| compute_vcpu | float | Requested compute in vCPU |
| memory_gb | float | Requested memory in GB |
| latency_requirement_ms | float | Maximum requested latency in milliseconds |
| reliability_requirement | float | Minimum reliability, 0 to 1 |
| priority | integer | Priority from 1 to 5 |
| duration_s | float | Requested service duration in seconds |
| isolation_level | string | standard, dedicated or strict |

## 2. network_capacity_snapshots.csv

One row represents an exogenous network-capacity snapshot.

| Column | Type | Description |
|---|---|---|
| capacity_snapshot_id | string | Unique snapshot identifier |
| timestamp_s | float | Snapshot timestamp in seconds |
| network_id | string | Synthetic network identifier |
| total_bandwidth_mbps | float | Total bandwidth |
| available_bandwidth_mbps | float | Initial/exogenous available bandwidth |
| total_compute_vcpu | float | Total compute capacity |
| available_compute_vcpu | float | Initial/exogenous available compute |
| total_memory_gb | float | Total memory capacity |
| available_memory_gb | float | Initial/exogenous available memory |
| baseline_latency_ms | float | Baseline latency in milliseconds |
| capacity_status | string | normal, near_capacity or overloaded |

Available resources must not exceed total resources.

Each request must be associated with the latest snapshot
whose timestamp is less than or equal to its arrival time.

Each comparison method maintains its own dynamic resource
state, derived from the same initial snapshots and its decisions.

## 3. sla_policies.csv

One row represents a service-specific SLA policy.

| Column | Type | Description |
|---|---|---|
| policy_id | string | Unique policy identifier |
| service_type | string | eMBB, URLLC or mMTC |
| minimum_bandwidth_mbps | float | Minimum acceptable bandwidth |
| maximum_latency_ms | float | Maximum permitted latency |
| minimum_reliability | float | Minimum reliability, 0 to 1 |
| maximum_compute_vcpu | float | Policy compute limit |
| maximum_memory_gb | float | Policy memory limit |
| allowed_isolation_levels | JSON array | Permitted isolation levels |
| counter_offer_allowed | boolean | Whether negotiation is permitted |
| maximum_latency_relaxation_percent | float | Maximum permitted relaxation |
| maximum_bandwidth_reduction_percent | float | Maximum permitted reduction |

Counter-offers must not violate non-negotiable policy constraints.

## 4. admission_decisions.csv

Experiment output. Do not fabricate these records during
input dataset generation.

| Column | Type | Description |
|---|---|---|
| decision_id | string | Unique decision identifier |
| request_id | string | Associated request |
| experiment_id | string | E1, E2, E3, E4 or E5 |
| method_id | string | Comparison method |
| decision | string | admit, reject or counter_offer |
| decision_reason | string | Decision rationale |
| verifier_enabled | boolean | Whether verification was enabled |
| verifier_passed | boolean / null | Verification result |
| violated_constraints | JSON array | Violated constraints |
| counter_offer | JSON object / null | Proposed alternative terms |
| decision_latency_ms | float | Decision latency |
| timestamp_s | float | Decision timestamp |

## 5. explanations.csv

Experiment output. Explanations must be linked to actual
decisions and verifier evidence.

| Column | Type | Description |
|---|---|---|
| explanation_id | string | Unique explanation identifier |
| decision_id | string | Associated decision |
| request_id | string | Associated request |
| method_id | string | Producing method |
| explanation_text | string | Generated explanation |
| claimed_constraints | JSON array | Constraints claimed |
| evidence_constraints | JSON array | Evidence-supported constraints |
| unsupported_claims | JSON array | Claims without supporting evidence |
| faithfulness_status | string | pending, faithful, partially_faithful or unfaithful |
| faithfulness_score | float / null | Evaluated faithfulness score |
| evaluator_notes | string / null | Evaluation notes |

## 6. negotiation_records.csv

Experiment output, primarily for E4.

| Column | Type | Description |
|---|---|---|
| negotiation_id | string | Unique negotiation identifier |
| request_id | string | Associated request |
| decision_id | string | Associated counter-offer decision |
| attempt_number | integer | Negotiation attempt |
| offered_bandwidth_mbps | float | Offered bandwidth |
| offered_latency_ms | float | Offered latency |
| offered_reliability | float | Offered reliability |
| tenant_response | string | pending, accepted or rejected |
| final_verification_status | string | pending, passed, failed or not_required |
| event_timestamp_s | float | Event time |
| record_origin | string | Must be synthetic |
| negotiation_reason | string / null | Counter-offer reason |
| evaluator_notes | string / null | Additional notes |

An accepted counter-offer is not an admission until the
final configuration passes verification.

## 7. Reproducibility and provenance

Random seeds: 42, 43, 44, 45 and 46.

Seed, generator version, generation parameters and dataset
counts must be recorded in each seed's manifest.json.

Do not add undocumented columns to schema-controlled records.

## 8. Data separation

Generated input datasets:

- service_requests.csv
- network_capacity_snapshots.csv
- sla_policies.csv

Experiment outputs:

- admission_decisions.csv
- explanations.csv
- negotiation_records.csv

Experiment outputs must not be fabricated as ground truth
during input dataset generation.

## 9. request_capacity_map.csv

One row maps a service request to its independent capacity scenario.

| Column | Type | Description |
|---|---|---|
| request_id | string | Existing service request identifier |
| scenario_id | string | Unique scenario identifier within a seed |
| capacity_regime | string | normal, near_capacity or overloaded |
| capacity_snapshot_id | string | Associated initial capacity snapshot |

Every request must have exactly one mapping record.
Every mapped capacity snapshot must exist in network_capacity_snapshots.csv.

Each seed contains three independent scenarios:
normal, near_capacity and overloaded.

Each scenario contains 100 requests. Scenarios are independently
simulated and must not share dynamic resource-allocation state.
