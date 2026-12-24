# ClinicalAI-Verifier — Evidence Pack

> **DSF-E Pre-flight Validator + Denial Evidence Packer**
> Clinical AI Engineering · v1.0.0 · Python 3.11+

[![CI](https://github.com/BoldFaceType/ClinicalAI-Verifier_EvidencePack-/actions/workflows/ci.yml/badge.svg)](https://github.com/BoldFaceType/ClinicalAI-Verifier_EvidencePack-/actions/workflows/ci.yml)

A portfolio-grade toolkit for two adjacent clinical data problems:

1. **Pre-flight Validator** — Catches DSF-E (Depression Screening and Follow-up Encounter) data quality issues *before* they reach HEDIS measure processing, surfacing actionable rule findings per member.
2. **Evidence Packer** — Parses FHIR ClaimResponse denial payloads and auto-assembles appeal evidence packets from clinical notes, with optional AI-assisted extraction.

---

## Architecture

```
src/
├── evidence_packer/
│   ├── __init__.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── azure_search.py
│   │   ├── contracts.py
│   │   ├── prompts.py
│   │   └── verifier.py
│   ├── cli.py
│   ├── fetcher/
│   │   ├── __init__.py
│   │   └── clinical_fetcher.py
│   ├── handler/
│   │   ├── __init__.py
│   │   ├── denial_handler.py
│   │   └── parser.py
│   ├── llm/
│   │   ├── __init__.py
│   │   └── evidence_extractor.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── fhir_models.py
│   ├── output/
│   │   ├── __init__.py
│   │   └── packet_generator.py
│   ├── pipeline.py
│   ├── strategy/
│   │   ├── __init__.py
│   │   └── evidence_mapper.py
│   └── tests/
│       ├── __init__.py
│       ├── test_ai_verifier.py
│       ├── test_denial_parser.py
│       ├── test_evidence_extractor.py
│       ├── test_evidence_packer.py
│       ├── test_packet_generator.py
│       └── test_strategy_mapper.py
├── preflight_validator/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── pipeline.py
│   ├── reports/
│   │   ├── __init__.py
│   │   └── writer.py
│   ├── rules/
│   │   ├── __init__.py
│   │   └── engine.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── dsfe.py
│   └── tests/
│       ├── __init__.py
│       ├── test_preflight_validator.py
│       └── test_rule_fixtures.py
└── shared_core/
    ├── __init__.py
    ├── cli_common.py
    └── testing.py
```

Both tools follow **Vertical Slice Architecture**: each module owns its schema, rules, pipeline, reports, and tests end-to-end.

The tree follows the CCI-HB-VSA layout (v1.2.0): each application slice carries its own `AGENTS.md` and `tests/`, shared code lives in `src/shared_core/`, and `AGENTS.md` files cascade root → `src/` → slice. See [`docs/cci-hb/`](docs/cci-hb/CONTEXT-RESOLUTION.md) for the rules and [Agent worktrees](#agent-worktrees-cci-hb) below for the tooling.

---

## Installation

```bash
# Core install (pydantic only)
pip install -e .

# With optional Parquet support
pip install -e ".[parquet]"

# OpenAI or Azure OpenAI
pip install -e ".[ai]"

# Azure OpenAI plus Azure AI Search
pip install -e ".[azure]"
```

Requires Python 3.11+. No LLM API keys needed for standard operation.
For a locked install, run `uv sync --locked --python 3.12` and append
`--extra parquet`, `--extra ai`, or `--extra azure` as needed.
Check the AI SDK offline in the activated AI environment with
`python -c "from openai import OpenAI, AzureOpenAI"`. See [Azure setup](docs/azure_setup.md) for deployment settings.

---

## Deployment & Configuration

### Makefile

Common dev/run targets:

```bash
make install   # pip install -e ".[parquet]" + dev deps
make lint      # ruff check src tests
make test      # unittest: repo-level tests/ + per-slice src/<slice>/tests/
make validate  # validate-dsfe against examples/preflight/dsfe_input.csv
make pack      # evidence-packer against examples/evidence/
make clean     # remove caches, build artifacts, and out/
```

### Docker

```bash
docker build -t clinica-ai-engineering .

# validate-dsfe
docker run --rm \
  -v "$(pwd)/examples/preflight:/data/in:ro" \
  -v "$(pwd)/out:/data/out" \
  clinica-ai-engineering \
  validate-dsfe /data/in/dsfe_input.csv /data/out

# evidence-packer
docker run --rm \
  -v "$(pwd)/examples/evidence:/data/in:ro" \
  -v "$(pwd)/out:/data/out" \
  clinica-ai-engineering \
  evidence-packer /data/in/claimresponse_denied.json /data/in/clinical_notes /data/out
```

### docker-compose

```bash
cp .env.example .env   # required — compose errors if .env is missing

docker compose run --rm clinica validate-dsfe /data/in/dsfe_input.csv /data/out
docker compose run --rm clinica evidence-packer \
  /data/in/claimresponse_denied.json /data/in/clinical_notes /data/out
```

`docker-compose.yml` mounts `./examples` → `/data/in` (read-only), `./out` → `/data/out`, and `./config.toml` → `/data/config.toml` (auto-detected rule overrides). Point the `./examples` mount at your own data directory for real runs.

### Environment variables (`.env`)

Copy `.env.example` to `.env` and fill in as needed — both variables are optional:

| Variable | Used by | Purpose |
|----------|---------|---------|
| `OPENAI_API_KEY` | `evidence-packer --mode ai-assisted` | Configures OpenAI with the `ai` extra. Azure OpenAI uses separate settings. |
| `CLINICAL_AI_CONFIG` | `validate-dsfe` | Path to a `config.toml` overriding DSF-E rule constants. Default: `./config.toml` in the working directory. |

### Rule configuration (`config.toml`)

`config.toml` at the project root lets you retune DSF-E validation rules — approved LOINC codes per tool, positive-screen score thresholds, approved follow-up CPT/HCPCS codes, and the follow-up window in days — without editing source. Every section is optional; any key absent from the file falls back to the built-in default (documented inline in the file). Delete `config.toml` entirely to run on defaults.

```toml
[dsfe]
follow_up_codes = ["96127", "G8431", "G8510", "99484"]
follow_up_window_days = 30

[dsfe.approved_loinc_by_tool]
PHQ-2 = ["44249-1"]
PHQ-9 = ["44261-6"]

[dsfe.thresholds]
PHQ-2 = 3
PHQ-9 = 10
```

Requires Python 3.11+ (stdlib `tomllib`). If `config.toml` is absent or unreadable, the validator silently falls back to built-in defaults.

---

## Pre-flight Validator

Validates DSF-E screening input files (CSV, NDJSON, or Parquet) in six stages. The [DSF-E rule catalog](docs/rule_catalog.md) lists each finding ID, severity, trigger, and fix.

### Quick start

```bash
# Quick mode — positional args
validate-dsfe input/dsfe_screening.csv out/preflight

# Guided wizard mode
validate-dsfe --wizard

# Disable ANSI color
validate-dsfe input/dsfe_screening.csv out/preflight --no-color
```

### Outputs (written to `output_dir/`)

| File | Description |
|------|-------------|
| `findings.json` | Full structured findings payload with validator metadata |
| `findings.csv` | Flat table — one row per finding, ready for Excel or BI tools |
| `per_member.json` | Findings grouped by `member_id` for member-level triage |
| `summary.md` | Human-readable summary with counts by stage and severity |

### DSF-E input schema

Required fields: `member_id`, `measure_id`, `screening_date`, `screening_tool`, `screening_score`, `screening_loinc`, `bipolar_history`, `prior_year_depression_dx`, `source_kind`

Optional fields: `follow_up_code`, `follow_up_date`, `measure_year`

---

## Evidence Packer

Parses a FHIR R4 `ClaimResponse` denial and assembles an appeal packet from clinical notes.

### Quick start

```bash
# Heuristic mode (no API key required)
evidence-packer examples/evidence/claimresponse_denied.json examples/evidence/clinical_notes out/appeal

# OpenAI example (optional): install with pip install -e ".[ai]" and set OPENAI_API_KEY
evidence-packer examples/evidence/claimresponse_denied.json examples/evidence/clinical_notes out/appeal-ai --mode ai-assisted

# Guided wizard
evidence-packer --wizard
```

### Outputs (written to `output_dir/`)

Use a fresh output directory for each run. Check `summary.json` first.
A `no_action` run writes only that file. An `appeal_packet_generated` run writes all three files below.

| File | Description |
|------|-------------|
| `summary.json` | Run status, `output_generated` flag and paths to any generated packet files |
| `packet.json` | Denial, strategy, required documents, `scoring_version` and evidence excerpts with a `score_breakdown` for each |
| `appeal_packet.pdf` | Formatted packet for human review |

Evidence Packer v1 does not submit appeals to payers.

### Denial → evidence strategy mapping

The denial code is checked first, then the denial text (case-insensitive; hyphens and underscores read as spaces). The first matching category wins. Full contract: [docs/evidence_strategy_catalog.md](docs/evidence_strategy_catalog.md).

| Matches | Strategy | Required documents |
|---------|----------|--------------------|
| `auth` | `prior_auth_missing` | authorization, denial letter, claim summary |
| `necess`, `clinical` | `medical_necessity` | clinical notes, denial letter, claim summary |
| `conservative therapy`, `conservative treatment`, `physical therapy` | `conservative_therapy_missing` | PT notes, PCP notes, medication history |
| _(no match)_ | `unmapped` | none; packet carries a warning and `appeal_ready: false` |

---

## What v1.0 proves

- **HEDIS data quality before submission:** every DSF-E rule has a locked synthetic fixture, so a rule change that alters findings fails CI.
- **Denial appeals that fail closed:** unknown denials are flagged `unmapped`, never guessed into a strategy.
- **Evidence you can audit:** golden cases check which quotes are accepted and which are rejected, offline, with no API keys.
- **Deterministic gates:** lint, 3-version test matrix, CLI smoke, golden evals, package build and slice-boundary checks run on every PR.

## Deferred after v1.0

- Extend validation to measures beyond DSF-E.
- Retrieve notes from FHIR `DocumentReference` or `ClinicalImpression` resources.
- Offer ZIP export for appeal packets.

## Agent worktrees (CCI-HB)

One task = one slice = one branch/worktree. The tooling is stdlib-only:

```bash
git config core.hooksPath .githooks                 # once per clone: link + boundary pre-commit hook
scripts/spawn_worktree.sh evidence_packer           # .worktrees/evidence_packer on feat/evidence_packer
python context_resolver.py resolve . src/preflight_validator/rules/engine.py
python context_resolver.py check-boundary . src/evidence_packer --staged
python link_check.py check-links . --all
```

A slice commit may only touch its own `src/<slice>/` subtree (code, tests, fixtures). Changes to `src/shared_core/` get their own task and worktree. Repo-level work (docs, CI, packaging, `tests/`) commits with no slice; a deliberate repo-wide change uses `CCI_HB_TARGET=. git commit`. The `CCI-HB verification` workflow re-checks all of this on every PR.

---

## Development

See [Deployment & Configuration](#deployment--configuration) for `make test` / `make lint` / `make validate` / `make pack`. Equivalent direct commands:

```bash
# Run all tests: repo-level (CLI + CCI-HB tooling), then per-slice tests
PYTHONPATH=src python -m unittest discover -s tests -v
python -m unittest discover -s src -t src -v

# Lint
ruff check src/ tests/

# CLI smoke test — write minimal CSV and validate
python - <<'EOF'
import csv, pathlib
fields = ["member_id","measure_id","screening_date","screening_tool",
          "screening_score","screening_loinc","bipolar_history",
          "prior_year_depression_dx","source_kind","follow_up_code",
          "follow_up_date","measure_year"]
row = dict.fromkeys(fields, "")
row.update({"member_id":"SMOKE001","measure_id":"DSF-E",
            "screening_date":"2024-03-15","screening_tool":"PHQ-9",
            "screening_score":"5","screening_loinc":"44261-6",
            "bipolar_history":"false","prior_year_depression_dx":"false",
            "source_kind":"structured"})
p = pathlib.Path("smoke_test.csv")
with p.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerow(row)
EOF
validate-dsfe smoke_test.csv out/smoke
```

### CI pipeline (GitHub Actions)

Required on every PR to `main`:

| Job | What it does |
|-----|-------------|
| **Lint** | `ruff check src tests` |
| **Test Python 3.11 / 3.12 / 3.13** | `unittest discover` on `tests/` and `src/` |
| **eval** | `make eval`: 3 offline Evidence Packer golden cases |
| **CLI Smoke Tests** | Runs both CLIs on sample input and checks every output file |
| **Package Build** | Builds the wheel and sdist |
| **CCI-HB verification** | Link graph, context resolution, slice-boundary gate |

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the full version history.

**v1.0.0** — Golden evals in CI, locked fixtures for every DSF-E rule, code-first denial mapping with an `unmapped` fail-closed path, one rule catalog.

**v0.3.0** — Makefile, Dockerfile, docker-compose, `.env.example`, and `config.toml` rule-override layer for deployment and configuration.

**v0.2.0** — 3 new rules (`FR2_INVALID_SCREENING_DATE_FORMAT`, `FR2_INVALID_MEASURE_YEAR_FORMAT`, `FR3_LOINC_TOOL_MISMATCH`), `findings.csv` + `per_member.json` outputs, 3-job CI, `instructor` dependency removed.

**v0.1.0** — Initial release: 17 rules, DSF-E validator, evidence packer.

---

## Project context

This repo is part of the **Clinical AI Engineering** portfolio — production-quality tools addressing real healthcare data problems.

- **DSF-E** is a HEDIS measure tracking depression screening and follow-up care. Malformed input data is the leading cause of measure reporting failures in HEDIS submissions.
- **Evidence Packer** addresses the prior authorization appeal workflow — a high-friction, manual process in revenue cycle management that is amenable to structured automation.

Both tools are designed for on-premise deployment with no mandatory cloud dependencies.

---

## Author

**Jeremie Tisby** — Clinical AI Engineering · 2026