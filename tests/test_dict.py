import pytest

from py2max import Patcher


def test_dict():
    p = Patcher("outputs/test_dict.maxpat")
    mdict = p.add_dict("bob", dictionary=dict(a=1, b=list(range(20)), c=3))
    p.save()

    assert len(p._boxes) == 1
    assert mdict.maxclass == "newobj"
    assert mdict.text == "dict bob @embed 1"

    d = mdict.to_dict()["box"]
    assert d["saved_object_attributes"]["embed"] == 1
    assert d["data"] == {"a": 1, "b": list(range(20)), "c": 3}


# --- caller keywords win over defaults (M3) ---------------------------------


def test_add_dict_accepts_data_keyword():
    p = Patcher()
    box = p.add_dict("d", data={"a": 1})
    assert box.to_dict()["box"]["data"] == {"a": 1}


def test_add_dict_rejects_both_contents_keywords():
    with pytest.raises(TypeError, match="dictionary= or data="):
        Patcher().add_dict("d", dictionary={"a": 1}, data={"b": 2})


def test_saved_object_attributes_merge_with_defaults():
    p = Patcher()
    coll = p.add_coll("c", saved_object_attributes={"precision": 3})
    table = p.add_table("t", array=[1, 2], saved_object_attributes={"range": 10})
    d = p.add_dict("d", saved_object_attributes={"embed": 0})
    assert coll.to_dict()["box"]["saved_object_attributes"] == {
        "embed": 1,
        "precision": 3,
    }
    attrs = table.to_dict()["box"]["saved_object_attributes"]
    assert attrs["range"] == 10 and attrs["size"] == 2
    assert d.to_dict()["box"]["saved_object_attributes"]["embed"] == 0


def test_itable_keeps_caller_size():
    p = Patcher()
    box = p.add_itable("t", array=[1, 2, 3], size=16)
    assert box.to_dict()["box"]["size"] == 16
