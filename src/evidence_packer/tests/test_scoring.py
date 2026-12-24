import unittest
from dataclasses import replace
from hashlib import sha256

from evidence_packer.scoring import DETERMINISTIC_V1, NoteMetadata, score_candidate


class ScoringTests(unittest.TestCase):
    def test_repeatable_exact_breakdown(self):
        inputs = dict(
            quote="Referral approved",
            note_text="Referral approved.",
            search_terms=["referral", "approved"],
            denial_text="Referral/referral",
        )
        result = score_candidate(**inputs)
        self.assertEqual(result, score_candidate(**inputs))
        self.assertEqual(
            result.breakdown.to_dict(),
            {
                "scoring_version": "deterministic-v1",
                "gates": [
                    {"name": "source_found", "status": "passed"},
                    {"name": "non_empty_quote", "status": "passed"},
                    {"name": "quote_in_note", "status": "passed"},
                    {"name": "hash_match", "status": "unavailable"},
                    {"name": "date_window", "status": "unavailable"},
                ],
                "features": [
                    {
                        "name": "keyword_overlap",
                        "status": "available",
                        "value": 2,
                        "weight": 0.25,
                        "contribution": 0.5,
                    },
                    {
                        "name": "denial_term_overlap",
                        "status": "available",
                        "value": 1,
                        "weight": 0.1,
                        "contribution": 0.1,
                    },
                    *[
                        {
                            "name": name,
                            "status": "unavailable",
                            "value": None,
                            "weight": 0.1,
                            "contribution": None,
                        }
                        for name in ("date_proximity", "section_type_match", "nli_entailment")
                    ],
                ],
                "weighted_sum": 0.6,
                "score": 0.6,
            },
        )

    def test_rejections_precede_overlap_and_nli_validation(self):
        for text, quote, metadata, code in [
            (None, "", NoteMetadata(), "rejected_source_not_found"),
            ("abc", " ", NoteMetadata(), "rejected_empty_quote"),
            ("abc", "ABC", NoteMetadata(), "rejected_quote_not_found"),
            ("abc", "abc", NoteMetadata(sha256="wrong"), "rejected_hash_mismatch"),
            (
                "abc",
                "abc",
                NoteMetadata(
                    note_date="2026-02-01", window_start="2026-01-01", window_end="2026-01-31"
                ),
                "rejected_date_out_of_window",
            ),
        ]:
            with self.subTest(code=code):
                result = score_candidate(
                    note_text=text,
                    quote=quote,
                    metadata=metadata,
                    search_terms=None,
                    nli_entailment=2,
                )
                self.assertEqual(result.rejection_code, code)
                self.assertEqual(result.gates[-1].status, "failed")
                self.assertIsNone(result.breakdown)
        with self.assertRaises(ValueError):
            score_candidate(note_text="abc", quote="abc", nli_entailment=2)

    def test_available_metadata_and_explicit_nli(self):
        metadata = NoteMetadata(
            sha256(b"abc").hexdigest(), "2026-01-02", "2026-01-01", "2026-01-03", "Plan"
        )
        result = score_candidate(
            note_text="abc",
            quote="abc",
            metadata=metadata,
            nli_entailment=0.8,
            expected_sections=["plan"],
        )
        self.assertTrue(all(g.status == "passed" for g in result.gates))
        self.assertEqual([f.value for f in result.breakdown.features], [0, 0, 0.5, 1, 0.8])
        self.assertEqual(result.breakdown.score, 0.23)

    def test_weight_versions_and_clamping(self):
        with self.assertRaises(ValueError):
            replace(DETERMINISTIC_V1, keyword_overlap=0.5)
        for weight, expected in [(0.5, 0.5), (2, 0.99), (-1, 0)]:
            weights = replace(DETERMINISTIC_V1, version=f"test-{weight}", keyword_overlap=weight)
            result = score_candidate(
                note_text="abc", quote="abc", search_terms=["abc"], weights=weights
            )
            self.assertEqual(result.breakdown.scoring_version, weights.version)
            self.assertEqual(result.breakdown.score, expected)
