"""The override store: user writes only, a backup before every change, atomic.

Mutants planted one at a time, the whole suite run under xdist (161 passing),
the file restored, the failures in this file recorded. A mutant that
fails tests in several files is listed in each. `0 -> n` was a survivor
until the test that now catches it was written.

    effective.py: the app override sits under the global one           1
    overrides.py: a bad name is accepted                               0  (equivalent: save() asks text(), which refuses the same name a line later)
    overrides.py: a second backup in one second overwrites the first   1
    overrides.py: an emptied file is written empty                     1
    overrides.py: an unchanged save rewrites                           1
    overrides.py: no backup before a write                             2
    overrides.py: save writes to the system directory                  5
"""

from __future__ import annotations

from flatpaks.core.context import parse_context
from flatpaks.core.effective import SYSTEM_APP, SYSTEM_GLOBAL, USER_APP, USER_GLOBAL
from flatpaks.core.models import InstalledApp
from flatpaks.services.overrides import GLOBAL, OverrideStore, valid_name


def test_the_directories_follow_flatpaks_environment(isolated_flatpak_dirs):
    store = OverrideStore()
    assert store.user_dir == isolated_flatpak_dirs["user"] / "overrides"
    assert store.system_dir == isolated_flatpak_dirs["system"] / "overrides"
    assert store.backup_dir == isolated_flatpak_dirs["state"] / "flatpaks" / "backups"


def test_save_writes_a_new_file(user_overrides, backups):
    context = parse_context("")
    context.toggles["sockets"]["x11"] = False
    outcome = OverrideStore().save("org.example.App", context)
    assert outcome.ok
    assert (user_overrides / "org.example.App").read_text() == "[Context]\nsockets=!x11;\n"
    assert not backups.exists()


def test_save_backs_up_the_file_it_replaces_and_keeps_its_other_lines(user_overrides, backups):
    original = "# mine\n[Context]\nsockets=x11;\n\n[Environment]\nFOO=bar\n"
    (user_overrides / "org.example.App").write_text(original)
    store = OverrideStore()
    context = store.context("org.example.App")
    context.toggles["sockets"]["x11"] = False
    assert store.save("org.example.App", context).ok
    assert (user_overrides / "org.example.App").read_text() == original.replace("sockets=x11;", "sockets=!x11;")
    saved = list(backups.iterdir())
    assert len(saved) == 1 and saved[0].read_text() == original
    assert saved[0].name.startswith("org.example.App.")


def test_two_saves_in_one_second_keep_two_backups(user_overrides, backups):
    store = OverrideStore()
    (user_overrides / GLOBAL).write_text("[Context]\nshared=network;\n")
    for value in (True, False):
        context = store.context(GLOBAL)
        context.toggles["shared"]["ipc"] = value
        assert store.save(GLOBAL, context).ok
    assert len(list(backups.iterdir())) == 2


def test_an_unchanged_save_writes_nothing(user_overrides, backups):
    (user_overrides / "org.example.App").write_text("[Context]\nshared=network;\n")
    store = OverrideStore()
    outcome = store.save("org.example.App", store.context("org.example.App"))
    assert outcome.message == "nothing to save"
    assert not backups.exists()


def test_a_save_that_empties_the_file_removes_it(user_overrides, backups):
    (user_overrides / "org.example.App").write_text("[Context]\nshared=network;\n")
    store = OverrideStore()
    assert store.save("org.example.App", parse_context("")).ok
    assert not (user_overrides / "org.example.App").exists()
    assert len(list(backups.iterdir())) == 1


def test_no_temporary_file_is_left_behind(user_overrides):
    context = parse_context("[Context]\nshared=network;\n")
    OverrideStore().save("org.example.App", context)
    assert sorted(p.name for p in user_overrides.iterdir()) == ["org.example.App"]


def test_reset_removes_after_a_backup(user_overrides, backups):
    (user_overrides / "org.example.App").write_text("[Context]\nshared=network;\n")
    outcome = OverrideStore().reset("org.example.App")
    assert outcome.ok and "copy in" in outcome.message
    assert not (user_overrides / "org.example.App").exists()
    assert [p.read_text() for p in backups.iterdir()] == ["[Context]\nshared=network;\n"]


def test_reset_with_nothing_to_remove_is_fine(user_overrides):
    assert OverrideStore().reset("org.example.App").ok


def test_the_system_directory_is_never_written(system_overrides, user_overrides):
    (system_overrides / "org.example.App").write_text("[Context]\nsockets=!x11;\n")
    store = OverrideStore()
    context = store.context("org.example.App", system=True)
    context.toggles["sockets"]["x11"] = True
    store.save("org.example.App", context)
    store.reset("org.example.App")
    assert (system_overrides / "org.example.App").read_text() == "[Context]\nsockets=!x11;\n"


def test_a_name_that_is_not_an_app_id_is_refused(user_overrides, tmp_path):
    store = OverrideStore()
    for name in ("../evil", "org/example", "noDots", ""):
        assert not valid_name(name)
        assert not store.save(name, parse_context("[Context]\nshared=network;\n")).ok
        assert not store.reset(name).ok
    assert valid_name("org.example.App") and valid_name(GLOBAL)
    assert not (tmp_path / "evil").exists()


def test_layers_for_a_system_app_read_both_directories(system_overrides, user_overrides):
    (system_overrides / GLOBAL).write_text("[Context]\nshared=!network;\n")
    (system_overrides / "org.example.App").write_text("[Context]\nsockets=!x11;\n")
    (user_overrides / GLOBAL).write_text("[Context]\ndevices=dri;\n")
    (user_overrides / "org.example.App").write_text("[Context]\nsockets=wayland;\n")
    app = InstalledApp(app_id="org.example.App", installation="system")
    layers = OverrideStore().layers(app, parse_context(""))
    assert [layer.name for layer in layers[1:]] == [SYSTEM_GLOBAL, SYSTEM_APP, USER_GLOBAL, USER_APP]
    assert layers[2].context.toggles["sockets"] == {"x11": False}
    assert layers[4].context.toggles["sockets"] == {"wayland": True}


def test_an_unreadable_file_is_a_reason(user_overrides):
    (user_overrides / "org.example.App").mkdir()
    store = OverrideStore()
    text, reason = store.text("org.example.App")
    assert text == "" and reason
    assert not store.save("org.example.App", parse_context("[Context]\nshared=ipc;\n")).ok
