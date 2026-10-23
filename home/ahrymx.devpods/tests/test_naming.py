"""The names podman is given, which are not the names you typed.

Three sanitisings that look like one, and the whole file exists because the bash
devpods had them as three separate `sed` calls that disagreed:

* a workspace **directory** keeps its capitals -- it is the user's directory;
* an image **tag** may not have them, because podman refuses the reference;
* a **container** name is built from both and must be legal.

`ENV-A` + `my project` -> `devpod-env-a-my_project` is the example the bash
suite pinned, and it is the one case where all three differ at once.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    naming.py: IMAGE_PREFIX changed to `devpods`             11 failures
    naming.py: image_name drops `:latest`                     7
    naming.py: _REF_SAFE reused for workspace_dirname         4
    naming.py: env_tag stops lowercasing                      4
    naming.py: workspace_dirname stops stripping whitespace   2
    naming.py: container_name built from the raw workspace    1

The spread is the point. `IMAGE_PREFIX` and `image_name` are read by
`test_plan` and both UI files, so one wrong character there is caught in eleven
places; `container_name` built from the raw workspace is caught in exactly one,
and that one test exists because the mutant measured **zero** on its first run
-- every other assertion passed a workspace name that was already safe, so
nothing in the file could tell stripping from not stripping.
"""

from __future__ import annotations

from devpods.core.naming import (
    IMAGE_PREFIX,
    container_name,
    env_tag,
    image_name,
    workspace_dirname,
)


def test_the_example_the_bash_suite_pinned():
    assert container_name("ENV-A", "my project") == "devpod-env-a-my_project"


def test_workspace_directory_keeps_its_capitals():
    # The host directory is the user's, and renaming it to fit an OCI reference
    # would point every path devpods shows at a directory that does not exist.
    assert workspace_dirname("My Project") == "My_Project"
    assert workspace_dirname("TUI-dev") == "TUI-dev"


def test_workspace_directory_keeps_dots_dashes_and_underscores():
    assert workspace_dirname("v1.2-beta_x") == "v1.2-beta_x"


def test_workspace_directory_replaces_everything_else():
    assert workspace_dirname("a/b:c@d e") == "a_b_c_d_e"


def test_workspace_directory_strips_surrounding_whitespace():
    # Stripped rather than replaced: "  x  " becoming "__x__" is a directory
    # name nobody asked for, and the spaces came from a paste.
    assert workspace_dirname("  spaced  ") == "spaced"


def test_env_tag_lowercases_because_podman_refuses_capitals():
    assert env_tag("ENV-A") == "env-a"
    assert env_tag("Mixed_Case.1") == "mixed_case.1"


def test_env_tag_replaces_what_a_reference_may_not_hold():
    assert env_tag("my env/x") == "my_env_x"


def test_image_name_is_the_prefix_the_tag_and_latest():
    assert image_name("ENV-A") == f"{IMAGE_PREFIX}-env-a:latest"


def test_image_name_always_carries_a_tag():
    # Without `:latest` podman treats the reference as ambiguous on some
    # operations and `image exists` answers about something else.
    assert image_name("x").endswith(":latest")


def test_container_name_has_no_tag():
    # A container name with a colon in it is refused by podman; this is the one
    # place the two naming rules visibly differ.
    assert ":" not in container_name("env-a", "proj")


def test_container_name_comes_from_the_directory_not_the_typing():
    # `my project` and `my_project` share a directory, so they must share a
    # container: two containers bind-mounting one workspace is the thing this
    # naming exists to prevent.
    assert container_name("env-a", "my project") == container_name("env-a", "my_project")


def test_container_name_lowercases_the_project_too():
    assert container_name("env-a", "My Project") == "devpod-env-a-my_project"


def test_container_name_strips_what_the_directory_name_strips():
    # Added after measurement: building the container name from the RAW
    # workspace measured zero, because `_REF_SAFE` replaces a space and so
    # `my project` came out the same either way. Stripping is the half that
    # differs -- `workspace_dirname("  pad  ")` is the directory `pad`, so the
    # container has to be `pad`'s and not `__pad__`'s.
    assert container_name("env-a", "  pad  ") == "devpod-env-a-pad"
