"""Offline parent scores and distractor robustness by reporting slice."""

import math
from collections import Counter
from pathlib import Path
from shutil import copytree
from statistics import mean
from tempfile import TemporaryDirectory

from run_golden import CASES, check_case, fixture_path, observe, quote_pairs, read_json

SLICES = {
    "no_authorization_synthetic_004": "authorization",
    "auth_missing_synthetic_001": "authorization",
    "medical_necessity_synthetic_002": "medical_necessity",
    "no_supporting_note_synthetic_003": "medical_necessity",
}


def scores(p, outcome):
    """Two-class Brier and natural log loss for any accepted excerpt."""
    if not 0 <= p <= 1 or type(outcome) is not bool:
        raise ValueError("expected probability and boolean label")
    mass = p if outcome else 1 - p
    return 2 * (p - outcome) ** 2, -math.log(mass) if mass else math.inf


def evaluate(case):
    original = observe(case)
    with TemporaryDirectory() as temp:
        notes = copytree(fixture_path(case["notes_dir"]), Path(temp) / "notes")
        with (notes / "synthetic_extra.txt").open("x", encoding="utf-8") as extra:
            extra.write("The office bookshelf was dusted on Tuesday.\n")
        twin = observe(case, notes)

    errors = []
    for name, excerpts in (("parent", original), ("twin", twin)):
        try:
            check_case(case, excerpts)
        except ValueError as exc:
            errors.append(f"{name} {exc}")

    def accepted(items):
        return Counter(pair for item in items for pair in quote_pairs([item], "excerpt"))

    if accepted(original) != accepted(twin):
        errors.append("twin changed accepted quotes")
    label = bool(case["expected_verified_quotes"])
    if not label and case.get("expected_verified_count") != 0:
        raise ValueError("negative label requires explicit zero count")
    return scores(float(bool(original)), label), errors


def main():
    cases = read_json(CASES)
    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)) or set(ids) != SLICES.keys():
        raise ValueError("each reporting parent must appear exactly once")
    inputs = {
        (fixture_path(case["claim_response"]), fixture_path(case["notes_dir"])) for case in cases
    }
    if len(inputs) != len(cases):
        raise ValueError("duplicate parent inputs")
    rows = []
    for case in cases:
        key = case["case_id"]
        (brier, loss), errors = evaluate(case)
        print("FAIL" if errors else "PASS", key, *errors)
        rows.append((SLICES[key], brier, loss, not errors))
    for name in [*sorted(set(SLICES.values())), "overall"]:
        group = [row for row in rows if name == "overall" or row[0] == name]
        print(
            f"{name} parents={len(group)} pairs_passed={sum(row[3] for row in group)} "
            f"brier={mean(row[1] for row in group):.6g} "
            f"log_loss={mean(row[2] for row in group):.6g}"
        )
    return int(any(not row[3] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
