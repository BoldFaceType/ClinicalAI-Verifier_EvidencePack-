# Pre-flight Validator Slice Agent Instructions

## Scope
src/preflight_validator/**

## Defaults
- test-command = python -m unittest discover -s src/preflight_validator/tests -t src -v

## Guidance
Owns the DSF-E pre-flight validator: schemas, the rule engine, pipeline, reports, the `validate-dsfe` CLI, and their tests and test fixtures under `tests/`.
Consume shared code read-only through [shared_core](../shared_core/README.md); request shared changes as a separate task.
