"""Load/save fidelity: failed saves, subpatcher wrapping, loaded port types."""

import json

import pytest

from py2max import Patcher, PatcherIOError


def test_failed_save_keeps_previous_file(tmp_path):
    """A save that raises mid-serialization must not truncate the old file."""
    path = tmp_path / "p.maxpat"
    p = Patcher(path, validate_connections=True)
    p.add_textbox("cycle~ 440")
    p.save()
    before = path.read_bytes()

    with pytest.warns(UserWarning, match="Unknown attribute"):
        p.add_textbox("gain~", foo={1, 2})  # a set is not JSON-serializable
    with pytest.raises(TypeError):
        p.save()
    assert path.read_bytes() == before


def test_supplied_subpatcher_is_not_double_wrapped():
    p = Patcher(validate_connections=True)
    sp = p.add_subpatcher("p foo", patcher=Patcher())
    nested = p.to_dict()["patcher"]["boxes"][0]["box"]["patcher"]
    assert "boxes" in nested and "patcher" not in nested
    assert sp.subpatcher._parent is p


def _subpatch_dict(outlettype):
    return {
        "boxes": [
            {
                "box": {
                    "id": "obj-1",
                    "maxclass": "newobj",
                    "text": "p voice",
                    "numinlets": 0,
                    "numoutlets": len(outlettype),
                    "outlettype": outlettype,
                    "patching_rect": [10.0, 10.0, 50.0, 22.0],
                    "patcher": {
                        "boxes": [
                            {
                                "box": {
                                    "id": f"obj-{i + 2}",
                                    "maxclass": "outlet",
                                    "numinlets": 1,
                                    "numoutlets": 0,
                                    "patching_rect": [10.0 + 40 * i, 100.0, 30.0, 30.0],
                                }
                            }
                            for i in range(2)
                        ],
                        "lines": [],
                    },
                }
            }
        ],
        "lines": [],
    }


def test_loaded_subpatcher_keeps_outlettype():
    p = Patcher.from_dict(_subpatch_dict(["signal", "int"]))
    box = json.loads(p.to_json())["patcher"]["boxes"][0]["box"]
    assert box["outlettype"] == ["signal", "int"]


def test_subpatcher_outlettype_resized_to_outlet_count():
    p = Patcher.from_dict(_subpatch_dict(["signal"]))
    box = json.loads(p.to_json())["patcher"]["boxes"][0]["box"]
    assert box["numoutlets"] == 2
    assert box["outlettype"] == ["signal", ""]


def test_from_file_accepts_raw_control_characters(tmp_path):
    """Max writes literal tabs/newlines inside strings; strict JSON rejects them."""
    path = tmp_path / "ctl.maxpat"
    text = json.dumps({"patcher": {"boxes": [], "lines": [], "description": "@@"}})
    path.write_text(text.replace("@@", "a\tb\nc"), encoding="utf8")
    p = Patcher.from_file(path)
    assert p.description == "a\tb\nc"


@pytest.mark.parametrize(
    "content", [b"not json", b"\xff\xfe", b"[1, 2]", b'{"boxes": []}']
)
def test_from_file_bad_content_raises_patcher_io_error(tmp_path, content):
    path = tmp_path / "bad.maxpat"
    path.write_bytes(content)
    with pytest.raises(PatcherIOError):
        Patcher.from_file(path)


# --- explicit falsy values and port-type lengths ---


def test_zero_param_initial_is_kept():
    p = Patcher(validate_connections=True)
    i = p.add_intparam("n", initial=0).to_dict()["box"]
    f = p.add_floatparam("x", initial=0.0).to_dict()["box"]
    assert i["saved_attribute_attributes"]["valueof"]["parameter_initial"] == [0]
    assert f["saved_attribute_attributes"]["valueof"]["parameter_initial"] == [0.0]


def test_umenu_explicit_zero_kept():
    box = Patcher().add_umenu(autopopulate=0, depth=0).to_dict()["box"]
    assert box["autopopulate"] == 0
    assert box["depth"] == 0


def test_codebox_explicit_zero_outlets():
    box = Patcher().add_codebox("out1 = in1;", numoutlets=0).to_dict()["box"]
    assert box["numoutlets"] == 0
    assert box["outlettype"] == []


def test_bpatcher_outlettype_matches_outlets():
    box = Patcher().add_bpatcher("x.maxpat").to_dict()["box"]
    assert len(box["outlettype"]) == box["numoutlets"]


def test_encapsulate_without_outgoing_cords_has_no_outlettype_entries():
    p = Patcher(validate_connections=True)
    osc, gain = p.add_textbox("cycle~ 440"), p.add_textbox("gain~")
    p.add_line(osc, gain)
    sub = p.encapsulate([osc, gain], text="p chain")
    box = sub.to_dict()["box"]
    assert box["numoutlets"] == 0
    assert box["outlettype"] == []


def test_itable_without_name():
    box = Patcher().add_itable().to_dict()["box"]
    assert box["text"] == "itable"


def test_empty_textbox_raises_invalid_object_error():
    from py2max import InvalidObjectError

    with pytest.raises(InvalidObjectError):
        Patcher().add_textbox("   ")
