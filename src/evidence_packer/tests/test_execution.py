import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from evidence_packer.cli import main
from evidence_packer.llm.evidence_extractor import EvidenceExtractionResponse

SAMPLES = Path(__file__).resolve().parents[3] / "samples"
BUILD = "evidence_packer.llm.evidence_extractor._build_instructor_client"


class ExecutionTests(unittest.TestCase):
    def invoke(self, *flags):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(
                [
                    str(SAMPLES / "claimresponse_denied.json"),
                    str(SAMPLES / "clinical_notes"),
                    temp.name,
                    "--no-color",
                    *flags,
                ]
            )
        summary = json.loads((directory / "summary.json").read_text())
        self.assertIn("Requested Mode", stdout.getvalue())
        self.assertIn("Verification Status", stdout.getvalue())
        self.assertNotIn("private-detail", stdout.getvalue())
        packet = directory / "packet.json"
        if code:
            self.assertFalse(packet.exists())
            self.assertFalse((directory / "appeal_packet.pdf").exists())
        else:
            execution = json.loads(packet.read_text())["extraction"]
            self.assertEqual(execution, {key: summary[key] for key in execution})
        return code, summary

    @patch.dict(sys.modules, {"openai": None})
    def test_missing_sdk_required(self):
        code, summary = self.invoke("--mode", "ai-assisted", "--verify-citations")
        self.assertNotEqual(code, 0)
        self.assertEqual(summary["requested_mode"], "ai-assisted")
        self.assertEqual(summary["actual_mode"], "deterministic")
        self.assertFalse(summary["ai_assisted"])
        self.assertEqual(summary["fallback_reason"], "sdk_missing")
        self.assertEqual(summary["verification_status"], "unavailable")

    @patch.dict(sys.modules, {"openai": None})
    def test_failed_verification_preserves_prior_run(self):
        with TemporaryDirectory() as output:
            args = [
                str(SAMPLES / "claimresponse_denied.json"),
                str(SAMPLES / "clinical_notes"),
                output,
                "--no-color",
            ]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 0)
            directory = Path(output)
            before = {p.name: p.read_bytes() for p in directory.iterdir()}
            self.assertTrue({"summary.json", "packet.json", "appeal_packet.pdf"} <= before.keys())
            with redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(main([*args, "--mode", "ai-assisted", "--verify-citations"]), 1)
            self.assertEqual(before, {p.name: p.read_bytes() for p in directory.iterdir()})
            self.assertIn("Use a new output directory", stdout.getvalue())
            result = json.loads(stdout.getvalue()[stdout.getvalue().index("{") :])
            self.assertEqual(result["status"], "verification_unavailable")
            self.assertEqual(result["fallback_reason"], "sdk_missing")
            self.assertFalse(result["output_generated"])
            self.assertTrue(result["output_directory_reused"])

    @patch(BUILD)
    def test_provider_failure(self, build):
        build.return_value.create.side_effect = RuntimeError("private-detail")
        code, summary = self.invoke("--use-ai")
        self.assertEqual(code, 0)
        self.assertEqual(summary["fallback_reason"], "provider_error")
        self.assertFalse(summary["ai_assisted"])
        code, summary = self.invoke("--use-ai", "--verify-citations")
        self.assertNotEqual(code, 0)
        self.assertEqual(summary["status"], "verification_unavailable")

    @patch(BUILD)
    def test_verified(self, build):
        quote = "The patient completed a prior authorization review and the request was denied for lack of authorization."
        build.return_value.create.return_value = EvidenceExtractionResponse(excerpts=[quote])
        code, summary = self.invoke("--mode", "ai-assisted", "--verify-citations")
        self.assertEqual(code, 0)
        self.assertEqual(summary["actual_mode"], "ai-assisted")
        self.assertEqual(summary["verification_status"], "completed")
        self.assertIsNone(summary["fallback_reason"])
        self.assertGreater(summary["verified_evidence_count"], 0)

    @patch(BUILD, new_callable=Mock)
    def test_offline(self, build):
        code, summary = self.invoke()
        self.assertEqual(code, 0)
        self.assertEqual(summary["verification_status"], "not_requested")
        self.assertNotEqual(self.invoke("--verify-citations")[0], 0)
        build.assert_not_called()
