"""Patch-level linter: each finding code fires, and save-time behavior."""

import logging

import pytest

from py2max import InvalidConnectionError, InvalidPatchError, Patcher, lint
from py2max.core.common import Rect
from py2max.lint import (
    E_BAD_CONNECTION,
    E_DUP_ID,
    E_INLET_RANGE,
    E_ORPHAN_LINE,
    E_OUTLET_RANGE,
    W_OFFCANVAS,
    W_OVERLAP,
    W_PORT_ORDER,
    W_UNKNOWN_OBJECT,
)


def _codes(patcher):
    return {f.code for f in patcher.lint()}


# --- each finding code fires -------------------------------------------------
def test_bad_connection_code():
    p = Patcher()  # validation off so we can build a broken patch
    p.add_line(p.add_textbox("metro 500"), p.add_textbox("cycle~ 440"))
    assert E_BAD_CONNECTION in _codes(p)


def test_outlet_range_code():
    p = Patcher()
    p.add_line(p.add_textbox("cycle~ 440"), p.add_textbox("gain~"), outlet=5)
    assert E_OUTLET_RANGE in _codes(p)


def test_inlet_range_code():
    p = Patcher()
    p.add_line(p.add_textbox("cycle~ 440"), p.add_textbox("ezdac~"), inlet=9)
    assert E_INLET_RANGE in _codes(p)


def test_orphan_line_code():
    p = Patcher()
    line = p.add_line(p.add_textbox("cycle~ 440"), p.add_textbox("gain~"))
    line.destination = ["ghost-id", 0]  # dangle the destination
    assert E_ORPHAN_LINE in _codes(p)


def test_dup_id_code():
    p = Patcher()
    a = p.add_textbox("cycle~ 440")
    b = p.add_textbox("saw~ 220")
    b.id = a.id  # force a duplicate id
    assert E_DUP_ID in _codes(p)


def test_overlap_code():
    p = Patcher()
    p.add_textbox("cycle~ 440", patching_rect=[100, 100, 66, 22])
    p.add_textbox("saw~ 220", patching_rect=[100, 100, 66, 22])
    assert W_OVERLAP in _codes(p)


def test_offcanvas_code():
    p = Patcher()
    p.add_textbox("cycle~ 440", patching_rect=[5000, 5000, 66, 22])
    assert W_OFFCANVAS in _codes(p)


def test_unknown_object_code():
    p = Patcher()
    p.add_textbox("totally_made_up_object~")
    assert W_UNKNOWN_OBJECT in _codes(p)


# --- clean patches are clean -------------------------------------------------
def test_clean_signal_chain_has_no_errors():
    p = Patcher(layout="grid")
    freq = p.add_floatbox()
    osc = p.add_textbox("cycle~ 440")
    gain = p.add_textbox("gain~")
    dac = p.add_textbox("ezdac~")
    p.add_line(freq, osc)
    p.add_line(osc, gain)
    p.add_line(gain, dac)
    p.optimize_layout()
    errors = [f for f in p.lint() if f.severity == "error"]
    assert errors == []


def test_synth_voice_pattern_lints_clean():
    """The canonical voice used by the layout examples must be error-free:
    a number box sets frequency, metro triggers the envelope, and the envelope
    modulates amplitude through a *~ VCA."""
    p = Patcher(layout="grid")
    freq = p.add_floatbox()
    metro = p.add_textbox("metro 500")
    osc = p.add_textbox("cycle~ 440")
    env = p.add_textbox("adsr~ 10 100 0.7 500")
    vca = p.add_textbox("*~")
    filt = p.add_textbox("lores~ 1000")
    dac = p.add_textbox("ezdac~")
    p.add_line(freq, osc)  # float -> frequency
    p.add_line(metro, env)  # bang -> envelope trigger
    p.add_line(osc, vca)  # signal -> VCA
    p.add_line(env, vca, inlet=1)  # envelope -> VCA amplitude
    p.add_line(vca, filt)
    p.add_line(filt, dac)
    p.optimize_layout()
    assert [f for f in p.lint() if f.severity == "error"] == []


def test_lint_module_function_matches_method():
    p = Patcher()
    p.add_textbox("cycle~ 440")
    assert [str(f) for f in lint(p)] == [str(f) for f in p.lint()]


# --- subpatchers -------------------------------------------------------------
def _subpatcher_with_ports(p, n_inlets, n_outlets):
    sp = p.add_subpatcher("p mysub")
    for _ in range(n_inlets):
        sp._patcher.add_textbox("inlet")
    for _ in range(n_outlets):
        sp._patcher.add_textbox("outlet")
    return sp


def test_subpatcher_inlet_count_is_content_derived():
    p = Patcher()
    sp = _subpatcher_with_ports(p, n_inlets=2, n_outlets=1)
    src = p.add_textbox("cycle~ 440")
    p.add_line(src, sp, inlet=1)  # in range: subpatcher has 2 inlets
    assert not [f for f in p.lint() if f.severity == "error"]


def test_subpatcher_inlet_out_of_range_is_flagged():
    p = Patcher()
    sp = _subpatcher_with_ports(p, n_inlets=2, n_outlets=1)
    src = p.add_textbox("cycle~ 440")
    p.add_line(src, sp, inlet=5)  # subpatcher only has 2 inlets
    assert E_INLET_RANGE in {f.code for f in p.lint()}


def test_lint_recurses_into_subpatchers():
    p = Patcher()
    sp = p.add_subpatcher("p mysub")
    sub = sp._patcher
    sub.add_line(sub.add_textbox("metro 500"), sub.add_textbox("cycle~ 440"))
    nested = [f for f in p.lint() if f.code == E_BAD_CONNECTION]
    assert nested, "nested bad connection should be reported"
    # the finding is path-qualified with the subpatcher box id
    assert nested[0].line is not None and "/" in nested[0].line[0]


# --- save-time behavior ------------------------------------------------------
def test_strict_save_raises_on_error(tmp_path):
    p = Patcher(tmp_path / "bad.maxpat", strict=True)
    p.add_line(p.add_textbox("metro 500"), p.add_textbox("cycle~ 440"))
    with pytest.raises(InvalidPatchError):
        p.save()


def test_nonstrict_save_logs_but_succeeds(tmp_path, caplog):
    path = tmp_path / "bad.maxpat"
    p = Patcher(path)  # strict defaults False
    p.add_line(p.add_textbox("metro 500"), p.add_textbox("cycle~ 440"))
    with caplog.at_level(logging.WARNING):
        p.save()
    assert path.exists()  # save still succeeds
    assert any("E-BAD-CONNECTION" in r.message for r in caplog.records)


def test_strict_clean_save_succeeds(tmp_path):
    path = tmp_path / "ok.maxpat"
    p = Patcher(path, strict=True)
    p.add_line(p.add_floatbox(), p.add_textbox("cycle~ 440"))
    p.save()
    assert path.exists()


# --- bpatcher ----------------------------------------------------------------
def test_file_bpatcher_uses_declared_port_counts():
    p = Patcher()
    bp = p.add_bpatcher("child", numinlets=2, numoutlets=1)
    p.add_line(p.add_textbox("cycle~ 440"), bp, inlet=1)
    p.add_line(bp, p.add_textbox("print"))
    assert not [f for f in p.lint() if f.severity == "error"]


def test_file_bpatcher_out_of_declared_range_is_flagged():
    p = Patcher()
    bp = p.add_bpatcher("child", numinlets=2, numoutlets=1)
    p.add_line(p.add_textbox("cycle~ 440"), bp, inlet=2)
    assert E_INLET_RANGE in _codes(p)


def test_file_bpatcher_validates_against_declared_counts():
    p = Patcher(validate_connections=True)
    bp = p.add_bpatcher("child", numinlets=2, numoutlets=1)
    p.add_line(p.add_textbox("cycle~ 440"), bp, inlet=1)
    with pytest.raises(InvalidConnectionError):
        p.add_line(p.add_textbox("cycle~ 440"), bp, inlet=2)


# --- inlet/outlet order --------------------------------------------------------
def _ports(p, kind, xs):
    return [p.add_textbox(kind, patching_rect=Rect(x, 20.0, 30.0, 30.0)) for x in xs]


@pytest.mark.parametrize("kind", ["inlet", "outlet"])
def test_port_order_left_to_right_is_clean(kind):
    p = Patcher()
    _ports(p, kind, [20.0, 100.0])
    assert W_PORT_ORDER not in _codes(p)


@pytest.mark.parametrize("kind", ["inlet", "outlet"])
@pytest.mark.parametrize("xs", [[100.0, 20.0], [50.0, 50.0]])
def test_port_order_swapped_or_tied_is_flagged(kind, xs):
    p = Patcher()
    _ports(p, kind, xs)
    assert W_PORT_ORDER in _codes(p)


def test_port_order_is_checked_in_subpatchers():
    p = Patcher()
    sp = p.add_subpatcher("p mysub")
    _ports(sp._patcher, "inlet", [100.0, 20.0])
    assert W_PORT_ORDER in _codes(p)


@pytest.mark.parametrize("layout", ["grid", "flow", "matrix"])
def test_layout_preserves_port_numbering(layout):
    """Ports keep their pre-layout left-to-right order, which is what Max uses."""
    p = Patcher(layout=layout)
    ins = [p.add_textbox("inlet") for _ in range(3)]
    outs = [p.add_textbox("outlet") for _ in range(2)]
    mix = p.add_textbox("+ 0")
    # cords that pull the inlets into a different order in a graph layout
    for i, inlet in enumerate(reversed(ins)):
        p.add_line(inlet, mix, inlet=min(i, 1))
    for o in outs:
        p.add_line(mix, o)
    # port numbers as a Max user might have dragged them
    in_order, out_order = [ins[1], ins[0], ins[2]], [outs[1], outs[0]]
    for box, x in zip(in_order, [100.0, 200.0, 300.0]):
        box.patching_rect = Rect(x, 20.0, 30.0, 30.0)
    for box, x in zip(out_order, [100.0, 200.0]):
        box.patching_rect = Rect(x, 400.0, 30.0, 30.0)
    p.optimize_layout()
    for ports in (in_order, out_order):
        xs = [b.patching_rect[0] for b in ports]
        assert xs == sorted(xs) and len(set(xs)) == len(xs)


@pytest.mark.parametrize("kind", ["inlet", "outlet"])
def test_added_ports_are_numbered_in_creation_order(kind):
    # enough boxes that the default grid wraps rows between the ports
    p = Patcher()
    ports = []
    for _ in range(4):
        ports.append(p.add_textbox(kind))
        for _ in range(6):
            p.add_textbox("+ 0")
    xs = [b.patching_rect[0] for b in ports]
    assert xs == sorted(xs) and len(set(xs)) == len(xs)
    assert W_PORT_ORDER not in _codes(p)


def test_explicit_port_rect_is_kept():
    p = Patcher()
    p.add_textbox("inlet", patching_rect=Rect(300.0, 20.0, 30.0, 30.0))
    late = p.add_textbox("inlet", patching_rect=Rect(20.0, 20.0, 30.0, 30.0))
    assert late.patching_rect[0] == 20.0


# --- port counts from Max and other namespaces -------------------------------
def test_loaded_box_counts_widen_maxref(tmp_path):
    """A loaded box carries the counts Max wrote; maxref undercounts many."""
    src = Patcher()
    js = src.add_textbox("cycle~ 440", numinlets=3)  # as if Max wrote 3
    src.add_line(src.add_textbox("sig~ 1"), js, inlet=2)
    path = tmp_path / "loaded.maxpat"
    src.save_as(path)
    p = Patcher.from_file(path)
    assert E_INLET_RANGE not in _codes(p)
    assert p._connection_error(p._lines[0].source[0], 0, js.id, 2) == ""


def test_generated_zero_outlet_object_declares_none():
    p = Patcher(validate_connections=True)
    dac = p.add_textbox("dac~")
    assert dac.numoutlets == 0
    with pytest.raises(InvalidConnectionError):
        p.add_line(dac, p.add_textbox("print"))


def test_rnbo_patcher_is_not_checked_against_max_objects():
    p = Patcher(validate_connections=True)
    rnbo = p.add_rnbo("rnbo~", numinlets=1, numoutlets=3)
    sub = rnbo.subpatcher
    # RNBO's unjoin 6 has 7 outlets; Max's maxref unjoin has fewer
    sub.add_line(sub.add_textbox("unjoin 6"), sub.add_textbox("print"), outlet=6)
    p.add_line(rnbo, p.add_textbox("print"), outlet=2)  # in/out objects, not inlets
    assert not [f for f in p.lint() if f.severity == "error"]
    inner = [f for f in p.lint() if (f.obj_id or "").startswith(f"{rnbo.id}/")]
    assert not inner


def test_lint_patch_without_rect(tmp_path):
    """A loaded patch need not carry "rect"; lint and save must not crash."""
    p = Patcher.from_dict(
        {
            "boxes": [
                {
                    "box": {
                        "id": "obj-1",
                        "maxclass": "newobj",
                        "text": "print",
                        "numinlets": 1,
                        "numoutlets": 0,
                        "patching_rect": [-500.0, 10.0, 40.0, 22.0],
                    }
                }
            ],
            "lines": [],
        }
    )
    assert not hasattr(p, "rect")
    assert not [f for f in lint(p) if f.code == "W-OFFCANVAS"]
    p.save_as(tmp_path / "norect.maxpat")  # save lints too


def test_duplicate_patchline_warns():
    from py2max.lint import W_DUP_LINE

    p = Patcher(validate_connections=True)
    a = p.add_textbox("cycle~ 440")
    b = p.add_textbox("*~ 0.5")
    p.add_line(a, b)
    p.add_line(a, b)
    p.add_line(a, b, inlet=1)  # other inlet: not a duplicate
    dups = [f for f in lint(p) if f.code == W_DUP_LINE]
    assert len(dups) == 1
    assert dups[0].severity == "warning"
