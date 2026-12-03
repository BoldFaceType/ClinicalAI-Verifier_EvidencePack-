# Evidence Packer Slice Agent Instructions

## Scope
src/evidence_packer/**

## Defaults
- test-command = python -m unittest discover -s src/evidence_packer/tests -t src -v

## Guidance
Owns the denial evidence packer: FHIR models, denial handling, strategy mapping, extraction, AI verification, packet output, the `evidence-packer` CLI, and their tests under `tests/`.
Consume shared code read-only through [shared_core](../shared_core/README.md); request shared changes as a separate task.
