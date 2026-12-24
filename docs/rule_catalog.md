# DSF-E rule catalog

The [engine](../src/preflight_validator/rules/engine.py) checks records in input order and runs the stages below in sequence. Codes, thresholds and the follow-up window show defaults. [Configuration](../config.toml) can override them.

| Rule ID | Stage | Severity | Trigger | Fix or review |
| --- | --- | --- | --- | --- |
| `FR1_MISSING_MEMBER_ID` | File format | ERROR | `member_id` is empty. | Supply the source member identifier. |
| `FR1_MISSING_MEASURE_ID` | File format | ERROR | `measure_id` is empty. | Set the measure to `DSF-E`. |
| `FR1_MISSING_SCREENING_DATE` | File format | ERROR | `screening_date` is empty. | Supply the screening date as `YYYY-MM-DD`. |
| `FR1_MISSING_SCREENING_TOOL` | File format | ERROR | `screening_tool` is empty. | Identify the instrument as PHQ-2 or PHQ-9. |
| `FR1_MISSING_SCREENING_SCORE` | File format | ERROR | `screening_score` is empty. | Supply the recorded integer score. |
| `FR1_MISSING_SCREENING_LOINC` | File format | ERROR | `screening_loinc` is empty. | Supply the instrument’s approved LOINC. |
| `FR1_MISSING_BIPOLAR_HISTORY` | File format | ERROR | `bipolar_history` is empty. | Record the documented history as true or false. |
| `FR1_MISSING_PRIOR_YEAR_DEPRESSION_DX` | File format | ERROR | `prior_year_depression_dx` is empty. | Record the prior-year diagnosis flag as true or false. |
| `FR1_MISSING_SOURCE_KIND` | File format | ERROR | `source_kind` is empty. | Identify the structured source as `structured`. |
| `FR2_INVALID_MEASURE_ID` | Data structure | ERROR | Nonempty measure ID differs from DSF-E. | Check the measure and route only DSF-E records here. |
| `FR2_UNSUPPORTED_SCREENING_TOOL` | Data structure | ERROR | Tool has no configured threshold. | Verify the instrument name against the configured tools. |
| `FR2_NON_STRUCTURED_CAPTURE` | Data structure | ERROR | Nonempty source kind differs from structured (case insensitive). | Use a structured screening record. |
| `FR2_NON_NUMERIC_SCREENING_SCORE` | Data structure | ERROR | Score cannot be parsed as a number. | Remove labels and units from the score. |
| `FR2_NON_DISCRETE_SCREENING_SCORE` | Data structure | ERROR | Numeric score contains a decimal point. | Verify and export the original integer score. |
| `FR2_IMPOSSIBLE_SCREENING_DATE` | Data structure | ERROR | Screening date matches YYYY-MM-DD but does not exist, even without follow-up. | Correct the calendar date. |
| `FR2_INVALID_SCREENING_DATE_FORMAT` | Data structure | ERROR | Screening date has the wrong format. | Use `YYYY-MM-DD`. |
| `FR2_INVALID_MEASURE_YEAR_FORMAT` | Data structure | WARN | Optional measure year is present but lacks exactly four digits. | Supply a four-digit year or omit it. |
| `FR3_INVALID_LOINC` | Value set | ERROR | LOINC is missing or unapproved for a tool with an approved set. | Check the tool mapping (PHQ-2 → 44249-1, PHQ-9 → 44261-6). |
| `FR3_LOINC_TOOL_MISMATCH` | Value set | ERROR | Known LOINC maps to another tool and the preceding check did not fire. | Reconcile the instrument and code with the source. |
| `FR4_POSITIVE_SCREEN_MISSING_FOLLOW_UP_CODE` | Threshold logic | ERROR | Score meets the threshold (PHQ-2 ≥ 3, PHQ-9 ≥ 10) without a follow-up code. | Include the documented qualifying code. |
| `FR4_POSITIVE_SCREEN_WITH_CODE_FOLLOW_UP_TIMING_UNVERIFIABLE_MISSING_DATE` | Threshold logic | ERROR | Positive screen has a code but no follow-up date, so timing cannot be verified. | Supply the documented follow-up date. |
| `FR5_INVALID_FOLLOW_UP_CODE` | Follow-up | ERROR | Supplied follow-up code is outside the approved set. | Verify against 96127, G8431, G8510 or 99484. |
| `FR5_INVALID_FOLLOW_UP_DATE` | Follow-up | ERROR | Supplied follow-up date is malformed. | Export a valid calendar date as `YYYY-MM-DD`. |
| `FR5_IMPOSSIBLE_FOLLOW_UP_DATE` | Follow-up | ERROR | Follow-up date matches YYYY-MM-DD but does not exist. | Correct the calendar date. |
| `FR5_FOLLOW_UP_BEFORE_SCREENING` | Follow-up | ERROR | Follow-up predates screening. | Check both dates and the linked encounter. |
| `FR5_FOLLOW_UP_OUTSIDE_WINDOW` | Follow-up | ERROR | Follow-up occurs more than 30 days after screening. | Check for a documented encounter within the window. |
| `FR6_INVALID_BIPOLAR_HISTORY_FLAG` | Exclusion | ERROR | Nonempty bipolar history flag is unrecognized. | Use true or false. |
| `FR6_INVALID_PRIOR_YEAR_DEPRESSION_FLAG` | Exclusion | ERROR | Nonempty prior-year depression flag is unrecognized. | Use true or false. |
| `FR6_MEMBER_EXCLUDED_BIPOLAR_HISTORY` | Exclusion | WARN | Bipolar history flag is true. | Review the documented exclusion. |
| `FR6_MEMBER_EXCLUDED_PRIOR_DEPRESSION` | Exclusion | WARN | Prior-year depression diagnosis flag is true. | Review the documented exclusion. |

## Date rule version 2 compatibility

The former stage 5 invalid screening date finding is retired. Consumers should
use the stage 2 format and impossible-date codes instead. The existing invalid
follow-up date code now covers only malformed input. Each invalid date is
reported once. Timing comparisons require two valid dates and include both
day zero and the configured last day.

A supplied code triggers the positive-screen date requirement even if the
code also fails qualification. Without a code, only the missing-code rule
applies to absent follow-up. Negative screens may omit follow-up. Previously
passing files with these new errors now return CLI status 1.
