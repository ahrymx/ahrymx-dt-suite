"""The recipe: a block devpods owns, inside a file it does not.

The page is built around one invariant, stated in `core/containerfile.py` and
visible here as the thing every control is arranged to protect: **devpods
re-renders its block and never edits it.** Everything outside the markers
belongs to the person, is shown as a count rather than as content, and is
written back byte for byte.

Two consequences shape the controls:

* **An unrecognised marker layout is a refusal, not a repair.** Two opening
  markers means somebody edited by hand or a merge went badly; overwriting the
  wrong region would lose work that has no copy. The page names the lines and
  offers the file in an editor.
* **Adopting someone else's Containerfile backs it up first.** The block goes
  above their text, their text is untouched, and a `FROM` of theirs left below
  the block is reported -- podman takes the last `FROM` as the final stage, so
  that one would quietly win.

**Two sections, and the forms are modals.** This page had six cards at once:
the environment chooser, a legacy-conf notice, the answers, the block, the
lines outside it, and the raw editor -- and the answers card was the expensive
one. Sitting beside the block it renders, it forced the page to hold a *draft*:
typed-but-unsaved answers, compared against the file on every keystroke to
decide whether Save was live and whether the block write had to be refused,
surviving a rebuild that throws the fields away. Moving it to
`dialogs/answers.py` does not hide that machinery, it **deletes** it: a block
rendered from answers that disagree with `devpods.toml` cannot happen when
there is no moment at which fields and a block are on screen together. What is
left is a list of environments and the one card the page is named after.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, Static

from devpods.core.config import migrate_legacy, read_legacy, write_spec
from devpods.core.containerfile import (
    Split,
    from_lines_outside_block,
    packages_for,
    render,
    rerendered,
    splice,
    split,
)
from devpods.core.models import Environment, EnvironmentSpec
from devpods.core.paths import CONFIG_NAME, LEGACY_CONFIG_NAME
from devpods.services.discovery import DiscoveryService
from devpods.ui.dialogs.answers import AnswersDialog
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.dialogs.migrate import MigrateDialog
from devpods.ui.dialogs.raw_file import RawFileDialog
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.env_list import (
    CONFIG,
    NAME,
    RECIPE,
    Column,
    EnvironmentList,
    environment_section,
)
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)


class ContainerfileView(DevpodsView):
    """The generated block, the file around it, and the doors to both."""

    view_title = "Containerfile"
    view_subtitle = "The generated block, and the file around it"

    def __init__(
        self, discovery: DiscoveryService | None = None, id: str | None = None
    ) -> None:
        super().__init__(id=id)
        self.discovery = discovery or DiscoveryService()
        self._env_name: str | None = None
        self._environments: list[Environment] = []

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        self._environments = self.discovery.environments()
        env = self._selected_env()
        if env is None:
            with StatusCard("No environments"):
                yield Label(
                    f"Nothing under {self.discovery.root} holds a Containerfile "
                    "or a Dockerfile yet.",
                    classes="field-warning",
                )
                yield Label(
                    "The wizard asks four questions and writes the directory, "
                    "the recipe and the answers beside it. The hand-written "
                    "half is the region below the generated block, and this "
                    "page is where it is edited.",
                    classes="field-hint",
                )
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "New environment", variant="primary", id="btn-new-env"
                    )
            return

        text = self.discovery.recipe_text(env)
        found = split(text)

        yield from environment_section(
            environments=self._environments,
            columns=self._columns(),
            current=env.name,
            hints=[
                "The same environment every other page is on; moving here "
                "moves it there too. Block says whether devpods' markers are "
                "in that environment's recipe.",
            ],
            notes=list(self._legacy_note(env)),
            buttons=list(self._doors(env)),
        )
        yield from self._recipe_card(env, found, text)

    def _columns(self) -> tuple[Column, ...]:
        """The four columns, one of which only this page can answer.

        `Block` reads each environment's recipe, so a rebuild of this page is
        one small file read per environment. That is the cost of the column
        being useful: whether devpods' markers are in a file is the single fact
        this page exists to act on, and a reader who has to select each
        environment to find out has a list that tells them nothing.
        """
        return (NAME, RECIPE, ("Block", self._block_label), CONFIG)

    def _block_label(self, env: Environment) -> str:
        if env.containerfile is None:
            return "—"
        found = split(self.discovery.recipe_text(env))
        if not found.ok:
            # Deliberately a question rather than a verdict: the refusal is
            # about devpods not knowing which pair is real.
            return "markers?"
        return "written" if found.has_block else "none"

    def _legacy_note(self, env: Environment) -> ComposeResult:
        if env.has_legacy_conf and not env.has_toml:
            yield Label(
                f"{env.name}'s answers are still in a bash {LEGACY_CONFIG_NAME}. "
                f"devpods reads it, but cannot write it: it was a file the "
                f"launcher ran. Migrating writes {CONFIG_NAME} and renames the "
                f"conf.",
                classes="field-warning",
            )

    def _doors(self, env: Environment) -> ComposeResult:
        """The buttons under the list: everything that opens a window.

        All three forms this page used to draw inline are here as one row,
        because that is what the list is for -- you pick an environment and
        then say what you want to do to it.
        """
        yield Button("New environment", variant="primary", id="btn-new-env")
        yield Button("Edit answers…", id="btn-answers-open")
        yield Button(f"Open {env.recipe_name}…", id="btn-raw-open")
        if env.has_legacy_conf and not env.has_toml:
            yield Button("Review and migrate", variant="success", id="btn-migrate")

    def _recipe_card(
        self, env: Environment, found: Split, text: str
    ) -> ComposeResult:
        """The one card this page is named after: the block, and the file's own.

        The answers are not in it and neither is the editor, so what is left is
        a single question -- what would devpods write, and what is already
        there -- with the one button that acts on it.
        """
        with StatusCard(f"{env.recipe_name} in {env.name}"):
            if not found.ok:
                yield Label(
                    found.reason or "the markers are not a single pair",
                    classes="field-error",
                )
                yield Label(
                    "The block is replaced whole, so devpods has to know "
                    "exactly which lines are its own. It will not guess which "
                    "pair is real. Fix the markers in the file -- or delete "
                    "both and adopt it again.",
                    classes="field-hint",
                )
                return

            block = render(env.spec)
            packages = packages_for(env.spec)
            yield Label(
                f"{len(block.splitlines())} lines, installing {len(packages)} "
                f"apt package(s). Rendered from the answers in {CONFIG_NAME}, "
                "not read from the file.",
                classes="field-hint",
            )
            yield Static(block, classes="code-block", id="preview-block")

            user_lines = [line for line in found.user_text.splitlines() if line.strip()]
            if found.has_block:
                yield Label(
                    f"{len(user_lines)} non-blank line(s) outside the markers. "
                    "devpods never reads, moves or rewrites them.",
                    classes="field-hint",
                )
            elif text.strip():
                yield Label(
                    f"{len(user_lines)} non-blank line(s), all of them yours: "
                    "there is no devpods block in this file yet. Adopting puts "
                    "the block above them and backs the file up first.",
                    classes="field-hint",
                )
            else:
                yield Label(
                    f"{env.recipe_name} is empty."
                    if env.containerfile
                    else "This environment has no Containerfile.",
                    classes="field-hint",
                )

            stray = from_lines_outside_block(text)
            if stray and found.has_block:
                yield Label(
                    f"FROM outside the block, on line(s) "
                    f"{', '.join(map(str, stray))}. podman takes the LAST FROM "
                    "as the final stage, so one below the block wins over the "
                    "base image devpods rendered.",
                    classes="field-warning",
                )

            with Horizontal(classes="actions-row"):
                if found.has_block:
                    yield Button(
                        "Write block into " + env.recipe_name,
                        variant="primary",
                        id="btn-block-write",
                    )
                else:
                    yield Button(
                        "Adopt " + (env.recipe_name if text.strip() else "this file"),
                        variant="success",
                        id="btn-block-adopt",
                    )

    # -- selection ------------------------------------------------------------

    def _selected_env(self) -> Environment | None:
        """The environment this page is on. Same order of preference as Launch."""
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
        """Told by the app that another page chose a different environment."""
        if name != self._env_name:
            self._env_name = name
            self.rebuild()

    # -- events ---------------------------------------------------------------

    def on_environment_list_chosen(self, event: EnvironmentList.Chosen) -> None:
        event.stop()
        if event.name_chosen == self._env_name:
            return
        self._env_name = event.name_chosen
        self.app.select_env(event.name_chosen)
        self.rebuild()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        env = self._selected_env()
        if env is None:
            return
        button_id = event.button.id

        if button_id == "btn-answers-open":
            self._edit_answers(env)
        elif button_id == "btn-block-write":
            self._write_block(env)
        elif button_id == "btn-block-adopt":
            self._adopt(env)
        elif button_id == "btn-raw-open":
            self._open_raw(env)
        elif button_id == "btn-migrate":
            self._offer_migration(env)

    # -- actions --------------------------------------------------------------

    def _edit_answers(self, env: Environment) -> None:
        self.app.push_screen(
            AnswersDialog(env.name, env.spec),
            lambda answer: self._answers_given(env, answer),
        )

    def _answers_given(self, env: Environment, spec: EnvironmentSpec | None) -> None:
        """Write what the dialog came back with, and nothing if it was cancelled.

        The write is the whole of it. There is no "unsaved" state to enter and
        no block to re-render here: the page redraws from the file, the block
        card shows what the new answers render to, and writing it into the
        recipe is the button next to it -- which is one press rather than an
        invisible consequence of having filled in a form.
        """
        if spec is None:
            return
        outcome = write_spec(env.path, spec)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _write_block(self, env: Environment) -> None:
        text = self.discovery.recipe_text(env)
        spliced, reason = rerendered(text, env.spec)
        if reason is not None:
            self.notify(reason, severity="error")
            self.rebuild()
            return
        outcome = self.discovery.write_recipe(env, spliced)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _adopt(self, env: Environment) -> None:
        text = self.discovery.recipe_text(env)
        stray = from_lines_outside_block(text)
        detail = (
            f"{env.recipe_name} will be copied to {env.recipe_name}.bak.<stamp> "
            "first, and your lines kept below the block."
        )
        if stray:
            detail += (
                f" Your FROM on line(s) {', '.join(map(str, stray))} stays where "
                "it is, and podman would take the last one as the final stage."
            )
        self.app.push_screen(
            ConfirmDialog(
                f"Put a devpods block at the top of {env.name}'s {env.recipe_name}?",
                detail,
                confirm_label="Adopt",
            ),
            lambda answer: self._adopt_answered(env, bool(answer)),
        )

    def _adopt_answered(self, env: Environment, confirmed: bool) -> None:
        if not confirmed:
            return
        text = self.discovery.recipe_text(env)
        backup = self.discovery.backup_recipe(env)
        outcome = self.discovery.write_recipe(env, splice(text, render(env.spec)))
        if outcome.ok and backup is not None:
            self.notify(f"{outcome.message}; previous file kept as {backup.name}")
        else:
            self.notify(
                outcome.message, severity="information" if outcome.ok else "error"
            )
        self.rebuild()

    def _open_raw(self, env: Environment) -> None:
        self.app.push_screen(
            RawFileDialog(
                f"{env.name}'s {env.recipe_name}, as it is on disk",
                self.discovery.recipe_text(env),
            ),
            lambda answer: self._raw_given(env, answer),
        )

    def _raw_given(self, env: Environment, text: str | None) -> None:
        if text is None:
            return
        outcome = self.discovery.write_recipe(env, text)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        self.rebuild()

    def _offer_migration(self, env: Environment) -> None:
        report = read_legacy(env.path / LEGACY_CONFIG_NAME)
        self.app.push_screen(
            MigrateDialog(env.name, report),
            lambda answer: self._migration_answered(env, bool(answer)),
        )

    def _migration_answered(self, env: Environment, confirmed: bool) -> None:
        if not confirmed:
            return
        outcome = migrate_legacy(env.path)
        self.notify(
            f"{outcome.message}. {outcome.detail}" if outcome.detail else outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
