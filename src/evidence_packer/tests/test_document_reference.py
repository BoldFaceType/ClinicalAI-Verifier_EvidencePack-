import base64
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evidence_packer.fetcher.clinical_fetcher import load_clinical_notes
from evidence_packer.pipeline import run_packaging
from evidence_packer.tests.test_note_loading import CLAIM

URL = {"url": "https://example.invalid/PRIVATE"}
TEXT = "Prior auth was approved after failed conservative therapy. Café."
INLINE = {
    "contentType": "text/plain; charset=UTF-8",
    "data": base64.b64encode(TEXT.encode()).decode(),
}


class DocumentReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.notes = Path(temp.name)
        for target in ("socket.getaddrinfo", "socket.socket.connect", "urllib.request.urlopen"):
            guard = self.enterContext(patch(target, side_effect=AssertionError("network access")))
            self.addCleanup(guard.assert_not_called)

    def write(self, filename, *attachments, **overrides):
        resource = {
            "resourceType": "DocumentReference",
            "id": "doc-1",
            "text": {"div": "PRIVATE"},
            "content": [{"attachment": a} for a in attachments],
            **overrides,
        }
        (self.notes / filename).write_text(json.dumps(resource), encoding="utf-8")

    def test_first_usable_representation_reaches_packet(self):
        self.write("doc.json", URL, None, {**INLINE, "data": "!"}, INLINE | URL, INLINE)
        (note,) = load_clinical_notes(self.notes)
        self.assertEqual((note.source, note.text), ("doc.json#doc-1", TEXT))
        output = self.notes / "output"
        run_packaging(CLAIM, self.notes, output)
        packet = json.loads((output / "packet.json").read_text(encoding="utf-8"))
        self.assertEqual(packet["skipped_notes"], [])
        self.assertEqual(packet["evidence_excerpts"][0]["source"], note.source)
        self.assertIn("Prior auth", packet["evidence_excerpts"][0]["excerpt"])

    def test_excess_padding_does_not_shadow_later_text(self):
        bad = {**INLINE, "data": "YWJj===="}
        self.write("fallback.json", bad, {**INLINE, "data": "eHl6"})
        self.write("bad.json", bad)
        skipped = []
        (note,) = load_clinical_notes(self.notes, skipped_notes=skipped)
        self.assertEqual((note.source, note.text), ("fallback.json#doc-1", "xyz"))
        self.assertEqual(
            skipped,
            [{"filename": "bad.json", "reason": "invalid base64 or UTF-8 attachment data"}],
        )

    def test_valid_padding_and_whitespace(self):
        for data, expected in [("YQ==", "a"), ("YWI=", "ab"), (" IGFi\r\nYyA=\t", " abc ")]:
            with self.subTest(data=data):
                self.write("doc.json", {**INLINE, "data": data})
                (note,) = load_clinical_notes(self.notes)
                self.assertEqual(note.text, expected)

    def test_mixed_folder(self):
        self.write("url.json", URL)
        self.write("pdf.json", {**INLINE, "contentType": "application/pdf"})
        self.write("doc.json", INLINE)
        (self.notes / "old.txt").write_bytes(b"legacy")
        (self.notes / "old.json").write_bytes(b'{"note":"legacy"}')
        skipped = []
        notes = load_clinical_notes(self.notes, skipped_notes=skipped)
        self.assertEqual([n.source for n in notes], ["doc.json#doc-1", "old.json", "old.txt"])
        self.assertEqual(
            skipped,
            [
                {"filename": "pdf.json", "reason": "unsupported attachment content type"},
                {"filename": "url.json", "reason": "URL-only attachment"},
            ],
        )

    def test_all_bad_diagnostics(self):
        self.write("id.json", INLINE, id=None)
        self.write("content.json", content="PRIVATE")
        self.write("shape.json", None)
        for i, data in enumerate(["PRIVATE!", "/w==", "IA==", "YWJj=", "YWI==", None, ["PRIVATE"]]):
            self.write(f"{i}.json", {**INLINE, "data": data})
        with self.assertRaisesRegex(ValueError, "No usable clinical notes") as caught:
            load_clinical_notes(self.notes)
        message = str(caught.exception)
        self.assertNotIn("PRIVATE", message)
        self.assertNotIn(INLINE["data"], message)
        for path in self.notes.iterdir():
            self.assertIn(path.name, message)
