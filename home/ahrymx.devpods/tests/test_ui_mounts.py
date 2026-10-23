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

**Three sections, and adding is a window.** The list of environments, the
mounts of the one under the cursor, and the credential mounts it derives. The
adding form used to be a fourth card -- three empty fields taking up a third of
the page whether or not anybody was adding anything, between two cards about
what already exists -- and is now `dialogs/add_mount.py`, which also holds both
of its own refusals: a mount with one end, and a target podman would read as a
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
accepted` and `a half-filled mount is accepted` are refusals `dialogs/
add_mount.py` holds now, so they are planted there -- the same two mechanisms,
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
"""

from __future__ import annotations

from pathlib import Path

import tomllib
from fake_podman import CannedPodman
from textual.widgets import DataTable, Input, Label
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
from devpods.ui.dialogs.add_mount import AddMountDialog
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
        assert "1 mount(s) will be left out" in text
        # And the reason, which is the thing nothing else in the program says.
        assert "podman create a directory with that literal name" in text


async def test_no_mounts_says_which_two_variables_are_expanded(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert not view.query("#table-mounts")
        text = page_text(view)
        assert "No extra mounts" in text
        assert "$HOME" in text
        assert "$CONTAINER_USERNAME" in text


async def test_the_workspace_mount_is_named_even_though_it_is_not_a_row(root):
    # A list of mounts that silently omits the obvious one reads as a list with
    # something missing.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "/workspace by every launch" in page_text(view)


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
    dialog = await open_dialog(app, pilot, "#btn-mount-open")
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
        await answer_dialog(app, pilot, "#btn-mount-add")
        await wait_built(app, pilot)
    mounts = read_toml(root)["mounts"]
    assert mounts == [{"source": "$HOME/.ssh", "target": "/home/dev/.ssh", "options": "ro"}]
    assert str(home) not in toml_path(root).read_text(encoding="utf-8")


async def test_the_added_mount_appears_on_the_page(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        await wait_built(app, pilot)
        await fill_mount(app, pilot, "/srv/data", "/data")
        await answer_dialog(app, pilot, "#btn-mount-add")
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
        await answer_dialog(app, pilot, "#btn-mount-add")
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
        await answer_dialog(app, pilot, "#btn-mount-add")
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
            await answer_dialog(app, pilot, "#btn-mount-add")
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
        assert not isinstance(app.screen, AddMountDialog)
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
        await answer_dialog(app, pilot, "#btn-mount-add")
        await wait_built(app, pilot)
    assert [m["source"] for m in read_toml(root)["mounts"]] == ["/srv/one", "/srv/two"]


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


async def test_the_list_says_the_two_counts_for_every_environment(root):
    write_toml(
        root,
        "auto_mount_credentials = false\n\n[[mounts]]\n"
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
        assert rows["env-a"][1:] == ["1", "off", "devpods.toml"]
        assert rows["ENV-B"][1:] == ["0", "on", "defaults"]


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
