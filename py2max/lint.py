"""Patch-level linting: structural and connection health checks.

``lint(patcher)`` returns a list of :class:`Finding`s -- errors and warnings --
covering connection validity, out-of-range ports, orphaned and duplicate
patchlines, duplicate IDs, overlapping objects, off-canvas objects, unknown object
classes, and inlet/outlet boxes out of creation order. It is the productized
form of the ad-hoc checks that repeatedly caught real bugs, and the basis for
on-by-default checking on ``save()``.

Subpatchers are linted too; their findings carry the path of box ids that
leads to them (``sub-id/obj-1``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from .maxref.parser import _object_data as get_object_info
from .maxref import porttypes
from .utils import object_name

# --- severities ---
ERROR = "error"
WARNING = "warning"

# --- finding codes ---
E_DUP_ID = "E-DUP-ID"
E_ORPHAN_LINE = "E-ORPHAN-LINE"
E_OUTLET_RANGE = "E-OUTLET-RANGE"
E_INLET_RANGE = "E-INLET-RANGE"
E_BAD_CONNECTION = "E-BAD-CONNECTION"
W_OVERLAP = "W-OVERLAP"
W_OFFCANVAS = "W-OFFCANVAS"
W_UNKNOWN_OBJECT = "W-UNKNOWN-OBJECT"
W_PORT_ORDER = "W-PORT-ORDER"
W_DUP_LINE = "W-DUP-LINE"
# signal-flow and message-semantics checks: mistakes that pass the port and
# type checks above but leave a patch silent or stuck
W_DAC_MONO = "W-DAC-MONO"
W_ZERO_GAIN = "W-ZERO-GAIN"
W_SIGNAL_UNUSED = "W-SIGNAL-UNUSED"
W_BANG_IGNORED = "W-BANG-IGNORED"
W_BANG_REPEATS = "W-BANG-REPEATS"
W_METRO_INTERVAL = "W-METRO-INTERVAL"
W_ADSR_NO_GATE = "W-ADSR-NO-GATE"
W_BIQUAD_ZERO = "W-BIQUAD-ZERO"

#: one-line description per code (``py2max validate --list-rules``)
RULES = {
    E_DUP_ID: "two boxes share an id",
    E_ORPHAN_LINE: "a cord references a missing box",
    E_OUTLET_RANGE: "a cord leaves an outlet the box does not have",
    E_INLET_RANGE: "a cord enters an inlet the box does not have",
    E_BAD_CONNECTION: "the outlet sends a message the inlet cannot take",
    W_OVERLAP: "two boxes overlap",
    W_OFFCANVAS: "a box extends outside the patcher window",
    W_UNKNOWN_OBJECT: "the object is not in the Max reference",
    W_PORT_ORDER: "inlet/outlet boxes are not left to right in creation order",
    W_DUP_LINE: "the same cord appears twice",
    W_DAC_MONO: "a stereo dac~/ezdac~ gets signal in one channel only",
    W_ZERO_GAIN: "*~ with no argument and nothing in its right inlet: silence",
    W_SIGNAL_UNUSED: "a signal outlet feeds nothing",
    W_BANG_IGNORED: "a bang into an inlet that does nothing with it",
    W_BANG_REPEATS: "only bangs reach an arithmetic object: its output never changes",
    W_METRO_INTERVAL: "a number box into metro's on/off inlet, not its interval",
    W_ADSR_NO_GATE: "adsr~ output is used but nothing reaches its gate inlet",
    W_BIQUAD_ZERO: "biquad~ feed-forward coefficients a0, a1, a2 are all 0: silence",
}


@dataclass
class Finding:
    """A single lint result."""

    code: str
    severity: str
    message: str
    obj_id: Optional[str] = None
    #: (src_id, outlet, dst_id, inlet) for connection findings
    line: Optional[Tuple[str, int, str, int]] = None
    #: (file, line) of the script call that made the box or cord, if recorded
    source: Optional[Tuple[str, int]] = None

    def __str__(self) -> str:
        where = ""
        if self.line is not None:
            s, so, d, di = self.line
            where = f" [{s}:{so} -> {d}:{di}]"
        elif self.obj_id is not None:
            where = f" [{self.obj_id}]"
        return f"{self.severity.upper()} {self.code}: {self.message}{where}"


def _overlap(a: Any, b: Any) -> bool:
    return bool(
        a[0] < b[0] + b[2]
        and b[0] < a[0] + a[2]
        and a[1] < b[1] + b[3]
        and b[1] < a[1] + a[3]
    )


def _port(pair: Any, idx: int) -> int:
    """Second element of a source/destination pair, defaulting to 0."""
    return int(pair[idx]) if len(pair) > idx else 0


#: recorders whose signal outlet reports progress (elapsed ms, sync), not audio
_PROGRESS_OUTLETS = {"sfrecord~", "record~"}
# arithmetic objects: a bang into the left inlet re-sends the stored result
_ARITHMETIC = frozenset(
    "+ - * / % !- !/ pow min max & | << >> == != > < >= <= && ||".split()
)
# (object, inlet) -> why a bang there is ignored
_BANG_IGNORED = {
    ("adsr~", 0): "adsr~ starts on a non-zero number and releases on 0; "
    "it has no bang method (send a 1 message)",
}
_TRIGGER_KINDS = {"b": porttypes.BANG, "i": porttypes.INT, "f": porttypes.FLOAT}


def _emits(box: Any, outlet: int) -> str:
    """What ``box`` sends from ``outlet``, reading typed args where maxref cannot.

    ``t b i`` and ``sel 0 1`` declare their outlets as "any"; their arguments
    say what each outlet sends.
    """
    name = object_name(box)
    args = (getattr(box, "text", "") or "").split()[1:]
    if name in ("t", "trigger") and outlet < len(args):
        return _TRIGGER_KINDS.get(args[outlet][:1], porttypes.ANY)
    if name in ("sel", "select") and outlet < len(args):
        return porttypes.BANG
    return porttypes.outlet_emits(name, outlet)


def _biquad_silent(args: List[str]) -> bool:
    """True if biquad~ arguments leave a0, a1 and a2 at 0 (missing ones are 0)."""
    coeffs_text = []
    for a in args[:3]:
        if a.startswith("@"):  # attributes follow the arguments
            break
        coeffs_text.append(a)
    try:
        coeffs = [float(a) for a in coeffs_text]
    except ValueError:
        return False  # not plain numbers: cannot tell
    return not any(coeffs)


def _lint_semantics(
    patcher: Any, by_id: dict[str, Any], findings: List[Finding], qid: Any
) -> None:
    """Signal-flow and message checks for one patcher level (Max objects only)."""
    into: dict[str, dict[int, list[Tuple[Any, int]]]] = {}
    out_count: dict[str, int] = {}
    for pl in patcher._lines:
        src, dst = by_id.get(pl.source[0]), by_id.get(pl.destination[0])
        if src is None or dst is None:
            continue
        inlet = _port(pl.destination, 1)
        into.setdefault(dst.id, {}).setdefault(inlet, []).append(
            (src, _port(pl.source, 1))
        )
        out_count[src.id] = out_count.get(src.id, 0) + 1

    def warn(code: str, box: Any, message: str) -> None:
        findings.append(Finding(code, WARNING, message, obj_id=qid(box.id)))

    for box in by_id.values():
        name = object_name(box)
        inlets = into.get(box.id, {})
        n_in, n_out = porttypes.box_port_counts(box, name)

        if name in ("ezdac~", "dac~") and n_in == 2:
            wired = {i for i in (0, 1) if inlets.get(i)}
            if len(wired) == 1:
                side, other = ("left", "right") if 0 in wired else ("right", "left")
                warn(
                    W_DAC_MONO,
                    box,
                    f"{name} gets signal in its {side} channel only; "
                    f"connect the source to the {other} inlet too",
                )

        args: List[str] = str(getattr(box, "text", "") or "").split()[1:]
        if name == "*~" and not args and inlets.get(0) and not inlets.get(1):
            warn(
                W_ZERO_GAIN,
                box,
                "*~ has no argument and nothing in its right inlet, so it "
                "multiplies by 0; give it an argument or connect inlet 1",
            )

        if name == "adsr~" and out_count.get(box.id) and not inlets.get(0):
            warn(
                W_ADSR_NO_GATE,
                box,
                "nothing reaches adsr~'s gate inlet, so its output stays 0; "
                "send a non-zero number to start it and 0 to release it",
            )

        if (
            name == "biquad~"
            and inlets.get(0)
            and all(_emits(s, o) == porttypes.SIGNAL for s, o in inlets[0])
            and not any(inlets.get(i) for i in (1, 2, 3))
            and _biquad_silent(args)
        ):
            warn(
                W_BIQUAD_ZERO,
                box,
                "biquad~ coefficients a0, a1 and a2 are 0 (the default), so it "
                "outputs silence; give 5 coefficients, connect inlets 1-3, or "
                "use svf~ or lores~ for a filter by frequency",
            )

        if n_out and not out_count.get(box.id) and name not in _PROGRESS_OUTLETS:
            if any(_emits(box, i) == porttypes.SIGNAL for i in range(n_out)):
                warn(W_SIGNAL_UNUSED, box, f"{name}'s signal output feeds nothing")

        for inlet, sources in inlets.items():
            kinds = [_emits(src, outlet) for src, outlet in sources]
            if (name, inlet) in _BANG_IGNORED and porttypes.BANG in kinds:
                warn(W_BANG_IGNORED, box, _BANG_IGNORED[(name, inlet)])
            if (
                name in _ARITHMETIC
                and inlet == 0
                and all(k == porttypes.BANG for k in kinds)
            ):
                warn(
                    W_BANG_REPEATS,
                    box,
                    f"only bangs reach {name}'s left inlet; a bang re-sends the "
                    "stored result (0 until a number arrives), so the output "
                    "never changes",
                )
            if name in ("metro", "qmetro") and inlet == 0 and porttypes.FLOAT in kinds:
                warn(
                    W_METRO_INTERVAL,
                    box,
                    f"a number into {name}'s left inlet starts (non-zero) or "
                    "stops (0) it; the interval goes in the right inlet",
                )


def _attach_sources(
    patcher: Any, findings: List[Finding], by_id: dict[str, Any], qid: Any
) -> None:
    """Copy each box's or cord's recorded ``_source`` onto its findings."""
    lines = {
        (
            qid(pl.source[0]),
            _port(pl.source, 1),
            qid(pl.destination[0]),
            _port(pl.destination, 1),
        ): pl
        for pl in patcher._lines
    }
    boxes = {qid(box_id): box for box_id, box in by_id.items()}
    for f in findings:
        owner = lines.get(f.line) if f.line is not None else boxes.get(f.obj_id or "")
        f.source = getattr(owner, "_source", None)


def lint(patcher: Any) -> List[Finding]:
    """Return all lint findings for ``patcher`` and its subpatchers, errors first."""
    findings: List[Finding] = []
    _lint_level(patcher, findings, path="")
    findings.sort(key=lambda f: 0 if f.severity == ERROR else 1)
    return findings


def _lint_level(patcher: Any, findings: List[Finding], path: str) -> None:
    """Lint one patcher level; recurse into subpatchers.

    ``path`` prefixes object ids so a finding inside ``p sub`` is reported as
    ``sub-box-id/obj-1`` rather than an ambiguous ``obj-1``.
    """

    def qid(box_id: str) -> str:
        return f"{path}{box_id}"

    start = len(findings)
    boxes = list(patcher._boxes)
    by_id: dict[str, Any] = {}
    # maxref describes Max objects; rnbo~ and gen~ patchers use other ones
    max_objects = getattr(patcher, "classnamespace", "box") == "box"

    # duplicate IDs
    for b in boxes:
        if b.id in by_id:
            findings.append(
                Finding(
                    E_DUP_ID, ERROR, f"duplicate object id {b.id!r}", obj_id=qid(b.id)
                )
            )
        else:
            by_id[b.id] = b

    # unknown object classes
    for b in boxes if max_objects else []:
        name = object_name(b)
        if name and get_object_info(name) is None:
            findings.append(
                Finding(
                    W_UNKNOWN_OBJECT,
                    WARNING,
                    f"object {name!r} is not in the Max reference",
                    obj_id=qid(b.id),
                )
            )

    # off-canvas: object extends outside the patcher window. A loaded patch
    # need not carry "rect"; then there is no window to check against.
    rect = getattr(patcher, "rect", None)
    win_w, win_h = (float(rect[2]), float(rect[3])) if rect else (0.0, 0.0)
    for b in boxes if rect else []:
        r = b.patching_rect
        x, y, w, h = float(r[0]), float(r[1]), float(r[2]), float(r[3])
        if x < 0 or y < 0 or x + w > win_w or y + h > win_h:
            findings.append(
                Finding(
                    W_OFFCANVAS,
                    WARNING,
                    f"object {b.id!r} extends outside the patcher window "
                    f"({win_w:.0f}x{win_h:.0f})",
                    obj_id=qid(b.id),
                )
            )

    # Max numbers inlet/outlet boxes by x, not creation order; a mismatch
    # silently swaps the ports of the patcher (or abstraction) they belong to.
    for kind in ("inlet", "outlet"):
        ports = [b for b in boxes if object_name(b) == kind]
        for prev, cur in zip(ports, ports[1:]):
            if float(cur.patching_rect[0]) <= float(prev.patching_rect[0]):
                findings.append(
                    Finding(
                        W_PORT_ORDER,
                        WARNING,
                        f"{kind} {cur.id!r} is not right of {prev.id!r}, which was "
                        f"created before it; Max numbers {kind}s by x position",
                        obj_id=qid(cur.id),
                    )
                )

    # overlaps (dimension-aware)
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if _overlap(boxes[i].patching_rect, boxes[j].patching_rect):
                findings.append(
                    Finding(
                        W_OVERLAP,
                        WARNING,
                        f"objects {boxes[i].id!r} and {boxes[j].id!r} overlap",
                        obj_id=qid(boxes[i].id),
                    )
                )

    # patchlines: duplicates, orphans, out-of-range ports, message types
    seen: set[Tuple[str, int, str, int]] = set()
    for pl in patcher._lines:
        src_id, outlet = pl.source[0], _port(pl.source, 1)
        dst_id, inlet = pl.destination[0], _port(pl.destination, 1)
        line = (qid(src_id), outlet, qid(dst_id), inlet)
        if line in seen:
            # Max loads a repeated cord, so this warns rather than errors
            findings.append(
                Finding(W_DUP_LINE, WARNING, "duplicate patchline", line=line)
            )
            continue
        seen.add(line)
        sb, db = by_id.get(src_id), by_id.get(dst_id)
        if sb is None or db is None:
            findings.append(
                Finding(
                    E_ORPHAN_LINE,
                    ERROR,
                    "patchline references a missing object",
                    line=line,
                )
            )
            continue
        if not max_objects:
            continue

        src_name, dst_name = object_name(sb), object_name(db)
        _, n_out = porttypes.box_port_counts(sb, src_name)
        n_in, _ = porttypes.box_port_counts(db, dst_name)
        if n_out is not None and outlet >= n_out:
            findings.append(
                Finding(
                    E_OUTLET_RANGE,
                    ERROR,
                    f"{src_name!r} has {n_out} outlet(s); outlet {outlet} is out of range",
                    line=line,
                )
            )
            continue
        if n_in is not None and inlet >= n_in:
            findings.append(
                Finding(
                    E_INLET_RANGE,
                    ERROR,
                    f"{dst_name!r} has {n_in} inlet(s); inlet {inlet} is out of range",
                    line=line,
                )
            )
            continue

        emit = porttypes.outlet_emits(src_name, outlet)
        accepts, authoritative = porttypes.inlet_acceptance(dst_name, inlet)
        bang_reject = emit == porttypes.BANG and porttypes.inlet_rejects_bang(
            dst_name, inlet
        )
        if (
            bang_reject
            or porttypes.message_compatible(emit, accepts, authoritative) is False
        ):
            findings.append(
                Finding(
                    E_BAD_CONNECTION,
                    ERROR,
                    f"cannot connect {emit} outlet {outlet} of {src_name!r} "
                    f"to inlet {inlet} of {dst_name!r}",
                    line=line,
                )
            )

    if max_objects:
        _lint_semantics(patcher, by_id, findings, qid)
    _attach_sources(patcher, findings[start:], by_id, qid)

    # recurse into subpatchers (each has its own coordinate space)
    for b in boxes:
        child = getattr(b, "_patcher", None)
        if child is not None:
            _lint_level(child, findings, path=f"{path}{b.id}/")


def has_errors(findings: List[Finding]) -> bool:
    """True if any finding is error-severity."""
    return any(f.severity == ERROR for f in findings)
