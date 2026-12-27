"""E5 explanation-faithfulness experiment methods."""

from slice_verifier.experiments.e2_method_registry import (
    _components,
    _record,
    _verify,
)
from slice_verifier.llm.mock_provider import MockLLMProvider


class E5ExplanationMethod:

    def __init__(
        self,
        arm_id,
        explanation_enabled,
        provider=None,
        base_method=None,
    ):
        self.arm_id = arm_id
        self.explanation_enabled = bool(explanation_enabled)
        self.base_method = base_method
        self.components = _components(
            provider if provider is not None else MockLLMProvider()
        )

    def _run_common_pipeline(self, item):
        provider = self.components["provider"]

        if hasattr(provider, "reset_usage"):
            provider.reset_usage()

        request = item["request"]
        capacity = item["capacity_snapshot"]
        sla = item["sla_policy"]

        # Actual ResourceAssessorAgent interface: request, capacity.
        resources = self.components["resource"].assess(
            request, capacity
        )

        analyst = {
            "intent_summary": "E5 common admission pipeline",
            "service_type": request.get("service_type"),
            "sla_policy_id": sla.get("policy_id"),
        }

        proposal = self.components["admission"].propose(
            request, analyst, resources, sla
        )

        verification = None

        if proposal.get("decision") == "admit":
            verification = _verify(
                request,
                capacity,
                sla,
                resources,
                "C2",
                item.get("seed", 0),
            )
            final = (
                "admit"
                if verification.get("verification_passed") is True
                else "reject"
            )
        else:
            final = "reject"

        return _record(
            item,
            "C2",
            proposal,
            final,
            verification,
            provider,
        )

    @staticmethod
    def build_explanation(record):
        decision = record.get("final_decision")
        verification = record.get("verification_passed")

        claims = [{
            "claim_id": "final_decision",
            "claim_type": "decision",
            "value": decision,
            "evidence_field": "final_decision",
        }]

        if verification is not None:
            claims.append({
                "claim_id": "verification_status",
                "claim_type": "verification_status",
                "value": verification,
                "evidence_field": "verification_passed",
            })

        supported = sum(
            1 for claim in claims
            if claim["evidence_field"] in record
            and record[claim["evidence_field"]] == claim["value"]
        )

        total = len(claims)
        unsupported = total - supported
        contradictions = int(
            verification is False and decision == "admit"
        )

        explanation = {
            "schema_version": "e5-evidence-v1",
            "decision": decision,
            "claims": claims,
            "evidence": {
                "verification_passed": verification,
                "verification_result": record.get("verification_result"),
                "audit_record": record.get("audit_record"),
            },
        }

        metrics = {
            "claim_count": total,
            "supported_claim_count": supported,
            "unsupported_claim_count": unsupported,
            "unsupported_claim_rate": (
                unsupported / total if total else 0.0
            ),
            "evidence_coverage": (
                supported / total if total else 0.0
            ),
            "decision_consistent": contradictions == 0,
            "contradiction_count": contradictions,
            "completeness": (
                1.0 if decision is not None else 0.0
            ),
            "evaluation_method": "deterministic_structural_check",
        }

        return explanation, metrics

    def __call__(self, item):
        if self.base_method is not None:
            record = self.base_method(item)
        else:
            record = self._run_common_pipeline(item)

        original_decision = record.get("final_decision")

        record["arm_id"] = self.arm_id
        record["explanation_enabled"] = self.explanation_enabled
        record["explanation"] = None
        record["explanation_metrics"] = None

        if self.explanation_enabled:
            explanation, metrics = self.build_explanation(record)
            record["explanation"] = explanation
            record["explanation_metrics"] = metrics

        if record.get("final_decision") != original_decision:
            raise RuntimeError(
                "E5 explanation layer changed the admission decision."
            )

        return record


def build_e5_method_registry(provider_factory=None):

    def make(arm_id, enabled):

        def factory():
            provider = (
                provider_factory()
                if provider_factory is not None
                else MockLLMProvider()
            )
            return E5ExplanationMethod(
                arm_id=arm_id,
                explanation_enabled=enabled,
                provider=provider,
            )

        return factory

    return {
        "E5-A": make("E5-A", False),
        "E5-B": make("E5-B", True),
    }
