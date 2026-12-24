from __future__ import annotations

from dataclasses import dataclass

try:
    from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator
except ImportError:
    BaseModel = None
    ConfigDict = None
    field_validator = None

from preflight_validator.config import apply_overrides

REQUIRED_FIELDS = (
    "member_id",
    "measure_id",
    "screening_date",
    "screening_tool",
    "screening_score",
    "screening_loinc",
    "bipolar_history",
    "prior_year_depression_dx",
    "source_kind",
)

ALL_FIELDS = REQUIRED_FIELDS + (
    "follow_up_code",
    "follow_up_date",
    "measure_year",
)

MEASURE_ID = "DSF-E"

_DEFAULT_APPROVED_LOINC_BY_TOOL: dict[str, set[str]] = {
    "PHQ-2": {"44249-1"},
    "PHQ-9": {"44261-6"},
}
_DEFAULT_THRESHOLDS = {"PHQ-2": 3, "PHQ-9": 10}
_DEFAULT_FOLLOW_UP_CODES = {"96127", "G8431", "G8510", "99484"}
_DEFAULT_FOLLOW_UP_WINDOW_DAYS = 30

# Apply optional config.toml overrides (see preflight_validator.config).
# If no config file is present, these are unchanged from the defaults above.
(
    APPROVED_LOINC_BY_TOOL,
    THRESHOLDS,
    FOLLOW_UP_CODES,
    FOLLOW_UP_WINDOW_DAYS,
) = apply_overrides(
    approved_loinc_by_tool=_DEFAULT_APPROVED_LOINC_BY_TOOL,
    thresholds=_DEFAULT_THRESHOLDS,
    follow_up_codes=_DEFAULT_FOLLOW_UP_CODES,
    follow_up_window_days=_DEFAULT_FOLLOW_UP_WINDOW_DAYS,
)

# Reverse map: LOINC code â†’ screening tool name
LOINC_TO_TOOL: dict[str, str] = {
    loinc: tool
    for tool, loincs in APPROVED_LOINC_BY_TOOL.items()
    for loinc in loincs
}

BOOLEAN_TRUE = {"1", "true", "yes", "y"}
BOOLEAN_FALSE = {"0", "false", "no", "n"}
VALID_SOURCE_KINDS: frozenset[str] = frozenset({"structured"})


def _normalize_value(field: str, value: object) -> str:
    if field == "member_id":
        if not value or isinstance(value, (bool, list, dict, tuple, set)):
            return ""
        # CSV represents false, zero and empty containers as text.
        member_id = str(value).strip()
        return "" if member_id.casefold() in {"0", "false", "[]", "{}"} else member_id
    if field in {"screening_score", "bipolar_history", "prior_year_depression_dx"}:
        if isinstance(value, (int, float)):
            return str(value)
    return str(value or "").strip()


if BaseModel is not None:

    class DsfeRowModel(BaseModel):
        model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

        member_id: str = ""
        measure_id: str = ""
        screening_date: str = ""
        screening_tool: str = ""
        screening_score: str = ""
        screening_loinc: str = ""
        follow_up_code: str = ""
        follow_up_date: str = ""
        bipolar_history: str = ""
        prior_year_depression_dx: str = ""
        source_kind: str = ""
        measure_year: str = ""

        @field_validator("*", mode="before")
        @classmethod
        def normalize_value(cls, value: object, info: ValidationInfo) -> str:
            return _normalize_value(info.field_name, value)
else:
    DsfeRowModel = None


@dataclass(frozen=True)
class DsfeRecord:
    member_id: str
    measure_id: str
    screening_date: str
    screening_tool: str
    screening_score: str
    screening_loinc: str
    follow_up_code: str
    follow_up_date: str
    bipolar_history: str
    prior_year_depression_dx: str
    source_kind: str
    measure_year: str
    input_format: str
    row_number: int

    @classmethod
    def from_mapping(
        cls, row: dict[str, object], *, input_format: str, row_number: int
    ) -> "DsfeRecord":
        if DsfeRowModel is not None:
            normalized = DsfeRowModel.model_validate(row).model_dump()
        else:
            normalized = {field: _normalize_value(field, row.get(field)) for field in ALL_FIELDS}
        return cls(**normalized, input_format=input_format, row_number=row_number)