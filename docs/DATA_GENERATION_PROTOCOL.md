# Synthetic Dataset Generation Protocol
## 5G Slice Verifier - E1 to E5

## 1. Objective

Define a reproducible synthetic workload for evaluating the
5G Slice Verifier framework across experiments E1-E5.

The generated datasets are experimental inputs. They are not
measurements from a real 5G operator network.

## 2. Reproducibility

The approved initial random seed set is:

42, 43, 44, 45, 46

Each seed produces an independent workload.

Within a seed, all comparison methods must receive the same
service requests and equivalent initial network conditions.

The initial target of 300 requests per seed is provisional
and must be reviewed before dataset generation is finalised.

## 3. Service request dataset

Each service request must contain:

- Unique request identifier
- Tenant identifier
- Arrival time in seconds
- Service type
- Requested bandwidth in Mbps
- Requested compute in vCPU
- Requested memory in GB
- Maximum acceptable latency in milliseconds
- Minimum reliability
- Priority
- Requested duration in seconds
- Isolation requirement

Supported service types:

- eMBB
- URLLC
- mMTC

## 4. Network capacity dataset

Network capacity must be represented through time-indexed
capacity snapshots.

Each snapshot must identify:

- Snapshot identifier
- Timestamp in seconds
- Network identifier
- Total and available bandwidth in Mbps
- Total and available compute in vCPU
- Total and available memory in GB
- Baseline latency in milliseconds
- Capacity status

Available resources must never exceed total resources.

The capacity snapshot associated with a request must be
deterministically selected using its arrival timestamp.

## 5. SLA policy dataset

SLA policies must define service-specific requirements,
including bandwidth, latency, reliability, compute, memory,
isolation and permitted negotiation limits.

Counter-offers must not relax non-negotiable policy constraints.

## 6. Experiment input reuse

| Experiment | Required common inputs |
|---|---|
| E1 | Requests, capacity and SLA policies |
| E2 | Requests, capacity and SLA policies |
| E3 | Requests, capacity and verifier evidence |
| E4 | Requests, capacity and SLA policies |
| E5 | Actual decisions and explanation evidence |

Comparison arms within each experiment must use matched
workloads.

## 7. Output separation

Generated input data must remain separate from experiment outputs.

Admission decisions, verifier results, explanations and
negotiation outcomes must only be recorded when produced
by the relevant implementation or experiment.

No synthetic placeholder outcome may be presented as an
experimental finding.

## 8. Data validation

Validation must cover:

- Schema compliance
- Unique identifiers
- Valid service types
- Positive resource requirements
- Valid SLA ranges
- Available resources not exceeding total resources
- Valid timestamps
- Correct request-to-capacity associations
- Reproducibility of generated workloads
- Matched workload consistency across comparison methods

## 9. Provenance

Each generated seed directory must contain a manifest recording:

- Dataset identifier
- Random seed
- Generator version
- Generation parameters
- Request count
- Software version information
- Synthetic-data designation

## 10. Scientific limitations

These datasets are synthetic and cannot independently establish
performance under real operator traffic or a live 5G network.

Results must be described as synthetic simulation or
experimental evaluation, as appropriate.
