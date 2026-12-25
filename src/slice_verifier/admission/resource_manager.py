"""
Deterministic resource reservation and release manager.

Manages bandwidth, compute and memory capacity for active services.
Does not perform admission-policy or SLA verification.
"""

import copy
import math


RESOURCE_FIELDS = (
    ("bandwidth_mbps", "available_bandwidth_mbps",
     "total_bandwidth_mbps"),
    ("compute_vcpu", "available_compute_vcpu",
     "total_compute_vcpu"),
    ("memory_gb", "available_memory_gb",
     "total_memory_gb"),
)


def _finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


class ResourceManager:
    """Manage deterministic resource reservations and releases."""

    def __init__(self, initial_capacity, tolerance=1e-9):
        if not isinstance(initial_capacity, dict):
            raise TypeError("initial_capacity must be a dictionary")

        if not _finite_number(tolerance) or tolerance < 0:
            raise ValueError("tolerance must be finite and non-negative")

        self._capacity = copy.deepcopy(initial_capacity)
        self._tolerance = float(tolerance)
        self._reservations = {}
        self._released_reservation_ids = set()
        self._events = []

        self._validate_capacity()

    def _validate_capacity(self):
        for _, available_key, total_key in RESOURCE_FIELDS:
            total = self._capacity.get(total_key)
            available = self._capacity.get(available_key)

            if not _finite_number(total) or total <= 0:
                raise ValueError(
                    "{} must be finite and positive".format(total_key)
                )

            if not _finite_number(available):
                raise ValueError(
                    "{} must be finite".format(available_key)
                )

            if available < 0 or available > total + self._tolerance:
                raise ValueError(
                    "{} must be between zero and total capacity".format(
                        available_key
                    )
                )

    def _validate_allocation(self, allocation):
        if not isinstance(allocation, dict):
            raise TypeError("allocation must be a dictionary")

        for key in (
            "bandwidth_mbps",
            "compute_vcpu",
            "memory_gb",
        ):
            value = allocation.get(key)

            if not _finite_number(value) or value <= 0:
                raise ValueError(
                    "{} must be finite and positive".format(key)
                )

    def snapshot(self):
        """Return a defensive copy of current capacity."""
        return copy.deepcopy(self._capacity)

    def active_reservations(self):
        """Return defensive copies of active reservations."""
        return copy.deepcopy(self._reservations)

    def event_log(self):
        """Return a defensive copy of the event log."""
        return copy.deepcopy(self._events)

    def reserve(
        self,
        reservation_id,
        request_id,
        allocation,
        start_time_s,
        end_time_s,
    ):
        """Atomically reserve all requested resources."""

        if not isinstance(reservation_id, str) or not reservation_id.strip():
            raise ValueError("reservation_id must be non-empty")

        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("request_id must be non-empty")

        if reservation_id in self._reservations:
            raise ValueError("reservation_id is already active")

        if reservation_id in self._released_reservation_ids:
            raise ValueError("reservation_id has already been released")

        if (
            not _finite_number(start_time_s)
            or not _finite_number(end_time_s)
            or start_time_s < 0
            or end_time_s <= start_time_s
        ):
            raise ValueError("invalid service start or end time")

        self._validate_allocation(allocation)

        # Check all resources before changing any capacity.
        insufficient = []

        for allocation_key, available_key, _ in RESOURCE_FIELDS:
            if (
                allocation[allocation_key]
                > self._capacity[available_key] + self._tolerance
            ):
                insufficient.append(allocation_key)

        if insufficient:
            raise ValueError(
                "Insufficient available resources: {}".format(
                    ", ".join(insufficient)
                )
            )

        # Apply the reservation only after all checks pass.
        for allocation_key, available_key, _ in RESOURCE_FIELDS:
            remaining = (
                self._capacity[available_key]
                - float(allocation[allocation_key])
            )

            self._capacity[available_key] = (
                0.0 if abs(remaining) <= self._tolerance else remaining
            )

        reservation = {
            "reservation_id": reservation_id,
            "request_id": request_id,
            "allocation": {
                key: float(allocation[key])
                for key in (
                    "bandwidth_mbps",
                    "compute_vcpu",
                    "memory_gb",
                )
            },
            "start_time_s": float(start_time_s),
            "end_time_s": float(end_time_s),
            "status": "active",
        }

        self._reservations[reservation_id] = reservation

        self._events.append({
            "event_type": "reservation",
            "reservation_id": reservation_id,
            "request_id": request_id,
            "event_time_s": float(start_time_s),
            "allocation": copy.deepcopy(reservation["allocation"]),
        })

        return copy.deepcopy(reservation)

    def release(self, reservation_id, release_time_s):
        """Release an active reservation after service expiry."""

        if not isinstance(reservation_id, str) or not reservation_id.strip():
            raise ValueError("reservation_id must be non-empty")

        if not _finite_number(release_time_s) or release_time_s < 0:
            raise ValueError("release_time_s must be finite and non-negative")

        if reservation_id in self._released_reservation_ids:
            raise ValueError("reservation has already been released")

        if reservation_id not in self._reservations:
            raise ValueError("active reservation not found")

        reservation = self._reservations[reservation_id]

        if release_time_s + self._tolerance < reservation["end_time_s"]:
            raise ValueError("cannot release resources before service expiry")

        allocation = reservation["allocation"]

        # Validate all restored capacities before modifying state.
        for allocation_key, available_key, total_key in RESOURCE_FIELDS:
            restored = (
                self._capacity[available_key] + allocation[allocation_key]
            )

            if restored > self._capacity[total_key] + self._tolerance:
                raise ValueError(
                    "Release would exceed total capacity: {}".format(
                        allocation_key
                    )
                )

        for allocation_key, available_key, total_key in RESOURCE_FIELDS:
            restored = (
                self._capacity[available_key] + allocation[allocation_key]
            )

            if abs(restored - self._capacity[total_key]) <= self._tolerance:
                restored = self._capacity[total_key]

            self._capacity[available_key] = restored

        released = copy.deepcopy(reservation)
        released["status"] = "released"
        released["release_time_s"] = float(release_time_s)

        del self._reservations[reservation_id]
        self._released_reservation_ids.add(reservation_id)

        self._events.append({
            "event_type": "release",
            "reservation_id": reservation_id,
            "request_id": reservation["request_id"],
            "event_time_s": float(release_time_s),
            "allocation": copy.deepcopy(allocation),
        })

        return released

    def release_expired(self, current_time_s):
        """Release expired reservations in deterministic order."""

        if not _finite_number(current_time_s) or current_time_s < 0:
            raise ValueError(
                "current_time_s must be finite and non-negative"
            )

        expired_ids = sorted(
            (
                reservation_id
                for reservation_id, reservation
                in self._reservations.items()
                if reservation["end_time_s"] <= current_time_s
            ),
            key=lambda reservation_id: (
                self._reservations[reservation_id]["end_time_s"],
                reservation_id,
            ),
        )

        return [
            self.release(reservation_id, current_time_s)
            for reservation_id in expired_ids
        ]
