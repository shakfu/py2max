"""Which boxes a layout moves, and associated comments."""

import pytest

from py2max import Patcher
from py2max.core.common import Rect


def rect(box):
    return tuple(box.patching_rect)


# --- provenance (L1, L2) ----------------------------------------------------


def test_explicit_rect_on_next_grid_slot_stays_put():
    """L1: an explicit rect equal to the next slot was taken as layout-placed."""
    p = Patcher(validate_connections=True)
    out = p.add_textbox("print")
    osc = p.add_textbox("cycle~ 440", patching_rect=Rect(48, 120, 80, 22))
    p.add_line(osc, out)
    p.optimize_layout()
    assert rect(osc) == (48, 120, 80, 22)


def test_explicit_rect_takes_no_grid_slot():
    p = Patcher(validate_connections=True)
    a = p.add_textbox("cycle~ 440")
    p.add_textbox("gain~", patching_rect=Rect(400, 400, 50, 22))
    b = p.add_textbox("print")
    assert b.patching_rect.y - a.patching_rect.y == 72  # the next cell


def test_replace_keeps_explicit_box_explicit():
    p = Patcher(validate_connections=True)
    osc = p.add_textbox("cycle~ 440")
    g = p.add_textbox("gain~", patching_rect=Rect(400, 400, 50, 22))
    p.add_line(osc, g)
    new = p.replace(g, "*~ 0.5")
    p.optimize_layout()
    assert new.patching_rect[:2] == (400, 400)


def test_replace_layout_box_gives_same_layout():
    """L2: a replacement took a fresh slot, shifting the next relayout."""

    def build(replace):
        p = Patcher(validate_connections=True)
        g = p.add_textbox("gain~")
        osc = p.add_textbox("cycle~ 440")
        p.add_line(osc, g)
        if replace:
            osc = p.replace(osc, "saw~ 220")
        p.optimize_layout()
        return g.patching_rect[:2], osc.patching_rect[:2]

    assert build(True) == build(False)


def test_replace_with_box_of_same_id():
    from py2max import Box

    p = Patcher(validate_connections=True)
    osc = p.add_textbox("cycle~ 440")
    out = p.add_textbox("print")
    p.add_line(osc, out)
    new = Box(id=osc.id, maxclass="newobj", text="saw~ 220", numinlets=2, numoutlets=1)
    p.replace(osc, new)
    assert p.find_by_id(osc.id) is new
    assert p._node_ids.count(osc.id) == 1
    assert len(p._boxes) == 2


def test_remove_box_prunes_slot():
    p = Patcher(validate_connections=True)
    a = p.add_textbox("cycle~ 440")
    p.remove_box(a)
    assert a.id not in p._auto_slots


# --- overlap pass ------------------------------------------------------------


def test_grid_pushes_overlapping_loaded_boxes_apart():
    """Loaded boxes are explicit, but the overlap pass still separates them."""
    src = Patcher(validate_connections=True)
    src.add_textbox("cycle~ 440", patching_rect=Rect(100, 100, 80, 22))
    src.add_textbox("gain~", patching_rect=Rect(110, 105, 50, 22))
    p = Patcher.from_dict(src.to_dict()["patcher"])
    p.optimize_layout()
    a, b = (box.patching_rect for box in p._boxes)
    assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y


def test_flow_moves_explicit_by_default():
    p = Patcher(validate_connections=True, layout="flow")
    osc = p.add_textbox("cycle~ 440", patching_rect=Rect(500, 300, 80, 22))
    g = p.add_textbox("gain~")
    p.add_line(osc, g)
    p.optimize_layout()
    assert rect(osc) != (500, 300, 80, 22)


# --- columnar order and stale caches (L5, L7) -------------------------------


def test_columnar_stacks_chain_top_down():
    """L5: the column was ordered post-order, so every cord pointed up."""
    p = Patcher(validate_connections=True, layout="columnar")
    a = p.add_textbox("lores~ 1000")
    b = p.add_textbox("svf~ 1000 0.5")
    c = p.add_textbox("gain~")
    p.add_line(a, b)
    p.add_line(b, c)
    p.optimize_layout()
    assert a.patching_rect.y < b.patching_rect.y < c.patching_rect.y


def test_columnar_forgets_removed_boxes():
    """L7: removed ids kept their row slots."""

    def ys(n_removed):
        p = Patcher(validate_connections=True, layout="columnar")
        gains = [p.add_textbox("gain~") for _ in range(4)]
        p.optimize_layout()
        for g in gains[:n_removed]:
            p.remove_box(g)
        p.optimize_layout()
        return sorted(g.patching_rect.y for g in gains[n_removed:])

    fresh = Patcher(validate_connections=True, layout="columnar")
    two = [fresh.add_textbox("gain~") for _ in range(2)]
    fresh.optimize_layout()
    assert ys(2) == sorted(g.patching_rect.y for g in two)


def test_matrix_chain_info_drops_removed_boxes():
    p = Patcher(validate_connections=True, layout="matrix")
    osc = p.add_textbox("cycle~ 440")
    g = p.add_textbox("gain~")
    p.add_line(osc, g)
    p.optimize_layout()
    p.remove_box(g)
    p.optimize_layout()
    assert g.id not in p._layout_mgr.get_signal_chain_info()["chain_assignments"]


# --- associated comments (L6) -----------------------------------------------


def test_comment_sized_by_text_and_on_canvas():
    p = Patcher(validate_connections=True)
    scope = p.add_textbox("scope~", comment="scope")
    p.optimize_layout()
    note = next(b for b in p._boxes if b.maxclass == "comment")
    assert note.patching_rect.h == p._layout_mgr.box_height
    assert note.patching_rect.y >= 0
    assert note.patching_rect.y + note.patching_rect.h <= scope.patching_rect.y


def test_below_comment_clears_tall_box():
    p = Patcher(validate_connections=True)
    cb = p.add_codebox("out1 = in1 * 2;", comment="double", comment_pos="below")
    p.optimize_layout()
    note = next(b for b in p._boxes if b.maxclass == "comment")
    assert note.patching_rect.y >= cb.patching_rect.y + cb.patching_rect.h


@pytest.mark.parametrize("layout", ["topdown", "flow", "matrix"])
def test_relayout_is_idempotent_with_comments(layout):
    p = Patcher(validate_connections=True, layout=layout)
    osc = p.add_textbox("cycle~ 440", comment="osc")
    g = p.add_textbox("gain~", comment="level", comment_pos="right")
    p.add_line(osc, g)
    p.optimize_layout()
    first = [rect(b) for b in p._boxes]
    p.optimize_layout()
    assert [rect(b) for b in p._boxes] == first


def test_comment_follows_its_box():
    p = Patcher(validate_connections=True, layout="flow")
    osc = p.add_textbox("cycle~ 440", comment="osc")
    g = p.add_textbox("gain~")
    p.add_line(osc, g)
    p.optimize_layout()
    note = next(b for b in p._boxes if b.maxclass == "comment")
    assert note.patching_rect.x == osc.patching_rect.x
    assert note.patching_rect.y < osc.patching_rect.y


def test_non_str_comment_raises():
    p = Patcher()
    with pytest.raises(TypeError, match="comment must be a str"):
        p.add_floatbox(0.5)


# --- pinned=True -------------------------------------------------------------

ALL_LAYOUTS = [
    dict(layout="topdown"),
    dict(layout="grid", cluster_connected=True),
    dict(layout="flow"),
    dict(layout="flow", flow_direction="vertical"),
    dict(layout="matrix"),
    dict(layout="columnar"),
]


@pytest.mark.parametrize("kwds", ALL_LAYOUTS)
def test_pinned_box_never_moves(kwds):
    p = Patcher(validate_connections=True, **kwds)
    osc = p.add_textbox("cycle~ 440")
    g = p.add_textbox("gain~", patching_rect=Rect(300, 200, 50, 22), pinned=True)
    out = p.add_textbox("ezdac~")
    p.add_line(osc, g)
    p.add_line(g, out)
    p.optimize_layout()
    assert rect(g) == (300, 200, 50, 22)


@pytest.mark.parametrize("kwds", ALL_LAYOUTS)
def test_boxes_are_moved_off_a_pinned_box(kwds):
    p = Patcher(validate_connections=True, **kwds)
    panel = p.add_textbox("panel", patching_rect=Rect(0, 0, 900, 600), pinned=True)
    osc = p.add_textbox("cycle~ 440")
    g = p.add_textbox("gain~")
    p.add_line(osc, g)
    p.optimize_layout()
    assert rect(panel) == (0, 0, 900, 600)
    for b in (osc, g):
        r = b.patching_rect
        assert r.x >= 900 or r.y >= 600  # clear of the panel


def test_pinned_overlapping_box_stays_and_the_other_moves():
    """The overlap pass moves the unpinned box, whichever comes first."""
    p = Patcher(validate_connections=True)
    a = p.add_textbox("cycle~ 440", patching_rect=Rect(100, 100, 80, 22))
    b = p.add_textbox("gain~", patching_rect=Rect(110, 90, 50, 22), pinned=True)
    p.optimize_layout()
    assert rect(b) == (110, 90, 50, 22)
    assert rect(a) != (100, 100, 80, 22)


def test_pinned_layout_placed_box_keeps_its_place():
    """Pinning also holds a box the layout placed when it was added."""
    p = Patcher(validate_connections=True)
    g = p.add_textbox("gain~", pinned=True)
    osc = p.add_textbox("cycle~ 440")
    p.add_line(osc, g)
    where = rect(g)
    p.optimize_layout()
    assert rect(g) == where


def test_pin_a_loaded_box():
    src = Patcher(validate_connections=True, layout="flow")
    osc = src.add_textbox("cycle~ 440", patching_rect=Rect(400, 300, 80, 22))
    g = src.add_textbox("gain~")
    src.add_line(osc, g)
    p = Patcher.from_dict(src.to_dict()["patcher"])
    p._layout_mgr = p.set_layout_mgr("flow")
    p.find_by_id(osc.id).pinned = True
    p.optimize_layout()
    assert rect(p.find_by_id(osc.id)) == (400, 300, 80, 22)


def test_pinned_is_not_saved():
    p = Patcher(validate_connections=True)
    box = p.add_textbox("cycle~ 440", pinned=True)
    assert box.pinned is True
    assert "pinned" not in box.to_dict()["box"]
    assert '"pinned"' not in p.to_json()


def test_pinned_box_in_subset_layout_stays():
    p = Patcher(validate_connections=True)
    osc = p.add_textbox("cycle~ 440")
    g = p.add_textbox("gain~", patching_rect=Rect(300, 200, 50, 22), pinned=True)
    p.add_line(osc, g)
    p.optimize_layout_subset([osc, g])
    assert rect(g) == (300, 200, 50, 22)


def test_pinned_comment_is_not_moved_to_its_owner():
    p = Patcher(validate_connections=True)
    osc = p.add_textbox("cycle~ 440", comment="osc")
    p.optimize_layout()
    note = next(b for b in p._boxes if b.maxclass == "comment")
    note.patching_rect = Rect(500, 500, 40, 22)
    note.pinned = True
    p.optimize_layout()
    assert rect(note) == (500, 500, 40, 22)
    assert osc.pinned is False


# --- cluster order (L9) ------------------------------------------------------


def test_cluster_layout_does_not_depend_on_hash_seed():
    """L9: equal-sized subclusters were ordered by set iteration."""
    import subprocess
    import sys

    code = (
        "import logging; logging.disable(logging.WARNING)\n"
        "from py2max import Patcher\n"
        "p = Patcher(layout='grid', cluster_connected=True)\n"
        "prev = None\n"
        "for i in range(3):\n"
        "    m = p.add_message(str(i)); n = p.add_textbox(f'+ {i}')\n"
        "    t = p.add_textbox('toggle')\n"
        "    p.add_line(m, n); p.add_line(t, n)\n"
        "    if prev: p.add_line(prev, n)\n"
        "    prev = n\n"
        "p.optimize_layout()\n"
        "print([tuple(b.patching_rect) for b in p._boxes])\n"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            env={**__import__("os").environ, "PYTHONHASHSEED": str(seed)},
        ).stdout
        for seed in range(6)
    }
    assert len(outputs) == 1
