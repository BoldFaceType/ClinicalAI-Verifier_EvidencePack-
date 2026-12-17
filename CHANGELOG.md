# Changelog

All notable changes to this project will be documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Fixed
- CCI-HB tooling 1.2.1: a missing slice target no longer widens boundary authority to its parent, and reference-style Markdown links are now link-checked. See `docs/cci-hb/CHANGELOG.md`.

---

## [1.0.0] — 2026-12-16

First stable release of both tools. Synthetic fixtures only; no PHI.

### Added
- **Golden evals in CI** (NON-144): `make eval` runs the Evidence Packer CLI in deterministic mode on 3 synthetic cases (missing authorization, medical necessity, no supporting note) and checks accepted and rejected quotes; new `eval` CI job.
- **Locked DSF-E rule fixtures** (NON-145): one synthetic CSV per Pre-flight Validator rule plus a clean file, each with locked expected findings; a coverage test fails if a rule has no fixture.
- **Evidence category examples** (NON-146): one synthetic ClaimResponse per catalog category, checked against the documented plan.
- **Agent PR rules and template** (NON-143): root `AGENTS.md` rules and `.github/pull_request_template.md`.

### Changed
- **Denial mapping** (NON-146): denial code is matched before denial text; categories come from the catalog. An unrecognized denial now returns `unmapped` with a warning and `appeal_ready: false`, instead of defaulting to `conservative_therapy_missing`.
- **Docs** (NON-147): one rule catalog (`docs/rule_catalog.md`), `TODO.md` retired into README "Deferred after v1.0", brief PDFs moved to `docs/briefs/`.
- README and CHANGELOG character encoding repaired (NON-143).

### Layout

**CCI-HB-VSA v1.2.0** (pure restructure, no behavior change)
- `src/cli_common.py` moved to `src/shared_core/cli_common.py`; both CLIs import `shared_core.cli_common`.
- `tests/support.py` moved to `src/shared_core/testing.py`.
- Slice tests moved into their slices: `src/evidence_packer/tests/` (6 modules), `src/preflight_validator/tests/` (1 module). `tests/test_cli.py` stays repo-level because it covers both CLIs.
- Test command is now two discovers: `tests/` and `src/` (Makefile, CI). Same 22 product tests.
- Wheel excludes `*.tests` packages.
- Cascading `AGENTS.md`: root, `src/`, `src/shared_core/`, `src/preflight_validator/`, `src/evidence_packer/`.
- CCI-HB tooling (stdlib only): `context_resolver.py`, `link_check.py`, `.githooks/pre-commit`, `scripts/spawn_worktree.sh`, their tests in `tests/`, spec docs in `docs/cci-hb/`.
- `.github/workflows/cci-hb.yml`: link graph, context resolution and changed-file slice-boundary gate.

---

## [0.3.0] — 2026-06-12

### Added

**Deploy / Install / Config**
- `Makefile` — `install`, `lint`, `test`, `validate`, `pack`, `clean` targets
- `Dockerfile` — single-stage `python:3.11-slim` runtime image for both CLIs
- `docker-compose.yml` — one-shot `clinica` service for `validate-dsfe` / `evidence-packer` via `docker compose run`
- `.env.example` — documents optional `OPENAI_API_KEY` and `CLINICAL_AI_CONFIG`
- `config.toml` — optional DSF-E rule overrides (LOINC sets, score thresholds, follow-up codes/window)
- `src/preflight_validator/config.py` — `config.toml` loader; gracefully no-ops if file or `tomllib` is absent
- README: new "Deployment & Configuration" section covering Makefile, Docker, compose, `.env`, and `config.toml`

### Changed

- `schemas/dsfe.py`: rule constants (`APPROVED_LOINC_BY_TOOL`, `THRESHOLDS`, `FOLLOW_UP_CODES`, `FOLLOW_UP_WINDOW_DAYS`) renamed to `_DEFAULT_*` and passed through `apply_overrides()` at import time — purely additive, no signature changes downstream
- `rules/engine.py`: `FR5_FOLLOW_UP_OUTSIDE_WINDOW` now uses configurable `FOLLOW_UP_WINDOW_DAYS` instead of a hardcoded `30`
- `.gitignore`: added `.env` and `out/`
- `pyproject.toml`: version bumped to `0.3.0`

---

## [0.2.0] — 2026-04-19

### Added

**Pre-flight Validator**
- `FR2_INVALID_SCREENING_DATE_FORMAT` — ERROR rule: `screening_date` must be `YYYY-MM-DD`
- `FR2_INVALID_MEASURE_YEAR_FORMAT` — WARN rule: `measure_year`, when present, must be 4-digit `YYYY`
- `FR3_LOINC_TOOL_MISMATCH` — ERROR rule: LOINC code present but maps to a different screening tool than declared
- `findings.csv` output — flat table, one row per finding, ready for Excel or BI tools
- `per_member.json` output — findings grouped by `member_id` for member-level triage
- `measure_year` optional field added to `DsfeRecord` dataclass and `DsfeRowModel` Pydantic model
- `LOINC_TO_TOOL` reverse map derived from `APPROVED_LOINC_BY_TOOL` in `schemas/dsfe.py`
- `MEASURE_ID` and `VALID_SOURCE_KINDS` constants in `schemas/dsfe.py`
- Validator version (`0.2.0`) and ruleset version (`dsfe-v0.2`) embedded in `findings.json` payload

**CI / Packaging**
- 3-job GitHub Actions pipeline: **Lint** (ruff), **Test** (Python 3.11 + 3.12 matrix), **CLI smoke test**
- Smoke test asserts all 4 output artefacts exist: `findings.json`, `findings.csv`, `per_member.json`, `summary.md`

### Changed

- `pyproject.toml`: version bumped to `0.2.0`, author updated to Jeremie Tisby
- `pyproject.toml`: `instructor` removed from core `dependencies` (optional — loaded lazily at runtime only when `--use-ai` flag is set and `OPENAI_API_KEY` is present)
- `write_reports()` return dict updated: `outputs` key now includes all 4 output file paths

### Fixed

- `evidence_extractor.py`: `import instructor` and `from openai import OpenAI` moved inside `_build_instructor_client()` with `try/except ImportError` guard — prevents `ModuleNotFoundError` when `instructor` is not installed

---

## [0.1.0] — 2026-04-01

### Added

**Pre-flight Validator** (`validate-dsfe` CLI)
- 17-rule DSF-E validation engine across 6 stages: File Format, Data Structure, Value Sets, Threshold Logic, Follow-up, Exclusions
- Input format support: CSV, NDJSON, Parquet (Parquet requires optional `pyarrow` extra)
- `findings.json` output — full structured findings payload with validator metadata
- `summary.md` output — human-readable summary with counts by stage and severity
- Guided `--wizard` mode for interactive input
- `--no-color` flag for ANSI-free output
- LOINC value set validation for PHQ-2 and PHQ-9 screening tools
- Follow-up window enforcement (≤ 30 days after screening date)
- Exclusion candidate flagging for bipolar history and prior-year depression diagnosis

**Evidence Packer** (`evidence-packer` CLI)
- FHIR R4 `ClaimResponse` denial parsing via Pydantic models
- Denial reason → evidence strategy mapping (prior auth, medical necessity, therapy documentation)
- Clinical note ingestion from `.txt` and `.json` files in a directory
- Keyword-based evidence extraction (heuristic mode, no API key required)
- Optional AI-assisted evidence extraction via `instructor` + OpenAI (`--use-ai` flag, requires `OPENAI_API_KEY`)
- `manifest.json` output — structured appeal packet with denial code, strategy, and evidence excerpts
- `appeal_packet.pdf` output — formatted PDF ready for payer submission
- Guided `--wizard` mode

**Shared**
- `cli_common.py` — shared Palette, prompt, and banner utilities
- Vertical Slice Architecture: each module owns schema, rules, pipeline, reports, and tests end-to-end
- 17 unit tests across both modules (`unittest discover`)
- `pyproject.toml` with `setuptools` build backend and `ruff` linting config

---

[0.3.0]: https://github.com/BoldFaceType/ClinicalAI-Verifier_EvidencePack-/releases/tag/v0.3.0
[0.2.0]: https://github.com/BoldFaceType/ClinicalAI-Verifier_EvidencePack-/releases/tag/v0.2.0
[0.1.0]: https://github.com/BoldFaceType/ClinicalAI-Verifier_EvidencePack-/releases/tag/v0.1.0