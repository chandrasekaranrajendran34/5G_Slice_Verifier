"""Provider-driven interpretation of 5G service requests."""

import json


class ProviderAnalystAgent:

    def __init__(self, provider):
        if not callable(getattr(provider, "generate", None)):
            raise TypeError("Provider must expose generate().")
        self.provider = provider

    def analyse(self, service_request, sla_policy):
        evidence = {
            "service_request": service_request,
            "sla_policy": sla_policy,
        }

        prompt = """
You are an analyst agent for 5G network slicing.

Interpret the supplied service request and SLA policy.
Return a JSON object containing:
- service_type
- intent_summary
- sla_requirements
- analysis_reason

Do not invent missing request or policy values.
Preserve the supplied evidence.

INPUT:
{}
""".format(json.dumps(evidence, sort_keys=True, default=str))

        response = self.provider.generate(
            prompt=prompt,
            task="general",
            temperature=0.1,
            max_tokens=1024,
            metadata={"agent_role": "analyst"},
        )

        if not getattr(response, "success", False):
            raise RuntimeError("Provider analyst request failed.")

        try:
            parsed = json.loads(response.content)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid analyst JSON response.") from exc

        if not isinstance(parsed, dict):
            raise ValueError("Analyst response must be a JSON object.")

        # The current mock provider returns a generic message rather
        # than the complete analyst schema. Preserve that limitation.
        summary = parsed.get("intent_summary", parsed.get("message"))
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Analyst response has no usable summary.")

        return {
            "service_type": service_request.get("service_type"),
            "intent_summary": summary,
            "sla_requirements": sla_policy,
            "analysis_reason": parsed.get("analysis_reason", summary),
            "analysis_evidence": evidence,
            "provider": response.provider,
            "model": response.model,
            "usage": response.usage,
            "llm_driven": True,
            "mock_schema_limited": (
                response.provider == "mock"
                and "intent_summary" not in parsed
            ),
        }
