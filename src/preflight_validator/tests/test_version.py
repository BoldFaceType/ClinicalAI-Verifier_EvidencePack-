import json
import tempfile
import tomllib
import unittest
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from unittest import mock

import preflight_validator
from preflight_validator.pipeline import run_validation

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE = REPO_ROOT / "examples" / "preflight" / "dsfe_input.csv"


def _pyproject_version() -> str:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


class ValidatorVersionTests(unittest.TestCase):
    def test_fallback_matches_pyproject(self):
        self.assertEqual(preflight_validator.FALLBACK_VERSION, _pyproject_version())

    def test_uses_installed_metadata(self):
        with mock.patch.object(preflight_validator, "_dist_version", return_value="9.9.9"):
            self.assertEqual(preflight_validator.validator_version(), "9.9.9")

    def test_falls_back_when_not_installed(self):
        with mock.patch.object(
            preflight_validator, "_dist_version", side_effect=PackageNotFoundError
        ):
            self.assertEqual(preflight_validator.validator_version(), _pyproject_version())

    def test_findings_json_reports_package_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_validation(SAMPLE, Path(tmp))
            payload = json.loads((Path(tmp) / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["validator_version"], preflight_validator.validator_version())
        self.assertNotEqual(payload["validator_version"], "0.2.0")


if __name__ == "__main__":
    unittest.main()
