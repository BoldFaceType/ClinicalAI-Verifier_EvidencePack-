"""Offline baseline. Quality misses are observations, not CI gates."""

import csv
import json
import math
from collections import defaultdict
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from date_contract import ACTIVE, catalog
from generate_dataset import DATA, DATE_DELTA, PACK, VALIDATE

from evidence_packer.pipeline import run_packaging
from preflight_validator.pipeline import run_validation


def packet(inputs, extra=None):
    with TemporaryDirectory() as temp:
        root = Path(temp)
        claim = root / "claim.json"
        claim.write_text(json.dumps(inputs["claim"]), encoding="utf8")
        notes = root / "notes"
        notes.mkdir()
        texts = inputs["notes"] + ([extra] if extra else [])
        for i, note in enumerate(texts):
            (notes / f"note{i}.txt").write_text(note, encoding="utf8")
        run_packaging(claim, notes, root / "out", use_ai=False)
        result = json.loads((root / "out/packet.json").read_bytes())
        quotes = {
            (q["source"], q["excerpt"].removesuffix(".")): q["confidence"]
            for q in result["evidence_excerpts"]
        }
        return result["strategy_category"], result["appeal_ready"], quotes


def findings(row, fmt):
    if fmt not in ("csv", "ndjson", "parquet"):
        raise ValueError("Unsupported input format")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        path = root / f"input.{fmt}"
        if fmt == "csv":
            with path.open("w", newline="", encoding="utf8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
        elif fmt == "ndjson":
            path.write_text(json.dumps(row) + "\n", encoding="utf8")
        else:
            import pyarrow as pa
            import pyarrow.parquet as pq

            pq.write_table(pa.Table.from_pylist([row]), path)
        run_validation(path, root / "out")
        payload = json.loads((root / "out/findings.json").read_bytes())
        if payload["records_processed"] != 1:
            raise ValueError("Expected one record")
        return [item["rule_id"] for item in payload["findings"]]


def evaluate(case):
    inputs = case["inputs"]
    expected = case["expected"]
    if case["slice"] == VALIDATE:
        return dict(passed=findings(inputs["row"], inputs["format"]) == expected["findings"])
    if case["slice"] != PACK:
        raise ValueError("Unknown slice")
    observed = packet(inputs)
    category, ready, quotes = observed
    gold = {(q["source"], q["quote"]) for q in expected["quotes"]}
    twin = packet(inputs, case["twin"]["extra_note"])
    return dict(
        passed=category == expected["category"]
        and ready == expected["appeal_ready"]
        and quotes.keys() == gold,
        invariant=observed == twin,
        hits=len(gold & quotes.keys()),
        expected=len(gold),
        predictions=[(p, int(key in gold)) for key, p in quotes.items()],
    )


def summarize(rows):
    def ratio(a, b):
        return a / b if b else None

    predictions = [pair for row in rows for pair in row.get("predictions", [])]
    hits = sum(r.get("hits", 0) for r in rows)
    twins = [r["invariant"] for r in rows if "invariant" in r]
    n = len(predictions)
    return dict(
        cases=len(rows),
        case_pass_rate=ratio(sum(r["passed"] for r in rows), len(rows)),
        quote_precision=ratio(hits, n),
        quote_recall=ratio(hits, sum(r.get("expected", 0) for r in rows)),
        twin_invariance=ratio(sum(twins), len(twins)),
        confidence_count=n,
        brier=ratio(sum((p - y) ** 2 for p, y in predictions), n),
        log_loss=ratio(sum(-math.log(max(1e-15, p if y else 1 - p)) for p, y in predictions), n),
    )


def dataset(version):
    catalog(version)  # Reject unknown contracts before evaluating any cases.
    cases = [json.loads(line) for line in DATA.read_bytes().splitlines()]
    if version == 2:
        updates = [json.loads(line) for line in DATE_DELTA.read_bytes().splitlines()]
        by_id = {case["case_id"]: case for case in updates}
        if len(by_id) != len(updates):
            raise ValueError("Duplicate date case")
        cases = [by_id.pop(case["case_id"], case) for case in cases]
        if by_id:
            raise ValueError("Unknown date case")
    return cases


def report():
    slices = defaultdict(list)
    tags = defaultdict(list)
    failures = []
    changed = []
    parquet = find_spec("pyarrow") is not None
    for case in dataset(ACTIVE):
        row = evaluate(case)
        slices[case["slice"]].append(row)
        if not row["passed"]:
            failures.append(case["case_id"])
        if row.get("invariant") is False:
            changed.append(case["case_id"])
        for tag in case["tags"]:
            if tag == "parquet":
                if parquet:
                    actual = findings(case["inputs"]["row"], tag)
                    tags[tag].append(dict(passed=actual == case["expected"]["findings"]))
                continue
            tags[tag].append(row)
    return dict(
        slices={k: summarize(v) for k, v in slices.items()},
        tags={k: summarize(v) for k, v in tags.items()},
        failed_cases=failures,
        changed_twins=changed,
        parquet_available=parquet,
    )


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, allow_nan=False))
