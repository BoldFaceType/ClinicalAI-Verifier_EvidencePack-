import ast
import inspect
import re
import unittest
from unittest.mock import patch

from evals.date_contract import CATALOG, require_date_rules
from preflight_validator.rules import engine


class RuleCatalogTests(unittest.TestCase):
    def test_each_engine_rule_has_one_catalog_row(self):
        # Stage one builds IDs dynamically from the schema's required fields.
        expected = {f"FR1_MISSING_{field.upper()}" for field in engine.REQUIRED_FIELDS}
        for node in ast.walk(ast.parse(inspect.getsource(engine))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(r"FR\d+_[A-Z0-9_]+[A-Z0-9]", node.value):
                    expected.add(node.value)

        require_date_rules()
        content = CATALOG.read_text(encoding="utf-8")
        rows = re.findall(r"^\| `(FR\d+_\w+)` \|", content, re.MULTILINE)
        self.assertCountEqual(rows, expected)
        self.assertCountEqual(re.findall(r"\bFR\d+_\w+\b", content), expected)

        self.assertEqual(len(rows), 30)
        self.assertNotIn("FR5_INVALID_SCREENING_DATE", rows)
        for code in (
            "FR2_IMPOSSIBLE_SCREENING_DATE",
            "FR5_IMPOSSIBLE_FOLLOW_UP_DATE",
            "FR4_POSITIVE_SCREEN_WITH_CODE_FOLLOW_UP_TIMING_UNVERIFIABLE_MISSING_DATE",
        ):
            self.assertIn(code, rows)

    def test_missing_or_incompatible_date_marker_fails_closed(self):
        with patch.object(engine, "DATE_RULE_VERSION"):
            del engine.DATE_RULE_VERSION
            with self.assertRaises(ValueError):
                require_date_rules()
        for version in (0, 1, 3, None, "2", True, 2.0):
            with self.subTest(version=version), patch.object(engine, "DATE_RULE_VERSION", version):
                with self.assertRaises(ValueError):
                    require_date_rules()
