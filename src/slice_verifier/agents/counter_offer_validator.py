"""Deterministic SLA validation for proposed counter-offers."""

from math import isfinite


class CounterOfferValidator:

    @staticmethod
    def _number(value, field):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("{} must be numeric.".format(field))
        if not isfinite(value):
            raise ValueError("{} must be finite.".format(field))
        return float(value)

    def validate(self, service_request, sla_policy, counter_offer):
        if sla_policy.get("counter_offer_allowed") is False:
            return {
                "valid": False,
                "errors": [
                    "Counter-offers are prohibited by SLA policy."
                ],
            }

        if not all(isinstance(item, dict) for item in (
            service_request, sla_policy, counter_offer
        )):
            raise TypeError("Inputs must be dictionaries.")

        errors = []

        def check_numeric(field, maximum=None, minimum=None):
            if field not in counter_offer:
                errors.append("{} missing".format(field))
                return

            try:
                value = self._number(counter_offer[field], field)
            except ValueError as exc:
                errors.append(str(exc))
                return

            if minimum is not None and value < minimum:
                errors.append("{} below minimum".format(field))
            if maximum is not None and value > maximum:
                errors.append("{} above maximum".format(field))

        original_bw = self._number(
            service_request.get("bandwidth_mbps"), "bandwidth_mbps"
        )
        proposed_bw = counter_offer.get("bandwidth_mbps")

        if isinstance(proposed_bw, bool) or not isinstance(
            proposed_bw, (int, float)
        ):
            errors.append("bandwidth_mbps missing or invalid")
        elif not isfinite(proposed_bw):
            errors.append("bandwidth_mbps must be finite")
        else:
            minimum_bw = sla_policy.get("minimum_bandwidth_mbps", 0)
            max_reduction = sla_policy.get(
                "maximum_bandwidth_reduction_percent", 0
            )
            minimum_allowed = max(
                minimum_bw,
                original_bw * (1 - max_reduction / 100.0),
            )
            if proposed_bw < minimum_allowed:
                errors.append("bandwidth reduction exceeds policy")

        check_numeric(
            "compute_vcpu",
            maximum=sla_policy.get("maximum_compute_vcpu"),
            minimum=0,
        )
        check_numeric(
            "memory_gb",
            maximum=sla_policy.get("maximum_memory_gb"),
            minimum=0,
        )

        if "latency_requirement_ms" not in counter_offer:
            errors.append("latency_requirement_ms missing")
        else:
            latency = self._number(
                counter_offer["latency_requirement_ms"],
                "latency_requirement_ms",
            )
            original_latency = self._number(
                service_request.get("latency_requirement_ms"),
                "original latency_requirement_ms",
            )
            maximum_relaxation = sla_policy.get(
                "maximum_latency_relaxation_percent", 0
            )
            if latency > original_latency * (
                1 + maximum_relaxation / 100.0
            ):
                errors.append("latency relaxation exceeds policy")

        reliability = counter_offer.get("reliability_requirement")
        minimum_reliability = sla_policy.get("minimum_reliability", 0)
        if (
            isinstance(reliability, bool)
            or not isinstance(reliability, (int, float))
            or not isfinite(reliability)
            or reliability < minimum_reliability
            or reliability > 1
        ):
            errors.append("reliability violates policy")

        allowed = sla_policy.get("allowed_isolation_levels", [])
        isolation = counter_offer.get(
            "isolation_level", service_request.get("isolation_level")
        )
        if isolation not in allowed:
            errors.append("isolation level not permitted")

        return {
            "valid": not errors,
            "errors": errors,
            "validated_by": "deterministic_counter_offer_validator",
        }
