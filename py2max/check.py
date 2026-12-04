"""``py2max validate``: lint patches, and the scripts that build them.

A ``.maxpat``/``.maxhelp``/``.amxd`` file is loaded and linted. A ``.py``
script is run with ``save()``/``save_as()`` stubbed out, so it writes nothing,
and every patch it built is linted. Each box and cord records the script line
that made it, so findings point at the code to change. A ``# py2max: noqa``
or ``# py2max: noqa: CODE[, CODE]`` comment on that line suppresses them.
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
import os
import runpy
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generator, Iterable, List, Optional, Sequence, Tuple
from unittest import mock

from .lint import ERROR, RULES as LINT_RULES, Finding

E_SCRIPT = "E-SCRIPT"
#: every code ``validate`` can report, with a one-line description
RULES = {**LINT_RULES, E_SCRIPT: "the script raised or exited non-zero"}

PATCH_SUFFIXES = (".maxpat", ".maxhelp", ".amxd")
# prefixed with "py2max:", as ruff prefixes its file-level directive: ruff
# claims the unprefixed form and rejects W-DAC-MONO as one of its codes
_NOQA = re.compile(r"#\s*py2max:\s*noqa(?::\s*(?P<codes>[\w\-, ]+))?", re.IGNORECASE)


@dataclass
class Report:
    """A finding with the file (and line) it is reported against."""

    path: Path
    finding: Finding
    patch: Optional[str] = None  # which patch, when a script built several

    @property
    def line(self) -> Optional[int]:
        src = self.finding.source
        return src[1] if src else None

    def __str__(self) -> str:
        f = self.finding
        where = f"{self.path}:{self.line}" if self.line else f"{self.path}"
        target = ""
        if f.line is not None:
            s, so, d, di = f.line
            target = f" [{s}:{so} -> {d}:{di}]"
        elif f.obj_id is not None:
            target = f" [{f.obj_id}]"
        patch = f" ({self.patch})" if self.patch else ""
        return f"{where}: {f.code} {f.message}{target}{patch}"


def _script_line(script: Path) -> Optional[Tuple[str, int]]:
    """(file, line) of the innermost frame running ``script``, if any."""
    frame = sys._getframe(1)
    while frame is not None:
        if Path(frame.f_code.co_filename).resolve() == script:
            return (str(script), frame.f_lineno)
        frame = frame.f_back  # type: ignore[assignment]
    return None


@contextlib.contextmanager
def _instrumented(script: Path) -> Generator[List[Any], None, None]:
    """Record root patchers, tag boxes and cords with their script line, and
    stop the script writing files. Yields the list of root patchers."""
    from .core.factory import BoxFactoryMixin
    from .core.patcher import Patcher

    roots: List[Any] = []
    init, register, add_line = (
        Patcher.__init__,
        BoxFactoryMixin._register_box,
        BoxFactoryMixin.add_line,
    )

    def patched_init(self: Any, *args: Any, **kwds: Any) -> None:
        init(self, *args, **kwds)
        if getattr(self, "_parent", None) is None:
            roots.append(self)

    def patched_register(self: Any, box: Any, *args: Any, **kwds: Any) -> Any:
        box._source = _script_line(script)
        return register(self, box, *args, **kwds)

    def patched_add_line(self: Any, *args: Any, **kwds: Any) -> Any:
        line = add_line(self, *args, **kwds)
        setattr(line, "_source", _script_line(script))
        return line

    logger = logging.getLogger("py2max")
    level = logger.level
    logger.setLevel(logging.CRITICAL)  # lint reports what the run would log
    try:
        with contextlib.ExitStack() as stack:
            for target, attr, new in (
                (Patcher, "__init__", patched_init),
                (BoxFactoryMixin, "_register_box", patched_register),
                (BoxFactoryMixin, "add_line", patched_add_line),
                (Patcher, "save", lambda self, *a, **k: None),
                (Patcher, "save_as", lambda self, *a, **k: None),
            ):
                stack.enter_context(mock.patch.object(target, attr, new))
            yield roots
    finally:
        logger.setLevel(level)


def _run_script(script: Path) -> Tuple[List[Any], List[Finding]]:
    """Run ``script``; return the root patchers it built and any run failure.

    It runs in a temporary working directory, so files it writes by relative
    path (an SVG export, say) are discarded. Absolute paths are not covered.
    """
    failures: List[Finding] = []
    saved_argv, saved_path, saved_cwd = sys.argv, list(sys.path), os.getcwd()
    sys.argv = [str(script)]
    sys.path.insert(0, str(script.parent))
    tmp = tempfile.TemporaryDirectory(prefix="py2max-validate-")
    os.chdir(tmp.name)
    try:
        with contextlib.ExitStack() as stack:
            roots = stack.enter_context(_instrumented(script))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            try:
                runpy.run_path(str(script), run_name="__main__")
            except SystemExit as exc:
                if exc.code not in (None, 0):
                    failures.append(
                        Finding(E_SCRIPT, ERROR, f"exited with status {exc.code}")
                    )
            except Exception as exc:  # report, do not crash the whole run
                tb = exc.__traceback__
                where = None
                while tb is not None:
                    if Path(tb.tb_frame.f_code.co_filename).resolve() == script:
                        where = (str(script), tb.tb_lineno)
                    tb = tb.tb_next
                failures.append(
                    Finding(
                        E_SCRIPT,
                        ERROR,
                        f"{type(exc).__name__}: {exc}",
                        source=where,
                    )
                )
    finally:
        os.chdir(saved_cwd)
        tmp.cleanup()
        sys.argv, sys.path[:] = saved_argv, saved_path
    return roots, failures


def _suppressed(report: Report, lines: Sequence[str]) -> bool:
    """True if the reported line carries a ``# py2max: noqa`` covering its code."""
    n = report.line
    if not n or n > len(lines):
        return False
    m = _NOQA.search(lines[n - 1])
    if m is None:
        return False
    codes = m.group("codes")
    if not codes:
        return True
    wanted = {c.strip().upper() for c in codes.split(",") if c.strip()}
    return report.finding.code.upper() in wanted


def check_file(path: Path) -> List[Report]:
    """Lint one patch file or py2max script."""
    from .core.patcher import Patcher

    if path.suffix.lower() == ".py":
        script = path.resolve()
        roots, failures = _run_script(script)
        reports = [Report(path, f) for f in failures]
        named = len(roots) > 1
        for p in roots:
            label = Path(str(p._path)).name if named and p._path else None
            reports += [Report(path, f, label) for f in p.lint()]
        lines = script.read_text(encoding="utf-8").splitlines()
        return [r for r in reports if not _suppressed(r, lines)]
    patcher = Patcher.from_file(path)
    return [Report(path, f) for f in patcher.lint()]


def _uses_py2max(path: Path) -> bool:
    try:
        return "py2max" in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def collect(paths: Iterable[Path]) -> List[Path]:
    """Expand directories into the patch files and py2max scripts they hold.

    A ``.py`` file found in a directory is run only if it mentions py2max;
    one named on the command line always is.
    """
    found: List[Path] = []
    for path in paths:
        if not path.is_dir():
            found.append(path)
            continue
        for child in sorted(path.rglob("*")):
            parts = child.relative_to(path).parts
            if any(p.startswith(".") or p == "__pycache__" for p in parts):
                continue
            if child.suffix.lower() in PATCH_SUFFIXES or (
                child.suffix == ".py" and _uses_py2max(child)
            ):
                found.append(child)
    return found


def _matches(code: str, prefixes: Optional[Sequence[str]]) -> bool:
    return any(code.upper().startswith(p.upper()) for p in prefixes or ())


def validate(
    paths: Iterable[Path],
    select: Optional[Sequence[str]] = None,
    ignore: Optional[Sequence[str]] = None,
) -> List[Report]:
    """Lint every patch and script under ``paths``.

    ``select`` and ``ignore`` are code prefixes, as in ruff: ``W-DAC`` matches
    ``W-DAC-MONO``, ``E`` every error.
    """
    reports: List[Report] = []
    for path in collect(paths):
        for r in check_file(path):
            code = r.finding.code
            if select and not _matches(code, select):
                continue
            if _matches(code, ignore):
                continue
            reports.append(r)
    reports.sort(key=lambda r: (str(r.path), r.line or 0, r.finding.code))
    return reports
