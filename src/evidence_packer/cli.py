from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from evidence_packer.pipeline import run_packaging
from shared_core.cli_common import (
    Palette,
    build_error_payload,
    confirm,
    print_banner,
    print_kv,
    prompt_choice,
    prompt_text,
)

ParserConfig = dict[str, Path | bool | str]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evidence-packer",
        description=(
            "Generate an appeal packet from a denied FHIR ClaimResponse and a set of local clinical notes.\n\n"
            "This CLI supports two usage styles:\n"
            "  1. Guided mode for users who want prompts, review, and hotkeys\n"
            "  2. Quick mode for veteran users who want to pass paths directly"
        ),
        epilog=(
            "Examples:\n"
            "  Guided walkthrough:\n"
            "    evidence-packer --wizard\n\n"
            "  Quick path with heuristic extraction:\n"
            "    evidence-packer samples/claimresponse_denied.json samples/clinical_notes out/evidence\n\n"
            "  AI-assisted extraction with citation verification:\n"
            "    evidence-packer claim.json notes out --mode ai-assisted --verify-citations\n\n"
            "Troubleshooting:\n"
            "  - If the file is not a ClaimResponse, extract the ClaimResponse resource before running.\n"
            "  - If no notes are found, add .txt notes or JSON notes with a 'text' or 'note' field.\n"
            "  - If --mode ai-assisted is enabled, configure Azure OpenAI or OPENAI_API_KEY.\n"
            "  - If you are unsure about paths or mode, rerun with --wizard."
        ),
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "claim_response_json",
        nargs="?",
        type=Path,
        help="Path to the denied ClaimResponse JSON file.",
    )
    parser.add_argument(
        "notes_dir",
        nargs="?",
        type=Path,
        help="Directory containing .txt notes or note-like JSON files.",
    )
    parser.add_argument(
        "output_dir",
        nargs="?",
        type=Path,
        help="Directory where the packet JSON, summary, and PDF will be written.",
    )
    parser.add_argument(
        "-w",
        "--wizard",
        action="store_true",
        help="Launch a guided, step-by-step packet-building flow with hotkeys.",
    )
    parser.add_argument(
        "--use-ai",
        action="store_true",
        help="Deprecated alias for --mode ai-assisted.",
    )
    parser.add_argument(
        "--mode",
        choices=("deterministic", "ai-assisted"),
        default="deterministic",
        help="Extraction mode. Deterministic mode is offline-safe; ai-assisted uses configured AI clients when available.",
    )
    parser.add_argument(
        "--verify-citations",
        action="store_true",
        help="Require AI-proposed evidence to appear verbatim in the cited source note.",
    )
    parser.add_argument(
        "--zip",
        action="store_true",
        help="Also save the packet JSON, PDF, and summary in an unencrypted appeal_packet.zip. "
        "Replacing existing files requires hard-link support.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors and terminal highlighting.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    palette = Palette(enabled=not args.no_color)
    config = _collect_cli_config(
        wizard=args.wizard or not (args.claim_response_json and args.notes_dir and args.output_dir),
        claim_response_json=args.claim_response_json,
        notes_dir=args.notes_dir,
        output_dir=args.output_dir,
        use_ai=args.use_ai or args.mode == "ai-assisted",
        mode=args.mode,
        verify_citations=args.verify_citations,
        palette=palette,
    )
    if config is None:
        print(
            json.dumps(
                {"status": "cancelled", "message": "Evidence packing cancelled by user."}, indent=2
            )
        )
        return 2

    try:
        summary = run_packaging(
            config["claim_response_json"],
            config["notes_dir"],
            config["output_dir"],
            use_ai=bool(config["use_ai"]),
            verify_citations=bool(config["verify_citations"]),
            export_zip=args.zip,
        )
    except (OSError, ValueError) as exc:
        payload = build_error_payload(
            tool="evidence_packer",
            exc=exc,
            inputs=config,
            hints=[
                "Confirm that the ClaimResponse path points to a readable JSON file.",
                "Make sure the JSON payload is a FHIR ClaimResponse resource, not a Bundle or another resource type.",
                "Check that the notes directory exists and contains note text the packer can scan.",
                "If you enabled --use-ai, verify that OPENAI_API_KEY is set if you expect AI-assisted extraction.",
                "Re-run with --wizard if you want the CLI to guide you through the inputs again.",
            ],
        )
        print(palette.error("Evidence packet generation could not start."))
        print(palette.warning(str(exc)))
        print(json.dumps(payload, indent=2))
        return 2
    _print_human_summary(summary, palette)
    print(json.dumps(summary, indent=2))
    return 0 if summary.get("output_generated") else 1


def _collect_cli_config(
    *,
    wizard: bool,
    claim_response_json: Path | None,
    notes_dir: Path | None,
    output_dir: Path | None,
    use_ai: bool,
    mode: str,
    verify_citations: bool,
    palette: Palette,
) -> ParserConfig | None:
    if not wizard:
        if claim_response_json is None or notes_dir is None or output_dir is None:
            raise ValueError(
                "claim_response_json, notes_dir, and output_dir are required in quick mode."
            )
        return {
            "claim_response_json": claim_response_json,
            "notes_dir": notes_dir,
            "output_dir": output_dir,
            "use_ai": use_ai,
            "mode": mode,
            "verify_citations": verify_citations,
        }

    print_banner(
        palette,
        "Evidence Packer",
        "Guided mode helps collect the denial file, notes, and output location with single-key actions.",
    )
    chosen_claim = Path(
        prompt_text("ClaimResponse JSON path", default=str(claim_response_json or ""))
    )
    chosen_notes = Path(
        prompt_text("Clinical notes directory", default=str(notes_dir or "samples/clinical_notes"))
    )
    chosen_output = Path(prompt_text("Output directory", default=str(output_dir or "out/evidence")))
    ai_choice = prompt_choice(
        "Extraction mode.",
        {"h": "heuristic (offline-safe)", "a": "ai-assisted with Instructor"},
        default="a" if use_ai else "h",
    )
    print()
    print_kv(palette, "ClaimResponse", str(chosen_claim))
    print_kv(palette, "Notes", str(chosen_notes))
    print_kv(palette, "Output", str(chosen_output))
    print_kv(palette, "Mode", "AI-assisted" if ai_choice == "a" else "Heuristic")
    print()
    action = prompt_choice(
        "Choose your next step.",
        {"r": "run packet build", "e": "edit values", "q": "quit"},
        default="r",
    )
    if action == "q":
        return None
    if action == "e":
        return _collect_cli_config(
            wizard=True,
            claim_response_json=chosen_claim,
            notes_dir=chosen_notes,
            output_dir=chosen_output,
            use_ai=ai_choice == "a",
            mode="ai-assisted" if ai_choice == "a" else "deterministic",
            verify_citations=verify_citations,
            palette=palette,
        )
    if not confirm("Generate the packet now?", default=True):
        return None
    return {
        "claim_response_json": chosen_claim,
        "notes_dir": chosen_notes,
        "output_dir": chosen_output,
        "use_ai": ai_choice == "a",
        "mode": "ai-assisted" if ai_choice == "a" else "deterministic",
        "verify_citations": verify_citations,
    }


def _print_human_summary(summary: dict[str, object], palette: Palette) -> None:
    print()
    if summary.get("output_generated"):
        print(palette.success("Appeal packet generated"))
    elif summary.get("status") == "verification_unavailable":
        print(palette.error("Required citation verification unavailable. No packet generated."))
    elif summary.get("status") == "no_action":
        print(palette.warning("No denial action required"))
    else:
        print(palette.error("Evidence packing ended with an unexpected state"))
    if summary.get("output_directory_reused"):
        print(
            palette.error(
                "Output directory is not empty. Existing files unchanged. Use a new output directory."
            )
        )
    print_kv(palette, "Status", str(summary.get("status", "")))
    print_kv(palette, "Denial Code", str(summary.get("denial_code", "n/a")))
    print_kv(palette, "Strategy", str(summary.get("strategy_category", "n/a")))
    print_kv(palette, "AI Assisted", str(summary.get("ai_assisted", False)))
    for key in (
        "requested_mode",
        "actual_mode",
        "verification_required",
        "verification_status",
        "fallback_reason",
    ):
        print_kv(palette, key.replace("_", " ").title(), str(summary.get(key)))
    outputs = summary.get("outputs", {})
    if isinstance(outputs, dict):
        for label, path in outputs.items():
            print_kv(palette, label, str(path))
    print()


if __name__ == "__main__":
    raise SystemExit(main())
