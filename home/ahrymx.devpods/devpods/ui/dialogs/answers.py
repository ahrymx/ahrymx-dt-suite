"""The build half of an environment's `devpods.toml`, as a form you leave.

This used to be a card on the Containerfile page, and being a card is what made
it complicated. The fields sat beside the block they are rendered into, so the
page had to hold a **draft**: the typed-but-unsaved answers, compared against
the file on every keystroke to decide whether Save was live, whether the block
write had to be refused, and whether to say "unsaved" -- and the draft had to
survive a rebuild, because a rebuild throws the fields away.

A modal deletes all of that, not by hiding it but by making it impossible. The
fields exist only while the dialog is up; there is one moment that reads them
(`_spec`) and one thing that happens at that moment (the write). A block
rendered from answers that disagree with the file cannot occur, because there is
never a moment when the page is showing fields and a block at the same time.

What is **not** here is the run half -- the container user's mounts and whether
credentials are mounted -- which belongs to the Mounts page, and the mounts
list, which is edited a row at a time there. So the dialog is handed the spec it
is editing and returns a copy with only its own three fields and the tool sets
replaced: nothing it does not ask about can be lost by saving it.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static

from devpods.core.containerfile import TOOL_SETS, packages_for, unknown_tool_sets
from devpods.core.models import DEFAULT_BASE_IMAGE, EnvironmentSpec
from devpods.core.paths import CONFIG_NAME


class AnswersDialog(ModalScreen[EnvironmentSpec | None]):
    """Base image, container user, apt packages and tool sets. Nothing else."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, env_name: str, spec: EnvironmentSpec) -> None:
        super().__init__()
        self._env_name = env_name
        # A deep copy: the caller's environment record is what the page is
        # drawn from, and a cancelled dialog must leave it as it was.
        self._spec = spec.model_copy(deep=True)
        self._tools: set[str] = set(self._spec.tools)

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog dialog-wide"):
            yield Label(
                f"What {self._env_name} builds from", classes="dialog-question"
            )
            with VerticalScroll(classes="dialog-body"):
                yield Label(
                    f"Stored in {CONFIG_NAME}. The generated block is rendered "
                    "from these, which is why nothing edits the block directly.",
                    classes="field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Label("Base image", classes="field-label")
                    yield Input(
                        value=self._spec.base,
                        id="input-answers-base",
                        placeholder=DEFAULT_BASE_IMAGE,
                    )
                with Horizontal(classes="actions-row"):
                    yield Label("Container user", classes="field-label")
                    yield Input(
                        value=self._spec.container_user,
                        id="input-answers-user",
                        placeholder="your username inside the container",
                    )
                with Horizontal(classes="actions-row"):
                    yield Label("Extra apt packages", classes="field-label")
                    yield Input(
                        value=", ".join(self._spec.apt_packages),
                        id="input-answers-apt",
                        placeholder="comma separated",
                    )
                yield Label("Tool sets", classes="field-label")
                with Horizontal(classes="actions-row"):
                    for name in TOOL_SETS:
                        yield Button(
                            self._chip_label(name),
                            variant="success" if name in self._tools else "default",
                            classes="tool-chip",
                            name=name,
                        )
                # Ticking a set changes what gets installed, and the count is
                # the only visible consequence inside the dialog -- the block
                # itself is on the page behind it.
                yield Static("", id="answers-packages", classes="field-hint")
                unknown = unknown_tool_sets(self._spec)
                if unknown:
                    yield Label(
                        f"{CONFIG_NAME} names tool set(s) devpods does not "
                        f"define: {', '.join(unknown)}. They install nothing, "
                        f"and unticking them here drops them. Known sets: "
                        f"{', '.join(TOOL_SETS)}.",
                        classes="field-warning",
                    )
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-answers-cancel")
                yield Button("Save", variant="primary", id="btn-answers-save")

    def on_mount(self) -> None:
        self._refresh_packages()
        self.query_one("#input-answers-base", Input).focus()

    def _chip_label(self, name: str) -> str:
        """The tick is in the label, not only in the colour.

        A `variant` is the whole of the state on the page this came from,
        because the page rebuilt and the chips were composed again. Here they
        are toggled in place and both halves are set, which also gives the
        state a name a test can read.
        """
        return f"{'✓ ' if name in self._tools else ''}{name}"

    def _refresh_packages(self) -> None:
        """Say how many apt packages the answers now come to.

        Read off a spec built from the fields as they stand, not off the record
        the dialog was opened with: the point of the line is to answer the tick
        that just happened.
        """
        spec = self._harvest()
        self.query_one("#answers-packages", Static).update(
            f"{len(packages_for(spec))} apt package(s) in the generated block."
        )

    def _field(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    def _harvest(self) -> EnvironmentSpec:
        """The spec the dialog would save. The only place the fields are read.

        Everything the dialog does not ask about -- the mounts, the credential
        flag -- comes through from the copy it was opened with, so saving the
        build answers cannot drop the run ones.
        """
        spec = self._spec.model_copy(deep=True)
        # An emptied base field is the default rather than an empty FROM: a
        # Containerfile whose base is "" does not build, and a field somebody
        # cleared is a question they meant to re-answer, not an instruction.
        spec.base = self._field("input-answers-base") or DEFAULT_BASE_IMAGE
        spec.container_user = self._field("input-answers-user")
        spec.apt_packages = [
            part.strip()
            for part in self._field("input-answers-apt").split(",")
            if part.strip()
        ]
        # Drawing order, not the set's: `tools` is written to a file somebody
        # reads, and a list that reorders itself every save is a diff per save.
        spec.tools = [name for name in TOOL_SETS if name in self._tools]
        return spec

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.has_class("tool-chip") and event.button.name:
            name = event.button.name
            if name in self._tools:
                self._tools.discard(name)
            else:
                self._tools.add(name)
            event.button.variant = "success" if name in self._tools else "default"
            event.button.label = self._chip_label(name)
            self._refresh_packages()
        elif event.button.id == "btn-answers-save":
            self.dismiss(self._harvest())
        elif event.button.id == "btn-answers-cancel":
            self.dismiss(None)
