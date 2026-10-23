"""Set up a new environment: four questions, then two files and a directory.

The bash devpods could not do this at all -- you made the directory and wrote
the Containerfile yourself, and the script found it or did not. Neither could
the TUI until now: `DiscoveryService.create_environment` has existed, with
tests, since the first phase and had **no caller anywhere in the interface**.
Three pages told the reader to create one somewhere else. This is the thing
they were pointing at.

**What is automatic and what is not.** Everything the program can derive is
derived: `devpods.toml` is written from the answers, the Containerfile's
generated block is rendered from that same record, `workspaces/` is made, and a
first workspace is made inside it so the Launch page has something to offer.
What is left by hand is the region below the closing marker, which arrives as a
comment saying so -- see `NEW_FILE_SKELETON`. The build is not started here:
it takes minutes, it already has a log pane on three pages, and a modal is the
wrong place to be unable to leave.

**Why four steps and not one form.** The spec has seven fields and they answer
to three different questions -- what it is called, what is in the image, how
the container runs -- and a reader who has never made one of these cannot tell
from a wall of inputs which ones they are allowed to ignore. One screen per
question, and the review screen before anything is written.

**Every step is composed once and hidden, never mounted on demand.** That is
not a style preference: a widget removed while Textual's test harness is
waiting for it to settle never answers, which is how `SubCategoryRibbon` came
to hang four tests (`ui/widgets/subcat_ribbon.py` carries the long version).
Hiding also means Back is free -- the typed values are still in the widgets
that hold them, so nothing has to be copied out to state on every keystroke,
and there is one place that reads them: `_spec`.

**The act happens here, so the report happens here.** `set_up_environment` is
called from this screen rather than from the caller, because a failure on the
last step must not throw away three screens of answers: the error goes in the
dialog's own line and the dialog stays open. What it dismisses with is the
`Environment` it made, because the only thing left for the caller to do is
decide where you end up.
"""

from __future__ import annotations

import logging
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static

from devpods.core.containerfile import TOOL_SETS, packages_for
from devpods.core.models import (
    CREDENTIAL_DIRS,
    DEFAULT_BASE_IMAGE,
    Environment,
    EnvironmentSpec,
    Mount,
)
from devpods.core.naming import image_name, workspace_dirname
from devpods.core.paths import CONFIG_NAME
from devpods.services.discovery import DiscoveryService

logger = logging.getLogger(__name__)

#: One title per step. The count comes from here, so adding a step is one edit.
_STEPS = ("What it is called", "What is in the image", "How it runs", "Review")

#: Pre-ticked. These are the tool sets that cost nothing to carry and are
#: wanted by almost every environment the reader will make; `build` and `node`
#: are opinions about a language, so they are not assumed.
_DEFAULT_TOOLS = ("python", "search")


class NewEnvironmentDialog(ModalScreen[Environment | None]):
    """The wizard. Dismisses with the environment it made, or None."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, discovery: DiscoveryService) -> None:
        super().__init__()
        self.discovery = discovery
        self._step = 0
        self._tools: set[str] = set(_DEFAULT_TOOLS)
        self._credentials = True

    # -- the four steps -------------------------------------------------------

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog dialog-wide"):
            yield Label("", id="wizard-title", classes="dialog-question")
            with VerticalScroll(classes="dialog-body"):
                yield from self._name_step()
                yield from self._recipe_step()
                yield from self._run_step()
                yield from self._review_step()
            # Always present, empty when there is nothing wrong: a label that
            # appears and disappears moves the buttons out from under the mouse.
            yield Label("", id="wizard-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-wizard-cancel")
                yield Button("Back", id="btn-wizard-back")
                yield Button("Next", variant="primary", id="btn-wizard-next")

    def _name_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-0", classes="wizard-step"):
            yield Label(
                f"A directory under {self.discovery.root}, holding a "
                f"Containerfile, a {CONFIG_NAME} and a workspaces/ folder.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Label("Name", classes="field-label")
                yield Input(placeholder="my-project", id="input-wizard-name")
            # Both of these differ from what gets typed, and both are names the
            # reader will meet again -- in `podman images` and in the path they
            # cd into -- so they are shown while the name can still be changed.
            yield Static("", id="wizard-name-echo", classes="field-hint")
            with Horizontal(classes="actions-row"):
                yield Label("First workspace", classes="field-label")
                yield Input(placeholder="optional", id="input-wizard-workspace")
            yield Label(
                "A workspace is one checkout. The Launch page makes more; one "
                "here means there is something to launch straight away.",
                classes="field-hint",
            )

    def _recipe_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-1", classes="wizard-step"):
            yield Label(
                "These become the generated block in the Containerfile, "
                f"rendered from {CONFIG_NAME} and re-rendered whenever an "
                "answer changes.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Label("Base image", classes="field-label")
                yield Input(
                    value=DEFAULT_BASE_IMAGE,
                    placeholder=DEFAULT_BASE_IMAGE,
                    id="input-wizard-base",
                )
            yield Label("Tool sets", classes="field-label")
            with Horizontal(classes="actions-row"):
                for name in TOOL_SETS:
                    yield Button(
                        self._chip_label(name, name in self._tools),
                        variant="success" if name in self._tools else "default",
                        classes="tool-chip",
                        name=name,
                    )
            yield Static("", id="wizard-packages", classes="field-hint")
            with Horizontal(classes="actions-row"):
                yield Label("Extra apt packages", classes="field-label")
                yield Input(placeholder="comma separated", id="input-wizard-apt")

    def _run_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-2", classes="wizard-step"):
            with Horizontal(classes="actions-row"):
                yield Label("Container user", classes="field-label")
                yield Input(
                    placeholder="dev",
                    id="input-wizard-user",
                )
            yield Label(
                "The user you are inside the container. Its uid is your uid on "
                "this machine, so files in /workspace belong to you on both "
                "sides -- which is why the uid is not stored.",
                classes="field-hint",
            )
            yield Label("Credentials", classes="field-label")
            with Horizontal(classes="actions-row"):
                yield Button(
                    self._chip_label("mount credentials", self._credentials),
                    variant="success" if self._credentials else "default",
                    classes="tool-chip",
                    id="btn-wizard-credentials",
                )
            yield Label(
                "Mounts "
                + ", ".join(f"~/{name}" for name in CREDENTIAL_DIRS)
                + " when they exist, so Claude Code and the Gemini CLI find "
                "the sign-in you already have. This is the only place in "
                "devpods that sets it.",
                classes="field-hint",
            )
            yield Label("One mount, optional", classes="field-label")
            with Horizontal(classes="actions-row"):
                yield Label("Source", classes="field-label")
                yield Input(placeholder="$HOME/code", id="input-wizard-source")
            with Horizontal(classes="actions-row"):
                yield Label("Target", classes="field-label")
                yield Input(placeholder="/code", id="input-wizard-target")
            with Horizontal(classes="actions-row"):
                yield Label("Options", classes="field-label")
                yield Input(value="z", placeholder="z", id="input-wizard-options")
            yield Label(
                "Stored as written, expanded at launch. The Mounts page is "
                "where the rest are added and where one that cannot be "
                "expanded is reported.",
                classes="field-hint",
            )

    def _review_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-3", classes="wizard-step"):
            yield Label(
                "Nothing has been written yet. Create makes the directory, "
                "both files and the workspace.",
                classes="field-hint",
            )
            yield Static("", id="wizard-review")

    # -- which step is showing ------------------------------------------------

    def on_mount(self) -> None:
        self._show_step()

    def _show_step(self) -> None:
        for index in range(len(_STEPS)):
            self.query_one(f"#wizard-step-{index}").display = index == self._step
        self.query_one("#wizard-title", Label).update(
            f"New environment — {_STEPS[self._step]} "
            f"({self._step + 1} of {len(_STEPS)})"
        )
        self.query_one("#btn-wizard-back", Button).disabled = self._step == 0
        last = self._step == len(_STEPS) - 1
        next_button = self.query_one("#btn-wizard-next", Button)
        next_button.label = "Create" if last else "Next"
        next_button.variant = "success" if last else "primary"
        self._say(None)
        if self._step == 0:
            self._echo_name()
        elif self._step == 1:
            self.query_one("#wizard-packages", Static).update(self._packages_line())
        elif last:
            self.query_one("#wizard-review", Static).update(self._review())
        self._focus_first()

    def _focus_first(self) -> None:
        """Put the cursor in the step's first input, or on the act if it has none.

        The review step has no fields, and focus left where it was would sit
        in a box that is no longer on screen: Enter would still submit it
        (which happens to advance, since that is what Enter does here) but
        anything else typed would go into a hidden field. On the step whose
        only control is a button, the button is what the cursor should be on.
        """
        inputs = self.query_one(f"#wizard-step-{self._step}").query(Input)
        if inputs:
            inputs.first().focus()
        else:
            self.query_one("#btn-wizard-next", Button).focus()

    def _say(self, problem: str | None) -> None:
        self.query_one("#wizard-error", Label).update(problem or "")

    def _echo_name(self) -> None:
        """Say what the typed name becomes, while it can still be changed.

        Two things are derived from it and neither is what gets typed: the
        directory, because `workspace_dirname` has to make it safe to `cd`
        into, and the image tag, because an OCI reference may not hold a
        capital. `My Project` becoming `My_Project` on disk and
        `devpod-my_project:latest` in `podman images` is a surprise worth
        having before the directory exists rather than after.
        """
        typed = self._field("input-wizard-name")
        echo = self.query_one("#wizard-name-echo", Static)
        if not typed:
            echo.update("")
            return
        directory = workspace_dirname(typed)
        if not directory:
            echo.update("")
            return
        echo.update(f"Directory {directory} — image {image_name(directory)}")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "input-wizard-name":
            self._echo_name()

    # -- reading the answers back --------------------------------------------

    def _field(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    @staticmethod
    def _chip_label(name: str, on: bool) -> str:
        return f"{'✓ ' if on else ''}{name}"

    @staticmethod
    def _listed(raw: str) -> list[str]:
        """A comma-or-space separated field as a list, in the order written."""
        return [item for item in raw.replace(",", " ").split() if item]

    def _spec(self) -> EnvironmentSpec:
        """The answers as the record that gets written. One reader of the form."""
        spec = EnvironmentSpec(
            container_user=self._field("input-wizard-user"),
            auto_mount_credentials=self._credentials,
            base=self._field("input-wizard-base") or DEFAULT_BASE_IMAGE,
            # In the order the chips are drawn rather than the order they were
            # clicked, so two environments asked for the same sets get the same
            # file and a diff between them says something.
            tools=[name for name in TOOL_SETS if name in self._tools],
            apt_packages=self._listed(self._field("input-wizard-apt")),
        )
        source = self._field("input-wizard-source")
        target = self._field("input-wizard-target")
        if source and target:
            spec.mounts = [
                Mount(
                    source=source,
                    target=target,
                    options=self._field("input-wizard-options") or "z",
                )
            ]
        return spec

    def _review(self) -> str:
        spec = self._spec()
        name = self._field("input-wizard-name")
        directory = workspace_dirname(name)
        workspace = self._field("input-wizard-workspace")
        lines = [
            f"{'Directory':<18}{self.discovery.root / directory}",
            f"{'Image it builds':<18}{image_name(directory)}",
            f"{'Base':<18}{spec.base}",
            f"{'Tool sets':<18}{', '.join(spec.tools) or '—'}",
            f"{'Extra packages':<18}{', '.join(spec.apt_packages) or '—'}",
            f"{'Container user':<18}{spec.container_user or 'dev (the default)'}",
            f"{'Credentials':<18}{'mounted when present' if spec.auto_mount_credentials else 'not mounted'}",
            f"{'Mounts':<18}{spec.mounts[0].spec if spec.mounts else '— (add them on the Mounts page)'}",
            f"{'First workspace':<18}{workspace or '— (make one on the Launch page)'}",
        ]
        return "\n".join(lines)

    # -- validation, one step at a time --------------------------------------

    def _problem(self) -> str | None:
        """What is wrong with the step showing, or None.

        Each step is checked as it is left rather than all of them at the end:
        a name that is taken is worth knowing before three more screens of
        answers, and `create_environment` would refuse it anyway -- after the
        reader had typed everything else.
        """
        if self._step == 0:
            return self._name_problem()
        if self._step == 2:
            return self._mount_problem()
        return None

    def _name_problem(self) -> str | None:
        typed = self._field("input-wizard-name")
        if not typed:
            return "Give the environment a name"
        directory = workspace_dirname(typed)
        if not directory or directory.strip("._-") == "":
            return f"{typed!r} has nothing in it a directory can be named after"
        # `resolve` matches case-insensitively, so a vault holding `TUI-dev`
        # must refuse `tui-dev`: both would resolve to the same environment and
        # the second create would fail on a directory that exists.
        if self.discovery.resolve(directory) is not None:
            return f"{directory} already exists under {self.discovery.root}"
        if (self.discovery.root / directory).exists():
            # Not an environment -- no recipe in it -- but the directory is
            # there, and writing into it would adopt whatever else it holds.
            return f"{directory} is already a directory, but not an environment"
        return None

    def _mount_problem(self) -> str | None:
        source = self._field("input-wizard-source")
        target = self._field("input-wizard-target")
        if not source and not target:
            return None
        if not source or not target:
            return "A mount needs a source and a target, or neither"
        if not target.startswith("/"):
            # Refused here rather than by podman, which takes a relative target
            # as a named volume and mounts something else entirely.
            return "The target has to be an absolute path inside the container"
        return None

    # -- the controls ---------------------------------------------------------

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        # Enter advances rather than submitting the whole wizard: on the last
        # step there is no input to press it in, so Create cannot be reached
        # this way by accident.
        event.stop()
        self._advance()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        button = event.button
        if button.id == "btn-wizard-cancel":
            self.dismiss(None)
        elif button.id == "btn-wizard-back":
            self._step = max(self._step - 1, 0)
            self._show_step()
        elif button.id == "btn-wizard-next":
            self._advance()
        elif button.id == "btn-wizard-credentials":
            self._credentials = not self._credentials
            self._restyle(button, self._credentials, "mount credentials")
        elif "tool-chip" in button.classes and button.name:
            self._tools.symmetric_difference_update({button.name})
            self._restyle(button, button.name in self._tools, button.name)
            self.query_one("#wizard-packages", Static).update(self._packages_line())

    def _restyle(self, button: Button, on: bool, name: str) -> None:
        button.label = self._chip_label(name, on)
        button.variant = "success" if on else "default"

    def _packages_line(self) -> str:
        """What the tool sets and the extra packages add up to.

        Shown because the sets are named after intentions rather than packages,
        and `ALWAYS_INSTALL` is in there too: a reader who does not know that
        `git` arrives whatever they tick would ask for it again in the box
        below, which is how `apt_packages` fills up with things it did not need.
        """
        return "Installs: " + ", ".join(packages_for(self._spec()))

    def _advance(self) -> None:
        problem = self._problem()
        if problem is not None:
            self._say(problem)
            return
        if self._step < len(_STEPS) - 1:
            self._step += 1
            self._show_step()
            return
        self._create()

    def _create(self) -> None:
        outcome, environment = self.discovery.set_up_environment(
            self._field("input-wizard-name"),
            self._spec(),
            self._field("input-wizard-workspace"),
        )
        if not outcome.ok or environment is None:
            # Stays open: the answers are still on the screens behind this
            # line, and the usual cause -- a name that was taken between the
            # first step and here -- is one step back.
            self._say(f"{outcome.message}{f': {outcome.detail}' if outcome.detail else ''}")
            return
        self.notify(
            outcome.message,
            severity="information",
            title=outcome.detail or "",
        )
        self.dismiss(environment)
