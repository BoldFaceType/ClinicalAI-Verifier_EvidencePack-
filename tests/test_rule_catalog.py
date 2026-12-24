import ast
import inspect
import re
import unittest

from evals.date_contract import ACTIVE_CATALOG, catalog
from preflight_validator.rules import engine


class RuleCatalogTests(unittest.TestCase):
    def test_each_engine_rule_has_one_catalog_row(self):
        # Stage one builds IDs dynamically from the schema's required fields.
        expected = {f"FR1_MISSING_{field.upper()}" for field in engine.REQUIRED_FIELDS}
        for node in ast.walk(ast.parse(inspect.getsource(engine))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(r"FR\d+_[A-Z0-9_]+[A-Z0-9]", node.value):
                    expected.add(node.value)

        content = ACTIVE_CATALOG.read_text(encoding="utf-8")
        rows = re.findall(r"^\| `(FR\d+_\w+)` \|", content, re.MULTILINE)
        self.assertCountEqual(rows, expected)
        self.assertCountEqual(re.findall(r"\bFR\d+_\w+\b", content), expected)

    def test_unknown_date_rule_version_fails_closed(self):
        for version in (0, 3, None, "2", True):
            with self.subTest(version=version), self.assertRaises(ValueError):
                catalog(version)

    def test_only_declared_date_rules_change_between_catalogs(self):
        def ids(version):
            return re.findall(r"\bFR\d+_\w+\b", catalog(version).read_text(encoding="utf8"))

        original = ids(1)
        original.remove("FR5_INVALID_SCREENING_DATE")
        self.assertCountEqual(
            ids(2),
            original
            + [
                "FR2_IMPOSSIBLE_SCREENING_DATE",
                "FR5_IMPOSSIBLE_FOLLOW_UP_DATE",
                "FR4_POSITIVE_SCREEN_WITH_CODE_FOLLOW_UP_TIMING_UNVERIFIABLE_MISSING_DATE",
            ],
        )
