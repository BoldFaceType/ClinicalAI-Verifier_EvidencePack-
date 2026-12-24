from __future__ import annotations

import json
import textwrap
from pathlib import Path

from evidence_packer.models.fhir_models import DenialReason, EvidenceExcerpt
from evidence_packer.scoring import DETERMINISTIC_V1
from evidence_packer.strategy.evidence_mapper import EvidencePlan


def generate_appeal_packet(
    *,
    output_dir: Path,
    published_dir: Path | None = None,
    claim_response_path: Path,
    outcome: str,
    denial_code: str,
    denial_text: str,
    evidence_plan: EvidencePlan,
    excerpts: list[EvidenceExcerpt],
    extraction: dict[str, object] | None = None,
    ai_audit: dict[str, object] | None = None,
    denial_reasons: list[DenialReason] | None = None,
    skipped_notes: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    packet_path = output_dir / "appeal_packet.pdf"
    manifest_path = output_dir / "packet.json"
    required_documents = getattr(
        evidence_plan, "required_documents", getattr(evidence_plan, "evidence_types", [])
    )
    manifest = {
        "claim_response_file": str(claim_response_path),
        "outcome": outcome,
        "denial_code": denial_code,
        "denial_text": denial_text,
        "denial_reasons": [
            {"code": reason.code, "text": reason.text} for reason in denial_reasons or []
        ],
        "strategy_category": evidence_plan.category,
        "required_documents": list(required_documents),
        "scoring_version": DETERMINISTIC_V1.version,
        "evidence_excerpts": [excerpt.__dict__ for excerpt in excerpts],
        "ai_audit": ai_audit,
        "extraction": extraction,
        "skipped_notes": skipped_notes or [],
        "appeal_ready": bool(excerpts),
        "packet_pdf": str((published_dir or output_dir) / packet_path.name),
    }
    if evidence_plan.category == "unmapped":
        manifest["warning"] = "No evidence strategy matched this denial. Manual review required."
        manifest["appeal_ready"] = False
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    _write_simple_pdf(
        packet_path,
        title="Appeal Packet",
        lines=[
            f"Outcome: {outcome}",
            f"Denial Code: {denial_code}",
            f"Denial Text: {denial_text}",
            f"Strategy Category: {evidence_plan.category}",
            "Required Documents:",
            *[f"- {item}" for item in manifest["required_documents"]],
            "Evidence Excerpts:",
            *[
                f"- {excerpt.source} ({excerpt.confidence:.2f}): {excerpt.excerpt}"
                for excerpt in excerpts
            ],
            *(_format_ai_audit_lines(ai_audit) if ai_audit else []),
        ],
    )
    return manifest


def _format_ai_audit_lines(ai_audit: dict[str, object] | None) -> list[str]:
    if not ai_audit:
        return []
    return [
        "AI Verification Audit:",
        f"- Verified evidence: {ai_audit.get('verified_evidence_count', 0)}",
        f"- Rejected evidence: {ai_audit.get('rejected_evidence_count', 0)}",
    ]


# Preserve the existing US Letter layout: first baseline at y=760pt,
# 14pt leading, and 50 lines per page (last baseline at y=74pt).
_LINES_PER_PAGE = 50


# Courier advances 600/1000 em per character. Leave one column of slack
# for glyph overhang inside the 72pt margins of a 612pt Letter page.
_COLUMNS = (612 - 2 * 72) * 1000 // (12 * 600) - 1
_COMPARISONS = str.maketrans({"≥": ">=", "≤": "<=", "≠": "!="})


def _pdf_lines(line: str) -> list[str]:
    # Convert before measuring so expanded comparisons and diagnostic markers fit.
    printable = []
    for char in line.translate(_COMPARISONS):
        if char.isspace():
            printable.append(" ")
        elif char.isprintable() and char.encode("cp1252", errors="ignore"):
            printable.append(char)
        else:
            printable.append(f"[U+{ord(char):04X}]")
    return textwrap.wrap("".join(printable), width=_COLUMNS, break_on_hyphens=False) or [""]


def _write_simple_pdf(path: Path, *, title: str, lines: list[str]) -> None:
    text_lines = [row for line in (title, "", *lines) for row in _pdf_lines(line)]
    pages = [
        text_lines[i : i + _LINES_PER_PAGE] for i in range(0, len(text_lines), _LINES_PER_PAGE)
    ]
    font_obj = 3 + 2 * len(pages)
    page_objs: list[bytes] = []
    for index, page_lines in enumerate(pages):
        page_num = 3 + 2 * index
        content = (
            "BT /F1 12 Tf 72 760 Td 14 TL "
            + " ".join(f"({_escape_pdf_text(line)}) Tj T*" for line in page_lines)
            + " ET"
        )
        content_bytes = content.encode("cp1252")
        page_objs.append(
            f"{page_num} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {page_num + 1} 0 R /Resources << /Font << /F1 {font_obj} 0 R >> >> >> "
            "endobj\n".encode("ascii")
        )
        page_objs.append(
            f"{page_num + 1} 0 obj << /Length {len(content_bytes)} >> stream\n".encode("ascii")
            + content_bytes
            + b"\nendstream endobj\n"
        )
    kids = " ".join(f"{3 + 2 * index} 0 R" for index in range(len(pages)))
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {len(pages)} >> endobj\n".encode("ascii"),
        *page_objs,
        f"{font_obj} 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >> endobj\n".encode(
            "ascii"
        ),
    ]
    header = b"%PDF-1.4\n"
    output = bytearray(header)
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(output)


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
