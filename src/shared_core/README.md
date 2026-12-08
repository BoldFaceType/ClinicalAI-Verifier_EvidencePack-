# shared_core

`shared_core` is a first-class VSA slice containing only public cross-slice contracts and genuinely shared primitives.

| Module | Used by | Purpose |
|---|---|---|
| `cli_common.py` | `preflight_validator.cli`, `evidence_packer.cli` | Palette, prompts, banner, error payload |
| `testing.py` | slice tests, `tests/test_cli.py` | Temp-dir helpers (`.test_runs/` at repo root) |

Feature slices may read/import these contracts. They may not mutate `shared_core` during a feature-slice task. Any change to this directory requires its own task, authority root, branch/worktree, tests, and review.
