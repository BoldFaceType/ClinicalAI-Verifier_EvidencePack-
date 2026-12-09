# Repository Agent Instructions

## Scope
**/*

## Invariants
- architecture = vertical-slice
- no-secrets-in-repo = true
- sibling-context-isolation = true
- mutation-requires-dedicated-slice = true
- linear-issues-per-branch = 1
- disable-tests = forbidden
- modify-release-workflow = forbidden
- auto-merge = forbidden
- real-phi = forbidden
- fixture-data = synthetic-only
- v1-out-of-scope = ehr-auth, x12, payer-submission, ui

## Defaults
- test-command = python -m unittest discover -s tests -v && python -m unittest discover -s src -t src -v
- lint-command = ruff check src tests
- formatter = ruff
- report-format = markdown

## Guidance
Layout is CCI-HB-VSA v1.2.0: see [context resolution](docs/cci-hb/CONTEXT-RESOLUTION.md) and [ADR-0002](docs/cci-hb/ADR-0002-relative-link-validation-and-flat-slice-layout.md).
Slices are the direct children of `src/` (`preflight_validator`, `evidence_packer`, `shared_core`). One task = one slice = one branch/worktree (`scripts/spawn_worktree.sh <slice>`).
Repo-level files (docs/, examples/, samples/, evals/, tests/, CI, packaging) are changed by repo-level tasks, not slice tasks.
Resolve context before execution and fail closed when planned mutations escape the active authority root.
Run `make lint` and `make test` before opening a PR. Never edit `.github/workflows/release.yml`.
If acceptance criteria are unclear, stop and comment on the linked Linear issue before changing files.
