import ast
import inspect
import re
import unittest
from pathlib import Path

from preflight_validator.rules import engine


class RuleCatalogTests(unittest.TestCase):
    def test_each_engine_rule_has_one_catalog_row(self):
        # Stage one builds IDs dynamically from the schema's required fields.
        expected = {f"FR1_MISSING_{field.upper()}" for field in engine.REQUIRED_FIELDS}
        for node in ast.walk(ast.parse(inspect.getsource(engine))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(r"FR\d+_[A-Z0-9_]+[A-Z0-9]", node.value):
                    expected.add(node.value)

        catalog = Path(__file__).resolve().parents[1] / "docs" / "rule_catalog.md"
        content = catalog.read_text(encoding="utf-8")
        rows = re.findall(r"^\| `(FR\d+_\w+)` \|", content, re.MULTILINE)
        self.assertCountEqual(rows, expected)
        self.assertCountEqual(re.findall(r"\bFR\d+_\w+\b", content), expected)
