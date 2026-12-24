import io
import math
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import report


class ReportTests(unittest.TestCase):
    def test_proper_scores(self):
        for p, label in [(0.75, True), (0.25, False)]:
            self.assertEqual(report.scores(p, label), (0.125, -math.log(0.75)))
        self.assertEqual(report.scores(0, True), (2, math.inf))
        for p in [-1, 2, math.nan]:
            with self.assertRaises(ValueError):
                report.scores(p, False)

    def test_extra_twin_quote_fails_even_with_correct_presence(self):
        case = report.read_json(report.CASES)[0]
        parent = report.observe(case)
        with patch.object(report, "observe", side_effect=[parent, parent + parent]):
            scores, errors = report.evaluate(case)
        self.assertEqual(scores, (0, 0))
        self.assertIn("twin changed accepted quotes", errors)

    def test_one_false_positive_scores_parent_once_despite_correct_twin(self):
        observe = report.observe

        def inject_error(case, notes_override=None):
            if case["case_id"] == "no_authorization_synthetic_004" and notes_override is None:
                return [{"source": "synthetic_intake.txt", "excerpt": "Spurious evidence."}]
            return observe(case, notes_override)

        output = io.StringIO()
        with patch.object(report, "observe", side_effect=inject_error):
            with redirect_stdout(output):
                self.assertEqual(report.main(), 1)
        lines = output.getvalue().splitlines()
        self.assertIn("authorization parents=2 pairs_passed=1 brier=1 log_loss=inf", lines)
        self.assertIn("medical_necessity parents=2 pairs_passed=2 brier=0 log_loss=0", lines)
        self.assertIn("overall parents=4 pairs_passed=3 brier=0.5 log_loss=inf", lines)

    def test_duplicate_parent_fails_closed(self):
        cases = report.read_json(report.CASES)
        with patch.object(report, "read_json", return_value=cases + cases):
            with self.assertRaises(ValueError):
                report.main()

    def test_renamed_copy_cannot_inflate_parent_count(self):
        cases = report.read_json(report.CASES)
        cases[-1] = dict(cases[0], case_id=cases[-1]["case_id"])
        with patch.object(report, "read_json", return_value=cases):
            with self.assertRaisesRegex(ValueError, "duplicate parent inputs"):
                report.main()
