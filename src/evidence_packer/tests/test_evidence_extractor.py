from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from evidence_packer.llm.evidence_extractor import (
    EvidenceExtractionResponse,
    extract_supporting_evidence,
)
from evidence_packer.models.fhir_models import ClinicalNote
from evidence_packer.scoring import NoteMetadata
from evidence_packer.strategy.evidence_mapper import EvidencePlan


class FakeInstructorClient:
    def create(self, *args, **kwargs) -> EvidenceExtractionResponse:
        return EvidenceExtractionResponse(
            excerpts=["Authorization approval is documented in the chart."]
        )


class HallucinatingInstructorClient:
    def create(self, *args, **kwargs) -> EvidenceExtractionResponse:
        return EvidenceExtractionResponse(
            excerpts=["Authorization approval is documented in the chart."]
        )


class EvidenceExtractorTests(unittest.TestCase):
    def test_section_match_alone_does_not_select_unrelated_text(self):
        note = ClinicalNote("note", "Unrelated.", NoteMetadata(section_type="authorization"))
        plan = EvidencePlan("prior_auth_missing", ["authorization"], ["approval"])
        self.assertEqual(extract_supporting_evidence([note], plan, "Missing approval"), [])

    def test_instructor_path_returns_structured_excerpts(self) -> None:
        notes = [
            ClinicalNote(
                source="note.txt",
                text="Authorization approval is documented in the chart.",
            )
        ]
        plan = EvidencePlan(
            category="prior_auth_missing",
            required_documents=["authorization"],
            search_terms=["authorization", "prior auth"],
        )
        excerpts = extract_supporting_evidence(
            notes,
            plan,
            "Missing authorization",
            use_ai=True,
            client=FakeInstructorClient(),
        )
        self.assertEqual(len(excerpts), 1)
        self.assertEqual(excerpts[0].confidence, 0.35)
        deterministic = extract_supporting_evidence(notes, plan, "Missing authorization")
        self.assertIsNotNone(excerpts[0].score_breakdown)
        self.assertEqual(excerpts[0].score_breakdown, deterministic[0].score_breakdown)

    def test_instructor_path_rejects_non_verbatim_ai_excerpts(self) -> None:
        notes = [
            ClinicalNote(
                source="note.txt",
                text="Authorization was requested, but no approval is present in this note.",
            )
        ]
        plan = EvidencePlan(
            category="prior_auth_missing",
            required_documents=["authorization"],
            search_terms=["authorization", "prior auth"],
        )
        excerpts = extract_supporting_evidence(
            notes,
            plan,
            "Missing authorization",
            use_ai=True,
            client=HallucinatingInstructorClient(),
        )
        self.assertEqual(excerpts, [])

    def test_instructor_path_falls_back_to_heuristics(self) -> None:
        notes = [
            ClinicalNote(
                source="note.txt",
                text="Prior auth was approved yesterday. Referral number is in the chart.",
            )
        ]
        plan = EvidencePlan(
            category="prior_auth_missing",
            required_documents=["authorization"],
            search_terms=["authorization", "prior auth"],
        )
        excerpts = extract_supporting_evidence(notes, plan, "Missing authorization", use_ai=True)
        self.assertGreaterEqual(len(excerpts), 1)


if __name__ == "__main__":
    unittest.main()
