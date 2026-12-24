"""Run the Evidence Packer CLI against synthetic golden cases, offline."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from evidence_packer.cli import main as packer_main

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "golden_cases.json"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_path(path: str) -> Path:
    resolved = (ROOT / path).resolve()
    if Path(path).is_absolute() or not resolved.is_relative_to(ROOT):
        raise ValueError(f"fixture path must be relative to the repository: {path!r}")
    return resolved


def quote_pairs(items, quote_key: str) -> set[tuple[str, str]]:
    if not isinstance(items, list):
        raise ValueError(f"{quote_key} entries must be an array")
    pairs = set()
    for item in items:
        source, quote = item["source"], item[quote_key]
        if not all(isinstance(value, str) and value.strip() for value in (source, quote)):
            raise ValueError(f"{quote_key} entries need a nonempty source and text")
        # The deterministic sentence splitter drops the terminal full stop.
        pairs.add((source, quote.removesuffix(".")))
    return pairs


def observe(case: dict, notes_override: Path | None = None) -> list:
    claim = fixture_path(case["claim_response"])
    notes = notes_override or fixture_path(case["notes_dir"])
    with TemporaryDirectory(prefix="evidence-golden-") as temp:
        logs = io.StringIO()
        with redirect_stdout(logs), redirect_stderr(logs):
            rc = packer_main([str(claim), str(notes), temp, "--mode", "deterministic", "--no-color"])
        if rc:
            message = next((line for line in logs.getvalue().splitlines() if line.strip()), "")
            raise ValueError(f"evidence-packer exited {rc}: {message}")
        packet = read_json(Path(temp) / "packet.json")

    # Deterministic output lists accepted excerpts directly; no AI audit is expected.
    if packet["ai_audit"] is not None:
        raise ValueError("deterministic run unexpectedly produced an AI audit")
    return packet["evidence_excerpts"]


def run_case(case: dict) -> None:
    check_case(case, observe(case))


def check_case(case: dict, excerpts: list) -> None:
    expected = quote_pairs(case["expected_verified_quotes"], "quote")
    rejected = quote_pairs(case["expected_rejected_quotes"], "quote")
    observed = quote_pairs(excerpts, "excerpt")
    missing, unexpected = expected - observed, rejected & observed
    if missing or unexpected:
        details = []
        if missing:
            details.append(f"expected quote absent: {sorted(missing)!r}")
        if unexpected:
            details.append(f"rejected quote present: {sorted(unexpected)!r}")
        raise ValueError("; ".join(details))

    if "expected_verified_count" in case:
        count = case["expected_verified_count"]
        if type(count) is not int or count < 0:
            raise ValueError("expected_verified_count must be a nonnegative integer")
        if len(excerpts) != count:
            raise ValueError(f"expected {count} accepted excerpts, got {len(excerpts)}")


def main() -> int:
    try:
        cases = read_json(CASES)
        if not isinstance(cases, list) or not cases:
            raise ValueError("expected a nonempty case list")
    except (OSError, ValueError) as exc:
        print(f"FAIL manifest {' '.join(str(exc).split())}")
        return 1

    seen: set[str] = set()
    failed = False
    for index, case in enumerate(cases, start=1):
        case_id = f"case-{index}"
        try:
            candidate_id = case["case_id"]
            if not isinstance(candidate_id, str) or not candidate_id or any(
                char.isspace() for char in candidate_id
            ):
                raise ValueError("invalid case_id")
            case_id = candidate_id
            if case_id in seen:
                raise ValueError("duplicate case_id")
            seen.add(case_id)
            run_case(case)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"FAIL {case_id} {' '.join(str(exc).split())}")
            failed = True
        else:
            print(f"PASS {case_id}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
