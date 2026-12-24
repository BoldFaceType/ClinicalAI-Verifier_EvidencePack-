import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from evidence_packer.fetcher.clinical_fetcher import load_clinical_notes
from evidence_packer.pipeline import run_packaging

CLAIM = Path(__file__).resolve().parents[3] / "examples/evidence/claimresponse_denied.json"


class NoteLoadingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.notes = Path(temp.name)
        (self.notes / "empty.json").write_text('{"text":"  "}', encoding="utf-8")
        (self.notes / "broken.json").write_text('{"text":"PRIVATE', encoding="utf-8")

    def test_mixed_packet(self):
        (self.notes / "good.txt").write_text("Synthetic assessment", encoding="utf-8")
        self.assertEqual([note.source for note in load_clinical_notes(self.notes)], ["good.txt"])
        output = self.notes / "output"
        run_packaging(CLAIM, self.notes, output)
        packet = (output / "packet.json").read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE", packet)
        self.assertEqual(
            json.loads(packet)["skipped_notes"],
            [
                {"filename": "broken.json", "reason": "malformed JSON"},
                {"filename": "empty.json", "reason": "empty note"},
            ],
        )

    def test_all_bad_names_every_candidate_without_content(self):
        (self.notes / "blank.txt").write_bytes(b" \n")
        (self.notes / "invalid.txt").write_bytes(b"PRIVATE\xff")
        (self.notes / "array.json").write_bytes(b"[]")
        (self.notes / "object.json").write_bytes(b'{"text":{"PRIVATE":1}}')
        (self.notes / "surrogate.json").write_bytes(rb'{"note":"\ud800"}')
        with self.assertRaisesRegex(ValueError, "No usable clinical notes") as caught:
            load_clinical_notes(self.notes)
        message = str(caught.exception)
        for path in self.notes.iterdir():
            self.assertIn(path.name, message)
        self.assertNotIn("PRIVATE", message)
        self.assertNotIn(str(self.notes), message)

    def test_read_failure_is_sanitized(self):
        with patch.object(Path, "read_text", side_effect=PermissionError("PRIVATE")):
            with self.assertRaisesRegex(ValueError, "unreadable file") as caught:
                load_clinical_notes(self.notes)
        self.assertNotIn("PRIVATE", str(caught.exception))

    def test_note_alias_preserves_whitespace_and_metadata(self):
        (self.notes / "good.json").write_bytes(
            b'{"text":" ","note":" example ","section_type":"plan"}'
        )
        (note,) = load_clinical_notes(self.notes)
        self.assertEqual(note.text, " example ")
        self.assertEqual(note.metadata.section_type, "plan")
