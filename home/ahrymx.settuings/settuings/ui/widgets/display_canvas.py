"""Interactive visual layout canvas for connected displays."""

from __future__ import annotations

from collections.abc import Sequence

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Static

import settuings.ui.layouts as _layouts  # noqa: F401
from settuings.core.models import Output


class DisplayLayoutCanvas(Widget):
    """Visual diagram showing monitor arrangement in virtual desktop space."""

    DEFAULT_CSS = """
    DisplayLayoutCanvas {
        height: auto;
        min-height: 8;
        background: $surface;
        border: solid $accent;
        padding: 0 1;
        margin-bottom: 1;
    }
    DisplayLayoutCanvas > Vertical {
        height: auto;
    }
    DisplayLayoutCanvas #canvas-art {
        height: auto;
        min-height: 5;
        content-align: center middle;
        margin-bottom: 0;
    }
    DisplayLayoutCanvas #monitor-buttons-row {
        layout: wrap;
        height: auto;
        min-height: 1;
        align: center top;
    }
    DisplayLayoutCanvas Button.monitor-select-btn {
        margin: 0 1;
        min-width: 0;
        padding: 0 1;
    }
    """

    class Selected(Message):
        """Emitted when a monitor is selected."""

        def __init__(self, output_name: str) -> None:
            super().__init__()
            self.output_name = output_name

    def __init__(
        self,
        outputs: Sequence[Output],
        selected_name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self._outputs = list(outputs)
        self._selected_name = selected_name or (outputs[0].name if outputs else "")

    @property
    def selected_name(self) -> str:
        return self._selected_name

    @selected_name.setter
    def selected_name(self, name: str) -> None:
        if self._selected_name != name:
            self._selected_name = name
            self.refresh_canvas()
            self.post_message(self.Selected(name))

    def update_outputs(self, outputs: Sequence[Output], selected_name: str | None = None) -> None:
        self._outputs = list(outputs)
        if selected_name:
            self._selected_name = selected_name
        elif not any(o.name == self._selected_name for o in self._outputs) and self._outputs:
            self._selected_name = self._outputs[0].name
        self.refresh_canvas()

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(id="canvas-art")
            with Horizontal(id="monitor-buttons-row"):
                for out in self._outputs:
                    variant = "primary" if out.name == self._selected_name else "default"
                    yield Button(
                        out.name,
                        variant=variant,
                        id=f"mon-btn-{out.name}",
                        classes="monitor-select-btn",
                    )

    def on_mount(self) -> None:
        self.refresh_canvas()

    def on_resize(self, _event: events.Resize) -> None:
        self.refresh_canvas()

    def refresh_canvas(self) -> None:
        """Render the ASCII / rich text diagram of monitors."""
        try:
            art_widget = self.query_one("#canvas-art", Static)
        except Exception:
            return

        text = Text()

        if not self._outputs:
            text.append("No display outputs detected.", style="dim italic")
            art_widget.update(text)
            return

        width = 24
        card_cell_width = width + 2
        avail_width = self.content_region.width or (len(self._outputs) * card_cell_width)
        per_row = max(1, avail_width // card_cell_width)

        all_lines: list[Text] = []
        for row_start in range(0, len(self._outputs), per_row):
            chunk = self._outputs[row_start : row_start + per_row]
            card_lines: list[Text] = [Text() for _ in range(7)]

            for out in chunk:
                is_sel = out.name == self._selected_name
                border_style = (
                    "bold #bb9af7" if is_sel else ("#9ece6a" if out.active else "dim #565f89")
                )
                name_style = (
                    "bold #ffffff on #3b4261"
                    if is_sel
                    else ("bold #9ece6a" if out.active else "dim #7a819e")
                )
                info_style = "bold #c0caf5" if is_sel else "#a9b1d6"

                name_str = f" {out.name} "
                if not out.active:
                    name_str += "[OFF]"
                elif out.primary:
                    name_str += "[PRI]"

                res_str = out.resolution_label
                if out.current_mode and out.current_mode.refresh_rate:
                    res_str += f" @ {out.current_mode.refresh_rate:.0f}Hz"

                scale_str = f"Scale: {out.scale:.2f}x"
                pos_str = f"Pos: ({out.position.x}, {out.position.y})"

                # Line 0: Top border
                card_lines[0].append(" ╭" + "─" * (width - 2) + "╮ ", style=border_style)
                # Line 1: Name header
                c1 = Text(" │ ")
                c1.append(name_str.center(width - 4), style=name_style)
                c1.append(" │ ")
                card_lines[1].append(c1)
                # Line 2: Separator
                card_lines[2].append(" ├" + "─" * (width - 2) + "┤ ", style=border_style)
                # Line 3: Resolution & refresh
                c3 = Text(" │ ")
                c3.append(res_str.center(width - 4), style=info_style)
                c3.append(" │ ")
                card_lines[3].append(c3)
                # Line 4: Scale
                c4 = Text(" │ ")
                c4.append(scale_str.center(width - 4), style="dim #9aa5ce")
                c4.append(" │ ")
                card_lines[4].append(c4)
                # Line 5: Position
                c5 = Text(" │ ")
                c5.append(pos_str.center(width - 4), style="dim #9aa5ce")
                c5.append(" │ ")
                card_lines[5].append(c5)
                # Line 6: Bottom border
                card_lines[6].append(" ╰" + "─" * (width - 2) + "╯ ", style=border_style)

            all_lines.extend(card_lines)

        combined = Text("\n").join(all_lines)
        art_widget.update(combined)

        # Update button variants
        for out in self._outputs:
            try:
                btn = self.query_one(f"#mon-btn-{out.name}", Button)
                btn.variant = "primary" if out.name == self._selected_name else "default"
            except Exception:
                pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("mon-btn-"):
            name = btn_id.replace("mon-btn-", "")
            self.selected_name = name
