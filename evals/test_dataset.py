import json
import math
import re
import unittest
from collections import Counter

import generate_dataset as gen
from date_contract import catalog
from run_dataset import dataset, findings, summarize


class DatasetTests(unittest.TestCase):
    version = 1

    @classmethod
    def setUpClass(cls):
        cls.cases = dataset(cls.version)

    def test_regeneration(self):
        for path, data in gen.artifacts().items():
            self.assertEqual(path.read_bytes(), data, path.name)

    def test_schema_and_twins(self):
        self.assertEqual(len(self.cases), 500)
        ids = set()
        groups = set()
        for case in self.cases:
            key = case["case_id"]
            self.assertRegex(key, r"^SYN-[EV]\d{3}$")
            self.assertIs(case["synthetic"], True)
            self.assertEqual(case["generator_version"], gen.VERSION)
            self.assertEqual(case["group_id"], key)
            groups.add(key)
            ids.add(key)
            inputs = case["inputs"]
            expected = case["expected"]
            self.assertTrue(case["tags"])
            self.assertEqual(len(case["tags"]), len(set(case["tags"])))
            if case["slice"] == gen.PACK:
                twin = case["twin"]
                self.assertEqual(twin["group_id"], key)
                self.assertEqual(twin["case_id"], key + "-T")
                self.assertTrue(twin["extra_note"].startswith("Synthetic "))
                self.assertNotIn(twin["extra_note"], inputs["notes"])
                ids.add(twin["case_id"])
                self.assertEqual(inputs["claim"]["id"], key)
                self.assertEqual(expected["category"], case["category"])
                self.assertEqual(expected["appeal_ready"], bool(expected["quotes"]))
                for q in expected["quotes"]:
                    self.assertEqual(q["source"], "note0.txt")
                    self.assertIn(q["quote"], inputs["notes"][0])
            else:
                self.assertNotIn("twin", case)
                self.assertIn(inputs["format"], ("csv", "ndjson"))
                self.assertIn(inputs["row"]["member_id"], ("", key))
                self.assertEqual(expected["findings"], case["rule_ids"])
                if "typed_zero_false" in case["tags"]:
                    self.assertIs(inputs["row"]["bipolar_history"], False)
                    self.assertEqual(inputs["row"]["screening_score"], 0)
                    self.assertIs(type(inputs["row"]["screening_score"]), int)
        self.assertEqual(len(groups), 500)
        self.assertEqual(len(ids), 800)

    def test_coverage(self):
        self.assertEqual(
            Counter(c["slice"] for c in self.cases), {gen.PACK: 300, gen.VALIDATE: 200}
        )
        categories = Counter(c["category"] for c in self.cases if "category" in c)
        self.assertEqual(
            categories,
            dict.fromkeys(
                (
                    "prior_auth_missing",
                    "medical_necessity",
                    "conservative_therapy_missing",
                    "unmapped",
                ),
                75,
            ),
        )
        content = catalog(self.version).read_text(encoding="utf8")
        rules = set(re.findall(r"\x60(FR\d+_[A-Z_]+)\x60", content))
        self.assertEqual(len(rules), {1: 28, 2: 30}[self.version])
        counts = Counter(r for c in self.cases for r in c.get("rule_ids", []))
        self.assertEqual(set(counts), rules)
        self.assertGreaterEqual(min(counts.values()), 6)
        tags = Counter(t for c in self.cases for t in c["tags"])
        minimums = dict(
            negation=40,
            paraphrase=40,
            near_miss=40,
            contradiction=40,
            multi_reason=40,
            long_excerpt=40,
            positive=40,
            boundary_date=32,
            impossible_date=12,
            typed_zero_false=75,
            csv=100,
            ndjson=100,
            parquet=28,
        )
        for tag, n in minimums.items():
            self.assertGreaterEqual(tags[tag], n, tag)

    def test_exact_validator_cases(self):
        actual = [c for c in self.cases if c["slice"] == gen.VALIDATE]
        self.assertEqual(actual, [gen.validator(i, self.version) for i in range(200)])


class DateV2DatasetTests(DatasetTests):
    version = 2


class RunnerTests(unittest.TestCase):
    def test_unknown_version(self):
        for version in (0, 3, None, "2", True):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    dataset(version)
                with self.assertRaises(ValueError):
                    gen.validator(0, version)

    def test_reject_path_formats(self):
        for value in ("../csv", "/tmp/input.csv", r"..\input.csv"):
            with self.assertRaises(ValueError):
                findings({}, value)

    def test_scores(self):
        result = summarize(
            [
                dict(
                    passed=False,
                    invariant=True,
                    hits=1,
                    expected=3,
                    predictions=[(0.75, 1), (0.25, 0)],
                )
            ]
        )
        self.assertEqual(result["quote_precision"], 0.5)
        self.assertEqual(result["quote_recall"], 1 / 3)
        self.assertEqual(result["brier"], 0.0625)
        self.assertAlmostEqual(result["log_loss"], -math.log(0.75))
        self.assertEqual(result["twin_invariance"], 1)
        self.assertEqual(result["case_pass_rate"], 0)
        json.dumps(summarize([dict(passed=True)]), allow_nan=False)
