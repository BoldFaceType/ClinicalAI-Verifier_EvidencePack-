from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_UNDER_TEST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_UNDER_TEST))

import context_resolver as cr  # noqa: E402

ROOT_AGENTS = """# Root\n\n## Scope\n**/*\n\n## Invariants\n- architecture = vertical-slice\n- sibling-context-isolation = true\n- mutation-requires-dedicated-slice = true\n\n## Defaults\n- test-command = root-tests\n\n## Guidance\nRoot guidance.\n"""

SLICE_AGENTS = """# Slice\n\n## Scope\nsrc/slice-a/**\n\n## Defaults\n- test-command = slice-tests\n\n## Guidance\nSlice guidance.\n"""

SIBLING_AGENTS = """# Sibling\n\n## Scope\nsrc/slice-b/**\n\n## Defaults\n- sibling-only = true\n"""


class RepoFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src" / "slice-a").mkdir(parents=True)
        (self.root / "src" / "slice-b").mkdir(parents=True)
        (self.root / "src" / "shared_core").mkdir(parents=True)
        (self.root / "AGENTS.md").write_text(ROOT_AGENTS, encoding="utf-8")
        (self.root / "src" / "AGENTS.md").write_text(
            "# Source\n\n## Scope\nsrc/**\n\n## Invariants\n- cross-slice-access = contracts-only\n",
            encoding="utf-8",
        )
        (self.root / "src" / "slice-a" / "AGENTS.md").write_text(
            SLICE_AGENTS, encoding="utf-8"
        )
        (self.root / "src" / "slice-b" / "AGENTS.md").write_text(
            SIBLING_AGENTS, encoding="utf-8"
        )
        (self.root / "src" / "slice-a" / "core.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "src" / "slice-b" / "core.py").write_text("x = 2\n", encoding="utf-8")
        (self.root / "src" / "shared_core" / "contracts.py").write_text(
            "x = 3\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()


class ContextResolverTests(RepoFixture):
    def test_parse_instruction_file(self) -> None:
        parsed = cr.parse_instruction_file(self.root / "AGENTS.md")
        self.assertEqual(parsed["invariants"]["architecture"], "vertical-slice")
        self.assertEqual(parsed["defaults"]["test-command"], "root-tests")
        self.assertEqual(parsed["guidance"], ["Root guidance."])

    def test_chain_is_root_to_leaf_and_excludes_sibling(self) -> None:
        chain = cr.instruction_chain(self.root, self.root / "src" / "slice-a" / "core.py")
        rel = [str(path.relative_to(self.root)) for path in chain]
        self.assertEqual(rel, ["AGENTS.md", "src/AGENTS.md", "src/slice-a/AGENTS.md"])
        self.assertNotIn("src/slice-b/AGENTS.md", rel)

    def test_nearest_default_wins_and_invariants_remain(self) -> None:
        resolved = cr.resolve(self.root, self.root / "src" / "slice-a" / "core.py")
        self.assertEqual(resolved["defaults"]["test-command"], "slice-tests")
        self.assertEqual(resolved["invariants"]["architecture"], "vertical-slice")
        self.assertEqual(resolved["invariants"]["cross-slice-access"], "contracts-only")
        self.assertEqual(resolved["authority_root"], "src/slice-a")

    def test_invariant_override_fails_closed_with_exit_1(self) -> None:
        with (self.root / "src" / "slice-a" / "AGENTS.md").open("a", encoding="utf-8") as handle:
            handle.write("\n## Invariants\n- architecture = layered\n")
        with self.assertRaises(SystemExit) as exc:
            cr.resolve(self.root, self.root / "src" / "slice-a" / "core.py")
        self.assertEqual(exc.exception.code, cr.EXIT_CONTEXT)

    def test_target_escape_fails_closed(self) -> None:
        outside = self.root.parent / "outside.py"
        with self.assertRaises(SystemExit) as exc:
            cr.resolve(self.root, outside)
        self.assertEqual(exc.exception.code, cr.EXIT_CONTEXT)

    def test_intra_slice_mutation_allowed(self) -> None:
        cr.validate_mutation_boundary(
            self.root,
            self.root / "src" / "slice-a",
            [Path("src/slice-a/core.py"), Path("src/slice-a/new.py")],
        )

    def test_sibling_mutation_blocked_with_exit_2(self) -> None:
        with self.assertRaises(SystemExit) as exc:
            cr.validate_mutation_boundary(
                self.root,
                self.root / "src" / "slice-a",
                [Path("src/slice-b/core.py")],
            )
        self.assertEqual(exc.exception.code, cr.EXIT_BOUNDARY)

    def test_missing_directory_target_does_not_widen_authority(self) -> None:
        # v1.2.1: a deleted or not-yet-created slice must not hand authority to src/.
        self.assertEqual(cr.resolve(self.root, Path("src/deleted-slice"))["authority_root"], "src/deleted-slice")
        with self.assertRaises(SystemExit) as exc:
            cr.validate_mutation_boundary(
                self.root,
                Path("src/deleted-slice"),
                [Path("src/slice-b/AGENTS.md")],
            )
        self.assertEqual(exc.exception.code, cr.EXIT_BOUNDARY)

    def test_missing_directory_target_allows_its_own_paths(self) -> None:
        cr.validate_mutation_boundary(
            self.root,
            Path("src/deleted-slice"),
            [Path("src/deleted-slice/core.py")],
        )

    def test_shared_core_mutation_blocked_from_feature_slice(self) -> None:
        with self.assertRaises(SystemExit) as exc:
            cr.validate_mutation_boundary(
                self.root,
                self.root / "src" / "slice-a",
                [Path("src/shared_core/contracts.py")],
            )
        self.assertEqual(exc.exception.code, cr.EXIT_BOUNDARY)

    def test_ancestor_mutation_blocked_from_feature_slice(self) -> None:
        with self.assertRaises(SystemExit) as exc:
            cr.validate_mutation_boundary(
                self.root,
                self.root / "src" / "slice-a",
                [Path("AGENTS.md")],
            )
        self.assertEqual(exc.exception.code, cr.EXIT_BOUNDARY)

    def test_planned_path_escape_blocked_with_exit_2(self) -> None:
        with self.assertRaises(SystemExit) as exc:
            cr.validate_mutation_boundary(
                self.root,
                self.root / "src" / "slice-a",
                [Path("../escape.py")],
            )
        self.assertEqual(exc.exception.code, cr.EXIT_BOUNDARY)


class CliTests(RepoFixture):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(REPO_UNDER_TEST / "context_resolver.py"), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_legacy_resolve_cli_is_preserved(self) -> None:
        proc = self.run_cli(str(self.root), "src/slice-a/core.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["authority_root"], "src/slice-a")

    def test_check_boundary_cli_reports_exit_2(self) -> None:
        proc = self.run_cli(
            "check-boundary",
            str(self.root),
            "src/slice-a",
            "--files",
            "src/slice-b/core.py",
        )
        self.assertEqual(proc.returncode, cr.EXIT_BOUNDARY)
        self.assertIn("mutation boundary violation", proc.stderr)
        self.assertIn("src/slice-b/core.py", proc.stderr)

    @unittest.skipUnless(shutil.which("git"), "git executable required")
    def test_staged_git_boundary_check_is_hermetic(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.name", "CCI Test"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "baseline"], cwd=self.root, check=True)

        (self.root / "src" / "slice-b" / "core.py").write_text("x = 22\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/slice-b/core.py"], cwd=self.root, check=True)

        proc = self.run_cli(
            "check-boundary",
            str(self.root),
            "src/slice-a",
            "--staged",
        )
        self.assertEqual(proc.returncode, cr.EXIT_BOUNDARY)
        self.assertIn("src/slice-b/core.py", proc.stderr)


    def _git_baseline(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.name", "CCI Test"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "baseline"], cwd=self.root, check=True)

    @unittest.skipUnless(shutil.which("git"), "git executable required")
    def test_staged_sibling_deletion_is_blocked(self) -> None:
        self._git_baseline()
        (self.root / "src" / "slice-a" / "core.py").write_text("x = 11\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/slice-a/core.py"], cwd=self.root, check=True)
        subprocess.run(["git", "rm", "-q", "src/slice-b/core.py"], cwd=self.root, check=True)

        proc = self.run_cli("check-boundary", str(self.root), "src/slice-a", "--staged")
        self.assertEqual(proc.returncode, cr.EXIT_BOUNDARY)
        self.assertIn("src/slice-b/core.py", proc.stderr)

    @unittest.skipUnless(shutil.which("git"), "git executable required")
    def test_staged_rename_out_of_sibling_is_blocked(self) -> None:
        self._git_baseline()
        subprocess.run(
            ["git", "mv", "src/slice-b/core.py", "src/slice-a/moved.py"], cwd=self.root, check=True
        )

        proc = self.run_cli("check-boundary", str(self.root), "src/slice-a", "--staged")
        self.assertEqual(proc.returncode, cr.EXIT_BOUNDARY)
        self.assertIn("src/slice-b/core.py", proc.stderr)


if __name__ == "__main__":
    unittest.main()
