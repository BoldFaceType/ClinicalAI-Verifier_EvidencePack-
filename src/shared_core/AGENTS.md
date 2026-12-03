# Shared Core Agent Instructions

## Scope
src/shared_core/**

## Invariants
- mutation-requires-dedicated-slice = true
- public-contract-stability = required

## Defaults
- test-command = python -m unittest discover -s tests -v && python -m unittest discover -s src -t src -v

## Guidance
Shared core is a first-class slice. Feature slices may read and import its public contracts but must not mutate this subtree. Changes require a dedicated shared_core task/worktree, the full test suite, and explicit compatibility review because both CLIs import it.
Contents: [README](README.md).
