from __future__ import annotations

from dataclasses import dataclass

from evidence_packer.models.fhir_models import DenialDecision


@dataclass(frozen=True)
class EvidencePlan:
    category: str
    required_documents: list[str]
    search_terms: list[str]


@dataclass(frozen=True)
class StrategyRule:
    category: str
    keywords: tuple[str, ...]
    required_documents: tuple[str, ...]
    search_terms: tuple[str, ...]


CATALOG = (
    StrategyRule(
        "prior_auth_missing",
        ("auth",),
        ("authorization", "denial_letter", "claim_summary"),
        ("authorization", "approved", "prior auth", "referral"),
    ),
    StrategyRule(
        "medical_necessity",
        ("necess", "clinical"),
        ("clinical_notes", "denial_letter", "claim_summary"),
        ("medical necessity", "symptoms", "assessment", "plan"),
    ),
    StrategyRule(
        "conservative_therapy_missing",
        ("conservative therapy", "conservative treatment", "physical therapy"),
        ("pt_notes", "pcp_notes", "medication_history"),
        ("physical therapy", "conservative", "medication", "PCP"),
    ),
)


def resolve_evidence_strategy(decision: DenialDecision) -> EvidencePlan:
    for field in (decision.denial_code, decision.denial_text):
        text = field.casefold().replace("-", " ").replace("_", " ")
        for rule in CATALOG:
            if any(keyword in text for keyword in rule.keywords):
                return EvidencePlan(
                    rule.category, list(rule.required_documents), list(rule.search_terms)
                )
    return EvidencePlan("unmapped", [], [])
