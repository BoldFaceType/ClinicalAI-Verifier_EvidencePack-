# Evidence Strategy Catalog

This catalog documents the denial-to-evidence mapping used by `evidence_packer`.

## Intake Contract

Primary input is a FHIR `ClaimResponse` JSON document.

The workflow only continues when `ClaimResponse.outcome` is one of:

- `error`
- `partial`

All other outcomes return `status = no_action` and do not generate an appeal packet.

## Denial Parsing

The denial parser reads:

- `ClaimResponse.disposition`
- `ClaimResponse.item[].adjudication[].reason`

Normalized output fields:

- `denial_code`
- `denial_text`
- `outcome`
- `disposition`

## Strategy Categories

Check the denial code first, then denial text, ignoring case and treating hyphens
and underscores as spaces. Within each field the first matching category below wins.
If neither field matches, return `unmapped` with no required documents or search
terms. The packet includes a `warning` and sets `appeal_ready` to false.

### `prior_auth_missing`

Matched when denial code or denial text contains authorization-oriented terms such as:

- `AUTH`
- `authorization`
- `prior auth`

Required documents:

- `authorization`
- `denial_letter`
- `claim_summary`

Search terms used by the extractor:

- `authorization`
- `approved`
- `prior auth`
- `referral`

### `medical_necessity`

Matched when denial code or text contains medical-necessity or clinical-documentation terms such as:

- `necess`
- `clinical`

Required documents:

- `clinical_notes`
- `denial_letter`
- `claim_summary`

Search terms:

- `medical necessity`
- `symptoms`
- `assessment`
- `plan`

### `conservative_therapy_missing`

Matched when denial code or text contains `conservative therapy`, `conservative treatment`, or `physical therapy`.

Required documents:

- `pt_notes`
- `pcp_notes`
- `medication_history`

Search terms:

- `physical therapy`
- `conservative`
- `medication`
- `PCP`

## Clinical Evidence Fetching

Evidence Packer reads only local note files from a directory:

- `.txt`
- `.json` with a top-level `text` or `note` field

This is intentionally a stub for future FHIR `DocumentReference` or `ClinicalImpression` integration.

## Evidence Extraction

By default, the offline heuristic splits each note into sentence-like segments.
It keeps the highest-scoring eligible segment per note. A segment must match at
least one strategy search term or denial-text term to qualify.

Optional `--mode ai-assisted` extraction asks a model to propose quotes.
The verifier checks candidates against the source notes and scores them
deterministically. Only verified candidates enter the packet when verification
runs. If no AI client is available, extraction falls back to the heuristic.

## Output Contract

Read `status` in `summary.json` to determine which files this run produced.

| Status | `output_generated` | Files written |
| --- | --- | --- |
| `no_action` | `false` | `summary.json` only |
| `appeal_packet_generated` | `true` | `summary.json`, `packet.json`, `appeal_packet.pdf` |

`packet.json` records the denial code and text, strategy category, required
documents and top-level `scoring_version` (currently `deterministic-v1`).
Each entry in `evidence_excerpts` includes the source, excerpt, confidence and
`score_breakdown`. Inspect `gates` for verification results and `features` for
each signal's availability, weight and contribution. The `ai_audit` field is
null when no AI verification ran.

`appeal_ready` is true when the strategy is mapped and the packet contains at
least one excerpt. Review the PDF and check the required documents separately.
Evidence Packer v1 does not submit appeals to payers.
