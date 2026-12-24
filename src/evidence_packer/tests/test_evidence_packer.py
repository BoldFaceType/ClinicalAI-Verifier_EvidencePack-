from __future__ import annotations

import json
import sys
import unittest
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from evidence_packer.llm.evidence_extractor import EvidenceExtractionResponse
from evidence_packer.pipeline import run_packaging
from shared_core.testing import cleanup_temp_dir, make_temp_dir


class MixedAIClient:
    def create(self, *args, **kwargs) -> EvidenceExtractionResponse:
        return EvidenceExtractionResponse(
            excerpts=[
                "Prior auth was approved on 2025-08-10.",
                "The patient completed six months of conservative therapy.",
            ]
        )


class EvidencePackerTests(unittest.TestCase):
    def test_packet_denial_reasons(self):
        root = make_temp_dir("packet_reasons")
        self.addCleanup(cleanup_temp_dir, root)
        notes = root / "notes"
        notes.mkdir()
        (notes / "note.txt").write_text("Prior authorization was approved.")
        claim = root / "claim.json"
        reasons = [
            {"code": "AUTH-001", "text": "Prior authorization missing"},
            {"code": "DOC", "text": "Clinical records missing"},
            {"code": "DUP", "text": "Duplicate claim"},
        ]
        for expected in (reasons, []):
            with self.subTest(reasons=expected):
                adjudications = [
                    {"reason": {"coding": [{"code": r["code"]}], "text": r["text"]}}
                    for r in expected
                ]
                payload = {
                    "resourceType": "ClaimResponse",
                    "outcome": "error",
                    "disposition": "Review required",
                    "item": [
                        {"adjudication": adjudications[:2]},
                        {"adjudication": adjudications[2:]},
                    ]
                    if expected
                    else [],
                }
                claim.write_text(json.dumps(payload))
                out = root / str(len(expected))
                run_packaging(claim, notes, out)
                packet = json.loads((out / "packet.json").read_text())
                self.assertEqual(packet["denial_reasons"], expected)
                if expected:
                    self.assertEqual(packet["denial_code"], reasons[0]["code"])
                    self.assertEqual(packet["denial_text"], reasons[0]["text"])
                    self.assertEqual(packet["strategy_category"], "prior_auth_missing")
                else:
                    self.assertEqual(packet["denial_code"], "UNKNOWN")
                    self.assertEqual(packet["denial_text"], payload["disposition"])

    def test_note_integrity(self):
        root = make_temp_dir("note_integrity")
        self.addCleanup(cleanup_temp_dir, root)
        notes = root / "notes"
        notes.mkdir()
        claim = root / "claim.json"
        reason = {"coding": [{"code": "AUTH"}], "text": "Missing authorization"}
        claim.write_text(
            json.dumps(
                {
                    "resourceType": "ClaimResponse",
                    "outcome": "error",
                    "item": [{"adjudication": [{"reason": reason}]}],
                }
            )
        )
        text = "Prior authorization was approved"

        class ExactQuoteClient:
            def create(self, *args, **kwargs):
                return EvidenceExtractionResponse(excerpts=[text])

        day = "2025-01-01"
        dates = dict(note_date=day, window_start=day, window_end=day)
        date_error = "rejected_date_out_of_window"
        cases = [
            ({"sha256": False}, "rejected_hash_mismatch"),
            ({"sha256": ""}, "rejected_hash_mismatch"),
            ({**dates, "note_date": 0}, date_error),
            ({**dates, "window_start": []}, date_error),
            ({**dates, "window_end": ""}, date_error),
            ({"note_date": "invalid"}, date_error),
            ({**dates, "sha256": sha256(text.encode()).hexdigest()}, None),
            ({**dates, "note_date": None, "sha256": None}, None),
        ]
        for metadata, error in cases:
            (notes / "note.json").write_text(json.dumps({"text": text, **metadata}))
            for ai in (False, True):
                with self.subTest(metadata=metadata, ai=ai):
                    out = root / "out"
                    run_packaging(claim, notes, out, use_ai=ai, ai_client=ExactQuoteClient())
                    packet = json.loads((out / "packet.json").read_text())
                    excerpts = packet["evidence_excerpts"]
                    self.assertEqual(packet["appeal_ready"], error is None, excerpts)
                    self.assertEqual(len(excerpts), int(error is None))
                    if ai and error:
                        rejected = packet["ai_audit"]["rejected"]
                        self.assertEqual(rejected[0]["verification_status"], error)

    def test_run_packaging_creates_appeal_packet_for_denial(self) -> None:
        temp_path = make_temp_dir("evidence_denial")
        try:
            claim_response_json = temp_path / "claimresponse_denied.json"
            notes_dir = temp_path / "clinical_notes"
            output_dir = temp_path / "out"
            notes_dir.mkdir()
            claim_response_json.write_text(
                json.dumps(
                    {
                        "resourceType": "ClaimResponse",
                        "outcome": "error",
                        "disposition": "Authorization missing for imaging request.",
                        "item": [
                            {
                                "adjudication": [
                                    {
                                        "reason": {
                                            "coding": [{"code": "AUTH-001"}],
                                            "text": "Missing authorization",
                                        }
                                    }
                                ]
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (notes_dir / "note_1.txt").write_text(
                "Prior auth was approved on 2025-08-10. Referral number is documented in the chart.",
                encoding="utf-8",
            )
            summary = run_packaging(claim_response_json, notes_dir, output_dir)
            self.assertEqual(summary["status"], "appeal_packet_generated")
            self.assertEqual(summary["denial_code"], "AUTH-001")
            self.assertEqual(summary["strategy_category"], "prior_auth_missing")
            packet = json.loads((output_dir / "packet.json").read_text(encoding="utf-8"))
            self.assertTrue(packet["appeal_ready"])
            self.assertEqual(packet["scoring_version"], "deterministic-v1")
            excerpt = packet["evidence_excerpts"][0]
            breakdown = excerpt["score_breakdown"]
            self.assertEqual(breakdown["score"], excerpt["confidence"])
            self.assertEqual(breakdown["features"][2]["status"], "unavailable")
            self.assertEqual(packet["strategy_category"], "prior_auth_missing")
            self.assertTrue((output_dir / "appeal_packet.pdf").exists())
        finally:
            cleanup_temp_dir(temp_path)

    def test_run_packaging_returns_no_action_for_non_denial_outcome(self) -> None:
        temp_path = make_temp_dir("evidence_no_action")
        try:
            claim_response_json = temp_path / "claimresponse_paid.json"
            notes_dir = temp_path / "clinical_notes"
            output_dir = temp_path / "out"
            notes_dir.mkdir()
            claim_response_json.write_text(
                json.dumps(
                    {
                        "resourceType": "ClaimResponse",
                        "outcome": "complete",
                        "disposition": "Claim paid in full.",
                        "item": [],
                    }
                ),
                encoding="utf-8",
            )
            summary = run_packaging(claim_response_json, notes_dir, output_dir)
            self.assertEqual(summary["status"], "no_action")
            self.assertFalse(summary["output_generated"])
        finally:
            cleanup_temp_dir(temp_path)

    def test_run_packaging_rejects_non_claim_response_inputs(self) -> None:
        temp_path = make_temp_dir("evidence_invalid")
        try:
            claim_response_json = temp_path / "bad.json"
            notes_dir = temp_path / "clinical_notes"
            output_dir = temp_path / "out"
            notes_dir.mkdir()
            claim_response_json.write_text(
                json.dumps({"resourceType": "Observation"}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                run_packaging(claim_response_json, notes_dir, output_dir)
        finally:
            cleanup_temp_dir(temp_path)

    def test_run_packaging_records_ai_verification_audit(self) -> None:
        temp_path = make_temp_dir("evidence_ai_audit")
        try:
            claim_response_json = temp_path / "claimresponse_denied.json"
            notes_dir = temp_path / "clinical_notes"
            output_dir = temp_path / "out"
            notes_dir.mkdir()
            claim_response_json.write_text(
                json.dumps(
                    {
                        "resourceType": "ClaimResponse",
                        "outcome": "error",
                        "disposition": "Authorization missing for imaging request.",
                        "item": [
                            {
                                "adjudication": [
                                    {
                                        "reason": {
                                            "coding": [{"code": "AUTH-001"}],
                                            "text": "Missing authorization",
                                        }
                                    }
                                ]
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (notes_dir / "note_1.txt").write_text(
                "Prior auth was approved on 2025-08-10. Referral number is documented.",
                encoding="utf-8",
            )
            summary = run_packaging(
                claim_response_json,
                notes_dir,
                output_dir,
                use_ai=True,
                ai_client=MixedAIClient(),
            )

            self.assertEqual(summary["ai_assisted"], True)
            self.assertEqual(summary["verified_evidence_count"], 1)
            self.assertEqual(summary["rejected_evidence_count"], 1)
            packet = json.loads((output_dir / "packet.json").read_text(encoding="utf-8"))
            self.assertEqual(packet["ai_audit"]["verified_evidence_count"], 1)
            self.assertEqual(packet["ai_audit"]["rejected_evidence_count"], 1)
        finally:
            cleanup_temp_dir(temp_path)


if __name__ == "__main__":
    unittest.main()
