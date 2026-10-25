"""Tests for the improved look and feel: title bars, click focus, keybind buttons, and rectangular borders.

Four contracts:
* **Keybind buttons render format:** Buttons render as `key │ label` (no brackets) while keeping `label` intact.
* **Surface click focuses card:** Clicking anywhere on the surface of a StatusCard focuses the card.
* **Numeric keybind dispatch:** Pressing 0-9 inside a focused StatusCard activates the corresponding KeybindButton, but does not interfere when an Input widget is focused.
* **Title bar spans full row with hairline separator:** CollapsibleTitle has `width: 100%` and a solid hairline bottom border.

Mutants planted one at a time, the suite run, the file restored, the count recorded:

    keybind_button.py: render() returns plain label instead of key │ label       1 failure
    status_card.py: on_click does not focus self                                 1 failure
    status_card.py: on_key does not dispatch button press                        1 failure
    devpods.tcss: CollapsibleTitle border-bottom removed                         1 failure
"""

from __future__ import annotations

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Button, Input, Label

from devpods.ui.app import CSS_PATH
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard


class LookAndFeelApp(App):
    CSS_PATH = CSS_PATH

    def __init__(self) -> None:
        super().__init__()
        self.pressed_keys: list[str] = []

    def compose(self) -> ComposeResult:
        with StatusCard("Card One", id="card-1"):
            yield Label("Card one surface text", id="label-1")
            yield KeybindButton("First Action", key=1, id="btn-1")
            yield KeybindButton("Second Action", key=2, id="btn-2")

        with StatusCard("Card Two", id="card-2"):
            yield Label("Card two surface text", id="label-2")
            yield Input(id="input-2")
            yield KeybindButton("Third Action", key=1, id="btn-3")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if isinstance(event.button, KeybindButton) and event.button.key:
            self.pressed_keys.append(f"{event.button.id}:{event.button.key}")


@pytest.mark.asyncio
async def test_keybind_button_rendering_and_label_integrity():
    btn = KeybindButton("New Environment", key=1)
    assert str(btn.label) == "New Environment"
    assert btn.key == "1"
    assert str(btn.render()) == "1 │ New Environment"

    btn_parsed = KeybindButton("2 │ Launch")
    assert str(btn_parsed.label) == "Launch"
    assert btn_parsed.key == "2"
    assert str(btn_parsed.render()) == "2 │ Launch"


@pytest.mark.asyncio
async def test_status_card_surface_click_focuses_card():
    app = LookAndFeelApp()
    async with app.run_test() as pilot:
        card1 = app.query_one("#card-1", StatusCard)
        card2 = app.query_one("#card-2", StatusCard)

        # Click label on surface of card 1
        label1 = app.query_one("#label-1", Label)
        await pilot.click(label1)
        assert app.focused is card1
        assert card1.has_focus

        # Click label on surface of card 2
        label2 = app.query_one("#label-2", Label)
        await pilot.click(label2)
        assert app.focused is card2
        assert card2.has_focus
        assert not card1.has_focus


@pytest.mark.asyncio
async def test_status_card_numeric_keybind_triggers_button():
    app = LookAndFeelApp()
    async with app.run_test() as pilot:
        card1 = app.query_one("#card-1", StatusCard)
        card1.focus()

        # Pressing '1' triggers btn-1 inside card-1
        await pilot.press("1")
        await pilot.pause()
        assert app.pressed_keys == ["btn-1:1"]

        # Pressing '2' triggers btn-2 inside card-1
        await pilot.press("2")
        await pilot.pause()
        assert app.pressed_keys == ["btn-1:1", "btn-2:2"]

        # Focusing an Input stops number keys from triggering card buttons
        inp = app.query_one("#input-2", Input)
        inp.focus()
        await pilot.press("1")
        await pilot.pause()
        assert app.pressed_keys == ["btn-1:1", "btn-2:2"]
        assert inp.value == "1"


@pytest.mark.asyncio
async def test_section_title_bar_has_hairline_separator():
    app = LookAndFeelApp()
    async with app.run_test(size=(80, 24)):
        card = app.query_one("#card-1", StatusCard)
        title = card.query_one("CollapsibleTitle")
        # Verify title bar has border_bottom solid (hairline separator)
        assert title.styles.border_bottom[0] == "solid"
        # Verify title bar spans full width of the card row
        assert title.styles.width.value == 100
        assert title.size.width > 70
