"""What gets mounted into the container, and what will not be.

The bash devpods stored mounts as raw argv pairs -- `EXTRA_MOUNTS+=("-v"
"$HOME/.ssh:/home/dev/.ssh:z")` -- which is why nothing could show you one,
change one half of one, or tell you that one was broken. Here a mount is three
answers and a label, and this page is where they are given.

The thing this page exists to make visible is the **unusable** mount. A
`devpods.toml` may hold a source devpods will not expand: a `$WORKTREE` that
only means something in the shell the conf was written for, a `$(...)`. Handing
that to podman does not fail -- `podman run -v '$WORKTREE/x:/x'` *creates* a
host directory literally called `$WORKTREE` and mounts it -- so the person ends
up in a container whose files are missing and whose mount looks fine. devpods
leaves such a mount out of every launch and says so here, with the literal text
and the reason, which is the only place in the program that can be done.

The credential mounts are shown but not listed as rows: they are derived from
`auto_mount_credentials` and the container user, two of this page's answers,
and showing them as editable rows would invite editing something that is
recomputed on the next launch.

A mount's `label` is deliberately not a column. The table already spends two
columns on the source -- as written and as this machine reads it -- and that
pair is the question the page exists to answer; a sixth column of mostly dashes
would push it off an 80-column terminal to show a field few mounts have. A
label written by hand in `devpods.toml` survives every save this page makes
(`spec_to_document` writes it back), and the derived credential mounts show
theirs, which is where a name actually distinguishes one line from another.
"""

from __future__ import annotations

import logging
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label

from devpods.core.agent import ordinary
from devpods.core.claude import create_claude_account, discover_claude_accounts
from devpods.core.config import write_spec
from devpods.core.models import CREDENTIAL_DIRS, Environment, EnvironmentSpec, Mount
from devpods.core.naming import image_name
from devpods.core.paths import CONFIG_NAME, HOME_DIR
from devpods.core.plan import credential_mounts, seed_home_argv
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import PodmanService
from devpods.ui.dialogs.add_account import AddAccountDialog
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.dialogs.mount import MountDialog
from devpods.ui.format import or_dash, truncate
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.env_list import (
    CONFIG,
    CREDENTIALS,
    HOME,
    MOUNTS,
    NAME,
    EnvironmentList,
    environment_section,
)
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)

#: The workspace is mounted by `core/plan.py` and is not an entry here. Said on
#: the page, because a list of mounts that does not include the obvious one
#: reads as a list with something missing.
_WORKSPACE_NOTE = "/workspace is mounted by every launch."

#: The two counts this page is about, beside the file they are stored in. The
#: credential column is a word rather than a count because it is one answer --
#: how many directories it comes to depends on what exists on this machine, and
#: that is what the third card is for.
_COLUMNS = (NAME, MOUNTS, CREDENTIALS, HOME, CONFIG)


class MountsView(DevpodsView):
    """The environment's extra mounts, and the credential mounts it derives."""

    view_title = "Mounts"

    def __init__(
        self,
        discovery: DiscoveryService | None = None,
        engine: PodmanService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.discovery = discovery or DiscoveryService()
        # The engine is here for one act: seeding the home copies the image's
        # own home out of it, so this page has to know whether that image is
        # built. Held as its own attribute rather than reached through the app,
        # which is also what lets `DevpodsView.forget_probes` re-ask podman
        # when the page is rebuilt.
        self.engine = engine or PodmanService()
        self._env_name: str | None = None
        self._environments: list[Environment] = []
        #: Which mount row the cursor is on, by index into the spec's list. Kept
        #: so Remove acts on what is highlighted after a rebuild has thrown the
        #: table away.
        self._row = 0

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        # Every environment but devpods' own: see `core.agent.ordinary`.
        self._environments = ordinary(self.discovery.environments())
        env = self._selected_env()
        if env is None:
            with StatusCard("No environments"):
                yield Label(
                    f"No Containerfile or Dockerfile under {self.discovery.root}.",
                    classes="field-warning",
                )
                with Horizontal(classes="actions-row"):
                    yield KeybindButton(
                        "New environment", key="1", variant="primary", id="btn-new-env"
                    )
            return

        yield from environment_section(
            environments=self._environments,
            columns=_COLUMNS,
            current=env.name,
            hints=[
                "The card below expands the highlighted mount.",
            ],
            buttons=[KeybindButton("New environment", key="1", variant="primary", id="btn-new-env")],
        )

        spec = env.spec
        with StatusCard(f"Mounts in {env.name}"):
            yield Label(
                f"Extra mounts, stored in {env.name}/{CONFIG_NAME}. {_WORKSPACE_NOTE}",
                classes="field-hint",
            )
            if not spec.mounts:
                yield Label("No extra mounts yet.", classes="field-hint")
            else:
                yield DataTable(id="table-mounts", cursor_type="row")
                # The highlighted mount, in full. The table has to truncate --
                # five columns of paths do not fit a terminal -- so the row
                # under the cursor is spelled out underneath it, which is also
                # the only place a mount's label and its refusal can be read.
                yield Label("", id="mount-detail", classes="code-line")
                unusable = [m for m in spec.mounts if m.unusable]
                if unusable:
                    yield Label(
                        f"{len(unusable)} mount(s) left out of every launch: "
                        "devpods cannot expand the source.",
                        classes="field-warning",
                    )
            with Horizontal(classes="actions-row"):
                yield KeybindButton("Add a mount…", key="1", variant="success", id="btn-mount-open")
                if spec.mounts:
                    # Both act on the highlighted row, so they are named for it
                    # and they come as a pair: a list you can take a row out of
                    # but not correct is how a mount with one character wrong
                    # used to mean removing it and typing all three answers
                    # again.
                    yield KeybindButton("Edit highlighted…", key="2", id="btn-mount-edit")
                    yield KeybindButton(
                        "Remove highlighted", key="3", variant="error", id="btn-mount-remove"
                    )

        with StatusCard("Credential mounts & aliases"):
            derived = credential_mounts(spec)
            yield Label(
                "Mounts "
                + ", ".join(f"~/{name}" for name in CREDENTIAL_DIRS)
                + " so Claude Code and the Gemini CLI find your sign-in.",
                classes="field-hint",
            )
            yield Label(
                f"auto_mount_credentials: {'on' if spec.auto_mount_credentials else 'off'}",
                classes="field-hint",
            )
            if not spec.container_user:
                yield Label(
                    "No container user set: set one under Edit answers on the "
                    "Containerfile page.",
                    classes="field-warning",
                )
            elif spec.auto_mount_credentials and not derived:
                yield Label(
                    "None of those directories exist here, so nothing is mounted.",
                    classes="field-warning",
                )
            else:
                for mount in derived:
                    yield Label(f"{mount.spec}  ({mount.label})", classes="field-hint")

            accounts = (
                list(spec.claude_accounts)
                if spec.claude_accounts
                else discover_claude_accounts()
            )
            yield Label(
                f"aliases: {'on' if spec.aliases else 'off'}",
                classes="field-hint",
            )
            if accounts:
                yield Label(
                    f"Host Claude accounts in ~/.claude: {', '.join(accounts)}",
                    classes="field-hint",
                )
                if spec.aliases:
                    yield Label(
                        "Dev aliases and functions "
                        + ", ".join(f"claude-{acc}()" for acc in accounts)
                        + " generated in Containerfile (/etc/bash.bashrc).",
                        classes="field-hint",
                    )
            else:
                yield Label(
                    "No Claude account profiles found in ~/.claude. Use Add account… to create one.",
                    classes="field-hint",
                )
                if spec.aliases:
                    yield Label(
                        "Dev aliases (ls, ll, tree, cat, lg) generated in Containerfile (/etc/bash.bashrc).",
                        classes="field-hint",
                    )
            with Horizontal(classes="actions-row"):
                yield KeybindButton(
                    "Turn off credentials" if spec.auto_mount_credentials else "Turn on credentials",
                    key="1",
                    id="btn-credentials-toggle",
                )
                yield KeybindButton(
                    "Turn off aliases" if spec.aliases else "Turn on aliases",
                    key="2",
                    id="btn-aliases-toggle",
                )
                yield KeybindButton("Add account…", key="3", id="btn-account-add")

        with StatusCard("Persistent home"):
            yield from self._home_card(env)

    def _home_card(self, env: Environment) -> ComposeResult:
        """The container home: the state of the directory, and the two acts.

        Its own method because `build` is long enough and this is the one card
        with a refusal in it. Not a mount row: the home is devpods' own mount,
        derived from one answer the way the credential mounts are, and a row
        you could edit would invite editing something recomputed on the next
        launch. The sentence above the table says `/workspace` is not a row for
        the same reason.
        """
        spec = env.spec
        count, exists = self.discovery.home_entries(env)
        yield Label(
            f"Mounts {env.name}/{HOME_DIR}/ as the container home, so what it writes there stays.",
            classes="field-hint",
        )
        yield Label(
            f"persist_home: {'on' if spec.persist_home else 'off'}",
            classes="field-hint",
        )
        if not spec.persist_home:
            # Said while it is off, because this is the page that explains the
            # launch: every container is `--rm`, which is where the state goes.
            yield Label(
                "Off: every launch is --rm, so shell history and tool state go with the container.",
                classes="field-hint",
            )
        elif not exists:
            yield Label(
                f"{HOME_DIR}/ is not there yet; the next launch would make it and mount it empty.",
                classes="field-warning",
            )
        elif count == 0:
            yield Label(
                f"{HOME_DIR}/ is empty, so the container has no .bashrc until it is seeded.",
                classes="field-warning",
            )
        elif self.discovery.home_files(env) == 0:
            # Everything in it is an empty directory, which is what a launch
            # leaves behind: the nested mounts' destinations. Said rather than
            # counted as contents, because the seed is still the thing this
            # home needs and the card would otherwise look answered.
            yield Label(
                f"{HOME_DIR}/ holds {count} empty mountpoint(s) and no files, so seed it still.",
                classes="field-warning",
            )
        else:
            yield Label(f"{HOME_DIR}/ holds {count} item(s).", classes="field-hint")
        if spec.persist_home and spec.container_user and spec.auto_mount_credentials:
            # The credential mounts land INSIDE this one, and the host's copy
            # is the one that wins. Said here because a reader who has just
            # mounted a home over /home/<user> has every reason to think they
            # have just replaced their sign-in with an empty directory.
            yield Label(
                "Your ~/.claude and ~/.gemini still mount inside it; this home does not hide them.",
                classes="field-hint",
            )
        refusal = self._seed_refusal(env)
        if refusal is not None and spec.persist_home:
            # Drawn only while the home is on: with it off the refusal IS the
            # toggle beside it, and a warning saying "turn it on" above a
            # button labelled "Turn on" is a line that tells nobody anything.
            yield Label(refusal, classes="field-warning")
        with Horizontal(classes="actions-row"):
            yield KeybindButton(
                "Turn off" if spec.persist_home else "Turn on", key="1", id="btn-home-toggle"
            )
            # Never replaced by its refusal, only disabled by it: the control
            # that would fix the refusal is the toggle next to it, and a card
            # that swaps its buttons for a reason takes that away.
            yield KeybindButton(
                "Seed from the image",
                key="2",
                id="btn-home-seed",
                disabled=refusal is not None,
            )

    def _seed_refusal(self, env: Environment) -> str | None:
        """Why the home cannot be seeded, as a sentence, or None.

        Resolved before it is an act and in this order, the way
        `agent.session_command` does it: the answers first, because they cost
        nothing and they are what the reader can change; then podman; then the
        image, which is a subprocess; then the directory, which is the one
        reason that is about not destroying anything.
        """
        spec = env.spec
        if not spec.persist_home:
            return "Turn the home on first: a seeded directory nothing mounts is read by nobody."
        if not spec.container_user:
            return "No container user set: set one under Edit answers on the Containerfile page."
        if not self.engine.available:
            return self.engine.unavailable_reason
        image = image_name(env.name)
        if not self.engine.image_exists(image):
            return f"{image} is not built yet; build it on the Launch page first."
        # `home_files`, not `home_entries`: a launch leaves the nested mounts'
        # destinations here as empty directories, and a gate that counted
        # those would refuse the seed after the first launch of every
        # environment that has one. The reason the gate exists is not writing
        # over anything, and an empty directory is nothing.
        files = self.discovery.home_files(env)
        if files:
            return f"{HOME_DIR}/ already holds {files} file(s); seeding never writes over them."
        return None

    def after_build(self) -> None:
        env = self._selected_env()
        if env is None or not env.spec.mounts:
            return
        try:
            table = self.query_one("#table-mounts", DataTable)
        except Exception:
            return
        # Refused at the source, the way `widgets/env_list.py` does it: filling
        # the table announces a highlight for row 0, and that announcement is
        # not news -- the handler it reaches would write 0 over the row this
        # page is in the middle of restoring. That was a real defect (Remove
        # acted on row 0 after a removal) and the fix was a cursor restore
        # here; the refusal is what makes the restore the only answer, and what
        # makes the explicit paint below the first paint rather than a second
        # one. Two mutants measured zero before it: neither dropping this paint
        # nor dropping the handler's changed anything, because the fill's own
        # announcement was quietly doing both.
        with self.prevent(DataTable.RowHighlighted):
            # Two columns for the source, because the file and the machine are
            # two different answers and the whole point of this page is being
            # able to see that `$HOME/.ssh` became something real.
            table.add_columns(
                "Source (as written)", "On this machine", "Target", "Options", "State"
            )
            for mount in env.spec.mounts:
                resolved = mount.host_path
                table.add_row(
                    truncate(mount.source, 32),
                    "—" if resolved == mount.source else truncate(resolved, 32),
                    truncate(mount.container_path, 28),
                    or_dash(mount.options),
                    "left out" if mount.unusable else "ok",
                )
            row = min(self._row, len(env.spec.mounts) - 1)
            if row > 0:
                table.cursor_coordinate = (row, 0)
        self._refresh_detail()

    def _refresh_detail(self) -> None:
        """Spell out the highlighted mount, without rebuilding the page.

        A rebuild would move the cursor out from under the arrow key that got
        here -- the same reason the Launch page repaints its command line in
        place.
        """
        env = self._selected_env()
        if env is None:
            return
        try:
            detail = self.query_one("#mount-detail", Label)
        except Exception:
            # No mounts on this environment, so no detail line was composed.
            return
        mounts = env.spec.mounts
        if not mounts:
            return
        mount = mounts[min(self._row, len(mounts) - 1)]
        lines = [f"written:  {mount.written_spec}"]
        if mount.spec != mount.written_spec:
            lines.append(f"expanded: {mount.spec}")
        if mount.label:
            lines.append(f"label:    {mount.label}")
        if mount.unusable:
            lines.append(f"left out: {mount.reason or 'devpods cannot expand it'}")
        elif mount.read_only:
            lines.append("read-only inside the container")
        detail.update("\n".join(lines))

    # -- selection ------------------------------------------------------------

    def _selected_env(self) -> Environment | None:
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

    def env_changed(self, name: str | None) -> None:
        if name != self._env_name:
            self._env_name = name
            self._row = 0
            self.rebuild()

    # -- events ---------------------------------------------------------------

    def on_environment_list_chosen(self, event: EnvironmentList.Chosen) -> None:
        event.stop()
        if event.name_chosen == self._env_name:
            return
        self._env_name = event.name_chosen
        self._row = 0
        self.app.select_env(event.name_chosen)
        self.rebuild()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Record the row and repaint its detail -- see `after_build`."""
        if event.data_table.id == "table-mounts":
            self._row = event.cursor_row
            self._refresh_detail()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-mount-open":
            self._open_add_mount()
        elif button_id == "btn-mount-edit":
            self._open_edit_mount()
        elif button_id == "btn-mount-remove":
            self._confirm_remove()
        elif button_id == "btn-credentials-toggle":
            self._toggle_credentials()
        elif button_id == "btn-aliases-toggle":
            self._toggle_aliases()
        elif button_id == "btn-account-add":
            self._open_add_account()
        elif button_id == "btn-home-toggle":
            self._toggle_home()
        elif button_id == "btn-home-seed":
            self._seed_home()

    # -- actions --------------------------------------------------------------

    def _open_add_mount(self) -> None:
        env = self._selected_env()
        if env is None:
            return
        self.app.push_screen(
            MountDialog(env.name),
            lambda answer: self._mount_given(env, answer),
        )

    def _open_edit_mount(self) -> None:
        env = self._selected_env()
        if env is None or not env.spec.mounts:
            return
        index = min(self._row, len(env.spec.mounts) - 1)
        self.app.push_screen(
            MountDialog(env.name, mount=env.spec.mounts[index]),
            lambda answer: self._mount_edited(env, index, answer),
        )

    def _mount_edited(self, env: Environment, index: int, mount: Mount | None) -> None:
        """Replace the three answers of the mount at `index`, and nothing else.

        The window asks about source, target and options. A mount in the file
        may also carry a `label` somebody wrote by hand, and the expansions
        `read_spec` filled in, so the new answers are merged into the old mount
        rather than put in its place -- the expansions because they are about to
        be recomputed from a source that may have changed, the label because
        nothing on this page asked about it and nothing here may take it away.
        """
        if mount is None:
            return
        spec = env.spec.model_copy(deep=True)
        if index >= len(spec.mounts):
            return
        was = spec.mounts[index]
        if (was.source, was.target, was.options) == (mount.source, mount.target, mount.options):
            # Nothing changed, so nothing is written: a toml rewritten on a
            # cancelled-in-all-but-name edit is a changed mtime and a
            # notification about a change nobody made.
            return
        spec.mounts[index] = was.model_copy(
            update={
                "source": mount.source,
                "target": mount.target,
                "options": mount.options,
                "resolved_source": "",
                "resolved_target": "",
                "unusable": False,
                "reason": "",
            }
        )
        self._row = index
        self._write(env, spec, f"changed {was.source} → {mount.source}")

    def _mount_given(self, env: Environment, mount: Mount | None) -> None:
        """Append what the dialog came back with. Both ends are already checked.

        The dialog refuses a half-filled or relative mount, where the fields
        still exist to be corrected, so there is nothing to validate here. The
        contract is still tested directly: `_spec` in the wizard has the same
        shape and the same reason.
        """
        if mount is None:
            return
        spec = env.spec.model_copy(deep=True)
        # Stored as written, not as expanded: the file is the record, and
        # `read_spec` expands on the way back in. Writing the expanded form
        # would bake this machine's $HOME into a file that may be shared.
        spec.mounts = [*spec.mounts, mount]
        # The new row is the last one, and it is what the person just made, so
        # the cursor goes to it rather than staying where it was.
        self._row = len(spec.mounts) - 1
        self._write(env, spec, f"added {mount.source} → {mount.target}")

    def _confirm_remove(self) -> None:
        env = self._selected_env()
        if env is None or not env.spec.mounts:
            return
        index = min(self._row, len(env.spec.mounts) - 1)
        mount = env.spec.mounts[index]
        self.app.push_screen(
            ConfirmDialog(
                f"Remove {mount.spec} from {env.name}?",
                f"Only the entry in {CONFIG_NAME} is removed. "
                f"{Path(mount.source).name or mount.source} on your machine is "
                "not touched.",
                confirm_label="Remove",
                destructive=True,
            ),
            lambda answer: self._remove_answered(env, index, bool(answer)),
        )

    def _remove_answered(self, env: Environment, index: int, confirmed: bool) -> None:
        if not confirmed:
            return
        spec = env.spec.model_copy(deep=True)
        if index >= len(spec.mounts):
            return
        removed = spec.mounts.pop(index)
        self._row = max(0, index - 1)
        self._write(env, spec, f"removed {removed.source}")

    def _toggle_credentials(self) -> None:
        env = self._selected_env()
        if env is None:
            return
        spec = env.spec.model_copy(deep=True)
        spec.auto_mount_credentials = not spec.auto_mount_credentials
        self._write(
            env,
            spec,
            "credential mounts "
            + ("on" if spec.auto_mount_credentials else "off"),
        )

    def _toggle_aliases(self) -> None:
        env = self._selected_env()
        if env is None:
            return
        spec = env.spec.model_copy(deep=True)
        spec.aliases = not spec.aliases
        self._write(
            env,
            spec,
            "aliases " + ("on" if spec.aliases else "off"),
        )

    def _open_add_account(self) -> None:
        self.app.push_screen(
            AddAccountDialog(),
            self._account_name_given,
        )

    def _account_name_given(self, name: str | None) -> None:
        if not name:
            return
        outcome = create_claude_account(name)
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()

    def _toggle_home(self) -> None:
        """Turn `persist_home` on or off, making the directory when it goes on.

        The directory is made here and not at the next launch because podman
        would make it too -- and as the launch, not as this page, so a failure
        would be an error in a terminal where the TUI used to be. A mkdir that
        cannot happen is a reason on this card instead, and the key is not
        written: `persist_home = true` over a directory devpods could not make
        is an answer that cannot be carried out.

        Turning it off leaves the directory exactly where it is. The files in
        it are the person's, and the next launch simply stops mounting them --
        `remove`, never `delete`, and here not even remove.
        """
        env = self._selected_env()
        if env is None:
            return
        spec = env.spec.model_copy(deep=True)
        spec.persist_home = not spec.persist_home
        if spec.persist_home:
            created = self.discovery.create_home(env)
            if not created.ok:
                self.notify(created.message, severity="error")
                return
        self._write(
            env,
            spec,
            "persistent home " + ("on" if spec.persist_home else "off"),
        )

    def _seed_home(self) -> None:
        """Copy the image's own home into `<env>/home`, once.

        No confirmation, and that is `_seed_refusal`'s doing rather than an
        omission: the act is offered only onto an empty directory, so there is
        nothing it can write over and nothing to be asked about. The reader
        presses it again after emptying the directory by hand, which is the
        only way devpods will replace a file that came from a session of
        theirs.
        """
        env = self._selected_env()
        if env is None:
            return
        refusal = self._seed_refusal(env)
        if refusal is not None:
            # The button is disabled, so this is the path nothing takes -- kept
            # because the refusal is computed when the card is DRAWN, and the
            # image can go while the page sits there.
            self.notify(refusal, severity="error")
            return
        created = self.discovery.create_home(env)
        if not created.ok:
            self.notify(created.message, severity="error")
            return
        outcome = self.engine.seed_home(
            seed_home_argv(image_name(env.name), env.path, env.spec.container_user)
        )
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()

    def _write(self, env: Environment, spec: EnvironmentSpec, message: str) -> None:
        """Write the toml, then rebuild so the page is showing the file again.

        Every change on this page is one write: there is no draft and no Save
        button, because each of these is a single answer rather than a form, and
        a mount list that disagreed with the file it is stored in is exactly the
        confusion the old `EXTRA_MOUNTS` array caused.
        """
        outcome = write_spec(env.path, spec)
        self.notify(
            f"{message}; {outcome.message}" if outcome.ok else outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
