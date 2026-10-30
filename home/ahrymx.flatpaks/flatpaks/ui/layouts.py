"""Custom Textual layouts, and one guard against a crash during a rebuild.

Copied from `home/ahrymx.devpods/devpods/ui/layouts.py`, itself a copy of
`home/ahrymx.settuings/settuings/ui/layouts.py`, deliberately and
not imported, for the reason `services/lazy.py` records: flatpaks installs into
its own virtualenv and the repo's rule is that each package stands alone. Fixes
belong in every copy, and the prose below is that file's own, unedited, so the
two stay diffable.

flatpaks needs both halves of it, and the second is not optional:

* `HorizontalWrapLayout` registers `layout: wrap`, which `.actions-row` uses so
  a row of buttons wraps instead of having its last button clipped off the
  right edge. Without this module imported the stylesheet does not merely lose
  the layout -- it fails to parse, and the app will not start.
* `_install_detached_selection_guard` patches a crash that `ui/views/base.py`
  can cause here exactly as it can there, because `ViewBody._rebuild_once` is
  the same code: between detaching the old widgets and mounting the new ones,
  `self.batch()` holds the compositor still, and a mouse event arriving in that
  window is handed a widget whose `parent` is already `None`.

Importing this module is what registers both, which is why `ui/app.py` and
`ui/views/base.py` each import it for its side effect alone.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual._resolve import resolve_box_models
from textual.geometry import NULL_OFFSET, Region, Size
from textual.layout import ArrangeResult, Layout, WidgetPlacement
from textual.layouts.factory import LAYOUT_MAP

if TYPE_CHECKING:
    from textual.widget import Widget


class HorizontalWrapLayout(Layout):
    """Arrange widgets horizontally from left to right, wrapping onto new rows when needed.

    Textual's built-in `HorizontalLayout` places every child on `y = 0` regardless of
    the container's width, clipping any button or control whose `x + width` exceeds
    the right edge. This layout keeps a single row whenever all children fit, and
    wraps overflowing children onto subsequent rows so `height: auto` containers
    grow vertically instead of clipping horizontally.
    """

    name = "wrap"

    def arrange(
        self, parent: Widget, children: list[Widget], size: Size, greedy: bool = True
    ) -> ArrangeResult:
        parent.pre_layout(self)
        if not children:
            return []

        viewport = parent.app.viewport_size
        child_styles = [child.styles for child in children]
        box_models = resolve_box_models(
            [
                None
                if (s.width is not None and s.width.is_fraction and size.width == 0)
                else s.width
                for s in child_styles
            ],
            children,
            size,
            viewport,
            Size(0, 0),
            resolve_dimension="width",
            greedy=greedy,
        )

        max_width = size.width
        items: list[list[object]] = []
        for widget, (content_width, content_height, box_margin) in zip(
            children, box_models
        ):
            styles = widget.styles
            w = int(content_width.__floor__())
            h = int(content_height.__floor__())
            is_fr = bool(styles.width is not None and styles.width.is_fraction and greedy)
            min_w = (
                int(styles.min_width.value)
                if (styles.min_width is not None and styles.min_width.is_cells)
                else (w if not is_fr else 18)
            )
            max_w = (
                int(styles.max_width.value)
                if (styles.max_width is not None and styles.max_width.is_cells)
                else None
            )
            if is_fr:
                base_w = min_w
            else:
                base_w = max(w, min_w)
                if max_w is not None:
                    base_w = min(base_w, max_w)
            items.append([widget, base_w, h, box_margin, is_fr, min_w, max_w])

        rows: list[list[list[object]]] = []
        current_row: list[list[object]] = []
        x = 0
        prev_margin_right = 0

        for item in items:
            _widget, base_w, _h, box_margin, _is_fr, _min_w, _max_w = item  # type: ignore[misc]
            margin_left = (
                box_margin.left
                if not current_row
                else max(prev_margin_right, box_margin.left)
            )
            if (
                max_width > 0
                and current_row
                and (x + margin_left + base_w + box_margin.right > max_width)
            ):
                rows.append(current_row)
                current_row = [item]
                x = box_margin.left + base_w
                prev_margin_right = box_margin.right
            else:
                current_row.append(item)
                x += margin_left + base_w
                prev_margin_right = box_margin.right

        if current_row:
            rows.append(current_row)

        if max_width > 0:
            for row in rows:
                fr_items = [it for it in row if it[4]]
                if fr_items:
                    used = 0
                    prev_mr = 0
                    for idx, it in enumerate(row):
                        bm = it[3]
                        ml = bm.left if idx == 0 else max(prev_mr, bm.left)
                        used += ml + int(it[1])
                        prev_mr = bm.right
                    used += prev_mr
                    extra = max(0, max_width - used)
                    per_fr = extra // len(fr_items)
                    for it in fr_items:
                        new_w = int(it[5]) + per_fr
                        if it[6] is not None:
                            new_w = min(new_w, int(it[6]))
                        it[1] = new_w

        placements: list[WidgetPlacement] = []
        y = 0
        for row in rows:
            x = 0
            row_height = 0
            prev_margin_right = 0
            for idx, item in enumerate(row):
                widget, w, h, box_margin, _is_fr, _min_w, _max_w = item  # type: ignore[misc]
                margin_left = (
                    box_margin.left
                    if idx == 0
                    else max(prev_margin_right, box_margin.left)
                )
                x += margin_left
                if max_width > 0 and idx == 0 and (x + w + box_margin.right > max_width):
                    w = max(1, max_width - x - box_margin.right)

                styles = widget.styles
                overlay = styles.overlay == "screen"
                offset = (
                    styles.offset.resolve(Size(w, h), viewport)
                    if styles.has_rule("offset")
                    else NULL_OFFSET
                )
                absolute = styles.has_rule("position") and styles.position == "absolute"
                region = Region(x, y + box_margin.top, w, h)
                placements.append(
                    WidgetPlacement(
                        region,
                        offset,
                        box_margin,
                        widget,
                        0,
                        False,
                        overlay,
                        absolute,
                    )
                )
                if not overlay and not absolute:
                    x += w
                    prev_margin_right = box_margin.right
                    row_height = max(row_height, box_margin.top + h + box_margin.bottom)
            y += row_height

        return placements


def _install_detached_selection_guard() -> None:
    """Prevent Textual's Screen selection handler from crashing on detached widgets.

    During an async view rebuild (`ViewBody._rebuild_once`), old child widgets are
    detached (`widget.parent is None`) while `self.batch()` defers the next
    compositor reflow until the replacement widgets finish mounting. If a
    `MouseDown` or `MouseMove` arrives in that window, `Screen._compositor` can
    still return the detached widget from `get_widget_and_offset_at()`, causing
    `Screen._forward_event` to compute `container = content_widget.parent` (`None`)
    and raise `AttributeError: 'NoneType' object has no attribute 'region'`.
    """
    from textual.screen import Screen

    orig = Screen.get_widget_and_offset_at
    if getattr(orig, "_flatpaks_guarded", False):
        return

    def _guarded_get_widget_and_offset_at(
        self: Screen, x: int, y: int
    ) -> tuple[Widget | None, object]:
        widget, offset = orig(self, x, y)
        if widget is not None and not isinstance(widget, Screen) and widget.parent is None:
            return None, None
        return widget, offset

    _guarded_get_widget_and_offset_at._flatpaks_guarded = True  # type: ignore[attr-defined]
    Screen.get_widget_and_offset_at = _guarded_get_widget_and_offset_at  # type: ignore[method-assign]


def register_layouts() -> None:
    """Ensure custom flatpaks layouts are registered in Textual's LAYOUT_MAP."""
    LAYOUT_MAP["wrap"] = HorizontalWrapLayout
    _install_detached_selection_guard()


register_layouts()

