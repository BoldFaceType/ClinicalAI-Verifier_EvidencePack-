# ADR-0001: Cascading Context Inheritance and Hierarchical Bounding in VSA Filesystems

- Status: Accepted
- Date: 2026-08-13
- Version: 1.0.0
- Scope: Repository-wide agent context resolution for VSA repositories

## Context

Vertical Slice Architecture (VSA) benefits from local ownership: a slice should contain the code, tests, scripts, references, and operating instructions required to understand and modify that slice. Agentic development adds a second requirement: context must be discoverable and deterministic without loading the entire repository into every task.

A single root instruction file tends to accumulate unrelated rules. Pure nearest-file override semantics are also unsafe because local instructions may accidentally weaken repository invariants or leak authority across sibling slices.

## Decision

Adopt **Cascading Context Inheritance and Hierarchical Bounding (CCI-HB)** as the repository context-resolution rule.

### 1. Context cascades root -> target

For a target path, instruction files are collected from the repository root down through each ancestor directory to the target directory.

Effective context is resolved in this order:

```text
root -> parent -> nearest parent -> task
```

### 2. More-local defaults may specialize broader defaults

A child may override a parent rule only when the parent rule is explicitly classified as a `default`.

### 3. Invariants are inherited and locked

Rules classified as `invariant` cannot be overridden by descendants.

Examples:

```text
architecture = vertical-slice      [invariant]
no-secrets-in-repo = true          [invariant]
test-command = pytest              [default]
```

A child may replace `test-command`, but not the two invariants.

### 4. Authority is hierarchically bounded

An instruction file governs only its directory subtree unless an explicit broader scope is declared at the repository root.

A task operating inside `evals/regression/` may mutate that subtree by default. It must not modify sibling slices such as `runtime/` without an explicit cross-slice task or contract.

### 5. Sibling context does not inherit laterally

Context flows vertically through ancestry only.

```text
          repo
         /    \
      evals  runtime
        |       |
      local   local
```

`evals/` instructions do not implicitly apply to `runtime/` and vice versa.

### 6. Cross-slice behavior requires explicit interfaces

Dependencies between slices are represented by contracts, APIs, schemas, artifacts, or other declared interfaces—not by implicit context sharing.

### 7. Locality is required

A slice should contain everything necessary to understand, validate, and operate that subsystem.

Example:

```text
evals/
├── AGENTS.md
├── README.md
├── config/
├── fixtures/
├── runners/
├── scripts/
├── reports/
└── tests/
```

## Context Resolution Model

```text
EffectiveContext(target) =
    locked(root..target invariants)
  + merged(root..target defaults, nearest wins)
  + task-specific ephemeral context
```

Authority is independently constrained:

```text
EffectiveAuthority(target) = target subtree + explicitly declared interfaces
```

## Consequences

### Positive

- Smaller effective context windows.
- Deterministic context selection from filesystem position.
- Stronger VSA ownership boundaries.
- Reduced accidental cross-slice edits.
- Portable across coding agents that support hierarchical instruction files.
- No registry, graph database, or context service required.

### Negative

- Instruction files must remain disciplined and short.
- Locked versus overridable rules must be classified explicitly.
- Cross-slice work requires deliberate declaration.
- Tool-specific agent loaders may differ, so repository validation remains necessary.

## Rejected Alternatives

### One global AGENTS.md
Rejected because unrelated slice context accumulates globally and increases context load.

### Nearest instruction file wins completely
Rejected because descendants could silently erase repository invariants.

### Semantic retrieval of all repository instructions
Rejected as the default because it introduces nondeterministic retrieval and unnecessary infrastructure for a problem the filesystem can already resolve.

### Central context registry/database
Rejected for the initial implementation because it violates KISS and duplicates filesystem state.

## Rule of One

The filesystem is the single registry of context ownership and scope. No parallel context registry is introduced.

## Implementation Note: v1.1 Enforcement

The v1.1 reference implementation completes the decision with two deterministic enforcement layers:

1. a tracked local pre-commit hook for immediate mutation-boundary feedback;
2. a GitHub Actions check that reruns regression and authority checks before merge.

Parallel feature work uses dedicated Git worktrees. `shared_core` is treated as its own slice, so feature tasks consume its public contracts read-only and request shared changes through a separate authority root.
