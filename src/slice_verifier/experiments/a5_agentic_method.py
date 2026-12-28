"""A5 adapter connecting the Coordinator to the E1 experiment runner."""

import time

from slice_verifier.agents.agent_base import AgentContext
from slice_verifier.agents.coordinator_agent import CoordinatorAgent


class A5AgenticMethod:
    """Wrap the Coordinator and capture per-request provider provenance."""

    def __init__(self, coordinator=None, provider=None):
        self.coordinator = coordinator or CoordinatorAgent()
        self.provider = provider

    def __call__(
        self,
        request,
        capacity_snapshot,
        sla_policy,
        capacity_regime,
        seed,
    ):
        request_id = str(request["request_id"])
        timestamp_s = float(request.get("arrival_time_s", 0.0))

        decision_id = "A5-{}-{}".format(seed, request_id)
        verification_id = "VERIFY-{}-{}".format(seed, request_id)
        negotiation_id = "NEG-{}-{}".format(seed, request_id)

        context = AgentContext(
            conversation_id="A5-{}-{}".format(seed, request_id),
            request_id=request_id,
            correlation_id=decision_id,
            timestamp_s=timestamp_s,
            metadata={
                "experiment_id": "E1",
                "method_id": "A5",
                "capacity_regime": capacity_regime,
                "seed": seed,
            },
        )

        if self.provider is not None:
            reset_usage = getattr(self.provider, "reset_usage", None)
            if callable(reset_usage):
                reset_usage()

        started = time.perf_counter()

        result = self.coordinator.coordinate(
            service_request=request,
            sla_policy=sla_policy,
            capacity_snapshot=capacity_snapshot,
            decision_id=decision_id,
            verification_id=verification_id,
            negotiation_id=negotiation_id,
            context=context,
            event_timestamp_s=timestamp_s,
        )

        elapsed_ms = (time.perf_counter() - started) * 1000.0

        if not isinstance(result, dict):
            raise TypeError("Coordinator must return a dictionary.")

        final_decision = result.get("final_decision")

        decision_mapping = {
            "admit": "admit",
            "reject": "reject",
            "pending": "counter_offer",
            "counter_offer": "counter_offer",
        }

        if final_decision not in decision_mapping:
            raise ValueError(
                "Unsupported Coordinator final_decision: {!r}".format(
                    final_decision
                )
            )

        verification = result.get("verification")
        verification_result = (
            verification.get("verification_result")
            if isinstance(verification, dict)
            else None
        )
        if not isinstance(verification_result, dict):
            verification_result = {}

        checks = verification_result.get("checks")
        if not isinstance(checks, dict):
            checks = {}

        resource_checks = checks.get("resource")
        sla_policy_checks = checks.get("sla")
        if not isinstance(resource_checks, dict):
            resource_checks = None
        if not isinstance(sla_policy_checks, dict):
            sla_policy_checks = None

        resource_feasibility = verification_result.get(
            "resource_feasibility"
        )
        sla_policy_compatibility = verification_result.get(
            "sla_policy_compatibility"
        )
        verified_passed = verification_result.get("verification_passed")
        violated_constraints = verification_result.get(
            "violated_constraints"
        )

        evidence_complete = (
            isinstance(resource_feasibility, bool)
            and isinstance(sla_policy_compatibility, bool)
            and isinstance(verified_passed, bool)
            and isinstance(resource_checks, dict)
            and isinstance(sla_policy_checks, dict)
            and isinstance(violated_constraints, list)
        )

        evidence_status = (
            "available"
            if evidence_complete
            else "partial" if verification_result else "unavailable"
        )

        usage = {}
        provider_name = None
        model_name = None
        api_execution = False
        llm_driven = False

        if self.provider is not None:
            get_usage = getattr(self.provider, "get_usage", None)
            if callable(get_usage):
                usage = get_usage()

            provider_name = getattr(
                self.provider, "provider_name", None
            )
            model_name = getattr(self.provider, "model", None)

            api_execution = (
                provider_name == "openai_compatible"
                and isinstance(usage, dict)
                and usage.get("llm_calls", 0) > 0
            )
            llm_driven = api_execution

        return {
            "request_id": request_id,
            "decision": decision_mapping[final_decision],
            "final_decision": final_decision,
            "decision_latency_ms": elapsed_ms,
            "verification_passed": (
                verified_passed if isinstance(verified_passed, bool) else None
            ),
            "coordinator_verification_passed": result.get(
                "verification_passed"
            ),
            "resource_feasibility": (
                resource_feasibility
                if isinstance(resource_feasibility, bool)
                else None
            ),
            "sla_policy_compatibility": (
                sla_policy_compatibility
                if isinstance(sla_policy_compatibility, bool)
                else None
            ),
            "verification_evidence_status": evidence_status,
            "resource_checks": resource_checks,
            "sla_policy_checks": sla_policy_checks,
            "violated_constraints": (
                violated_constraints
                if isinstance(violated_constraints, list)
                else None
            ),
            "negotiation": result.get("negotiation"),
            "reconsiderations": result.get("reconsiderations", 0),
            "resource_reservation_performed": result.get(
                "resource_reservation_performed", False
            ),
            "performance_evidence_status": result.get(
                "performance_evidence_status", "unavailable"
            ),
            "provider": provider_name,
            "model": model_name,
            "api_execution": api_execution,
            "llm_driven": llm_driven,
            "llm_usage": usage,
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            "capacity_regime": capacity_regime,
            "seed": seed,
        }
