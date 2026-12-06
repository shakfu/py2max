# Changelog

## [Unreleased]

### Changed

- The single-file edition's header names the py2max version only, not the commit it was built from. The file is committed, so it always named the commit before its own, and regenerating after each commit left a one-line diff.

## [0.7.1]

### Added

- `porttypes.has_fixed_ports(maxclass)`: whether an object's port counts are the same for any box text. Code generators that type ports per object, such as maxgen, read `_ARG_RESOLVERS` and `_VARIABLE_IO` for this before.

### Fixed

- `line~` and `curve~` outlet 1 emits a bang, not a signal. maxref types it `signal`, but its digest says it bangs when the ramp ends. A cord from it into a signal-only inlet that rejects bangs, such as `*~`, is now an error.

- Two test sessions in one checkout no longer break each other. Each wiped `build/test-output` at start, and both used the same per-test directories, so one session deleted directories the other was writing to. A session now holds a lock on `build/test-output.lock`, and a second session waits for it. A separate directory per session would have moved the artifacts.

## [0.7.0]

### Added

- Python 3.15 support: the test suite passes on 3.15, and CI tests it. CI set up each matrix Python but did not pass it to `uv sync`/`uv run`, which chose their own interpreter; `UV_PYTHON` now pins it.

- `py2max validate` lints py2max scripts as well as patches, ruff-style. A `.py` file is run with `save()` disabled, in a temporary working directory; every patch it builds is linted, and each finding points at the script line that made the box or cord. It takes several files or directories, `--select`/`--ignore` code prefixes, `# py2max: noqa: CODE` comments and `--list-rules`, and exits 1 if anything is reported. Running the script is the only way to see the patch it builds, since box ids and cords are usually computed.

  ```bash
  py2max validate examples/ --ignore W-OVERLAP
  ```

- Eight lint warnings for patches that are valid but silent or stuck: `W-DAC-MONO` (signal in one channel of a stereo `dac~`/`ezdac~`), `W-ZERO-GAIN` (`*~` with no argument and an empty right inlet), `W-SIGNAL-UNUSED`, `W-BANG-IGNORED` (a bang into `adsr~`), `W-BANG-REPEATS` (only bangs into an arithmetic object), `W-METRO-INTERVAL` (a number box into `metro`'s on/off inlet), `W-ADSR-NO-GATE` (an `adsr~` whose output is used but whose gate inlet is empty) and `W-BIQUAD-ZERO` (a `biquad~` whose feed-forward coefficients a0-a2 are all 0, the default, so it outputs silence). Each caught a mistake in the repository's own examples: 27 example patches play in the left channel only.

- `Box.text` is settable. It writes where the text is stored (built boxes and loaded boxes differ), and does not update ports or maxclass.

- `lint()` reports a repeated cord (same outlet to same inlet) as `W-DUP-LINE`, a warning: Max loads such patches.

- `pinned=True` on any `add_*` call, or `box.pinned = True` afterwards (loaded boxes included), keeps a box where it is under every layout. Other boxes are moved off it. An explicit rect alone does not do this: the overlap pass, clustering and the whole-graph layouts move every box, which is what separates the boxes of a loaded patch. A pinned `inlet`/`outlet` keeps its place even if that renumbers ports. The flag is not saved to the file.

  ```python
  panel = p.add_textbox("panel", patching_rect=Rect(0, 0, 400, 300), pinned=True)
  ```

- `MaxRefDB(path, read_only=True)` opens an existing file without creating or migrating the schema, and raises `DatabaseError` if it is not a current maxref database. The `db info`, `search`, `query` and `export` commands use it; they used to add 14 tables to any SQLite file passed to them.

- `device_type="midi_transformation"` and `"midi_generator"`: the Live 12 MIDI Tools device tags `natt` and `nagg`. Such `.amxd` files were rejected as an unknown type. The `project.amxdtype` value follows the same rule as the other three types and matches Max's own templates. Written devices have not been opened in Live.

### Changed

- `ezdac~` is no longer pinned to the window's bottom-left. It takes the next layout slot like any other box, and keeps its 45x45 size. A class-default rect with x or y in (0, 1] no longer means a fraction of the window, and `LayoutManager.get_absolute_pos` is removed. `filtergraph~`'s default `(1, 1)` origin had the same effect by accident: it was placed in the bottom-right corner. To fix a box in place, pass `pinned=True`.

- An unknown layout name raises `LayoutError`, the documented exception, instead of `NotImplementedError`. `LayoutError` also subclasses `NotImplementedError`, so existing handlers still catch it.

- `py2max new` and `py2max optimize` accept `--layout columnar` and `--layout graph:<algorithm>`. `--flow-direction` is checked against the layout: `horizontal`/`vertical` for grid layouts and flow, `row`/`column` for matrix, none for columnar and `graph:*`. Before, `--flow-direction column` was accepted for grid and flow and silently meant horizontal.

- `add("<text>", x)` raises `TypeError`: extra positional arguments to `add()` with a string were silently dropped.

- An associated comment goes on the first side of its box (`comment_pos`, then above, right, below) that is clear of other boxes and inside the window. Layout rows can sit closer than a label is tall, so the label above a number box covered the box above it.

- A subpatcher box's `numinlets`/`numoutlets` follow the `inlet`/`outlet` boxes inside it as they are added, removed or replaced, including in loaded patches. They were synced only on save, and `get_inlet_count()`/`get_outlet_count()` read maxref's default for `p` (1 inlet, 0 outlets), so SVG export drew the wrong ports. Saved patches were already right. With no `inlet` left inside, the count stays at its last value, as `save()` has always written it.

- `W-SIGNAL-UNUSED` skips `sfrecord~` and `record~`: their signal outlet reports elapsed time or sync position, not audio.

- The examples in `tests/examples` pass `py2max validate`, and a test keeps them so. Fixes include stereo output, `metro` no longer driving oscillators, `adsr~` triggered by a `1` message instead of a bang, and filters with real parameters in place of `biquad~` with no coefficients (silent). The `preview/` patches and SVGs are regenerated.

- Associated comments (`comment=` on `add_*`) are sized by their text and placed beside their box after every layout. They took the box's width and height, so a comment above a `scope~` started 130 px up, often off the canvas, and one below a codebox overlapped it. They also took part in layout as ordinary boxes, so a second `optimize_layout()` moved them away from their box. `comment` must now be a `str`; `add_floatbox(0.5)` passed `0.5` as the comment and raises `TypeError`.

### Security

- `maxpat_to_python` (`py2max convert maxpat-to-python`) pasted rect values, attribute keys, patchline ids and the source filename into the generated script unquoted, so a crafted `.maxpat` produced a script that ran arbitrary code. Values are now emitted with `repr()`, non-identifier keys go through `setattr`/`**{...}`, and a non-numeric rect raises `ValueError`.

### Fixed

- `add_table`, `add_table_tilde` and `add_itable` loaded in Max as all-zero tables. Max saves `table_data` as a start index followed by the values (`size + 1` entries, first `0`); py2max wrote the values alone, so Max took the first value as the index. In the generative-music tutorial every note was then `mtof 0` (8.18 Hz), which you heard as modulation, not pitch. The leading `0` is now written.

- The generative-music tutorial (`tests/examples/tutorial/generative_music.py`, `docs/user_guide/tutorial.md`) made no sound. A bang into `/ N` outputs `0`, which stopped every pattern `metro`, and `adsr~` ignores bangs, so no envelope opened. A `counter` now divides the master clock, each voice sends `1` to `adsr~` (released by `@maxsustain`), and the tempo goes to the metro's interval inlet instead of its on/off inlet.

- `add("gen~ @title foo")` dropped everything after `gen~`.

- Flow layout (horizontal) put a cycle with no source box of its own on the "unconnected" level, as one column, when the patch had a source elsewhere. A patch that was only a cycle put every box on level 0. Each such cycle is now entered from one box, so it spreads across levels.

- `Patchline.to_tuple()` gave `order` 0 for a loaded patchline.

- A closed in-memory `MaxRefDB` raises `sqlite3.ProgrammingError` on use. Before, it opened a new, empty database.

- `layout="graph:hola"` killed the Python process when a box's only cord went to itself. hola's router fails a C++ assertion (`edgeLookup.size() > 1`), which Python cannot catch. Self-loops are now left out of the graph given to hola; they carry no layout information.

- `cluster_connected=True` gave a different layout per `PYTHONHASHSEED` when a large cluster split into equal-sized type groups: the groups were built by iterating a set. They are now built in box order.

- `add_box` accepted a second box with an id already in use. `_boxes` then held both while `_objects` kept only the newer, so cords and lookups hit the wrong box. This happened with `semantic_ids=True` and an explicit `id="cycle_1"`, or an explicit `id="obj-1"`. Generated ids now skip ids in use, and an explicit duplicate raises `InvalidObjectError`.

- Max discovery on macOS globbed `**/Max.app` through every app bundle in `/Applications`: about 7 s when no standalone Max was found. It now checks `Max*.app` and `*/Max*.app` only, and picks the newest by `Info.plist` version. Before, the winner between Max 8 and Max 9 depended on glob order.

- `add_coll`, `add_dict`, `add_table` and `add_itable` overwrote caller keywords with their defaults. `add_dict(data={...})` saved `{}`, and a caller's `saved_object_attributes` or `size` was replaced. Caller values now win, and `saved_object_attributes` is merged key by key. `add_dict` takes `data=` as a synonym for `dictionary=`.

- The CLI printed a traceback for a missing file, invalid patch JSON, a file that is not a SQLite database, or `db search` with no query. These now print one `Error:` line and exit 1; `-vv` keeps the traceback. `py2max db`, `db cache` and `convert` without a subcommand print their help.

- `MaxRefDB.by_category('MSP')` returned `[]`. maxref stores a comma-separated list of categories ("MSP Delays, Multichannel"), and the query compared the whole string. It now matches any one category, or its leading word, case ignored. `categories` lists single categories.

- A `save()` that raised during serialization left the target file truncated. The JSON is now built before the file is opened, still written in place for Max's reload.

- `add_subpatcher(text, patcher=Patcher())` saved the box's patcher as `{"patcher": {...}}`, which Max rejects. The supplied patcher was never attached to its parent, and only a top-level patcher is wrapped. Once attached, it inherits `auto_layout`, `on_invalid` and `validate_attrs` unless they were passed explicitly, as `Patcher(parent=...)` already did. These settings now resolve through the parent when read, not at construction, so patchers nested inside the supplied one inherit too.

- Loading and saving a patch blanked subpatcher `outlettype` (`["signal"]` became `[""]`). Port-count sync now resizes the existing list instead of replacing it.

- `Box.help()`, `help_text()` and `get_info()` looked up `maxclass`, which is `newobj` for text objects, so `add_textbox("cycle~").help()` found nothing. They now use the object name, as the port methods already did.

- `PY2MAX_DEBUG=true` (or any non-integer value) made `import py2max` raise `ValueError`. `0`, `false`, `no`, `off` and empty are false; anything else is true.

- `.amxd` files from Max with a `meta` chunk before `ptch`, bare JSON with no `mx@c` block, or frozen dependencies after the JSON failed to load. The reader walks the chunk list and parses only the JSON value. Encrypted (`ciph`) devices raise `PatcherIOError`.

- `from_file` rejected patches with raw control characters inside strings, which Max writes. Parsing is now non-strict. Invalid JSON, bad UTF-8 or a missing `patcher` object raise `PatcherIOError` instead of `JSONDecodeError`/`KeyError`.

- Explicit zero values were replaced by defaults: `add_intparam(initial=0)` saved `[1]`, `add_floatparam(initial=0.0)` saved `[0.5]`, `add_umenu(depth=0)` saved 1, and `add_codebox(numoutlets=0)` computed ports from the code.

- `outlettype` length now matches `numoutlets`. `add_bpatcher()` had 3 types for 1 outlet, and `encapsulate()` with no outgoing cords had 1 type for 0 outlets.

- `pitch2freq("Cb4")` returned B4 and `"B#3"` returned C3; Cb and B# now cross the octave boundary.

- `get_object_info()`, `Box.get_info()` and `MAXCLASS_DEFAULTS[name]` returned the cached dicts, so editing a result changed port counts and validation for the rest of the process. They now return copies.

- `PY2MAX_MAX_REFPAGES` pointing at a directory with no `*-ref/` folders gave 0 known objects, so validation and lint did nothing. It now warns and falls back to the bundled data. Refpages are read as UTF-8 regardless of locale; on Windows (cp1252) 15 of them failed to decode and were dropped.

- CLI: `py2max -vv info x` reset verbosity, because the `info --verbose` and `db search -v` flags shared the global `-v` destination.

- `add_textbox("")` raised an unpacking `ValueError`; it now raises `InvalidObjectError`. `add_itable()` with no name saved the text `"itable None"`.

- Lint, which runs on save, raised `AttributeError` for a loaded patch with no `rect` key.

- Explicit rects were taken for layout-placed ones when they matched the next grid slot, and were then moved by `optimize_layout()`. `add_textbox` called `get_pos()` even when given a rect, which also cost every explicit box a grid cell.

- `replace()` gave the replacement a fresh grid slot, so an explicit box became movable and a relayout shifted later boxes down. It now inherits the old box's slot or explicit status. `replace(old, Box(id=old.id, ...))` removed the new box from the id index; `find_by_id` returned `None`.

- `layout="columnar"` stacked each signal chain bottom-up: the column was ordered post-order, so every cord pointed up. The recursive `PatchGraph.topological_order` is removed; columns use `signal_order`.

- Matrix and columnar layouts kept removed boxes' categories and chain slots, so survivors stayed in rows a removed box had used, and `get_signal_chain_info()` listed removed ids. The off-canvas check is now skipped when there is no window size.

## [0.6.0]

The default layout is now `"topdown"`: a vertical grid whose `optimize_layout()` sorts boxes into signal order and aligns ports.

Upgrading from 0.5.x:

- A patch that names no layout is placed top to bottom instead of left to right. `Patcher(layout="horizontal")` restores the 0.5 placement. Named layouts are unchanged. `py2max new --layout` defaults to `topdown` too, and `new --template stereo` now lays out its patch.

### Added

- `optimize_layout(align_ports=True)` shifts boxes sideways so each cord from a box above drops straight; y is kept. It works with every layout manager and is off by default. Boxes with an explicit rect never move, and a shift that would put the box or its cord on another box is skipped. A window-anchored `ezdac~` shifts too, which is the common case: it no longer sits offset below a vertical chain.

- `layout="topdown"`: the `"vertical"` grid with `align_ports` on by default, so `optimize_layout()` aligns without the flag. `optimize_layout(align_ports=False)` still turns it off. Also a `py2max new --layout` choice.

- `Patcher(auto_layout=True)`: `save()`/`save_as()` runs `optimize_layout()` first, but only if boxes or cords changed since the last layout. A blanket re-run would discard an explicit `optimize_layout(...)` call's options, and flow recomputes every position. Moves made by hand after a layout are kept. Off by default, so `save()` never moves boxes unless asked. Subpatchers inherit the setting; patches loaded from a file have it off; `to_dict()`/`to_json()` never lay out.

  ```python
  p = Patcher("patch.maxpat", layout="topdown", auto_layout=True)
  ```

### Fixed

- Every `add_*` method raises `TypeError` when `patching_rect` is not 4 numbers. A misplaced positional argument used to be saved as the box's rect: `add_message("start", "stop")` stored the string `"stop"`, and `add_comment("note", box)` stored the box.

- `add_table(data=[...])` saved an empty table. The values go in `array=`, and `data` was on the attribute whitelist for every object, so the stray key passed without a warning. `add_table` now raises `TypeError` for `data=`. `data` is now a known attribute only for `dict`, so `add_coll(data=...)` (it takes `dictionary=`) warns as an unknown attribute. The examples and docs used both forms, so their tables and colls were empty.

- `optimize_layout()` raised `AttributeError: 'list' object has no attribute 'y'` on a patch of two or more boxes when one was added with `patching_rect=[x, y, w, h]`. The list was stored as given, and the overlap pass reads `rect.y`. Loaded patches were already converted; `add_box` now converts too.

### Examples and docs

- The examples (`tests/examples/`) and the user guide used objects that do not exist in Max: `crossfade~`, `freeverb~`, `reverb~`, `chorus~`, `compressor~`, `eq~`, `inlet~`, `outlet~`. These are now real objects (`svf~`, `lores~`, `comb~`, `omx.comp~`, `selector~`, `tapin~`/`tapout~`, `inlet`/`outlet`).
  - `biquad~` was given a frequency, Q or filter type, though it takes 5 coefficients.
  - `delay~` was given a time in ms, though its arguments are in samples.
  - Delay feedback now goes through `tapin~`/`tapout~`, since MSP rejects a signal loop through `delay~`.

- Several example patches could not make sound:
  - The custom and modular synths never triggered their `adsr~`. `CustomPatcher.add_gate` now adds a `[1(` (note-on) and a `[0(` (note-off) to each one.
  - The generative tutorial sent `start` to `metro`, which has no such message. Its stop message was never created: `add_message("start", "stop")` passed `"stop"` as the rect. Both are now `[1(` and `[0(`.
  - The custom synth wired the wrong boxes into its oscillator mixer. It also sent the envelope into a filter inlet that does not exist; the envelope now scales a `*~`.
  - The wavetable example read `wave~` from `table` objects. `wave~` reads a `buffer~`, so the example now writes WAV files that `buffer~` loads.
  - The sequencer's `coll`s were empty, and its `select` was never connected.

- Subpatcher examples now wire the `add_subpatcher` box itself, with the `p` prefix Max needs. Before, they wired a second, empty `p` box.

- The matrix mixer is now an abstraction, `matrix-mixer.maxpat`: 4 signal inlets, a 5th inlet for `src dst gain` messages, and 4 outlets. A host patch uses it by file name.

- `svg_preview_demo.py` imported `export_svg` from `py2max`; it now imports from `py2max.export`.

### Tests

- Test patches are built with `validate_connections=True` and use only cords Max accepts. Tests about invalid input are the exception.
  - `metro` no longer feeds `cycle~` or `scope~`, nothing is wired out of `scope~`, and `gain~` no longer feeds `+`.
  - The random-graph layout tests sample cords until the requested number are valid.
  - The Pure Data `osc~` is now `cycle~`.

### Removed

- The `signal_order` A/B test fixture. Layout tests run once again, and `build/test-output/signal_order_ab.md` is no longer written. It saved every patcher under `test_layout*` twice, which produced too many files to inspect.

## [0.5.1]

### Fixed

- `js2max/max/serialize-demo.maxpat` is regenerated. 0.5.0 corrected port inference for `+ 48` and `*~ 0.15` (2 inlets; `*~` has a signal outlet), but the committed demo kept the 0.4 counts, so `make js2max-check` failed in CI.

### Build

- The `uv_build` requirement is relaxed to `>=0.11,<0.13`.

- `make test` also runs `gen_v8_harness.py --check`, so a stale demo patch fails locally. It needs no bun, unlike `make js2max-check`.

## [0.5.0]

More validation on by default: (a) connection validation (inlet index and message type) should prevent the wrong connects and (b) attribute validation stop usage of properties unknown to the object's Max class. Layouts also changed: code boxes are sized to their content, auto-placed boxes no longer overlap, and grid `optimize_layout()` follows signal order.

Upgrading from 0.4.x:

- Invalid connections are logged as warnings, and unknown box properties raise `UserWarning`. Pass `on_invalid="ignore"` or `validate_attrs=False` to opt out.

- Grid `optimize_layout()` can move boxes created out of signal order. `Patcher(signal_order=False)` keeps the 0.4 order.

- `py2max.exceptions.InternalError` is removed.

### Added

- `scripts/scan_cords.py DIR` validates every cord in a folder of Max-written patches and reports what py2max flags. Max wrote every cord, so each flag is a false positive. It checks both the port counts Max wrote and the counts from box text alone.

- **`Patcher.optimize_layout_subset(boxes)`** lays out only the given boxes and the cords between them; every other box stays put. The group keeps its top-left corner, and moves down as a whole if it then overlaps a fixed box. It is a separate method because `optimize_layout()` takes no arguments by design.

  ```python
  p.optimize_layout_subset(logic_boxes)  # arrange logic around a fixed bpatcher view
  ```

### Removed

- `py2max.exceptions.InternalError`. Nothing raised it, and no public code on GitHub imports it.

### CI

- CI runs on push and pull request to `main`, as well as on demand. The repository is now `ruff format`-clean, which the lint job requires (24 files were not), and the suite passes on Python 3.9, the oldest in the matrix.

### Tests

- **Layout tests save A/B patches for `signal_order`.** Every `tests/test_layout*` test runs as `[signal_on]` and `[signal_off]`, saves each patcher it creates under `build/test-output`, and `build/test-output/signal_order_ab.md` lists the pairs that differ. `test_layout_grid_order.py` runs once, since it asserts the signal-order behaviour itself, and so does flat mode (`make test-outputs`), where both variants would write the same file names.

- `test_examples.py` writes its patches to `build/test-output`. Each test changed into a fresh `tempfile.mkdtemp()` directory, which bypassed the per-test output directory and was never removed.

### Changed

- **Grid `optimize_layout()` places boxes in signal order.** Grid placement followed creation order only, so creating `inlet`, `outlet`, `*~` put the outlet above the `*~` that feeds it, and `optimize_layout()` did not change that. It now gives the grid slots, in creation order, to boxes sorted by their connections, ties broken by creation order. A patch already built in signal order keeps every position. Explicit and window-anchored rects do not move, a feedback loop is placed as a unit, and the existing port-order restore keeps inlet and outlet numbering. With `cluster_connected=True`, boxes within a cluster follow signal order instead of string-sorted IDs, which put `obj-10` before `obj-2`. `Patcher(signal_order=False)` restores creation order, for comparing layouts.

- **Max 9.2 reloads an open patch when py2max saves over it.** The README caveat that Max never refreshes from file now applies only before 9.2. The reload resets object state and discards unsaved edits made in Max without a prompt; DSP and window state are kept. Max stops reloading once the file is replaced rather than rewritten, so `save_as` must keep writing in place, not via a temp file and `os.replace`.

- **`MaxRefDB.search()` ranks results.** An exact name match comes first, then a name prefix, then results grouped by the first of `fields` that matches. Each group is alphabetical. Before, all results were alphabetical, so `search("filter")` put `change` and `console` before `filtergraph~`. A field-priority `ORDER BY` was chosen over FTS5 bm25: it needs no schema change, and `LIKE` is already fast enough.

- **`add_textbox` writes UI objects in their box form.** `add_textbox("flonum")` wrote `maxclass: newobj` with `text: "flonum"`, and UI boxes such as `ezdac~` carried a `text` key Max does not write. A class is now a box class when its maxref palette entry creates it by name; this covers UI objects, `inlet`/`outlet` and `message`. Box classes get no `text`, except `message`/`comment`, whose arguments become their content. UI boxes store state as box attributes, so `@attr value` arguments become attributes and positional arguments are dropped with a warning:

  ```python
  p.add_textbox("waveform~ @buffername buf")  # same as buffername="buf"
  ```

  These names come from a string, so mypy cannot check them. An `@attr` unknown to the object therefore warns even without `validate_attrs=True`.

- **`validate_attrs` no longer flags keys Max itself saves.** maxref omits 20 of them (`linecount` on comments, `index` on `inlet`/`outlet`, `bgfillcolor_*`, ...), measured on 476 UI boxes in 60 Max-written patches. They are now known, and a test checks the Max-written fixtures in `tests/data/`. Code that read `box.text` to identify a UI box should read `box.maxclass` or `py2max.utils.object_name(box)`. `find_by_text` falls back to the class name for these boxes.

- **Invalid connections warn by default.** `Patcher(on_invalid=...)` takes `"warn"` (the new default: log and add the cord), `"raise"` or `"ignore"`. `validate_connections=True` still means `"raise"`, and `False` now means `"ignore"`. Before, the check ran only when you opted in. Warning by default matches the save-time linter, and every user now reports a false positive instead of only the few who opted in. Subpatchers inherit the parent's policy and `validate_attrs` setting.

  The first data found two false-positive classes, both fixed below. After the fixes, all 527 cords in 60 Max-written patches pass, and the test suite flags only its deliberately invalid cords.

- **`validate_attrs` is on by default.** An unknown property now warns at `add_*` time. Evidence: 0 false positives on 868 boxes from 60 Max-written patches, 0 on loading those patches, and 0 from py2max's own output across the test suite, which now fails on any such warning. Known keys now also include maxref's `jbox` (base box) attributes and each class's curated defaults. Pass `validate_attrs=False` to opt out.

  The check found 61 doc and example calls of the form `add_floatbox(0.3, name="gain")`. These wrote `0.3` as a comment and a meaningless `name` key; they now read `add_floatparam("gain", initial=0.3)`.

- `graph:ogdf-*` layouts require `ogdf-py>=0.5.1`, the first release with `set_seed`.

### Fixed

- **The `dict` state example sends messages `dict` understands.** It corded each `flonum` into `dict`'s left inlet, which has no number method, fed `dict`'s dictionary outlet back into every control, and used `store`/`recall`, which are not `dict` messages. It now stores with `prepend set <key>`, recalls with `get <key>` through `route`, and saves with `export`/`import`, as `dict.maxhelp` does. Fixed in `tests/examples/advanced/data_containers.py` and the user guide.

- **A signal into a control object's left inlet is now an error.** maxref types most control inlets with the placeholder `INLET_TYPE`, which maps to "accepts anything". That was merged into the method-list vocabulary, so `cycle~ -> dial` passed validation although Max refuses the cord. The placeholder now adds nothing, and 269 objects' left inlets are checked against their method lists. Across 21,526 cords in 942 Max-written patches this adds no false positives, after correcting `pong`, which maxref types as a signal outlet but which emits floats.

- **Codeboxes are sized to their code.** `add_gen_codebox` and `add_codebox` used the 66x22 textbox default, so Max showed only the title row. `add("codebox~", code=...)` used a fixed 200x200. All three now size the box from the line count and longest line. Max 9 shows a horizontal scrollbar over the last line unless the box has about 36pt beyond the longest line, so that margin is included. An explicit `patching_rect` is kept.

- **Auto-placed boxes no longer overlap.** The grid layouts step by a fixed 144x72pt cell, so a box larger than a cell (a codebox, `scope~`, an anchored `ezdac~`) landed on its neighbours. A box placed by the layout that overlaps an existing box now moves past it, wrapping at the patcher edge. Moving only overlapping boxes was chosen over a size-aware grid, which would have shifted every existing grid patch. Inlets and outlets never wrap, since Max numbers them by x. Explicit rects are not moved.

- **maxref finds objects by the name typed into a box.** maxref keys objects by refpage file name, so `*~` (filed as `times~`), the other 48 operators, and abbreviations such as `t`, `sel`, `p`, `r` and `s` returned `None`. They got no `help()`, no port or message checks, and an unknown-object warning. In the 942-patch corpus that was 784 of 3,712 distinct object texts. `py2max/maxref/aliases.py` maps 227 typed names to their refpage. It is generated by `scripts/gen_maxref_aliases.py` from Max's `*-objectmappings.txt` and from the names the bundle records. Port-count resolvers apply to aliases too, so `b 3` has 3 outlets.

- **`matrix~ A B` declares B+1 outlets.** It declared A outlets, so a cord from the info outlet of `matrix~ 2 2` was rejected.

- **Generated files no longer depend on the local Max install.** `PY2MAX_MAX_REFPAGES=bundle` selects the shipped bundle even when Max is installed. `gen_box_props.py`, `build_single_file.py` and `gen_js2max_objects.py` set it. Before, on a machine with Max 9 (1,178 objects against the bundle's 1,175), all three staleness checks failed on a clean checkout.

- **Connection validation no longer flags 682 valid cords in 942 Max-written patches.** All were port-range errors, in three classes. (1) maxref gives one port count per class, but 49 of the 387 classes seen take their counts from arguments, attributes or content: `route 0 1 2 3` has 5 inlets, `join 3` has 3, `js` follows its script. 19 classes gained argument resolvers. Content- and attribute-dependent classes (`js`, `gen~`, `poly~`, all `mc.*`) now have unknown counts and are not range-checked. Text-only counts now match Max's on every `newobj` box in the corpus. (2) maxref omits the inlet list of 37 objects (`midiformat`, `funnel`, `if`, ...). An empty inlet list now means unknown, and 7 have curated counts. (3) Cords inside `rnbo~` and `gen~` patchers were checked against Max objects of the same name. Those patchers are now skipped, and their parent box's ports come from its declared counts.

  A loaded box's declared counts widen the maxref bound but never narrow it, since Max wrote them. `add_textbox` now falls back to maxref counts before the default of 1, so `dac~` declares 0 outlets, not 1. The `mc.pack~` and `mc.matrix~` resolvers were wrong. `select`/`route` gain an inlet per match.

- **`tempo -> cycle~` is no longer an error.** `tempo` was curated as emitting a bang, but it emits its beat count. Outlets maxref types exactly as `bang`, `int` or `float` now use that type, and 14 more objects are curated. Together they type 1,036 more cords in the corpus, with no new flags.

- **`add_textbox` declares argument-aware port counts.** Counts came from a table keyed by class name only, so `route phase info` declared 2 outlets while `lint` and connection validation counted 3; a cord to outlet 2 passed validation and pointed at a port the box did not declare. The box now takes counts from the same resolver, and `t`/`trigger` get one outlet per argument. `outlettype` is padded or truncated to match.

- **Numbers into a signal-typed right inlet are no longer errors.** maxref types 53 right inlets as `signal` that also take numbers or bangs, among them `clip~` min/max, `scope~` buffer size and `minmax~` reset. `flonum -> clip~` inlet 1 was flagged. A right inlet is now strict only when its digest describes a plain signal and no method applies to it; 25 remain strict, such as FFT imaginary inputs and oscillator sync.

- **RNBO codeboxes declare ports from their code.** `add_codebox` declared 0 inlets and 1 outlet whatever the code said, and `add_textbox("codebox", code=...)` declared 1/1. Both now count `inN`/`outN`, as gen codeboxes do.

- **The interactive-controller tutorial wired `preset` wrongly.** It connected outlet *i* to controller *i* and each controller back into inlet *i*; `preset` has 1 inlet. Its left outlet now goes to each controller.

- **Re-inserting an object into `MaxRefDB` no longer duplicates its child rows.** `INSERT OR REPLACE` gave the row a new id, and with foreign keys off the old id's methods, attributes and ports stayed behind. Every re-`populate()` or `load()` grew the cache. Objects are now upserted by name.

- **`MaxRefDB.load(export())` no longer corrupts data, and `get_object` returns what was inserted.** `get_object` rebuilt objects from the normalized tables, under column names (`inlet_type`, `can_get`, `attrs`) that `insert_object` does not read. A load nested those columns inside `attrs`, and lost attribute get/set flags, types and port indices. Each object's source dict is now stored compressed (schema v3, about 1.7 MB for all objects) and returned as is, with `name` filled in when absent. The alternative, mapping rows back to the source shape, cannot be exact: the inserts turn `optional="0"` and a missing `optional` into the same 0. Existing caches are backfilled from maxref. Objects maxref does not know, stored before v3, still come back in the old row shape.

- **`MaxRefDB` has a schema version (`PRAGMA user_version`) and migrations.** A database newer than the running py2max raises `DatabaseError` instead of being misread. Migration 2 purges the orphaned rows from existing caches. `populate()` and `load()` now run in one transaction.

- **Max discovery finds user-level and pointed-at installs.** macOS now also searches `~/Applications`. `PY2MAX_MAX_REFPAGES` may name `Max.app` or a Windows `Max 9` folder as well as the `refpages` folder.

- **A `.maxref.xml` whose root is not `<c74object>` is rejected with a warning.** It used to load as an object with no ports or methods. Cycling '74 publishes no schema, so the root element is the check.

- **`inlet`/`outlet` boxes declare 0/1 and 1/0 ports.** maxref lists 1/1 and 2/0.

- **`lint` and connection validation accept cords to a file-referenced `bpatcher`.** With no embedded patcher, its counts fell back to maxref's `(0, 0)`, so every cord was an out-of-range error. They now use the box's declared counts, as codeboxes already did.

- **`graph:ogdf-sugiyama` and `graph:ogdf-fmmm` are reproducible.** OGDF breaks crossing-minimization ties randomly per process, so the same patch laid out differently each run. Every OGDF call is now seeded (`seed`, default 7), and Sugiyama runs once (`runs`, default 1). `graph:ogdf-planarization` still varies between processes when seeded; the cause is inside ogdf-py.

- **New `inlet`/`outlet` boxes are placed right of existing ones.** The grid wraps rows, so a second outlet could land left of the first, and Max would number them in reverse. An explicit `patching_rect` is kept as given.

- **Layouts no longer renumber a patcher's ports.** Max numbers `inlet`/`outlet` boxes by x position, so a layout that moved one inlet left of another rewired every cord to that patcher. After layout, port boxes trade positions to restore their pre-layout left-to-right order. Pre-layout x order is kept over creation order because, in a patch loaded from Max, x order is the numbering the user chose.

- **`lint` warns when `inlet`/`outlet` boxes are not left to right in creation order (`W-PORT-ORDER`).**

- **Vertical `flow` puts every cord downward and patch outputs last.** Levels were shortest distances from a source, so a box fed by a short and a long chain sat on the short chain's level. In a typical synth, `ezdac~` landed beside the filter, with the chain's last cord climbing two levels. Across 8 random patches, 84 of 272 cords ran backward. Levels are now longest paths (0 backward), and `dac~`, `ezdac~`, `outlet` and the like go on the last level. This replaces window-corner anchors, which a layout would undo and which lengthen cords. The Sugiyama engines already layer this way. Horizontal `flow` keeps shortest-path levels: Max draws cords from bottom edge to top edge, and in a left-to-right layout the extra levels doubled the crossings (127 to 250). Levels are also spaced by their boxes' real sizes instead of being squeezed into the window.

- **`flow` layout crosses fewer cords.** Separate components no longer interleave, and barycenter sweeps run in both directions. Candidate orderings are placed for real, including overlap removal and the port-order restore, and the one with fewest crossings is kept. The previous ordering is one of the candidates, so no layout gets worse. On 7 test graphs, crossings fell 28% (vertical) and 26% (horizontal); two independent chains went from 8 crossings to 0. A 300-box patch lays out in about 1 s.

- **`prevent_overlaps` no longer stops with boxes still overlapping.** It counted a box as moved only when its net position changed. A box pushed right by one neighbour and back by another ended where it started, so the pass declared convergence. Every layout left overlaps this way: 88 overlapping pairs over 15 layouts × 8 random patches, now 0. If the pushes still oscillate after 50 sweeps, a final pass moves boxes down only, which always terminates.

- **`graph:hola` works on disconnected patches.** HOLA needs a connected graph: an isolated box raised `IndexError: map::at`, and a second component aborted the Python process from a C++ assertion. Each component is now laid out alone, and the components are packed left to right.

- **`graph:hola` and `graph:ogdf-*` keep their own spacing.** These engines place boxes from their real sizes, but every result was rescaled to a fixed span. Shrinking HOLA's output created overlaps the overlap pass could not clear (14 over 12 patches). Their output is now only moved to the margin; OGDF's pairwise distances are kept exactly.

- **`graph:sugiyama` lays out top to bottom.** graph-layout's Sugiyama put sources at the bottom despite its `top-to-bottom` default, so every cord ran upward. Its y axis is now flipped.

- **Object and message boxes are sized from their text.** Every box was 60-66 px wide, whatever it held. Width is now text width plus padding, using Arial's glyph widths, with at least 15 px per port. On 392 Max-written boxes this matches Max's own sizing with a 2 px median error. An explicit `patching_rect` is kept.

- **Every layout grows the window to show all boxes.** Only graph layouts did. On an 80-box patch, the other layouts left up to 57 boxes outside the 640×480 window, flagged by `lint` as `W-OFFCANVAS`.

- **`codebox`, `gen.codebox~` and `nodes` are no longer placed off-canvas.** Their curated default rects hold absolute coordinates, which `get_pos` read as fractions of the window, so all three landed on the window's bottom-right corner. Only values in (0, 1] are window anchors now, such as `ezdac~`'s bottom-left.

- `to_svg` wraps comment text to the box width, using the same glyph widths, and grows the box to fit.

## [0.4.1]

Two rect-handling bugs, both of which broke documented entry points on any patch that came off disk rather than out of a script.

### Fixed

- **Layout operations work on patches loaded from disk.** JSON has no tuple type, so every rect in a loaded patch arrived as a plain list, while `Box.patching_rect` is declared `Optional[Rect]` and read attribute-wise (`rect.y`) by the layout managers. Any layout call on a loaded patch therefore died with `AttributeError: 'list' object has no attribute 'y'` -- including the documented `py2max optimize <file>` CLI subcommand, which failed on every input file. `Patcher.from_dict` and `Box.from_dict` now restore rect-valued keys (`rect`, `patching_rect`, `presentation_rect`) to `Rect`.

  Round-trip fidelity is unaffected: `to_dict()` normalizes those keys back to plain lists, so the serialized form stays pure JSON and a load/save cycle still reproduces its input exactly. Only the three keys py2max actually interprets are touched; opaque passthrough props such as `client_rect`, `dstrect` and `storage_rect` are left alone.

- **`enforce_integer_coords()` no longer crashes on a `Rect`.** The rounding helper assigned to `rect.x`/`rect.y`/`rect.w`/`rect.h`, but `Rect` is a `NamedTuple` and immutable, so rounding any programmatically built patch with non-integer coordinates raised `AttributeError: can't set attribute`. A rounded rect is now rebuilt and assigned back, preserving the storage form (`Rect` in, `Rect` out; list in, list out).

## [0.4.0]

Two things dominate this release.

**js2max**: a JavaScript counterpart to py2max that runs *inside* an open Max patcher through the `v8` object, so a patch can build objects into itself and serialize itself back out. Its runtime ships in the wheel, so `p.add_v8_bridge()` and `p.save()` are all it takes. Confirmed end to end against Max, including a file js2max wrote being opened by Max.

**Typed box properties**: the Max property vocabulary reaches the emitted patch through `**kwds` no longer. `BoxProps` / `TextboxProps` mean a misspelled `bgcolour` or a wrongly-typed `fontsize` is rejected by mypy with a suggestion, where both previously shipped straight into the file.

The rest is nine fixes, several of them long-standing and silent -- comments written with their port counts backwards since the beginning, `to_dict()` returning an empty patcher depending on call order, and nulls reaching the patch one level down.

### New: js2max -- a JavaScript counterpart that builds patches inside Max

- **[`js2max/`](https://github.com/shakfu/py2max/tree/main/js2max) is a second front end to the `.maxpat` format**, in TypeScript, doing the one thing this package cannot: Max embeds a JavaScript engine, and `v8` ships in current Max, so a script runs *inside an open patcher* and builds into it directly. py2max writes files Max later opens; js2max builds into the patch that is already open, from the same description. It serializes the other way too, and a file it wrote has been opened in Max.

- **Nothing changes for Python users.** js2max adds no dependency -- its bundles are inert data, and nothing in py2max imports or executes them; the package keeps its zero runtime dependencies. It is a sibling directory with its own toolchain ([Bun](https://bun.sh)) and its own [CHANGELOG](https://github.com/shakfu/py2max/blob/main/js2max/CHANGELOG.md), where the detail lives. The two loadable bundles are committed, so a Max user needs no toolchain either.

- **The two packages share one description of the format, not two.** `js2max/src/objects.ts` is generated from py2max's maxref bundle by `scripts/gen_js2max_objects.py`, so the box class, port counts and outlet types of all 1098 known object classes come from one source; the Max version a written file declares is exported the same way, rather than restated. The verification patches under `js2max/max/` are generated by py2max itself (`scripts/gen_v8_harness.py`) -- the Python package emits a patch that loads the JavaScript bundle that builds objects from the format the Python package writes.

- `make js2max` builds it, `make js2max-check` typechecks it, runs its 236 tests, and fails if any generated file or committed bundle has drifted from its source. CI runs the latter.

- One py2max bug came back the other way: `add_comment` had its port counts backwards, found by serializing a py2max patch out of Max and diffing it against the original. See the `add_comment` entry in this release.

### New: the js2max runtime ships in the wheel; `add_v8_bridge()` writes it beside a patch

- The built JavaScript now lives at `py2max/data/js2max/` and ships as package data, so **`pip install py2max` is enough to use js2max**. Until now the bundles existed only in the source repository, which meant the feature was unreachable for everyone who installs from PyPI.

- `p.add_v8_bridge()` adds a `[v8 js2max.v8.js]` box and marks the patcher; `save()` then writes the runtime next to the patch, because Max resolves a bare filename through the folder holding it. A patcher that never asked for the bridge writes only itself, so an ordinary `save()` cannot leave a stray `.js` file behind, and `add_v8_bridge(bundle="my.js")` installs nothing -- naming your own file means you placed it. `py2max.js2max_runtime.path()` / `install()` are the direct API.

- **Shipping them together is a correctness guarantee, not a convenience.** `js2max/src/objects.ts` -- box classes, port counts and outlet types for 1098 object classes -- is generated from py2max's maxref bundle. A runtime built against one version of py2max and paired with another declares wrong port counts for whatever changed, and a box declaring a port it does not have silently loses the cord attached to it when Max opens the file. One artifact makes that skew impossible, and `tests/test_js2max_runtime.py` asserts the two agree rather than leaving it as an intention.

- No new dependency: the bundles are inert data, like the maxref bundle, and nothing in py2max imports or executes them. They add 160 KB to a wheel whose maxref data is already 1.0 MB. The build writes both copies (`js2max/max/` for Max, `py2max/data/js2max/` for the wheel) and `make js2max-check` fails if they differ, so the shipped runtime cannot lag the repository one.

- The single-file edition (`scripts/py2max.py`) cannot carry 160 KB of bundled JavaScript, so `js2max_runtime` is stubbed there as `layout="graph:*"` already is: `add_v8_bridge()` still builds the box, and saving raises `NotImplementedError` naming the full package -- unless you pass `bundle=` for a runtime you placed yourself, which works in both editions.

- Documented in [the js2max guide](https://github.com/shakfu/py2max/blob/main/docs/user_guide/js2max.md).

### New: box properties are typed -- a misspelled property is now an error, not a silent key

- Max box properties reached the emitted `.maxpat` through `**kwds: Any`, so `p.add_textbox("cycle~ 440", bgcolour=[0,0,0,1])` wrote `bgcolour` into the patch and `fontsize="twelve"` wrote a string where Max wants a number. Neither was caught by anything: `mypy --strict` passes on `Any`, and `validate_attrs=True` warns about unknown property *names* at runtime but says nothing about *types* and emits the key regardless.

- **`py2max/core/props.py` (generated) defines `BoxProps` / `TextboxProps`**, and `Box.__init__`, `add_textbox`, `add_message` and `add_comment` now accept `**kwds: Unpack[BoxProps]`. Under the `mypy --strict` this project already runs, a misspelled property is rejected *with a suggestion* (`did you mean "bgcolor", "bgcolor2", or "hbgcolor"?`), as are a wrongly-typed value and an explicit `None` for an optional property.

- Zero runtime cost and no new dependency: `Unpack` is imported under `if TYPE_CHECKING` with postponed annotations, so nothing is evaluated at runtime and the library keeps shipping zero runtime dependencies (verified by running the single-file build on a Python with no `typing_extensions` installed). `BoxProps` and `TextboxProps` are exported from the top level for callers annotating their own helpers.

- **Two TypedDicts rather than one, deliberately.** A TypedDict key that collides with a named parameter makes mypy report `Overlap between argument names and ** TypedDict items` **and then stop checking calls to that function altogether** -- a silent loss of coverage, which is the worst possible failure for a change whose entire purpose is coverage. `BoxProps` therefore omits `Box.__init__`'s five structural parameters and `TextboxProps` additionally omits `text`/`outlettype`/`comment`/`comment_pos`/`justify`; the narrower flows into the wider when kwds are forwarded. `tests/test_box_props.py::test_the_overlap_trap_is_absent` guards against a regression.

- **The 850-property vocabulary is generated from four sources** by `scripts/gen_box_props.py` (`make box-props`), but they are nowhere near equal partners. maxref attributes whose `save` meta-attribute is 1 -- exactly those Max persists into a file -- supply 830 names, 785 of them found nowhere else. A hand-written table adds 20 more and, more usefully, **retypes 7** that maxref declares too widely: the generator unions an attribute's type across every object declaring it, which is correct where the key genuinely differs but costs real checking on the handful users actually pass (`range` arrives as `Union[Sequence[float], Sequence[int], float, int]` and is pinned to `Sequence[Atom]`). Three keys are dropped for not being valid Python identifiers (`one/column`, `one/matrix`, `one/row`).

- **The other two sources contribute one name each -- and that is why they exist.** An AST scan of every keyword py2max itself passes to `Box(...)` adds `viewvisibility`: maxref documents `bpatcher` with 12 attributes and omits this one, which the library writes and Max accepts, so a maxref-only vocabulary would have rejected py2max's own output. A sweep of the repository's `.maxpat` fixtures adds `comment`. Both scans are cheap, and they are the only defence against maxref being incomplete, which it demonstrably is.

- The result is typed rather than nominally typed: of the 850 properties only five are bare `Any` (`comment`, `data`, `outlettype`, `patcher`, `viewvisibility`); the rest resolve to `int` (481), `Sequence[float]` (154), `str` (92), `float` (68) and small unions.

- **Known limitation:** the vocabulary is a flat union across all 1175 objects, and the median maxref attribute is declared by exactly one of them (the most widely shared, `bgcolor`, by 76). So `BoxProps` cannot tell that a property is invalid *for the maxclass it was passed to*: 547 of the 850 belong to a single object, and `p.add_textbox("cycle~ 440", activedialcolor=[1.0, 0.0, 0.0, 1.0])` type-checks cleanly and writes `activedialcolor` into the patch even though only `live.dial` declares it. Misspelled and wrongly-typed properties are rejected; real properties on the wrong object are not. Recorded in `TODO.md`.

- `add_floatparam` / `add_intparam` now pass `minimum`/`maximum` through `kwds_filter` instead of forwarding `None`, so an unset bound is absent from the patch rather than present as null.

- `tests/test_box_props.py` (13 tests) runs mypy in subprocesses to assert each failure mode is rejected and that correct usage still checks -- a static guarantee is not observable at runtime, so an ordinary assertion cannot see it. A staleness guard fails if the generated file drifts from its sources.

- Those subprocesses pass `--no-color-output`. mypy honours a `FORCE_COLOR` inherited from the developer's shell, and the assertions match on message text, so without it the tests failed for anyone who has it set -- and `test_the_overlap_trap_is_absent`, which asserts a fragment is *absent*, would instead have passed for the wrong reason.

### New: `scripts/py2max.py` is now generated, not hand-maintained

- `scripts/py2max.py` -- the single-file edition -- is now produced by `scripts/build_single_file.py` (`make single-file`) instead of being maintained by hand. It amalgamates the core object model, the grid/flow/columnar/matrix layout managers, `lint()`, connection and attribute validation, `.amxd` read/write and SVG export into one module, with an offline maxref table embedded (port types, method names and attribute names for all 1175 objects, compressed to ~30 KB; the ~8 MB of documentation prose is dropped, so `Box.help()` returns a pointer to the full package while `get_info()` still returns structured data). Graph layouts (`layout="graph:*"`), the CLI and the SQLite maxref database are excluded; `layout="graph:*"` raises `NotImplementedError` naming the package to install.

- **Why:** the hand-maintained version had drifted five releases behind and carried four real defects, including one that broke *every* edit-after-load (`width` read `self.rect.w`, but a loaded patch keeps `rect` as a plain JSON list) and the operator-precedence bug in `add_coll`/`add_dict`/`add_table` that discarded a caller-supplied `text`. Nothing in the repo imported it, so no test caught any of it. Generating the file makes drift structurally impossible: the single file now *is* the package's own code.

- `tests/test_single_file.py` asserts equivalence rather than mere importability: 13 patch builders (layouts, containers, subpatchers, semantic ids, editing, theming) are built with both implementations and their emitted JSON must match exactly, plus per-object agreement on port counts, validation verdicts and messages, `MAXCLASS_DEFAULTS`, object coverage, lint findings and SVG output. A staleness guard runs the generator with `--check` and fails if the committed file differs from a fresh build, so a stale copy can no longer rot unnoticed.

- The generator refuses to emit a broken file: it fails on top-level name collisions between amalgamated modules, and on any undefined name left behind when included code calls into an excluded module (which is how the missing SVG exporter was caught). Builds are byte-reproducible (the gzip header's timestamp is zeroed), so the staleness check is meaningful.

### Fixed: `add_comment` had its port counts backwards

- A comment box takes a `set` message and emits nothing -- 1 inlet, 0 outlets. `add_comment` passed neither to `Box`, so the constructor's defaults applied and produced 0 inlets and 1 outlet on every comment py2max has ever written.

- **Found by round-tripping a py2max patch through Max**: js2max serialized a patcher back to a `.maxpat`, and diffing it against the py2max original showed Max had rewritten the values on save. Max is the authority, and it disagreed.

- Related, in the generated js2max object table: `Box.__init__` defaults `numoutlets` to 1, and for the **73 objects maxref does not state it** that default is simply wrong -- `print` came out with an outlet it does not have. The table now reads maxref directly and omits a count maxref is silent about, since Max derives ports from the instantiated object anyway.

### Fixed: `to_dict()` returned an empty patcher until something else rendered

- `p.to_dict()["patcher"]["boxes"]` was empty on a patcher full of boxes, and stayed empty until `to_json()` or `save()` happened to call `render()` -- after which the *same call on the same object* started returning them. Order-dependent, and silent: a test asserting over `to_dict()` examined an empty patcher and passed for the wrong reason, which is how it was found.

- **`to_dict()` now renders on its own behalf.** Renaming it was the alternative, and would have preserved the trap under a new name across 104 call sites; rendering also removes the asymmetry with `Box.to_dict()`, which has always returned a populated box with no preparation required. `to_json()` no longer renders separately, since `to_dict()` does it.

- **`render()` is now idempotent**, which the above requires -- `save_as()` renders for its own log line and `to_dict()` renders again underneath it. `self.boxes` was *appended* to while `self.lines` was rebuilt, so a second render duplicated every box and no line. That path is reachable only through `reset_on_render=False`, which nothing in the repository passes, so the asymmetry had never bitten; it made rendering order-dependent in exactly the way `to_dict()` was.

- `tests/test_serialization.py` (11 tests) pins both properties: that `to_dict()` is self-sufficient and repeatable, and that rendering, saving or serializing more than once cannot duplicate a box -- including for subpatchers, whose contents render one level down.

### Fixed: box port counts -- explicit zeros, and subpatchers that track their contents

- `Box.__init__` used `numoutlets or 1` / `numinlets or 0`, so an explicit `numoutlets=0` was silently promoted to 1: an object deliberately created with no outlets still claimed one, and could therefore be used as a connection source. Both now use `x if x is not None else default`, so a meaningful 0 survives. (The `numinlets` line was not actually defective -- its default is already 0 -- but is spelled the same way for clarity.)

- **A subpatcher box now declares as many ports as it really has.** `inlet` / `outlet` objects are normally added to a nested patcher *after* the subpatcher box exists, so the counts fixed at construction went stale, and Max renders a box's declared count -- a `p sub` holding three `outlet` objects but declaring one emitted a patch whose other two outlets could not be connected. `Box.render()` now syncs the counts (and `outlettype`) from the nested patcher's `inlet`/`outlet` objects, reusing the same derivation `lint()` already used to report the discrepancy.

- The sync only overrides a dimension it actually counted objects for, because a nested patcher can hold I/O that this cannot interpret: `gen~` and `rnbo~` declare theirs with `in`/`out` objects, and an empty subpatcher is a stub the caller has yet to fill. Zeroing those boxes' ports would be worse than keeping the constructed default, so they are left alone.

- `add_subpatcher` now states its port defaults (1 inlet, 1 outlet) explicitly instead of passing a falsy `0` and relying on `Box.__init__` to promote it -- which is what the previous `numoutlets or 0` did in practice. This keeps `gen~`/`rnbo~` boxes, which are created through this path, exactly as before.

- Regression tests in `tests/test_subpatch.py` cover all four cases: explicit zeros, port tracking, empty-subpatcher defaults, and `gen~`/`rnbo~` ports surviving.

### Fixed: nulls no longer reach the patch -- `_remove_none_entries` recurses

- `Box._remove_none_entries` dropped None-valued keys only at the top level, so anything one level down survived. `add_intparam` writes `parameter_mmax` unconditionally, which meant an unset maximum shipped as `"parameter_mmax": null` inside `saved_attribute_attributes` -- and Max distinguishes an absent key from a null one. (`add_floatparam` omits the key entirely; the asymmetry was the tell, and the method's own `TODO: make recursive` was the same symptom.) Fixed by making the scrub recursive rather than special-casing the key, which closes the class instead of the instance.

- Lists are walked but **not** filtered: a None *element* is positional -- an `outlettype` slot, say -- so dropping it would change the arity. Tuples are left alone so `Rect`, a NamedTuple, survives as itself. Loading is unaffected, since `Box.from_dict` bypasses `__init__` entirely.

- `tests/test_param.py` now asserts that a representative patch contains no nulls at any depth. It reads back `to_json()` rather than `to_dict()`, because only the former renders the boxes -- asserting over `to_dict()` inspects an empty patcher and passes for the wrong reason. That trap is recorded in `TODO.md`.

### Fixed: `add()` raised `TypeError` when a keyword named the target's own parameter

- `Patcher.add()` derives the first argument of its target method from the value it was handed (the text tail, the number) and then forwards `**kwds` to the same call, so a caller naming that parameter passed it twice: `p.add("cycle~ 440", text="saw~ 220")`, `p.add(5, initial=3)` and `p.add("coll x", name="y")` all failed with `got multiple values for argument`. An explicit keyword now wins over the derived value.

- **This was a family, not a list of cases.** The `_maxclass_methods` branch fills *every* specialized method's first parameter positionally, so `add_coll(name=)`, `add_dict(name=)`, `add_table(name=)`, `add_itable(name=)`, `add_umenu(prefix=)`, `add_bpatcher(name=)`, `add_message(text=)` and `add_comment(text=)` collided as well, alongside `add_textbox(text=)`, `add_subpatcher(text=)`, `add_gen_codebox(code=)`, `add_rnbo(text=)` and `add_floatparam`/`add_intparam`'s `initial=`. A single `_dispatch` helper now applies one rule at every branch, and finds the parameter name by introspection rather than from a table, so adding an entry to `Patcher._maxclass_methods` cannot silently reintroduce the collision. The test drives off that table for the same reason.

- **`.add(<number>, name=...)` no longer leaks a stray `name` property into the patch.** The keyword names the *parameter* (it becomes `parameter_longname`), but it was read without being removed from `**kwds`, so it was also emitted as a box property. The positional form, `.add(1.5, "freq")`, is unchanged and still wins over a `name=` keyword.

- **Fixed alongside: `add_umenu()` crashed unless `items` was given** -- `TypeError: object of type 'NoneType' has no len()` -- despite the parameter being optional, which also meant `p.add("umenu")` had never worked. The `cast(List[str], items)` masking the `Optional` from mypy was the tell.

### Fixed: `MaxRefDB.search()` treated `%` and `_` as wildcards

- The query was interpolated into a `LIKE` pattern unescaped, so SQL metacharacters in a search term were executed rather than matched. `search("%")` returned the entire database (1175 objects), `search("_")` likewise, and `search("gain_")` returned 16 unrelated objects because `_` matches any single character. Since Max object names routinely contain `_` (`jit_kernel`), this was reachable in ordinary use. The term is now escaped and the clause declares `ESCAPE '\'`.

- **`search()` with no recognized field now raises `ValueError`** instead of building `WHERE  ORDER BY` and failing inside sqlite with `OperationalError: near "ORDER": syntax error`. The recognized set is exposed as `MaxRefDB.SEARCHABLE_FIELDS`.

### Fixed: matrix layout fragmented a signal chain when boxes were added in reverse order

- `MatrixLayoutManager` treated any object with *at most one* input as the start of a signal chain, which makes every mid-chain object a chain start. A chain stops as soon as it reaches an object another chain already claimed, so whichever mid-chain object came first in iteration order consumed the tail and stranded the real source: `cycle~ -> gain~ -> ezdac~` was detected as **three** chains -- and therefore laid out as three matrix columns -- purely because the boxes were added in reverse signal order. A chain start is now an object with no inputs at all.

- The recorded symptom for this was "fix cycle handling", but cycles were never the defect: pure cycles, cycles with an external feeder, and self-loops all traced correctly before and after. Regression tests in `tests/test_layout_matrix.py` cover creation order, parallel chains meeting at a shared sink, all three cycle shapes, and disconnected objects.

### Fixed: importing py2max no longer logs, nor hijacks the host's logging

- **`import py2max` is now silent.** DEBUG-level logging was previously the shipped default (`log.py`: `DEBUG = getenv("DEBUG", default=True)`), so simply constructing a `Patcher` printed internal diagnostics to the console. Logging is now opt-in.

- **Breaking (bad default removed): the library no longer calls `logging.basicConfig(..., force=True)` at import.** That call replaced the host application's logging configuration -- handlers, format and level -- as a side effect of importing py2max. A program that configured `basicConfig(format="APP: %(message)s")` and then imported py2max silently lost its own format. The `py2max` logger now carries a `NullHandler` and nothing else is touched, which is the standard way for a library to participate in logging without imposing any.

- **New `py2max.setup_logging(level=..., color=..., log_file=...)`** opts in to py2max's colored console output. It attaches handlers to the `py2max` logger only, never to root, and is idempotent (repeat calls replace their own handlers rather than stacking duplicates). It deliberately leaves `propagate` alone: disabling it would be a global side effect that silently blinds anything capturing py2max records through an ancestor logger, including pytest's `caplog`.

- **Env vars are namespaced and default off:** `PY2MAX_DEBUG=1` (was the bare, extremely common `DEBUG`, which meant any unrelated `DEBUG=1` in the environment turned py2max verbose), plus `PY2MAX_LOG_LEVEL`, `PY2MAX_LOG_FILE` and `PY2MAX_COLOR`. Setting any of the first three enables logging at import; an explicit `PY2MAX_DEBUG=0` stays silent.

- **The CLI, being an application rather than a library, now configures logging explicitly** and gained `-v`/`-vv` (INFO/DEBUG) and `-q` flags. It previously got its output purely as a side effect of importing the package.

- `config()` is retained as a no-op alias of `get_logger()` for backwards compatibility.

- `tests/test_logging.py` covers all of it, using subprocesses for the import-time behaviour that cannot be re-tested in an already-imported module. A `tests/conftest.py` fixture now snapshots and restores the `py2max` logger around every test: `setup_logging()` mutates process-global state, and without isolation a CLI test's configuration made `caplog` blind in a later lint test -- a failure that passed in isolation and only appeared in the full run.

### Fixed: the maxref cache no longer prints to stderr

- Building the one-time object cache announced itself with four `print(..., file=sys.stderr)` calls. A library does not get to decide whether that is visible or where it goes; it is now logged at INFO on the `py2max` logger, so `py2max.setup_logging("INFO")` shows it and the default stays silent. The CLI still prints -- it is an application, and its output is the product.

### Notes for upgraders

No API was removed and no call signature changed, but four things behave differently enough to mention.

- **Every comment box changes shape.** `add_comment` wrote 0 inlets and 1 outlet; a comment has 1 and 0. Regenerating a patch that contains comments produces a different -- correct -- file, and Max was silently rewriting the values on save anyway.

- **`to_dict()` renders**, so it returns the patcher as it stands rather than as it stood after whatever last rendered it. It previously returned an empty patcher until something else called `render()`. If you were calling `render()` first, you no longer need to; if you were relying on the empty result, you were relying on a bug.

- **`render()` is idempotent.** `reset_on_render=False` no longer accumulates boxes across renders. It also never accumulated *lines*, so what it did before was not coherent.

- **`save()` may now write a second file** -- but only for a patcher that called `add_v8_bridge()`, which is new in this release. Nothing that worked before writes anything extra.

Typed box properties are a static change: `mypy --strict` will now reject a misspelled or wrongly-typed property that it previously accepted. That is the point of them, and nothing changes at runtime.

## [0.3.6]

### Removed: incremental layout; `optimize_layout()` is batch-only again

- `Patcher.optimize_layout()` no longer takes the `changed_objects` parameter added in 0.3.5 -- it takes no arguments and always performs a full, whole-patch layout. The incremental machinery in the layout managers was removed with it: `LayoutManager.should_use_incremental`, `get_affected_objects`, `get_connected_objects`, `_incremental_layout`, `_find_non_overlapping_position`, and the `INCREMENTAL_THRESHOLD` constant (`layout/base.py`); the `optimize_layout(changed_objects)` overrides in `layout/grid.py` and `layout/flow.py` (they now implement `_full_layout` and inherit the batch entry point, with flow's `<2 objects` guard moved into `_full_layout`); and `layout/matrix.py`'s override (now `_full_layout`, with `ColumnarLayoutManager` inheriting it).

- **Rationale (scope split):** py2max owns *batch* layout -- arranging a whole patch once, typically at the end of programmatic creation. Interactive, per-edit ("live") relayout belongs to the editor that owns the editing session (`py2max-server`), which handles it client-side. The incremental path existed only to serve that live case and was never exercised by a batch caller (batch `optimize_layout()` always passed `changed_objects=None`), so it was dead weight in the library. This reverses the 0.3.5 change, which had added the parameter as a prerequisite for a server-side auto-layout approach that was subsequently dropped.

- **Breaking:** calling `optimize_layout()` with an argument (e.g. `optimize_layout({obj.id})`) now raises `TypeError`; drop the argument. The `test_optimize_layout_forwards_changed_objects` / `..._incremental_leaves_untouched_objects_fixed` regression tests were replaced by `test_optimize_layout_is_batch_only`.

## [0.3.5]

### Fixed: `Patcher.optimize_layout()` now reaches the incremental layout path

- `Patcher.optimize_layout()` gained an optional `changed_objects: Optional[Set[str]]` parameter and forwards it to the layout manager. It previously called the manager with no arguments, silently discarding any change set, so the incremental layout engine (`layout/base.py` `optimize_layout(changed_objects)` / `should_use_incremental` / `_incremental_layout`) was unreachable through the public API -- every call forced a full relayout. Passing a set of object IDs now lets managers that support it (grid, flow) reposition only those objects and their patchline neighbours; `None` (the default) preserves the previous full-relayout behaviour, so the change is backward compatible. Matrix/columnar managers still recompute in full (they ignore the argument by design). This is the core prerequisite for server-side auto-layout, which lives in `py2max-server`.

## [0.3.4]

### New: Param docking in layouts

- `Patcher(..., param_placement=True)` docks value/UI "param" objects (`flonum`, `number`, `message`, `toggle`, `slider`, `dial`, `live.*`) next to the single object they drive, instead of spreading them through the signal graph. During `optimize_layout()`, a param whose outgoing connections all go to one non-param target is placed perpendicular to the signal flow -- above the target for a horizontal flow, to its left for a vertical flow (and to the right / below when the flow hugs that edge) -- ordered by, and for a lone param aligned to, the inlet it feeds, then de-overlapped. Works across every built-in layout (grid, flow, columnar, matrix). Off by default; a control that fans out to more than one object is left in the flow. Implemented as `LayoutManager.place_params()`.

### New: Patch linting and message-type-aware connection validation

- Added `Patcher.lint()` (and the `py2max.lint` module: `lint()`, `Finding`) -- a patch-level health check returning structured findings with a `severity`, a `code`, and object/connection references. It covers invalid connections, out-of-range outlet/inlet indices, orphaned patchlines, duplicate IDs, overlapping objects, off-canvas objects, and unknown object classes.

- **Linting runs automatically on `save()`**: error-severity findings (bad connections, out-of-range ports, orphaned lines, duplicate IDs) are logged. Pass `Patcher(strict=True)` to raise `InvalidPatchError` on any error instead. Layout warnings (overlaps / off-canvas / unknown objects) are left to an explicit `lint()` or `py2max validate` to keep normal saves quiet. This is on by default and non-breaking -- saves still succeed unless `strict=True`.

- Connection validation is now **message-type aware and bidirectional**. The previous check only rejected a signal outlet wired into a non-signal inlet; it now also catches a control outlet (a bang from `metro` / `loadbang` / `button`) wired into an oscillator's signal inlet -- e.g. `metro -> cycle~`, which Max rejects. The rules are deliberately conservative (ambiguous cases and maxref-unknown objects are allowed) so on-by-default checking never rejects a valid patch; notably a bang into `adsr~` (a legitimate envelope trigger) is *not* flagged.

- Port typing is now modeled in `py2max/maxref/porttypes.py`, normalizing maxref's placeholder control types (`OUTLET_TYPE` / `INLET_TYPE`) into message kinds, and resolving **argument-dependent port counts** that maxref reports as the arg-less default -- both value-scaled (`limi~ 2` -> 2 in/out) and arg-count-scaled (`select a b c` -> 4 outlets, `route`, `pack`/`unpack`, `selector~`/`switch`) -- plus curated overrides for the handful of objects maxref mis-types.

- `py2max validate` (CLI) now reports the full lint result -- errors and warnings with codes -- and exits non-zero on any error.

- A corpus test re-lints every shipped layout example patch and fails on any error, so Max-invalid wiring can no longer ship unnoticed.

- Subpatchers are handled: a subpatcher/bpatcher box's inlet/outlet count is derived from the `inlet` / `outlet` objects it contains (not the maxref default), and `lint()` recurses into nested patchers -- findings inside a subpatcher are reported path-qualified (e.g. `sub-box-id/obj-1`).

- Inlet acceptance is now derived from each object's `<methodlist>` -- its real message vocabulary in Max's own docs -- rather than the placeholder inlet `type` (Cycling '74 ships `INLET_TYPE`/`OUTLET_TYPE` for control ports, so the type attribute alone is useless). This is what distinguishes a bang into `cycle~` (no `bang` method -> rejected) from a bang into `adsr~` (has an `anything` wildcard method -> allowed), replacing hand-curation with data that generalizes to all ~1050 objects that carry method lists. The shipped `bundle.json.gz` was regenerated so no-Max users get the same data (a `test_bundle_method_data_quality` guard prevents a future regeneration from dropping it).

## [0.3.3]

### Removed: `serve` and `repl` CLI subcommands

- The `py2max serve` and `py2max repl` subcommands -- thin stubs that only pointed at the separate `py2max-server` package since v0.3.0 -- have been removed. The interactive live editor and remote REPL still live in `py2max-server` (`pip install py2max-server`).

### Fixed: Graph layouts (`graph:*`) are overlap-free and open on-screen

- `GraphLayoutManager` now runs the dimension-aware overlap sweep (`prevent_overlaps`) after placement, so constraint/force engines no longer leave large UI objects (e.g. `scope~` at 130x130) overlapping their neighbours -- matching the guarantee the grid/flow managers already gave.

- The patcher window is grown to enclose the laid-out graph plus a margin, so `optimize_layout()` output opens with the whole graph visible instead of spilling past the default 640x480 canvas (the window never shrinks below the default).

### Fixed: Clustered grid layout squashed object sizes

- The connection-aware clustering path of `GridLayoutManager` (`cluster_connected=True`) still wrote the manager's uniform 66x22 size back onto every clustered object, squashing UI objects (`scope~`, `ezdac~`, `dial`, ...) to text-box size. It now preserves each object's real width/height, matching the already-fixed non-clustered path.

### Fixed: Example patches use valid Max connections

- The layout example scripts (`tests/examples/layout/`) and matrix-layout tests wired control objects (`metro`, `loadbang`) straight into oscillator signal inlets, which Max rejects ("error connecting outlet ... to ... inlet"). They now use the correct idiom -- a float number box sets the oscillator frequency, `metro` triggers envelopes, and envelopes modulate amplitude through a `*~` VCA -- so the generated demo patches load cleanly.

### New: `kwds_filter` utility

- Added `py2max.utils.kwds_filter(kwds, **elems)`: returns `kwds` merged with the `elems` whose value is not `None` (legitimate falsy values such as `0` / `""` are kept, and the input is not mutated). Lets a method keep an optional parameter in its signature but omit it from the forwarded `**kwds` when the caller leaves it unset.

### Improved: Build and test-output hygiene

- Coverage HTML now writes to `build/coverage-html` and the test suite writes its artifacts under `build/test-output/` -- both within the git-ignored `build/` tree -- instead of a tracked `outputs/` directory. A new `make test-outputs` target writes all test artifacts flat into `build/test-outputs/` for quick inspection.

## [0.3.2]

### New: Patch editing and removal API

- Loading a patch (`Patcher.from_dict` / `load`) now restores all ID-generation state -- object, node, edge, and semantic-ID counters -- so `add_*` calls made after a load no longer collide with existing object IDs. This fixes the headline "edit an existing patch" round-trip, which previously emitted duplicate IDs on the first post-load add.

- Added a removal / editing API with referential-integrity cleanup: `remove_line` / `disconnect`, `remove_box` / `remove`, and `replace`. Removing a box also prunes its dangling patchlines and clears the associated node/edge/index bookkeeping, so no orphaned lines or stale IDs are left behind.

### New: Graph-layout engines as layout managers

- Three optional graph-layout backends -- HOLA (`hola-graph`), COLA plus force-directed / geometric layouts (`graph-layout`), and OGDF's layered / force-directed / planar layouts (`ogdf-py`) -- are now selectable as first-class layout managers via `layout="graph:<algo>"` (e.g. `graph:hola`, `graph:cola`, `graph:ogdf-sugiyama`). Because these algorithms need the whole graph, positions are applied on `optimize_layout()` rather than as each box is added, and each box's width/height is preserved so UI objects are not squashed. Eleven algorithms are available: `hola`, `cola`, `sugiyama`, `fruchterman-reingold`, `kamada-kawai`, `spectral`, `circular`, `shell`, `ogdf-sugiyama`, `ogdf-fmmm`, `ogdf-planarization`.

- The engines are lazy-imported inside the manager, so `import py2max` still pulls **zero runtime dependencies**; a missing backend raises a clear error naming the package to install. Install with `pip install "py2max[graph]"` -- the `graph` extra now also bundles `hola-graph` alongside `graph-layout` and `ogdf-py`. Implemented as `GraphLayoutManager` in `py2max/layout/external.py`.

### New: Layout gallery generator and docs page

- `scripts/gen_layout_gallery.py` (run via `make gallery`) renders every supported graph layout over one shared sample patch to transparent SVGs under `docs/assets/imgs/`, using py2max's own SVG exporter so the results are directly comparable. Backends that are not installed are skipped rather than failing the run.

- A new published **Layout Gallery** page (`docs/user_guide/layout_gallery.md`, linked in the User Guide navigation) shows the rendered layouts and documents the `graph:<algo>` layout-manager API. The older networkx / graphviz / tsmpy experiments were dropped in favor of the three maintained backends.

- The generator also renders py2max's **built-in** managers (grid, flow, columnar, matrix) via `optimize_layout()` -- no external dependencies -- and the **Layout Managers** guide (`docs/user_guide/layout_managers.md`) now embeds these as inline visuals so each layout strategy can be seen, not just described.

### Fixed: Generation correctness

- `add_coll` / `add_dict` / `add_table` no longer discard a caller-supplied `text` argument when `name` is `None` (an operator-precedence bug that let the fallback string win).

- `add_beap` strips the `.maxpat` suffix correctly; previously `rstrip(".maxpat")` could truncate names such as `drum.maxpat` down to `dru`.

- Parallel patchlines between the same source and destination now receive incrementing `order` values, so they spread apart in Max instead of overlapping.

- Comments created with `comment=` are emitted on every save path (`save_as`, `to_json`, `to_dict`), not only `save()` / `optimize_layout()`.

- Hand-typed objects that are not in the built-in defaults now get one outlet instead of zero, so they can act as a connection source.

- Load/save round-trip no longer injects `autosave` / `dependency_cache` defaults into nested subpatchers the source patch did not have; patches containing subpatchers now round-trip faithfully.

### Fixed: Layout managers

- `layout="columnar"` now works; it previously raised `NotImplementedError` despite being documented.

- Layout optimizers preserve each object's real width and height. UI objects (`scope~`, `dial`, `slider`, `function`, `live.*`, comments) are no longer squashed to text-box size by `optimize_layout()`.

- The managers now share a single directed-graph model (`PatchGraph`) rather than re-deriving adjacency from patchlines in each manager, and object classification no longer carries contradictory category assignments (its context inference uses maxref signal typing with word-boundary matching).

### Improved: maxref bundle loading (lazy and thread-safe)

- In bundle mode (no local Max install), the shipped catalog is no longer eagerly materialized into the cache on first access. The name-to-source map still loads once, but each object is now built from the in-memory bundle on demand, so a single-object query no longer constructs all ~1175 entries. A bundle object whose cache slot is empty is re-materialized from the bundle rather than returning nothing.

- The process-wide maxref cache is now thread-safe: an `RLock` guards the lazy refdict / category-map initialization and cache population, so concurrent `Box.help()` / validation lookups no longer race on first load or mutate the cache unsafely.

### Fixed: maxref outlet digests and parser robustness

- Outlet `<digest>` text is now extracted symmetrically with inlets. A condition bug previously required the `<outlet>` element to have leading text and then stored that text instead of the digest, so outlet descriptions were dropped for almost every object (~2000 digests across ~1093 objects). `Box.help()` / `get_info()` now report outlet descriptions. The shipped offline `bundle.json.gz` was regenerated so bundle-mode users (Linux/Windows/no-Max) get the corrected data.

- A raw `&` in reference prose no longer drops the whole object on parse. Ampersands that do not begin a valid XML entity are escaped before parsing, hardening against `.maxref.xml` markup variations across Max versions (valid entities like `&amp;`, `&quot;`, `&#181;` are left intact).

### Improved: Cross-platform maxref discovery

- Reference-page resolution now honors the `PY2MAX_MAX_REFPAGES` environment override on all platforms and auto-discovers a Windows `refpages` directory, so Windows users with Max installed read live reference data instead of always falling back to the bundled snapshot. A wheel-build test now asserts the offline `bundle.json.gz` actually ships in the built artifact.

### Improved: SVG preview fidelity

- The SVG exporter (`Patcher.to_svg` / `py2max preview`) now renders a more faithful preview instead of a uniform grey schematic:

  - **Box colors are honored.** Colors set via `Box.set_color` / `apply_theme` (`bgcolor`, `bordercolor`, `textcolor`) are drawn, converted from Max's `[r, g, b, a]` floats to CSS.

  - **UI objects get recognizable affordances** rather than an identical rectangle: message boxes draw the right-edge flag notch, `toggle` an X, `button` a circle, number boxes (`flonum` / `number`) the left triangle marker, `dial` a circle with a pointer, and `slider` a thumb bar.

  - **Ports resolve from the box's own `numinlets` / `numoutlets`** (what is written to the `.maxpat`) rather than a maxref lookup. Ports therefore render correctly for objects maxref does not know and without a Max install, and patchline endpoints line up with the ports they connect to (both use the same counts).

- `export_svg_string` now builds the document in memory instead of round-tripping through a temporary file.

### Fixed: Layout classification and overlap resolution

- Object classification (matrix / columnar layouts) is now factored into a clear precedence -- curated functional intent, then maxref signal typing for the unknown audio tail, then name patterns -- with the rationale documented. Curated sets must win because functional categories do not map to raw signal I/O (even `cycle~` exposes a signal inlet, so signal typing alone would call it a processor; `adc~` is an input though it is a signal source). The dead, never-effective `_refine_column_assignments_by_flow` no-op and its call site were removed.

- `LayoutManager.prevent_overlaps` now converges. The previous version cached each object's rect before mutating it (so pushes stopped accumulating) and clamped boxes back inside the canvas (re-introducing the overlaps it had just removed), leaving dense layouts overlapping at the 50-iteration cap. It is replaced with a monotone sweep that pushes each object clear of already-placed ones along the axis of least penetration; it converges in a few passes, early-exits when nothing overlaps, and preserves each object's real size.

### Improved: Patch transformers

- `run_pipeline` now delegates to `compose`, removing a duplicated apply loop and giving the previously-unused (but exported) `compose` helper a real use.

- The `add-comment` transformer's position is now reachable from the CLI: prefix the value with `above|below|left|right:` to place the comment (e.g. `--apply "add-comment=below:tempo"`), defaulting to `above`. A leading token that is not a position is kept as comment text, so `"note: hi"` is left intact.

- Added two transformers backed by existing APIs: `apply-theme` (apply a named color theme -- `light` / `dark` / `blue` / `high-contrast`) and `scale-positions` (scale every object's x/y position by a factor, sizes unchanged).

### Fixed: Converters module cleanup

- Importing `py2max.export.converters` no longer constructs a `Patcher` as an import-time side effect (which pulled in maxref, layout, etc.). The default-attribute set is now computed lazily on first use and cached. Also removed a dead `_infer_category` helper and an unreachable `NotImplementedError` guard (the caller strips subpatcher dicts before that path).

### Removed: Honest CLI help for the moved `serve` / `repl` subcommands

- The `serve` and `repl` subcommands (whose implementations moved to `py2max-server` in 0.3.0) no longer advertise themselves as live in `--help`; they now removed.

### Removed: MaxRefDB deprecated alias methods

- Removed 12 long-deprecated `MaxRefDB` aliases in favor of the canonical API: `populate_from_maxref` / `populate_all_*` -> `populate([category=...])`, `search_objects` -> `search`, `get_objects_by_category` -> `by_category`, `get_all_categories` -> `.categories`, `get_object_count` -> `.count`, and `export_to_json` / `import_from_json` -> `export` / `load`. The database module is already off the import path (lazily loaded, stdlib-only), so this only trims its API surface. Callers, tests, and docs were updated to the canonical names.

- While updating the SQLite demo scripts, also fixed two pre-existing broken examples: `from py2max import MaxRefDB` (correct: `from py2max.maxref import MaxRefDB`) and `create_database(...)` used as a free function (it is `MaxRefDB.create_database(...)`). Both `tests/examples/db/` scripts now run.

### Removed: Obsolete layout experiments and vendored editor assets

- Deleted the old graph-layout experiment tests (`tests/test_layout_hola{1,2,3}`, `test_layout_hola_graph`, `test_layout_networkx{1,2}`, `test_layout_nx_graphviz`, `test_layout_nx_orthogonal`, `test_layout_nx_tsmpy`). They exercised backends that are no longer supported (raw adaptagrams, networkx, pygraphviz, tsmpy) or duplicated the new `GraphLayoutManager` coverage, and only ever skipped. The maintained path is covered by `tests/test_layout_graph_manager.py`.

- Removed the vendored browser libraries under `docs/js/` (SVG.js, WebCola, D3) -- reference copies for the interactive editor that moved to the separate `py2max-server` package in 0.3.0 -- and the stale Sphinx build output under `docs/build/` that predated the MkDocs migration and was being copied into the published site.

- Pruned 30 obsolete design notes from the `docs/notes/` dev journal (REPL, SSE/WebSocket live-preview server, and interactive SVG-editor implementation notes), all for features that moved to `py2max-server`. The 13 still-relevant library/journal notes were kept.

## [0.3.1]

### New: Standalone `gen.codebox~` Support

- `Patcher.add_gen_codebox(code)` adds a self-contained `gen.codebox~` object -- a complete gen patch in a single box that lives directly in a regular Max patcher, distinct from the inner `codebox~` (emitted by `add_codebox`) that belongs inside a `gen~`/`rnbo~` subpatcher. This is the form emitted by gen transpilers. Code newlines are normalized to CRLF as Max expects, and `fontname`/`fontsize` default to the monospaced gen style.

- Inlet/outlet counts are derived automatically from the code (the highest `inN` / `outN` references, floor of 1), matching gen's dynamic-I/O semantics. Explicit `numinlets` / `numoutlets` still override.

- Available via the `add()` string shortcut too: `p.add("gen.codebox~ out1 = in1 * 0.5;")`. The shortcut suits single-line / `;`-terminated code; pass multi-line source to `add_gen_codebox()` directly.

- Connection validation for `gen.codebox~` (and `codebox` / `codebox~`) now bound-checks against the box's own declared inlet/outlet counts rather than the static `.maxref.xml` entry, since codebox I/O is code-dependent. This both allows valid connections to/from wider codeboxes (e.g. from a second outlet) and rejects genuinely out-of-range ones.

## [0.3.0]

### Removed: Interactive Server Split Into `py2max-server` (breaking)

The browser-based live editor and remote REPL have moved to a separate companion package, [`py2max-server`](https://github.com/shakfu/py2max-server), so the core library stays small, offline, and dependency-free.

- Removed `Patcher.serve()` and the `py2max serve` / `py2max repl` CLI commands; those CLI subcommands now print a pointer to `py2max-server`.

- Removed the `[server]` optional-dependency extra (`websockets`, `ptpython`) and the bundled browser assets (`py2max/static/`).

- Install the server features with `pip install py2max-server` and use `py2max-server serve <patch>` / `py2max-server repl …`. The remote REPL now requires token authentication (passed via `--token` or `PY2MAX_REPL_TOKEN`).

### New: `Patcher.encapsulate()`

- `Patcher.encapsulate(boxes, text="p sub")` wraps a selection of boxes into a subpatcher, auto-generating `inlet`/`outlet` objects for any connections that cross the selection boundary and rewiring the parent through the new subpatcher box. Connections wholly inside the selection move into the subpatcher; connections wholly outside it are untouched. Ports are de-duplicated by source, matching how patches are built by hand. Returns the new subpatcher `Box`.

### New: Preset / `pattrstorage` Scaffolding

- `Patcher.add_pattrstorage(name)`, `Patcher.add_autopattr()`, and `Patcher.add_preset_system(name)` (which adds both and wires `autopattr` -> `pattrstorage`) scaffold a Max preset system. Any object with a scripting name (`varname`) or `parameter_enable=1` participates.

- `Patcher.enable_parameter(box, longname, shortname="", ptype=0, initial=None)` turns an existing UI box into a Max parameter (sets `parameter_enable` and the `saved_attribute_attributes`), so it participates in presets and, in a Max for Live device, appears as an automatable parameter.

### New: Keyword-Attribute Validation (`validate_attrs`)

- `Patcher(validate_attrs=True)` warns (`UserWarning`) when an object is given a keyword that is not a known attribute for its Max class -- catching typos like `inital=` for `initial=`. The known set is the object's maxref attributes plus a universal box-attribute whitelist; objects with no maxref entry are skipped. Off by default and warn-only, so it never changes generated output.

### New: Multichannel (`mc.`) / Polyphony Helpers

- `Patcher.add_mc(text, chans=None)` adds a multichannel object, prefixing `mc.` and appending `@chans` (e.g. `add_mc("cycle~ 440", chans=4)` -> `mc.cycle~ 440 @chans 4`).

- `Patcher.add_poly(target, voices=1)` adds a `poly~` object hosting N voices of a target patch.

### Improved: SVG Export (Max-faithful preview)

- The `preview` / `to_svg` output now approximates Max's look: a light patcher background, signal vs message/control **ports colored distinctly** (signal green, control dark), signal **cables drawn thicker and in a distinct color**, and subpatcher boxes tinted so they stand out. Object text is intentionally not truncated, matching Max (objects size to their text).

### Changed: Documentation moved to MkDocs

- Documentation migrated from Sphinx/reStructuredText to **MkDocs + Material + mkdocstrings** (all Markdown, matching the rest of the repo). The API reference is generated from the (now fully typed) docstrings, including `Patcher`'s mixin-provided methods. The changelog and contributing pages are single-source includes of `CHANGELOG.md` / `CONTRIBUTING.md`. Build with `make docs`, preview with `make docs-serve`, publish with `make docs-deploy`. `docs/notes/` is retained as a historical journal but excluded from the published site.

### New: Color / Theme Helpers

- `Box.set_color(bg=..., text=..., border=...)` sets a box's `bgcolor`/`textcolor`/`bordercolor`; each accepts a named color (e.g. `"red"`), a hex string (`"#ff8800"`), or an `[r, g, b(, a)]` float sequence. Returns the box for chaining.

- `Patcher.apply_theme(theme)` applies a color theme to every box (recursing into subpatchers). Built-in themes: `"light"`, `"dark"`, `"blue"`, `"high-contrast"`; or pass a dict of `bg`/`text`/`border` colors.

- `py2max.core.colors` exposes the `MAX_COLORS` named palette and `resolve_color()`.

### Security

- **Removed a misleading path-traversal check** in `Patcher.save_as()`. The previous `..`/`/etc` allowlist was trivially bypassable and gave a false sense of safety; for an offline file generator it provided no real protection. Genuinely unresolvable paths still raise `PatcherIOError`.

### Typed: Full `mypy --strict`

- The entire package is now annotated and passes `mypy --strict`, backing the shipped `py.typed` marker. `[tool.mypy]` enforces `strict = true`. Core has **no runtime dependencies**.

### Changed: Lighter Core Imports

- `import py2max` no longer eagerly imports `sqlite3`, the maxref database layer, or `py2max.m4l`. `MaxRefDB` is now available lazily via `from py2max.maxref import MaxRefDB` (removed from the top-level `py2max` namespace).

### Internal: `Patcher` Decomposition

- Split the ~1660-line `Patcher` class into focused mixins composed via inheritance: object creation (`BoxFactoryMixin` in `core/factory.py`) and serialization (`SerializationMixin` in `core/serialization.py`). The public API is unchanged; adding a new object type now means editing `core/factory.py` rather than the core class.

### Fixed

- Object-name resolution (used by connection validation and object classification) now reads the box `text` property, so it resolves correctly for boxes loaded from a file. Previously it inspected only programmatic kwargs and returned `newobj` for loaded boxes.

- `Box.oid` now returns the trailing numeric part of any id (e.g. `cycle_1` -> 1) instead of raising `ValueError` under `semantic_ids=True`.

- The `py2max` CLI now reports all `Py2MaxError`s (not just `InvalidConnectionError`) as a clean error message instead of leaking a traceback.

- Fixed an `inital` -> `initial` keyword typo in the simple-synthesis tutorial.

### Testing & Tooling

- The test suite is now hermetic: a `conftest.py` autouse fixture isolates each test in a temporary working directory, so relative `outputs/` writes no longer accumulate in the repo. Fixture reads are anchored at the test file.

- Promoted the `.amxd` byte-for-byte fixtures from the gitignored `outputs/` into tracked `tests/data/`, so that verification runs in CI and on fresh checkouts instead of only on the author's machine.

- Repo-wide `ruff` lint and format cleanup.

### New: Max for Live Support (`py2max.m4l`)

Implements [issue #9](https://github.com/shakfu/py2max/issues/9). See [`docs/notes/amxd.md`](https://github.com/shakfu/py2max/blob/main/docs/notes/amxd.md) for the on-disk format, embedded-project block, and verification details.

- **`.amxd` read/write**: byte-for-byte compatible with Max-exported devices; verified against real fixtures and end-to-end in Live 12.

- **Device-type discrimination**: Audio Effect / Instrument / MIDI Effect via `Patcher(device_type=...)` or the `pack_amxd` / `write_amxd` `device_type` argument.

- **Presentation-mode helpers**: `Patcher.enable_presentation(devicewidth=...)`, `Patcher.enforce_integer_coords()`, `Box.add_to_presentation([x, y, w, h])` (rejects M4L infrastructure objects, rounds fractional coords with a warning).

- `Patcher.save()` / `Patcher.from_file()` auto-detect the `.amxd` extension; `.maxpat` path is unchanged.

### Changed: M4L Module Layout & Imports

- All M4L code (binary format + presentation helpers) lives in a single module `py2max/m4l.py`. Previously briefly split as `py2max/amxd.py`.

- M4L symbols are reachable only via `from py2max.m4l import …`; nothing is re-exported from the top-level `py2max` namespace.

### New: Prebuilt MaxRef Bundle (Linux Support)

- Ship `py2max/maxref/data/bundle.json.gz` in the wheel (1175 objects, ~1 MiB compressed, ~7 MiB raw).

- `MaxRefCache._get_refdict()` falls back to the bundle when no local Max installation is found, pre-seeding the parser cache so `Box.help()`, `get_inlet_count`, `get_outlet_count`, and connection validation work identically on Linux.

- Regenerate with `uv run python scripts/build_maxref_bundle.py` on a machine with Max installed; commit the result.

- Bundle stores full parsed data (methods, attributes, inlets/outlets, digests, descriptions) — not a trimmed subset — so introspection parity with macOS/Windows is preserved.

## [0.2.1] - 2026-01-11

### New: Dagre Layout Algorithm

- Added Dagre (Directed Acyclic Graph) as third layout algorithm option alongside WebCola and ELK

- Integrated `dagre-bundle.js` combining graphlib with require shim for browser compatibility

- Added Dagre-specific controls: Ranker (network-simplex, longest-path, tight-tree) and Align options

- Supports all flow directions: top-bottom, bottom-top, left-right, right-left

### Improved: Interactive Editor Visualization

- **ViewBox Scaling**: Dynamic padding (10% of content, min 30px, max 100px) with aspect ratio preservation

- **Port Position Safety**: Added bounds checking with `safeIndex` clamping to prevent invalid port positions

- **Patchline Animation**: Added `animatePatchlines()` method for smooth patchline transitions during layout

- **Layout Centering**: Added `centerLayout()` helper method - all three algorithms now center content within canvas

- **Delta Updates**: Position updates now send only changed box data instead of full patcher state

  - Added `updateBoxPosition()` for efficient single-box DOM updates

  - Added `updateConnectedLines()` to update patchlines without full re-render

  - Significantly reduces bandwidth during drag operations

### Improved: FlowLayoutManager

- **Line Crossing Minimization**: Added `_minimize_crossings()` method using barycenter heuristic

  - Objects within each level are reordered based on average position of connected objects in previous level

  - Reduces visual line crossings for cleaner layouts

- **Negative Position Prevention**: Added bounds clamping and auto-scaling when content exceeds available space

- **Incremental Layout**: Supports `optimize_layout(changed_objects)` for efficient partial updates

### Improved: GridLayoutManager

- Fixed integer division to float division for consistent cluster positioning

- Now uses consistent float spacing within clusters

- **Incremental Layout**: Supports `optimize_layout(changed_objects)` for efficient partial updates

### Improved: WebSocket Server Security

- **Input Validation**: Added comprehensive schema-based message validation

  - `MESSAGE_SCHEMAS` defines required fields and types for each message type

  - `MAX_STRING_LENGTHS` prevents abuse (256 chars for IDs, 10000 for text, 4096 for filepaths)

  - `COORDINATE_BOUNDS` validates positions (-100000 to 100000)

  - Checks for control characters in strings

  - Validates optional fields (outlet/inlet indices 0-255)

  - Validation errors sent back to client as error messages

### New: Save As Dialog

- Added `save_as_required` message type when patcher has no filepath

- Added `handle_save_as()` handler for saving with specified filepath

- Added `showSaveAsDialog()` in JavaScript with filename prompt

- Automatically adds `.maxpat` extension if not provided

### Fixed: ELK Layout

- Fixed "Referenced shape does not exist" errors by validating edges before creating ports

- Ports now created based on actual connections, not just declared counts

### Fixed: Static File Paths

- Fixed 404 error for `interactive.html` by correcting static file path resolution

### Improved: Base LayoutManager

- Added `prevent_overlaps()` method for iterative overlap prevention

- **Incremental Layout System**: Added smart layout optimization that only repositions affected objects

  - `optimize_layout(changed_objects)` accepts optional set of changed object IDs

  - `should_use_incremental()` determines when to use incremental vs full layout (30% threshold)

  - `get_affected_objects()` finds changed objects plus their connected neighbors

  - `_incremental_layout()` repositions only affected objects using spiral search

  - `_find_non_overlapping_position()` finds nearby positions that don't overlap with fixed objects

  - `_full_layout()` for complete layout recalculation (subclasses override)

## [0.2.0]

### Updated: Optional Layout Dependencies

- Updated `pycola` dependency to `graph-layout` package (<https://github.com/shakfu/graph-layout>)

  - Renamed test file from `test_layout_pycola.py` to `test_layout_graph_layout.py`

  - Updated API to use `ColaLayoutAdapter` from `graph_layout` module

- Updated `pyhola` dependency to `hola-graph` package (<https://github.com/shakfu/hola-graph>)

  - Renamed test file from `test_layout_pyhola.py` to `test_layout_hola_graph.py`

  - Updated imports to use `hola_graph._core` module

- Fixed `test_layout_networkx2.py` to properly check for `pygraphviz` dependency

  - Test now correctly skips when pygraphviz is not installed

### Simplified: Optional Dependencies

- Consolidated optional dependencies in `pyproject.toml` to single `server` option

  - Removed `repl` and `all` options

  - `server` now includes both `websockets` and `ptpython`

  - Install with: `pip install py2max[server]`

### New: Interactive Editor - Advanced Layout with SVG.js, WebCola, and D3.js

- Added complete SVG.js (v3.2.5) integration for all SVG manipulation and animation in the interactive editor

- Added WebCola constraint-based force-directed graph layout engine with D3.js (v7) integration

- Added interactive auto-layout controls panel with real-time parameter adjustment

- Added 5 adjustable layout parameters via sliders and controls:

  - **Link Distance** (50-300): Controls spacing between connected objects

  - **Iterations** (10-200): Controls layout quality and convergence

  - **Canvas Width** (400-1600): Adjustable layout area width

  - **Canvas Height** (300-1200): Adjustable layout area height

  - **Avoid Overlaps** (checkbox): Toggle automatic overlap prevention

- Added constraint-based layout system with 4 presets:

  - **None**: Natural force-directed layout without alignment constraints

  - **Horizontal Flow**: Aligns objects in horizontal rows (left-to-right signal flow)

  - **Vertical Flow**: Aligns objects in vertical columns (top-to-bottom signal flow)

  - **Grid**: Strict grid alignment with both row and column constraints

- Added smooth SVG.js animations (500ms ease-in-out) for layout transitions

- Added constraint generation algorithm that analyzes object positions and creates alignment constraints

- Added collapsible controls panel with "Apply Layout" and "Hide" buttons

- Added visual feedback showing active parameters and constraint count

**SVG.js Implementation:**

- Refactored all SVG rendering to use SVG.js declarative API instead of native DOM manipulation

- `initializeSVG()`: Creates SVG canvas and layer groups using SVG.js

- `createBox()`: Renders boxes with rectangles, text, and clipping paths using SVG.js

- `createLine()`: Renders connection lines with hitboxes using SVG.js

- `addPorts()`: Renders inlet/outlet circles using SVG.js

- `autoLayout()`: Animates box movements using SVG.js transforms

**WebCola Integration:**

- Force-directed graph layout with configurable parameters

- Constraint-based positioning using alignment constraints

- Automatic overlap avoidance with adjustable node dimensions

- Handles disconnected graph components gracefully

- Jaccard link lengths for natural connection spacing

**Constraint System:**

- Automatic constraint generation based on object proximity (50px threshold)

- Alignment constraints for horizontal rows (Y-axis alignment)

- Alignment constraints for vertical columns (X-axis alignment)

- Grid constraints combining both row and column alignment

- Real-time constraint application with visual feedback

**Documentation:**

- Added comprehensive `docs/LIBRARIES_INTEGRATION.md` (518 lines)

- Detailed parameter descriptions and effects

- Constraint preset usage examples

- Testing procedures and expected behavior

- Code examples and API documentation

- Performance considerations for different patch sizes

**Demo Scripts:**

- Added `examples/auto_layout_demo.py`: Complex synthesizer with randomized positions (13 objects, 16 connections)

- Hierarchical layout demo: Tree structure with multiple processing layers (12 objects)

**Benefits:**

- Professional animated transitions for all layout operations

- Interactive experimentation with layout parameters

- Structured layouts matching typical Max patch patterns

- Clean, maintainable SVG.js codebase

- Four layout presets for different use cases

- Real-time visual feedback

- Minimal overhead (234KB total: D3 + SVG.js + WebCola, minified)

**Example Usage:**

```bash
# Start interactive editor
py2max serve outputs/auto_layout_demo.maxpat

# In browser:
# 1. Click "Auto-Layout" to show controls
# 2. Adjust Link Distance slider (50-300)
# 3. Select Constraint Preset (Grid/Horizontal/Vertical/None)
# 4. Adjust Iterations for convergence quality
# 5. Click "Apply Layout" to see smooth animations
# 6. Experiment with different parameter combinations
```

### New: Interactive Editor - Nested Patcher Navigation

- Added full nested patcher (subpatcher) navigation support in interactive editor

- Double-click on subpatcher boxes (blue dashed border) to navigate into them

- Navigate back using "Parent" button or ESC key

- Breadcrumb navigation displays current location (e.g., "Main / Oscillator / Envelope")

- Subpatcher boxes are fully interactive: draggable, connectable, deletable

- Visual distinction: subpatcher boxes have blue dashed borders and bold blue text

- Event delegation for reliable double-click detection even with dynamic DOM updates

- Automatic parent reference restoration when loading patches from files

**Server-Side Changes:**

- Modified `get_patcher_state_json()` to include `has_subpatcher` flag and `patcher_path` breadcrumb

- Added `handle_navigate_to_subpatcher()`, `handle_navigate_to_parent()`, `handle_navigate_to_root()` handlers

- Fixed inlet/outlet count detection to use `numinlets`/`numoutlets` attributes from loaded files

- Handler now tracks both `root_patcher` (for saving) and `patcher` (current view)

**Client-Side Changes:**

- Added breadcrumb UI showing patcher hierarchy

- Implemented event delegation for double-click handling on dynamically created boxes

- Fixed object positioning by flattening `patching_rect` into `x`, `y`, `width`, `height`

- CSS styling for subpatcher boxes with distinct visual appearance

- ESC key navigation support

**Core Changes:**

- Modified `Patcher.from_dict()` to set `_parent` references for nested subpatchers when loading from files

- Ensures bidirectional parent-child relationships for proper navigation

**Tests:**

- Added 14 comprehensive tests in `tests/test_nested_patchers.py`

- All tests passing (326 passed, 14 skipped)

**Demo:**

- Added `examples/nested_patcher_demo.py` with three demonstration patches:

  - Synthesizer with nested envelope subpatcher

  - Effects chain with parallel subpatchers

  - Deeply nested hierarchy (6 levels)

### New: SVG Preview Feature

- Added `py2max preview` CLI command for offline visual validation of Max patches

- Added `py2max.svg` module with complete SVG rendering engine (330 lines)

- Added `export_svg()` and `export_svg_string()` functions for programmatic SVG generation

- Added SVG rendering for boxes with type-specific styling:

  - Regular objects: Light gray fill

  - Comments: Yellow fill (#ffffd0)

  - Messages: Medium gray fill

- Added patchline rendering with correct inlet/outlet connection points

- Added optional inlet/outlet port visualization (blue inlets, orange outlets)

- Added automatic port detection from MaxRef metadata via `get_inlet_count()` and `get_outlet_count()`

- Added support for both Rect objects and list/tuple coordinate formats

- Added proper XML text escaping for special characters

- Added automatic viewBox calculation with padding

- Added browser integration with `--open` flag

- Added 17 comprehensive tests covering all SVG functionality

- Added `tests/examples/preview/svg_preview_demo.py` demonstration script

- Added `docs/SVG_PREVIEW.md` complete documentation

**CLI Usage:**

```bash
# Basic preview (saves to /tmp)
py2max preview my-patch.maxpat

# Specify output path
py2max preview my-patch.maxpat -o output.svg

# Custom title
py2max preview my-patch.maxpat --title "My Synth"

# Hide inlet/outlet ports
py2max preview my-patch.maxpat --no-ports

# Open in browser automatically
py2max preview my-patch.maxpat --open

# Combine options
py2max preview synth.maxpat -o docs/synth.svg --title "Synth" --open
```

**Python API:**

```python
from py2max import Patcher, export_svg, export_svg_string

# Create and export
p = Patcher('synth.maxpat', layout='grid')
osc = p.add_textbox('cycle~ 440')
dac = p.add_textbox('ezdac~')
p.add_line(osc, dac)
p.optimize_layout()
export_svg(p, 'synth.svg', title="Simple Synth", show_ports=True)

# Export to string
svg_content = export_svg_string(p, show_ports=True)
```

**Benefits:**

- No Max installation required for visual validation

- High-quality, scalable vector graphics

- Works with all py2max layout managers

- Perfect for CI/CD, documentation, and version control

- Pure Python implementation with no binary dependencies

- Viewable in any web browser

### New: SQLite Database Support

- Added `py2max.db` module with comprehensive SQLite database support for Max object reference data

- Added `MaxRefDB` class for creating, querying, and managing Max object databases

- Added 14 normalized database tables: objects, metadata, inlets, outlets, methods, method_args, attributes, attribute_enums, objargs, examples, seealso, misc, palette, parameter

- Added support for both in-memory and file-based databases

- Added database query API: `search_objects()`, `get_objects_by_category()`, `get_all_categories()`

- Added bidirectional conversion: .maxref.xml → SQLite → JSON

- Added `export_to_json()` and `import_from_json()` methods for database portability

- Added `create_database()` convenience function for database creation and population

- Added category-based population methods: `populate_all_objects()`, `populate_all_max_objects()`, `populate_all_jit_objects()`, `populate_all_msp_objects()`, `populate_all_m4l_objects()`

- Added maxref category helper functions: `get_all_max_objects()`, `get_all_jit_objects()`, `get_all_msp_objects()`, `get_all_m4l_objects()`, `get_objects_by_category()`

- Added category tracking to maxref module (462 Max, 448 MSP, 210 Jitter, 37 M4L objects)

- Added complete test suite with 17 test cases

- Added `examples/maxref_db_demo.py` demonstration script

- Added `examples/category_db_demo.py` category-specific examples

- Added `docs/database.md` API documentation

### Improved: MaxRefDB API Enhancements

**Python API Improvements:**

- Added Pythonic properties: `.count`, `.categories`, `.objects` for cleaner access

- Added magic methods: `len(db)`, `'obj' in db`, `db['obj']`, `repr(db)` for natural Python usage

- Added simplified methods: `populate()`, `search()`, `by_category()`, `export()`, `load()` with cleaner naming

- Added `summary()` method for database statistics with category breakdown

- Maintained full backward compatibility with deprecated methods

- All 18 database tests pass

**CLI Improvements:**

- Added comprehensive `py2max db` subcommand with 7 operations:

  - `db create` - Create new databases with optional category filtering

  - `db populate` - Add objects to existing databases

  - `db info` - Show database information with summary and listing options

  - `db search` - Search objects by text or category with verbose mode

  - `db query` - Get detailed object information (JSON, dict, or human-readable)

  - `db export` - Export database to JSON

  - `db import` - Import JSON data into database

- Updated `convert maxref-to-sqlite` to use MaxRefDB internally

- Added 7 new CLI tests covering all db subcommands

- All 272 tests pass (258 passed, 14 skipped)

**Example Usage:**

```python
# New Pythonic API
db = MaxRefDB('maxref.db')
db.populate(category='msp')
print(len(db))  # Total objects
if 'cycle~' in db:
    cycle = db['cycle~']
results = db.search('filter')
db.export('backup.json')
```

```bash
# New CLI commands
py2max db create msp.db --category msp
py2max db info msp.db --summary
py2max db search msp.db "oscillator" -v
py2max db query msp.db cycle~ --json
py2max db export msp.db backup.json

# Cache management
py2max db cache location
py2max db cache init
py2max db cache clear
```

### New: Automatic Cache System

**Platform-Specific Cache:**

MaxRefDB now automatically creates and populates a cache database on first use:

- **macOS**: `~/Library/Caches/py2max/maxref.db`

- **Linux**: `~/.cache/py2max/maxref.db`

- **Windows**: `~/AppData/Local/py2max/Cache/maxref.db`

**Benefits:**

- One-time population of all 1157 Max objects

- Instant access on subsequent use

- No manual setup required

- Platform-appropriate cache location

**New Static Methods:**

- `MaxRefDB.get_cache_dir()` - Get platform-specific cache directory

- `MaxRefDB.get_default_db_path()` - Get default database path

**Updated API:**

- `MaxRefDB()` - Now uses cache by default

- `MaxRefDB(db_path, auto_populate=True)` - Control auto-population

- `MaxRefDB(':memory:')` - In-memory database (no caching)

**New CLI Commands:**

- `py2max db cache location` - Show cache location and status

- `py2max db cache init` - Manually initialize cache

- `py2max db cache clear` - Clear cache database

**Example Usage:**

```python
# Automatic caching (default)
from py2max.db import MaxRefDB
db = MaxRefDB()  # Auto-populates cache on first use
print(f"Objects: {len(db)}")  # 1157

# Get cache location
print(f"Cache: {MaxRefDB.get_default_db_path()}")
```

## [0.1.2]

### Improvements in Type Safety

- Added type safety improvements via compliance with `mypy` checks

### Improvements in Layout

- Added `optimize_layout()` method for post-connection layout optimization

- Added `cluster_connected` parameter to `GridLayoutManager` for connection-aware object clustering

- Added `flow_direction` parameter support for both horizontal and vertical layouts in all layout managers

- Added backward compatibility for legacy layout manager APIs

- Enhanced layout performance with connection-aware clustering algorithms

- Improved layout manager consistency with unified `GridLayoutManager` and `FlowLayoutManager` APIs

- Added `FlowLayoutManager` with intelligent signal flow analysis and hierarchical positioning

- Added `GridLayoutManager` with connection-aware clustering and configurable flow direction

### Improvements in Max Object Introspection

- Added optional connection validation system with inlet/outlet validation and `InvalidConnectionError`. This is early stages, and may have some false positives, but planned improvements in handling of excepttions should make this accurate and useful.

- Added object introspection methods: `get_inlet_count()`, `get_outlet_count()`, `get_inlet_types()`, `get_outlet_types()`

- Added `Box.help()`, `Box.help_text()` and `Box.get_info()` methods for rich object documentation.

- Added `maxref` integration system with dynamic help for 1157 Max objects using `.maxref.xml` files

### Bug Fixes

- Fixed `maxclass` assignment bug that was preventing patchlines from connecting properly

### Improvements in Project Management

- Converted to [uv](https://github.com/astral-sh/uv) for project and dependency management.

## [0.1.1]

- Added `Makefile` frontend

- Changed package manager to `uv`

- Improved compatibility with Python 3.7

- Improved core Coverage: 99%

- Added clean script: `./scripts/clean.sh`

- Added coverage script and reporting: `./scripts/coverage.sh`

- Moved `tests` folder from `py2max/py2max/tests` to `py2max/tests`

- Added gradual types to `py2max/core`, no errors with `mypy`

- Added `number_tilde` test

- Fixed `comment` positioning

- Added `pyhola` layout.

- Added `graphviz` layouts.

- Fixed `Adaptagrams` layout.

- Added graph layout comparison and additional layouts.

- Added vertical layout variant.

- Added boolean `tilde` parameter for objects which have a tilde sibling.

- Added preliminary support for `rnbo~` include rnbo codebox

## [0.1.0]

- Added a generic `.add` method to `Patcher` objects which include some logic to to figure out to which specialized method to dispatch to. See: `tests/test_add.py` for examples of this.

- Major refactoring after `test_tree_builder` design experiment, so we have now only one simple extendable Box class, and there is round trip conversion between .maxpat files and patchers.

- Added `test_tree_builder.py` which shows that the json tree can be converted to a python object tree which corresponds to it on a one-on-one basis, which itself can be used to generate the json tree for round-trip conversion.

- Added `from_file` classmethod to `Patcher` to populate object from `.maxpat` file.

- Added `coll`, `dict` and `table` objects and tests

- Added some tests which try to use generic layout algorithm in Networkx but the results are quite terrible using builtin algorithms so probably better to try to create something fit-for-purpose.

- Added `gen` subpatcher

- Moved `varname` to optional kwds instead of being an explicit parameter since it's optional and its inclusion when not populated is sometimes problematic.

- Renamed odb to maxclassdb since it only relates to defaults per `maxclass`

- Added smarter textbox which uses odb to improve object creation.

- Added separate test folder

- Added `odb.py` in package with a number of default configs of objects

- Converted to package.

- Added some notes on graph drawing and layout algorithms

- Added comments keyword in box objects + PositionManager for easy documentation

- Added Comments objects

- Refactor: MaxPatch and Patcher objects are now one.

- Initial release
