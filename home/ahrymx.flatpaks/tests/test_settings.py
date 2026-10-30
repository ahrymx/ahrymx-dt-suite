"""flatpaks' own answers: the last app chosen, the theme, the drawer.

Mutants planted: (filled in after measurement)
"""

from __future__ import annotations

from flatpaks.core.settings import Settings, read_settings, update_settings


def test_reading_never_creates_the_file(isolated_settings):
    assert read_settings() == Settings()
    assert not isolated_settings.exists()


def test_a_write_keeps_the_other_fields(isolated_settings):
    assert update_settings(last_app="user/org.example.App").ok
    assert update_settings(sidebar_collapsed=True).ok
    settings = read_settings()
    assert settings.last_app == "user/org.example.App"
    assert settings.sidebar_collapsed is True


def test_a_malformed_file_reads_as_the_defaults(isolated_settings):
    isolated_settings.parent.mkdir(parents=True)
    isolated_settings.write_text("this is = = not toml")
    assert read_settings() == Settings()
    isolated_settings.write_text('sidebar_collapsed = "sometimes"\n')
    assert read_settings() == Settings()


def test_a_bad_value_is_refused_and_the_stored_one_kept(isolated_settings):
    assert update_settings(last_app="user/a.b.C").ok
    outcome = update_settings(sidebar_collapsed="sometimes")
    assert not outcome.ok
    assert read_settings().last_app == "user/a.b.C"
