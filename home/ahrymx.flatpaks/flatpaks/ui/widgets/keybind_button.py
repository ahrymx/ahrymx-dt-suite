"""A rectangular button with keybind indicator division 'key │ label'.

Copied from `home/ahrymx.devpods/devpods/ui/widgets/keybind_button.py`,
not imported: each package in this repo installs into its own virtualenv and
stands alone. Fixes belong in both copies.
"""

from __future__ import annotations

from rich.cells import cell_len
from rich.text import Text
from textual.app import RenderResult
from textual.content import Content
from textual.geometry import Size
from textual.widgets import Button
from textual.widgets.button import ButtonVariant


class KeybindButton(Button):
    """Button displaying a rectangular keybind division, e.g. 1 │ Save."""

    def __init__(
        self,
        label: str,
        key: str | int | None = None,
        *,
        variant: ButtonVariant = "default",
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        if key is None:
            if " │ " in label:
                k, rest = label.split(" │ ", 1)
                key = k.strip()
                label = rest
            elif "|" in label:
                k, rest = label.split("|", 1)
                key = k.strip("[] ")
                label = rest.strip("[] ")
        self.key: str | None = str(key) if key is not None else None
        super().__init__(
            label,
            variant=variant,
            name=name,
            id=id,
            classes=classes,
            disabled=disabled,
        )

    def render(self) -> RenderResult:
        if self.key is not None:
            t = Text()
            t.append(self.key, style="bold")
            t.append(" │ ", style="dim")
            t.append(str(self.label), style="")
            return Content.from_rich_text(t)
        return super().render()

    def get_content_width(self, container: Size, viewport: Size) -> int:
        rendered = self.render()
        if isinstance(rendered, Content):
            plain = rendered.plain
        else:
            plain = str(rendered)
        try:
            return max([cell_len(line) for line in plain.splitlines()]) + 2
        except ValueError:
            return 2
