"""The names podman is given, which are not the names you typed.

Three sanitisings that look like one, and the whole file exists because the bash
devpods had them as three separate `sed` calls that disagreed:

* a workspace **directory** keeps its capitals -- it is the user's directory;
* an image **tag** may not have them, because podman refuses the reference;
* a **container** name is built from both and must be legal.

`ENV-A` + `my project` -> `devpod-env-a-my_project` is the example the bash
suite pinned, and it is the one case where all three differ at once.

And three readings the other way, which the statistics page needs because it
has to say whose container is whose. None of them is an inverse: a sanitised
name has thrown away what inverting it would take, so each is handed the names
it is choosing between. `is_image_of` is the one that matters most and is the
least obvious -- podman stores a locally built `devpod-env-a:latest` as
`localhost/devpod-env-a:latest`, so the name devpods asked for is never
string-equal to the reference it reads back.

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

Round 7's five, the readings the other way, were measured against that round's
suite -- **796 passing**:

    naming.py: is_image_of compares the bare name only        6
    naming.py: is_image_of strips the prefix instead          1
    naming.py: env_of_container takes the first match         1
    naming.py: env_of_container matches without the dash      1
    naming.py: is_devpods_container drops the dash            1

The 6 is the one to read. `is_image_of` comparing the bare name is the exact
defect the statistics page's predecessor shipped -- podman stores a locally
built image under `localhost/`, so the comparison answers no every time and
every environment reads as not built with none of its containers. Six tests
across three files see it, which is what a wrong answer about the same string
in three places costs; the other four are each seen once, because each is a
tie-break and only the file that cares about ties asks.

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
    LOCAL_PREFIX,
    container_name,
    env_of_container,
    env_tag,
    image_name,
    is_devpods_container,
    is_image_of,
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


# -- reading a name back -----------------------------------------------------


def test_the_image_podman_stored_is_recognised_as_the_one_asked_for():
    """The whole reason `is_image_of` exists rather than an `==`.

    `podman build -t devpod-env-a:latest` stores the image as
    `localhost/devpod-env-a:latest`, and both of this package's own fixtures
    carry the prefix because podman put it there. Comparing the reference to
    the name devpods asked for answers no every time, which is a page that
    reports a built environment as not built and attributes none of its
    containers.
    """
    assert is_image_of(f"{LOCAL_PREFIX}devpod-env-a:latest", "env-a")
    assert is_image_of("devpod-env-a:latest", "env-a")
    assert is_image_of(f"{LOCAL_PREFIX}devpod-env-a:latest", "ENV-A")


def test_somebody_elses_registry_copy_is_not_this_environments_image():
    """Compared rather than stripped, and this is what the difference buys.

    Stripping everything up to the last slash would say yes to an image pulled
    from a registry that happens to use the same name -- a different image,
    credited with this environment's size and handed its containers.
    """
    assert not is_image_of("myregistry.io/devpod-env-a:latest", "env-a")
    assert not is_image_of(f"{LOCAL_PREFIX}devpod-env-b:latest", "env-a")
    assert not is_image_of("devpod-env-a:older", "env-a")


def test_a_container_is_placed_among_the_environments_it_could_belong_to():
    assert env_of_container("devpod-env-a-my_project", ["env-a", "ENV-B"]) == "env-a"
    assert env_of_container("devpod-env-b-notes", ["env-a", "ENV-B"]) == "ENV-B"
    assert env_of_container("devpod-env-a-my_project", ["ENV-B"]) == ""


def test_the_longest_environment_wins_the_ambiguous_name():
    """`devpod-a-b-c` is two readings and the string cannot say which.

    Environment `a` holding workspace `b-c`, or environment `a-b` holding
    workspace `c`. Both produce this container name, so this is a tie-break and
    not an answer -- which is why the caller asks the image id first and only
    falls back to the name for a container whose image has been rebuilt out
    from under it. What is pinned here is that the tie-break is deterministic:
    whichever environment is listed first must not be what decides it.
    """
    assert env_of_container("devpod-a-b-c", ["a", "a-b"]) == "a-b"
    assert env_of_container("devpod-a-b-c", ["a-b", "a"]) == "a-b"


def test_the_dash_is_part_of_the_match():
    """`devpod-env-ab-x` is not environment `env-a`'s.

    Without the separator every environment whose tag is a prefix of another's
    claims the other's containers, and the first thing the page would show is
    one environment's work listed under its neighbour.
    """
    assert env_of_container("devpod-env-ab-x", ["env-a"]) == ""
    assert env_of_container("devpod-env-a", ["env-a"]) == ""


def test_devpods_own_containers_are_recognised_without_an_environment():
    """The last resort, and the state that makes it necessary.

    A rebuild moves the tag; a container that was already running keeps the
    image id the tag has left behind, so no environment's image claims it.
    Without this it would vanish from the page while still running, and Stop --
    the one control that would deal with it -- would be unreachable.
    """
    assert is_devpods_container("devpod-env-a-my_project")
    assert not is_devpods_container("some-other-container")
    assert not is_devpods_container(f"{IMAGE_PREFIX}")
