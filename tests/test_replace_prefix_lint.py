import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from replace_prefix_lint import check_source  # noqa: E402


def _suggestions(src):
    return [(f.literal, f.suggestion) for f in check_source(src)]


# --- positives: the bug ---


def test_flags_startswith_guarded_replace():
    src = 'if path.startswith("/blob/"):\n    out = path.replace("/blob/", "")\n'
    assert _suggestions(src) == [("/blob/", "removeprefix")]


def test_flags_endswith_guarded_replace():
    src = 'if name.endswith(".git"):\n    out = name.replace(".git", "")\n'
    assert _suggestions(src) == [(".git", "removesuffix")]


def test_flags_subscript_receiver():
    # The exact shape of the real giturlparse bug.
    src = (
        'if data["path_raw"].startswith("/blob/"):\n'
        '    data["path"] = data["path_raw"].replace("/blob/", "")\n'
    )
    assert _suggestions(src) == [("/blob/", "removeprefix")]


# --- negatives: must NOT fire ---


def test_ignores_unguarded_replace():
    # No startswith/endswith guard -> the author may well mean replace-all.
    assert check_source('out = path.replace("/blob/", "")\n') == []


def test_ignores_nonempty_replacement():
    src = 'if path.startswith("/a/"):\n    out = path.replace("/a/", "/b/")\n'
    assert check_source(src) == []


def test_ignores_different_literal():
    src = 'if path.startswith("/a/"):\n    out = path.replace("/b/", "")\n'
    assert check_source(src) == []


def test_ignores_different_receiver():
    src = 'if a.startswith("/x/"):\n    out = b.replace("/x/", "")\n'
    assert check_source(src) == []


def test_clean_file_has_no_findings():
    src = "def f(x):\n    return x.removeprefix('/blob/')\n"
    assert check_source(src) == []
