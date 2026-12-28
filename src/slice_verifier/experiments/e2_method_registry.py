
"""Provider-backed execution methods for E2 architecture comparison."""

from slice_verifier.llm.mock_provider import MockLLMProvider
from slice_verifier.llm.provider_decision_service import ProviderDecisionService
from slice_verifier.agents.provider_analyst_agent import ProviderAnalystAgent
from slice_verifier.agents.provider_admission_agent import ProviderAdmissionAgent
from slice_verifier.agents.provider_negotiation_agent import ProviderNegotiationAgent
from slice_verifier.agents.provider_admission_adapter import ProviderAdmissionAdapter
from slice_verifier.agents.provider_negotiation_adapter import ProviderNegotiationAdapter
from slice_verifier.agents.resource_assessor_agent import ResourceAssessorAgent
from slice_verifier.agents.verifier_agent import VerifierAgent
from slice_verifier.agents.coordinator_agent import CoordinatorAgent
from slice_verifier.agents.agent_base import AgentContext


def _components(provider=None):
    provider = provider or MockLLMProvider()
    service = ProviderDecisionService(provider)
    validator = None

    analyst = ProviderAnalystAgent(provider)
    resource = ResourceAssessorAgent()
    admission = ProviderAdmissionAgent(service)
    negotiation_agent = ProviderNegotiationAgent(service)

    return {
        "provider": provider,
        "service": service,
        "analyst": analyst,
        "resource": resource,
        "admission": admission,
        "negotiation_agent": negotiation_agent,
        "admission_adapter": ProviderAdmissionAdapter(admission),
        "negotiation_adapter": ProviderNegotiationAdapter(
            negotiation_agent, validator
        ),
        "verifier": VerifierAgent(),
    }


def _context(request, seed, arm_id):
    request_id = str(request["request_id"])
    return AgentContext(
        conversation_id="E2-{}-{}".format(arm_id, request_id),
        request_id=request_id,
        correlation_id="E2-{}-{}".format(arm_id, seed),
        timestamp_s=float(request.get("arrival_time_s", 0.0)),
    )


def _verify(request, capacity, sla, resources, arm_id, seed):
    context = _context(request, seed, arm_id)
    result = VerifierAgent().process(
        {
            "verification_id": "{}-{}-V1".format(
                arm_id, request["request_id"]
            ),
            "service_request": request,
            "allocation": resources.get("requested_allocation", {}),
            "capacity_snapshot": capacity,
            "sla_policy": sla,
        },
        context,
    )
    return result


def _record(item, arm_id, proposal, final, verification, provider, coordinator_result=None):
    request = item["request"]
    usage = provider.get_usage()

    return {
        "request_id": request["request_id"],
        "seed": item["seed"],
        "arm_id": arm_id,
        "capacity_regime": item["capacity_regime"],
        "proposed_decision": proposal,
        "decision": final,
        "final_decision": final,
        "verification_passed": (
            verification.get("verification_passed")
            if verification is not None else None
        ),
        "verification_result": (
            verification.get("verification_result")
            if verification is not None else None
        ),
        "audit_record": (
            verification.get("audit_record")
            if verification is not None else None
        ),
        "provider": getattr(provider, "provider_name", "mock"),
        "model": getattr(provider, "model", "deterministic-mock-v1"),
        "usage": usage,
        "resource_reservation_performed": False,
        "performance_evidence_status": "unavailable",
        "negotiation": (
            (coordinator_result or {}).get("negotiation")
        ),
        "reconsiderations": (
            (coordinator_result or {}).get("reconsiderations")
        ),
        "coordinator_final_decision": (
            (coordinator_result or {}).get("final_decision")
        ),
    }


class B1SingleAgentMethod:
    """Single provider admission agent with deterministic safeguards."""

    def __init__(self, provider=None):
        self.components = _components(provider)

    def __call__(self, item):
        c = self.components
        request = item["request"]
        capacity = item["capacity_snapshot"]
        sla = item["sla_policy"]
        c["provider"].reset_usage()

        resources = c["resource"].assess(request, capacity)
        analysis = {
            "intent_summary": "Single-agent architecture input",
            "service_type": request["service_type"],
            "sla_requirements": {},
        }
        result = c["admission"].propose(
            request, analysis, resources, sla
        )
        proposal = result["decision"]

        if proposal != "admit":
            final = "reject" if proposal == "counter_offer" else proposal
            return _record(
                item, "B1", proposal, final, None, c["provider"]
            )

        verification = _verify(
            request, capacity, sla, resources, "B1", item["seed"]
        )
        final = (
            "admit" if verification["verification_passed"]
            else "reject"
        )
        return _record(
            item, "B1", proposal, final, verification, c["provider"]
        )

    def run_batch(self, workload_items):
        return [self(item) for item in workload_items]


class B2MultiAgentMethod:
    """Specialist analyst, admission and negotiation workflow."""

    def __init__(self, provider=None):
        self.components = _components(provider)

    def __call__(self, item, tenant_response="pending"):
        if tenant_response not in ("pending", "accepted", "rejected"):
            raise ValueError("Unsupported tenant response")

        c = self.components
        c["provider"].reset_usage()

        request = item["request"]
        capacity = item["capacity_snapshot"]
        sla = item["sla_policy"]

        analysis = c["analyst"].analyse(request, sla)
        resources = c["resource"].assess(request, capacity)
        result = c["admission"].propose(request, analysis, resources, sla)
        proposal = result.get("decision", "reject")

        if proposal == "admit":
            verification = _verify(
                request, capacity, sla, resources, "B2", item["seed"]
            )
            final = "admit" if verification["verification_passed"] else "reject"
            return _record(
                item, "B2", proposal, final, verification, c["provider"]
            )

        if proposal != "counter_offer":
            return _record(
                item, "B2", proposal, "reject", None, c["provider"]
            )

        negotiation = dict(
            c["negotiation_agent"].propose(request, sla, resources) or {}
        )
        offer = negotiation.get("counter_offer")

        if negotiation.get("decision") != "counter_offer" or not isinstance(offer, dict):
            negotiation["validation_passed"] = False
            negotiation["validation"] = {
                "valid": False,
                "errors": ["Missing or invalid counter-offer"],
                "validated_by": "deterministic_counter_offer_validator",
            }
            final = "reject"
            verification = None
        else:
            try:
                validation = c["negotiation_agent"].validator.validate(
                    request, sla, offer
                )
            except (ValueError, TypeError, KeyError) as exc:
                validation = {
                    "valid": False,
                    "errors": [str(exc)],
                    "validated_by": "deterministic_counter_offer_validator",
                }

            negotiation["validation"] = validation
            negotiation["validation_passed"] = bool(validation.get("valid"))

            if not negotiation["validation_passed"]:
                final = "reject"
                verification = None
            elif tenant_response == "pending":
                final = "counter_offer"
                verification = None
            elif tenant_response == "rejected":
                negotiation["decision"] = "reject"
                negotiation["reason"] = "Tenant declined the counter-offer."
                final = "reject"
                verification = None
            else:
                fields = (
                    "bandwidth_mbps", "compute_vcpu", "memory_gb",
                    "latency_requirement_ms", "reliability_requirement",
                    "isolation_level",
                )
                if any(field not in offer for field in fields):
                    raise ValueError("Counter-offer is missing required fields")

                effective = dict(request)
                effective.update({field: offer[field] for field in fields})
                effective_resources = c["resource"].assess(effective, capacity)
                verification = _verify(
                    effective, capacity, sla, effective_resources,
                    "B2", item["seed"]
                )
                final = "admit" if verification["verification_passed"] else "reject"
                negotiation["decision"] = "accepted" if final == "admit" else "reject"

        evidence = {
            "negotiation": negotiation,
            "reconsiderations": 0,
            "final_decision": final,
        }
        return _record(
            item, "B2", proposal, final, verification, c["provider"],
            coordinator_result=evidence,
        )

    def run_batch(self, workload_items):
        return [self(item) for item in workload_items]


class B3HierarchicalMethod:
    """Full six-role hierarchical Coordinator architecture."""

    def __init__(self, provider=None):
        c = _components(provider)
        coordinator = CoordinatorAgent(
            analyst=c["analyst"],
            resource_assessor=c["resource"],
            admission_decision=c["admission_adapter"],
            negotiation=c["negotiation_adapter"],
            verifier=c["verifier"],
        )
        self.components = c
        self.method = coordinator

    def __call__(self, item):
        c = self.components
        request = item["request"]
        c["provider"].reset_usage()

        context = _context(request, item["seed"], "B3")
        result = self.method.coordinate(
            service_request=request,
            sla_policy=item["sla_policy"],
            capacity_snapshot=item["capacity_snapshot"],
            decision_id="B3-{}".format(request["request_id"]),
            verification_id="B3-{}-V1".format(request["request_id"]),
            context=context,
            tenant_response="pending",
            negotiation_id="B3-{}-N1".format(request["request_id"]),
            event_timestamp_s=float(request.get("arrival_time_s", 0.0)),
        )

        final = result.get("final_decision", "reject")
        verification_payload = result.get("verification") or {}
        verification = {
            "verification_passed": result.get(
                "verification_passed", False
            ),
            "verification_result": verification_payload.get(
                "verification_result"
            ),
            "audit_record": verification_payload.get("audit_record"),
        }
        return _record(
            item, "B3", result.get("proposed_decision", final),
            final, verification, c["provider"],
            coordinator_result=result,
        )

    def run_batch(self, workload_items):
        return [self(item) for item in workload_items]


def build_e2_method_registry(provider_factory=None):
    """Return factories for the three E2 comparison arms."""

    factory = provider_factory or MockLLMProvider

    return {
        "B1": lambda: B1SingleAgentMethod(factory()),
        "B2": lambda: B2MultiAgentMethod(factory()),
        "B3": lambda: B3HierarchicalMethod(factory()),
    }
