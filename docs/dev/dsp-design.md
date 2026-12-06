# Design: `py2max.dsp`, signal expressions

Status: proposal. Source: maxgen `MaxGen.Signal`, `MaxGen.Sim` and `MaxGen.Probe` at commit `8a47f36`.

Goal: write audio as pure Python expressions and compile each to a `gen.codebox~` or to a `[p name]` subpatcher of MSP objects. Both backends compute the same samples, checked offline by a simulator and in Max by a probe patch.

```python
from py2max import Patcher
from py2max.dsp import cycle, tanh, feedback, gen, msp

def voice(f):
    return tanh((cycle(f) + cycle(f * 1.005)) * 0.4)

def smooth(x):
    return feedback(lambda y: x * 0.1 + y * 0.9)

p = Patcher("synth.maxpat")
left = gen(p, lambda f: smooth(voice(f)))          # gen.codebox~, 1 in, 1 out
right = msp(p, "voice", lambda f: voice(f * 0.5))  # [p voice]
msp(p, "lp", smooth)                               # raises LoopError
```

`gen` and `msp` return ordinary `Box` objects. Control-rate patching, `link`, layout, `validate`, `.amxd` and js2max work on them unchanged.

## Scope

In:

- Expression tree, operators, constant folding, merging of equal subexpressions.
- Loops: `feedback`, `feedbackN`. `delay` without a loop.
- Filters: `biquad` (constant coefficients), `slide`.
- Backends: gen code text; MSP subpatcher.
- Simulator: a reference evaluator and interpreters for the emitted gen code and MSP patcher.
- Probe patch that records Max's output for comparison.

Out, for now:

- New operators beyond maxgen's set. maxgen's `TODO.md` lists the next ones (`sin`, `pow`, comparisons, `selector`, interpolating delay reads). Each needs a probe.
- gen `Param`, buffers, `samplerate`. Hz-based filter design needs `samplerate` plus `sin`/`cos`.
- Static types for port kinds. Every port is a signal.

## Public API

Module `py2max/dsp/__init__.py` exports:

| Name | Signature | Notes |
|-|-|-|
| `Sig` | class | An expression. Arithmetic operators build new expressions |
| `cycle`, `phasor` | `(freq) -> Sig` | Hz |
| `noise` | `(label: str) -> Sig` | Same label, same generator |
| `tanh`, `mtof`, `sqrt` | `(x) -> Sig` | |
| `minimum`, `maximum` | `(a, b) -> Sig` | Not `min`/`max`: those names shadow builtins |
| `clip` | `(lo, hi, x) -> Sig` | |
| `delay` | `(n: int, x) -> Sig` | `n >= 0`; `delay(0, x)` is `x` |
| `feedback` | `(f: Callable[[Sig], Sig]) -> Sig` | One-sample loop |
| `feedback_n` | `(d: int, f) -> Sig` | `d`-sample loop, `d >= 1` |
| `biquad` | `(a0, a1, a2, b1, b2: float, x) -> Sig` | Coefficients are numbers; see Semantics |
| `slide` | `(up, down, x) -> Sig` | |
| `gen` | `(patcher, f, ins: int \| None = None) -> Box` | |
| `msp` | `(patcher, name: str, f, ins: int \| None = None) -> Box` | |
| `gen_code` | `(f, ins: int) -> str` | Code text only, for tests and inspection |
| `simulate`, `simulate_msp` | `(n, inputs, outs) -> list[list[float]]` | Reference evaluator |
| `LoopError` | exception | Raised by `msp` |

Operands: any `Sig`, `int` or `float`. `int`/`float` become constants. `abs(x)` and `-x` work through `__abs__` and `__neg__`.

`f` takes one `Sig` per inlet and returns a `Sig` or a tuple of `Sig`, one per outlet. `ins` defaults to the number of positional parameters of `f`, read with `inspect.signature`. Pass `ins` for `*args` functions.

`Sig.__bool__` raises `TypeError`. `if x > 0:` on a signal would otherwise run once at build time and silently pick a branch. Comparisons are not defined; they come later as functions.

## Semantics

These are normative. The simulator implements them; both backends must match them; the probe checks them in Max. Measured facts are from Max 9 via maxgen's probe.

| Operation | Reference | gen emission | MSP emission |
|-|-|-|-|
| `+ - * /` | IEEE; `x / 0` is 0 | `a + b` etc. | `+~ -~ *~ /~`; constant left of `-`, `/` gives `!-~`, `!/~` |
| `minimum`, `maximum` | | `min(a, b)` | `minimum~`, `maximum~` |
| `cycle f` | output `cos(2 pi p)`, then advance `p += f / sr`, wrap into [0, 1) | `cycle(f)` | `cycle~` (constant `f` as argument) |
| `phasor f` | output `p`, then advance | `phasor(f)` through a 1-sample `Delay`: gen advances first (measured) | `phasor~` |
| `noise label` | LCG; range [-1, 1] only matches Max | `noise()` | `noise~` |
| `tanh`, `mtof` (440 Hz), `abs` | | `tanh(x)` etc. | `tanh~`, `mtof~`, `abs~` |
| `sqrt` of a negative | 0 | `sqrt(max(x, 0))`: gen gives NaN (measured) | `sqrt~` (gives 0, measured) |
| `clip lo hi x` | `max(lo, min(hi, x))` | `clip(x, lo, hi)` | `clip~ lo hi`; signal bounds to inlets 1, 2 |
| `delay n x` | `x[t - n]`, 0 before | `Delay dK(n + 1)`, write then `read(n)` | `delay~ n n` |
| `feedback_n d f` | `y = f(y[t - d])`, 0 before | `History` (d = 1) or `Delay` read before write | rejected: `LoopError` |
| `biquad` | `y = a0 x + a1 x1 + a2 x2 - b1 y1 - b2 y2`, in that order | `History` loop, same order of operations | `biquad~ a0 a1 a2 b1 b2` |
| `slide up down x` | `y = y1 + d / s`, `d = x - y1`, `s = max(up, 1)` if `d > 0` else `max(down, 1)` | `History` loop: `y1 + max(d, 0) / up' + min(d, 0) / down'` | `slide~ up down`; signal values to inlets 1, 2 |

Measured facts the design depends on:

- `slide~` reads signal slide values every sample. Values below 1, including 0, act as 1. The reference page does not say.
- `biquad~` reads a signal coefficient once per signal vector: with `smooth 1` it ramps across the vector, with `smooth 0` it holds the value. gen would read it every sample. So `biquad` coefficients are `float`, not `Sig`.
- `phasor~` keeps a phase of exactly 1.0; the reference wraps it to 0. Not corrected. `simulate_msp` models MSP's wrap.

Constant folding: an operation whose arguments are all constants folds at build time, except oscillators, noise, delays, loops, `x / 0` and `sqrt` of a negative. Folding uses Python `float` arithmetic, which matches gen's 64-bit arithmetic.

Number text: integral values print without a decimal point (`440`, not `440.0`), as Max writes them.

## Internal design

### Terms

`py2max/dsp/term.py`. Frozen dataclasses with `__slots__`:

```python
Const(value: float)
Input(index: int)                      # 1-based
App(op: Op, args: tuple[Term, ...])
Hist(var: LoopVar)                     # delayed value of the enclosing loop
Rec(var: LoopVar, delay: int, body: Term)
```

`Op` is an enum, plus `Noise(label)` and `Delay(n)` as small frozen dataclasses. `Sig` wraps a `Term`; operators live on `Sig`, not on `Term`, so internal code never builds terms by accident.

### Loop variables

maxgen numbers loops with a circular definition that relies on lazy evaluation. Python is strict, so:

1. `feedback_n(d, f)` creates `var = LoopVar()` with `var.n = None`.
2. It calls `body = f(Sig(Hist(var)))`.
3. It sets `var.n = 1 + max(n of every Rec inside body, default 0)`. Hist nodes of outer loops are ignored, as in maxgen.

The numbering is the same as maxgen's, so two equal `feedback` expressions get equal ids and merge. Equality and hashing of `Hist` use `var.n`. Terms are only hashed in `compile`, after every `n` is set. `n` is assigned once and never changes.

### Compile

`py2max/dsp/graph.py`. `compile(roots) -> Graph`, with `Graph(nodes, loops, outs)` as in maxgen.

- Node interning: a dict from `GNode` (structural key) to node index. Equal subexpressions become one node.
- Walk memo keyed by `(id(term), env)`. A `Term` object reused in many places is walked once. maxgen walks the expanded tree, which is exponential in the worst case (maxgen `TODO.md`). Terms stay alive during `compile` through `roots`, so `id` values are stable.
- Iterative walk with an explicit stack. A recursive walk hits Python's recursion limit of 1000 on expressions such as a sum of 1000 terms.
- `env` maps loop ids to loop-variable indices, as in maxgen. Lowered loops pick ids above every Rec and Hist id they contain, so they never hide an outer loop variable (maxgen `freshLoop`).

### gen backend

`py2max/dsp/gen.py`.

1. `lower(term)`: rewrite `phasor`, `sqrt`, `biquad`, `slide` as in the Semantics table.
2. `compile`, then emit text in this order: `History`/`Delay` declarations; one statement per node in dependency order; loop writes; `outK = ...;`; `unused_inK = inK;` for inputs the code does not read. gen derives a codebox's inlet count from the highest `inK` in the code; the `unused_in` lines keep the count right.
3. `gen()` calls `patcher.add_gen_codebox(code, numinlets=max(1, ins), numoutlets=max(1, outs))`.

### MSP backend

`py2max/dsp/msp.py`.

1. If the term contains a `Rec`, raise `LoopError` naming the subpatcher.
2. `compile`, then build a child `Patcher`: one `inlet` per input, one object box per node, one `outlet` per output.
3. Constants become object arguments where the object takes one. A constant that must feed a cord gets a `sig~`.
4. `msp()` calls `patcher.add_subpatcher(f"p {name}", patcher=child, ...)`.

Object port counts come from py2max's own port model (`maxref.porttypes`). No hand-written table.

`link` takes `(src, dst, inlet, outlet)`, inlet before outlet. The emitter uses keywords for both.

## Checks that replace maxgen's types

| maxgen check (compile time) | `py2max.dsp` check (build time) |
|-|-|
| `msp` rejects `'Loop` | `msp` scans for `Rec`, raises `LoopError` |
| `gen @Mono` sets inlet count and kinds | `ins` from the signature; every port is a signal |
| outlet count from the returned `HL` | returned tuple length |
| `Sig` operands only | `TypeError` for anything but `Sig`, `int`, `float` |

Optional, later: `Sig[L]` generic over `NoLoop`/`Loop` with `@overload` on each operator, so `mypy --strict` rejects a loop in `msp`. Cost: 4 overloads per binary operator, and `voice`-style helpers need a `TypeVar`. The runtime check stays either way.

## Simulator and tests

`py2max/dsp/sim.py`, ported from `MaxGen.Sim`:

- `eval_graph(wrap, n, inputs, graph)`: the reference, at 48 kHz.
- `run_gen(n, inputs, code)`: parses and runs the subset of gen code the emitter writes.
- `run_msp(n, inputs, patcher)`: runs the boxes and cords of an emitted subpatcher, with MSP's argument and inlet rules.

All three share one `op_step(op, state, args)`, so the comparison tests translation, not Max's DSP.

Tests in `tests/dsp/`:

- Closed forms against `simulate`: one-pole lowpass, comb, `delay`, `phasor`, `cycle`, the three `biquad` taps, `slide` up/down and values below 1.
- Property tests: random expressions; `run_gen` and `run_msp` equal the reference to 1e-9, NaN equal to NaN. With loops, gen only. Include `biquad` and `slide` inside loops whose outer value differs from the inner one: maxgen's first version of that test passed with a loop-id bug.
- Mutation checks, run once by hand: flip the `b1` sign in the gen expansion; force a colliding loop id. Each must fail a test.
- Emission tests: exact gen text for small cases; MSP box texts and cords.

Random generation: Hypothesis (dev dependency) or a seeded generator written for the tests. Hypothesis shrinks failing cases to small expressions; maxgen relied on QuickCheck's shrinking for the same reason. The project has no runtime dependencies, so a dev-only addition does not change that.

## Probe

`scripts/dsp_probe.py` and a `make dsp-probe` target, ported from `MaxGen.Probe`:

- A stimulus codebox feeds every probe three inputs from DSP sample 4096: an impulse, `samplerate / 4`, a ramp from -4 in steps of 0.25.
- A fourth stimulus output rises at sample 8192 and triggers the WAV write through `edge~`. A fixed timer failed twice when the audio device started slowly.
- `record~` writes one channel per probe and backend to `build/dsp-probe.wav`, float32.
- `tests/dsp/test_probe.py` compares each channel with `run_gen` or `run_msp` on the code that backend emits, tolerance 1e-4. Without a recording the test is skipped.

Max has no headless mode, so recording stays manual and out of CI.

## Constraints

- Python 3.9: no `match`; `Optional[...]`/`Union[...]` or `from __future__ import annotations`.
- No runtime dependencies.
- `mypy --strict` and `ruff` clean.

## Steps

Each step is one release and leaves `make test` green.

1. Terms, operators, folding, loop variables, `compile`, reference simulator, closed-form tests.
2. gen backend, `gen_code`, `gen`, `run_gen`, property tests for gen.
3. MSP backend, `msp`, `LoopError`, `run_msp`, property tests for MSP.
4. `biquad`, `slide`.
5. Probe script, Makefile target, one recording in Max.
6. User guide page and CHANGELOG entry.

## Alternatives considered

- **Call maxgen from Python.** It needs GHC on every user's machine, and Python users cannot write expressions in Python. Rejected.
- **Transpile Python functions from their AST**, as Numba does. It would allow `if` and loops in signal code, but it needs source access and a much larger compiler. Operator overloading covers the current operator set. Rejected for now.
- **gen only.** It would drop the MSP backend, `LoopError` and `run_msp`, about a third of the work. Users who want plain MSP objects, or who later edit the patch by hand, lose the choice. Rejected; the MSP backend also tests that the semantics are independent of gen.

## Open questions

1. maxgen's future: kept as a typed client, frozen, or retired. Two implementations double each new operator and probe.
2. Shared semantics: move probe expectations and measured facts into a data file that both implementations test against.
3. Name: `py2max.dsp` or `py2max.sig`.
4. Hypothesis, or a hand-written seeded generator.
5. Whether `gen`/`msp` take the patcher as an argument, as proposed, or become `Patcher.add_gen_expr` and `Patcher.add_msp_expr` methods, in line with `add_gen_codebox`.
