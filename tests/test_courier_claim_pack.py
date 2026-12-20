# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Abu Samet Ibna Haque

import csv
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from courier_claim_pack import assess_batch, assess_claim, claim_from_mapping
from courier_claim_pack.cli import main
from courier_claim_pack.core import build_evidence_manifest, load_claims_csv, normalize_evidence_type
from courier_claim_pack.report import (
    courier_message_bn,
    courier_message_en,
    render_batch_csv,
    render_markdown,
    render_text,
    write_claim_pack,
)

AS_OF = date(2026, 12, 20)


def ready_claim(**overrides):
    data = {
        "claim_id": "DEMO-001",
        "courier": "Example Courier",
        "tracking_id": "DEMO-TRACK-001",
        "issue_type": "damaged",
        "product_name": "Fictional ceramic mug set",
        "booked_date": "2026-12-12",
        "incident_date": "2026-12-15",
        "discovered_date": "2026-12-16",
        "claim_window_days": 7,
        "declared_value_bdt": 4500,
        "product_value_bdt": 4800,
        "repair_cost_bdt": 2600,
        "delivery_charge_bdt": 120,
        "compensation_rate_percent": 50,
        "compensation_cap_bdt": 3000,
        "include_delivery_charge": True,
        "evidence": [
            "booking_receipt",
            "tracking_history",
            "invoice",
            "declared_value_proof",
            "damage_photo",
            "packaging_photo",
            "unboxing_video",
            "packing_photo",
            "repair_estimate",
            "customer_statement",
        ],
    }
    data.update(overrides)
    return claim_from_mapping(data)


class ClaimAssessmentTests(unittest.TestCase):
    def test_ready_damaged_claim_scores_100(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        self.assertEqual(assessment.status, "ready")
        self.assertEqual(assessment.grade, "A")
        self.assertEqual(assessment.readiness_score, 100)
        self.assertEqual(assessment.missing_critical, [])

    def test_claimed_and_policy_estimate_use_supplied_terms(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        self.assertEqual(assessment.value_basis_bdt, 2600)
        self.assertEqual(assessment.claimed_amount_bdt, 2720)
        self.assertEqual(assessment.policy_estimate_bdt, 1420)

    def test_missing_critical_evidence_needs_evidence(self):
        claim = ready_claim(evidence=["booking_receipt", "tracking_history", "invoice", "declared_value_proof", "packaging_photo"])
        assessment = assess_claim(claim, as_of=AS_OF)
        self.assertEqual(assessment.missing_critical, ["damage_photo"])
        self.assertEqual(assessment.status, "needs_evidence")

    def test_two_missing_critical_blocks(self):
        claim = ready_claim(evidence=["booking_receipt", "tracking_history"])
        assessment = assess_claim(claim, as_of=AS_OF)
        self.assertEqual(assessment.status, "blocked")
        self.assertGreaterEqual(len(assessment.missing_critical), 2)

    def test_deadline_open_and_days_remaining(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        self.assertEqual(assessment.deadline_date, date(2026, 12, 23))
        self.assertEqual(assessment.deadline_status, "open")
        self.assertEqual(assessment.days_remaining, 3)

    def test_deadline_due_soon(self):
        assessment = assess_claim(ready_claim(), as_of=date(2026, 12, 22))
        self.assertEqual(assessment.deadline_status, "due_soon")
        self.assertEqual(assessment.status, "needs_evidence")

    def test_overdue_claim_is_blocked(self):
        assessment = assess_claim(ready_claim(), as_of=date(2026, 12, 24))
        self.assertEqual(assessment.deadline_status, "overdue")
        self.assertEqual(assessment.status, "blocked")
        self.assertTrue(any(f.code == "claim_overdue" for f in assessment.findings))

    def test_unknown_deadline_is_explicit(self):
        assessment = assess_claim(ready_claim(claim_window_days=None), as_of=AS_OF)
        self.assertEqual(assessment.deadline_status, "unknown")
        self.assertEqual(assessment.status, "ready_deadline_unverified")

    def test_lost_claim_basis_is_capped_by_declared_value(self):
        claim = ready_claim(
            issue_type="lost",
            declared_value_bdt=3000,
            product_value_bdt=5000,
            repair_cost_bdt=None,
            compensation_rate_percent=None,
            compensation_cap_bdt=None,
            include_delivery_charge=False,
            evidence=["booking_receipt", "tracking_history", "invoice", "declared_value_proof", "packing_photo", "label_photo", "weight_record", "chat_screenshot"],
        )
        assessment = assess_claim(claim, as_of=AS_OF)
        self.assertEqual(assessment.claimed_amount_bdt, 3000)
        self.assertIsNone(assessment.policy_estimate_bdt)

    def test_cap_binding_is_reported(self):
        assessment = assess_claim(
            ready_claim(compensation_rate_percent=100, compensation_cap_bdt=1000),
            as_of=AS_OF,
        )
        self.assertEqual(assessment.policy_estimate_bdt, 1120)
        self.assertTrue(any(f.code == "cap_binding" for f in assessment.findings))

    def test_invalid_issue_type_is_error(self):
        assessment = assess_claim(ready_claim(issue_type="mystery"), as_of=AS_OF)
        self.assertEqual(assessment.status, "blocked")
        self.assertTrue(any(f.code == "invalid_issue_type" for f in assessment.findings))

    def test_negative_amount_is_error(self):
        assessment = assess_claim(ready_claim(product_value_bdt=-1), as_of=AS_OF)
        self.assertTrue(any(f.code == "negative_amount" for f in assessment.findings))

    def test_date_order_error(self):
        assessment = assess_claim(ready_claim(incident_date="2026-12-01"), as_of=AS_OF)
        self.assertTrue(any(f.code == "date_order" and f.severity == "error" for f in assessment.findings))

    def test_fragile_flag_warns_to_verify_exclusions(self):
        assessment = assess_claim(ready_claim(fragile=True), as_of=AS_OF)
        self.assertTrue(any(f.code == "fragile_exclusion_check" for f in assessment.findings))

    def test_delivered_not_received_requests_pod(self):
        claim = ready_claim(
            issue_type="delivered_not_received",
            evidence=["booking_receipt", "tracking_history", "invoice", "customer_statement"],
        )
        assessment = assess_claim(claim, as_of=AS_OF)
        self.assertTrue(any(f.code == "request_pod" for f in assessment.findings))

    def test_evidence_aliases_normalize(self):
        self.assertEqual(normalize_evidence_type("tracking screenshot"), "tracking_history")
        self.assertEqual(normalize_evidence_type("POD"), "handover_evidence")

    def test_money_and_bool_parsing_from_csv_strings(self):
        claim = claim_from_mapping(
            {
                "claim_id": "X",
                "courier": "Example",
                "tracking_id": "T",
                "issue_type": "lost",
                "declared_value_bdt": "৳4,500",
                "fragile": "yes",
                "evidence": "booking;tracking;invoice",
            }
        )
        self.assertEqual(claim.declared_value_bdt, 4500)
        self.assertTrue(claim.fragile)
        self.assertEqual(claim.evidence_types(), ["booking_receipt", "tracking_history", "invoice"])


class BatchAndManifestTests(unittest.TestCase):
    def test_batch_flags_duplicate_tracking(self):
        first = ready_claim()
        second = ready_claim(claim_id="DEMO-002")
        assessments = assess_batch([first, second], as_of=AS_OF)
        self.assertTrue(all(any(f.code == "duplicate_tracking_id" for f in a.findings) for a in assessments))
        self.assertTrue(all(a.status == "needs_evidence" for a in assessments))

    def test_csv_loader_and_batch_csv_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claims.csv"
            path.write_text(
                "claim_id,courier,tracking_id,issue_type,booked_date,incident_date,claim_window_days,declared_value_bdt,product_value_bdt,evidence\n"
                "DEMO-1,Example,TRACK-1,lost,2026-12-12,2026-12-15,7,1000,1000,booking_receipt;tracking_history;invoice;declared_value_proof\n",
                encoding="utf-8",
            )
            claims = load_claims_csv(path)
        assessments = assess_batch(claims, as_of=AS_OF)
        rows = list(csv.DictReader(io.StringIO(render_batch_csv(assessments))))
        self.assertEqual(rows[0]["claim_id"], "DEMO-1")
        self.assertEqual(rows[0]["deadline_status"], "due_soon")

    def test_evidence_manifest_hashes_and_detects_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "a.txt").write_text("same fictional evidence\n", encoding="utf-8")
            (base / "b.txt").write_text("same fictional evidence\n", encoding="utf-8")
            claim = ready_claim(
                evidence=[
                    {"type": "invoice", "reference": "a.txt"},
                    {"type": "booking_receipt", "reference": "b.txt"},
                    {"type": "tracking_history", "reference": "panel:demo"},
                    {"type": "damage_photo", "reference": "missing.jpg"},
                ]
            )
            manifest = build_evidence_manifest(claim, base_dir=base)
        self.assertTrue(manifest[0]["sha256"])
        self.assertEqual(manifest[1]["duplicate_of"], "invoice")
        self.assertIsNone(manifest[2]["exists"])
        self.assertFalse(manifest[3]["exists"])


class ReportAndCliTests(unittest.TestCase):
    def test_reports_and_messages_contain_tracking_id(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        self.assertIn("DEMO-TRACK-001", render_text(assessment))
        self.assertIn("DEMO-TRACK-001", render_markdown(assessment))
        self.assertIn("DEMO-TRACK-001", courier_message_en(assessment))
        self.assertIn("DEMO-TRACK-001", courier_message_bn(assessment))

    def test_write_claim_pack_without_copying_evidence(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "pack"
            result = write_claim_pack(assessment, out)
            self.assertTrue((out / "claim-assessment.md").exists())
            self.assertTrue((out / "courier-message-bn.txt").exists())
            self.assertEqual(result["copied_evidence"], [])
            data = json.loads((out / "claim-assessment.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "ready")

    def test_write_claim_pack_refuses_nonempty_dir(self):
        assessment = assess_claim(ready_claim(), as_of=AS_OF)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "existing.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(ValueError):
                write_claim_pack(assessment, out)

    def test_cli_template_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            claim_path = Path(tmp) / "claim.json"
            claim_path.write_text(json.dumps(ready_claim().to_dict()), encoding="utf-8")
            self.assertEqual(main(["check", str(claim_path), "--as-of", "2026-12-20", "--format", "json"]), 0)
            self.assertEqual(main(["template", "--format", "csv"]), 0)

    def test_cli_strict_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            claim_path = Path(tmp) / "claim.json"
            claim = ready_claim(evidence=["booking_receipt"])
            claim_path.write_text(json.dumps(claim.to_dict()), encoding="utf-8")
            self.assertEqual(main(["check", str(claim_path), "--as-of", "2026-12-20", "--strict"]), 2)


if __name__ == "__main__":
    unittest.main()
