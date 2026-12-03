# Canonical CCI-HB/VSA Example

```text
repo/
├── AGENTS.md
├── context_resolver.py
├── link_check.py
├── tests/
│   ├── test_context_resolver.py
│   └── test_link_check.py
├── .githooks/
│   └── pre-commit
├── scripts/
│   └── spawn_worktree.sh
├── .github/workflows/
│   └── ci.yml
├── src/
│   ├── AGENTS.md
│   ├── shared_core/
│   │   ├── AGENTS.md
│   │   └── contracts.py
│   ├── slice-a/
│   │   └── AGENTS.md
│   └── slice-b/
│       └── AGENTS.md
└── evals/
    ├── AGENTS.md
    └── regression/
        ├── AGENTS.md
        └── test_example.py
```

For `evals/regression/test_example.py`:

```text
repo/AGENTS.md
      ↓ inherit
repo/evals/AGENTS.md
      ↓ inherit + specialize defaults
repo/evals/regression/AGENTS.md
      ↓ inherit + specialize defaults
TASK CONTEXT
```

Excluded:

```text
repo/src/shared_core/AGENTS.md
repo/src/slice-a/AGENTS.md
repo/src/slice-b/AGENTS.md
```

because siblings do not participate in context resolution.

For a task targeting `src/slice-a/`:

```text
CONTEXT
repo -> src -> slice-a

AUTHORITY
src/slice-a/**
```

Task-chain files (`intent.md`, `spec.md`, `plan.md`) and slice `SKILL.md` files live inside the slice, e.g. `src/slice-a/plan.md`; links from there use `../shared_core/...` and `../../AGENTS.md`.

`src/shared_core/**` is readable as an explicit public dependency but is not writable by that task. A shared-core modification receives its own target, branch, and worktree.
