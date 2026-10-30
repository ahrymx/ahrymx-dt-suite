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
lines outside it, and an editor on the raw file -- and the answers card was the
expensive one. Sitting beside the block it renders, it forced the page to hold a *draft*:
typed-but-unsaved answers, compared against the file on every keystroke to
decide whether Save was live and whether the block write had to be refused,
surviving a rebuild that throws the fields away. Moving it to
`dialogs/answers.py` does not hide that machinery, it **deletes** it: a block
rendered from answers that disagree with `devpods.toml` cannot happen when
there is no moment at which fields and a block are on screen together. What is
left is a list of environments and the one card the page is named after.

**The card is the file, in an editor.** It showed the block devpods *would*
render -- which answered a question nobody arrives with ("what does
`devpods.toml` say?") and hid the one they do ("what is in my Containerfile?").
Now it is the file off the disk, markers and all, in a `TextArea`: read-only and
unfocusable until `Edit` is pressed, because a focused `TextArea` eats printable
keys and the page's own `n`/`r`/`e` bindings would die while somebody was merely
reading. The rendered block keeps its line and package counts.

It is also as tall as the terminal allows: the card is the page's last and the
editor its last widget, so the stylesheet hands the card whatever the
environment list does not want and the editor takes the rest of the card. The
card carries a twenty-row minimum, which is what turns a terminal too short for
it into a scrollable page rather than a card with no file in it.

**A save that changed devpods' own lines is refused.** The invariant is not
relaxed by putting an editor on the page: the region between the markers is
written by a render and by nothing else, so a save is compared against the
block on disk and refused by line number if it differs at all -- markers
included. The escape from a refusal cannot itself be a restricted editor, so
the row beside the list keeps a second door, and it leads out of devpods:
`Open in <editor>` suspends the interface, hands the file to `$EDITOR` in the
terminal, and re-reads it afterwards -- see `services/editor.py`. A file whose
markers were already unreadable has no block to protect, so any save of it goes
through here too: that is the case this page could not fix at all before it had
an editor in it.
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, TextArea

from devpods.core.agent import agent_recipe
from devpods.core.config import migrate_legacy, read_legacy, write_spec
from devpods.core.containerfile import (
    Split,
    from_lines_outside_block,
    is_supported_base,
    packages_for,
    render,
    rerendered,
    splice,
    split,
)
from devpods.core.models import DEFAULT_BASE_IMAGE, Environment, EnvironmentSpec
from devpods.core.paths import CONFIG_NAME, LEGACY_CONFIG_NAME
from devpods.services.discovery import DiscoveryService
from devpods.services.editor import edit_file, editor_name
from devpods.ui.dialogs.answers import AnswersDialog
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.dialogs.migrate import MigrateDialog
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.env_list import (
    CONFIG,
    NAME,
    RECIPE,
    Column,
    EnvironmentList,
    environment_section,
)
from devpods.ui.widgets.keybind_button import KeybindButton
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)


class ContainerfileView(DevpodsView):
    """The generated block, the file around it, and the doors to both."""

    view_title = "Containerfile"

    def __init__(
        self, discovery: DiscoveryService | None = None, id: str | None = None
    ) -> None:
        super().__init__(id=id)
        self.discovery = discovery or DiscoveryService()
        self._env_name: str | None = None
        self._environments: list[Environment] = []
        #: Preview or edit. The card draws the same file either way; this says
        #: whether the `TextArea` is writable and which buttons sit under it.
        self._editing = False
        #: What is typed and not saved. A rebuild throws the `TextArea` away
        #: and this page rebuilds on nearly everything, so without the draft
        #: the first redraw during an edit would quietly revert the file to
        #: what is on disk. It is the one piece of unsaved state the page
        #: holds, which is why it is dropped rather than carried whenever the
        #: environment changes.
        self._draft: str | None = None
        #: Why the last save was refused, drawn above the editor. Cleared by
        #: the next save, by Cancel, and by moving to another environment.
        self._refusal: str | None = None

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        self._environments = self.discovery.environments()
        env = self._selected_env()
        if env is None:
            with StatusCard("No environments"):
                yield Label(
                    f"No Containerfile or Dockerfile under {self.discovery.root}.",
                    classes="field-warning",
                )
                yield Label(
                    "The wizard writes the directory, the recipe and the answers.",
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
                "Shared with every page. Block says whether devpods' markers are in the recipe.",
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
                f"{env.name}'s answers are in a bash {LEGACY_CONFIG_NAME}, "
                f"which devpods reads but cannot write.",
                classes="field-warning",
            )

    def _doors(self, env: Environment) -> ComposeResult:
        """The buttons under the list: everything that opens a window.

        All three forms this page used to draw inline are here as one row,
        because that is what the list is for -- you pick an environment and
        then say what you want to do to it.
        """
        yield KeybindButton("New environment", key="1", variant="primary", id="btn-new-env")
        yield KeybindButton("Edit answers…", key="2", id="btn-answers-open")
        if env.reserved:
            # devpods writes the whole of its own recipe, so the door that
            # leads out to an editor leads to an edit the next build undoes.
            return
        # Named after the editor it will actually start, because what this
        # button does is leave devpods: no ellipsis, since nothing opens
        # in here. A box with no editor still gets the button -- pressing it
        # is how you find out what is missing, and a door that is simply
        # absent on the one page that owns a refusal is the worse failure.
        editor = editor_name()
        yield KeybindButton(
            f"Open in {editor}" if editor else "Open in an editor",
            key="3",
            id="btn-recipe-external",
        )
        if env.has_legacy_conf and not env.has_toml:
            yield KeybindButton("Review and migrate", key="4", variant="success", id="btn-migrate")

    def _recipe_card(
        self, env: Environment, found: Split, text: str
    ) -> ComposeResult:
        """The one card this page is named after: the file, and the doors to it.

        Everything above the editor is arithmetic and warnings about the file on
        disk -- never about the draft, which has not happened yet. The editor
        itself shows the draft when there is one, because that is the thing the
        reader is typing into.
        """
        # `-fill` is what makes the editor take the rest of the terminal:
        # the card is the page's last one, and the stylesheet hands it the
        # room the list above it does not want.
        with StatusCard(f"{env.recipe_name} in {env.name}", classes="-fill"):
            if env.reserved:
                yield from self._agent_recipe_head(env, text)
            elif not found.ok:
                yield Label(
                    found.reason or "the markers are not a single pair",
                    classes="field-error",
                )
                yield Label(
                    "Fix the markers here, or delete both and adopt the file "
                    "again; this editor is unrestricted.",
                    classes="field-hint",
                )
            else:
                yield from self._counts(env, found, text)

            stray = from_lines_outside_block(text)
            if stray and found.has_block:
                yield Label(
                    f"FROM outside the block on line(s) "
                    f"{', '.join(map(str, stray))}: podman uses the last one, "
                    "not devpods' base.",
                    classes="field-warning",
                )

            # Beside the other warning about the block's FROM, because it is
            # about the same line. Said on the page and not only in the window
            # that offers the base: a file devpods did not write is read here
            # first, and the answers window may never be opened at all.
            if not env.reserved and not is_supported_base(env.spec.base):
                yield Label(
                    f"{env.spec.base} is not a base devpods renders for; "
                    "the block installs with apt.",
                    classes="field-warning",
                )

            if self._refusal is not None:
                yield Label(self._refusal, classes="field-error")

            if self._editing and found.has_block:
                yield Label(
                    f"Lines {found.open_lines[0]}-{found.close_lines[0]} are "
                    "devpods'; a save that changes one of them is refused.",
                    classes="field-warning",
                )

            # The buttons are ABOVE the file, which is where a toolbar goes
            # and also the only place they stay: the editor now runs to the
            # bottom edge of the card, so anything below it is off the bottom
            # of the terminal by construction -- which is the same mistake,
            # one step further on, that moved the editor into a window the
            # first time.
            if not env.reserved:
                with Horizontal(classes="actions-row"):
                    yield from self._recipe_buttons(env, found, text)

            editor = TextArea(
                self._shown_text(text),
                id="editor-recipe",
                classes="" if self._editing else "-preview",
                show_line_numbers=True,
                read_only=not self._editing,
                show_cursor=self._editing,
            )
            # A preview nobody can focus, on purpose: a focused `TextArea`
            # consumes printable keys, and `n`/`r`/`e`/`q` would stop working
            # on a page somebody was only looking at.
            editor.can_focus = self._editing
            yield editor

    def _agent_recipe_head(self, env: Environment, text: str) -> ComposeResult:
        """devpods' own recipe: one line, and Re-render when it is out of date.

        No Edit and no Adopt: every line of this file is devpods', so the only
        thing a person can change is the answers, and the only write is putting
        devpods' recipe back. Building is on the Agent page, which writes the
        recipe first anyway.
        """
        current = text == agent_recipe(env.spec)
        yield Label(
            "devpods writes all of this file from the answers; build it on the Agent page."
            + ("" if current else " It is out of date."),
            classes="field-hint" if current else "field-warning",
        )
        with Horizontal(classes="actions-row"):
            yield KeybindButton(
                "Re-render " + env.recipe_name,
                key="1",
                variant="primary",
                id="btn-agent-rerender",
                disabled=current,
            )

    def _counts(self, env: Environment, found: Split, text: str) -> ComposeResult:
        """One line of arithmetic: what is in the file, and what would be.

        One `Label` and not two. `.field-hint` carries a blank row under it, and
        a second hint under a card title was two rows that pushed the editor's
        own buttons off a 46-row terminal -- which is the thing this page was
        rearranged to stop doing.

        The re-render sentence is the only thing on the card that is not the
        file, and it stays: "would a re-render change anything" is the question
        the button under it answers. What went with the wording round is
        `Adopting backs the file up first` -- a promise about a button, on a
        line about the file, costing a third row of a card whose job is to show
        the file. The README says it once; so does the confirmation.
        """
        user_lines = [line for line in found.user_text.splitlines() if line.strip()]
        if found.has_block:
            about_file = (
                f"{len((found.block or '').splitlines())} generated line(s) on "
                f"{found.open_lines[0]}-{found.close_lines[0]}, "
                f"{len(user_lines)} non-blank line(s) of yours."
            )
        elif text.strip():
            about_file = (
                f"{len(user_lines)} non-blank line(s), all yours: no devpods "
                "block yet."
            )
        else:
            about_file = (
                f"{env.recipe_name} is empty."
                if env.containerfile
                else "This environment has no Containerfile."
            )

        block = render(env.spec)
        packages = packages_for(env.spec)
        yield Label(
            f"{about_file} A re-render from {CONFIG_NAME} would be "
            f"{len(block.splitlines())} lines, installing {len(packages)} apt "
            "package(s).",
            classes="field-hint",
        )

    def _recipe_buttons(
        self, env: Environment, found: Split, text: str
    ) -> ComposeResult:
        """Edit, or save and cancel. The write button is not offered mid-edit.

        Writing the block while a draft is on screen would be two writers on
        one file in one gesture -- the render and the save -- and whichever ran
        second would silently undo the other.
        """
        if self._editing:
            yield KeybindButton("Cancel", key="1", id="btn-recipe-cancel")
            yield KeybindButton("Save file", key="2", variant="primary", id="btn-recipe-save")
            return

        yield KeybindButton("Edit", key="1", id="btn-recipe-edit")
        if not found.ok:
            return
        if found.has_block:
            yield KeybindButton(
                "Write block into " + env.recipe_name,
                key="2",
                variant="primary",
                id="btn-block-write",
            )
        else:
            yield KeybindButton(
                "Adopt " + (env.recipe_name if text.strip() else "this file"),
                key="2",
                variant="success",
                id="btn-block-adopt",
            )

    def _shown_text(self, text: str) -> str:
        """The file, or the draft being typed over it."""
        if self._editing and self._draft is not None:
            return self._draft
        return text

    def after_build(self) -> None:
        """Put the cursor in the editor whenever the editor is the point.

        Every rebuild, not only the one that started the edit: a refused save
        redraws the card with the refusal above it, and the reader's next act
        is still typing.
        """
        if not self._editing:
            return
        try:
            self.query_one("#editor-recipe", TextArea).focus()
        except Exception:
            pass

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
        """Told by the app that another page chose a different environment.

        A draft does not travel. It is text for one file, and seeding another
        environment's editor with it is how a Containerfile ends up with
        somebody else's `FROM` in it.
        """
        if name != self._env_name:
            self._env_name = name
            self._end_edit()
            self.rebuild()

    # -- events ---------------------------------------------------------------

    def on_environment_list_chosen(self, event: EnvironmentList.Chosen) -> None:
        event.stop()
        if event.name_chosen == self._env_name:
            return
        self._env_name = event.name_chosen
        self.app.select_env(event.name_chosen)
        self._end_edit()
        self.rebuild()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        env = self._selected_env()
        if env is None:
            return
        button_id = event.button.id

        if button_id == "btn-answers-open":
            self._edit_answers(env)
        elif button_id == "btn-agent-rerender":
            self._rerender_agent(env)
        elif button_id == "btn-block-write":
            self._write_block(env)
        elif button_id == "btn-block-adopt":
            self._adopt(env)
        elif button_id == "btn-recipe-edit":
            self._begin_edit()
        elif button_id == "btn-recipe-save":
            self._save_recipe(env)
        elif button_id == "btn-recipe-cancel":
            self._cancel_edit()
        elif button_id == "btn-recipe-external":
            self._open_externally(env)
        elif button_id == "btn-migrate":
            self._offer_migration(env)

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        """Remember what is typed, and do not redraw: a redraw eats it."""
        if event.text_area.id != "editor-recipe" or not self._editing:
            return
        self._draft = event.text_area.text

    # -- actions --------------------------------------------------------------

    def _begin_edit(self) -> None:
        self._editing = True
        self._draft = None
        self._refusal = None
        self.rebuild()

    def _cancel_edit(self) -> None:
        self._end_edit()
        self.rebuild()

    def _end_edit(self) -> None:
        """Back to preview, with nothing remembered."""
        self._editing = False
        self._draft = None
        self._refusal = None

    def _save_recipe(self, env: Environment) -> None:
        """Write what is in the editor, unless it changed devpods' own lines.

        The comparison is against the block on disk rather than against a
        re-render of the answers: the two differ whenever the answers have
        moved on, and refusing a save because somebody else's button is owed a
        press would be a refusal nobody could act on.

        An unreadable pair of markers has no block to protect, so the save goes
        through -- the file is already in the state the refusal exists to
        prevent, and this is the one editor that can get it out.
        """
        draft = self.query_one("#editor-recipe", TextArea).text
        was = split(self.discovery.recipe_text(env))
        if was.has_block and split(draft).block != was.block:
            self._draft = draft
            self._refusal = (
                f"Lines {was.open_lines[0]}-{was.close_lines[0]} are inside the "
                "devpods block. devpods renders those; edit the answers "
                "instead. Nothing was written."
            )
            self.rebuild()
            return

        outcome = self.discovery.write_recipe(env, draft)
        self.notify(outcome.message, severity="information" if outcome.ok else "error")
        if outcome.ok:
            self._end_edit()
        else:
            self._draft = draft
        self.rebuild()

    def _edit_answers(self, env: Environment) -> None:
        self.app.push_screen(
            AnswersDialog(
                env.name, env.spec, fixed_base=DEFAULT_BASE_IMAGE if env.reserved else None
            ),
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

    def _rerender_agent(self, env: Environment) -> None:
        """Put devpods' whole recipe back. No backup: there is nothing of yours in it."""
        outcome = self.discovery.write_recipe(env, agent_recipe(env.spec))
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

    def _open_externally(self, env: Environment) -> None:
        """Hand the file to the reader's own editor, and re-read it after.

        Any draft on the page goes first. The editor writes the same file the
        page is showing, so text typed here against the version that existed
        before would be a draft of a file that no longer exists -- and devpods
        has no idea what the editor did, which is the point of the door.
        """
        self._end_edit()
        outcome = edit_file(self.app, env.path / env.recipe_name)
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
