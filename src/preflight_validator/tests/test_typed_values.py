import csv
import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from preflight_validator.pipeline import run_validation
from preflight_validator.schemas import dsfe

ROW = {
    "member_id": "SYN-1",
    "measure_id": "DSF-E",
    "screening_date": "2025-03-01",
    "screening_tool": "PHQ-2",
    "screening_score": 0,
    "screening_loinc": "44249-1",
    "bipolar_history": False,
    "prior_year_depression_dx": False,
    "source_kind": "structured",
}
FIELDS = ("screening_score", "bipolar_history", "prior_year_depression_dx")


class TypedValueTests(unittest.TestCase):
    def test_normalized_values(self):
        for model in (dsfe.DsfeRowModel, None):
            with self.subTest(model=model), patch.object(dsfe, "DsfeRowModel", model):
                record = dsfe.DsfeRecord.from_mapping(ROW, input_format="ndjson", row_number=2)
                self.assertEqual(tuple(getattr(record, f) for f in FIELDS), ("0", "False", "False"))

    def findings(self, row, extension):
        with TemporaryDirectory() as directory:
            path = Path(directory) / f"input.{extension}"
            if extension == "csv":
                with path.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=row)
                    writer.writeheader()
                    writer.writerow(row)
            elif extension == "ndjson":
                path.write_text(json.dumps(row) + "\n", encoding="utf-8")
            else:
                import pyarrow as pa
                import pyarrow.parquet as pq

                pq.write_table(pa.Table.from_pylist([row]), path)
            output = path.parent / "out"
            summary = run_validation(path, output)
            self.assertEqual(summary["records_processed"], 1)
            return json.loads((output / "findings.json").read_text(encoding="utf-8"))["findings"]

    def check_format(self, extension):
        for model in (dsfe.DsfeRowModel, None):
            for value in (0, None, "  "):
                with (
                    self.subTest(model=model, value=value),
                    patch.object(dsfe, "DsfeRowModel", model),
                ):
                    row = ROW if value == 0 else ROW | dict.fromkeys(FIELDS, value)
                    expected = self.findings(row, "csv")
                    self.assertEqual(self.findings(row, extension), expected)
                    self.assertCountEqual(
                        [item["rule_id"] for item in expected],
                        [] if value == 0 else [f"FR1_MISSING_{f.upper()}" for f in FIELDS],
                    )

    def test_ndjson_matches_csv(self):
        self.check_format("ndjson")

    @unittest.skipUnless(find_spec("pyarrow"), "requires parquet extra")
    def test_parquet_matches_csv(self):
        self.check_format("parquet")

    def check_missing_member_id(self, extension):
        values = [None, "", "  ", 0, False, "false", [], {}]
        if extension == "parquet":
            # Parquet cannot encode an empty struct without child fields.
            values[-1] = {"id": None}
        for model in (dsfe.DsfeRowModel, None):
            for value in values:
                with (
                    self.subTest(model=model, extension=extension, member_id=value),
                    patch.object(dsfe, "DsfeRowModel", model),
                ):
                    findings = self.findings(ROW | {"member_id": value}, extension)
                    self.assertEqual(
                        [item["rule_id"] for item in findings], ["FR1_MISSING_MEMBER_ID"]
                    )

    def test_missing_member_id_csv_and_ndjson(self):
        for extension in ("csv", "ndjson"):
            self.check_missing_member_id(extension)

    @unittest.skipUnless(find_spec("pyarrow"), "requires parquet extra")
    def test_missing_member_id_parquet(self):
        self.check_missing_member_id("parquet")
