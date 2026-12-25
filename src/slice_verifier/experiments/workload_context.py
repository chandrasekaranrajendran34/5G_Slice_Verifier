"""Resolve matched request, capacity and SLA inputs."""

from slice_verifier.simulator.dataset_loader import load_seed_dataset


class WorkloadContextError(ValueError):
    """Raised when workload references are inconsistent."""


class WorkloadContext:

    def __init__(self, dataset):
        self.dataset = dataset

        self.requests = {
            item["request_id"]: item
            for item in dataset["service_requests"]
        }

        self.capacities = {
            item["capacity_snapshot_id"]: item
            for item in dataset["capacity_snapshots"]
        }

        self.policies = dataset["sla_policies"]

        self.mappings = {
            item["request_id"]: item
            for item in dataset["request_capacity_map"]
        }

        if len(self.requests) != len(dataset["service_requests"]):
            raise WorkloadContextError("Duplicate request IDs")

        if len(self.capacities) != len(dataset["capacity_snapshots"]):
            raise WorkloadContextError("Duplicate capacity snapshot IDs")

        if len(self.mappings) != len(dataset["request_capacity_map"]):
            raise WorkloadContextError("Duplicate request mappings")

        if set(self.requests) != set(self.mappings):
            raise WorkloadContextError(
                "Request and mapping IDs do not match"
            )

        for request_id, mapping in self.mappings.items():
            if mapping["capacity_snapshot_id"] not in self.capacities:
                raise WorkloadContextError(
                    "Unknown capacity snapshot for {}".format(request_id)
                )

            service_type = self.requests[request_id]["service_type"]
            if service_type not in self.policies:
                raise WorkloadContextError(
                    "Missing SLA policy for {}".format(request_id)
                )

    @classmethod
    def load(cls, data_root, seed, expected_requests=300):
        dataset = load_seed_dataset(
            data_root,
            seed,
            expected_requests=expected_requests,
        )
        return cls(dataset)

    def resolve(self, request_id):
        if request_id not in self.requests:
            raise WorkloadContextError(
                "Unknown request ID: {}".format(request_id)
            )

        request = self.requests[request_id]
        mapping = self.mappings[request_id]

        return {
            "seed": self.dataset["seed"],
            "request": request,
            "capacity_snapshot": self.capacities[
                mapping["capacity_snapshot_id"]
            ],
            "sla_policy": self.policies[request["service_type"]],
            "capacity_regime": mapping["capacity_regime"],
            "scenario_id": mapping["scenario_id"],
        }

    def iter_requests(self):
        for request in self.dataset["service_requests"]:
            yield self.resolve(request["request_id"])
