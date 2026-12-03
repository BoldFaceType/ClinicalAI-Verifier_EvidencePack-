# Source Tree Agent Instructions

## Scope
src/**

## Invariants
- cross-slice-access = contracts-only

## Guidance
Each direct child of src/ is an independently owned slice with its own code and `tests/`. Read sibling public contracts as needed; never mutate a sibling as part of another slice's task.
