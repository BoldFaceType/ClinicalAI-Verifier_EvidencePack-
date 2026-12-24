from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel

from evidence_packer.ai.contracts import CandidateEvidence, EvidenceVerificationResult
from evidence_packer.ai.prompts import SYSTEM_PROMPT, build_user_prompt
from evidence_packer.ai.verifier import verify_candidate_evidence
from evidence_packer.models.fhir_models import ClinicalNote, EvidenceExcerpt
from evidence_packer.scoring import score_candidate
from evidence_packer.strategy.evidence_mapper import EvidencePlan


class SupportsResponses(Protocol):
    def create(self, *args: Any, **kwargs: Any) -> Any: ...


@dataclass
class OpenAIClientAdapter:
    client: Any
    model: str | None = None

    def create(self, *args: Any, **kwargs: Any) -> Any:
        kwargs.pop("response_model", None)
        if self.model:
            kwargs["model"] = self.model
        kwargs.setdefault("response_format", {"type": "json_object"})
        response = self.client.chat.completions.create(*args, **kwargs)
        content = response.choices[0].message.content
        return EvidenceExtractionResponse.model_validate(json.loads(content))


class EvidenceExtractionResponse(BaseModel):
    excerpts: list[str]


def extract_supporting_evidence(
    notes: list[ClinicalNote],
    plan: EvidencePlan,
    denial_text: str,
    *,
    use_ai: bool = False,
    client: SupportsResponses | None = None,
) -> list[EvidenceExcerpt]:
    excerpts, _audit = extract_supporting_evidence_with_audit(
        notes,
        plan,
        denial_text,
        use_ai=use_ai,
        client=client,
    )
    return excerpts


def extract_supporting_evidence_with_audit(
    notes: list[ClinicalNote],
    plan: EvidencePlan,
    denial_text: str,
    *,
    use_ai: bool = False,
    client: SupportsResponses | None = None,
) -> tuple[list[EvidenceExcerpt], EvidenceVerificationResult | None]:
    excerpts, audit, _ = extract_with_status(notes, plan, denial_text, use_ai=use_ai, client=client)
    return excerpts, audit


class _AIUnavailable(Exception):
    """Only fixed reason codes may cross the provider boundary."""


def extract_with_status(
    notes: list[ClinicalNote],
    plan: EvidencePlan,
    denial_text: str,
    *,
    use_ai: bool,
    client: SupportsResponses | None = None,
) -> tuple[list[EvidenceExcerpt], EvidenceVerificationResult | None, str | None]:
    reason = None
    if use_ai:
        try:
            excerpts, audit = _extract_with_instructor(notes, plan, denial_text, client=client)
            return excerpts, audit, None
        except _AIUnavailable as exc:
            reason = str(exc)

    excerpts: list[EvidenceExcerpt] = []
    for note in notes:
        best = None
        for sentence in _split_sentences(note.text):
            breakdown = score_candidate(
                quote=sentence,
                note_text=note.text,
                metadata=note.metadata,
                search_terms=plan.search_terms,
                denial_text=denial_text,
                expected_sections=plan.required_documents,
            ).breakdown
            # Note-wide metadata alone cannot identify a supporting sentence.
            if not breakdown or not any(
                feature.value
                for feature in breakdown.features
                if feature.name in {"keyword_overlap", "denial_term_overlap"}
            ):
                continue
            if best is None or breakdown.weighted_sum > best.weighted_sum:
                best = breakdown
                best_excerpt = sentence
        if best:
            excerpts.append(
                EvidenceExcerpt(
                    source=note.source,
                    excerpt=best_excerpt,
                    confidence=best.score,
                    score_breakdown=best.to_dict(),
                )
            )
    excerpts.sort(key=lambda item: (-item.confidence, item.source, item.excerpt))
    return excerpts, None, reason


def _extract_with_instructor(
    notes: list[ClinicalNote],
    plan: EvidencePlan,
    denial_text: str,
    *,
    client: SupportsResponses | None = None,
) -> tuple[list[EvidenceExcerpt], EvidenceVerificationResult | None]:
    try:
        active_client = client or _build_instructor_client()
    except ImportError:
        raise _AIUnavailable("sdk_missing") from None
    except Exception:
        raise _AIUnavailable("provider_error") from None
    if active_client is None:
        raise _AIUnavailable("credentials_missing")

    candidates: list[CandidateEvidence] = []
    for note in notes:
        try:
            response = active_client.create(
                model="gpt-4.1-mini",
                response_model=EvidenceExtractionResponse,
                messages=[
                    {
                        "role": "system",
                        "content": SYSTEM_PROMPT,
                    },
                    {
                        "role": "user",
                        "content": build_user_prompt(
                            denial_text=denial_text,
                            strategy_category=plan.category,
                            search_terms=plan.search_terms,
                            note_text=note.text,
                        ),
                    },
                ],
            )
            proposals = EvidenceExtractionResponse(excerpts=response.excerpts).excerpts
        except Exception:
            raise _AIUnavailable("provider_error") from None
        for excerpt in proposals[:3]:
            cleaned = excerpt.strip()
            if cleaned:
                candidates.append(
                    CandidateEvidence(
                        source=note.source,
                        quote=cleaned,
                        rationale=f"AI-selected evidence for {plan.category}.",
                    )
                )
    audit = verify_candidate_evidence(
        candidates,
        notes,
        search_terms=tuple(plan.search_terms),
        denial_text=denial_text,
        expected_sections=tuple(plan.required_documents),
    )
    excerpts = [
        EvidenceExcerpt(
            source=item.source,
            excerpt=item.excerpt,
            confidence=item.confidence,
            score_breakdown=item.score_breakdown,
        )
        for item in audit.verified
    ]
    excerpts.sort(key=lambda item: (-item.confidence, item.source, item.excerpt))
    return excerpts, audit


def _build_instructor_client() -> SupportsResponses | None:
    from openai import AzureOpenAI, OpenAI

    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    azure_key = os.getenv("AZURE_OPENAI_API_KEY")
    azure_deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT")
    if azure_endpoint and azure_key and azure_deployment:
        return OpenAIClientAdapter(
            client=AzureOpenAI(
                azure_endpoint=azure_endpoint,
                api_key=azure_key,
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            ),
            model=azure_deployment,
        )

    if os.getenv("OPENAI_API_KEY"):
        return OpenAIClientAdapter(
            client=OpenAI(),
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        )
    return None


def _split_sentences(text: str) -> list[str]:
    sentences = [part.strip() for part in text.split(".") if part.strip()]
    return sentences or [text.strip()]
