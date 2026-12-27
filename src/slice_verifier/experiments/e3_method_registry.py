from slice_verifier.experiments.e2_method_registry import (
    _components, _record, _verify
)
from slice_verifier.llm.mock_provider import MockLLMProvider


class E3VerifierAblationMethod:
    def __init__(self, arm_id, verification_enabled, provider=None):
        if arm_id not in ("C1", "C2"):
            raise ValueError("Unsupported E3 arm")
        self.arm_id = arm_id
        self.verification_enabled = verification_enabled
        self.components = _components(provider)

    def __call__(self, item):
        provider = self.components["provider"]
        if hasattr(provider, "reset_usage"):
            provider.reset_usage()

        request = item["request"]
        capacity = item["capacity_snapshot"]
        sla = item["sla_policy"]

        resources = self.components["resource"].assess(
            request, capacity, sla
        )
        analyst = {
            "intent_summary": "E3 verifier ablation",
            "service_type": request.get("service_type"),
            "sla_policy_id": sla.get("policy_id"),
        }
        proposal = self.components["admission"].propose(
            request, analyst, resources, sla
        )

        verification = None
        if proposal.get("decision") == "admit":
            if self.verification_enabled:
                verification = _verify(
                    request, capacity, sla, resources,
                    self.arm_id, item.get("seed", 0)
                )
                final = (
                    "admit"
                    if verification.get("verification_passed") is True
                    else "reject"
                )
            else:
                # C1 is an experimental ablation, not production-safe.
                final = "admit"
        else:
            # Counter-offers are outside this ablation.
            final = "reject"

        return _record(
            item, self.arm_id, proposal, final, verification, provider
        )

    def run_batch(self, items):
        return [self(item) for item in items]


def build_e3_method_registry(provider_factory=None):
    factory = provider_factory or MockLLMProvider
    return {
        "C1": lambda: E3VerifierAblationMethod("C1", False, factory()),
        "C2": lambda: E3VerifierAblationMethod("C2", True, factory()),
    }
