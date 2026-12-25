import unittest

from slice_verifier.verification.audit_result import (
    build_verification_audit,
)


class TestVerificationAudit(unittest.TestCase):

    def setUp(self):
        self.service_request = {
            "request_id": "REQ-001",
        }

        self.sla_policy = {
            "policy_id": "POL-001",
        }

        self.verification_result = {
            "verification_scope": (
                "resource_and_policy_compatibility_only"
            ),
            "verification_passed": True,
            "resource_feasibility": True,
            "sla_policy_compatibility": True,
            "performance_evidence_status": "unavailable",
            "checks": {
                "resource": {
                    "bandwidth": True,
                    "compute": True,
                    "memory": True,
                },
                "sla": {
                    "service_type": True,
                    "bandwidth": True,
                    "compute": True,
                    "memory": True,
                    "latency": True,
                    "reliability": True,
                    "isolation": True,
                },
            },
            "violated_constraints": [],
            "verification_reason": "All checks passed.",
            "tolerance": 1e-9,
        }

    def build_record(self):
        return build_verification_audit(
            verification_id="VER-001",
            timestamp_s=100.0,
            service_request=self.service_request,
            sla_policy=self.sla_policy,
            verification_result=self.verification_result,
        )

    def test_valid_audit_record(self):
        record = self.build_record()

        self.assertEqual(record["verification_id"], "VER-001")
        self.assertEqual(record["request_id"], "REQ-001")
        self.assertEqual(record["policy_id"], "POL-001")
        self.assertTrue(record["verification_passed"])
        self.assertEqual(
            record["performance_evidence_status"],
            "unavailable",
        )

    def test_negative_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            build_verification_audit(
                "VER-002",
                -1.0,
                self.service_request,
                self.sla_policy,
                self.verification_result,
            )

    def test_non_finite_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            build_verification_audit(
                "VER-003",
                float("inf"),
                self.service_request,
                self.sla_policy,
                self.verification_result,
            )

    def test_missing_result_field_rejected(self):
        invalid_result = dict(self.verification_result)
        del invalid_result["verification_passed"]

        with self.assertRaises(ValueError):
            build_verification_audit(
                "VER-004",
                100.0,
                self.service_request,
                self.sla_policy,
                invalid_result,
            )

    def test_invalid_schema_value_rejected(self):
        invalid_result = dict(self.verification_result)
        invalid_result["performance_evidence_status"] = "available"

        with self.assertRaises(ValueError):
            build_verification_audit(
                "VER-005",
                100.0,
                self.service_request,
                self.sla_policy,
                invalid_result,
            )

    def test_empty_verification_id_rejected(self):
        with self.assertRaises(ValueError):
            build_verification_audit(
                "",
                100.0,
                self.service_request,
                self.sla_policy,
                self.verification_result,
            )

    def test_deterministic_audit_output(self):
        first = self.build_record()
        second = self.build_record()

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
