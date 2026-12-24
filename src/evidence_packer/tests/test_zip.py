import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

from evidence_packer.cli import main

SAMPLES = Path(__file__).resolve().parents[3] / "samples"
DENIED = SAMPLES / "claimresponse_denied.json"
MEMBERS = ["packet.json", "appeal_packet.pdf", "summary.json"]


class ZipTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "out"
        self.archive = self.output / "appeal_packet.zip"

    def invoke(self, *flags, claim=DENIED, expected=0):
        with redirect_stdout(io.StringIO()) as stdout:
            code = main([str(claim), str(SAMPLES / "clinical_notes"), str(self.output), *flags])
        self.assertEqual(code, expected, stdout.getvalue())
        return stdout.getvalue()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.output.iterdir()}

    def test_opt_in_and_repeatability(self):
        self.invoke()
        self.assertEqual(set(self.snapshot()), set(MEMBERS))
        self.assertNotIn(
            "packet_zip", json.loads((self.output / "summary.json").read_bytes())["outputs"]
        )
        (self.output / "unrelated.txt").write_bytes(b"excluded")
        self.assertIn(str(self.archive), self.invoke("--zip"))
        before = self.snapshot()
        with ZipFile(self.archive) as archive:
            self.assertEqual(archive.namelist(), MEMBERS)
            for entry in archive.infolist():
                self.assertEqual(archive.read(entry), before[entry.filename])
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(entry.create_system, 3)
                self.assertEqual(entry.external_attr, 0o100600 << 16)
                self.assertEqual(entry.compress_type, ZIP_STORED)
        self.invoke("--zip")
        self.assertEqual(self.snapshot(), before)

    def test_non_generation_never_packages_prior_files(self):
        paid = self.output.parent / "paid.json"
        paid.write_text(json.dumps({**json.loads(DENIED.read_bytes()), "outcome": "complete"}))
        for claim, flags, status in (
            (paid, [], "no_action"),
            (DENIED, ["--verify-citations"], "verification_unavailable"),
        ):
            with self.subTest(status=status):
                self.output = self.output.parent / status
                self.invoke("--zip", *flags, claim=claim, expected=1)
                self.assertEqual(list(self.snapshot()), ["summary.json"])
                self.assertEqual(json.loads(self.snapshot()["summary.json"])["status"], status)
                self.invoke("--zip")
                before = self.snapshot()
                stdout = self.invoke("--zip", *flags, claim=claim, expected=1)
                self.assertIn("Existing files unchanged", stdout)
                self.assertNotIn("packet_zip", stdout)
                self.assertEqual(self.snapshot(), before)

    def test_archive_error_preserves_prior_export(self):
        self.invoke("--zip")
        (self.output / "summary.json").write_bytes(b"previous summary")
        before = self.snapshot()
        with patch.object(ZipFile, "writestr", side_effect=OSError("write failed")):
            self.invoke("--zip", expected=2)
        self.assertEqual(self.snapshot(), before)

    def test_publication_failure_restores_previous_generation_or_empty_destination(self):
        second = self.output.parent / "second.json"
        second.write_text(json.dumps({**json.loads(DENIED.read_bytes()), "outcome": "partial"}))
        self.output.mkdir()
        (self.output / "unrelated.txt").write_bytes(b"keep me")
        replace = Path.replace
        for reuse in (False, True):
            if reuse:
                self.invoke("--zip")
            before = self.snapshot()
            for failed in [*MEMBERS, self.archive.name]:
                with self.subTest(reuse=reuse, failed=failed):

                    def fail_at(source, target):
                        if target == self.output / failed:
                            raise OSError("injected publication failure")
                        return replace(source, target)

                    with patch.object(Path, "replace", fail_at):
                        stdout = self.invoke("--zip", claim=second, expected=2)
                    self.assertIn("injected publication failure", stdout)
                    self.assertNotIn("appeal_packet_generated", stdout)
                    self.assertNotIn("Appeal packet generated", stdout)
                    after = self.snapshot()
                    self.assertEqual(before.keys(), after.keys())
                    for name, data in before.items():
                        self.assertEqual(
                            hashlib.sha256(data).digest(),
                            hashlib.sha256(after[name]).digest(),
                            name,
                        )
        self.invoke("--zip", claim=second)
        after = self.snapshot()
        for name in [*MEMBERS, self.archive.name]:
            self.assertNotEqual(before[name], after[name])
        with ZipFile(self.archive) as archive:
            for name in MEMBERS:
                self.assertEqual(archive.read(name), after[name])
