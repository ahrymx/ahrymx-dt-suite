"""The page that exists so a broken mount cannot be invisible.

`podman run -v '$WORKTREE/src:/src:z'` does not fail. It creates a host
directory whose name is literally `$WORKTREE`, mounts it, and puts you in a
container where your files are missing and the mount looks fine. The bash
devpods could not have told you: a mount was two words in an `EXTRA_MOUNTS`
array that got `source`d, so there was nothing to show and nothing to check.

So the assertions here are mostly about *saying* rather than about doing:

* the source as written and the source on this machine are **two columns**,
  because the whole question on this page is whether `$HOME/.ssh` became
  something real;
* a mount devpods will not expand is marked **left out** and counted, rather
  than quietly handed to podman;
* a save writes the form the person **wrote**, never the expanded one -- a
  `devpods.toml` with this machine's home directory baked into it means the
  wrong thing on any other machine, and the shipped example documents `$HOME`;
* removing names the mount and says what is *not* touched, because "remove" in
  a tool that mounts directories has an obvious wrong reading.

The credential mounts are shown but are not rows: they are derived from two
answers on this page, and an editable row for something recomputed on the next
launch is an invitation to edit something that does not persist.

**Three sections, and the form is a window.** The list of environments, the
mounts of the one under the cursor, and the credential mounts it derives. The
form used to be a fourth card -- three empty fields taking up a third of the
page whether or not anybody was adding anything, between two cards about what
already exists -- and is now `dialogs/mount.py`, which both acts share: adding
opens it empty, `Edit highlighted…` opens it on the mount under the cursor with
the three answers in it. It also holds both of its own refusals: a mount with one end, and a target podman would read as a
named volume. They are reasons the *fields* are wrong rather than reasons the
write failed, so they are answered where the fields still exist to be
corrected, and this file asserts them on the dialog rather than on the page.

The mount the cursor is on is spelled out under the table, because the table
has to truncate -- five columns of paths do not fit a terminal -- and the detail
line is the only place a mount's label and its refusal can be read. It is
repainted in place, not by a rebuild, for the Launch page's reason: a rebuild
would move the cursor out from under the arrow key that got here.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **531 passing, 0 failing**. Rows marked
with a dagger are this round's and were measured against that suite; the rest
are Phase-3 numbers against **431**, the suite less `test_installer.py`, which
no mutant in a Python file can reach -- a count is a fact about a suite at a
moment.

    mounts.py: the resolved source is not a column of its own         6 failures
    mounts.py: removing acts without asking                           3
    config.py: a saved mount is written expanded                      2
    mounts.py: the detail line is not painted on the first draw †     2
    add_mount.py: Cancel adds the mount anyway †                      1
    add_mount.py: a mount with one end is accepted †                  1
    add_mount.py: a relative target is accepted †                     1
    add_mount.py: escape is not cancel †                              1
    add_mount.py: the options field starts empty instead of `z` †     1
    mounts.py: a missing container user is not reported               1
    mounts.py: a new mount does not take the cursor †                 1
    mounts.py: adding a mount replaces the list                       1
    mounts.py: every mount is reported as usable                      1
    mounts.py: moving the mount cursor does not repaint the detail †  1
    mounts.py: removing always acts on the first row                  1
    mounts.py: removing ignores the answer                            1
    mounts.py: the credential toggle does not toggle                  1
    mounts.py: the detail line always shows the first mount †         1
    mounts.py: the detail line drops the expanded source †            1
    mounts.py: the left-out count is not said                         1
    mounts.py: the mount cursor is not restored after a rebuild †     1
    mounts.py: the mounts fill is not prevented from announcing †     1
    mounts.py: the page ignores the environment the app is on         1
    mounts.py: the remove dialog does not name the mount              1
    mounts.py: the remove dialog drops the reassurance                1
    mounts.py: the row-highlight handler rebuilds the page †          1
    mounts.py: the workspace mount is not named                       1

A highlight handler that rebuilds was worth eight failures through Phase 4 and
is worth one now, and the fall is a fact about this page rather than about the
suite. It was eight because the rebuild never settled: `DataTable.add_row`
announces a `RowHighlighted` for row 0, the rebuilt table announced it again,
and eight tests gave up waiting -- a *timeout* count, which is why it had
measured 8, 10 and 11 across three sweeps depending on machine load. The fill
is wrapped in `prevent` now, so a rebuild re-fills, announces nothing and
settles; what the mutant costs is the body being thrown away under the arrow
key that caused it, and `id(table)` is the only thing that can see that. One
assertion is worth more than eight waits that depend on the weather.

Six for the second source column is the page's reason for existing, so it is
the right size: every test that reads a row reads it positionally, and a page
that showed one source could not answer "did `$HOME/.ssh` become something
real".

Two for the expanded save is a mutant in `config.py` rather than in this page,
and it is the defect that was found *before* this page could be written:
`_expand_spec_mounts` overwrote `Mount.source`, so the first save from this page
would have baked this machine's home directory into a file whose own shipped
example documents `$HOME/.ssh`. The two failures are the two sides of it, one in
each file: `test_config.py` pins the round trip, and this file pins that a write
from the page preserves a mount the page is not touching.

**Two of these measured zero first and were repaired.** A half-filled mount was
only tested with the *target* missing, which the absolute-path check catches on
its own -- so the empty-field check could be deleted outright and nothing
failed; the test now tries both halves, and an empty source is the half that
matters, because `-v :/data` is not a bind mount at all. And the page reading
the app's remembered environment was only exercised through `env_changed`,
which sets the name directly: nothing opened the page *cold* with an
environment already chosen, which is what happens every time devpods is started
on this page after a previous run.

**A defect this round found, by writing the mutant before the test.** Remove
set `self._row` to the row above the one it took away, so the cursor would land
on a neighbour rather than jumping to the top -- and it never did, because the
rebuild's own `add_row` announced row 0 and the handler wrote that back over it.
The remembered row was being remembered and then thrown away on every rebuild.
`after_build` now restores the cursor, the way the images page already did, and
`test_the_cursor_lands_on_the_mount_that_was_just_made` is the assertion: a
mount added through the window is the last row, and that is where the cursor
is afterwards.

**Two rows changed file rather than going away.** `a relative target is
accepted` and `a half-filled mount is accepted` are refusals `dialogs/mount.py`
holds now (it was `add_mount.py` until it learnt to edit), so they are planted
there -- the same two mechanisms,
asserted on the window where the fields still exist to be corrected.

**Five rows measured zero on this page in one round, over two passes, and each
was a different way of being invisible.**

Three were the detail line: its first paint, the handler's repaint, and the
`expanded:` row. The first two were zero because the fill was not refusing its
own announcements -- `add_row` announced row 0, the handler heard it and
painted the line, so neither the explicit paint nor the handler's own could
ever be the one that answered. Wrapping the fill in `prevent` makes each of
them the only paint of its kind. The third was simply never read, and
`test_the_detail_line_follows_the_cursor_and_expands_the_source` reads both
rows of the line.

The fourth was the `prevent` that repaired the other two: removing it changed
nothing, because `after_build` restores the cursor afterwards and the restore
announces the right row last, so the end state is the same either way. What it
changes is that the handler is entered at all, for a move nobody made -- which
is why the test that sees it counts arrivals rather than reading the page.

The fifth is the one worth copying. `the row-highlight handler rebuilds the
page` fell from 8 to 0, and the mutant was not the reason: the test guarding it
wrote one mount and moved the cursor to row 0, where it already was, so
`move_cursor` changed nothing and posted nothing and the handler under test was
never reached. **A gesture that is a no-op agrees with every mutant.** Two
mounts and a move to the second row is the repair, and it is also why that row
is no longer a timeout count: with the fill refused at the source, a rebuilding
handler re-fills, announces nothing and settles, so what the mutant costs is
the table's identity rather than eight hanging waits.

**Round 3's six** are the edit window, which is the add window. Measured
against **603**.

    mount.py: the window arrives empty when it is editing                 2 failures
    mount.py: the window says Add either way                              1
    mounts.py: Edit acts on the first mount rather than the cursor row    1
    mounts.py: the save replaces the mount instead of merging into it     1
    mounts.py: an edit that changed nothing is written anyway             1
    mounts.py: the row buttons are drawn with no mount to act on          1

One window for two acts is what makes the first row the highest: a window that
arrives empty IS the add window, so both the test that reads the three fields
and the test that repairs a refused mount see it.

`the save replaces the mount instead of merging into it` is the row that is not
about this page's own fields. The window asks three questions; a mount in the
file may carry a `label` somebody wrote by hand, and nothing here asked about
it, so nothing here may take it away. Spelling the save as `was.model_copy`
rather than `mount.model_copy` is the whole of that rule, and one test holds it.

`the window says Add either way` **measured zero first.** The button's id does
not change between the two acts -- it is `#btn-mount-save` for both, because a
test that presses the save button should not have to know which act it is in --
so every assertion in this file went on pressing the right button while it was
labelled wrongly. The repair is one line in the test that already reads the
window's title: the title and the button are the two places a window says what
it will do, and reading one of them is reading half.

**Round 8's fifteen** are the persistent home: a fourth card, and a column on
the list. Measured against **834**.

    mounts.py: the seed button is never disabled                      4 failures
    mounts.py: the home is listed as a mount row                      2
    mounts.py: the seed is offered with the home off                  1
    mounts.py: the seed is offered with no container user             1
    mounts.py: the seed is offered before the image is built          1
    mounts.py: the seed is offered over a home with files in it       1
    mounts.py: the refusal is drawn with the home off too             1
    mounts.py: turning the home on does not make the directory        1
    mounts.py: turning the home off removes the directory             1
    mounts.py: the seed does not make the directory first             1
    mounts.py: the empty home is not warned about                     1
    mounts.py: a missing home and an empty one say the same           1
    mounts.py: the nesting note is not drawn                         1
    env_list.py: the Home column reads the credential answer          1

The refusal has four reasons and they are four rows, one test each, because
this is a button that must be wrong in a way nobody can see: pressing Seed with
the home off would copy an image's home into a directory that is not mounted
anywhere, and the only evidence would be files appearing under the environment
root. `the refusal is drawn with the home off too` is deliberately the
asymmetric one -- the reason is resolved whatever the answer is, so that the
button can be disabled, but it is only *drawn* while the home is on, because a
line explaining why you cannot seed a home you have not asked for is noise on
every environment that will never want one.

**The defect this round, and it is the one worth copying.** `_seed_refusal`
called `self.engine.available()` and `self.engine.unavailable_reason()`; both
are properties, so both raise `TypeError: 'bool' object is not callable`. The
entire file was green. The refusal returns on `persist_home` being off before
it ever reaches podman, and no fixture in this file had ever turned a home on,
so the two lines below that early return had never run. **A guard behind an
early return that nothing ever passes is not covered by a green suite** -- it
is not even reached by it, which is a weaker thing than untested and looks
identical from the outside. The repair is the four refusal tests above, each of
which has to get past the first reason to assert the next.

And one row is a mutant about mutants. `the home is listed as a mount row`
first measured 12, by calling `home_mount` -- which this page does not import,
so the mutant was a `NameError` and twelve tests died of the import rather than
of the change. Rewritten to append the equivalent `Mount` inline, it measures 2.
**A mutant that breaks the import is not a mutant**; it measures the suite's
reaction to a broken file, which every suite has and no test earns.

**Round 8's second pass: two rows, from a question rather than a test.**
Measured against **838**.

    mounts.py: the gate counts entries rather than files              1 failure
    mounts.py: a home of mountpoints is reported as holding items      1
    mounts.py: devpods' own is listed                            1 (308)

Asked whether the credential mounts still mount with a persistent home. They
do, and the mount order is tested in `test_plan.py` -- but the runtime creates
a missing bind *destination* before it mounts it, so a launch leaves `.claude/`
and `.gemini/` in `<env>/home` as empty directories that `--rm` does not
remove. The seed's gate counted them, which made `Seed from the image` refuse
every environment that had ever been launched. **Seed once, or never**, and the
sentence it refused with said the home held two items when it held nothing.

The gate asks `home_files` now and the card still displays `home_entries`, so
the two numbers in this card answer two questions and a fourth state line says
which one it is in. One failure each is the right size: both are one sentence
and one disabled button, and the page has exactly one test that puts a home in
that state. The reason they are worth having at all is that neither is visible
-- the refusal is a correct-looking sentence about a real count, which is the
same shape as the `available()` defect above it.

The rows marked `(308)` were measured in the devpods-agent restriction round
against the six files that import what they mutate (`test_agent`,
`test_agent_service`, `test_ui_agent`, `test_ui_containerfile`,
`test_ui_launch`, `test_ui_mounts`: 308 passing, under xdist).
"""

from __future__ import annotations

from pathlib import Path

import tomllib
from fake_podman import CannedPodman
from textual.widgets import Button, DataTable, Input, Label
from ui_helpers import (
    answer_dialog,
    choose_env,
    dialog_text,
    open_dialog,
    press_button,
    wait_built,
    watch_highlights,
)

from devpods.ui.app import DevpodsApp
from devpods.ui.dialogs.mount import MountDialog
from devpods.ui.views.mounts import MountsView
from devpods.ui.widgets.env_list import EnvironmentList
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)


def an_app(root, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="mounts", **kwargs)
    app.engine = CannedPodman()
    return app


def env_dir(root: Path) -> Path:
    return root / "env-a"


def toml_path(root: Path) -> Path:
    return env_dir(root) / "devpods.toml"


def write_toml(root: Path, body: str) -> None:
    toml_path(root).write_text(body, encoding="utf-8")


def read_toml(root: Path) -> dict:
    return tomllib.loads(toml_path(root).read_text(encoding="utf-8"))


def page_text(view) -> str:
    return "\n".join(str(label.render()) for label in view.query(Label))


def card_titles(view) -> list[str]:
    return [str(card.title) for card in view.query(StatusCard)]


def detail_text(view) -> str:
    """The expanded line under the mounts table, for the highlighted row."""
    return str(view.query_one("#mount-detail", Label).render())


def rows_of(table: DataTable) -> list[list[str]]:
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


# -- what the table says -----------------------------------------------------


async def test_the_written_source_and_the_real_one_are_separate_columns(root, monkeypatch, tmp_path):
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "$HOME/.ssh"\n'
        'target = "/home/$CONTAINER_USERNAME/.ssh"\noptions = "ro"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-mounts", DataTable)
        assert [str(column.label) for column in table.columns.values()] == [
            "Source (as written)",
            "On this machine",
            "Target",
            "Options",
            "State",
        ]
        row = rows_of(table)[0]
        assert row[0] == "$HOME/.ssh"
        # The cell is truncated to the column -- a tmp_path home is longer than
        # the width -- so the untruncated answer is read off the model and the
        # cell is only asserted to be that answer rather than the written form.
        assert row[1].startswith(str(home)[:20])
        assert row[1] != row[0]
        assert row[2] == "/home/dev/.ssh"
        assert row[3] == "ro"
        assert row[4] == "ok"
        mount = view._selected_env().spec.mounts[0]
        assert mount.source == "$HOME/.ssh"
        assert mount.host_path == str(home / ".ssh")
        assert mount.container_path == "/home/dev/.ssh"


async def test_a_source_devpods_will_not_expand_is_marked_left_out(root):
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "$WORKTREE/src"\n'
        'target = "/src"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        row = rows_of(view.query_one("#table-mounts", DataTable))[0]
        assert row[0] == "$WORKTREE/src"
        assert row[4] == "left out"
        text = page_text(view)
        assert "1 mount(s) left out of every launch" in text
        # And the reason, which is the thing nothing else in the program says.
        # Per mount, on the detail line, rather than as a paragraph under the
        # table: the warning counts them and the detail says which expansion
        # devpods refused, which is the half that differs between two mounts.
        assert "only ~, $HOME and $CONTAINER_USERNAME" in detail_text(view)


async def test_no_mounts_says_so_and_the_window_says_what_expands(root):
    """The list says it is empty; the window says what a source may hold.

    Both halves used to be on the page, in one hint under an empty table. The
    expansions are the window's business -- they are a rule about what you may
    type, and the window is where typing happens -- and a page that explains
    the rules of a form nobody has opened is the page getting longer for
    nothing.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not view.query("#table-mounts")
        assert "No extra mounts" in page_text(view)

        dialog = await open_dialog(app, pilot, "#btn-mount-open")
        text = dialog_text(dialog)
        assert "$HOME" in text
        assert "$CONTAINER_USERNAME" in text


async def test_the_workspace_mount_is_named_even_though_it_is_not_a_row(root):
    # A list of mounts that silently omits the obvious one reads as a list with
    # something missing.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "/workspace is mounted by every launch" in page_text(view)


async def test_the_table_names_the_file_the_mounts_live_in(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "env-a/devpods.toml" in page_text(view)


async def test_the_detail_line_follows_the_cursor_and_expands_the_source(
    root, monkeypatch, tmp_path
):
    # The detail line is the only place a mount can be read untruncated, so it
    # has to be the cursor's mount and it has to say both forms. Three mutants
    # measured zero before this test: dropping the first paint, dropping the
    # handler's repaint, and dropping the `expanded:` line altogether. The
    # first two because the fill's own row-0 announcement was reaching the
    # handler and painting the line as a side effect -- the fill is refused at
    # the source now, so each paint is the only one that answers -- and the
    # third because no test read the line's second row.
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(
        root,
        'container_user = "dev"\n'
        '\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n'
        '\n[[mounts]]\nsource = "$HOME/.ssh"\ntarget = "/two"\noptions = "ro"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        # Row 0 on the first draw, without anybody having moved anything.
        assert detail_text(view).splitlines() == ["written:  /srv/one:/one:z"]
        table = view.query_one("#table-mounts", DataTable)
        table.move_cursor(row=1)
        await pilot.pause()
        lines = detail_text(view).splitlines()
        # `$HOME` as typed, then what this machine made of it, then the
        # reading the `ro` option is.
        assert lines[0] == "written:  $HOME/.ssh:/two:ro"
        assert lines[1] == f"expanded: {home / '.ssh'}:/two:ro"
        assert lines[2] == "read-only inside the container"


# -- adding, which is a window now -------------------------------------------


async def fill_mount(app, pilot, source: str, target: str, options: str | None = None):
    """Open the add-a-mount window and type into it."""
    return await fill_window(app, pilot, "#btn-mount-open", source, target, options)


async def fill_window(app, pilot, button, source, target, options=None):
    """Open one of the two doors onto the mount window and type into it.

    Both acts are the same window and the same three fields, which is why the
    edit tests below press a different button and nothing else changes.
    """
    dialog = await open_dialog(app, pilot, button)
    dialog.query_one("#input-mount-source", Input).value = source
    dialog.query_one("#input-mount-target", Input).value = target
    if options is not None:
        dialog.query_one("#input-mount-options", Input).value = options
    await pilot.pause()
    return dialog


async def test_adding_a_mount_writes_the_form_that_was_typed(root, monkeypatch, tmp_path):
    # Not the expanded form. A toml holding /home/<whoever> is a file that means
    # the wrong thing on the next machine.
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'container_user = "dev"\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "$HOME/.ssh", "/home/dev/.ssh", "ro")
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    mounts = read_toml(root)["mounts"]
    assert mounts == [{"source": "$HOME/.ssh", "target": "/home/dev/.ssh", "options": "ro"}]
    assert str(home) not in toml_path(root).read_text(encoding="utf-8")


async def test_the_added_mount_appears_on_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/data", "/data")
        await answer_dialog(app, pilot, "#btn-mount-save")
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-mounts", DataTable))
        assert rows[0][0] == "/srv/data"
        # Nothing was expanded, so the second column is a dash rather than the
        # same path printed twice.
        assert rows[0][1] == "—"
        assert rows[0][2] == "/data"
        # The options field was not touched, so this is the window's default,
        # and it is `z` rather than empty on purpose: a bind mount into a
        # container on an SELinux machine needs a relabel, and `z` is the
        # shared one, so two environments can mount the same directory. (The
        # mutant that empties the field measured zero until this line, because
        # every other test here types its own options.)
        assert rows[0][3] == "z"


async def test_the_cursor_lands_on_the_mount_that_was_just_made(root):
    # The row somebody just added is the row they want to look at, and before
    # the fill restored the cursor the list came back on row 0 every time --
    # which also made `_row` the wrong answer for Remove.
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/two", "/two")
        await answer_dialog(app, pilot, "#btn-mount-save")
        view = await wait_built(app, pilot)
        assert view._row == 1
        assert view.query_one("#table-mounts", DataTable).cursor_row == 1
        assert "/srv/two" in detail_text(view)


async def test_a_relative_target_is_refused_before_podman_sees_it(root):
    # podman would take `data` as a NAMED VOLUME and mount something else
    # entirely, which is a mount that works and is wrong.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await fill_mount(app, pilot, "/srv/data", "data")
        await answer_dialog(app, pilot, "#btn-mount-save")
        # The window stays up with the reason in it, because the field that is
        # wrong is in the window.
        assert dialog is app.screen
        assert "named volume" in dialog_text(dialog)
    assert not toml_path(root).exists()


async def test_a_half_filled_mount_is_refused(root):
    # Both halves, because they fail differently: a missing TARGET is also
    # caught by the absolute-path check, so a source-only case alone would pass
    # against a window that had stopped checking for an empty field at all. A
    # mount with an empty source is the one podman turns into something else
    # entirely.
    for source, target in (("/srv/data", ""), ("", "/data")):
        app = an_app(root)
        async with app.run_test(size=SIZE) as pilot:
            await wait_built(app, pilot)
            dialog = await fill_mount(app, pilot, source, target)
            await answer_dialog(app, pilot, "#btn-mount-save")
            assert dialog is app.screen, f"closed on {source!r}:{target!r}"
        assert not toml_path(root).exists(), f"wrote a mount for {source!r}:{target!r}"


async def test_cancelling_the_window_writes_nothing(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/data", "/data")
        await answer_dialog(app, pilot, "#btn-mount-cancel")
        await wait_built(app, pilot)
    assert not toml_path(root).exists()


async def test_escape_is_cancel_on_the_add_window(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/data", "/data")
        await pilot.press("escape")
        await wait_built(app, pilot)
        # The screen, not only the file: a window that ignored escape would
        # also write nothing. Measured -- see the answers window's version.
        assert not isinstance(app.screen, MountDialog)
    assert not toml_path(root).exists()


async def test_adding_keeps_the_mounts_that_were_already_there(root):
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/two", "/two")
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    assert [m["source"] for m in read_toml(root)["mounts"]] == ["/srv/one", "/srv/two"]


# -- editing, which is the same window ---------------------------------------


TWO_MOUNTS = (
    'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\n'
    'options = "z"\n\n[[mounts]]\nsource = "/srv/two"\ntarget = "/two"\noptions = "ro"\n'
)


async def open_edit(app, pilot):
    return await open_dialog(app, pilot, "#btn-mount-edit")


async def test_the_edit_window_arrives_filled_with_the_highlighted_mount(root):
    """The point of an edit: the three answers are already there.

    A window that opened empty would be the add window under another name, and
    correcting one character would mean typing all three fields again -- which
    is what removing and re-adding already was.
    """
    write_toml(root, TWO_MOUNTS)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_edit(app, pilot)
        assert dialog.query_one("#input-mount-source", Input).value == "/srv/one"
        assert dialog.query_one("#input-mount-target", Input).value == "/one"
        assert dialog.query_one("#input-mount-options", Input).value == "z"
        # And it says which act it is, in both places that name an act: two
        # windows that look alike and do different things is the whole of what
        # one window has to avoid, and the button is the half under the cursor.
        assert "Edit the mount in env-a" in dialog_text(dialog)
        assert str(dialog.query_one("#btn-mount-save", Button).label) == "Save"


async def test_saving_an_edit_writes_the_three_answers_in_place(root):
    write_toml(root, TWO_MOUNTS)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_window(app, pilot, "#btn-mount-edit", "/srv/one", "/elsewhere", "ro")
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    mounts = read_toml(root)["mounts"]
    # In place: the edited mount is still first, and the other is untouched.
    assert mounts == [
        {"source": "/srv/one", "target": "/elsewhere", "options": "ro"},
        {"source": "/srv/two", "target": "/two", "options": "ro"},
    ]


async def test_the_edit_acts_on_the_row_under_the_cursor(root):
    # The same rule Remove follows, and the same defect if it does not: the
    # second row's window opening on the first row's answers would overwrite a
    # mount nobody was looking at.
    write_toml(root, TWO_MOUNTS)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view.query_one("#table-mounts", DataTable).focus()
        await pilot.press("down")
        await pilot.pause()
        dialog = await open_edit(app, pilot)
        assert dialog.query_one("#input-mount-source", Input).value == "/srv/two"
        dialog.query_one("#input-mount-target", Input).value = "/second"
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    assert [m["target"] for m in read_toml(root)["mounts"]] == ["/one", "/second"]


async def test_editing_keeps_the_label_the_window_never_asked_about(root):
    """A hand-written label survives an edit of the three answers.

    `spec_to_document` writes a label back, and the Mounts page deliberately
    does not show one as a column -- so an edit that built a fresh `Mount` from
    the fields would delete a name the page cannot even display, which is the
    worst shape a data loss can take.
    """
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\n'
        'options = "z"\nlabel = "the one I named"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_window(app, pilot, "#btn-mount-edit", "/srv/one", "/one-again", "z")
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    assert read_toml(root)["mounts"] == [
        {
            "source": "/srv/one",
            "target": "/one-again",
            "options": "z",
            "label": "the one I named",
        }
    ]


async def test_editing_a_mount_devpods_refused_repairs_it(root, monkeypatch, tmp_path):
    """The case the page exists for, now answerable on the page.

    A source devpods will not expand is kept, shown and left out of every
    launch -- and until there was an edit, the only way to correct one was to
    remove it and type all three answers again. The refusal is recomputed from
    the file on the way back in, so it is cleared by being fixed rather than by
    anything here saying so.
    """
    home = tmp_path / "home"
    (home / "src").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "$WORKTREE/src"\n'
        'target = "/src"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert rows_of(view.query_one("#table-mounts", DataTable))[0][4] == "left out"
        await fill_window(app, pilot, "#btn-mount-edit", "$HOME/src", "/src", "z")
        await answer_dialog(app, pilot, "#btn-mount-save")
        view = await wait_built(app, pilot)
        row = rows_of(view.query_one("#table-mounts", DataTable))[0]
        assert row[4] == "ok"
        assert row[1] != row[0]
    assert read_toml(root)["mounts"] == [
        {"source": "$HOME/src", "target": "/src", "options": "z"}
    ]


async def test_cancelling_an_edit_writes_nothing(root):
    write_toml(root, TWO_MOUNTS)
    before = toml_path(root).read_text(encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_window(app, pilot, "#btn-mount-edit", "/srv/gone", "/gone", "ro")
        await answer_dialog(app, pilot, "#btn-mount-cancel")
        await wait_built(app, pilot)
    assert toml_path(root).read_text(encoding="utf-8") == before


async def test_an_edit_that_changed_nothing_writes_nothing(root):
    # Saving the window without touching a field is a cancel in all but name,
    # and writing the toml for it is a changed file and a notification about a
    # change nobody made. Asserted as the bytes, because `write_spec` is a
    # round trip and the file would come back identical either way.
    write_toml(root, TWO_MOUNTS)
    before = toml_path(root).read_text(encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await open_edit(app, pilot)
        await answer_dialog(app, pilot, "#btn-mount-save")
        await wait_built(app, pilot)
    # The file devpods writes is normalised, so a page that wrote here would
    # leave the two blank lines of the fixture behind.
    assert toml_path(root).read_text(encoding="utf-8") == before


async def test_neither_row_button_is_offered_with_no_mounts(root):
    # Both act on a highlighted row, and there is no row to highlight.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not view.query("#btn-mount-edit")
        assert not view.query("#btn-mount-remove")
        assert view.query("#btn-mount-open")


# -- removing ----------------------------------------------------------------


async def test_removing_asks_first_and_says_what_is_not_touched(root):
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-mount-remove")
        await pilot.pause()
        dialog_text = "\n".join(str(label.render()) for label in app.screen.query(Label))
        # The thing, named -- and the reassurance that matters for a tool whose
        # subject is directories on your machine.
        assert "/srv/one:/one:z" in dialog_text
        assert "is not touched" in dialog_text
        assert "mounts" in read_toml(root)
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
    assert "mounts" not in read_toml(root)


async def test_cancelling_the_remove_keeps_the_mount(root):
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-mount-remove")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        await wait_built(app, pilot)
    assert [m["source"] for m in read_toml(root)["mounts"]] == ["/srv/one"]


async def test_removing_acts_on_the_highlighted_row(root):
    write_toml(
        root,
        'container_user = "dev"\n'
        '\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n'
        '\n[[mounts]]\nsource = "/srv/two"\ntarget = "/two"\noptions = "z"\n'
        '\n[[mounts]]\nsource = "/srv/three"\ntarget = "/three"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-mounts", DataTable)
        table.move_cursor(row=1)
        await pilot.pause()
        await press_button(app, pilot, "#btn-mount-remove")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
    assert [m["source"] for m in read_toml(root)["mounts"]] == ["/srv/one", "/srv/three"]


async def test_highlighting_a_row_does_not_rebuild_the_page(root):
    # Asserted as table *identity*, because a rebuilt page draws a table that
    # looks exactly the same. It used to be asserted as "a rebuild here would
    # rebuild forever", and that stopped being true when the fill was wrapped
    # in `prevent`: a rebuild now re-fills, announces nothing and settles. What
    # it costs is the body being thrown away and mounted again under the arrow
    # key that caused it, which only identity can see.
    #
    # Two mounts and a move to the SECOND row, because this test measured zero
    # with one mount and a move to row 0: the cursor was already there, so
    # `move_cursor` changed nothing, posted nothing, and the handler the test
    # is about was never entered. A no-op gesture agrees with every mutant.
    write_toml(
        root,
        'container_user = "dev"\n'
        '\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n'
        '\n[[mounts]]\nsource = "/srv/two"\ntarget = "/two"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-mounts", DataTable)
        before = id(table)
        table.move_cursor(row=1)
        await pilot.pause()
        await pilot.pause()
        assert view._row == 1
        assert id(view.query_one("#table-mounts", DataTable)) == before
        assert view.query_one("#table-mounts", DataTable).row_count == 2


async def test_the_pages_own_fill_never_reaches_the_highlight_handler(root, monkeypatch):
    """What the `prevent` around the mounts fill buys, stated as an arrival.

    It does not change where the cursor ends up -- `after_build` restores that
    -- which is why the mutant that removes it measured **zero** against every
    assertion about the end state. What it changes is whether the handler is
    entered for a move nobody made: filling the table announces a highlight for
    row 0, and that announcement is the table's own doing. Counting arrivals is
    the only assertion that can tell the wrapper from its absence, and it is
    also what makes the explicit `_refresh_detail()` after the fill the *only*
    paint, which is what the two rows above it measure.
    """
    write_toml(
        root,
        'container_user = "dev"\n'
        '\n[[mounts]]\nsource = "/srv/one"\ntarget = "/one"\noptions = "z"\n'
        '\n[[mounts]]\nsource = "/srv/two"\ntarget = "/two"\noptions = "z"\n',
    )
    heard = watch_highlights(monkeypatch, MountsView)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert heard == []
        # And the refusal is scoped to the fill: the person still gets through.
        view.query_one("#table-mounts", DataTable).move_cursor(row=1)
        await pilot.pause()
    assert heard == ["table-mounts"]


# -- the credential mounts ---------------------------------------------------


async def test_the_credential_mounts_are_shown_as_what_they_resolve_to(root, monkeypatch, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'container_user = "dev"\nauto_mount_credentials = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert f"{home / '.claude'}:/home/dev/.claude:z" in text
        # .gemini does not exist on this machine, so it is not offered as a
        # mount: podman would create it and the CLI would read "signed out".
        assert ".gemini:/home/dev" not in text


async def test_no_container_user_says_there_is_nowhere_to_mount_them(root, monkeypatch, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'auto_mount_credentials = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "No container user set" in page_text(view)
        assert "Containerfile page" in page_text(view)


async def test_nothing_to_mount_is_said_rather_than_shown_as_an_empty_list(root, monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'container_user = "dev"\nauto_mount_credentials = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "None of those directories exist" in page_text(view)


async def test_a_write_from_this_page_keeps_every_other_mount_as_written(root, monkeypatch, tmp_path):
    # The page saves the WHOLE spec on every change, so a mount it is not
    # touching goes back through the writer -- and that mount came from the
    # reader, which resolved `$HOME`. Toggling the credentials must not rewrite
    # somebody's `$HOME/.ssh` into this machine's home directory. The mounts
    # the other tests write are absolute, which cannot tell the two apart.
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(
        root,
        'container_user = "dev"\nauto_mount_credentials = true\n'
        '\n[[mounts]]\nsource = "$HOME/.ssh"\ntarget = "/home/$CONTAINER_USERNAME/.ssh"\n'
        'options = "z"\nlabel = "ssh keys"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-credentials-toggle")
        await wait_built(app, pilot)
    written = toml_path(root).read_text(encoding="utf-8")
    assert str(home) not in written
    assert read_toml(root)["mounts"] == [
        {
            "source": "$HOME/.ssh",
            "target": "/home/$CONTAINER_USERNAME/.ssh",
            "options": "z",
            "label": "ssh keys",
        }
    ]


async def test_the_credential_toggle_writes_the_answer(root):
    write_toml(root, 'container_user = "dev"\nauto_mount_credentials = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "auto_mount_credentials: on" in page_text(view)
        await press_button(app, pilot, "#btn-credentials-toggle")
        view = await wait_built(app, pilot)
        assert "auto_mount_credentials: off" in page_text(view)
    assert read_toml(root)["auto_mount_credentials"] is False


async def test_the_aliases_toggle_writes_the_answer(root):
    write_toml(root, 'container_user = "dev"\naliases = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "aliases: on" in page_text(view)
        await press_button(app, pilot, "#btn-aliases-toggle")
        view = await wait_built(app, pilot)
        assert "aliases: off" in page_text(view)
    assert read_toml(root)["aliases"] is False


async def test_the_credential_mounts_and_aliases_card_shows_accounts(root, monkeypatch, tmp_path):
    home = tmp_path / "home"
    acc = home / ".claude" / "gm"
    acc.mkdir(parents=True)
    (acc / ".claude.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'container_user = "dev"\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Credential mounts & aliases" in card_titles(view)
        text = page_text(view)
        assert "Host Claude accounts in ~/.claude: gm" in text
        assert "claude-gm()" in text


async def test_add_account_dialog_scaffolds_host_profile(root, monkeypatch, tmp_path):
    from textual.widgets import Input

    from devpods.ui.dialogs.add_account import AddAccountDialog
    from tests.ui_helpers import answer_dialog, open_dialog

    home = tmp_path / "home"
    home.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(root, 'container_user = "dev"\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        dialog = await open_dialog(app, pilot, "#btn-account-add")
        assert isinstance(dialog, AddAccountDialog)
        dialog.query_one("#input-account-name", Input).value = "test-acc"
        await answer_dialog(app, pilot, "#btn-dialog-create")
        view = await wait_built(app, pilot)
        assert "Host Claude accounts in ~/.claude: test-acc" in page_text(view)
    assert (home / ".claude" / "test-acc" / ".config" / "claude-code").is_dir()
    assert (home / ".claude" / "test-acc" / ".claude.json").is_file()


# -- the environment this page is on -----------------------------------------


async def test_moving_the_cursor_tells_the_app_and_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        view = await choose_env(app, pilot, view, "ENV-B")
        assert app.selected_env == "ENV-B"
        assert view._env_name == "ENV-B"


async def test_the_page_opens_on_the_environment_the_app_remembers(root):
    # The app's answer is read when the page is FIRST built, not only when it
    # is told of a change: opening devpods straight onto this page, with an
    # environment remembered from the last run, has to land on that one -- and
    # the list has to open with the cursor ON it, since the cursor is the
    # selection rather than a second marker that could disagree with it.
    app = an_app(root)
    app.selected_env = "ENV-B"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert view._env_name == "ENV-B"
        table = view.query_one("#table-environments", EnvironmentList)
        assert str(table.get_row_at(table.cursor_row)[0]) == "ENV-B"


async def test_the_list_says_the_counts_and_the_two_answers_for_every_environment(root):
    # Four cells beside the name, and the two words among them are the two
    # answers this page writes: credentials and the home. A count is a fact
    # about the file; a word is an answer somebody gave.
    write_toml(
        root,
        "auto_mount_credentials = false\npersist_home = true\n\n[[mounts]]\n"
        'source = "/srv/one"\ntarget = "/one"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", EnvironmentList)
        rows = {
            str(table.get_row_at(index)[0]): [str(c) for c in table.get_row_at(index)]
            for index in range(table.row_count)
        }
        assert rows["env-a"][1:] == ["1", "off", "kept", "devpods.toml"]
        assert rows["ENV-B"][1:] == ["0", "on", "—", "defaults"]


async def test_the_page_follows_the_environment_the_other_pages_chose(root):
    write_toml(
        root,
        'container_user = "dev"\n\n[[mounts]]\nsource = "/srv/only-in-a"\ntarget = "/a"\noptions = "z"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert rows_of(view.query_one("#table-mounts", DataTable))[0][0] == "/srv/only-in-a"
        app.select_env("ENV-B")
        view = await wait_built(app, pilot)
        assert view._env_name == "ENV-B"
        assert not view.query("#table-mounts")


async def test_an_empty_root_says_so_rather_than_drawing_nothing(root, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    app = an_app(empty)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "No environments" in card_titles(view)


# -- the persistent home -----------------------------------------------------


def home_of(root: Path) -> Path:
    return env_dir(root) / "home"


def seed_button(view) -> Button:
    return view.query_one("#btn-home-seed", Button)


async def test_the_home_card_is_the_last_card_and_says_the_launch_is_rm(root):
    # Said while the home is OFF, because this is the page that explains what a
    # launch mounts: every container is `--rm`, which is where the state goes.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert card_titles(view)[-1] == "Persistent home"
        text = page_text(view)
        assert "persist_home: off" in text
        assert "--rm" in text


async def test_an_empty_home_says_the_container_has_no_bashrc(root):
    # The state the reader must not be left in silently: the mount is on, so
    # the launch replaces the image's home with an empty directory.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    home_of(root).mkdir()
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert ".bashrc until it is seeded" in page_text(view)


async def test_a_home_that_is_not_there_yet_says_the_launch_would_make_it(root):
    # A different sentence from "empty", because it is a different state: the
    # directory does not exist and podman, not devpods, would create it.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "is not there yet" in page_text(view)


async def test_a_seeded_home_is_counted_with_its_dotfiles(root):
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    home_of(root).mkdir()
    (home_of(root) / ".bashrc").write_text("# mine\n", encoding="utf-8")
    (home_of(root) / ".profile").write_text("", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "home/ holds 2 item(s)" in page_text(view)


async def test_the_card_says_the_sign_in_still_mounts_inside_the_home(root, monkeypatch, tmp_path):
    # The one thing a reader cannot work out from the mount: ~/.claude lands at
    # /home/dev/.claude, which is INSIDE the home that was just mounted over
    # /home/dev, and the host's copy is the one that wins.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    write_toml(
        root, 'container_user = "dev"\nauto_mount_credentials = true\npersist_home = true\n'
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "does not hide them" in page_text(view)


async def test_the_home_is_not_a_row_in_the_mounts_table(root):
    # Derived from one answer, like the credential mounts, so it is not an
    # editable row: a row for something recomputed on the next launch invites
    # editing something that does not persist.
    write_toml(
        root,
        'container_user = "dev"\npersist_home = true\n\n[[mounts]]\n'
        'source = "/srv/one"\ntarget = "/one"\n',
    )
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = rows_of(view.query_one("#table-mounts", DataTable))
        assert [row[0] for row in rows] == ["/srv/one"]


async def test_turning_the_home_on_writes_the_key_and_makes_the_directory(root):
    # The directory is made here rather than at the next launch, because podman
    # would make it as the launch -- a failure in a terminal where the TUI used
    # to be, instead of a sentence on this card.
    write_toml(root, 'container_user = "dev"\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-home-toggle")
        assert read_toml(root)["persist_home"] is True
        assert home_of(root).is_dir()
        assert "persist_home: on" in page_text(view)


async def test_turning_the_home_off_leaves_the_directory_alone(root):
    # Remove, never delete -- and here not even remove: the files are the
    # person's, and the next launch simply stops mounting them.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    home_of(root).mkdir()
    (home_of(root) / ".bashrc").write_text("# mine\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-home-toggle")
        assert read_toml(root)["persist_home"] is False
        assert (home_of(root) / ".bashrc").read_text(encoding="utf-8") == "# mine\n"


async def test_the_seed_is_refused_while_the_home_is_off(root):
    # Refused, and the reason NOT drawn: with the home off the reason is the
    # toggle beside it, and a warning saying "turn it on" above a button
    # labelled "Turn on" tells nobody anything.
    write_toml(root, 'container_user = "dev"\n')
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert seed_button(view).disabled
        assert "Turn the home on first" not in page_text(view)


async def test_the_seed_is_refused_with_no_container_user_and_says_where_to_set_one(root):
    write_toml(root, "persist_home = true\n")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert seed_button(view).disabled
        assert "No container user set" in page_text(view)


async def test_the_seed_is_refused_until_the_image_is_built_and_names_it(root):
    # The copy comes out of the environment's own image, so there is nothing to
    # copy until it has been built -- and the reason says which image and where
    # to build it.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    app = an_app(root)
    app.engine = CannedPodman(images_built=())
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert seed_button(view).disabled
        assert "devpod-env-a:latest is not built yet" in page_text(view)


async def test_the_seed_is_refused_over_a_home_that_already_holds_something(root):
    # The emptiness gate IS the safety here: it is what makes the act need no
    # confirmation, because there is nothing it can write over.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    home_of(root).mkdir()
    (home_of(root) / ".bashrc").write_text("# mine\n", encoding="utf-8")
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert seed_button(view).disabled
        assert "never writes over them" in page_text(view)


async def test_a_launchs_leftover_mountpoints_do_not_refuse_the_seed(root):
    """The defect this would have shipped: seed once, or never.

    The runtime makes a missing bind destination before it mounts it, and
    `/home/dev/.claude` is inside the home, so one launch leaves empty
    directories here that `--rm` does not take away. A gate that counted them
    would refuse the seed on every environment that had ever been launched --
    which is every environment anybody would want to seed. The card still says
    what is in the directory, because it is what `ls -a` would say.
    """
    write_toml(
        root, 'container_user = "dev"\nauto_mount_credentials = true\npersist_home = true\n'
    )
    home_of(root).mkdir()
    (home_of(root) / ".claude").mkdir()
    (home_of(root) / ".gemini").mkdir()
    app = an_app(root)
    app.engine = CannedPodman()
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not seed_button(view).disabled
        text = page_text(view)
        assert "home/ holds 2 empty mountpoint(s) and no files" in text
        assert "never writes over" not in text


async def test_the_seed_runs_the_command_the_plan_built(root):
    from devpods.core.plan import seed_home_argv

    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    home_of(root).mkdir()
    app = an_app(root)
    engine = CannedPodman()
    app.engine = engine
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not seed_button(view).disabled
        await press_button(app, pilot, "#btn-home-seed")
        # The argv, not a method call: the one place it is spelled is
        # `core/plan.py`, and a page that built its own would be the second.
        assert engine.seeds == [
            seed_home_argv("devpod-env-a:latest", env_dir(root), "dev")
        ]


async def test_seeding_makes_the_directory_when_it_is_the_first_to_ask(root):
    # The seed and the toggle are both callers of `create_home`, and either may
    # be first: a toml with the key already in it has never been toggled here.
    write_toml(root, 'container_user = "dev"\npersist_home = true\n')
    app = an_app(root)
    engine = CannedPodman()
    app.engine = engine
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await press_button(app, pilot, "#btn-home-seed")
        assert home_of(root).is_dir()
        assert engine.seeds


async def test_the_reserved_environment_is_not_on_the_mounts_page(root_with_agent):
    """A session's mounts are `plan.session_mounts`; nothing here would reach it."""
    app = an_app(root_with_agent)
    app.selected_env = "devpods-agent"
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-environments", DataTable)
        names = [str(table.get_row_at(i)[0]) for i in range(table.row_count)]
        assert not any("devpods-agent" in name for name in names)
        assert view._selected_env().name != "devpods-agent"
