#!/usr/bin/env python3
"""Deterministic CCI-HB context resolver and mutation-boundary validator.

Compatibility usage:
    python context_resolver.py <repo_root> <target>

Explicit commands:
    python context_resolver.py resolve <repo_root> <target>
    python context_resolver.py check-boundary <repo_root> <target> --files <path> [<path> ...]
    python context_resolver.py check-boundary <repo_root> <target> --staged

Exit codes:
    0  success
    1  context/invariant/usage failure
    2  mutation-boundary violation
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Iterable

SECTIONS = {"invariants", "defaults", "guidance", "scope"}
EXIT_CONTEXT = 1
EXIT_BOUNDARY = 2


def _fail(message: str, code: int = EXIT_CONTEXT) -> "NoReturn":
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(code)


def _repo_relative(repo_root: Path, path: Path) -> Path:
    repo_root = repo_root.resolve()
    path = path.resolve()
    try:
        return path.relative_to(repo_root)
    except ValueError:
        _fail(f"path escapes repo root: {path}")


def parse_instruction_file(path: Path) -> dict:
    """Parse the deliberately small machine-readable subset of AGENTS.md."""
    result = {"scope": [], "invariants": {}, "defaults": {}, "guidance": []}
    section: str | None = None

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            candidate = line[3:].strip().lower()
            section = candidate if candidate in SECTIONS else None
            continue

        if not line or section is None:
            continue

        if section in {"invariants", "defaults"} and line.startswith("-"):
            body = line[1:].strip()
            if "=" not in body:
                continue
            key, value = body.split("=", 1)
            result[section][key.strip()] = value.strip()
        elif section == "scope":
            result["scope"].append(line)
        elif section == "guidance":
            result["guidance"].append(line)

    return result


def _resolve_target(repo_root: Path, target: Path) -> Path:
    """Interpret relative targets from repo_root, not from the caller's cwd."""
    repo_root = repo_root.resolve()
    target = target if target.is_absolute() else repo_root / target
    return target.resolve(strict=False)


def instruction_chain(repo_root: Path, target: Path) -> list[Path]:
    """Return AGENTS.md files from repo root to the target, excluding siblings."""
    repo_root = repo_root.resolve()
    target = _resolve_target(repo_root, target)
    _repo_relative(repo_root, target)

    # A target that does not exist is its own authority root: absence must never
    # widen authority to the parent (v1.2.1).
    directory = target if (target.is_dir() or not target.exists()) else target.parent
    rel = directory.relative_to(repo_root)

    dirs = [repo_root]
    current = repo_root
    for part in rel.parts:
        current = current / part
        dirs.append(current)

    return [d / "AGENTS.md" for d in dirs if (d / "AGENTS.md").is_file()]


def resolve(repo_root: Path, target: Path) -> dict:
    """Resolve effective context and authority for a target path."""
    repo_root = repo_root.resolve()
    target = _resolve_target(repo_root, target)
    _repo_relative(repo_root, target)

    chain = instruction_chain(repo_root, target)
    invariants: dict[str, str] = {}
    defaults: dict[str, str] = {}
    guidance: list[dict[str, object]] = []

    for file in chain:
        parsed = parse_instruction_file(file)

        for key, value in parsed["invariants"].items():
            if key in invariants and invariants[key] != value:
                _fail(
                    "invariant override detected: "
                    f"{key!r} was {invariants[key]!r}, attempted {value!r} "
                    f"in {file.relative_to(repo_root)}"
                )
            invariants[key] = value

        defaults.update(parsed["defaults"])
        if parsed["guidance"]:
            guidance.append(
                {
                    "file": str(file.relative_to(repo_root)),
                    "text": parsed["guidance"],
                }
            )

    target_dir = target if (target.is_dir() or not target.exists()) else target.parent
    authority_root = str(target_dir.relative_to(repo_root)) or "."

    return {
        "target": str(target.relative_to(repo_root)) or ".",
        "instruction_chain": [str(p.relative_to(repo_root)) for p in chain],
        "invariants": invariants,
        "defaults": defaults,
        "guidance": guidance,
        "authority_root": authority_root,
    }


def _normalize_planned_file(repo_root: Path, planned_file: Path) -> Path:
    """Resolve a planned file relative to repo root without requiring it to exist."""
    repo_root = repo_root.resolve()
    full_path = planned_file if planned_file.is_absolute() else repo_root / planned_file
    full_path = full_path.resolve(strict=False)
    try:
        full_path.relative_to(repo_root)
    except ValueError:
        _fail(
            f"mutation path escapes repo root: {planned_file}",
            code=EXIT_BOUNDARY,
        )
    return full_path


def validate_mutation_boundary(
    repo_root: Path, target: Path, planned_files: Iterable[Path]
) -> None:
    """Fail closed if any planned mutation escapes the target's authority root.

    Authority is intentionally independent from inherited context: ancestors may supply
    context while writes remain bounded to the target directory/subtree.
    """
    repo_root = repo_root.resolve()
    resolved = resolve(repo_root, target)
    authority_root = (repo_root / resolved["authority_root"]).resolve(strict=False)

    violations: list[str] = []
    for planned_file in planned_files:
        full_path = _normalize_planned_file(repo_root, Path(planned_file))
        try:
            full_path.relative_to(authority_root)
        except ValueError:
            try:
                display = str(full_path.relative_to(repo_root))
            except ValueError:
                display = str(full_path)
            violations.append(display)

    if violations:
        print("ERROR: mutation boundary violation", file=sys.stderr)
        print(f"Target authority: {resolved['authority_root']}", file=sys.stderr)
        for violation in violations:
            print(f"Blocked file: {violation}", file=sys.stderr)
        print(
            "Rule: cross-slice mutation requires a dedicated task/worktree "
            "with an authority root that owns those files.",
            file=sys.stderr,
        )
        raise SystemExit(EXIT_BOUNDARY)


def staged_files(repo_root: Path) -> list[Path]:
    """Return staged paths that can mutate repository contents."""
    repo_root = repo_root.resolve()
    try:
        completed = subprocess.run(
            [
                "git",
                "diff",
                "--cached",
                "--name-only",
                # Deletions and both sides of a rename are mutations too:
                # --no-renames reports a rename as D(old) + A(new).
                "--no-renames",
                "--diff-filter=ACDMT",
            ],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        _fail("git executable not found")
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() or exc.stdout.strip() or str(exc)
        _fail(f"unable to inspect staged files: {detail}")

    return [Path(line.strip()) for line in completed.stdout.splitlines() if line.strip()]


def _unique_paths(paths: Iterable[Path]) -> list[Path]:
    seen: set[str] = set()
    result: list[Path] = []
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    resolve_parser = subparsers.add_parser("resolve", help="resolve effective context")
    resolve_parser.add_argument("repo_root", type=Path)
    resolve_parser.add_argument("target", type=Path)

    boundary_parser = subparsers.add_parser(
        "check-boundary", help="validate planned/staged file mutations"
    )
    boundary_parser.add_argument("repo_root", type=Path)
    boundary_parser.add_argument("target", type=Path)
    boundary_parser.add_argument(
        "--files",
        nargs="*",
        type=Path,
        default=[],
        help="repo-relative or absolute paths planned for mutation",
    )
    boundary_parser.add_argument(
        "--staged",
        action="store_true",
        help="also validate staged Git mutations",
    )

    return parser


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)

    # Preserve the v1.0.0 CLI: ``context_resolver.py <repo_root> <target>``.
    if argv and argv[0] not in {"resolve", "check-boundary", "-h", "--help"}:
        argv.insert(0, "resolve")

    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "resolve":
        print(json.dumps(resolve(args.repo_root, args.target), indent=2))
        return

    planned = list(args.files)
    if args.staged:
        planned.extend(staged_files(args.repo_root))

    validate_mutation_boundary(args.repo_root, args.target, _unique_paths(planned))
    print(
        json.dumps(
            {
                "status": "ok",
                "target": str(args.target),
                "files_checked": [str(path) for path in _unique_paths(planned)],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
