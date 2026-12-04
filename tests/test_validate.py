"""`py2max validate`: semantic lint rules and the script runner."""

import textwrap
from pathlib import Path

import pytest

from py2max import Patcher, cli
from py2max.check import E_SCRIPT, RULES, validate


def codes(p):
    return sorted(f.code for f in p.lint() if f.code != "W-OVERLAP")


def stereo_out(p, src):
    dac = p.add("ezdac~")
    p.link(src, dac)
    p.link(src, dac, inlet=1)
    return dac


# --- rules: each fires on the mistake and stays quiet on the fix -----------


@pytest.mark.parametrize("dac", ["ezdac~", "dac~", "dac~ 1 2"])
def test_dac_mono(dac):
    p = Patcher(validate_connections=True)
    osc = p.add("cycle~ 440")
    out = p.add(dac)
    p.link(osc, out)
    assert codes(p) == ["W-DAC-MONO"]
    p.link(osc, out, inlet=1)
    assert codes(p) == []


def test_dac_with_other_channel_counts_is_not_stereo():
    p = Patcher(validate_connections=True)
    osc = p.add("cycle~ 440")
    p.link(osc, p.add("dac~ 1"))
    assert codes(p) == []


def test_zero_gain():
    p = Patcher(validate_connections=True)
    gain = p.add("*~")
    p.link(p.add("cycle~ 440"), gain)
    stereo_out(p, gain)
    assert codes(p) == ["W-ZERO-GAIN"]
    gain.text = "*~ 0.5"
    assert codes(p) == []


def test_signal_unused():
    p = Patcher(validate_connections=True)
    osc = p.add("cycle~ 440")
    assert codes(p) == ["W-SIGNAL-UNUSED"]
    stereo_out(p, osc)
    assert codes(p) == []


def test_recorder_progress_outlet_may_be_unused():
    p = Patcher(validate_connections=True)
    rec = p.add("sfrecord~")
    p.link(p.add_message("open"), rec)
    stereo_out(p, p.add("cycle~ 440"))
    p.link(p.find_box("cycle~"), rec)
    assert codes(p) == []


@pytest.mark.parametrize("trigger", ["metro 100", "button", "t b b"])
def test_bang_ignored_by_adsr(trigger):
    p = Patcher(validate_connections=True)
    src = p.add(trigger)
    env = p.add("adsr~ 10 10 0.5 100")
    gain = p.add("*~")
    p.link(src, env)
    p.link(env, gain, inlet=1)
    p.link(p.add("cycle~ 440"), gain)
    stereo_out(p, gain)
    assert codes(p) == ["W-BANG-IGNORED"]


def test_number_into_adsr_is_fine():
    p = Patcher(validate_connections=True)
    env = p.add("adsr~ 10 10 0.5 100")
    p.link(p.add_message("1"), env)
    stereo_out(p, env)
    assert codes(p) == []


def test_bang_repeats():
    """The generative example's bug: metro -> / 2 always sent 0."""
    p = Patcher(validate_connections=True)
    div = p.add("/ 2")
    p.link(p.add("metro 100"), div)
    assert codes(p) == ["W-BANG-REPEATS"]
    p.link(p.add("counter"), div)  # a number also arrives: fine
    assert codes(p) == []


def test_number_into_metro_on_off_inlet():
    p = Patcher(validate_connections=True)
    tempo = p.add_floatparam("tempo", initial=120.0)
    metro = p.add("metro 500")
    p.link(tempo, metro)
    assert codes(p) == ["W-METRO-INTERVAL"]

    q = Patcher(validate_connections=True)
    q.link(q.add_floatparam("tempo", initial=120.0), q.add("metro 500"), inlet=1)
    q.link(q.add("toggle"), q.find_box("metro"))  # a toggle is on/off: fine
    assert codes(q) == []


def test_adsr_without_gate():
    p = Patcher(validate_connections=True)
    env = p.add("adsr~ 10 10 0.5 100")
    stereo_out(p, env)
    assert codes(p) == ["W-ADSR-NO-GATE"]
    p.link(p.add_message("1"), env)
    assert codes(p) == []


def test_adsr_only_for_introspection_is_quiet():
    p = Patcher(validate_connections=True)
    p.add("adsr~")
    assert "W-ADSR-NO-GATE" not in codes(p)


@pytest.mark.parametrize(
    "text", ["biquad~", "biquad~ 0 0 0 1 0", "biquad~ 0. @smooth 1"]
)
def test_biquad_zero(text):
    p = Patcher(validate_connections=True)
    bq = p.add(text)
    p.link(p.add("noise~"), bq)
    stereo_out(p, bq)
    assert codes(p) == ["W-BIQUAD-ZERO"]


@pytest.mark.parametrize("text", ["biquad~ 1. 0. 0. 0. 0.", "biquad~ 0 0.5"])
def test_biquad_with_coefficients(text):
    p = Patcher(validate_connections=True)
    bq = p.add(text)
    p.link(p.add("noise~"), bq)
    stereo_out(p, bq)
    assert codes(p) == []


def test_biquad_coefficients_from_inlets_or_list():
    p = Patcher(validate_connections=True)
    bq = p.add("biquad~")
    p.link(p.add("noise~"), bq)
    p.link(p.add("sig~ 1"), bq, inlet=1)  # a0 as a signal
    stereo_out(p, bq)
    assert codes(p) == []

    q = Patcher(validate_connections=True)
    bq = q.add("biquad~")
    q.link(q.add("noise~"), bq)
    q.link(q.add_message("1. 0. 0. 0. 0."), bq)  # list sets all five
    stereo_out(q, bq)
    assert codes(q) == []


def test_every_code_has_a_description():
    import py2max.lint as lint_module

    defined = {
        v for k, v in vars(lint_module).items() if k[:2] in ("E_", "W_") and k.isupper()
    }
    assert defined <= set(RULES)
    assert E_SCRIPT in RULES


# --- the script runner -------------------------------------------------------


def script(tmp_path: Path, body: str, name="patch_script.py") -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(body))
    return path


MONO = """\
    from py2max import Patcher

    p = Patcher("out.maxpat")
    osc = p.add_textbox("cycle~ 440")
    dac = p.add_textbox("ezdac~")
    p.add_line(osc, dac)
    p.save()
    """


def test_script_findings_point_at_the_creating_line(tmp_path):
    reports = validate([script(tmp_path, MONO)])
    assert [(r.line, r.finding.code) for r in reports] == [(5, "W-DAC-MONO")]


def test_script_does_not_write_patches(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = script(tmp_path, MONO)
    validate([path])
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name]


def test_noqa_suppresses(tmp_path):
    body = MONO.replace('"ezdac~")', '"ezdac~")  # py2max: noqa: W-DAC-MONO')
    assert validate([script(tmp_path, body)]) == []
    body = MONO.replace('"ezdac~")', '"ezdac~")  # py2max: noqa: W-ZERO-GAIN')
    assert len(validate([script(tmp_path, body)])) == 1  # other code: kept
    body = MONO.replace('"ezdac~")', '"ezdac~")  # noqa')
    assert len(validate([script(tmp_path, body)])) == 1  # ruff's, not ours


def test_cord_finding_points_at_add_line(tmp_path):
    body = """\
        from py2max import Patcher

        p = Patcher()
        m = p.add_textbox("metro 100")
        o = p.add_textbox("cycle~")
        p.add_line(m, o)
        """
    reports = validate([script(tmp_path, body)], select=["E"])
    assert [(r.line, r.finding.code) for r in reports] == [(6, "E-BAD-CONNECTION")]


def test_script_exception_is_reported_at_its_line(tmp_path):
    body = """\
        from py2max import Patcher

        p = Patcher()
        p.add_textbox("")
        """
    (report,) = validate([script(tmp_path, body)])
    assert report.finding.code == E_SCRIPT
    assert report.line == 4
    assert "InvalidObjectError" in report.finding.message


def test_select_and_ignore_are_prefixes(tmp_path):
    path = script(tmp_path, MONO)
    assert validate([path], ignore=["W-DAC"]) == []
    assert validate([path], select=["E"]) == []
    assert len(validate([path], select=["W"])) == 1


def test_directory_runs_only_py2max_scripts(tmp_path):
    script(tmp_path, MONO, "a.py")
    (tmp_path / "other.py").write_text("raise SystemExit(3)\n")
    (tmp_path / ".hidden").mkdir()
    script(tmp_path / ".hidden", MONO, "b.py")
    reports = validate([tmp_path])
    assert [r.path.name for r in reports] == ["a.py"]


def test_patch_file(tmp_path):
    p = Patcher(tmp_path / "x.maxpat")
    p.add_line(p.add_textbox("cycle~ 440"), p.add_textbox("ezdac~"))
    p.save()
    (report,) = validate([tmp_path / "x.maxpat"])
    assert report.finding.code == "W-DAC-MONO" and report.line is None


# --- CLI -----------------------------------------------------------------------


def test_cli_output_and_exit_code(tmp_path, capsys):
    path = script(tmp_path, MONO)
    assert cli.main(["validate", str(path)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"{path}:5: W-DAC-MONO ")
    assert out[-1] == "Found 1 problem(s): 0 error(s), 1 warning(s)."

    assert cli.main(["validate", str(path), "--ignore", "W-DAC-MONO"]) == 0
    assert capsys.readouterr().out.strip() == "All checks passed!"


def test_cli_list_rules(capsys):
    assert cli.main(["validate", "--list-rules"]) == 0
    out = capsys.readouterr().out
    assert "W-DAC-MONO" in out and "E-SCRIPT" in out
