"""Generate independent synthetic labels without importing product code."""

import argparse
import json
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset.jsonl"
DATE_DELTA = ROOT / "date_rules_v2.jsonl"
MANIFEST = ROOT / "coverage.json"
VERSION = "1.0"
SEED = 175
PACK = "evidence_packer"
VALIDATE = "preflight_validator"
# Primary code, positive, paraphrase, negative, lexical near miss.
STRATEGIES = {
    "prior_auth_missing": (
        "AUTH",
        "Prior authorization was approved",
        "The insurer granted advance clearance",
        "No authorization was granted",
        "Parking authorization was approved",
    ),
    "medical_necessity": (
        "CLINICAL",
        "Persistent symptoms establish medical necessity",
        "Ongoing impairment warrants the procedure",
        "Assessment found no clinical indication",
        "Building assessment and floor plan filed",
    ),
    "conservative_therapy_missing": (
        "PHYSICAL-THERAPY",
        "Physical therapy was completed",
        "Six weeks of supervised exercises ended",
        "No physical therapy was attempted",
        "Physical therapy office hours changed",
    ),
    "unmapped": (
        "OTHER",
        "Receipt was filed",
        "The invoice arrived",
        "No receipt was issued",
        "Receipt printer was serviced",
    ),
}
SCENARIOS = (
    "positive",
    "negation",
    "paraphrase",
    "near_miss",
    "contradiction",
    "multi_reason",
    "long_excerpt",
)


def parent(key, slice_name, tags, inputs, expected, **fields):
    return dict(
        case_id=key,
        group_id=key,
        slice=slice_name,
        tags=tags,
        inputs=inputs,
        expected=expected,
        generator_version=VERSION,
        synthetic=True,
        **fields,
    )


def evidence(i, rng):
    category = list(STRATEGIES)[i % 4]
    code, yes, alt, no, noise = STRATEGIES[category]
    scenario = SCENARIOS[i // 4 % len(SCENARIOS)]
    key = f"SYN-E{i:03}"
    day = date(2024, 1, 1) + timedelta(days=rng.randrange(700))
    phrase = {"negation": no, "paraphrase": alt, "near_miss": noise}.get(scenario, yes)
    if scenario == "long_excerpt":
        phrase += (
            " after review of"
            + " supporting documentation and archived records," * 14
            + " including the final report"
        )
    quote = f"{phrase} on {day}"
    notes = [quote + "."]
    if scenario == "contradiction":
        notes.append(f"Correction for {day}: {no}.")

    def reason(value):
        return {"reason": {"coding": [{"code": value}], "text": value.replace("-", " ")}}

    reasons = [reason(code)]
    if scenario == "multi_reason":
        reasons.append(reason("AUTH" if code != "AUTH" else "CLINICAL"))
    claim = dict(
        resourceType="ClaimResponse",
        id=key,
        outcome=rng.choice(["partial", "error"]),
        item=[dict(adjudication=reasons)],
    )
    accepted = category != "unmapped" and scenario not in ("negation", "near_miss", "contradiction")
    quotes = [dict(source="note0.txt", quote=quote)] if accepted else []
    return parent(
        key,
        PACK,
        [category, scenario],
        dict(claim=claim, notes=notes),
        dict(category=category, quotes=quotes, appeal_ready=accepted),
        category=category,
        twin=dict(
            case_id=key + "-T",
            group_id=key,
            extra_note=f"Synthetic front desk log for {day}: {noise}."
            if scenario != "near_miss"
            else f"Synthetic mailroom log for {day}: envelopes delivered.",
        ),
    )


def validator(i, date_version=1):
    key = f"SYN-V{i:03}"
    start = date(2024 + i // 28, 1, 1) + timedelta(days=i % 28)
    row = dict(
        member_id=key,
        measure_id="DSF-E",
        screening_date=str(start),
        screening_tool="PHQ-2",
        screening_score=0,
        screening_loinc="44249-1",
        bipolar_history=False,
        prior_year_depression_dx=False,
        source_kind="structured",
    )
    invalid = "FR3_INVALID_LOINC"
    unsupported = "FR2_UNSUPPORTED_SCREENING_TOOL"
    # Explicit co-findings follow the documented stage order.
    mutations = [
        ([f"FR1_MISSING_{k.upper()}"] + ([invalid] if k == "screening_loinc" else []), {k: ""})
        for k in row
    ] + [
        (["FR2_INVALID_MEASURE_ID"], dict(measure_id="SYN")),
        ([unsupported], dict(screening_tool="SYN", screening_loinc="unknown")),
        (["FR2_NON_STRUCTURED_CAPTURE"], dict(source_kind="text")),
        (["FR2_NON_NUMERIC_SCREENING_SCORE"], dict(screening_score="two")),
        (["FR2_NON_DISCRETE_SCREENING_SCORE"], dict(screening_score="1.5")),
        (["FR2_INVALID_SCREENING_DATE_FORMAT"], dict(screening_date="01/01/2025")),
        (["FR2_INVALID_MEASURE_YEAR_FORMAT"], dict(measure_year="25")),
        ([invalid], dict(screening_loinc="unknown")),
        ([unsupported, "FR3_LOINC_TOOL_MISMATCH"], dict(screening_tool="SYN")),
        (["FR4_POSITIVE_SCREEN_MISSING_FOLLOW_UP_CODE"], dict(screening_score=3)),
        (["FR5_INVALID_FOLLOW_UP_CODE"], dict(follow_up_code="SYN")),
        (["FR5_INVALID_FOLLOW_UP_DATE"], dict(follow_up_date="2025-02-29")),
        (["FR5_INVALID_SCREENING_DATE"], dict(screening_date="2025-02-30", follow_up_code="96127")),
        (["FR5_FOLLOW_UP_BEFORE_SCREENING"], dict(follow_up_date=str(start - timedelta(days=1)))),
        (["FR5_FOLLOW_UP_OUTSIDE_WINDOW"], dict(follow_up_date=str(start + timedelta(days=31)))),
        (["FR6_INVALID_BIPOLAR_HISTORY_FLAG"], dict(bipolar_history="?")),
        (["FR6_INVALID_PRIOR_YEAR_DEPRESSION_FLAG"], dict(prior_year_depression_dx="?")),
        (["FR6_MEMBER_EXCLUDED_BIPOLAR_HISTORY"], dict(bipolar_history=True)),
        (["FR6_MEMBER_EXCLUDED_PRIOR_DEPRESSION"], dict(prior_year_depression_dx=True)),
    ]
    if type(date_version) is not int or date_version not in (1, 2):
        raise ValueError(f"Unknown date rule version {date_version!r}")
    if date_version == 2:
        # Keep case IDs, format distribution and all unrelated labels stable.
        mutations[14], mutations[19], mutations[20], mutations[21] = (
            (
                ["FR2_INVALID_SCREENING_DATE_FORMAT", "FR5_INVALID_FOLLOW_UP_DATE"],
                dict(screening_date="01/01/2025", follow_up_date="01/02/2025"),
            ),
            (
                [
                    "FR4_POSITIVE_SCREEN_WITH_CODE_FOLLOW_UP_TIMING_UNVERIFIABLE_MISSING_DATE",
                    "FR5_INVALID_FOLLOW_UP_CODE",
                ],
                dict(screening_score=3, follow_up_code="SYN"),
            ),
            (["FR5_IMPOSSIBLE_FOLLOW_UP_DATE"], dict(follow_up_date="2025-02-29")),
            (["FR2_IMPOSSIBLE_SCREENING_DATE"], dict(screening_date="2025-02-30")),
        )
    fmt = "ndjson" if (i + i // 28) % 2 else "csv"
    tags = [fmt]
    if i < 168:
        ids, changes = mutations[i % 28]
        row.update(changes)
        if i % 28 in (20, 21):
            tags.append("impossible_date")
    else:
        ids = []
        row.update(
            follow_up_code="96127",
            follow_up_date=str(start + timedelta(days=30 if i % 4 < 2 else 0)),
        )
        tags.append("boundary_date")
    if fmt == "ndjson" and row["screening_score"] == 0 and row["bipolar_history"] is False:
        tags.append("typed_zero_false")
    if i < 28:
        tags.append("parquet")
    return parent(key, VALIDATE, tags, dict(format=fmt, row=row), dict(findings=ids), rule_ids=ids)


def artifacts():
    rng = random.Random(SEED)
    cases = [evidence(i, rng) for i in range(300)] + [validator(i) for i in range(200)]
    manifest = dict(
        seed=SEED,
        generator_version=VERSION,
        synthetic=True,
        parents=len(cases),
        twins=sum("twin" in c for c in cases),
        slices=Counter(c["slice"] for c in cases),
        categories=Counter(c["category"] for c in cases if "category" in c),
        rules=Counter(r for c in cases for r in c.get("rule_ids", [])),
        tags=Counter(t for c in cases for t in c["tags"]),
        limitations=[
            "Synthetic templates are correlated and cannot establish clinical efficacy.",
            "First reason controls routing. Contradictions require abstention.",
            "Parquet tags designate optional replays.",
        ],
    )
    replacements = [
        updated
        for i in range(200)
        if (updated := validator(i, date_version=2)) != cases[300 + i]
    ]
    return {
        DATE_DELTA: "".join(json.dumps(c, separators=(",", ":")) + "\n" for c in replacements).encode(),
        DATA: "".join(json.dumps(c, separators=(",", ":")) + "\n" for c in cases).encode(),
        MANIFEST: (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for path, data in artifacts().items():
        if check:
            if not path.exists() or path.read_bytes() != data:
                raise SystemExit(f"Stale dataset artifact: {path.name}")
        else:
            path.write_bytes(data)
