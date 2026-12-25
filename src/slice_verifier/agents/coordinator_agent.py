"""
Coordinator Agent for the six-role 5G slice admission architecture.

The coordinator orchestrates specialist agents. It does not perform
resource reservations and cannot override deterministic verification.
"""

import copy
import math

from slice_verifier.agents.agent_base import BaseAgent, AgentContext
from slice_verifier.agents.analyst_agent import AnalystAgent
from slice_verifier.agents.resource_assessor_agent import (
    ResourceAssessorAgent,
)
from slice_verifier.agents.admission_decision_agent import (
    AdmissionDecisionAgent,
)
from slice_verifier.agents.negotiation_agent import NegotiationAgent
from slice_verifier.agents.verifier_agent import VerifierAgent


class CoordinatorAgent(BaseAgent):
    role = "coordinator"
    accepted_message_types = frozenset({"task_assignment"})
    response_message_type = "final_decision"

    REQUIRED_FIELDS = frozenset({
        "service_request",
        "sla_policy",
        "capacity_snapshot",
        "decision_id",
        "verification_id",
    })

    def __init__(
        self,
        analyst=None,
        resource_assessor=None,
        admission_decision=None,
        negotiation=None,
        verifier=None,
    ):
        super().__init__()

        self.analyst = analyst or AnalystAgent()
        self.resource_assessor = (
            resource_assessor or ResourceAssessorAgent()
        )
        self.admission_decision = (
            admission_decision or AdmissionDecisionAgent()
        )
        self.negotiation = negotiation or NegotiationAgent()
        self.verifier = verifier or VerifierAgent()

        self.maximum_reconsiderations = 1

    @staticmethod
    def _require_dict(value, name):
        if not isinstance(value, dict):
            raise TypeError("{} must be a dictionary".format(name))

    @staticmethod
    def _require_identifier(value, name):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "{} must be a non-empty string".format(name)
            )

    @staticmethod
    def _timestamp(value, name):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or value < 0
        ):
            raise ValueError(
                "{} must be finite and non-negative".format(name)
            )

    @staticmethod
    def _allocation(request):
        return {
            "bandwidth_mbps": request["bandwidth_mbps"],
            "compute_vcpu": request["compute_vcpu"],
            "memory_gb": request["memory_gb"],
        }

    @staticmethod
    def _effective_request(request, counter_offer):
        effective = copy.deepcopy(request)

        field_map = {
            "bandwidth_mbps": "bandwidth_mbps",
            "latency_requirement_ms": "latency_requirement_ms",
            "reliability_requirement": "reliability_requirement",
        }

        for offer_field, request_field in field_map.items():
            if offer_field in counter_offer:
                effective[request_field] = counter_offer[offer_field]

        return effective

    def _run_verifier(
        self,
        request,
        capacity,
        policy,
        verification_id,
        context,
    ):
        payload = {
            "verification_id": verification_id,
            "service_request": copy.deepcopy(request),
            "allocation": self._allocation(request),
            "capacity_snapshot": copy.deepcopy(capacity),
            "sla_policy": copy.deepcopy(policy),
        }

        return self.verifier.process(payload, context)

    def coordinate(
        self,
        service_request,
        sla_policy,
        capacity_snapshot,
        decision_id,
        verification_id,
        context,
        tenant_response="pending",
        negotiation_id=None,
        event_timestamp_s=None,
    ):
        """
        Run the admission workflow.

        The caller supplies the capacity snapshot and execution context.
        No reservation is performed by this method.
        """

        for value, name in (
            (service_request, "service_request"),
            (sla_policy, "sla_policy"),
            (capacity_snapshot, "capacity_snapshot"),
        ):
            self._require_dict(value, name)

        self._require_identifier(decision_id, "decision_id")
        self._require_identifier(verification_id, "verification_id")

        if not isinstance(context, AgentContext):
            raise TypeError("context must be an AgentContext")

        if service_request.get("request_id") != context.request_id:
            raise ValueError("Request ID does not match context")

        if tenant_response not in {"pending", "accepted", "rejected"}:
            raise ValueError("Invalid tenant_response")

        if event_timestamp_s is None:
            event_timestamp_s = context.timestamp_s

        self._timestamp(event_timestamp_s, "event_timestamp_s")

        request = copy.deepcopy(service_request)
        policy = copy.deepcopy(sla_policy)
        capacity = copy.deepcopy(capacity_snapshot)

        trace = []
        negotiation_result = None

        # Stage 1: independent intent/SLA analysis.
        analyst_result = self.analyst.analyse(request, policy)
        trace.append({
            "stage": "analyst",
            "result": copy.deepcopy(analyst_result),
        })

        # Stage 2: deterministic resource assessment.
        resource_result = self.resource_assessor.assess(
            request, capacity
        )
        trace.append({
            "stage": "resource_assessor",
            "result": copy.deepcopy(resource_result),
        })

        # Stage 3: admission proposal.
        proposal = self.admission_decision.decide(
            service_request=request,
            analyst_assessment=analyst_result,
            resource_assessment=resource_result,
            sla_policy=policy,
            decision_id=decision_id,
            timestamp_s=context.timestamp_s,
            decision_latency_ms=0.0,
        )
        trace.append({
            "stage": "admission_decision",
            "result": copy.deepcopy(proposal),
        })

        if not isinstance(proposal, dict):
            raise TypeError("Admission agent must return a dictionary")

        proposed_decision = proposal.get("decision")

        if proposed_decision not in {
            "admit", "reject", "counter_offer"
        }:
            raise ValueError("Admission agent returned an invalid decision")

        # A rejection is not converted into an admission by the verifier.
        if proposed_decision == "reject":
            return {
                "request_id": context.request_id,
                "final_decision": "reject",
                "decision_reason": proposal.get(
                    "decision_reason", "Admission proposal rejected"
                ),
                "admission_proposal": proposal,
                "verification": None,
                "negotiation": None,
                "reconsiderations": 0,
                "agent_trace": trace,
                "resource_reservation_performed": False,
                "performance_evidence_status": "unavailable",
            }

        # Stage 4: conditional counter-offer negotiation.
        if proposed_decision == "counter_offer":
            offer = proposal.get("counter_offer")

            if not isinstance(offer, dict):
                raise ValueError(
                    "Counter-offer proposal must contain a dictionary"
                )

            if not negotiation_id:
                raise ValueError(
                    "negotiation_id is required for counter-offers"
                )

            negotiation_payload = {
                "service_request": copy.deepcopy(request),
                "counter_offer": copy.deepcopy(offer),
                "current_capacity": copy.deepcopy(capacity),
                "sla_policy": copy.deepcopy(policy),
                "tenant_response": tenant_response,
                "negotiation_id": negotiation_id,
                "decision_id": decision_id,
                "attempt_number": 1,
                "event_timestamp_s": event_timestamp_s,
            }

            negotiation_result = self.negotiation.process(
                negotiation_payload, context
            )

            trace.append({
                "stage": "negotiation",
                "result": copy.deepcopy(negotiation_result),
            })

            outcome = negotiation_result.get("outcome")

            # Support the negotiation adapter's decision field while
            # maintaining the Coordinator's canonical outcome contract.
            if outcome is None:
                negotiation_decision = negotiation_result.get("decision")
                if negotiation_decision == "accepted":
                    outcome = "accepted"
                elif negotiation_decision in {"pending", "counter_offer"}:
                    outcome = "pending"
                else:
                    outcome = "rejected"

            if outcome != "accepted":
                return {
                    "request_id": context.request_id,
                    "final_decision": (
                        "pending" if outcome == "pending" else "reject"
                    ),
                    "decision_reason": (
                        "Counter-offer was not accepted"
                    ),
                    "admission_proposal": proposal,
                    "verification": None,
                    "negotiation": negotiation_result,
                    "reconsiderations": 0,
                    "agent_trace": trace,
                    "resource_reservation_performed": False,
                    "performance_evidence_status": "unavailable",
                }

            request = self._effective_request(request, offer)

            # The tenant accepted the counter-offer. This makes the
            # negotiated request an admission candidate, not an
            # automatically admitted request. Independent verification
            # below remains mandatory.
            proposal = copy.deepcopy(proposal)
            proposal["original_decision"] = "counter_offer"
            proposal["decision"] = "admit"
            proposal["decision_reason"] = (
                "Tenant accepted the counter-offer; "
                "awaiting independent deterministic verification"
            )

        # Stage 5: independent deterministic verification.
        verification = self._run_verifier(
            request,
            capacity,
            policy,
            verification_id,
            context,
        )

        trace.append({
            "stage": "verifier",
            "result": copy.deepcopy(verification),
        })

        reconsiderations = 0

        # A failed verification permits one genuine reconsideration.
        # The complete analysis, resource assessment and admission
        # proposal are repeated. No constraint is relaxed and the
        # verifier remains authoritative.
        if not verification.get("verification_passed", False):
            reconsiderations = 1

            trace.append({
                "stage": "reconsideration",
                "result": {
                    "attempt": 1,
                    "reason": "Initial deterministic verification failed",
                    "policy": (
                        "Re-run analysis, resource assessment and "
                        "admission proposal without relaxing constraints"
                    ),
                },
            })

            analyst_result = self.analyst.analyse(request, policy)
            trace.append({
                "stage": "analyst_reconsideration",
                "result": copy.deepcopy(analyst_result),
            })

            resource_result = self.resource_assessor.assess(
                request, capacity
            )
            trace.append({
                "stage": "resource_assessor_reconsideration",
                "result": copy.deepcopy(resource_result),
            })

            reconsidered_proposal = self.admission_decision.decide(
                service_request=request,
                analyst_assessment=analyst_result,
                resource_assessment=resource_result,
                sla_policy=policy,
                decision_id=decision_id + "-R1",
                timestamp_s=context.timestamp_s,
                decision_latency_ms=0.0,
            )

            trace.append({
                "stage": "admission_reconsideration",
                "result": copy.deepcopy(reconsidered_proposal),
            })

            if not isinstance(reconsidered_proposal, dict):
                raise TypeError(
                    "Reconsidered admission proposal must be a dictionary"
                )

            reconsidered_decision = reconsidered_proposal.get("decision")

            if reconsidered_decision != "admit":
                # A second counter-offer is not silently accepted.
                # Negotiation is not restarted within the bounded retry.
                proposal = reconsidered_proposal
                trace.append({
                    "stage": "reconsideration_terminated",
                    "result": {
                        "reason": (
                            "Reconsidered proposal was not an admission; "
                            "workflow fails closed"
                        ),
                        "proposal_decision": reconsidered_decision,
                    },
                })
            else:
                proposal = reconsidered_proposal

                verification = self._run_verifier(
                    request,
                    capacity,
                    policy,
                    verification_id + "-R1",
                    context,
                )

                trace.append({
                    "stage": "verifier_reconsideration",
                    "result": copy.deepcopy(verification),
                })

        passed = (
            proposal.get("decision") == "admit"
            and verification.get("verification_passed", False)
        )

        return {
            "request_id": context.request_id,
            "final_decision": "admit" if passed else "reject",
            "verification_passed": bool(
                verification.get("verification_passed", False)
            ),
            "decision_reason": (
                "Independent deterministic verification passed"
                if passed
                else "Independent deterministic verification failed "
                     "or reconsidered proposal was not admissible"
            ),
            "admission_proposal": proposal,
            "verification": verification,
            "negotiation": negotiation_result,
            "reconsiderations": reconsiderations,
            "agent_trace": trace,
            "resource_reservation_performed": False,
            "performance_evidence_status": "unavailable",
        }

    def process(self, payload, context):
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dictionary")

        missing = self.REQUIRED_FIELDS - set(payload)
        extra = set(payload) - (
            self.REQUIRED_FIELDS
            | {
                "tenant_response",
                "negotiation_id",
                "event_timestamp_s",
            }
        )

        if missing or extra:
            raise ValueError(
                "Invalid coordinator payload; missing={}, extra={}".format(
                    sorted(missing), sorted(extra)
                )
            )

        return self.coordinate(
            service_request=payload["service_request"],
            sla_policy=payload["sla_policy"],
            capacity_snapshot=payload["capacity_snapshot"],
            decision_id=payload["decision_id"],
            verification_id=payload["verification_id"],
            context=context,
            tenant_response=payload.get("tenant_response", "pending"),
            negotiation_id=payload.get("negotiation_id"),
            event_timestamp_s=payload.get("event_timestamp_s"),
        )
