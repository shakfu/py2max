"""Patcher class for creating and managing Max/MSP patches.

This module contains the main Patcher class for creating Max/MSP patches
programmatically with automatic layout management and connection validation.

Example:
    >>> p = Patcher('out.maxpat')
    >>> osc1 = p.add_textbox('cycle~ 440')
    >>> gain = p.add_textbox('gain~')
    >>> dac = p.add_textbox('ezdac~')
    >>> p.add_line(osc1, gain)
    >>> p.add_line(gain, dac)
    >>> p.save()
"""

import re
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    Dict,
    Iterable,
    Iterator,
    List,
    Optional,
    Tuple,
    Union,
    cast,
)

if TYPE_CHECKING:
    from ..lint import Finding

from py2max import layout as layout_module
from py2max.exceptions import LayoutError
from py2max.log import get_logger
from py2max.utils import load_patch_json, object_name

from .abstract import (
    AbstractBox,
    AbstractLayoutManager,
    AbstractPatcher,
    AbstractPatchline,
)
from .box import Box
from .colors import ColorLike
from .common import Rect, as_rect
from .factory import BoxFactoryMixin
from .patchline import Patchline
from .serialization import SerializationMixin

# ---------------------------------------------------------------------------
# CONSTANTS

MAX_VER_MAJOR = 8
MAX_VER_MINOR = 5
MAX_VER_REVISION = 5

# Module logger
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Primary Classes


_ON_INVALID = ("warn", "raise", "ignore")


def _top_left(boxes: List["AbstractBox"]) -> Tuple[float, float]:
    return (
        min(float(b.patching_rect[0]) for b in boxes),
        min(float(b.patching_rect[1]) for b in boxes),
    )


def _shift(r: Any, dx: float, dy: float) -> Rect:
    return Rect(float(r[0]) + dx, float(r[1]) + dy, float(r[2]), float(r[3]))


def _within_gap(a: Any, b: Any, gap: float) -> bool:
    return bool(
        a[0] < b[0] + b[2] + gap
        and b[0] < a[0] + a[2] + gap
        and a[1] < b[1] + b[3] + gap
        and b[1] < a[1] + a[3] + gap
    )


def _resolve_on_invalid(
    validate_connections: Optional[bool], on_invalid: Optional[str]
) -> Optional[str]:
    """The connection policy from the two spellings; None if neither is given."""
    implied = {True: "raise", False: "ignore", None: None}[validate_connections]
    if on_invalid is not None:
        if on_invalid not in _ON_INVALID:
            raise ValueError(
                f"on_invalid must be one of {_ON_INVALID}, not {on_invalid!r}"
            )
        if implied is not None and implied != on_invalid:
            raise ValueError(
                f"validate_connections={validate_connections} conflicts with "
                f"on_invalid={on_invalid!r}"
            )
        return on_invalid
    return implied


class Patcher(BoxFactoryMixin, SerializationMixin, AbstractPatcher):
    """Core class for creating and managing Max/MSP patches.

    The Patcher class provides a high-level interface for creating Max/MSP patches
    programmatically. It handles object positioning, connection validation, and
    automatic layout management.

    Features:
        - Automatic object positioning with multiple layout managers
        - Connection validation using Max object metadata
        - Support for all major Max object types
        - Hierarchical patch organization with subpatchers
        - Export to .maxpat file format

    Args:
        path: Output file path for the patch.
        title: Optional title for the patch.
        parent: Parent patcher for hierarchical organization.
        classnamespace: Namespace for object classes (e.g., 'rnbo').
        reset_on_render: Whether to reset layout on render.
        layout: Layout manager type ('topdown' (default), 'horizontal', 'vertical',
            'grid', 'flow', 'matrix', 'columnar'). 'topdown' is 'vertical' that
            also aligns ports on ``optimize_layout()``.
        auto_hints: Whether to automatically generate object hints.
        auto_layout: Whether ``save()``/``save_as()`` runs ``optimize_layout()``
            first, when boxes or cords changed since the last layout. Defaults
            to the parent patcher's setting, else off.
        openinpresentation: Presentation mode setting.
        validate_connections: Shorthand for ``on_invalid``: ``True`` means
            ``"raise"``, ``False`` means ``"ignore"``.
        on_invalid: What an invalid connection does: ``"warn"`` (log it and
            add the cord), ``"raise"`` (``InvalidConnectionError``), or
            ``"ignore"`` (no check). Defaults to the parent patcher's policy,
            else ``"warn"``.
        validate_attrs: Whether to warn (UserWarning) when an object is given a
            keyword that is not a known attribute for its Max class -- catches
            typos like ``inital=`` for ``initial=``. Defaults to the parent
            patcher's setting, else on.
        flow_direction: Direction for flow-based layouts ('horizontal', 'vertical').
        cluster_connected: Whether to cluster connected objects in grid layout.
        signal_order: Whether grid ``optimize_layout()`` reorders boxes into
            signal order. ``False`` keeps creation order.
        num_dimensions: Number of rows used by the matrix layout (also treated as column count when flow_direction='column').
        dimension_spacing: Spacing between rows/columns for matrix layout variants.
        semantic_ids: Whether to generate semantic IDs based on object names (e.g., 'cycle_1')
                     instead of numeric IDs (e.g., 'obj-1'). Enables more readable debugging.

    Example:
        >>> p = Patcher('my-patch.maxpat', layout='grid')
        >>> osc = p.add_textbox('cycle~ 440')
        >>> gain = p.add_textbox('gain~')
        >>> p.add_line(osc, gain)
        >>> p.save()

        >>> # With semantic IDs
        >>> p = Patcher('my-patch.maxpat', semantic_ids=True)
        >>> osc1 = p.add_textbox('cycle~ 440')  # ID: 'cycle_1'
        >>> osc2 = p.add_textbox('cycle~ 220')  # ID: 'cycle_2'
        >>> gain = p.add_textbox('gain~')       # ID: 'gain_1'
    """

    def __init__(
        self,
        path: Optional[Union[str, Path]] = None,
        title: Optional[str] = None,
        parent: Optional["AbstractPatcher"] = None,
        classnamespace: Optional[str] = None,
        reset_on_render: bool = True,
        layout: str = "topdown",
        auto_hints: bool = False,
        auto_layout: Optional[bool] = None,
        openinpresentation: int = 0,
        validate_connections: Optional[bool] = None,
        on_invalid: Optional[str] = None,
        validate_attrs: Optional[bool] = None,
        strict: bool = False,
        flow_direction: str = "horizontal",
        cluster_connected: bool = False,
        signal_order: bool = True,
        # Matrix layout configuration parameters
        num_dimensions: int = 4,
        dimension_spacing: float = 100.0,
        semantic_ids: bool = False,
        device_type: str = "audio_effect",
        param_placement: bool = False,
    ):
        logger.debug(
            f"Initializing Patcher: path={path}, layout={layout}, "
            f"validate_connections={validate_connections}, semantic_ids={semantic_ids}"
        )
        self._path = path
        self._parent = parent
        # the subpatcher box holding this patcher, if any (see Box.__init__)
        self._owner_box: Optional["Box"] = None
        self._node_ids: list[str] = []  # ids by order of creation
        self._objects: dict[str, AbstractBox] = {}  # dict of objects by id
        self._boxes: list[AbstractBox] = []  # store child objects (boxes, etc.)
        # (x, y) last issued by get_pos; add_box moves such a box off overlaps
        self._auto_xy: Optional[tuple[float, float]] = None
        # box id -> slot get_pos issued it, for grid reordering
        self._auto_slots: Dict[str, tuple[float, float]] = {}
        # comment id -> (owner box id, position): placed beside the owner
        # after every layout, and kept out of the layout itself
        self._comment_owner: Dict[str, tuple[str, Optional[str]]] = {}
        self._lines: list[AbstractPatchline] = []  # store patchline objects
        self._edge_ids: list[
            tuple[str, str]
        ] = []  # store edge-ids by order of creation
        self._id_counter = 0
        self._reset_on_render = reset_on_render
        self._semantic_ids = semantic_ids
        self._semantic_counters: dict[str, int] = {}  # Track counts per object type
        self._device_type = device_type  # M4L device type for .amxd writes
        # Set by add_v8_bridge(); save() then writes the js2max runtime beside
        # the patch. Only when asked for, so an ordinary save never drops a
        # stray .js file next to someone's patcher.
        self._needs_js2max_runtime = False
        self._flow_direction = flow_direction
        self._cluster_connected = cluster_connected
        self._signal_order = signal_order
        self._num_dimensions = num_dimensions
        self._dimension_spacing = dimension_spacing
        self._layout_mgr: AbstractLayoutManager = self.set_layout_mgr(layout)
        self._auto_hints = auto_hints
        # None means "not set": the property reads the parent's value at use
        # time, so a patcher attached after construction still inherits.
        self._auto_layout_set = auto_layout
        # boxes and cords at the last optimize_layout(); None: never laid out
        self._laid_out: Optional[tuple[Any, ...]] = None
        self._on_invalid_set = _resolve_on_invalid(validate_connections, on_invalid)
        self._validate_connections_set: Optional[bool] = None
        self._validate_attrs_set = validate_attrs
        self._strict = strict
        self._param_placement = param_placement
        self._pending_comments: list[
            tuple[str, str, Optional[str]]
        ] = []  # [(box_id, comment_text, comment_pos), ...]
        self._maxclass_methods = {
            # specialized methods
            "m": self.add_message,  # custom -- like keyboard shortcut
            "c": self.add_comment,  # custom -- like keyboard shortcut
            "coll": self.add_coll,
            "dict": self.add_dict,
            "table": self.add_table,
            "itable": self.add_itable,
            "umenu": self.add_umenu,
            "bpatcher": self.add_bpatcher,
        }
        # --------------------------------------------------------------------
        # begin max attributes
        if title:  # not a default attribute
            self.title = title
        self.fileversion: int = 1
        self.appversion = {
            "major": MAX_VER_MAJOR,
            "minor": MAX_VER_MINOR,
            "revision": MAX_VER_REVISION,
            "architecture": "x64",
            "modernui": 1,
        }
        self.classnamespace = classnamespace or "box"
        self.rect = Rect(85.0, 104.0, 640.0, 480.0)
        self.bglocked = 0
        self.openinpresentation = openinpresentation
        self.default_fontsize = 12.0
        self.default_fontface = 0
        self.default_fontname = "Arial"
        self.gridonopen = 1
        self.gridsize = [15.0, 15.0]
        self.gridsnaponopen = 1
        self.objectsnaponopen = 1
        self.statusbarvisible = 2
        self.toolbarvisible = 1
        self.lefttoolbarpinned = 0
        self.toptoolbarpinned = 0
        self.righttoolbarpinned = 0
        self.bottomtoolbarpinned = 0
        self.toolbars_unpinned_last_save = 0
        self.tallnewobj = 0
        self.boxanimatetime = 200
        self.enablehscroll = 1
        self.enablevscroll = 1
        self.devicewidth = 0.0
        self.description = ""
        self.digest = ""
        self.tags = ""
        self.style = ""
        self.subpatcher_template = ""
        self.assistshowspatchername = 0
        self.boxes: List[Dict[str, Any]] = []
        self.lines: List[Dict[str, Any]] = []
        # self.parameters: dict = {}
        self.dependency_cache: List[Any] = []
        self.autosave = 0

    # Settings a subpatcher inherits unless set explicitly (see __init__).

    @property
    def _auto_layout(self) -> bool:
        if self._auto_layout_set is not None:
            return self._auto_layout_set
        return bool(getattr(self._parent, "_auto_layout", False))

    @_auto_layout.setter
    def _auto_layout(self, value: Optional[bool]) -> None:
        self._auto_layout_set = value

    @property
    def _on_invalid(self) -> str:
        if self._on_invalid_set is not None:
            return self._on_invalid_set
        return cast(str, getattr(self._parent, "_on_invalid", "warn"))

    @_on_invalid.setter
    def _on_invalid(self, value: Optional[str]) -> None:
        self._on_invalid_set = value

    @property
    def _validate_connections(self) -> bool:
        if self._validate_connections_set is not None:
            return self._validate_connections_set
        return self._on_invalid != "ignore"

    @_validate_connections.setter
    def _validate_connections(self, value: Optional[bool]) -> None:
        self._validate_connections_set = value

    @property
    def _validate_attrs(self) -> bool:
        if self._validate_attrs_set is not None:
            return self._validate_attrs_set
        return bool(getattr(self._parent, "_validate_attrs", True))

    @_validate_attrs.setter
    def _validate_attrs(self, value: Optional[bool]) -> None:
        self._validate_attrs_set = value

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(path='{self._path}')"

    def __iter__(self) -> Iterator[Any]:
        yield self
        for box in self._boxes:
            yield from iter(box)

    def find_by_id(self, box_id: str) -> Optional["Box"]:
        """Find a box by its ID.

        Args:
            box_id: The ID of the box to find.

        Returns:
            The Box object if found, None otherwise.

        Example:
            >>> p = Patcher('patch.maxpat')
            >>> osc = p.add_textbox('cycle~ 440')
            >>> found = p.find_by_id(osc.id)
            >>> assert found is osc
        """
        return cast(Optional["Box"], self._objects.get(box_id))

    def find_by_type(self, maxclass: str) -> List["Box"]:
        """Find all boxes of a specific Max object type.

        Args:
            maxclass: The Max object class name (e.g., 'newobj', 'message', 'comment').

        Returns:
            List of Box objects matching the type.

        Example:
            >>> p = Patcher('patch.maxpat')
            >>> p.add_textbox('cycle~ 440')
            >>> p.add_textbox('saw~ 220')
            >>> p.add_message('bang')
            >>> oscillators = [b for b in p.find_by_type('newobj')
            ...                if 'cycle~' in b.text or 'saw~' in b.text]
            >>> assert len(oscillators) == 2
        """
        return cast(
            List["Box"],
            [box for box in self._boxes if getattr(box, "maxclass", None) == maxclass],
        )

    def find_by_text(self, pattern: str, case_sensitive: bool = False) -> List["Box"]:
        """Find all boxes whose text (or, for a UI box, maxclass) matches a pattern.

        Args:
            pattern: The text pattern to search for (substring match).
            case_sensitive: Whether the search should be case-sensitive (default: False).

        Returns:
            List of Box objects whose text contains the pattern.

        Example:
            >>> p = Patcher('patch.maxpat')
            >>> p.add_textbox('cycle~ 440')
            >>> p.add_textbox('saw~ 220')
            >>> p.add_textbox('gain~ 0.5')
            >>> oscillators = p.find_by_text('~')
            >>> assert len(oscillators) == 3
            >>> just_cycle = p.find_by_text('cycle')
            >>> assert len(just_cycle) == 1
        """
        results = []
        for box in self._boxes:
            text = getattr(box, "text", "") or object_name(box)
            if not case_sensitive:
                if pattern.lower() in text.lower():
                    results.append(box)
            else:
                if pattern in text:
                    results.append(box)
        return cast(List["Box"], results)

    def apply_theme(self, theme: Union[str, Dict[str, "ColorLike"]]) -> "Patcher":
        """Apply a color theme to every box in this patcher (and subpatchers).

        ``theme`` is a named theme (``"light"``, ``"dark"``, ``"blue"``,
        ``"high-contrast"``) or a dict with ``"bg"`` / ``"text"`` / ``"border"``
        color values (each a name, hex string, or float sequence). Returns self
        for chaining.

        Example:
            >>> Patcher('p.maxpat').apply_theme('dark')
        """
        from .colors import THEMES

        if isinstance(theme, str):
            if theme not in THEMES:
                raise ValueError(f"unknown theme {theme!r}; known: {sorted(THEMES)}")
            spec: Dict[str, "ColorLike"] = THEMES[theme]
        else:
            spec = theme
        for obj in self:
            if isinstance(obj, Box):
                obj.set_color(
                    bg=spec.get("bg"),
                    text=spec.get("text"),
                    border=spec.get("border"),
                )
        return self

    @property
    def filepath(self) -> Union[str, Path]:
        """Path the patcher was created with, or ``""`` if none was set."""
        if self._path is None:
            return ""
        return self._path

    @property
    def width(self) -> float:
        """width of patcher window."""
        # Indexed rather than ``.w`` so a hand-assigned plain list still works;
        # ``from_dict`` normalizes loaded rects to Rect, but nothing stops a
        # caller assigning ``patcher.rect = [0, 0, 640, 480]`` directly.
        return self.rect[2]

    @property
    def height(self) -> float:
        """height of patcher windows."""
        return self.rect[3]

    @classmethod
    def from_dict(
        cls, patcher_dict: Dict[str, Any], save_to: Optional[str] = None
    ) -> "Patcher":
        """create a patcher instance from a dict"""

        # a hand-placed patch must not be rearranged on save
        if save_to:
            patcher = cls(save_to, auto_layout=False)
        else:
            patcher = cls(auto_layout=False)
        # __init__ seeds every Max patcher attribute with a default (bglocked,
        # gridsize, autosave, dependency_cache, ...). Real Max subpatchers omit
        # a few of these -- notably ``autosave`` and ``dependency_cache``, which
        # are top-level only. Leaving the defaults in place injects keys the
        # original never had, so load/save is not byte-faithful for any patch
        # containing subpatchers (C5). Drop each seeded public default the source
        # dict does not carry, then overlay the source so the result mirrors the
        # input exactly. (Private ``_``-prefixed infrastructure is preserved.)
        for key in [k for k in vars(patcher) if not k.startswith("_")]:
            if key not in patcher_dict:
                delattr(patcher, key)
        patcher.__dict__.update(patcher_dict)
        # JSON has no tuple type, so a loaded window rect arrives as a list.
        # Restore it to a Rect for parity with a programmatically built patcher;
        # Rect is a NamedTuple, so this re-serializes identically.
        if "rect" in patcher.__dict__:
            patcher.__dict__["rect"] = as_rect(patcher.__dict__["rect"])

        for box_dict in patcher.boxes:
            box = box_dict["box"]
            b = Box.from_dict(box)
            assert b.id, "box must have id"
            patcher._objects[b.id] = b
            # b = patcher.box_from_dict(box)
            patcher._boxes.append(b)

            # Set parent reference for nested subpatchers
            if hasattr(b, "_patcher") and b._patcher is not None:
                b._patcher._parent = patcher

        for line_dict in patcher.lines:
            line = line_dict["patchline"]
            pl = Patchline.from_dict(line)
            patcher._lines.append(pl)

        patcher._restore_generation_state()
        return patcher

    def _restore_generation_state(self) -> None:
        """Rebuild the id/edge bookkeeping after loading boxes and lines.

        ``from_dict`` populates ``_objects``/``_boxes``/``_lines`` directly but
        leaves the generation counters and index lists at their construction-time
        defaults. Without this, the first ``add_*`` on a loaded patch restarts
        numbering at ``obj-1`` and collides with existing ids, and the node/edge
        indexes consulted by layout are silently incomplete. Reconstruct them so
        a loaded patch can be edited safely.
        """
        self._node_ids = [b.id for b in self._boxes if b.id]
        self._edge_ids = [(pl.src, pl.dst) for pl in self._lines]

        max_numeric = 0
        for b in self._boxes:
            if not b.id:
                continue
            numeric = re.match(r"obj-(\d+)$", b.id)
            if numeric:
                max_numeric = max(max_numeric, int(numeric.group(1)))
                continue
            # Semantic ids look like ``cycle_1``; keep the per-type counter ahead
            # of any loaded id so semantic-id edits don't collide either.
            semantic = re.match(r"(.+)_(\d+)$", b.id)
            if semantic:
                name, count = semantic.group(1), int(semantic.group(2))
                self._semantic_counters[name] = max(
                    self._semantic_counters.get(name, 0), count
                )
        self._id_counter = max_numeric

    @classmethod
    def from_file(
        cls, path: Union[str, Path], save_to: Optional[str] = None
    ) -> "Patcher":
        """create a patcher instance from a .maxpat or .amxd file"""

        path = Path(path)
        device_type: Optional[str] = None
        if path.suffix.lower() == ".amxd":
            # Lazy import: m4l is a feature layer, kept off core's import path.
            from py2max.m4l import unpack_amxd

            payload, device_type = unpack_amxd(path.read_bytes())
        else:
            payload = path.read_bytes()
        maxpat = load_patch_json(payload, path)
        patcher = Patcher.from_dict(maxpat["patcher"], save_to)
        if device_type is not None:
            patcher._device_type = device_type
        return patcher

    @staticmethod
    def _matches(box: AbstractBox, text: str) -> bool:
        """True if a box matches ``text`` by exact maxclass or text prefix.

        Shared predicate for the ``find*`` methods, which differ only in scope
        (recursive vs flat) and return shape, not in match semantics.
        """
        if box.maxclass == text:
            return True
        box_text = getattr(box, "text", "")
        return bool(box_text and box_text.startswith(text))

    def find(self, text: str) -> Optional["Box"]:
        """Find box object by maxclass or text pattern.

        Recursively searches through all objects in the patch (including
        subpatchers) to find one matching the specified maxclass or text prefix.

        Args:
            text: The maxclass name or text pattern to search for.

        Returns:
            The first matching Box object, or None if not found.
        """
        for obj in self:
            if not isinstance(obj, Patcher) and self._matches(obj, text):
                return cast("Box", obj)
        return None

    def find_box(self, text: str) -> Optional["Box"]:
        """Find a box in this patcher (non-recursive) by maxclass or text prefix.

        returns box if found else None
        """
        for box in self._objects.values():
            if self._matches(box, text):
                return cast("Box", box)
        return None

    def find_box_with_index(self, text: str) -> Optional[Tuple[int, "Box"]]:
        """Find a box and its index by maxclass or text prefix (non-recursive).

        returns (index, box) if found
        """
        for i, box in enumerate(self._boxes):
            if self._matches(box, text):
                return (i, cast("Box", box))
        return None

    def render(self, reset: bool = False) -> None:
        """cascade convert py2max objects to dicts.

        Idempotent: rendering twice produces the same patcher, not two copies of
        it. That matters because ``to_dict()`` renders on its own behalf, so a
        ``save_as()`` renders once for its own log line and again underneath --
        and because a caller has no way to know whether a render already
        happened.

        ``self.boxes`` used to be *appended* to while ``self.lines`` was
        rebuilt, so a second render duplicated every box and no line. Nothing in
        the repository passed ``reset_on_render=False``, which is the only way
        to reach that path, so the asymmetry had never bitten -- but it made
        rendering order-dependent in exactly the way ``to_dict()`` was.
        """
        # Flush deferred associated comments here (not only in save()) so every
        # serialization entry point -- save, save_as, to_json -- emits them.
        # Idempotent: _process_pending_comments clears its queue after running.
        self._process_pending_comments()
        self.boxes = []
        self.lines = []
        for box in self._boxes:
            box.render()
            self.boxes.append(box.to_dict())
        self.lines = [line.to_dict() for line in self._lines]

    def enable_presentation(self, devicewidth: Optional[int] = None) -> "Patcher":
        """Configure this patcher to open as a Max for Live device.

        Sets ``openinpresentation=1`` so Ableton Live renders the device
        strip instead of the patcher view, and optionally sets
        ``devicewidth``. Ableton's device strip height is fixed at ~170 px;
        only width is author-controlled.
        """
        from py2max.m4l import enable_presentation

        return enable_presentation(self, devicewidth=devicewidth)

    def enforce_integer_coords(self) -> int:
        """Round all rect coordinates in this patcher tree to integers.

        Ableton renders fractional device-strip coordinates blurry on
        non-retina displays. Returns the number of rects that were
        non-integer and got rounded. Recurses into subpatchers.
        """
        from py2max.m4l import enforce_integer_coords

        return enforce_integer_coords(self)

    def to_svg(
        self,
        output_path: Union[str, Path],
        show_ports: bool = True,
        title: Optional[str] = None,
    ) -> None:
        """Export this patcher to SVG format.

        Args:
            output_path: Output file path for the SVG.
            show_ports: Whether to show inlet/outlet ports on boxes.
            title: Optional title to display at top of SVG.

        Example:
            >>> p = Patcher('my-patch.maxpat')
            >>> osc = p.add_textbox('cycle~ 440')
            >>> dac = p.add_textbox('ezdac~')
            >>> p.add_line(osc, dac)
            >>> p.to_svg('/tmp/my-patch.svg')
        """
        from ..export.svg import export_svg

        export_svg(self, output_path, show_ports=show_ports, title=title)

    def to_svg_string(
        self,
        show_ports: bool = True,
        title: Optional[str] = None,
    ) -> str:
        """Export this patcher to SVG format as a string.

        Args:
            show_ports: Whether to show inlet/outlet ports on boxes.
            title: Optional title to display at top of SVG.

        Returns:
            SVG content as a string.

        Example:
            >>> p = Patcher('my-patch.maxpat')
            >>> osc = p.add_textbox('cycle~ 440')
            >>> svg_content = p.to_svg_string()
        """
        from ..export.svg import export_svg_string

        return export_svg_string(self, show_ports=show_ports, title=title)

    def get_id(self, object_name: Optional[str] = None) -> str:
        """Generate object ID, optionally semantic based on object name.

        Args:
            object_name: Optional Max object name (e.g., 'cycle~', 'gain~').
                        Used to generate semantic IDs like 'cycle_1' when
                        semantic_ids mode is enabled.

        Returns:
            Object ID string (e.g., 'obj-5' or 'cycle_1').
        """
        if self._semantic_ids and object_name:
            # Sanitize object name (remove ~, spaces, special chars)
            clean_name = (
                object_name.replace("~", "")
                .replace(" ", "_")
                .replace(".", "_")
                .replace("-", "_")
                .replace("[", "")
                .replace("]", "")
                .replace("(", "")
                .replace(")", "")
            )

            # Get or increment counter for this object type; skip ids a caller
            # already gave explicitly
            while True:
                count = self._semantic_counters.get(clean_name, 0) + 1
                self._semantic_counters[clean_name] = count
                if f"{clean_name}_{count}" not in self._objects:
                    return f"{clean_name}_{count}"
        while True:
            self._id_counter += 1
            if f"obj-{self._id_counter}" not in self._objects:
                return f"obj-{self._id_counter}"

    def set_layout_mgr(self, name: str) -> layout_module.LayoutManager:
        """takes a name and returns an instance of a layout manager"""
        if name == "horizontal":
            return layout_module.HorizontalLayoutManager(
                self, signal_order=self._signal_order
            )
        elif name == "vertical":
            return layout_module.VerticalLayoutManager(
                self, signal_order=self._signal_order
            )
        elif name == "topdown":
            return layout_module.TopDownLayoutManager(
                self, signal_order=self._signal_order
            )
        elif name == "flow":
            return layout_module.FlowLayoutManager(
                self, flow_direction=self._flow_direction
            )
        elif name == "grid":
            return layout_module.GridLayoutManager(
                self,
                flow_direction=self._flow_direction,
                cluster_connected=self._cluster_connected,
                signal_order=self._signal_order,
            )
        elif name == "matrix":
            return layout_module.MatrixLayoutManager(
                self,
                flow_direction=self._flow_direction,
                num_dimensions=self._num_dimensions,
                dimension_spacing=self._dimension_spacing,
            )
        elif name == "columnar":
            # Functional-column layout (Controls -> Generators -> Processors ->
            # Outputs). Always column mode regardless of flow_direction.
            return layout_module.ColumnarLayoutManager(
                self,
                num_dimensions=self._num_dimensions,
                dimension_spacing=self._dimension_spacing,
            )
        elif name.startswith("graph:"):
            # External graph-layout engines (optional `graph` extra), applied
            # on optimize_layout(); e.g. layout="graph:hola" / "graph:cola".
            return layout_module.GraphLayoutManager(
                self, algorithm=name[len("graph:") :]
            )
        else:
            raise LayoutError(f"layout '{name}' doesn't exist", layout_type=name)

    def get_pos(self, maxclass: Optional[str] = None) -> Rect:
        """get box rect (position) via maxclass or layout_manager"""
        if maxclass:
            rect = self._layout_mgr.get_pos(maxclass)
        else:
            rect = self._layout_mgr.get_pos()
        self._auto_xy = (rect.x, rect.y)
        return rect

    def optimize_layout(self, *, align_ports: Optional[bool] = None) -> None:
        """Arrange the whole patch based on the active layout manager.

        Calls the layout manager to lay out every object, then repositions any
        associated comments based on the new box positions. The effect depends
        on the layout manager:

        - Grid layouts: reorder layout-placed boxes into signal order
        - FlowLayoutManager: Arranges objects by signal flow topology
        - Matrix, columnar and graph layouts: place every box by category,
          chain or graph algorithm

        This is a batch, whole-patch operation intended to be called once after
        all objects and connections have been added. Interactive, per-edit
        relayout is out of scope for py2max (see ``docs/auto-layout.md`` in
        py2max-server).

        Args:
            align_ports: Shift layout-placed boxes sideways so each cord from a
                box above drops straight. Works with every layout manager.
                ``None`` uses the manager's default (on for ``"topdown"``).
        """
        self._arrange(align_ports)

        # Process pending comments after layout optimization
        self._process_pending_comments()
        self._laid_out = self._layout_key()

    def _layout_key(self) -> tuple[Any, ...]:
        """The boxes and cords a layout depends on."""
        lines = cast(List[Any], self._lines)
        return (
            tuple(b.id for b in self._boxes),
            tuple((tuple(ln.source), tuple(ln.destination)) for ln in lines),
        )

    def _auto_arrange(self) -> None:
        """Lay out this patcher and its subpatchers that have ``auto_layout``
        on and changed since their last layout."""
        for box in self._boxes:
            sub = getattr(box, "_patcher", None)
            if sub is not None:
                sub._auto_arrange()
        if self._auto_layout and self._laid_out != self._layout_key():
            self.optimize_layout()

    def optimize_layout_subset(
        self, boxes: Iterable["AbstractBox"], *, align_ports: Optional[bool] = None
    ) -> None:
        """Lay out only ``boxes`` and the cords between them.

        Every other box stays put, so logic can be arranged around fixed UI (a
        ``bpatcher`` view, a presentation area). The group keeps its top-left
        corner, and moves down as a whole if it then overlaps a fixed box.
        Like ``optimize_layout``, this is a batch operation; ``align_ports``
        is as there.
        """
        self._arrange_subset(list(boxes), align_ports)
        self._process_pending_comments()

    def _arrange(self, align_ports: Optional[bool] = None) -> None:
        """Run the layout manager, then dock params if enabled.

        Owned comments sit out the layout and are then placed by their owners.
        """
        owned = set(self._comment_owner)
        saved = (self._boxes, self._objects)
        if owned:
            self._boxes = [b for b in self._boxes if b.id not in owned]
            self._objects = {k: v for k, v in self._objects.items() if k not in owned}
        try:
            self._layout_mgr.optimize_layout(align_ports=align_ports)

            # Dock value/UI params next to the object they drive (opt-in).
            if self._param_placement:
                self._layout_mgr.place_params()
        finally:
            self._boxes, self._objects = saved
        self._place_owned_comments()

    def _arrange_subset(
        self, subset: List["AbstractBox"], align_ports: Optional[bool] = None
    ) -> None:
        """Lay out ``subset`` alone, then put it back clear of the other boxes."""
        ids = {b.id for b in subset}
        if not ids:
            return
        fixed = [
            b
            for b in self._boxes
            if b.id not in ids and b.id not in self._comment_owner
        ]
        corner = _top_left(subset)
        saved = (self._boxes, self._objects, self._lines)
        self._boxes = [b for b in self._boxes if b.id in ids]
        self._objects = {k: v for k, v in self._objects.items() if k in ids}
        self._lines = [ln for ln in self._lines if ln.src in ids and ln.dst in ids]
        try:
            self._arrange(align_ports)
        finally:
            self._boxes, self._objects, self._lines = saved

        # back to the original corner, then down until clear of fixed boxes
        x, y = _top_left(subset)
        dx, dy = corner[0] - x, corner[1] - y
        gap = float(self._layout_mgr.pad)
        while True:
            moved = [_shift(b.patching_rect, dx, dy) for b in subset]
            hits = [
                f.patching_rect
                for f in fixed
                if any(_within_gap(r, f.patching_rect, gap) for r in moved)
            ]
            if not hits:
                break
            dy += max(h[1] + h[3] for h in hits) + gap - min(r[1] for r in moved)
        for box, rect in zip(subset, moved):
            if not getattr(box, "pinned", False):
                box.patching_rect = rect
        self._place_owned_comments()

    def lint(self) -> "List[Finding]":
        """Return patch-level lint findings (errors and warnings), errors first.

        Checks connection validity, out-of-range ports, orphaned patchlines,
        duplicate IDs, overlapping objects, off-canvas objects, unknown object
        classes, and inlet/outlet boxes out of creation order. See
        :mod:`py2max.lint`.
        """
        from ..lint import lint as _lint

        return _lint(self)
