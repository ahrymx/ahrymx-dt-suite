"""Set up a new environment: answer the questions, or work them out with an agent.

The bash devpods could not do this at all -- you made the directory and wrote
the Containerfile yourself, and the script found it or did not. Neither could
the TUI until now: `DiscoveryService.create_environment` has existed, with
tests, since the first phase and had **no caller anywhere in the interface**.
Three pages told the reader to create one somewhere else. This is the thing
they were pointing at.

**Two routes to the same two files.** The manual one asks what is in the image
and how it runs; the agent one hands those questions to a session of Claude
Code in a container devpods owns, and takes back the recipe it wrote with you.
Both end in `set_up_environment`, so there is one writer either way, and the
generated block is devpods' in both -- a revision that comes back from a session
goes through `core.agent.applied_recipe`, which re-renders it.

**What is automatic and what is not.** Everything the program can derive is
derived: `devpods.toml` is written from the answers, the Containerfile's
generated block is rendered from that same record, `workspaces/` is made, and a
first workspace is made inside it so the Launch page has something to offer.
What is left by hand is the region below the closing marker, which on the manual
route arrives as a comment saying so -- see `NEW_FILE_SKELETON` -- and on the
agent route is what the session wrote. The build is not started here: it takes
minutes, it already has a log pane on four pages, and a modal is the wrong place
to be unable to leave.

**Why steps and not one form.** The spec has seven fields and they answer to
three different questions -- what it is called, what is in the image, how the
container runs -- and a reader who has never made one of these cannot tell from
a wall of inputs which ones they are allowed to ignore. One screen per question,
and a last screen before anything is written.

**Every step of both routes is composed once and hidden, never mounted on
demand.** That is not a style preference: a widget removed while Textual's test
harness is waiting for it to settle never answers, which is how
`SubCategoryRibbon` came to hang four tests (`ui/widgets/subcat_ribbon.py`
carries the long version). Composing the *union* of the routes is what keeps
that rule while the routes are different lengths -- and it is also why `_spec`
needs no branch: the agent route never shows the image and run steps, so it
reads the defaults those widgets are still holding.

Steps are identified by **name, not by position**, for the same reason. Two
routes of different lengths make an index ambiguous -- step 2 is the run
questions on one and nothing at all on the other -- so `_ROUTES` names the
sequence and every branch asks `_here.id`.

**The act happens here, so the report happens here.** `set_up_environment` is
called from this screen rather than from the caller, because a failure on the
last step must not throw away three screens of answers: the error goes in the
dialog's own line and the dialog stays open. What it dismisses with is the
`Environment` it made, because the only thing left for the caller to do is
decide where you end up.
"""

from __future__ import annotations

import logging
import shlex
from dataclasses import dataclass
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, Select, Static

from devpods.core.agent import (
    DROP_RECIPE,
    OUT_TARGET,
    Drop,
    SessionBrief,
    applied_recipe,
    reserved_name_problem,
)
from devpods.core.containerfile import packages_for, render
from devpods.core.models import (
    CREDENTIAL_DIRS,
    DEFAULT_BASE_IMAGE,
    Environment,
    EnvironmentSpec,
    Mount,
)
from devpods.core.naming import image_name, workspace_dirname
from devpods.core.paths import CONFIG_NAME
from devpods.services.agent import AgentService
from devpods.services.discovery import DiscoveryService
from devpods.ui.format import base_options

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Step:
    """One screen of the wizard: the id its widgets carry, and its title."""

    id: str
    title: str


_NAME = _Step("name", "What it is called")
_IMAGE = _Step("image", "What is in the image")
_RUN = _Step("run", "How it runs")
_REVIEW = _Step("review", "Review")
_BRIEF = _Step("brief", "What to tell the agent")
_DROP = _Step("drop", "The session, and what it wrote")

#: Every step, composed once in this order and hidden: the union of the routes.
_ALL_STEPS = (_NAME, _IMAGE, _RUN, _REVIEW, _BRIEF, _DROP)

MANUAL = "manual"
AI = "ai"
FROM_DROP = "drop"

#: What each route asks, in order. The title's count comes from here, so the
#: reader is told how many screens *their* route has.
_ROUTES: dict[str, tuple[_Step, ...]] = {
    MANUAL: (_NAME, _IMAGE, _RUN, _REVIEW),
    AI: (_NAME, _BRIEF, _DROP),
    FROM_DROP: (_NAME, _REVIEW),
}


def _default_user() -> str:
    try:
        import getpass
        return getpass.getuser()
    except Exception:
        return "dev"


class NewEnvironmentDialog(ModalScreen[Environment | None]):
    """The wizard. Dismisses with the environment it made, or None."""

    BINDINGS: ClassVar[list[Binding]] = [
        Binding("escape", "cancel", "Cancel", show=False),
    ]

    def __init__(self, discovery: DiscoveryService, agent: AgentService) -> None:
        super().__init__()
        self.discovery = discovery
        # Required, not optional. An `AgentService | None = None` would make a
        # branch no production path reaches, and a branch nothing reaches is
        # the measured-zero shape this repo repairs by deleting.
        self.agent = agent
        self._route = MANUAL
        self._step = 0
        self._credentials = True
        #: What the session wrote, once one has run. Read on the drop step and
        #: by `_create`; empty until a session comes back with something.
        self._drop_text = ""
        self._selected_drop_env: str = ""

    # -- which route, and where in it -----------------------------------------

    @property
    def _steps(self) -> tuple[_Step, ...]:
        return _ROUTES[self._route]

    @property
    def _here(self) -> _Step:
        return self._steps[self._step]

    # -- the steps ------------------------------------------------------------

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog dialog-wide"):
            yield Label("", id="wizard-title", classes="dialog-question")
            with VerticalScroll(classes="dialog-body"):
                yield from self._name_step()
                yield from self._recipe_step()
                yield from self._run_step()
                yield from self._review_step()
                yield from self._brief_step()
                yield from self._drop_step()
            # Always present, empty when there is nothing wrong: a label that
            # appears and disappears moves the buttons out from under the mouse.
            yield Label("", id="wizard-error", classes="field-error")
            with Horizontal(classes="actions-row"):
                yield Button("Cancel", id="btn-wizard-cancel")
                yield Button("Back", id="btn-wizard-back")
                yield Button("Next", variant="primary", id="btn-wizard-next")

    def _name_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-name", classes="wizard-step"):
            yield Label(
                f"A directory under {self.discovery.root}.",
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
                "One checkout. The Launch page makes more.",
                classes="field-hint",
            )
            # The fork is here rather than on a screen of its own: one extra
            # screen on the manual route would be a click every reader pays for
            # to be told about a route most of them are not taking. The refusal
            # is named under the chips, which is before the brief either way.
            yield Label("How it gets filled in", classes="field-label")
            with Horizontal(classes="actions-row"):
                yield Button(
                    self._chip_label("choose it myself", True),
                    variant="success",
                    classes="chip",
                    id="btn-wizard-route-manual",
                )
                yield Button(
                    self._chip_label("create with AI", False),
                    classes="chip",
                    id="btn-wizard-route-ai",
                    disabled=self._agent_reason() is not None,
                )
                yield Button(
                    self._chip_label("from existing drop", False),
                    classes="chip",
                    id="btn-wizard-route-drop",
                    disabled=len(self._available_drops()) == 0,
                )
            yield Static(
                self._agent_reason() or "",
                id="wizard-route-reason",
                classes="field-warning",
            )
            with Vertical(id="wizard-name-drop-selection"):
                yield Label(
                    "Existing drop entries in ~/.local/share/devpods/agent/out:",
                    classes="field-label",
                )
                yield DataTable(id="table-wizard-drops", cursor_type="row", zebra_stripes=True)
                yield Static("", id="wizard-name-drop-echo", classes="field-hint")

    def _recipe_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-image", classes="wizard-step"):
            yield Label(
                f"These render the generated block, from {CONFIG_NAME}.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield Label("Base image", classes="field-label")
                # The same list the answers window offers, for the same
                # reason -- see `format.base_options`. A new environment has
                # no file to disagree with, so these are the supported bases
                # and nothing else.
                yield Select(
                    base_options(DEFAULT_BASE_IMAGE),
                    value=DEFAULT_BASE_IMAGE,
                    allow_blank=False,
                    id="select-wizard-base",
                )
            # The width of the window, and not the column the base shares:
            # this is the only question here whose answer is a list somebody
            # has to be able to read back.
            yield Label("Extra apt packages", classes="field-label")
            yield Input(placeholder="comma separated", id="input-wizard-apt")
            yield Static("", id="wizard-packages", classes="field-hint")

    def _run_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-run", classes="wizard-step"):
            with Horizontal(classes="actions-row"):
                yield Label("Container user", classes="field-label")
                yield Input(
                    placeholder="dev",
                    id="input-wizard-user",
                )
            yield Label(
                "Who you are inside the container; its uid is yours, so "
                "/workspace files stay yours.",
                classes="field-hint",
            )
            yield Label("Credentials", classes="field-label")
            with Horizontal(classes="actions-row"):
                yield Button(
                    self._chip_label("mount credentials", self._credentials),
                    variant="success" if self._credentials else "default",
                    classes="chip",
                    id="btn-wizard-credentials",
                )
            yield Label(
                "Mounts "
                + ", ".join(f"~/{name}" for name in CREDENTIAL_DIRS)
                + " so Claude Code and the Gemini CLI find your sign-in.",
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
                "Stored as written, expanded at launch. More on the Mounts page.",
                classes="field-hint",
            )

    def _review_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-review", classes="wizard-step"):
            yield Label(
                "Create makes the directory, both files and the workspace.",
                classes="field-hint",
            )
            yield Static("", id="wizard-review")

    def _brief_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-brief", classes="wizard-step"):
            yield Label(
                f"devpods owns the generated block, from {CONFIG_NAME}; the agent "
                "writes the lines below it.",
                classes="field-hint",
            )
            # Stated, not asked again: this route never shows the image or run
            # steps, so these are the defaults the hidden widgets still hold,
            # and the answers window is where they change afterwards.
            yield Static("", id="wizard-brief-base", classes="field-hint")
            yield Label("What this environment is for", classes="field-label")
            # One line, not a `TextArea`: this is the seed the session starts
            # from, and the conversation is where the detail goes. A widget
            # that eats Enter would also break the wizard's own contract that
            # Enter advances.
            yield Input(
                placeholder="what this environment is for",
                id="input-wizard-wanted",
            )

    def _drop_step(self) -> ComposeResult:
        with Vertical(id="wizard-step-drop", classes="wizard-step"):
            yield Label(
                f"devpods steps aside, the session runs here, and {OUT_TARGET} is "
                "read when it exits.",
                classes="field-hint",
            )
            yield Static("", id="wizard-drop-state")
            with Horizontal(classes="actions-row"):
                yield Button(
                    "Start session",
                    variant="primary",
                    classes="chip",
                    id="btn-wizard-session",
                )
            with Vertical(id="wizard-drop-existing-pane"):
                yield Label(
                    "Or select an existing entry in the drop (fail-safe):",
                    classes="field-label",
                )
                yield DataTable(id="table-wizard-drop-step", cursor_type="row", zebra_stripes=True)

    # -- which step is showing ------------------------------------------------

    def on_mount(self) -> None:
        self._show_step()

    def _show_step(self) -> None:
        here = self._here
        for step in _ALL_STEPS:
            self.query_one(f"#wizard-step-{step.id}").display = step is here
        self.query_one("#wizard-title", Label).update(
            f"New environment — {here.title} "
            f"({self._step + 1} of {len(self._steps)})"
        )
        self.query_one("#btn-wizard-back", Button).disabled = self._step == 0
        last = self._step == len(self._steps) - 1
        next_button = self.query_one("#btn-wizard-next", Button)
        next_button.label = "Create" if last else "Next"
        next_button.variant = "success" if last else "primary"
        self._say(None)
        if here is _NAME:
            self._echo_name()
            drop_pane = self.query_one("#wizard-name-drop-selection")
            drop_pane.display = self._route == FROM_DROP
            if self._route == FROM_DROP:
                if not self._selected_drop_env:
                    typed = self._field("input-wizard-name")
                    if typed:
                        match = self.agent.drop_for(typed)
                        if match is not None and match.text:
                            self._selected_drop_env = match.dev_env
                            self._drop_text = match.text
                self._fill_drops_table("#table-wizard-drops", auto_select=True)
            self.query_one("#btn-wizard-route-drop", Button).disabled = (
                len(self._available_drops()) == 0
            )
            self.query_one("#wizard-route-reason", Static).update(self._agent_reason() or "")
        elif here is _IMAGE:
            self.query_one("#wizard-packages", Static).update(self._packages_line())
        elif here is _REVIEW:
            self.query_one("#wizard-review", Static).update(self._review())
        elif here is _BRIEF:
            spec = self._spec()
            self.query_one("#wizard-brief-base", Static).update(
                f"Base {spec.base}; container user "
                f"{spec.container_user or 'dev'}. The answers window can change "
                "either afterwards."
            )
        elif here is _DROP:
            if not self._drop_text:
                directory = workspace_dirname(self._field("input-wizard-name"))
                existing = self.agent.drop_for(directory)
                if existing is not None and existing.text:
                    self._drop_text = existing.text
                    self._selected_drop_env = existing.dev_env
            self.query_one("#wizard-drop-state", Static).update(self._drop_line())
            pane = self.query_one("#wizard-drop-existing-pane")
            available = self._available_drops()
            pane.display = len(available) > 0
            if available:
                self._fill_drops_table("#table-wizard-drop-step", auto_select=False)
        self._focus_first()

    def _focus_first(self) -> None:
        """Put the cursor in the step's first input, or on the act if it has none.

        The review step has no fields, and focus left where it was would sit
        in a box that is no longer on screen: Enter would still submit it
        (which happens to advance, since that is what Enter does here) but
        anything else typed would go into a hidden field. On the step whose
        only control is a button, the button is what the cursor should be on.
        """
        inputs = self.query_one(f"#wizard-step-{self._here.id}").query(Input)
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
        # The packages line is what the box is for: it says what the answer
        # adds to the four that arrive whatever is typed.
        elif event.input.id == "input-wizard-apt":
            self.query_one("#wizard-packages", Static).update(self._packages_line())

    # -- the agent route & drops ----------------------------------------------

    def _available_drops(self) -> list[Drop]:
        """All revisions in the drop that hold non-empty recipe text."""
        return [d for d in self.agent.drops() if d.text.strip()]

    def _fill_drops_table(self, table_id: str, auto_select: bool = False) -> None:
        table = self.query_one(table_id, DataTable)
        drops = self._available_drops()
        with self.prevent(DataTable.RowHighlighted):
            table.clear(columns=True)
            table.add_columns("Drop Entry", "Lines")
            selected_row = 0
            for i, drop in enumerate(drops):
                table.add_row(drop.dev_env, str(drop.lines), key=drop.dev_env)
                if self._selected_drop_env and (
                    drop.dev_env == self._selected_drop_env
                    or workspace_dirname(drop.dev_env)
                    == workspace_dirname(self._selected_drop_env)
                ):
                    selected_row = i
            if drops:
                table.cursor_coordinate = (selected_row, 0)

        if drops:
            if not self._selected_drop_env and auto_select:
                self._select_drop(drops[selected_row].dev_env, table_id)
            elif self._selected_drop_env:
                self._update_drop_echo()

    def _select_drop(self, dev_env: str, source_table_id: str) -> None:
        drop = self.agent.drop_for(dev_env)
        if drop is not None and drop.text:
            prev_env = self._selected_drop_env
            self._drop_text = drop.text
            self._selected_drop_env = drop.dev_env
            if self._route == FROM_DROP:
                name_input = self.query_one("#input-wizard-name", Input)
                if not name_input.value.strip() or (
                    prev_env and name_input.value.strip() == prev_env
                ):
                    name_input.value = drop.dev_env
                    self._echo_name()
            self._update_drop_echo()
            if self._here is _DROP:
                self.query_one("#wizard-drop-state", Static).update(self._drop_line())
            self._say(None)

    def _update_drop_echo(self) -> None:
        drop = (
            self.agent.drop_for(self._selected_drop_env)
            if self._selected_drop_env
            else None
        )
        if self.query("#wizard-name-drop-echo"):
            msg = (
                f"Loaded {drop.lines} line(s) from {drop.dev_env}/{DROP_RECIPE}."
                if drop is not None
                else ""
            )
            self.query_one("#wizard-name-drop-echo", Static).update(msg)
        if self._here is _DROP and self.query("#wizard-drop-state"):
            self.query_one("#wizard-drop-state", Static).update(self._drop_line())

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id in ("table-wizard-drops", "table-wizard-drop-step"):
            if event.row_key.value is not None:
                self._select_drop(str(event.row_key.value), event.data_table.id)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id in ("table-wizard-drops", "table-wizard-drop-step"):
            if event.row_key.value is not None:
                self._select_drop(str(event.row_key.value), event.data_table.id)

    def _agent_reason(self) -> str | None:
        """Why the AI route is not available, or None.

        Asked while the name step is composed, so the chip is drawn disabled
        with the reason beside it rather than offered and then refused -- and
        the reason names the next thing to do, which is on the Agent page.
        """
        return self.agent.readiness().reason

    def _brief(self) -> SessionBrief:
        """What the session is for. The target is the directory that will be made."""
        directory = workspace_dirname(self._field("input-wizard-name"))
        return SessionBrief(
            envs=[env.name for env in self.discovery.environments()],
            target=directory,
            new_environment=True,
            wanted=self._field("input-wizard-wanted"),
            block=render(self._spec()),
        )

    def _drop_line(self) -> str:
        """What the drop step says: the command before, the result after."""
        directory = workspace_dirname(self._field("input-wizard-name"))
        if self._drop_text:
            return (
                f"{len(self._drop_text.splitlines())} line(s) came back for "
                f"{directory}."
            )
        argv, reason = self.agent.session_command(self._brief())
        if reason is not None:
            return reason
        return shlex.join(argv)

    def _start_session(self) -> None:
        """Hand over the terminal, then read the drop for this environment."""
        brief = self._brief()
        outcome, _ = self.agent.start(self.app, brief)
        drop = self.agent.drop_for(brief.target)
        self._drop_text = drop.text if drop is not None else ""
        self._selected_drop_env = drop.dev_env if drop is not None else ""
        if not outcome.ok and not self._drop_text:
            self._say(outcome.message)
        else:
            self.notify(
                outcome.message,
                severity="information" if outcome.ok else "warning",
            )
        self._show_step()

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
        """The answers as the record that gets written. One reader of the form.

        No branch for the route, and that is the payoff of composing every step
        once: the agent route never shows the image or run steps, so what this
        reads from them is the defaults they were composed with.
        """
        user = self._field("input-wizard-user")
        if not user and self._route in (AI, FROM_DROP):
            user = _default_user()
        spec = EnvironmentSpec(
            container_user=user,
            auto_mount_credentials=self._credentials,
            base=str(self.query_one("#select-wizard-base", Select).value),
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
            f"{'Extra packages':<18}{', '.join(spec.apt_packages) or '—'}",
            f"{'Container user':<18}{spec.container_user or 'dev (the default)'}",
            f"{'Credentials':<18}{'mounted when present' if spec.auto_mount_credentials else 'not mounted'}",
            f"{'Mounts':<18}{spec.mounts[0].spec if spec.mounts else '— (add them on the Mounts page)'}",
            f"{'First workspace':<18}{workspace or '— (make one on the Launch page)'}",
        ]
        if self._route in (AI, FROM_DROP) and self._drop_text:
            source = f" ({self._selected_drop_env})" if self._selected_drop_env else ""
            lines.append(
                f"{'Recipe':<18}{len(self._drop_text.splitlines())} line(s) from drop{source}"
            )
        return "\n".join(lines)

    # -- validation, one step at a time --------------------------------------

    def _problem(self) -> str | None:
        """What is wrong with the step showing, or None.

        Each step is checked as it is left rather than all of them at the end:
        a name that is taken is worth knowing before three more screens of
        answers, and `create_environment` would refuse it anyway -- after the
        reader had typed everything else.

        Dispatched on the step's **id**. Never on its index: the two routes are
        different lengths, so an index means a different question on each.
        """
        here = self._here
        if here is _NAME:
            return self._name_problem()
        if here is _RUN:
            return self._mount_problem()
        if here is _BRIEF:
            return self._brief_problem()
        if here is _DROP:
            return self._drop_problem()
        return None

    def _name_problem(self) -> str | None:
        typed = self._field("input-wizard-name")
        if not typed:
            return "Give the environment a name"
        directory = workspace_dirname(typed)
        if not directory or directory.strip("._-") == "":
            return f"{typed!r} has nothing in it a directory can be named after"
        # devpods' own, and the only place that is refused: `create_environment`
        # deliberately has no such check, because making exactly that directory
        # is `AgentService.ensure_environment`'s job.
        reserved = reserved_name_problem(directory)
        if reserved is not None:
            return reserved
        # `resolve` matches case-insensitively, so a vault holding `TUI-dev`
        # must refuse `tui-dev`: both would resolve to the same environment and
        # the second create would fail on a directory that exists.
        if self.discovery.resolve(directory) is not None:
            return f"{directory} already exists under {self.discovery.root}"
        if (self.discovery.root / directory).exists():
            # Not an environment -- no recipe in it -- but the directory is
            # there, and writing into it would adopt whatever else it holds.
            return f"{directory} is already a directory, but not an environment"
        if self._route == FROM_DROP and not self._drop_text:
            return "Select an existing drop entry from the list"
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

    def _brief_problem(self) -> str | None:
        if not self._field("input-wizard-wanted"):
            return "Say what this environment is for"
        return None

    def _drop_problem(self) -> str | None:
        """Refuse Create until a session has written something.

        Named with the path, because the usual cause is a session that talked
        about a recipe and did not write one -- and the fix is to start another
        and say so.
        """
        if not self._drop_text:
            directory = workspace_dirname(self._field("input-wizard-name"))
            return (
                f"Nothing came back yet. The session writes {OUT_TARGET}/"
                f"{directory}/{DROP_RECIPE}."
            )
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
        elif button.id == "btn-wizard-route-manual":
            self._choose_route(MANUAL)
        elif button.id == "btn-wizard-route-ai":
            self._choose_route(AI)
        elif button.id == "btn-wizard-route-drop":
            self._choose_route(FROM_DROP)
        elif button.id == "btn-wizard-session":
            self._start_session()

    def _choose_route(self, route: str) -> None:
        """Switch which questions come next. Only reachable from the first step.

        `_step` goes back to zero rather than being kept: both routes start on
        the name step, so zero is where the reader already is, and an index into
        a route that just changed length would mean a different screen.
        """
        if route == self._route:
            return
        self._route = route
        self._step = 0
        self._restyle(
            self.query_one("#btn-wizard-route-manual", Button),
            route == MANUAL,
            "choose it myself",
        )
        self._restyle(
            self.query_one("#btn-wizard-route-ai", Button),
            route == AI,
            "create with AI",
        )
        self._restyle(
            self.query_one("#btn-wizard-route-drop", Button),
            route == FROM_DROP,
            "from existing drop",
        )
        self._show_step()

    def _restyle(self, button: Button, on: bool, name: str) -> None:
        button.label = self._chip_label(name, on)
        button.variant = "success" if on else "default"

    def _packages_line(self) -> str:
        """Everything the block will install, the four standing ones included.

        Shown because `ALWAYS_INSTALL` is in there too: a reader who does not
        know that `git` arrives whatever they type would ask for it again in
        the box above, which is how `apt_packages` fills up with things it did
        not need.
        """
        return "Installs: " + ", ".join(packages_for(self._spec()))

    def _advance(self) -> None:
        problem = self._problem()
        if problem is not None:
            self._say(problem)
            return
        if self._step < len(self._steps) - 1:
            self._step += 1
            self._show_step()
            return
        self._create()

    def _create(self) -> None:
        spec = self._spec()
        recipe: str | None = None
        if self._route in (AI, FROM_DROP):
            # Through `applied_recipe`, so the block that lands is devpods'
            # however faithfully the session copied one.
            recipe, reason = applied_recipe(self._drop_text, spec)
            if reason is not None:
                self._say(reason)
                return
        outcome, environment = self.discovery.set_up_environment(
            self._field("input-wizard-name"),
            spec,
            self._field("input-wizard-workspace"),
            recipe=recipe,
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
