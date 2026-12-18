import hashlib
import re
import unittest
from pathlib import Path

from evidence_packer.output.packet_generator import _LINES_PER_PAGE, _write_simple_pdf
from shared_core.testing import cleanup_temp_dir, make_temp_dir

# sha256 of the one-page writer's output before pagination, for the input in
# _one_page_lines(). Short packets must stay byte-identical.
ONE_PAGE_SHA256 = "4fa73789f222ebd92a53c58fe89666981cd5b4e81cccb9821c371b6778bd5bd5"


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

    def test_full_page_is_byte_identical_to_previous_output(self) -> None:
        lines = _one_page_lines()
        self.assertEqual(len(lines) + 2, _LINES_PER_PAGE)
        pdf = self._write(lines)
        self.assertEqual(_page_count(pdf), 1)
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), ONE_PAGE_SHA256)

    def test_one_line_over_a_page_adds_a_page(self) -> None:
        pdf = self._write([*_one_page_lines(), "- overflow"])
        self.assertEqual(_page_count(pdf), 2)
        self.assertIn(b"(- overflow) Tj", pdf)

    def test_non_latin1_text_is_replaced_not_fatal(self) -> None:
        pdf = self._write(["- score \u2265 10"])
        self.assertIn(b"(- score ? 10) Tj", pdf)

    def test_xref_offsets_point_at_objects(self) -> None:
        pdf = self._write([f"- line {i}" for i in range(120)])
        xref = pdf[pdf.index(b"xref\n") :]
        offsets = [int(m) for m in re.findall(rb"(\d{10}) 00000 n", xref)]
        for number, offset in enumerate(offsets, start=1):
            self.assertTrue(pdf[offset:].startswith(f"{number} 0 obj".encode("ascii")))


if __name__ == "__main__":
    unittest.main()
