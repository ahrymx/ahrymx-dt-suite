"""Show what a `devpods.conf` gave up, and ask before replacing it.

This is the one dialog in devpods that exists to show a *report* rather than to
ask a question, and the report is the point. A migration that silently wrote
what it understood would be the worst version of this feature: the lines it
could not read are exactly the ones somebody wrote on purpose -- a `$WORKTREE`
that only means something in their shell, a mount guarded by an `if` -- and
finding them gone a week later, from a file that has been renamed, is not
recoverable by reading the new file.

So the dialog lists three things before the button does anything:

* what was recovered, as the answers the toml will hold;
* every line that held something devpods will not expand, with its text;
* every line the reader did not recognise at all.

`clean` on the report means "the file was fully understood", and the dialog
says so in as many words, because an empty list has to be readable as good news
rather than as a list that failed to render.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Label

from devpods.core.config import LegacyRead
from devpods.core.paths import CONFIG_NAME, LEGACY_CONFIG_NAME


class MigrateDialog(ModalScreen[bool]):
    """The legacy conf, read and reported, with a Migrate button under it."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "dismiss_no", "Cancel", show=False),
    ]

    def __init__(self, env_name: str, report: LegacyRead) -> None:
        super().__init__()
        self._env_name = env_name
        self._report = report

    def compose(self) -> ComposeResult:
        report = self._report
        with Vertical(classes="dialog dialog-wide"):
            yield Label(
                f"Migrate {self._env_name}'s {LEGACY_CONFIG_NAME} to {CONFIG_NAME}?",
                classes="dialog-question",
            )
            with VerticalScroll(classes="dialog-body"):
                yield Label("Recovered", classes="dialog-section")
                yield Label(
                    f"container user: {report.spec.container_user or '(not set)'}",
                    classes="field-hint",
                )
                yield Label(
                    "credential mounts: "
                    f"{'on' if report.spec.auto_mount_credentials else 'off'}",
                    classes="field-hint",
                )
                if report.spec.mounts:
                    for mount in report.spec.mounts:
                        yield Label(f"mount: {mount.spec}", classes="field-hint")
                else:
                    yield Label("no extra mounts", classes="field-hint")

                if report.unmigratable:
                    yield Label("Left behind: not expandable", classes="dialog-section")
                    yield Label(
                        "Only ~, $HOME and $CONTAINER_USERNAME are substituted. "
                        "These lines are kept in the renamed file for you to redo "
                        "by hand.",
                        classes="field-warning",
                    )
                    for line in report.unmigratable:
                        yield Label(line, classes="code-line")

                if report.unrecognised:
                    yield Label("Left behind: not understood", classes="dialog-section")
                    yield Label(
                        "The reader does not evaluate shell, so anything that is "
                        "not one of the three documented assignments is reported "
                        "rather than guessed at.",
                        classes="field-warning",
                    )
                    for line in report.unrecognised:
                        yield Label(line, classes="code-line")

                if report.clean:
                    yield Label(
                        "Every line in the file was understood; nothing will be "
                        "left behind.",
                        classes="field-hint",
                    )

                yield Label("What the button does", classes="dialog-section")
                yield Label(
                    f"Writes {CONFIG_NAME} beside the conf, then renames the conf "
                    f"to {LEGACY_CONFIG_NAME}.migrated. The conf is never removed "
                    "and never written to.",
                    classes="field-hint",
                )
            with Horizontal(classes="actions-row"):
                yield Button("Not now", id="btn-migrate-no")
                yield Button("Migrate", variant="primary", id="btn-migrate-yes")

    def on_mount(self) -> None:
        self.query_one("#btn-migrate-no", Button).focus()

    def action_dismiss_no(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "btn-migrate-yes")
