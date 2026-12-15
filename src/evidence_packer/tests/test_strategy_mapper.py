from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from evidence_packer.handler.parser import parse_denial_reason
from evidence_packer.models.fhir_models import DenialDecision, parse_claim_response
from evidence_packer.pipeline import run_packaging
from evidence_packer.strategy.evidence_mapper import CATALOG, resolve_evidence_strategy


class StrategyMapperTests(unittest.TestCase):
    def test_prior_auth_denial_maps_to_prior_auth_strategy(self) -> None:
        sample_path = Path(__file__).resolve().parents[3] / "samples" / "claimresponse_denied.json"
        payload = json.loads(sample_path.read_text(encoding="utf-8"))
        decision = parse_denial_reason(parse_claim_response(payload))
        strategy = resolve_evidence_strategy(decision)
        self.assertEqual(strategy.category, "prior_auth_missing")
        self.assertIn("authorization", strategy.required_documents)
        self.assertIn("prior auth", " ".join(strategy.search_terms).lower())

    def test_catalog_plans(self) -> None:
        root = Path(__file__).resolve().parents[3]
        catalog = (root / "docs/evidence_strategy_catalog.md").read_text(encoding="utf-8")
        headings = re.findall(r"^### `([^\x60]+)`$", catalog, re.MULTILINE)
        self.assertEqual(headings, [rule.category for rule in CATALOG])
        cases = {
            "prior_auth_missing": ("aUtH-001", "Missing approval"),
            "medical_necessity": ("NECESSITY-002", "Prior auth on file"),
            "conservative_therapy_missing": ("OTHER", "Missing Physical Therapy records"),
        }
        self.assertEqual(headings, list(cases))
        for category, (code, text) in cases.items():
            with self.subTest(category=category):
                plan = resolve_evidence_strategy(DenialDecision(code, text, "error", ""))
                self.assertEqual(plan.category, category)
                section = catalog.split(f"### `{category}`")[1].split("\n##")[0]
                documents, terms = section.split("Required documents:")[1].split("Search terms")
                self.assertEqual(
                    plan.required_documents, re.findall(r"^- `(.*)`$", documents, re.M)
                )
                self.assertEqual(plan.search_terms, re.findall(r"^- `(.*)`$", terms, re.M))

    def test_first_match_within_field(self):
        decision = DenialDecision("OTHER", "Clinical records and PRIOR AUTH missing", "error", "")
        self.assertEqual(resolve_evidence_strategy(decision).category, "prior_auth_missing")

    def test_unmapped_packet(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            claim = root / "claim.json"
            claim.write_text(
                json.dumps(
                    {
                        "resourceType": "ClaimResponse",
                        "outcome": "error",
                        "disposition": "Duplicate claim",
                    }
                ),
                encoding="utf-8",
            )
            notes = root / "notes"
            notes.mkdir()
            (notes / "note.txt").write_text("Duplicate claim.", encoding="utf-8")
            run_packaging(claim, notes, root / "out")
            packet = json.loads((root / "out/packet.json").read_text(encoding="utf-8"))
            self.assertEqual(packet["strategy_category"], "unmapped")
            self.assertEqual(packet["required_documents"], [])
            self.assertTrue(packet["warning"])
            self.assertFalse(packet["appeal_ready"])


if __name__ == "__main__":
    unittest.main()
