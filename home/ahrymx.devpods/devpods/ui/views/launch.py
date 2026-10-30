"""Pick an environment and a workspace, and land in it.

This is the page the bash `devpods` was: an `fzf` list of
`$DEVPODS_ROOT/<env>/workspaces/<project>`, a `podman build` when the image is
missing, and a `podman run` that replaces the shell. All four of those survive
here, with the two things the script could not do -- showing you the command
before it runs, and telling you *why* it cannot run -- made visible instead of
being an exit code.

Three shapes are worth knowing before reading the code:

* **The launch does not happen here.** `self.app.exit(plan)` hands a
  `LaunchPlan` out of Textual and `cli.main` execs it once the terminal is back
  in cooked mode. Exec-ing from inside the event loop would hand the container
  a terminal still in Textual's alternate screen.
* **A build does not exec.** It streams into the log card on this page, because
  you have to be able to read a build that fails. Only the run replaces the
  process. There are two buttons for it and one card: the second adds
  `--pull=newer`, which is the whole of what moving an environment onto a base
  image whose tag has moved takes.
* **Selection lives on the view, the machine does not.** `_env_name` and
  `_workspace` are the person's answers and survive a rebuild;
  everything drawn from them is read again each time, per the contract in
  `views/base.py`.
* **The environment list is not this page's.** `widgets/env_list.py` is the one
  shape three pages share; this page says which columns it wants and which
  buttons go under it, and hears about a move as a `Chosen`. It used to own the
  table, which is why the `prevent` in `after_build` is still here -- what is
  left inside it is the workspaces table, this page's alone.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Input, Label, RichLog

from devpods.core.agent import ordinary
from devpods.core.containerfile import rerendered, split
from devpods.core.models import Environment, LaunchPlan
from devpods.core.naming import image_name
from devpods.core.plan import build_argv, run_plan
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import PodmanService
from devpods.services.lazy import forget_state
from devpods.ui.format import NO_PODMAN, or_dash
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.env_list import (
    CONFIG,
    NAME,
    RECIPE,
    WORKSPACES,
    EnvironmentList,
    environment_section,
)
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.stream_log import StreamLog

logger = logging.getLogger(__name__)

#: What is worth knowing about an environment when you are about to enter one:
#: whether it has a recipe to build from, whether there is anywhere to land, and
#: which file its answers come from.
_COLUMNS = (NAME, RECIPE, WORKSPACES, CONFIG)

#: Said whether or not there are any: the root is where the answer comes from,
#: and "none found" without it is a dead end. One string so the two branches
#: cannot drift into two descriptions of the same thing.
_ROOT_HINT = "Environments under {root}."


class LaunchView(DevpodsView):
    """Environment and workspace selection, the planned command, and the launch."""

    view_title = "Launch"

    def __init__(
        self,
        discovery: DiscoveryService | None = None,
        engine: PodmanService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.discovery = discovery or DiscoveryService()
        self.engine = engine or PodmanService()

        self._env_name: str | None = None
        self._workspace: str | None = None
        # The build in flight, if any. Kept so leaving the page or pressing
        # Cancel can terminate the process rather than orphaning it.
        # The build's output and the worker that fills it. The lines outlive
        # the `RichLog`, which a rebuild throws away; see the widget.
        self._log = StreamLog(
            self, engine=self.engine, log_id="log-build", noun="Build", group="build"
        )
        self._environments: list[Environment] = []

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.engine.get_state()
        if not state.available:
            # The bash tool exited 127 with a message that scrolled past. The
            # whole point of a TUI here is that the reason stays on screen.
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(NO_PODMAN, classes="field-hint")
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        # Every environment but devpods' own: see `core.agent.ordinary`.
        self._environments = ordinary(self.discovery.environments())
        selected = self._selected_env()

        if not self._environments:
            with StatusCard("Environments"):
                yield Label(
                    _ROOT_HINT.format(root=self.discovery.root),
                    classes="field-hint",
                )
                yield Label(
                    "No environments yet. The wizard makes one, with a workspace.",
                    classes="field-warning",
                )
                with Horizontal(classes="actions-row"):
                    yield KeybindButton(
                        "New environment", key="1", variant="primary", id="btn-new-env"
                    )
        else:
            yield from environment_section(
                environments=self._environments,
                columns=_COLUMNS,
                current=self._env_name,
                hints=[_ROOT_HINT.format(root=self.discovery.root)],
                buttons=[
                    KeybindButton(
                        "New environment", key="1", variant="primary", id="btn-new-env"
                    )
                ],
            )

        if selected is not None:
            with StatusCard(f"Workspaces in {selected.name}"):
                if not selected.workspaces:
                    yield Label(
                        "No workspaces yet. Name one below to create it.",
                        classes="field-hint",
                    )
                else:
                    yield DataTable(id="table-workspaces", cursor_type="row")
                with Horizontal(classes="actions-row"):
                    yield Input(placeholder="new workspace name", id="input-new-workspace")
                    yield KeybindButton(
                        "+ Create", key="1", variant="success", id="btn-workspace-create"
                    )

            with StatusCard("The command"):
                plan = self._plan()
                if plan is None:
                    yield Label(
                        "Select a workspace to see the command devpods would run.",
                        classes="field-hint",
                    )
                else:
                    # The old `--dry-run`, which is now simply what the page
                    # always shows. Display only: `shell_line` is never parsed
                    # back, the argv list is what gets exec'd.
                    yield Label(plan.shell_line, classes="code-line")
                with Horizontal(classes="actions-row"):
                    image = image_name(selected.name)
                    built = self.engine.image_exists(image)
                    yield KeybindButton(
                        "Launch",
                        key="1",
                        variant="primary",
                        id="btn-launch",
                        disabled=plan is None or not built,
                    )
                    # Neither build answers to whether there is a recipe, and
                    # that is a fact about discovery rather than a liberty:
                    # `_read_environments` skips a directory with no
                    # Containerfile in it, so a selected environment always has
                    # one. Both buttons carried `disabled=selected.containerfile
                    # is None` and the pair measured **zero** -- an expression
                    # that cannot be true, with a test that asserted the two
                    # agreed about it. What a recipeless directory does is not
                    # appear, which is what
                    # `…_with_no_recipe_cannot_be_built` pins.
                    yield KeybindButton(
                        "Rebuild image" if built else "Build image",
                        key="2",
                        variant="success" if not built else "default",
                        id="btn-build",
                    )
                    # The same build with one flag on it, and so the same log
                    # card: `--pull=newer` re-fetches the base image first,
                    # which is the only way a tag that has moved reaches an
                    # environment that was built before it did. It used to be
                    # the act on a page of its own, under a table that said
                    # which bases were behind; the table needed `skopeo` and a
                    # registry round trip per base to tell you something
                    # `--pull=newer` finds out for itself, for free, while
                    # doing the thing you would have done about it.
                    yield KeybindButton(
                        "On a newer base", key="3", id="btn-build-pull"
                    )
                    yield KeybindButton(
                        "Full rebuild", key="4", id="btn-build-clean"
                    )
                yield Label(
                    f"Image {image}: {'built' if built else 'not built yet'}",
                    classes="field-hint" if built else "field-warning",
                )

        if self._log.has_output:
            with StatusCard("Build log"):
                yield RichLog(id="log-build", highlight=False, markup=False, wrap=False)
                with Horizontal(classes="actions-row"):
                    yield KeybindButton("Copy log", key="1", id="btn-build-copy")
                    yield KeybindButton(
                        "Cancel build",
                        key="2",
                        variant="error",
                        id="btn-build-cancel",
                        disabled=not self._log.running,
                    )

    def after_build(self) -> None:
        # Filling a DataTable makes it announce a highlight, and announcing one
        # is how this page learns that the user moved. Unchecked that is a loop:
        # the fill sets the cursor, the table announces it, the handler
        # rebuilds, the fill runs again. With the first row already current it
        # happens to settle, because the announcement matches what the view
        # already thought; with ANY OTHER row current it does not, because
        # `add_row` announces row 0 before the cursor is moved to the remembered
        # row.
        #
        # So the announcements are refused AT THE SOURCE. `prevent` puts the
        # message types on a `ContextVar` stack that `Widget.check_message_enabled`
        # reads when the table tries to post, so nothing is queued and the
        # handler is never entered -- and `post_message` copies the stack onto
        # anything scheduled from inside the block, so a cursor move the table
        # defers to a later frame is refused too.
        #
        # This page used to gate the handler afterwards with a `_filling` flag
        # reopened by `call_after_refresh`. That worked, but only because
        # `after_build` was itself called from a refresh callback: it made the
        # fill's correctness depend on which frame it ran in, and moving the
        # `after_build` call one frame earlier turned it into 95 rebuilds and a
        # hang. See the note in `views/base.py`. A refusal at the source cannot
        # be moved by timing, which is the whole reason to prefer it.
        #
        # The environment list fills itself, inside its own `prevent`: it is a
        # shape three pages share, and a gate each of them installs separately
        # is a gate one of them gets wrong. What is left here is the workspaces
        # table, which is this page's alone.
        with self.prevent(DataTable.RowHighlighted):
            self._fill()

    def _fill(self) -> None:
        selected = self._selected_env()
        if selected is not None and selected.workspaces:
            table = self.query_one("#table-workspaces", DataTable)
            table.add_columns("Workspace", "Path")
            target = 0
            for index, name in enumerate(selected.workspaces):
                table.add_row(
                    name,
                    str(self.discovery.workspace_path(selected, name)),
                    key=name,
                )
                if name == self._workspace:
                    target = index
            table.cursor_coordinate = (target, 0)

        # A rebuild throws the old RichLog away with the rest of the body, so
        # the lines are replayed from the list that outlives it. That list is
        # the log; the widget is a view of it.
        self._log.replay()

    # -- selection ------------------------------------------------------------

    def _selected_env(self) -> Environment | None:
        """The environment the page is working on, falling back sensibly.

        Order: what the user clicked, then what the app remembers across
        sessions, then the first one found. A remembered name that no longer
        exists must not leave the page blank -- the directory may simply have
        been renamed.
        """
        if not self._environments:
            return None
        names = {env.name: env for env in self._environments}
        for candidate in (self._env_name, getattr(self.app, "selected_env", None)):
            if candidate and candidate in names:
                self._env_name = candidate
                return names[candidate]
        first = self._environments[0]
        self._env_name = first.name
        return first

    def _selected_workspace(self, env: Environment) -> str | None:
        for candidate in (self._workspace, getattr(self.app, "last_workspace", None)):
            if candidate and candidate in env.workspaces:
                self._workspace = candidate
                return candidate
        if env.workspaces:
            self._workspace = env.workspaces[0]
            return self._workspace
        self._workspace = None
        return None

    def _plan(self) -> LaunchPlan | None:
        env = self._selected_env()
        if env is None:
            return None
        workspace = self._selected_workspace(env)
        if workspace is None:
            return None
        return run_plan(
            env.name,
            workspace,
            self.discovery.workspace_path(env, workspace),
            env.spec,
            # Where `<env>/home` is, for an environment that keeps one. Passed
            # from the record rather than derived from the workspace path,
            # which would be the same answer by two parent directories and
            # wrong the moment a workspace lives anywhere else.
            env_dir=env.path,
        )

    def env_changed(self, name: str | None) -> None:
        """Told by the app that another page chose a different environment."""
        if name != self._env_name:
            self._env_name = name
            self._workspace = None
            self.rebuild()

    # -- events ---------------------------------------------------------------

    def on_environment_list_chosen(self, event: EnvironmentList.Chosen) -> None:
        """The person moved the cursor to another environment."""
        event.stop()
        if event.name_chosen == self._env_name:
            return
        self._env_name = event.name_chosen
        # The workspace belonged to the environment that has just been left.
        self._workspace = None
        self.app.select_env(event.name_chosen)
        self.rebuild()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        # Only the user gets here, and only for the workspaces table: the
        # page's own fill is refused at the source by `prevent`, and the
        # environment list stops its own announcements and posts `Chosen`.
        key = event.row_key.value
        if key is None or event.data_table.id != "table-workspaces":
            return
        if key == self._workspace:
            return
        self._workspace = key
        self.app.remember_workspace(key)
        # Only the command panel depends on this, and a full rebuild would
        # move the cursor out from under the arrow key that got here.
        self._refresh_command_label()

    def _refresh_command_label(self) -> None:
        plan = self._plan()
        if plan is None:
            return
        try:
            self.query_one(".code-line", Label).update(plan.shell_line)
        except Exception:
            pass

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "input-new-workspace":
            self._create_workspace(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-engine-recheck":
            self.rebuild()
        elif button_id == "btn-workspace-create":
            self._create_workspace(self.query_one("#input-new-workspace", Input).value)
        elif button_id == "btn-build":
            self._start_build()
        elif button_id == "btn-build-pull":
            self._start_build(pull_newer=True)
        elif button_id == "btn-build-clean":
            self._start_build(no_cache=True)
        elif button_id == "btn-build-copy":
            self._log.copy()
        elif button_id == "btn-build-cancel":
            self._log.cancel()
        elif button_id == "btn-launch":
            self._launch()

    # -- actions --------------------------------------------------------------

    def _create_workspace(self, raw: str) -> None:
        env = self._selected_env()
        if env is None:
            return
        name = raw.strip()
        if not name:
            self.notify("Give the workspace a name", severity="warning")
            return
        outcome = self.discovery.create_workspace(env, name)
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        if outcome.ok:
            self._workspace = name
            self.app.remember_workspace(name)
            self.rebuild()

    def _launch(self) -> None:
        plan = self._plan()
        if plan is None:
            self.notify("Nothing selected to launch", severity="warning")
            return
        if not self.engine.image_exists(plan.image):
            self.notify(f"{plan.image} is not built yet", severity="warning")
            return
        # Out of Textual, into cli.main, which execs once the terminal is back.
        self.app.exit(plan)

    def _start_build(
        self, *, pull_newer: bool = False, no_cache: bool = False
    ) -> None:
        """Build the highlighted environment, optionally re-pulling its base or bypassing cache.

        `--pull=newer` rather than `--pull=always`: always re-fetches a base
        that has not changed, which on a slow line is the difference between a
        rebuild you will wait for and one you will cancel.
        """
        env = self._selected_env()
        if env is None or env.containerfile is None:
            self.notify("This environment has no Containerfile", severity="error")
            return

        forget_state(self.discovery)
        fresh_env = self.discovery.resolve(env.name)
        if fresh_env is not None:
            env = fresh_env

        text = self.discovery.recipe_text(env)
        found = split(text)
        if not found.ok:
            self.notify(found.reason or "Invalid devpods markers in Containerfile", severity="error")
            return
        if found.has_block:
            spliced, reason = rerendered(text, env.spec)
            if reason is not None:
                self.notify(reason, severity="error")
                return
            if spliced != text:
                outcome = self.discovery.write_recipe(env, spliced)
                if not outcome.ok:
                    self.notify(outcome.message, severity="error")
                    return

        self._log.start(
            build_argv(
                image_name(env.name),
                env.containerfile,
                env.path,
                pull_newer=pull_newer,
                no_cache=no_cache,
            )
        )

    def on_unmount(self) -> None:
        # A page can be navigated away from mid-build. The process is ours and
        # must not outlive the app.
        self._log.cancel()
