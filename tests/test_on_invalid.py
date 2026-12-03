"""Connection-validation policy: Patcher(on_invalid=...)."""

import logging

import pytest

from py2max import InvalidConnectionError, Patcher


def _bad_link(p):
    """metro -> cycle~ inlet 0: a bang into a signal-only inlet."""
    return p.add_line(p.add_textbox("metro 500"), p.add_textbox("cycle~ 440"))


def test_default_warns_and_adds_the_cord(caplog):
    p = Patcher()
    with caplog.at_level(logging.WARNING):
        _bad_link(p)
    assert len(p._lines) == 1
    assert "Invalid connection from metro[0] to cycle~[0]" in caplog.text


def test_valid_connection_logs_nothing(caplog):
    p = Patcher()
    with caplog.at_level(logging.WARNING):
        p.add_line(p.add_textbox("cycle~ 440"), p.add_textbox("ezdac~"))
    assert "Invalid connection" not in caplog.text


@pytest.mark.parametrize(
    "kwargs", [{"on_invalid": "raise"}, {"validate_connections": True}]
)
def test_raise_policy(kwargs):
    p = Patcher(**kwargs)
    with pytest.raises(InvalidConnectionError, match="metro"):
        _bad_link(p)
    assert p._lines == []


@pytest.mark.parametrize(
    "kwargs", [{"on_invalid": "ignore"}, {"validate_connections": False}]
)
def test_ignore_policy(kwargs, caplog):
    p = Patcher(**kwargs)
    with caplog.at_level(logging.WARNING):
        _bad_link(p)
    assert len(p._lines) == 1
    assert "Invalid connection" not in caplog.text


def test_missing_object_warns_by_default(caplog):
    p = Patcher()
    box = p.add_textbox("cycle~ 440")
    with caplog.at_level(logging.WARNING):
        p.add_patchline(box.id, 0, "obj-404", 0)
    assert "Destination object not found: obj-404" in caplog.text


def test_unknown_policy_is_rejected():
    with pytest.raises(ValueError, match="on_invalid"):
        Patcher(on_invalid="explode")


def test_conflicting_spellings_are_rejected():
    with pytest.raises(ValueError, match="conflicts"):
        Patcher(validate_connections=True, on_invalid="warn")


def test_agreeing_spellings_are_accepted():
    assert Patcher(validate_connections=True, on_invalid="raise")._on_invalid == "raise"


@pytest.mark.parametrize("policy", ["warn", "raise", "ignore"])
def test_subpatcher_inherits_policy(policy):
    sp = Patcher(on_invalid=policy).add_subpatcher("p sub")
    assert sp._patcher._on_invalid == policy


def test_subpatcher_inherits_validate_attrs():
    sp = Patcher(validate_attrs=False).add_subpatcher("p sub")
    assert sp._patcher._validate_attrs is False


def test_encapsulate_does_not_reraise_existing_faults():
    p = Patcher(on_invalid="ignore")
    metro, osc = p.add_textbox("metro 500"), p.add_textbox("cycle~ 440")
    p.add_line(metro, osc)
    p._on_invalid, p._validate_connections = "raise", True
    p.encapsulate([osc], text="p osc")  # must not raise on the old metro cord
    assert p._on_invalid == "raise"


def test_supplied_subpatcher_inherits_unset_settings():
    """A patcher built without parent= inherits once attached, like parent=self."""
    p = Patcher(on_invalid="raise", validate_attrs=False, auto_layout=True)
    child = Patcher()
    grandchild = child.add_subpatcher("p inner")._patcher  # built before attach
    p.add_subpatcher("p sub", patcher=child)
    for sub in (child, grandchild):
        assert sub._on_invalid == "raise"
        assert sub._validate_connections is True
        assert sub._validate_attrs is False
        assert sub._auto_layout is True


def test_supplied_subpatcher_keeps_explicit_settings():
    p = Patcher(on_invalid="raise", validate_attrs=False, auto_layout=True)
    child = Patcher(on_invalid="ignore", validate_attrs=True, auto_layout=False)
    p.add_subpatcher("p sub", patcher=child)
    assert child._on_invalid == "ignore"
    assert child._validate_connections is False
    assert child._validate_attrs is True
    assert child._auto_layout is False


def test_supplied_subpatcher_raises_on_invalid_cord():
    from py2max import InvalidConnectionError

    p = Patcher(on_invalid="raise")
    child = Patcher()
    p.add_subpatcher("p sub", patcher=child)
    osc, gain = child.add_textbox("cycle~ 440"), child.add_textbox("gain~")
    with pytest.raises(InvalidConnectionError):
        child.add_line(osc, gain, outlet=5)


def test_encapsulate_keeps_inherited_policy_unset():
    p = Patcher(on_invalid="raise")
    sp = p.add_subpatcher("p outer")._patcher
    a, b = sp.add_textbox("sig~ 1"), sp.add_textbox("gain~")
    sp.add_line(a, b)
    sp.encapsulate([b], text="p g")
    p._on_invalid = "ignore"
    assert sp._validate_connections is False  # still follows the parent
