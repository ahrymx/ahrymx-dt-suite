"""The agent: its environment, a session, and what came back.

Four questions, in the order a reader meets them. Is there an agent environment
and is it built? What will a session see? Then the session itself. Then the
revisions it left behind, one of which can be applied to the environment it
names.

**The session is a suspension, not a stream.** Every other long command on this
page's siblings goes into a `RichLog` as it runs; a session cannot, because what
is on the other end is an interactive program that wants the terminal. So
devpods steps aside -- `app.suspend()`, the same door `$EDITOR` goes through --
and reads the drop when it comes back. The build log below is the ordinary kind
and is the fourth `StreamLog` call site.

**Nothing here writes to an environment.** Applying a revision goes through
`AgentService.apply`, which re-renders devpods' block over whatever the session
wrote and backs the old file up first. The page's share is the confirmation.

Two rules this page keeps, both learnt elsewhere in this package:

* **A highlighted row is recorded and nothing else.** A page that rebuilt on
  `RowHighlighted` rebuilds forever, because filling a `DataTable` announces
  row 0 (`views/mounts.py` carries the long version).
* **The page's own fill refuses to announce**, inside
  `prevent(DataTable.RowHighlighted)`, so the cursor it restores is not mistaken
  for the reader moving.

There is no `env_changed` hook, and that is deliberate: this page's subject is
the agent's environment and the drop, not whichever environment the other pages
are pointed at. A session is about the environment its drop directory names.
"""

from __future__ import annotations

import logging
import shlex

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Input, Label, RichLog

from devpods.core.agent import (
    AGENT_ENV_NAME,
    CLAUDE_DIR,
    DROP_RECIPE,
    ENVS_TARGET,
    OUT_TARGET,
    Drop,
    SessionBrief,
    agent_spec,
    stray_from_lines,
)
from devpods.core.claude import discover_claude_accounts
from devpods.core.containerfile import render
from devpods.core.models import Environment
from devpods.core.paths import CONFIG_NAME
from devpods.core.settings import read_settings, update_settings
from devpods.services.agent import AgentService
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.dialogs.select_alias import SelectAliasDialog
from devpods.ui.format import NO_PODMAN, or_dash, truncate
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard
from devpods.ui.widgets.stream_log import StreamLog

logger = logging.getLogger(__name__)

#: How much of a refusal fits beside a row before it stops being readable.
_REASON_WIDTH = 60


class AgentView(DevpodsView):
    """The agent environment, a session, and the drop it writes into."""

    view_title = "Agent"

    def __init__(self, agent: AgentService | None = None, id: str | None = None) -> None:
        super().__init__(id=id)
        self.agent = agent or AgentService()
        # Held by reference, and that is load-bearing: `forget_probes` scans
        # `vars(self)` for anything with a `_load_state`, so a page that held
        # only the composite service would never re-read the walk of the root
        # or the engine probe when the reader presses `r`.
        self.discovery = self.agent.discovery
        self.engine = self.agent.engine
        self._drops: list[Drop] = []
        #: A position, not a name: the table is thrown away by every rebuild and
        #: the drop is read again, so what survives is where the cursor was.
        self._row = 0
        self._alias: str = read_settings().agent_alias
        self._log = StreamLog(
            self,
            engine=self.engine,
            log_id="log-agent-build",
            noun="Build",
            group="agent-build",
            success="Build finished; a session can start",
        )

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(NO_PODMAN, classes="field-hint")
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        yield from self._environment_card()
        yield from self._session_card()
        yield from self._log_card()
        yield from self._drops_card()

    def _environment_card(self) -> ComposeResult:
        environment = self.agent.environment()
        image = self.agent.image()
        alias_display = f"claude-{self._alias}" if self._alias else "default (claude)"
        with StatusCard("The agent environment"):
            if environment is None:
                yield Label(
                    f"{AGENT_ENV_NAME} is not here yet. Create writes it like any "
                    "other environment.",
                    classes="field-warning",
                )
                yield Label(
                    f"A directory under {self.discovery.root}, with devpods' own recipe.",
                    classes="field-hint",
                )
                yield Label(f"Claude alias: {alias_display}", classes="field-hint")
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "Create the agent environment",
                        variant="success",
                        id="btn-agent-create",
                    )
                    yield KeybindButton(
                        "Select alias…",
                        key="2",
                        id="btn-agent-alias",
                    )
                return

            built = self.engine.image_exists(image)
            yield Label(str(environment.path), classes="field-hint")
            yield Label(
                f"{image}: {'built' if built else 'not built yet'}.",
                classes="field-hint" if built else "field-warning",
            )
            yield Label(
                "Its recipe is on the Containerfile page, like any other.",
                classes="field-hint",
            )
            yield Label(f"Claude alias: {alias_display}", classes="field-hint")
            with Horizontal(classes="actions-row"):
                yield KeybindButton(
                    "Rebuild image" if built else "Build image",
                    key="1",
                    variant="default" if built else "success",
                    id="btn-agent-build",
                    disabled=self._log.running,
                )
                yield KeybindButton(
                    "Select alias…",
                    key="2",
                    id="btn-agent-alias",
                )

    def _session_card(self) -> ComposeResult:
        ready = self.agent.readiness()
        # The preview is resolved from the environment in hand, NOT from the box
        # below -- during `build()` that Input is not mounted yet, so reading it
        # would answer "" and the card would draw a refusal of its own making.
        argv, reason = self.agent.session_command(
            self._brief(target=self.app.selected_env or ""),
            alias=self._alias,
        )
        with StatusCard("Session"):
            yield Label(
                f"It reads every recipe at {ENVS_TARGET}, read-only, and writes to "
                f"{OUT_TARGET}.",
                classes="field-hint",
            )
            yield Label(
                f"~/{CLAUDE_DIR} is mounted writable, so a sign-in in the session sticks.",
                classes="field-hint",
            )
            yield Label("Which environment the session is about:", classes="field-label")
            yield Input(
                value=self.app.selected_env or "",
                placeholder="an environment name",
                id="input-agent-target",
            )
            yield Label("What to work on:", classes="field-label")
            yield Input(placeholder="what this environment is for", id="input-agent-wanted")

            if reason is not None:
                yield Label(reason, classes="field-warning")
            else:
                yield Label(shlex.join(argv), classes="code-line")
            yield Label(
                f"devpods steps aside while it runs, and reads {OUT_TARGET} when it exits.",
                classes="field-hint",
            )
            with Horizontal(classes="actions-row"):
                yield KeybindButton(
                    # Disabled by what a reader cannot fix from this card --
                    # podman, the environment, the image. An unnamed target is
                    # the one refusal that stays an act: the box is live and the
                    # page does not rebuild per keystroke, so a button disabled
                    # on it would still be disabled after they typed.
                    "Start session",
                    key="1",
                    variant="primary",
                    id="btn-agent-session",
                    disabled=ready.reason is not None,
                )

    def _log_card(self) -> ComposeResult:
        if not self._log.has_output:
            return
        with StatusCard("Build log"):
            yield RichLog(id="log-agent-build", highlight=False, markup=False, wrap=False)
            with Horizontal(classes="actions-row"):
                yield KeybindButton("Copy log", key="1", id="btn-agent-build-copy")
                yield KeybindButton(
                    "Cancel build",
                    key="2",
                    variant="error",
                    id="btn-agent-build-cancel",
                    disabled=not self._log.running,
                )

    def _drops_card(self) -> ComposeResult:
        self._drops = self.agent.drops()
        self._row = min(self._row, max(len(self._drops) - 1, 0))

        with StatusCard("What came back"):
            if not self._drops:
                yield Label(
                    f"Nothing in the drop. A session writes {OUT_TARGET}/<environment>/"
                    f"{DROP_RECIPE}.",
                    classes="field-hint",
                )
                return

            yield Label(
                f"devpods re-renders its own block from {CONFIG_NAME} before writing.",
                classes="field-hint",
            )
            yield DataTable(id="table-drops", cursor_type="row", zebra_stripes=True)

            highlighted = self._highlighted()
            if highlighted is not None and highlighted.reason is not None:
                yield Label(highlighted.reason, classes="field-warning")
            with Horizontal(classes="actions-row"):
                yield KeybindButton(
                    "Apply to the environment",
                    key="1",
                    variant="primary",
                    id="btn-drop-apply",
                    disabled=highlighted is None or not highlighted.applicable,
                )
                yield KeybindButton(
                    "Remove from the drop",
                    key="2",
                    variant="error",
                    id="btn-drop-remove",
                    disabled=highlighted is None,
                )

    def after_build(self) -> None:
        # Refused at the source, not gated afterwards: see the module docstring.
        with self.prevent(DataTable.RowHighlighted):
            self._fill()
        self._log.replay()

    def _fill(self) -> None:
        if not self._drops:
            return
        table = self.query_one("#table-drops", DataTable)
        table.add_columns("Environment", "Lines", "State")
        for drop in self._drops:
            table.add_row(
                drop.dev_env,
                str(drop.lines),
                self._state_of(drop),
                key=drop.dev_env,
            )
        table.cursor_coordinate = (self._row, 0)

    @staticmethod
    def _state_of(drop: Drop) -> str:
        """One cell saying whether this can be applied, and if not why not."""
        if drop.reason is None:
            return "ready"
        return truncate(drop.reason, _REASON_WIDTH)

    # -- selection ------------------------------------------------------------

    def _highlighted(self) -> Drop | None:
        if 0 <= self._row < len(self._drops):
            return self._drops[self._row]
        return None

    def _brief(self, target: str | None = None) -> SessionBrief:
        """What the session is for, read off the page.

        The block is rendered from the target's own spec when there is one, and
        from devpods' defaults when the target does not exist yet -- the brief
        quotes the block to say which half of the file is devpods', and a brief
        for a new environment still has to be able to say it.

        `target` is passed only by the card drawing the command preview, which
        runs before its own Input exists. **The act never passes it**: what a
        session is about is whatever is in the box when it starts, and falling
        back there would start one for an environment the reader had cleared.
        """
        target = self._value("#input-agent-target") if target is None else target.strip()
        environment = self.discovery.resolve(target) if target else None
        spec = environment.spec if environment is not None else agent_spec()
        return SessionBrief(
            envs=[env.name for env in self.discovery.environments()],
            target=environment.name if environment is not None else target,
            new_environment=environment is None,
            wanted=self._value("#input-agent-wanted"),
            block=render(spec),
        )

    def _value(self, selector: str) -> str:
        try:
            return self.query_one(selector, Input).value.strip()
        except Exception:
            # The card is not on the page: podman is absent, or the reader is
            # looking at the refusal instead.
            return ""

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Record the row. Deliberately not a rebuild -- see the docstring."""
        if event.data_table.id == "table-drops":
            self._row = event.cursor_row
            self._refresh_drop_buttons()

    def _refresh_drop_buttons(self) -> None:
        """Point the two drop buttons at the row now highlighted.

        Only these answer to which revision is current, so only these are
        touched: rebuilding the page would move the cursor out from under the
        arrow key that got here.
        """
        drop = self._highlighted()
        for selector, enabled in (
            ("#btn-drop-apply", drop is not None and drop.applicable),
            ("#btn-drop-remove", drop is not None),
        ):
            try:
                self.query_one(selector, Button).disabled = not enabled
            except Exception:
                return

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-engine-recheck":
            self.rebuild()
        elif button_id == "btn-agent-create":
            self._create_environment()
        elif button_id == "btn-agent-build":
            self._start_build()
        elif button_id == "btn-agent-alias":
            self._open_select_alias()
        elif button_id == "btn-agent-build-copy":
            self._log.copy()
        elif button_id == "btn-agent-build-cancel":
            self._log.cancel()
        elif button_id == "btn-agent-session":
            self._start_session()
        elif button_id == "btn-drop-apply":
            self._confirm_apply()
        elif button_id == "btn-drop-remove":
            self._confirm_remove()

    # -- the acts -------------------------------------------------------------

    def _open_select_alias(self) -> None:
        accounts = discover_claude_accounts()
        self.app.push_screen(
            SelectAliasDialog(accounts, current=self._alias),
            self._alias_chosen,
        )

    def _alias_chosen(self, chosen: str | None) -> None:
        if chosen is None:
            return
        self._alias = chosen
        update_settings(agent_alias=chosen)
        alias_display = f"claude-{chosen}" if chosen else "default (claude)"
        self.notify(f"Selected alias: {alias_display}")
        self.rebuild()

    def _create_environment(self) -> None:
        outcome, _ = self.agent.ensure_environment()
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _start_build(self) -> None:
        argv, reason = self.agent.build_argv()
        if argv is None:
            self.notify(reason or "There is nothing to build", severity="error")
            return
        self._log.start(argv)

    def _start_session(self) -> None:
        brief = self._brief()
        if not brief.target:
            self.notify("Name the environment this session is about", severity="warning")
            return
        outcome, _ = self.agent.start(self.app, brief, alias=self._alias)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _confirm_apply(self) -> None:
        drop = self._highlighted()
        if drop is None:
            self.notify("Highlight a revision first", severity="warning")
            return
        environment = self.discovery.resolve(drop.dev_env)
        if environment is None:
            self.notify(f"There is no {drop.dev_env} here any more", severity="error")
            self.rebuild()
            return
        self.app.push_screen(
            ConfirmDialog(
                f"Replace {environment.name}'s {environment.recipe_name} with the "
                "session's revision?",
                self._apply_detail(environment, drop),
                confirm_label="Replace",
            ),
            lambda answer: self._apply_answered(environment, drop, bool(answer)),
        )

    def _apply_detail(self, environment: Environment, drop: Drop) -> str:
        """What the confirmation has to say before it is answered.

        The backup and the re-render, always; and a `FROM` of the agent's own
        when there is one, because podman takes the last one as the final stage
        and the base that runs would not be the block's.
        """
        detail = (
            f"{environment.recipe_name} is copied to {environment.recipe_name}"
            f".bak.<stamp> first, and devpods re-renders its own block from "
            f"{CONFIG_NAME}."
        )
        stray = stray_from_lines(drop.text)
        if stray:
            lines = ", ".join(str(number) for number in stray)
            detail += (
                f" The revision has a FROM of its own on line(s) {lines}: podman "
                "takes the last one as the final stage."
            )
        return detail

    def _apply_answered(self, environment: Environment, drop: Drop, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = self.agent.apply(environment, drop)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _confirm_remove(self) -> None:
        drop = self._highlighted()
        if drop is None:
            self.notify("Highlight a revision first", severity="warning")
            return
        self.app.push_screen(
            ConfirmDialog(
                f"Remove {drop.dev_env}'s revision from the drop?",
                "It is the only copy of what the session wrote. The environment "
                "itself is not touched.",
                confirm_label="Remove",
                destructive=True,
            ),
            lambda answer: self._remove_answered(drop, bool(answer)),
        )

    def _remove_answered(self, drop: Drop, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = self.agent.remove_drop(drop)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def on_unmount(self) -> None:
        # A build can be navigated away from. The process is ours and must not
        # outlive the app.
        self._log.cancel()
