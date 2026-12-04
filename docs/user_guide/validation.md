# Validation and Linting

py2max checks your patch for problems that Max would reject or that indicate a mistake -- invalid connections, out-of-range ports, overlapping or off-canvas objects, dangling patchlines, and unknown object classes. There are two layers:

- **Patch linting** runs automatically on `save()` and is available on demand via `Patcher.lint()`. It inspects the whole patch and reports structured findings.

- **Connection validation** is an opt-in, immediate check at `add_line()` time that raises as soon as you make an invalid connection.

## Linting a patch

Call `lint()` for a list of findings, most severe first:

``` python
from py2max import Patcher

p = Patcher()
p.add_line(p.add_textbox('metro 500'), p.add_textbox('cycle~ 440'))

for finding in p.lint():
    print(finding)
```

```text
ERROR E-BAD-CONNECTION: cannot connect bang outlet 0 of 'metro' to inlet 0 of 'cycle~' [obj-1:0 -> obj-2:0]
```

(A `metro` sends a *bang*, which an oscillator's signal inlet cannot accept -- Max reports "error connecting outlet ... to ... inlet" for exactly this.)

Each result is a `Finding`:

| Field | Description |
|-------|-------------|
| `code` | short stable identifier, e.g. `E-BAD-CONNECTION` |
| `severity` | `"error"` or `"warning"` |
| `message` | human-readable explanation |
| `obj_id` | the object a finding refers to (or `None`) |
| `line` | `(src_id, outlet, dst_id, inlet)` for connection findings (or `None`) |

### Finding codes

**Errors** -- things Max rejects or that break the patch:

| Code | Meaning |
|------|---------|
| `E-BAD-CONNECTION` | the outlet's message kind is incompatible with the inlet (e.g. a bang into a signal inlet) |
| `E-OUTLET-RANGE` | the outlet index exceeds the object's outlet count |
| `E-INLET-RANGE` | the inlet index exceeds the object's inlet count |
| `E-ORPHAN-LINE` | a patchline references a missing object |
| `E-DUP-ID` | two objects share the same id |

**Warnings** -- suspicious but not fatal:

| Code | Meaning |
|------|---------|
| `W-OVERLAP` | two objects occupy overlapping rectangles |
| `W-OFFCANVAS` | an object extends outside the patcher window |
| `W-UNKNOWN-OBJECT` | the object class is not in the Max reference |
| `W-PORT-ORDER` | `inlet`/`outlet` boxes are not left to right in creation order; Max numbers them by x |
| `W-DUP-LINE` | the same cord appears twice |
| `W-DAC-MONO` | a stereo `dac~`/`ezdac~` gets signal in one channel only |
| `W-ZERO-GAIN` | `*~` has no argument and nothing in its right inlet, so it multiplies by 0 |
| `W-SIGNAL-UNUSED` | an object's signal output feeds nothing |
| `W-BANG-IGNORED` | a bang reaches an inlet that ignores it (`adsr~` starts on a number, not a bang) |
| `W-BANG-REPEATS` | only bangs reach an arithmetic object's left inlet, so it re-sends the same result |
| `W-METRO-INTERVAL` | a number box drives `metro`'s on/off inlet; the interval goes in the right inlet |
| `W-ADSR-NO-GATE` | an `adsr~` output is used, but nothing reaches its gate inlet, so it stays at 0 |
| `W-BIQUAD-ZERO` | a signal goes through a `biquad~` whose a0, a1 and a2 are 0 (the default with no arguments): silence. A list into inlet 0 or a cord into inlets 1-3 sets them, and turns the rule off |

The `W-` rules from `W-DAC-MONO` down catch patches that are valid but silent or stuck. Each one silenced a real example patch.

Linting recurses into subpatchers; a finding inside `p sub` is reported with a path-qualified id (e.g. `sub-box-id/obj-1`).

## Checking on save

`save()` lints automatically. By default it is **non-fatal**: error-severity findings are logged (via the standard `logging` module) and the file is still written, so existing workflows are unaffected. Warnings (overlaps, off-canvas, unknown objects) are left to an explicit `lint()` call to keep saves quiet.

To make errors fatal, create the patcher with `strict=True`:

``` python
from py2max import Patcher, InvalidPatchError

p = Patcher('patch.maxpat', strict=True)
p.add_line(p.add_textbox('metro 500'), p.add_textbox('cycle~ 440'))

try:
    p.save()
except InvalidPatchError as e:
    print(e)   # patch has 1 validation error(s); first: ERROR E-BAD-CONNECTION ...
```

Building the patch correctly (a float number box sets an oscillator's frequency) saves cleanly under `strict=True`:

``` python
p = Patcher('patch.maxpat', strict=True)
freq = p.add_floatbox()
osc = p.add_textbox('cycle~ 440')
p.add_line(freq, osc)   # float -> frequency inlet: valid
p.save()                # no error
```

## Validating connections as you build

`add_line()` checks each connection as you make it. `on_invalid` sets what a failed check does:

| `on_invalid` | Effect |
|--------------|--------|
| `"warn"` (default) | log a warning and add the cord |
| `"raise"` | raise `InvalidConnectionError`; the cord is not added |
| `"ignore"` | no check |

`validate_connections=True` is shorthand for `"raise"`, and `False` for `"ignore"`. Subpatchers inherit their parent's policy.

``` python
from py2max import Patcher, InvalidConnectionError

p = Patcher('patch.maxpat', on_invalid='raise')
metro = p.add_textbox('metro 500')
osc = p.add_textbox('cycle~ 440')

try:
    p.add_line(metro, osc)          # bang into a signal inlet
except InvalidConnectionError as e:
    print(e)
```

## How the connection check decides

Compatibility is judged from each object's **message vocabulary** -- the methods it documents in Max's own reference, not a guess. A `cycle~` has no `bang` method, so a bang into it is rejected. An `adsr~` has an `anything` (wildcard) method, so the connection check allows a bang; `adsr~` still ignores it, and lint reports `W-BANG-IGNORED`. Port counts are argument-aware (`limi~ 2` has two inlets/outlets, `select 0 1 2` has four outlets), and subpatcher ports come from the `inlet`/`outlet` objects inside.

The check is deliberately **conservative**: only clearly-wrong connections fail. Ambiguous cases, and objects that are not in the Max reference, are allowed -- so validation never rejects a patch that is actually fine. That means it can miss some genuinely-invalid connections, but it will not produce false alarms.

## From the command line

`py2max validate` lints patches and the py2max scripts that build them, one line per finding, and exits 1 if it reports anything:

``` bash
py2max validate patch.maxpat           # a saved patch
py2max validate build_synth.py         # a script: run, then lint what it built
py2max validate examples/              # every patch and py2max script below
py2max validate . --ignore W-OVERLAP,W-SIGNAL-UNUSED
py2max validate --list-rules
```

```text
build_synth.py:5: W-DAC-MONO ezdac~ gets signal in its left channel only; connect the source to the right inlet too [obj-2]
build_synth.py:9: E-BAD-CONNECTION cannot connect bang outlet 0 of 'metro' to inlet 0 of 'cycle~' [obj-3:0 -> obj-4:0]
Found 2 problem(s): 1 error(s), 1 warning(s).
```

A script runs with `save()` and `save_as()` disabled, in a temporary working directory, so it writes no patch. A finding is reported at the script line that created the box or cord. To accept one, put `# py2max: noqa: CODE` (or a bare `# py2max: noqa`) on that line. The prefix keeps ruff from reading it as one of its own codes. `--select` and `--ignore` take code prefixes: `W-DAC` matches `W-DAC-MONO`, `E` every error. In a directory, a `.py` file is run only if it mentions `py2max`.

Validating a script runs it. Only validate scripts you would run anyway.

## Programmatic use

The linter is also importable directly, and the finding codes are exported for filtering:

``` python
from py2max import lint, Finding
from py2max.lint import ERROR, E_BAD_CONNECTION

findings = lint(patcher)                       # same as patcher.lint()
errors = [f for f in findings if f.severity == ERROR]
bad_connections = [f for f in findings if f.code == E_BAD_CONNECTION]
```
