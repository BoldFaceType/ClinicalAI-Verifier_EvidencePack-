"""Require the validator date rules used by the canonical synthetic labels."""

from pathlib import Path

from preflight_validator.rules import engine

CATALOG = Path(__file__).resolve().parents[1] / "docs" / "rule_catalog.md"


def require_date_rules():
    version = getattr(engine, "DATE_RULE_VERSION", None)
    if type(version) is not int or version != 2:
        raise ValueError(f"Expected date rule version 2, got {version!r}")
