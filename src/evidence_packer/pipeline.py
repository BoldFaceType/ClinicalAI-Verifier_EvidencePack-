from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from evidence_packer.fetcher.clinical_fetcher import load_clinical_notes
from evidence_packer.handler.denial_handler import should_continue
from evidence_packer.handler.parser import parse_denial_reason
from evidence_packer.llm.evidence_extractor import (
    SupportsResponses,
    extract_with_status,
)
from evidence_packer.models.fhir_models import parse_claim_response
from evidence_packer.output.packet_generator import generate_appeal_packet
from evidence_packer.strategy.evidence_mapper import resolve_evidence_strategy

PackagingSummary = dict[str, object]


def _write_status(output_dir: Path, summary: PackagingSummary) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        summary["output_directory_reused"] = True
        return
    try:
        with (output_dir / "summary.json").open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, indent=2)
    except FileExistsError:
        summary["output_directory_reused"] = True


@contextmanager
def _packet_directory(output_dir: Path, export_zip: bool) -> Iterator[Path]:
    if not export_zip:
        yield output_dir
        return

    # Build the complete export before replacing any previous files.
    output_dir.mkdir(parents=True, exist_ok=True)
    members = ("packet.json", "appeal_packet.pdf", "summary.json")
    with TemporaryDirectory(dir=output_dir) as staging:
        directory = Path(staging)
        yield directory
        temporary = directory / "appeal_packet.zip"
        with ZipFile(temporary, "w") as archive:
            for name in members:
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3  # Unix
                entry.external_attr = 0o100600 << 16
                entry.compress_type = ZIP_STORED
                archive.writestr(entry, (directory / name).read_bytes())
        # Keep previous inodes available until every replacement succeeds.
        # Snapshot all existing targets before publishing the first file.
        backups = {}
        names = (*members, temporary.name)
        for name in names:
            target = output_dir / name
            if target.is_dir():
                raise IsADirectoryError(target)
            if target.exists() or target.is_symlink():
                backup = directory / f"{name}.previous"
                os.link(target, backup, follow_symlinks=False)
                backups[name] = backup

        with ExitStack() as rollback:
            for name in names:
                target = output_dir / name
                (directory / name).replace(target)
                if name in backups:
                    rollback.callback(os.replace, backups[name], target)
                else:
                    rollback.callback(target.unlink)
            rollback.pop_all()


def run_packaging(
    claim_response_json: Path,
    notes_dir: Path,
    output_dir: Path,
    *,
    use_ai: bool = False,
    verify_citations: bool = False,
    ai_client: SupportsResponses | None = None,
    export_zip: bool = False,
) -> PackagingSummary:
    if not claim_response_json.exists():
        raise ValueError(f"ClaimResponse file does not exist: {claim_response_json}")
    if not claim_response_json.is_file():
        raise ValueError(
            f"ClaimResponse path must point to a JSON file, not a directory: {claim_response_json}"
        )
    if claim_response_json.suffix.lower() != ".json":
        raise ValueError(
            f"ClaimResponse input must be a .json file. Received: {claim_response_json.name}"
        )

    try:
        payload = json.loads(claim_response_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"ClaimResponse JSON could not be parsed: {exc.msg} at line {exc.lineno}, column {exc.colno}."
        ) from exc

    model = parse_claim_response(payload)

    if model.resource_type != "ClaimResponse":
        raise ValueError(
            "Input must be a FHIR ClaimResponse resource. If you passed a Bundle, extract the ClaimResponse first."
        )

    execution = {
        "requested_mode": "ai-assisted" if use_ai else "deterministic",
        "actual_mode": "none",
        "ai_assisted": False,
        "fallback_reason": None,
        "verification_required": verify_citations,
        "verification_status": "not_applicable",
    }
    if not should_continue(model):
        summary: PackagingSummary = {
            "claim_response_file": str(claim_response_json),
            "status": "no_action",
            "message": "ClaimResponse outcome is not denied or partially denied.",
            "output_generated": False,
            **execution,
        }
        if export_zip:
            _write_status(output_dir, summary)
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "summary.json").write_text(
                json.dumps(summary, indent=2), encoding="utf-8"
            )
        return summary

    denial = parse_denial_reason(model)
    evidence_plan = resolve_evidence_strategy(denial)
    skipped_notes: list[dict[str, str]] = []
    notes = load_clinical_notes(notes_dir, skipped_notes=skipped_notes)
    excerpts, ai_audit, reason = extract_with_status(
        notes,
        evidence_plan,
        denial.denial_text,
        use_ai=use_ai,
        client=ai_client,
    )
    ai_audit_payload = ai_audit.to_audit_dict() if ai_audit is not None else None
    execution.update(
        actual_mode="ai-assisted" if ai_audit is not None else "deterministic",
        ai_assisted=ai_audit is not None,
        fallback_reason=reason,
        verification_status="completed"
        if ai_audit is not None
        else ("unavailable" if use_ai or verify_citations else "not_requested"),
    )
    if verify_citations and ai_audit is None:
        summary = {
            **execution,
            "claim_response_file": str(claim_response_json),
            "status": "verification_unavailable",
            "output_generated": False,
        }
        _write_status(output_dir, summary)
        return summary

    with _packet_directory(output_dir, export_zip) as directory:
        manifest = generate_appeal_packet(
            output_dir=directory,
            published_dir=output_dir,
            claim_response_path=claim_response_json,
            outcome=denial.outcome,
            denial_code=denial.denial_code,
            denial_text=denial.denial_text,
            denial_reasons=model.reasons,
            evidence_plan=evidence_plan,
            excerpts=excerpts,
            ai_audit=ai_audit_payload,
            extraction=execution,
            skipped_notes=skipped_notes,
        )

        outputs = {
            "packet_pdf": manifest["packet_pdf"],
            "packet_json": str(output_dir / "packet.json"),
        }
        archive_path = output_dir / "appeal_packet.zip"
        if export_zip:
            outputs["packet_zip"] = str(archive_path)
        summary: PackagingSummary = {
            "claim_response_file": str(claim_response_json),
            "status": "appeal_packet_generated",
            "outcome": denial.outcome,
            "denial_code": denial.denial_code,
            "strategy_category": evidence_plan.category,
            "required_documents": evidence_plan.required_documents,
            "excerpt_count": len(excerpts),
            **execution,
            "verified_evidence_count": (
                ai_audit_payload["verified_evidence_count"] if ai_audit_payload else None
            ),
            "rejected_evidence_count": (
                ai_audit_payload["rejected_evidence_count"] if ai_audit_payload else None
            ),
            "output_generated": True,
            "outputs": outputs,
        }
        (directory / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
