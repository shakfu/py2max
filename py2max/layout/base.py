"""Base layout manager for py2max patches.

This module provides the base LayoutManager class that all layout managers inherit from.
"""

from typing import Any, Dict, List, Optional, Tuple, cast

from py2max.core.abstract import AbstractLayoutManager, AbstractPatcher
from py2max.core.common import Rect
from py2max.maxref import MAXCLASS_DEFAULTS
from py2max.utils import object_name

from .graph import PatchGraph

# Value/UI "param" objects: their role is to set a value on one object's inlet,
# so they read better docked next to that object than spread through the graph.
PARAM_MAXCLASSES = frozenset(
    {"flonum", "number", "message", "toggle", "slider", "dial"}
)


# approximate width of a Max inlet/outlet; ports spread edge to edge
_PORT_W = 7.0


def _port_x(rect: Rect, n_ports: int, port: int) -> float:
    """Offset of ``port`` from the box's left edge (a lone port sits left)."""
    if n_ports <= 1:
        return 0.0
    return (rect.w - _PORT_W) * min(port, n_ports - 1) / (n_ports - 1)


def _overlaps(a: Rect, b: Rect, gap: float) -> bool:
    return (
        a.x < b.x + b.w + gap
        and b.x < a.x + a.w + gap
        and a.y < b.y + b.h + gap
        and b.y < a.y + a.h + gap
    )


def _is_param(box: object) -> bool:
    """True for a value/UI control that parameterizes another object."""
    mc = getattr(box, "maxclass", "") or ""
    return mc in PARAM_MAXCLASSES or mc.startswith("live.")


def _is_pinned(box: object) -> bool:
    """True for a box the caller pinned (``pinned=True``): no layout moves it."""
    return bool(getattr(box, "pinned", False))


def _is_anchor(v: float) -> bool:
    """A default-rect coordinate that is a fraction of the window."""
    return 0.0 < v <= 1.0


class LayoutManager(AbstractLayoutManager):
    """Basic horizontal layout manager.

    Provides simple left-to-right object positioning with wrapping.
    This is a legacy layout manager; consider using GridLayoutManager
    for new projects.

    Args:
        parent: The parent patcher object.
        pad: Padding between objects (default: 48.0).
        box_width: Default object width (default: 66.0).
        box_height: Default object height (default: 22.0).
        comment_pad: Padding for comments (default: 2).
    """

    DEFAULT_PAD = 1.5 * 32.0
    DEFAULT_BOX_WIDTH = 66.0
    DEFAULT_BOX_HEIGHT = 22.0
    DEFAULT_COMMENT_PAD = 2

    # optimize_layout()'s align_ports when the call leaves it unset
    align_ports = False

    def __init__(
        self,
        parent: AbstractPatcher,
        pad: Optional[int] = None,
        box_width: Optional[int] = None,
        box_height: Optional[int] = None,
        comment_pad: Optional[int] = None,
    ):
        self.parent = parent
        self.pad = pad or self.DEFAULT_PAD
        self.box_width = box_width or self.DEFAULT_BOX_WIDTH
        self.box_height = box_height or self.DEFAULT_BOX_HEIGHT
        self.comment_pad = comment_pad or self.DEFAULT_COMMENT_PAD
        self.x_layout_counter = 0
        self.y_layout_counter = 0
        self.prior_rect = None
        self.mclass_rect = None
        # port order captured at the start of optimize_layout
        self._port_order_before: Dict[str, List[Any]] = {}

    def get_rect_from_maxclass(self, maxclass: str) -> Optional[Rect]:
        """Retrieve default rectangle for a Max object class.

        Args:
            maxclass: The Max object class name.

        Returns:
            Default Rect for the object class, or None if not found.
        """
        try:
            return cast(Rect, MAXCLASS_DEFAULTS[maxclass]["patching_rect"])
        except KeyError:
            return None

    def box_dims(self, obj: object) -> tuple[float, float]:
        """Return an object's own (width, height) for repositioning.

        Optimizers place objects on a uniform grid sized by ``box_width`` /
        ``box_height``, but they must not *write back* those defaults as the
        object's size -- doing so squashes every UI object (``dial``, ``scope~``,
        ``function``, ``live.*``, comments) down to text-box dimensions (L2).
        Read the object's existing rect and keep its real w/h, falling back to
        the manager defaults only when it has no usable rect. Works whether the
        rect is a ``Rect`` namedtuple (programmatic) or a plain list (loaded).
        """
        rect = getattr(obj, "patching_rect", None)
        try:
            if rect is not None and len(rect) >= 4:
                w, h = float(rect[2]), float(rect[3])
                if w and h:
                    return w, h
        except (TypeError, ValueError):
            # A malformed patching_rect (e.g. a string from a misused add_*
            # call) must not crash layout; fall back to the manager defaults.
            pass
        return float(self.box_width), float(self.box_height)

    def get_absolute_pos(self, rect: Rect) -> Rect:
        """returns an absolute position for the object"""
        x, y, w, h = rect

        pad = self.pad

        # right-anchored boxes step in by their width; left-anchored keep x
        if x > 0.5 * self.parent.width:
            x1 = x - (w + pad)
            x = x1 - (x1 - self.parent.width) if x1 > self.parent.width else x1

        y1 = y - (h + pad)
        y = y1 - (y1 - self.parent.height) if y1 > self.parent.height else y1

        return Rect(x, y, w, h)

    def get_relative_pos(self, rect: Rect) -> Rect:
        """Returns a relative position for the object.

        Subclasses override this; the base returns ``rect`` unchanged, so a
        bare ``LayoutManager`` stacks every box at (0, 0).
        """
        return rect

    def get_pos(self, maxclass: Optional[str] = None) -> Rect:
        """Get the next position for object placement.

        Calculates the next position for an object based on the current
        layout state and optional object class defaults.

        Args:
            maxclass: Optional Max object class for size defaults.

        Returns:
            Rect specifying the position and size for the next object.
        """
        x = 0.0
        y = 0.0
        w = self.box_width  # 66.0
        h = self.box_height  # 22.0

        if maxclass:
            mclass_rect = self.get_rect_from_maxclass(maxclass)
            # x/y in (0, 1] anchor the class to the window (ezdac~ bottom-left);
            # larger values are absolute coordinates from a captured patch
            if mclass_rect and (_is_anchor(mclass_rect.x) or _is_anchor(mclass_rect.y)):
                if _is_anchor(mclass_rect.x):
                    x = float(mclass_rect.x * self.parent.width)
                if _is_anchor(mclass_rect.y):
                    y = float(mclass_rect.y * self.parent.height)

                _rect = Rect(x, y, mclass_rect.w, mclass_rect.h)
                return self.get_absolute_pos(_rect)

        _rect = Rect(x, y, w, h)
        return self.get_relative_pos(_rect)

    @property
    def patcher_rect(self) -> Rect:
        """return rect coordinates of the parent patcher"""
        return self.parent.rect

    # Comment placement next to an object. ``size`` is the comment's own
    # (w, h); it defaults to the object's, which suits a same-sized label.

    def above(self, rect: Rect, size: Optional[Tuple[float, float]] = None) -> Rect:
        """Return a position of a comment above the object"""
        x, y, w, h = rect
        cw, ch = size or (w, h)
        return Rect(x, y - ch - self.comment_pad, cw, ch)

    def below(self, rect: Rect, size: Optional[Tuple[float, float]] = None) -> Rect:
        """Return a position of a comment below the object"""
        x, y, w, h = rect
        cw, ch = size or (w, h)
        return Rect(x, y + h + self.comment_pad, cw, ch)

    def left(self, rect: Rect, size: Optional[Tuple[float, float]] = None) -> Rect:
        """Return a position of a comment left of the object"""
        x, y, w, h = rect
        cw, ch = size or (w, h)
        return Rect(x - (cw + self.comment_pad), y, cw, ch)

    def right(self, rect: Rect, size: Optional[Tuple[float, float]] = None) -> Rect:
        """Return a position of a comment right of the object"""
        x, y, w, h = rect
        cw, ch = size or (w, h)
        return Rect(x + (w + self.comment_pad), y, cw, ch)

    def prevent_overlaps(self, min_gap: float = 10.0, max_iterations: int = 50) -> int:
        """Iteratively push overlapping objects apart.

        This method should be called after layout optimization to ensure
        no objects overlap. It uses an iterative approach where overlapping
        objects are pushed apart in the direction of their center offset.

        Args:
            min_gap: Minimum gap between objects in pixels.
            max_iterations: Maximum number of iterations to prevent infinite loops.

        Returns:
            Number of iterations performed (0 if no overlaps found).
        """
        objects = [
            o for o in self.parent._objects.values() if hasattr(o, "patching_rect")
        ]
        if len(objects) < 2:
            return 0

        def order(o: Any) -> Tuple[bool, float, float]:
            # pinned boxes first: they never move, so the others clear them
            return (not _is_pinned(o), o.patching_rect.y, o.patching_rect.x)

        def overlapping(a: Rect, b: Rect) -> bool:
            return (
                a.x < b.x + b.w + min_gap
                and b.x < a.x + a.w + min_gap
                and a.y < b.y + b.h + min_gap
                and b.y < a.y + a.h + min_gap
            )

        iterations_performed = 0
        for iteration in range(max_iterations):
            # Sweep in reading order and push each object clear of any *earlier*
            # one it overlaps, along the axis of least penetration. Objects only
            # move away from earlier ones (never back into them), so the total
            # displacement is monotone and the sweep converges. A symmetric
            # pairwise push instead oscillates on dense clusters and never
            # settles. Real layout-manager output is already overlap-free, so
            # this is a safety net rather than the primary placement.
            objects.sort(key=order)
            moved = False
            for i in range(1, len(objects)):
                if _is_pinned(objects[i]):
                    continue
                ri = objects[i].patching_rect
                original = ri
                for j in range(i):
                    rj = objects[j].patching_rect
                    if not overlapping(ri, rj):
                        continue
                    # any push counts: pushes that cancel out leave the box
                    # where it started, still overlapping
                    moved = True
                    pen_x = min(ri.x + ri.w, rj.x + rj.w) - max(ri.x, rj.x) + min_gap
                    pen_y = min(ri.y + ri.h, rj.y + rj.h) - max(ri.y, rj.y) + min_gap
                    if pen_x <= pen_y:
                        if ri.x + ri.w / 2 >= rj.x + rj.w / 2:
                            nx = rj.x + rj.w + min_gap
                        else:
                            nx = max(self.pad, rj.x - ri.w - min_gap)
                        ri = Rect(nx, ri.y, ri.w, ri.h)
                    else:
                        if ri.y + ri.h / 2 >= rj.y + rj.h / 2:
                            ny = rj.y + rj.h + min_gap
                        else:
                            ny = max(self.pad, rj.y - ri.h - min_gap)
                        ri = Rect(ri.x, ny, ri.w, ri.h)
                if ri != original:
                    objects[i].patching_rect = ri
            iterations_performed = iteration + 1
            if not moved:
                break
        else:
            objects.sort(key=order)
            self._push_down(objects, overlapping, min_gap)

        return iterations_performed

    @staticmethod
    def _push_down(objects: List[Any], overlapping: Any, min_gap: float) -> None:
        """Clear overlaps the sweeps left, moving boxes down only.

        ``objects`` must be in ``prevent_overlaps`` order: pinned boxes first.

        The sweeps can trade one overlap for another: a box pushed left is
        clamped at the margin and may land on a neighbour. Here each box, in
        reading order, drops below any earlier box it still overlaps. Every
        move increases y, so this always terminates overlap-free.
        """
        for i in range(1, len(objects)):
            if _is_pinned(objects[i]):
                continue
            r = objects[i].patching_rect
            moved = True
            while moved:
                moved = False
                for j in range(i):
                    rj = objects[j].patching_rect
                    if overlapping(r, rj):
                        r = Rect(r.x, rj.y + rj.h + min_gap, r.w, r.h)
                        moved = True
            objects[i].patching_rect = r

    def place_params(self, direction: Optional[str] = None, gap: float = 8.0) -> None:
        """Dock value/UI 'param' objects next to the single object they drive.

        A param (number box, toggle, slider, dial, message, ``live.*``) whose
        outgoing connections all go to one non-param target is repositioned
        adjacent to that target, perpendicular to the signal flow -- above the
        target for a horizontal flow, to its left for a vertical flow -- and
        aligned to the inlet it feeds. This keeps value controls with their
        object instead of spread through the signal graph.

        Runs after the main layout as the final placement pass. ``direction``
        defaults to the manager's ``flow_direction``.
        """
        objects = self.parent._objects

        # outgoing edges per source: source_id -> [(inlet, target_id), ...]
        out_edges: Dict[str, List[Tuple[int, str]]] = {}
        for line in self.parent._lines:
            source = getattr(line, "source", None)
            destination = getattr(line, "destination", None)
            if not source or not destination:
                continue
            inlet = int(destination[1]) if len(destination) > 1 else 0
            out_edges.setdefault(source[0], []).append((inlet, destination[0]))

        # a param drives exactly one non-param target -> group by that target
        by_target: Dict[str, List[Tuple[int, Any]]] = {}
        for src_id, edges in out_edges.items():
            box = objects.get(src_id)
            if box is None or not _is_param(box) or _is_pinned(box):
                continue
            targets = {t for _, t in edges}
            if len(targets) != 1:
                continue
            target_id = next(iter(targets))
            target = objects.get(target_id)
            if target is None or _is_param(target):
                continue
            inlet = min(i for i, _ in edges)
            by_target.setdefault(target_id, []).append((inlet, box))

        if not by_target:
            return

        direction = direction or getattr(self, "flow_direction", "horizontal")
        left_side = direction in ("vertical", "column")
        for target_id, params in by_target.items():
            params.sort(key=lambda p: p[0])
            self._dock_params(objects[target_id], params, left_side, gap)

        self.prevent_overlaps()

    def _dock_params(
        self,
        target: Any,
        params: List[Tuple[int, Any]],
        left_side: bool,
        gap: float,
    ) -> None:
        """Position a target's param satellites (params sorted by inlet).

        Docks on the perpendicular side that has room: left of the target when a
        vertical flow leaves space, otherwise right; above for a horizontal flow,
        otherwise below. This keeps params clear of a flow that hugs an edge.
        """
        tr = target.patching_rect
        tx, ty, tw, th = float(tr[0]), float(tr[1]), float(tr[2]), float(tr[3])
        n_inlets = int(getattr(target, "numinlets", 1) or 1)

        if left_side:
            max_w = max(float(b.patching_rect[2]) for _, b in params)
            x = tx - max_w - gap
            if x < self.pad:  # no room on the left -> dock on the right
                x = tx + tw + gap
            y = ty
            for _, box in params:
                bw, bh = float(box.patching_rect[2]), float(box.patching_rect[3])
                box.patching_rect = Rect(x, y, bw, bh)
                y += bh + gap
            return

        max_h = max(float(b.patching_rect[3]) for _, b in params)
        y = ty - max_h - gap
        if y < self.pad:  # no room above -> dock below
            y = ty + th + gap
        if len(params) == 1:
            inlet, box = params[0]
            bw = float(box.patching_rect[2])
            cx = self._inlet_center_x(tx, tw, n_inlets, inlet)
            box.patching_rect = Rect(
                max(self.pad, cx - bw / 2), y, bw, box.patching_rect[3]
            )
        else:
            # pack params as a centered row, in inlet order
            widths = [float(b.patching_rect[2]) for _, b in params]
            row_w = sum(widths) + gap * (len(params) - 1)
            x = max(self.pad, tx + tw / 2 - row_w / 2)
            for (_, box), bw in zip(params, widths):
                box.patching_rect = Rect(x, y, bw, float(box.patching_rect[3]))
                x += bw + gap

    @staticmethod
    def _inlet_center_x(tx: float, tw: float, n_inlets: int, inlet: int) -> float:
        """Approximate x of the center of ``inlet`` on a box (Max spreads inlets
        edge-to-edge across the top)."""
        if n_inlets <= 1:
            return tx + tw / 2
        return tx + tw * min(inlet, n_inlets - 1) / (n_inlets - 1)

    def optimize_layout(self, *, align_ports: Optional[bool] = None) -> None:
        """Arrange every object in the patch (batch, whole-patch layout).

        This is py2max's batch layout entry point: it always performs a full
        layout of the entire patch. Subclasses implement their algorithm in
        ``_full_layout()``.

        Interactive, per-edit ("incremental") relayout is intentionally out of
        scope for py2max; it belongs to the editor/server that owns the live
        editing session. See ``docs/auto-layout.md`` in py2max-server.

        Args:
            align_ports: Shift boxes sideways so each cord from a box above
                drops straight (see ``_align_ports``). ``None`` uses the
                manager's ``align_ports``.
        """
        self._port_order_before = before = self._port_order()
        saved = [(b, b.patching_rect) for b in self.parent._boxes if _is_pinned(b)]
        self._full_layout()
        # Most managers place every box; put pinned ones back, then clear the
        # boxes that landed on them.
        moved = False
        for box, rect in saved:
            if box.patching_rect != rect:
                box.patching_rect = rect
                moved = True
        if moved:
            self.prevent_overlaps()
        if self.align_ports if align_ports is None else align_ports:
            self._align_ports()
        self._restore_port_order(before)
        # layouts and the overlap pass can run past the window; grow it so the
        # whole patch is visible when opened
        self._fit_window(list(self.parent._boxes))

    def _signal_rank(self) -> Dict[str, int]:
        """Each box id's position in signal order (ties by creation order)."""
        ids = [b.id for b in self.parent._boxes if b.id]
        order = PatchGraph(self.parent._lines, nodes=ids).signal_order()
        return {box_id: i for i, box_id in enumerate(order)}

    def _align_ports(self, gap: float = 10.0) -> None:
        """Shift layout-placed boxes sideways so their input cord drops straight.

        Each box takes the x that puts its lowest connected inlet under the
        outlet feeding it; only cords from a box above qualify, in any layout.
        Window-anchored boxes (``ezdac~``) move too, keeping their y. Boxes with
        an explicit rect, and pinned boxes, never move. A move is skipped if the
        box or the cord would hit another box.
        """
        parent = self.parent
        slots: Dict[str, Any] = getattr(parent, "_auto_slots", {})
        feeds: Dict[str, Any] = {}
        for line in cast(List[Any], parent._lines):
            if len(line.source) < 2 or len(line.destination) < 2:
                continue
            cur = feeds.get(line.dst)
            if cur is None or int(line.destination[1]) < int(cur.destination[1]):
                feeds[line.dst] = line
        rank = self._signal_rank()
        boxes = sorted(
            (
                b
                for b in parent._boxes
                if b.id in slots and b.id in feeds and not _is_pinned(b)
            ),
            key=lambda b: rank[cast(str, b.id)],
        )
        for box in boxes:
            line = feeds[cast(str, box.id)]
            src = parent._objects.get(line.src)
            if src is None or src is box:
                continue
            s, r = Rect(*src.patching_rect[:4]), Rect(*box.patching_rect[:4])
            if s.y + s.h > r.y:  # source not above: no straight drop
                continue
            cx = s.x + _port_x(s, src.numoutlets, int(line.source[1]))
            x = cx - _port_x(r, box.numinlets, int(line.destination[1]))
            if x < 0 or x == r.x:
                continue
            moved = Rect(x, r.y, r.w, r.h)
            cord = Rect(cx, s.y + s.h, _PORT_W, r.y - s.y - s.h)
            others = [
                o.patching_rect for o in parent._boxes if o is not box and o is not src
            ]
            if any(_overlaps(moved, o, gap) or _overlaps(cord, o, 0.0) for o in others):
                continue
            box.patching_rect = moved

    def _fit_window(self, boxes: List[Any]) -> None:
        """Grow the patcher window so every laid-out box is fully visible."""
        if not boxes:
            return
        max_x = max(b.patching_rect[0] + b.patching_rect[2] for b in boxes)
        max_y = max(b.patching_rect[1] + b.patching_rect[3] for b in boxes)
        rect = self.parent.rect
        x, y, w, h = rect[0], rect[1], rect[2], rect[3]
        new_w = max(w, max_x + self.pad)
        new_h = max(h, max_y + self.pad)
        if (new_w, new_h) != (w, h):
            self.parent.rect = Rect(x, y, new_w, new_h)

    def _port_order(self) -> Dict[str, List[Any]]:
        """``inlet``/``outlet`` boxes in port-number order: by x, then creation."""
        order: Dict[str, List[Any]] = {}
        for kind in ("inlet", "outlet"):
            # a pinned port keeps its place, even if that renumbers ports
            ports = [
                b
                for b in self.parent._boxes
                if object_name(b) == kind and not _is_pinned(b)
            ]
            order[kind] = sorted(ports, key=lambda b: b.patching_rect[0])
        return order

    def _restore_port_order(self, order: Dict[str, List[Any]]) -> None:
        """Give ports back the left-to-right order they had before layout.

        Max numbers a patcher's ports by x position, so a layout that reorders
        them silently rewires every cord to the patcher. The boxes trade
        positions among themselves, so no new space is occupied.
        """
        for ports in order.values():
            if len(ports) < 2:
                continue
            slots = sorted((b.patching_rect.x, b.patching_rect.y) for b in ports)
            prev_x = None
            for box, (x, y) in zip(ports, slots):
                if prev_x is not None and x <= prev_x:
                    x = prev_x + 1.0  # equal x leaves the order undefined
                r = box.patching_rect
                box.patching_rect = Rect(x, y, r.w, r.h)
                prev_x = x

    def _full_layout(self) -> None:
        """Perform full layout optimization.

        Subclasses should override this method to implement their
        full layout algorithm.
        """
        pass
