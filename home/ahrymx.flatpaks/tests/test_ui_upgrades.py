"""Upgrades: the table, the details read on a choice, and the update argv.

Mutants planted one at a time, the whole suite run under xdist (175 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    app_list.py: system apps under User                                1
    appstream.py: notes run past the installed version                 1
    context.py: rw written with its suffix                             1
    effective.py: diff reports nothing removed                         5
    fitted_table.py: no refit on resize                                1
    flatpak.py: update drops --noninteractive                          2
    flatpak.py: updates ask the user installation only                 6
    permissions.py: home is not broad                                  4
    upgrades.py: Details re-read a checked diff                        1
    upgrades.py: EOL not shown                                         1
    upgrades.py: Name ignores the width                                1
    upgrades.py: Version is as wide as its title                       1
    upgrades.py: a Details diff leaves the column empty                1
    upgrades.py: a broad addition is not flagged                       4
    upgrades.py: a failed read reads as a count                        1
    upgrades.py: a runtime loses its dim suffix                        1
    upgrades.py: a zero count is shown                                 1
    upgrades.py: an answer from an old reading is kept                 1
    upgrades.py: details re-read every choice                          1
    upgrades.py: entering keeps the diffs                              1
    upgrades.py: entering keeps the reading number                     1
    upgrades.py: no change says nothing                                1
    upgrades.py: no permission diff for apps                           6
    upgrades.py: the button is not wired                               2
    upgrades.py: the button re-enables after a full check              1
    upgrades.py: the check asks runtimes                               3
    upgrades.py: the check re-reads checked rows                       2
    upgrades.py: the installation is always named                      1
    upgrades.py: the installation is never named                       1
    upgrades.py: update all (system) asks user                         1
    upgrades.py: update selected sends no ref                          1
"""

from __future__ import annotations

from fake_flatpak import FIXTURES, UPDATES_SYSTEM, UPDATES_USER
from textual.widgets import Button, DataTable, Label
from ui_helpers import press_button, wait_built


def _rows(view) -> list[list[str]]:
    table = view.query_one("#table-updates", DataTable)
    return [[str(c) for c in table.get_row_at(i)] for i in range(table.row_count)]


def _details(view) -> list[str]:
    return [str(w.render()) for w in view.query("#update-details Label")]


async def _choose(view, pilot, row):
    table = view.query_one("#table-updates", DataTable)
    table.move_cursor(row=row)
    table.action_select_cursor()
    await pilot.pause()


async def test_the_table_lists_both_installations(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        assert _rows(view) == [
            ["Firefox · user", "120.0 → 121.0", "98.1 MB", ""],
            ["Freedesktop Platform runtime · system", "23.08.12", "35.2 MB", ""],
        ]
        assert view.query_one("#btn-update-user", Button)
        assert view.query_one("#btn-update-system", Button)


async def test_details_wait_for_a_choice(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        assert _details(view) == ["Press Enter on an update to read its details from the remote."]
        assert not [c for c in app.flatpak.calls if c[1] == "remote-info"]


async def test_an_app_update_shows_the_permission_diff_and_release_notes(make_app, isolated_flatpak_dirs):
    active = isolated_flatpak_dirs["user"] / "appstream" / "flathub" / "x86_64" / "active"
    active.mkdir(parents=True)
    (active / "appstream.xml").write_bytes((FIXTURES / "appstream.xml").read_bytes())
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _choose(view, pilot, 0)
        lines = _details(view)
        assert lines[1].startswith("Version 120.0 → 121.0 · download 98.1 MB")
        assert "+ All user files (read/write) (filesystems=home)  ⚠ broad" in lines
        assert "- Smart cards (sockets=pcsc)" in lines
        assert [line for line in lines if line.startswith("Release ")] == [
            "Release 121.0 · 2023-12-19",
            "Release 120.0.1 · 2023-12-06",
        ]


async def test_a_runtime_shows_its_end_of_life_and_no_diff(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _choose(view, pilot, 1)
        eol = str(view.query_one("#update-eol", Label).render())
        assert eol.startswith("End of life: org.freedesktop.Platform 23.08 is no longer")
        assert str(view.query_one("#update-diff-none", Label).render()) == (
            "A runtime carries no permissions of its own."
        )


async def test_details_are_read_once_per_row(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _choose(view, pilot, 1)
        await _choose(view, pilot, 0)
        await _choose(view, pilot, 1)
        infos = [c for c in app.flatpak.calls if c[1] == "remote-info" and "--show-metadata" not in c]
        assert len(infos) == 2


async def test_update_selected_names_the_installation_and_ref(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        view.query_one("#table-updates", DataTable).move_cursor(row=1)
        await pilot.pause()
        await press_button(app, pilot, "#btn-update-one")
        assert app.flatpak.streamed == [[
            "flatpak", "update", "--system", "-y", "--noninteractive",
            "runtime/org.freedesktop.Platform/x86_64/23.08",
        ]]


async def test_update_all_is_one_command_per_installation(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        await wait_built(app, pilot, "upgrades")
        await press_button(app, pilot, "#btn-update-user")
        await wait_built(app, pilot, "upgrades")
        for _ in range(10):
            await pilot.pause()
        await press_button(app, pilot, "#btn-update-system")
        assert app.flatpak.streamed == [
            ["flatpak", "update", "--user", "-y", "--noninteractive"],
            ["flatpak", "update", "--system", "-y", "--noninteractive"],
        ]


async def test_nothing_waiting_says_so_and_offers_no_update_all(make_app):
    app = make_app("upgrades", responses={UPDATES_USER: "", UPDATES_SYSTEM: ""})
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        assert str(view.query_one("#updates-none", Label).render()) == "Everything is up to date."
        assert not view.query("#btn-update-user") and not view.query("#btn-update-system")
        assert view.query_one("#btn-update-one", Button).disabled


# -- columns ---------------------------------------------------------------------


async def test_one_installation_waiting_names_none(make_app):
    app = make_app("upgrades", responses={UPDATES_SYSTEM: ""})
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        assert _rows(view) == [["Firefox", "120.0 → 121.0", "98.1 MB", ""]]


def _widths(view) -> dict[str, int]:
    table = view.query_one("#table-updates", DataTable)
    return {str(key.value): column.width for key, column in table.columns.items()}


async def test_the_columns_fit_the_page_and_follow_the_terminal(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(120, 50)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await pilot.pause()
        table = view.query_one("#table-updates", DataTable)
        widths = _widths(view)
        assert widths["version"] >= len("120.0 → 121.0")  # never cropped
        assert sum(widths.values()) + 2 * len(widths) <= table.size.width
        narrow = widths["name"]
        await pilot.resize_terminal(160, 50)
        await pilot.pause()
        await pilot.pause()
        assert _widths(view)["name"] == narrow + 40


# -- the permission check -------------------------------------------------------


async def _check(app, view, pilot):
    await press_button(app, pilot, "#btn-check-perms")
    await app.workers.wait_for_complete()
    for _ in range(5):
        await pilot.pause()


def _metadata_reads(app) -> list:
    return [c for c in app.flatpak.calls if c[1] == "remote-info" and "--show-metadata" in c]


async def test_check_permissions_fills_the_column_for_apps_only(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        assert not _metadata_reads(app)  # nothing is asked on arrival
        await _check(app, view, pilot)
        # The fixture's new commit adds `home` (broad) and drops `pcsc`.
        assert [row[3] for row in _rows(view)] == ["+1 −1 ⚠", ""]
        assert len(_metadata_reads(app)) == 1  # the runtime is not asked
        assert view.query_one("#btn-check-perms", Button).disabled


async def test_details_reuse_a_checked_diff(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _check(app, view, pilot)
        await _choose(view, pilot, 0)
        assert "- Smart cards (sockets=pcsc)" in _details(view)
        assert len(_metadata_reads(app)) == 1


async def test_a_diff_read_for_details_fills_the_column_too(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _choose(view, pilot, 0)
        assert _rows(view)[0][3] == "+1 −1 ⚠"
        assert view._unchecked() == []


async def test_an_answer_from_an_earlier_reading_is_dropped(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        firefox, before = view._updates[0], view._reading
        view.entered()  # a fresh reading, as arriving on the page is
        await wait_built(app, pilot, "upgrades")
        view._checked(firefox, ([], [], None), before)
        assert view._diffs == {} and _rows(view)[0][3] == ""


async def test_coming_back_to_the_page_forgets_the_check(make_app):
    app = make_app("upgrades")
    async with app.run_test(size=(160, 60)) as pilot:
        view = await wait_built(app, pilot, "upgrades")
        await _check(app, view, pilot)
        assert _rows(view)[0][3] == "+1 −1 ⚠"
        app.action_nav("apps")
        await wait_built(app, pilot, "apps")
        app.action_nav("upgrades")
        view = await wait_built(app, pilot, "upgrades")
        assert _rows(view)[0][3] == "" and not view.query_one("#btn-check-perms", Button).disabled


def test_the_column_says_no_change_counts_and_failures():
    from flatpaks.core.effective import Grant
    from flatpaks.ui.views.upgrades import perms_cell

    narrow, broad = Grant("shared=ipc", "IPC", "Share"), Grant("filesystems=home", "Home", "Filesystem", broad=True)
    assert perms_cell(None, False) == "" and perms_cell(None, True) == "…"
    assert perms_cell(([], [], None), False) == "—"
    assert perms_cell(([narrow], [], None), False) == "+1"
    assert perms_cell(([narrow, broad], [narrow], None), False) == "+2 −1 ⚠"
    assert perms_cell(([], [], "remote-info failed"), False) == "?"
