# CCI-HB-VSA tooling changelog

Local record of this repo's CCI-HB tooling (`context_resolver.py`, `link_check.py`, `.githooks/pre-commit`, `.github/workflows/cci-hb.yml`). The spec docs in this folder are v1.2.0 unchanged. Back-port 1.2.1 to the reference copy.

## 1.2.1 - 2026-12-17

- Boundary: deletions and both sides of a rename count as mutations (`--no-renames --diff-filter=ACDMT`) in the hook, `check-boundary --staged` and CI. Before, deleting or renaming out of a sibling slice passed.
- Boundary: a target that doesn't exist (deleted or not-yet-created slice) is its own authority root instead of widening to its parent.
- Links: reference-style link definitions (`[label]: path`) are validated, including in `--plan` closure. Footnotes are ignored.
- Regression tests for all three.

## 1.2.0 - 2026-09-29

- Added `link_check.py`: stdlib-only relative-link validator (`--all`, `--files`, `--plan`) with exact-case, anchor, repo-escape, and contracts-only cross-slice boundary checks.
- Added `tests/test_link_check.py` covering the Shared Core / SKILL.md / intent-spec-plan schema in the flat `src/<slice>/` layout.
- Wired link check into `.githooks/pre-commit` (first, unconditional, so delete-only commits are covered) and CI.
- Added ADR-0002: flat `src/<slice>/` layout stays canonical (`src/features/` and `src/shared/` rejected); cross-slice links follow `cross-slice-access = contracts-only`.
- Added a live `shared_core` link in `src/slice_example/AGENTS.md` as a self-test.

## 1.1.0 - 2026-09-23

- Added `validate_mutation_boundary()` with fail-closed exit code `2` for authority violations.
- Added explicit `resolve` and `check-boundary` CLI commands while preserving the v1.0.0 CLI.
- Added `--files` and `--staged` mutation validation.
- Added hermetic `tests/test_context_resolver.py` regression coverage.
- Added root/source/slice/shared-core `AGENTS.md` instruction tree.
- Added first-class `src/shared_core/` public contract slice.
- Added tracked `.githooks/pre-commit` enforcement.
- Added `scripts/spawn_worktree.sh` for isolated slice worktrees.
- Added `.github/workflows/ci.yml` as a remote boundary and regression gate.
- Added `.worktrees/` and Python cache ignores.
- Documented local hook, CI, worktree, exit-code, and shared-core operating rules.

## 1.0.0 - 2026-08-13

- Corrected canonical shorthand from CCHI to CCI-HB; behavior unchanged.
- Added ADR for Cascading Context Inheritance and Hierarchical Bounding.
- Added deterministic context-resolution specification.
- Added canonical three-level VSA example.
- Added zero-dependency context-chain validator.
- Added sample root, slice, and sub-slice `AGENTS.md` files.
