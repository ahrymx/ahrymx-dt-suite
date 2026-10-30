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
is editing and returns a copy with only its own three fields replaced:
nothing it does not ask about can be lost by saving it.
"""

from __future__ import annotations

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from devpods.core.containerfile import packages_for
from devpods.core.models import EnvironmentSpec
from devpods.core.paths import CONFIG_NAME
from devpods.ui.format import base_options


class AnswersDialog(ModalScreen[EnvironmentSpec | None]):
    """Base image, container user and apt packages. Nothing else."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(
        self, env_name: str, spec: EnvironmentSpec, fixed_base: str | None = None
    ) -> None:
        super().__init__()
        self._env_name = env_name
        #: A base the environment is always built on, drawn as a line and not
        #: offered -- devpods' own environment. None for every other one.
        self._fixed_base = fixed_base
        # A deep copy: the caller's environment record is what the page is
        # drawn from, and a cancelled dialog must leave it as it was.
        self._spec = spec.model_copy(deep=True)

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog dialog-wide"):
            yield Label(
                f"What {self._env_name} builds from", classes="dialog-question"
            )
            with VerticalScroll(classes="dialog-body"):
                yield Label(
                    f"Stored in {CONFIG_NAME}; the generated block is rendered from these.",
                    classes="field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Label("Base image", classes="field-label")
                    if self._fixed_base is not None:
                        yield Label(
                            f"{self._fixed_base}, fixed for devpods' own environment",
                            id="answers-fixed-base",
                        )
                    else:
                        # A list and not a field: the generated block installs
                        # with apt, so a base devpods has no template for is a
                        # build that fails on the block's first RUN.
                        yield Select(
                            base_options(self._spec.base),
                            value=self._spec.base,
                            allow_blank=False,
                            id="select-answers-base",
                        )
                with Horizontal(classes="actions-row"):
                    yield Label("Container user", classes="field-label")
                    yield Input(
                        value=self._spec.container_user,
                        id="input-answers-user",
                        placeholder="your username inside the container",
                    )
                # The one question with no fixed set of answers, so it gets
                # the width of the window rather than the column the two
                # fields above share: a package list is long, and a list that
                # scrolls sideways in a 36-column box cannot be read back.
                yield Label("Extra apt packages", classes="field-label")
                yield Input(
                    value=", ".join(self._spec.apt_packages),
                    id="input-answers-apt",
                    placeholder="comma separated",
                )
                # What the list comes to, counted as it is typed -- the block
                # itself is on the page behind this window.
                yield Static("", id="answers-packages", classes="field-hint")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-answers-cancel")
                yield Button("Save", variant="primary", id="btn-answers-save")

    def on_mount(self) -> None:
        self._refresh_packages()
        if self._fixed_base is not None:
            self.query_one("#input-answers-user", Input).focus()
        else:
            self.query_one("#select-answers-base", Select).focus()

    def _refresh_packages(self) -> None:
        """Say how many apt packages the answers now come to.

        Read off a spec built from the fields as they stand, not off the record
        the dialog was opened with: the point of the line is to answer the
        keystroke that just happened.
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
        # No `or DEFAULT_BASE_IMAGE` any more, and no empty-field case to
        # answer: a `Select` with `allow_blank=False` has one of its own rows
        # as its value or it does not exist.
        if self._fixed_base is not None:
            spec.base = self._fixed_base
        else:
            spec.base = str(self.query_one("#select-answers-base", Select).value)
        spec.container_user = self._field("input-answers-user")
        spec.apt_packages = [
            part.strip()
            for part in self._field("input-answers-apt").split(",")
            if part.strip()
        ]
        return spec

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_changed(self, event: Input.Changed) -> None:
        # The count is the only consequence of this field that is visible
        # without closing the window, so it answers the keystroke rather than
        # waiting for the save.
        if event.input.id == "input-answers-apt":
            self._refresh_packages()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "btn-answers-save":
            self.dismiss(self._harvest())
        elif event.button.id == "btn-answers-cancel":
            self.dismiss(None)
