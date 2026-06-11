"""Flag ``str.replace(P, "")`` that is guarded by ``startswith(P)`` / ``endswith(P)``.

When a ``.replace(prefix, "")`` call sits inside an ``if x.startswith(prefix):``
block, the author almost always meant to strip the *leading* marker — but
``str.replace`` removes **every** occurrence, silently corrupting any value that
contains the marker again. The correct tool is ``str.removeprefix`` (or
``str.removesuffix`` for the ``endswith`` case), or a slice on Python < 3.9.

Example of the bug this catches (a real one, found in the wild):

    if path.startswith("/blob/"):
        out = path.replace("/blob/", "")   # "/blob/x/blob/y" -> "x/y"  (wrong)

This checker is deliberately narrow: it only fires when the *same receiver* is
guarded by ``startswith``/``endswith`` with the *same* string literal and then
``.replace``-d against that literal with an empty replacement. That guard keeps
false positives near zero.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

__version__ = "0.1.0"


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    col: int
    literal: str
    suggestion: str  # "removeprefix" or "removesuffix"

    def __str__(self) -> str:
        return (
            f"{self.path}:{self.line}:{self.col}: RPL001 "
            f'.replace({self.literal!r}, "") guarded by '
            f"{'startswith' if self.suggestion == 'removeprefix' else 'endswith'}"
            f"({self.literal!r}) removes every occurrence; "
            f"use str.{self.suggestion}({self.literal!r})"
        )


def _string_literal(node: ast.expr) -> str | None:
    """Return the value if node is a string constant, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _guard(test: ast.expr) -> tuple[str, str, str] | None:
    """If `test` is `<recv>.startswith("lit")` / `.endswith("lit")`, return
    (receiver_source, literal, suggestion); else None."""
    if not (isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute)):
        return None
    method = test.func.attr
    if method not in ("startswith", "endswith"):
        return None
    if len(test.args) != 1 or test.keywords:
        return None
    literal = _string_literal(test.args[0])
    if literal is None:
        return None
    suggestion = "removeprefix" if method == "startswith" else "removesuffix"
    return ast.unparse(test.func.value), literal, suggestion


def _is_replace_to_empty(node: ast.Call, receiver_src: str, literal: str) -> bool:
    """True if `node` is `<receiver_src>.replace("literal", "")`."""
    if not (isinstance(node.func, ast.Attribute) and node.func.attr == "replace"):
        return False
    if len(node.args) != 2 or node.keywords:
        return False
    if _string_literal(node.args[0]) != literal:
        return False
    if _string_literal(node.args[1]) != "":
        return False
    return ast.unparse(node.func.value) == receiver_src


def check_source(source: str, path: str = "<unknown>") -> list[Finding]:
    """Return all findings in a Python source string."""
    tree = ast.parse(source)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        guard = _guard(node.test)
        if guard is None:
            continue
        receiver_src, literal, suggestion = guard
        for inner in ast.walk(node):
            if isinstance(inner, ast.Call) and _is_replace_to_empty(
                inner, receiver_src, literal
            ):
                findings.append(
                    Finding(path, inner.lineno, inner.col_offset, literal, suggestion)
                )
    findings.sort(key=lambda f: (f.line, f.col))
    return findings


def check_file(path: Path) -> list[Finding]:
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    try:
        return check_source(source, str(path))
    except SyntaxError:
        return []


def _iter_python_files(paths: list[str]):
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            yield from sorted(p.rglob("*.py"))
        elif p.suffix == ".py":
            yield p


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="replace-prefix-lint",
        description="Flag str.replace(P, '') guarded by startswith/endswith(P).",
    )
    parser.add_argument("paths", nargs="+", help="Python files or directories.")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    findings: list[Finding] = []
    for file in _iter_python_files(args.paths):
        findings.extend(check_file(file))

    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
