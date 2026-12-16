import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from evidence_packer.handler.parser import parse_denial_reason
from evidence_packer.models.fhir_models import parse_claim_response
from evidence_packer.strategy.evidence_mapper import resolve_evidence_strategy

ROOT = Path(__file__).resolve().parents[1]


class EvidenceCategoryExamplesTests(unittest.TestCase):
    def test_examples_cover_catalog_and_produce_documented_plans(self) -> None:
        catalog = (ROOT / "docs/evidence_strategy_catalog.md").read_text(encoding="utf-8")
        categories = re.findall(r"^### `([a-z_]+)`$", catalog, re.MULTILINE)
        examples = ROOT / "examples/evidence/categories"
        self.assertCountEqual(categories, [p.stem for p in examples.glob("*.json")])
        for category in categories:
            with self.subTest(category=category):
                payload = json.loads((examples / f"{category}.json").read_text(encoding="utf-8"))
                decision = parse_denial_reason(parse_claim_response(payload))
                plan = resolve_evidence_strategy(decision)
                self.assertEqual(plan.category, category)
                section = catalog.split(f"### `{category}`")[1].split("\n##")[0]
                documents, terms = section.split("Required documents:")[1].split("Search terms")
                self.assertEqual(
                    plan.required_documents, re.findall(r"^- `(.*)`$", documents, re.M)
                )
                self.assertEqual(plan.search_terms, re.findall(r"^- `(.*)`$", terms, re.M))
