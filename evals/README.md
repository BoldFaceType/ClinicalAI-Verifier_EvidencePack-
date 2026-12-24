# Offline Evidence Packer checks

From the repository root with the project installed, run `make eval` for the
original golden checks. Run `python evals/report.py` for the expanded suite and
`python -m unittest discover -s evals -v` for its tests. Both suites use
deterministic mode and synthetic inputs.

| Reporting slice | Expected excerpts present | Expected empty | Distractor twins |
| --- | ---: | ---: | ---: |
| authorization | 1 | 1 | 2 |
| medical_necessity | 1 | 1 | 2 |

Each parent in `golden_cases.json` must have one entry in `report.SLICES`.
The runner copies its notes into a temporary directory and adds an unrelated
housekeeping sentence. Both runs must meet the parent's golden assertions.
The accepted source and quote multiset must also stay unchanged, ignoring
order and a terminal period. Any failed pair makes the command exit nonzero.

The scored event is whether the packet contains any accepted excerpt.
A required quote labels a positive, and an explicit zero count labels a
negative. The deterministic prediction p is 1 for a nonempty packet and 0
otherwise. For label y, two-class Brier is `2(p-y)²` and log loss is
`-ln(probability assigned to y)`. A wrong hard prediction scores 2 and
infinity respectively. Lower is better. Slice and overall means weight each
parent once. Twins only test robustness. A wrong quote can still get perfect
presence scores, so inspect pair failures too.

These small regression checks establish neither calibration nor clinical
efficacy. Each slice reuses its claim with different note sets. The four parents
are distinct test cases, not independent patient samples. Only distractor
invariance is covered.

Adapted from Mini-Jev revision `a3dc24141637742fd66b3afae0454929f7315417`,
including `evals/slices.yaml`, the seed task manifest, the shared-outcome
twin convention, ADR-005 and `evals/scoring/proper_scores.py`. The reporting
categories, binary event and housekeeping perturbation are local choices.

## NON-175 dataset

Run `python evals/generate_dataset.py` to rebuild the JSONL and manifest or add
`--check` to compare bytes. Run `make eval-dataset` from the root with default
validator settings. It emits one JSON report. Execution errors fail the command.
Quality differences appear in failed_cases and changed_twins without a threshold.

Each synthetic JSONL line is one parent. A nested twin inherits its parent's
inputs and labels and appends one note. Only runner-created names are used for
temporary files. The first adjudication controls routing. Negated, superseded,
unrelated and unmapped evidence has no accepted quotes. Dates and IDs vary
within templates. These are correlated probes, unsuitable for estimating
real-world prevalence or clinical performance.

Parent pass requires exact category, readiness and source/text set (ignoring
a final period), or exact ordered finding IDs. Twin invariance compares category,
readiness and source/text confidence maps independently of parent correctness.
Quote precision and recall pool counts within each slice or tag. For each
emitted parent quote, y indicates exact gold membership and p is the extractor
confidence. Report mean binary Brier `(p-y)^2` and negative natural log of the
assigned probability floored at 1e-15. Recall captures omissions. Undefined
metrics are null. Confidence scores are heuristic.

CSV and NDJSON each cover 100 parents. With the parquet extra installed,
28 tagged rows also run as Parquet and contribute only to that tag. Otherwise
parquet_available is false and the tag is omitted. Typed zero and false should
survive ingestion. Missing-field findings on those values count as failures.

During the NON-170 rollout, the unmarked engine uses date rules v1 and the
checked-in dataset and coverage manifest. With engine marker
`DATE_RULE_VERSION = 2`, the runner replaces 24 cases by ID from
`date_rules_v2.jsonl`. Unknown versions fail before scoring. The generator
rebuilds both files independently of product code. Tests check both versions
against their respective catalogs and all 200 generated validator cases.
