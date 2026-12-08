# ADR-0002: Relative-Link Validation and Flat Slice Layout

- Status: Accepted
- Date: 2026-09-29
- Version: 1.2.0
- Scope: Markdown link graph (`AGENTS.md`, `intent.md`, `spec.md`, `plan.md`, `SKILL.md`) and slice layout
- Extends: [ADR-0001](./ADR-0001-cascading-context-inheritance-hierarchical-bounding.md)

## Context

CCI-HB agents lazy-load context by following relative Markdown links. A dangling link, a wrong-depth `../`, or a link that reaches into a sibling slice silently breaks the deterministic context that ADR-0001 promises. An external schema (the "Shared Core / SKILL.md / intent -> spec -> plan" link schema) also described a nested `src/features/<slice>/` layout with `src/shared/`, which conflicts with this repository.

## Decision

### 1. Flat slice layout is canonical

Slices are direct children of `src/`: `src/<slice>/`. Shared code is `src/shared_core/`. `src/features/<slice>/` and `src/shared/` are not canonical.

Rationale: the resolver authority root, `.githooks/pre-commit`, CI slice inference, and `scripts/spawn_worktree.sh` all define a slice as `src/<slice>`; ADR-0001 §4 names sibling slices as peers. A nested layout would collapse every feature into one slice (`src/features`) and defeat the cross-slice guard.

Link depths in the flat form: slice file -> shared contract `../shared_core/...`; slice file -> repo root `../../AGENTS.md`.

### 2. Links are validated deterministically before execution

`link_check.py` (stdlib only) fails closed on: repo escape, absolute path, missing target (exact case), missing `#anchor` in a Markdown target, and cross-slice boundary violations. It runs in the local pre-commit hook (unconditionally, full graph, because deletes and renames break links in untouched files), in CI, and on demand via `--plan` before a plan executes.

### 3. Cross-slice links are contracts-only

This applies the existing `cross-slice-access = contracts-only` invariant (`src/AGENTS.md`) and ADR-0001 §6 to links:

- `src/shared_core/**` is linkable from any slice.
- A sibling slice is linkable only at its top-level `README.md`, `contracts.py`, or `contracts/`.
- Sibling `AGENTS.md` and internals are not linkable (ADR-0001 §5: no lateral context inheritance).
- Ancestors (`src/AGENTS.md`, root `AGENTS.md`) and non-slice files are unrestricted.

## Consequences

- Positive: broken context is caught before an agent acts; a plan's whole link closure is checkable in one command; no new registry (Rule of One).
- Negative: a slice that wants to expose more than the three public entries must add a `README.md` or `contracts` entry.
- Known limits: validates the working tree, not the git index; explicit HTML anchors are not recognized; fragments on non-Markdown targets are counted, not verified.

## Rejected Alternatives

- **Adopt nested `src/features/<slice>/`:** breaks slice detection everywhere (see Decision 1).
- **Link graph plugin or database (e.g. a persisted graph with snapshots):** duplicates filesystem state; violates ADR-0001 Rule of One and KISS.
- **Allow all sibling links:** contradicts ADR-0001 §5-§6 and `contracts-only`.
- **Block all sibling links except `shared_core`:** stricter than the recorded invariant and produces false positives on legitimate contract reads.
- **Configurable shared-slice flag:** invites layout drift; `shared_core` is fixed by ADR-0001's implementation note.
