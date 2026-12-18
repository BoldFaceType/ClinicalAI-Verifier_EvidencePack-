"""Pre-flight validator package for DSF-E audit and CI gating."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

DIST_NAME = "clinica-ai-engineering"
# Source-checkout fallback. Keep equal to [project].version in pyproject.toml;
# a slice test fails if they drift.
FALLBACK_VERSION = "1.0.0"


def validator_version() -> str:
    """Return the installed package version, or the fallback in a source checkout."""
    try:
        return _dist_version(DIST_NAME)
    except PackageNotFoundError:
        return FALLBACK_VERSION


__all__ = ["cli", "pipeline", "rules", "schemas", "reports", "validator_version"]
