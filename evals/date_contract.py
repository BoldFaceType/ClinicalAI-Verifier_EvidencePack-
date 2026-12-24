"""Temporary catalog selection while the validator and repo ship separately."""

from pathlib import Path

from preflight_validator.rules import engine

DOCS = Path(__file__).resolve().parents[1] / "docs"


def catalog(version):
    if type(version) is not int or version not in (1, 2):
        raise ValueError(f"Unknown date rule version {version!r}")
    return DOCS / ("rule_catalog.md" if version == 1 else "rule_catalog_v2.md")


# The original engine predates the marker. Exact rule inventory checks still apply.
ACTIVE = getattr(engine, "DATE_RULE_VERSION", 1)
ACTIVE_CATALOG = catalog(ACTIVE)
