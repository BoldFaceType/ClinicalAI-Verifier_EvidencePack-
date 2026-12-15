import ast
import inspect
import json
import re
import unittest
from pathlib import Path

from preflight_validator.pipeline import run_validation
from preflight_validator.rules import engine
from preflight_validator.schemas.dsfe import REQUIRED_FIELDS
from shared_core.testing import cleanup_temp_dir, make_temp_dir

FIXTURES = Path(__file__).parent / "fixtures" / "dsfe"


class RuleFixtureTests(unittest.TestCase):
    maxDiff = None

    def test_every_rule_has_a_fixture(self) -> None:
        # Read executable literals so stale inventory comments cannot mask drift.
        tree = ast.parse(inspect.getsource(engine))
        rules = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and re.fullmatch(r"FR\d+_[A-Z0-9_]+", node.value)
            and not node.value.endswith("_")
        }
        # FR1 generates a separate ID for each missing required field.
        cases = rules | {"FR1_MISSING", "clean"}
        self.assertEqual(cases, {path.stem for path in FIXTURES.glob("*.csv")})
        self.assertEqual(cases, {path.stem for path in (FIXTURES / "expected").glob("*.json")})

    def test_locked_findings(self) -> None:
        output = make_temp_dir("dsfe_rules")
        self.addCleanup(cleanup_temp_dir, output)
        for fixture in sorted(FIXTURES.glob("*.csv")):
            with self.subTest(fixture=fixture.name):
                path = FIXTURES / "expected" / f"{fixture.stem}.json"
                expected = json.loads(path.read_text(encoding="utf-8"))
                ids = {item["rule_id"] for item in expected}
                if fixture.stem == "clean":
                    self.assertEqual([], expected)
                elif fixture.stem == "FR1_MISSING":
                    self.assertEqual({f"FR1_MISSING_{f.upper()}" for f in REQUIRED_FIELDS}, ids)
                else:
                    self.assertIn(fixture.stem, ids)

                first = output / fixture.stem / "first"
                second = output / fixture.stem / "second"
                run_validation(fixture, first)
                run_validation(fixture, second)
                report = (first / "findings.json").read_bytes()
                self.assertEqual(report, (second / "findings.json").read_bytes())
                payload = json.loads(report)
                self.assertEqual(1, payload["records_processed"])
                actual = [
                    {"rule_id": item["rule_id"], "severity": item["severity"]}
                    for item in payload["findings"]
                ]
                self.assertCountEqual(expected, actual)
