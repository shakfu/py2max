"""__version__ is a literal (the single-file build reads it); keep it in sync."""

import re
from pathlib import Path

import py2max


def test_version_matches_pyproject():
    text = (Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match is not None
    assert py2max.__version__ == match.group(1)
