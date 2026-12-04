from pathlib import Path

import pytest
from py2max import Patcher

DATA_DIR = Path(__file__).parent / "data"

try:
    import numpy as np

    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

try:
    from scipy import signal

    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False


def test_table():
    p = Patcher("outputs/test_table.maxpat")
    table = p.add_table("bob", array=list(range(128)))
    p.save()

    assert len(p._boxes) == 1
    assert table.maxclass == "newobj"
    assert table.text == "table bob @embed 1"

    d = table.to_dict()["box"]
    assert d["embed"] == 1
    assert d["saved_object_attributes"]["name"] == "bob"
    assert d["saved_object_attributes"]["size"] == 128
    assert d["table_data"] == [0, *range(128)]  # Max: start index, then values


def test_table_tilde():
    p = Patcher("outputs/test_table_tilde.maxpat")
    table = p.add_table_tilde("bob", array=list(range(128)))
    p.save()

    assert len(p._boxes) == 1
    assert table.maxclass == "newobj"
    assert table.text == "table~ bob @embed 1"

    d = table.to_dict()["box"]
    assert d["embed"] == 1
    assert d["saved_object_attributes"]["name"] == "bob"
    assert d["saved_object_attributes"]["size"] == 128
    assert d["table_data"] == [0, *range(128)]  # Max: start index, then values


@pytest.mark.skipif(not HAS_NUMPY, reason="needs numpy to be installed")
def test_table_wavetable1():
    length = 128
    t = np.linspace(0, 1, length, endpoint=False)
    # arr = signal.square(np.pi * 2 * t)
    arr = np.sin(t * 3) * length
    p = Patcher.from_file(DATA_DIR / "tabular.maxpat")

    table_index, table = p.find_box_with_index("table~")
    table.table_data = [0, *arr]
    p._boxes[table_index] = table

    itable_index, itable = p.find_box_with_index("itable")
    itable.table_data = [0, *arr]
    p._boxes[itable_index] = itable

    p.save_as("outputs/test_table_wavetable1.maxpat")

    assert "table~" in table.text
    assert table.to_dict()["box"]["table_data"] == [0, *arr]
    assert itable.maxclass == "itable"
    assert itable.to_dict()["box"]["table_data"] == [0, *arr]


@pytest.mark.skipif(
    not (HAS_NUMPY and HAS_SCIPY), reason="needs numpy and scipy to be installed"
)
def test_table_wavetable2():
    length = 128
    t = np.linspace(0, 1, length, endpoint=False)
    arr = signal.square(np.pi * 2 * t) * length
    # arr = np.sin(t * 5) * length
    p = Patcher.from_file(DATA_DIR / "tabular.maxpat")

    table = p.find_box("table~")
    table.table_data = [0, *arr]
    # p._objects[table.id] = table

    itable = p.find_box("itable")
    itable.table_data = [0, *arr]
    # p._objects[itable.id] = itable

    p.save_as("outputs/test_table_wavetable2.maxpat")

    assert "table~" in table.text
    assert table.to_dict()["box"]["table_data"] == [0, *arr]
    assert itable.maxclass == "itable"
    assert itable.to_dict()["box"]["table_data"] == [0, *arr]


def test_table_data_matches_max_saved_layout():
    """Max saves size + 1 entries: start index 0, then the values.

    Without the 0, Max read the first value as the index, so
    add_table(array=[60, 62, ...]) loaded as an all-zero table.
    """
    import json

    saved = json.loads((DATA_DIR / "tabular.maxpat").read_text())
    for b in saved["patcher"]["boxes"]:
        box = b["box"]
        if "table_data" in box:
            size = box.get("saved_object_attributes", {}).get("size", box.get("size"))
            assert len(box["table_data"]) == size + 1 and box["table_data"][0] == 0

    p = Patcher()
    notes = [60, 62, 64, 67, 69]
    for box in (
        p.add_table("t", array=notes),
        p.add_table_tilde("tt", array=notes),
        p.add_itable("it", array=notes),
    ):
        d = box.to_dict()["box"]
        size = d.get("saved_object_attributes", {}).get("size", d.get("size"))
        assert size == len(notes)
        assert d["table_data"] == [0, *notes]
