import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from preflight_validator.cli import main
from preflight_validator.rules import engine
from shared_core.testing import cleanup_temp_dir, make_temp_dir


class DateTests(unittest.TestCase):
    def check_rows(self, rows, expected):
        root = make_temp_dir("date_checks")
        self.addCleanup(cleanup_temp_dir, root)
        source = root / "dates.csv"
        source.write_text(
            "member_id,measure_id,bipolar_history,prior_year_depression_dx,source_kind,"
            "screening_date,screening_tool,screening_score,screening_loinc,follow_up_code,follow_up_date\n"
            + "".join(
                f"SYN-{i},DSF-E,false,false,structured,{row}\n" for i, row in enumerate(rows)
            ),
            encoding="utf8",
        )
        with redirect_stdout(io.StringIO()):
            status = main([str(source), str(root / "out"), "--no-color"])
        self.assertEqual(status, 1 if expected else 0)
        results = json.loads((root / "out/findings.json").read_text(encoding="utf8"))
        self.assertEqual(
            [(f["rule_id"], f["severity"], f["field"]) for f in results["findings"]],
            [(code, "ERROR", field) for code, field in expected],
        )

    def test_reported_false_negatives(self):
        self.check_rows(
            ["2025-02-30,PHQ-2,1,44249-1,,", "2025-04-01,PHQ-9,12,44261-6,96127,"],
            [
                ("FR2_IMPOSSIBLE_SCREENING_DATE", "screening_date"),
                (
                    "FR4_POSITIVE_SCREEN_WITH_CODE_FOLLOW_UP_TIMING_UNVERIFIABLE_MISSING_DATE",
                    "follow_up_date",
                ),
            ],
        )

    def test_one_error_per_invalid_field(self):
        self.check_rows(
            [
                "2025-02-29,PHQ-2,3,44249-1,96127,2025-04-31",
                "02/29/2024,PHQ-2,3,44249-1,96127,20240301",
            ],
            [
                ("FR2_IMPOSSIBLE_SCREENING_DATE", "screening_date"),
                ("FR5_IMPOSSIBLE_FOLLOW_UP_DATE", "follow_up_date"),
                ("FR2_INVALID_SCREENING_DATE_FORMAT", "screening_date"),
                ("FR5_INVALID_FOLLOW_UP_DATE", "follow_up_date"),
            ],
        )

    @patch.object(engine, "FOLLOW_UP_WINDOW_DAYS", 2)
    def test_leap_day_optional_follow_up_and_inclusive_window(self):
        self.check_rows(
            [
                "2024-02-29,PHQ-2,1,44249-1,,",
                "2024-02-29,PHQ-2,1,44249-1,96127,",
                "2024-02-29,PHQ-2,3,44249-1,96127,2024-02-29",
                "2024-02-28,PHQ-2,3,44249-1,96127,2024-03-01",
            ],
            [],
        )
        self.check_rows(
            ["2024-02-28,PHQ-2,3,44249-1,96127,2024-03-02"],
            [("FR5_FOLLOW_UP_OUTSIDE_WINDOW", "follow_up_date")],
        )
