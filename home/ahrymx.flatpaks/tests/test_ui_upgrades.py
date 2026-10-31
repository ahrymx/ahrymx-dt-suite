"""Upgrades: the table, the details read on a choice, and the update argv.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    appstream.py: notes run past the installed version                 1
    context.py: rw written with its suffix                             1
    effective.py: diff reports nothing removed                         1
    flatpak.py: update drops --noninteractive                          2
    flatpak.py: updates ask the user installation only                 5
    permissions.py: home is not broad                                  1
    upgrades.py: EOL not shown                                         1
    upgrades.py: details re-read every choice                          1
    upgrades.py: no permission diff for apps                           2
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
            ["Firefox", "app", "user", "120.0 → 121.0", "98.1 MB"],
            ["Freedesktop Platform", "runtime", "system", "23.08.12", "35.2 MB"],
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
