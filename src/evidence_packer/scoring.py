"""Deterministic ranking signals, without model calls or calibration."""

from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from math import isfinite
from typing import Literal, Sequence


@dataclass(frozen=True)
class NoteMetadata:
    """Expected digest of UTF-8 note text and inclusive ISO date bounds."""

    sha256: str | None = None
    note_date: str | None = None
    window_start: str | None = None
    window_end: str | None = None
    section_type: str | None = None


@dataclass(frozen=True)
class GateResult:
    name: str
    status: Literal["passed", "failed", "unavailable"]


@dataclass(frozen=True)
class FeatureContribution:
    name: str
    status: Literal["available", "unavailable"]
    value: float | None
    weight: float
    contribution: float | None


@dataclass(frozen=True)
class ScoringWeights:
    version: str
    keyword_overlap: float = 0.25
    denial_term_overlap: float = 0.1
    date_proximity: float = 0.1
    section_type_match: float = 0.1
    nli_entailment: float = 0.1

    def __post_init__(self):
        if not self.version.strip():
            raise ValueError("A scoring version is required")
        for name, value in vars(self).items():
            if name == "version":
                continue
            if not isfinite(value):
                raise ValueError("Weights must be finite")
            if self.version == "deterministic-v1" and value != getattr(type(self), name):
                raise ValueError("Changed weights require a new scoring version")


DETERMINISTIC_V1 = ScoringWeights("deterministic-v1")


@dataclass(frozen=True)
class ScoreBreakdown:
    scoring_version: str
    gates: tuple[GateResult, ...]
    features: tuple[FeatureContribution, ...]
    weighted_sum: float
    score: float

    def to_dict(self) -> dict[str, object]:
        return {
            "scoring_version": self.scoring_version,
            "gates": [asdict(gate) for gate in self.gates],
            "features": [asdict(feature) for feature in self.features],
            "weighted_sum": self.weighted_sum,
            "score": self.score,
        }


@dataclass(frozen=True)
class ScoringOutcome:
    gates: tuple[GateResult, ...]
    rejection_code: str | None = None
    breakdown: ScoreBreakdown | None = None


def score_candidate(
    *,
    quote: str,
    note_text: str | None,
    search_terms: Sequence[str] = (),
    denial_text: str = "",
    metadata: NoteMetadata = NoteMetadata(),
    expected_sections: Sequence[str] = (),
    nli_entailment: float | None = None,
    weights: ScoringWeights = DETERMINISTIC_V1,
) -> ScoringOutcome:
    """Pass None for an unresolved source. Only explicit NLI scores are used."""
    quote = quote.strip()
    gates: list[GateResult] = []

    def check(name: str, result: bool | None) -> bool:
        status = "unavailable" if result is None else "passed" if result else "failed"
        gates.append(GateResult(name, status))
        return result is not False

    if not check("source_found", note_text is not None):
        return ScoringOutcome(tuple(gates), "rejected_source_not_found")
    if not check("non_empty_quote", bool(quote)):
        return ScoringOutcome(tuple(gates), "rejected_empty_quote")
    assert note_text is not None
    if not check("quote_in_note", quote in note_text):
        return ScoringOutcome(tuple(gates), "rejected_quote_not_found")

    digest_matches = None
    if metadata.sha256 is not None:
        digest_matches = (
            isinstance(metadata.sha256, str)
            and sha256(note_text.encode()).hexdigest() == metadata.sha256.lower()
        )
    if not check("hash_match", digest_matches):
        return ScoringOutcome(tuple(gates), "rejected_hash_mismatch")

    in_window = None
    try:
        start, end, observed = (
            date.fromisoformat(value) if value is not None else None
            for value in (metadata.window_start, metadata.window_end, metadata.note_date)
        )
        if start is not None and end is not None and observed is not None:
            in_window = start <= observed <= end
    except (ValueError, TypeError):
        in_window = False
    if not check("date_window", in_window):
        return ScoringOutcome(tuple(gates), "rejected_date_out_of_window")

    if nli_entailment is not None and not 0 <= nli_entailment <= 1:
        raise ValueError("NLI entailment must be between 0 and 1")
    text = quote.lower()
    denial_terms = {term.lower() for term in denial_text.replace("/", " ").split() if len(term) > 3}
    # Recency increases linearly toward the last eligible date.
    proximity = None
    if in_window:
        proximity = 1 - (end - observed).days / max(1, (end - start).days)
    section_match = None
    if (
        isinstance(metadata.section_type, str)
        and metadata.section_type.strip()
        and expected_sections
    ):
        section_match = float(
            metadata.section_type.casefold() in {s.casefold() for s in expected_sections}
        )
    values = {
        "keyword_overlap": sum(term.lower() in text for term in search_terms),
        "denial_term_overlap": sum(term in text for term in denial_terms),
        "date_proximity": proximity,
        "section_type_match": section_match,
        "nli_entailment": nli_entailment,
    }
    features = []
    for name, value in values.items():
        weight = getattr(weights, name)
        if value is None:
            features.append(FeatureContribution(name, "unavailable", None, weight, None))
        else:
            features.append(FeatureContribution(name, "available", value, weight, value * weight))
    total = round(sum(f.contribution for f in features if f.contribution is not None), 12)
    breakdown = ScoreBreakdown(
        weights.version, tuple(gates), tuple(features), total, min(0.99, max(0.0, total))
    )
    return ScoringOutcome(tuple(gates), breakdown=breakdown)
