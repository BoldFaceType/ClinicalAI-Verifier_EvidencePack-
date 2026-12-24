from __future__ import annotations

from evidence_packer.ai.contracts import (
    CandidateEvidence,
    EvidenceVerificationResult,
    RejectedEvidence,
    VerifiedEvidence,
)
from evidence_packer.models.fhir_models import ClinicalNote
from evidence_packer.scoring import NoteMetadata, score_candidate


def verify_candidate_evidence(
    candidates: list[CandidateEvidence],
    notes: list[ClinicalNote],
    *,
    search_terms: tuple[str, ...] = (),
    denial_text: str = "",
    expected_sections: tuple[str, ...] = (),
) -> EvidenceVerificationResult:
    notes_by_source = {note.source: note for note in notes}
    verified: list[VerifiedEvidence] = []
    rejected: list[RejectedEvidence] = []

    for candidate in candidates:
        quote = candidate.quote.strip()
        source = candidate.source.strip()
        note = notes_by_source.get(source)
        outcome = score_candidate(
            quote=quote,
            note_text=note.text if note else None,
            metadata=note.metadata if note else NoteMetadata(),
            search_terms=search_terms,
            denial_text=denial_text,
            expected_sections=expected_sections,
        )
        if outcome.rejection_code:
            rejected.append(_reject(candidate, outcome.rejection_code))
            continue
        assert outcome.breakdown is not None
        verified.append(
            VerifiedEvidence(
                source=source,
                excerpt=quote,
                confidence=outcome.breakdown.score,
                score_breakdown=outcome.breakdown.to_dict(),
                rationale=candidate.rationale.strip(),
            )
        )

    verified.sort(key=lambda item: (-item.confidence, item.source, item.excerpt))
    rejected.sort(key=lambda item: (item.source, item.quote, item.verification_status))
    return EvidenceVerificationResult(verified=verified, rejected=rejected)


def _reject(candidate: CandidateEvidence, status: str) -> RejectedEvidence:
    return RejectedEvidence(
        source=candidate.source.strip(),
        quote=candidate.quote.strip(),
        rationale=candidate.rationale.strip(),
        confidence=_clamp_confidence(candidate.confidence),
        verification_status=status,
    )


def _clamp_confidence(value: float) -> float:
    return min(max(round(float(value), 2), 0.0), 0.99)
