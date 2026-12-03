# CCI-HB Context Resolution Specification

Version: 1.2.0  
Date: 2026-09-29

## Inputs

- `repo_root`: repository root.
- `target`: file or directory inside `repo_root`; relative targets are interpreted from `repo_root`.
- optional planned mutation paths.
- optional staged Git mutation set.

## Instruction File Contract

Instruction files use four optional headings:

```markdown
## Scope
<relative subtree glob or path>

## Invariants
- key = value

## Defaults
- key = value

## Guidance
Free-form local instructions.
```

The minimal machine-readable subset is `Invariants` and `Defaults`, using `key = value` bullet lines.

## Resolution Algorithm

```text
resolve(repo_root, target):
    assert target is inside repo_root

    chain = directories from repo_root to target.parent
    instruction_files = existing AGENTS.md files in that chain

    for file in instruction_files root-to-leaf:
        lock invariants; conflicting descendant value => exit 1
        merge defaults; nearest descendant wins
        append guidance

    authority_root = target directory/subtree

    return resolved context
```

## Precedence

```text
Task context                  highest ephemeral specificity
Nearest descendant default    overrides broader default
Parent default
Root default
Invariant                     never overridable
```

Invariants are constraints, not ordinary precedence entries.

## Mutation Validation

```text
validate_mutation_boundary(repo_root, target, planned_files):
    resolved = resolve(repo_root, target)
    authority = resolved.authority_root

    for path in planned_files:
        resolve path relative to repo_root
        if path escapes repo_root:
            FAIL CLOSED (exit 2)
        if path is outside authority:
            FAIL CLOSED (exit 2)
```

Context may inherit from ancestors while mutation authority remains narrower.

## Bounding Rules

1. A local instruction file applies only to its subtree.
2. Sibling instruction files are excluded from the chain.
3. Mutation authority defaults to the target slice/subtree.
4. Cross-slice modification requires a separate task/worktree or deliberately broader authority.
5. Descendants may narrow authority; they may not silently broaden it.
6. `shared_core` is a first-class slice; feature slices consume its contract read-only.

## CLI

```bash
python context_resolver.py resolve <repo_root> <target>
python context_resolver.py check-boundary <repo_root> <target> --files <paths...>
python context_resolver.py check-boundary <repo_root> <target> --staged
```

The original v1.0.0 two-positional-argument resolver form remains supported.

Exit codes:

```text
0 success
1 context/invariant/usage failure
2 mutation-boundary violation
```

## Enforcement Layers

```text
filesystem instructions
        ↓
context_resolver.py
        ↓
link_check.py                # link-graph validator (also run on demand: --plan)
        ↓
local .githooks/pre-commit   # fast tripwire (link check first, unconditional)
        ↓
GitHub Actions CI            # remote merge backstop
```

Worktrees isolate parallel slice execution physically, while the same resolver validates logical scope.

## Failure Conditions

Fail closed when:

- target escapes `repo_root`;
- a descendant changes an inherited invariant;
- a requested/planned mutation escapes the resolved authority boundary;
- a mutation path escapes the repository;
- a default feature-slice commit spans multiple source slices;
- a relative link is missing, escapes the repo, has a missing anchor, or crosses a slice boundary outside public contracts.

## Link Validation

`link_check.py` verifies the relative-link graph (`AGENTS.md`, `intent.md`, `spec.md`, `plan.md`, `SKILL.md`) before a plan executes.

```bash
python link_check.py check-links <repo_root> --all
python link_check.py check-links <repo_root> --files <md...>
python link_check.py check-links <repo_root> --plan <plan.md>   # plan + transitive md closure
```

Layout is flat: slices are `src/<slice>/`, shared code is `src/shared_core/` ([ADR-0002](./ADR-0002-relative-link-validation-and-flat-slice-layout.md)). Task-chain files live in the slice, e.g. `src/checkout/{intent,spec,plan}.md`; from there `../shared_core/...` reaches shared contracts and `../../AGENTS.md` reaches the root.

Fail closed (all errors reported):

- `escape`: link resolves outside `repo_root` (exit 1)
- `absolute`: link starts with `/` (exit 1)
- `missing`: target absent, exact-case match (exit 1)
- `anchor`: `#fragment` is not a heading in the target `.md` (exit 1)
- `boundary`: contracts-only violation (exit 2, wins over 1). A slice may link to `src/shared_core/**`, ancestors, and non-slice files; to a sibling slice only at its top-level `README.md`, `contracts.py`, or `contracts/`. Sibling `AGENTS.md` and internals are not linkable (no lateral context inheritance).

Fragments on non-Markdown targets are unverifiable and only counted. Code fences and inline code are ignored.

## Non-Goals

- semantic retrieval;
- embeddings;
- graph databases;
- policy engines;
- runtime sandboxing;
- replacing native agent instruction loading.

The resolver validates and explains filesystem-derived context. It does not become a second orchestration framework.
