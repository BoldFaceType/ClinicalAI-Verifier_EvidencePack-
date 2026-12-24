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
