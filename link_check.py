#!/usr/bin/env python3
"""Deterministic CCI-HB relative-link validator (stdlib only).

Validates that every relative Markdown link in the instruction/task-context graph
resolves cleanly BEFORE a plan executes or a commit lands.

Usage:
    python link_check.py check-links <repo_root> --all
    python link_check.py check-links <repo_root> --files <md> [<md> ...]
    python link_check.py check-links <repo_root> --plan <plan.md>   # plan + transitive md closure

Checks (fail closed, all errors reported, not just the first):
    escape    link resolves outside repo_root                       -> exit 1
    absolute  link starts with "/" (must be relative)               -> exit 1
    missing   target file/dir does not exist (exact case)           -> exit 1
    anchor    #fragment not a heading in target .md (GitHub slugs)  -> exit 1
    boundary  slice -> sibling slice link that is not a public      -> exit 2
              contract (src/shared_core/** or <slice>/README.md,
              <slice>/contracts.py, <slice>/contracts/**)

Skipped by design: URL schemes (http, mailto, ...), fenced code, inline code,
fragments on non-Markdown targets (unverifiable; counted in `unverified_anchors`).

Exit codes match context_resolver.py:
    0  clean
    1  broken link / usage failure
    2  boundary violation (wins over 1 when both occur)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from context_resolver import EXIT_BOUNDARY, EXIT_CONTEXT

# Layout is the flat VSA form: src/<slice>/... (ADR-0002). shared_core is the
# first-class contract slice; other slices expose only these top-level entries.
SHARED = "src/shared_core"
PUBLIC_CONTRACTS = ("README.md", "contracts.py", "contracts")
SKIP_DIRS = {".git", ".worktrees", "node_modules", "__pycache__", ".venv"}

LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:|^//")
FENCE_RE = re.compile(r"^\s{0,3}(```+|~~~+)")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
# Reference-style link definition: `[label]: target "title"` (not footnotes `[^1]:`).
# An angle-bracketed destination may contain spaces: `[s]: <my spec.md> "Spec"`.
REF_DEF_RE = re.compile(r"^\s{0,3}\[(?!\^)[^\]]+\]:\s*(?:<([^>\n]+)>|([^\s<>]+))(?:\s+.*)?$")


def _fail(message: str, code: int = EXIT_CONTEXT) -> "NoReturn":
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(code)


def _visible_lines(text: str):
    """Yield (lineno, line, in_fence) with fenced blocks flagged."""
    fence: str | None = None
    for no, line in enumerate(text.splitlines(), 1):
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            yield no, line, True
            continue
        yield no, line, fence is not None


def iter_links(text: str):
    for no, line, in_fence in _visible_lines(text):
        if in_fence:
            continue
        visible = INLINE_CODE_RE.sub("", line)
        for m in LINK_RE.finditer(visible):
            yield no, m.group(1)
        # Reference-style links ([text][label]) resolve through their definition,
        # so validating every definition covers them (v1.2.1).
        ref = REF_DEF_RE.match(visible)
        if ref:
            yield no, ref.group(1) or ref.group(2)


def slugify(heading: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = re.sub(r"[^\w\- ]", "", text.lower()).strip()
    return text.replace(" ", "-")


def heading_slugs(text: str) -> set[str]:
    seen: dict[str, int] = {}
    slugs: set[str] = set()
    for _, line, in_fence in _visible_lines(text):
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = slugify(m.group(1))
        n = seen.get(base, 0)
        seen[base] = n + 1
        slugs.add(base if n == 0 else f"{base}-{n}")
    return slugs


def _exists_exact(repo_root: Path, full: Path) -> bool:
    """Case-sensitive existence, so a Windows/macOS pass can't hide a Linux CI failure."""
    cur = repo_root
    for part in full.relative_to(repo_root).parts:
        try:
            if part not in {p.name for p in cur.iterdir()}:
                return False
        except OSError:
            return False
        cur = cur / part
    return True


def slice_of(rel: Path, is_dir: bool = False) -> str | None:
    """`src/<slice>` for paths inside a slice dir; None for src/AGENTS.md, root docs, etc."""
    parts = rel.parts
    if parts and parts[0] == "src" and (len(parts) >= 3 or (len(parts) == 2 and is_dir)):
        return "/".join(parts[:2])
    return None


def cross_slice_allowed(rel: Path, tgt_slice: str) -> bool:
    """Contracts-only: shared_core is open; other slices expose only PUBLIC_CONTRACTS."""
    if tgt_slice == SHARED:
        return True
    inner = rel.parts[2:]
    return bool(inner) and inner[0] in PUBLIC_CONTRACTS


def check_file(repo_root: Path, src: Path, cache: dict[Path, set[str]]):
    """Return (errors, links_checked, unverified_anchors, md_targets)."""
    errors: list[dict] = []
    md_targets: list[Path] = []
    checked = unverified = 0
    src_rel = src.relative_to(repo_root)
    src_slice = slice_of(src_rel)

    def err(kind: str, line: int, link: str, detail: str) -> None:
        errors.append(
            {"file": src_rel.as_posix(), "line": line, "link": link, "kind": kind, "detail": detail}
        )

    text = src.read_text(encoding="utf-8")
    for line, raw in iter_links(text):
        if SCHEME_RE.match(raw):
            continue
        checked += 1
        path_part, _, frag = raw.partition("#")
        path_part = unquote(path_part.partition("?")[0])
        frag = unquote(frag)

        if path_part.startswith("/"):
            err("absolute", line, raw, "absolute path; use a relative link")
            continue

        full = src if not path_part else (src.parent / path_part).resolve(strict=False)
        try:
            rel = full.relative_to(repo_root)
        except ValueError:
            err("escape", line, raw, "resolves outside repo root")
            continue

        if path_part and not _exists_exact(repo_root, full):
            err("missing", line, raw, f"target not found: {rel.as_posix()}")
            continue

        tgt_slice = slice_of(rel, full.is_dir())
        if src_slice and tgt_slice and src_slice != tgt_slice and not cross_slice_allowed(rel, tgt_slice):
            err(
                "boundary", line, raw,
                f"{src_slice} -> {rel.as_posix()}: cross-slice links may target only {SHARED} "
                f"or a slice's public contract ({', '.join(PUBLIC_CONTRACTS)})",
            )
            continue

        if full.is_file() and full.suffix.lower() == ".md":
            md_targets.append(full)
            if frag:
                if full not in cache:
                    cache[full] = heading_slugs(full.read_text(encoding="utf-8"))
                if frag.lower() not in cache[full]:
                    err("anchor", line, raw, f"no heading '#{frag}' in {rel.as_posix()}")
        elif frag:
            unverified += 1

    return errors, checked, unverified, md_targets


def collect_all(repo_root: Path) -> list[Path]:
    return sorted(
        p
        for p in repo_root.rglob("*.md")
        if not (SKIP_DIRS & set(p.relative_to(repo_root).parts))
    )


def _as_file(repo_root: Path, p: Path) -> Path:
    full = (p if p.is_absolute() else repo_root / p).resolve(strict=False)
    try:
        full.relative_to(repo_root)
    except ValueError:
        _fail(f"path escapes repo root: {p}")
    if not full.is_file():
        _fail(f"not a file: {p}")
    return full


def run(repo_root: Path, files: list[Path], follow: bool) -> dict:
    cache: dict[Path, set[str]] = {}
    queue = list(files)
    seen: set[Path] = set()
    errors: list[dict] = []
    links = unverified = 0
    while queue:
        src = queue.pop(0)
        if src in seen:
            continue
        seen.add(src)
        e, n, u, md = check_file(repo_root, src, cache)
        errors += e
        links += n
        unverified += u
        if follow:
            queue += [t for t in md if t not in seen]
    return {
        "status": "ok" if not errors else "fail",
        "files_checked": sorted(p.relative_to(repo_root).as_posix() for p in seen),
        "links_checked": links,
        "unverified_anchors": unverified,
        "errors": errors,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check-links", help="validate relative Markdown links")
    p.add_argument("repo_root", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true", help="every *.md in the repo")
    mode.add_argument("--files", nargs="+", type=Path, help="specific markdown files")
    mode.add_argument("--plan", type=Path, help="plan.md plus its transitive markdown closure")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    repo_root = args.repo_root.resolve()
    if not repo_root.is_dir():
        _fail(f"repo_root is not a directory: {args.repo_root}")

    if args.all:
        files, follow = collect_all(repo_root), False
    elif args.plan:
        files, follow = [_as_file(repo_root, args.plan)], True
    else:
        files, follow = [_as_file(repo_root, f) for f in args.files], False

    report = run(repo_root, files, follow)
    print(json.dumps(report, indent=2))
    if not report["errors"]:
        return
    for e in report["errors"]:
        print(f"{e['kind'].upper():9} {e['file']}:{e['line']}  ({e['link']})  {e['detail']}", file=sys.stderr)
    raise SystemExit(EXIT_BOUNDARY if any(e["kind"] == "boundary" for e in report["errors"]) else EXIT_CONTEXT)


if __name__ == "__main__":
    main()
