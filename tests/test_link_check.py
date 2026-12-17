from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import link_check as lc  # noqa: E402


def write(root: Path, rel: str, text: str = "") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


class LinkFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        write(self.root, "AGENTS.md", "# Root\n\n## Security and Execution Bounds\nx\n")
        write(self.root, "src/AGENTS.md", "# Src\n")
        write(self.root, "src/shared_core/contracts.py", "x = 1\n")
        write(self.root, "src/shared_core/README.md", "# Shared\n")
        write(self.root, "src/slice-a/AGENTS.md", "# A\n")
        write(self.root, "src/slice-b/AGENTS.md", "# B\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def report(self, **kw):
        files = kw.get("files") or lc.collect_all(self.root)
        return lc.run(self.root, files, kw.get("follow", False))

    def kinds(self, **kw) -> list[str]:
        return [e["kind"] for e in self.report(**kw)["errors"]]

    def link(self, rel: str, body: str) -> None:
        write(self.root, rel, body)


class Resolution(LinkFixture):
    def test_valid_links_pass(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[r](../../AGENTS.md) [s](../shared_core/contracts.py) [a](../../AGENTS.md#security-and-execution-bounds)\n")
        self.assertEqual(self.kinds(), [])

    def test_missing_target(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[x](./intent.md)\n")
        self.assertEqual(self.kinds(), ["missing"])

    def test_wrong_depth_is_missing(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[r](../AGENTS.md#nope)\n[q](../../../AGENTS.md)\n")
        self.assertEqual(sorted(self.kinds()), ["anchor", "escape"])

    def test_bad_anchor(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[a](../../AGENTS.md#not-a-heading)\n")
        self.assertEqual(self.kinds(), ["anchor"])

    def test_self_anchor(self) -> None:
        self.link("src/slice-a/AGENTS.md", "# T\n[ok](#t) [bad](#zzz)\n")
        self.assertEqual(self.kinds(), ["anchor"])

    def test_code_anchor_unverifiable_not_error(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[t](../shared_core/contracts.py#checkout)\n")
        r = self.report()
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["unverified_anchors"], 1)

    def test_case_mismatch_fails(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[r](../../agents.md)\n")
        self.assertEqual(self.kinds(), ["missing"])

    def test_absolute_and_urls(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[a](/etc/passwd) [u](https://x.io) [m](mailto:a@b.c)\n")
        self.assertEqual(self.kinds(), ["absolute"])

    def test_code_fences_and_inline_code_ignored(self) -> None:
        self.link("src/slice-a/AGENTS.md", "```\n[x](./nope.md)\n```\n`[y](./nope2.md)`\n")
        self.assertEqual(self.kinds(), [])

    def test_duplicate_heading_slug(self) -> None:
        self.link("src/slice-a/AGENTS.md", "# A\n# A\n[a](#a-1) [b](#a-2)\n")
        self.assertEqual(self.kinds(), ["anchor"])


class Boundary(LinkFixture):
    def test_sibling_internals_are_boundary(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[b](../slice-b/AGENTS.md)\n")
        self.assertEqual(self.kinds(), ["boundary"])  # sibling context does not inherit laterally

    def test_sibling_slice_root_dir_is_boundary(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[b](../slice-b/)\n")
        self.assertEqual(self.kinds(), ["boundary"])

    def test_sibling_public_contract_allowed(self) -> None:
        write(self.root, "src/slice-b/README.md", "# B\n")
        write(self.root, "src/slice-b/contracts.py", "x = 1\n")
        write(self.root, "src/slice-b/contracts/api.md", "# API\n")
        self.link("src/slice-a/AGENTS.md", "[a](../slice-b/README.md) [b](../slice-b/contracts.py) [c](../slice-b/contracts/api.md)\n")
        self.assertEqual(self.kinds(), [])

    def test_shared_core_link_allowed(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[s](../shared_core/README.md) [c](../shared_core/contracts.py)\n")
        self.assertEqual(self.kinds(), [])

    def test_src_level_and_root_docs_not_slices(self) -> None:
        self.link("src/AGENTS.md", "[b](./slice-b/AGENTS.md)\n")
        self.link("README.md", "[a](src/slice-a/AGENTS.md)\n")
        self.assertEqual(self.kinds(), [])

    def test_cli_exit_codes(self) -> None:
        self.link("src/slice-a/AGENTS.md", "[x](./nope.md)\n")
        with self.assertRaises(SystemExit) as e:
            lc.main(["check-links", str(self.root), "--all"])
        self.assertEqual(e.exception.code, lc.EXIT_CONTEXT)
        self.link("src/slice-a/AGENTS.md", "[x](./nope.md) [b](../slice-b/AGENTS.md)\n")
        with self.assertRaises(SystemExit) as e:
            lc.main(["check-links", str(self.root), "--all"])
        self.assertEqual(e.exception.code, lc.EXIT_BOUNDARY)


class PlanClosure(LinkFixture):
    def build_checkout(self) -> None:
        """Flat VSA form of the Shared Core / SKILL.md / intent->spec->plan schema."""
        r = self.root
        write(r, "src/shared_core/types/index.ts", "export {}\n")
        write(r, "src/shared_core/skills/run-tdd/SKILL.md", "# TDD\n")
        base = "src/checkout/"
        write(r, base + "AGENTS.md", "[i](./intent.md) [s](./spec.md) [p](./plan.md)\n[t](../shared_core/types/index.ts#checkout)\n[k](../shared_core/skills/run-tdd/SKILL.md)\n[r](../../AGENTS.md)\n[l](./skills/validate-payment/SKILL.md)\n")
        write(r, base + "skills/validate-payment/SKILL.md", "# Validate\n")
        write(r, base + "intent.md", "# Intent\n")
        write(r, base + "spec.md", "[m](../shared_core/types/index.ts)\n[sec](../../AGENTS.md#security-and-execution-bounds)\n")
        write(r, base + "plan.md", "[d](./spec.md)\n")

    def test_checkout_schema_resolves_from_plan(self) -> None:
        self.build_checkout()
        r = lc.run(self.root, [self.root / "src/checkout/plan.md"], True)
        self.assertEqual(r["errors"], [])
        self.assertIn("AGENTS.md", r["files_checked"])  # closure reached root via spec.md anchor

    def test_all_mode_covers_schema(self) -> None:
        self.build_checkout()
        self.assertEqual(self.kinds(), [])

    def test_features_layout_depth_is_rejected(self) -> None:
        """src/features/<slice> is not canonical (ADR-0002): flat-depth links from it break."""
        self.build_checkout()
        (self.root / "src/features").mkdir()
        (self.root / "src/checkout").rename(self.root / "src/features/checkout")
        self.assertIn("missing", self.kinds())

    def test_plan_closure_catches_transitive_break(self) -> None:
        self.build_checkout()
        (self.root / "src/checkout/spec.md").write_text("[m](../shared_core/types/missing.ts)\n", encoding="utf-8")
        r = lc.run(self.root, [self.root / "src/checkout/plan.md"], True)
        self.assertEqual([e["kind"] for e in r["errors"]], ["missing"])
        self.assertEqual(r["errors"][0]["file"], "src/checkout/spec.md")

    def test_cycle_terminates(self) -> None:
        self.link("src/slice-a/x.md", "[y](./y.md)\n")
        self.link("src/slice-a/y.md", "[x](./x.md)\n")
        self.assertEqual(self.kinds(files=[self.root / "src/slice-a/x.md"], follow=True), [])



class ReferenceLinks(LinkFixture):
    """v1.2.1: reference-style links are validated through their definitions."""

    def test_reference_definition_missing_target(self) -> None:
        self.link("src/slice-a/plan.md", "See [ctx][sib].\n\n[sib]: ./missing.md\n")
        self.assertEqual(self.kinds(), ["missing"])

    def test_reference_definition_sibling_boundary(self) -> None:
        self.link("src/slice-a/plan.md", "See [ctx][sib].\n\n[sib]: ../slice-b/AGENTS.md\n")
        self.assertEqual(self.kinds(), ["boundary"])

    def test_reference_definition_valid_and_titled(self) -> None:
        self.link("src/slice-a/plan.md", '[s][core]\n\n[core]: ../shared_core/README.md "Shared"\n')
        self.assertEqual(self.kinds(), [])

    def test_reference_definition_in_plan_closure(self) -> None:
        self.link("src/slice-a/plan.md", "[n][next]\n\n[next]: ./spec.md\n")
        self.link("src/slice-a/spec.md", "[x](./gone.md)\n")
        files = [self.root / "src/slice-a/plan.md"]
        self.assertEqual(self.kinds(files=files, follow=True), ["missing"])

    def test_angle_bracket_destination_with_spaces(self) -> None:
        write(self.root, "src/slice-a/my spec.md", "# Spec\n")
        self.link("src/slice-a/plan.md", '[s][spec]\n\n[spec]: <my spec.md> "Specification"\n')
        self.assertEqual(self.kinds(), [])
        self.link("src/slice-a/plan.md", "[s][spec]\n\n[spec]: <no such spec.md>\n")
        self.assertEqual(self.kinds(), ["missing"])

    def test_footnotes_fences_and_urls_ignored(self) -> None:
        self.link(
            "src/slice-a/plan.md",
            "Text[^1]\n\n[^1]: not a link\n\n```\n[x]: ./nope.md\n```\n\n[web]: https://example.invalid/x\n",
        )
        self.assertEqual(self.kinds(), [])


if __name__ == "__main__":
    unittest.main()
