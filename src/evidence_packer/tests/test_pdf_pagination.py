import hashlib
import json
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET

from evidence_packer.models.fhir_models import EvidenceExcerpt
from evidence_packer.output.packet_generator import (
    _LINES_PER_PAGE,
    _write_simple_pdf,
    generate_appeal_packet,
)
from evidence_packer.strategy.evidence_mapper import EvidencePlan
from shared_core.testing import cleanup_temp_dir, make_temp_dir

# NON-171 Courier/WinAnsi golden, see output/README.md.
ONE_PAGE_SHA256 = "34b2e1f39e212cb50580d83d69741c73a1425fe347edb55e8ac5562f094a67a8"


def _one_page_lines() -> list[str]:
    return [f"- note_{i}.txt (0.90): Synthetic excerpt {i} (\u00c4)" for i in range(48)]


def _page_count(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page /Parent", pdf))


class PdfPaginationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = make_temp_dir("pdf_pagination")

    def tearDown(self) -> None:
        cleanup_temp_dir(self.tmp)

    def _write(self, lines: list[str]) -> bytes:
        path = self.tmp / "packet.pdf"
        _write_simple_pdf(path, title="Appeal Packet", lines=lines)
        return path.read_bytes()

    def test_long_packet_spans_pages_and_keeps_last_line(self) -> None:
        lines = [f"- line {i}" for i in range(120)]
        pdf = self._write(lines)
        # title + blank + 120 lines = 122 lines -> 3 pages
        self.assertEqual(_page_count(pdf), 3)
        self.assertIn(b"/Count 3", pdf)
        self.assertIn(b"(- line 119) Tj", pdf)
        self.assertEqual(pdf.count(b"Tj T*"), 122)

    def test_full_page_matches_courier_golden(self) -> None:
        lines = _one_page_lines()
        self.assertEqual(len(lines) + 2, _LINES_PER_PAGE)
        pdf = self._write(lines)
        self.assertEqual(_page_count(pdf), 1)
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), ONE_PAGE_SHA256)

    def test_one_line_over_a_page_adds_a_page(self) -> None:
        pdf = self._write([*_one_page_lines(), "- overflow"])
        self.assertEqual(_page_count(pdf), 2)
        self.assertIn(b"(- overflow) Tj", pdf)

    def test_symbols_and_unsupported_codepoints_are_explicit(self) -> None:
        pdf = self._write(["≥10 ≤20 ≠0 µg ±5 漢 🧪\x00"])
        self.assertIn(b"(>=10 <=20 !=0 \xb5g \xb15 [U+6F22] [U+1F9EA][U+0000]) Tj", pdf)

    def test_manifest_excerpts_fit_printable_area(self) -> None:
        for size, pages in [(1, 1), (180, 1), (7000, 3)]:
            with self.subTest(size=size):
                generate_appeal_packet(
                    output_dir=self.tmp,
                    claim_response_path=self.tmp / "claim.json",
                    outcome="error",
                    denial_code="AUTH-001",
                    denial_text="Missing authorization",
                    evidence_plan=EvidencePlan("prior_auth_missing", ["authorization"], []),
                    excerpts=[
                        EvidenceExcerpt("note.txt", "W" * size, 0.9),
                        EvidenceExcerpt("end.txt", "documented failed conservative therapy", 0.5),
                    ],
                )
                manifest = json.loads((self.tmp / "packet.json").read_text())
                expected = "".join(
                    f"- {e['source']} ({e['confidence']:.2f}): {e['excerpt']}"
                    for e in manifest["evidence_excerpts"]
                ).replace(" ", "")
                path = self.tmp / "appeal_packet.pdf"
                pdf = path.read_bytes()
                self.assertEqual(_page_count(pdf), pages)
                rows = re.findall(rb"\((.*?)\) Tj T\*", pdf)
                rows = [row.replace(rb"\(", b"(").replace(rb"\)", b")") for row in rows]
                self.assertLessEqual(max(map(len, rows)), 64)
                actual = b"".join(rows).decode().replace(" ", "")
                self.assertEqual(actual.split("EvidenceExcerpts:")[1], expected)

                # Independent renderer check on hosts with Poppler installed.
                if shutil.which("pdftotext"):
                    doc = ET.fromstring(subprocess.check_output(["pdftotext", "-bbox", path, "-"]))
                    words = doc.findall(".//{*}word")
                    for word in words:
                        self.assertGreaterEqual(float(word.attrib["xMin"]), 72)
                        self.assertLessEqual(float(word.attrib["xMax"]), 540)
                        self.assertGreaterEqual(float(word.attrib["yMin"]), 0)
                        self.assertLessEqual(float(word.attrib["yMax"]), 792)
                    extracted = "".join(word.text for word in words)
                    self.assertEqual(extracted.split("EvidenceExcerpts:")[1], expected)

    def test_xref_offsets_point_at_objects(self) -> None:
        pdf = self._write([f"- line {i}" for i in range(120)])
        xref = pdf[pdf.index(b"xref\n") :]
        offsets = [int(m) for m in re.findall(rb"(\d{10}) 00000 n", xref)]
        for number, offset in enumerate(offsets, start=1):
            self.assertTrue(pdf[offset:].startswith(f"{number} 0 obj".encode("ascii")))


if __name__ == "__main__":
    unittest.main()
