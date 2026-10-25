"""The one invariant that makes a generated Containerfile safe to own.

**devpods replaces its block and never edits it.** Everything in
`core/containerfile.py` exists to keep that true, and every test here is an
assertion about it rather than about the block's contents:

* the user's text survives a re-render **byte for byte**, including blank lines
  and trailing whitespace, because the alternative -- a program that normalises
  a file it did not write -- is one you cannot leave a heredoc in;
* a block replaces the one that is there, **where it sits**, so a block somebody
  moved below their own `ARG`s stays where they put it;
* a file with no block gets one **first**, because a Containerfile's `FROM` has
  to be;
* anything but exactly one well-formed pair of markers is a **refusal naming
  the lines**, never a guess at which pair is real.

The uid is passed in rather than read, which is also the reason `render` takes
it: an environment directory copied to another machine must not build a
container whose `/workspace` files belong to nobody.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    Containerfile.tmpl: the opening marker is misspelled      19 failures
    containerfile.py: _joined leaves two trailing newlines            6
    containerfile.py: splice moves an existing block to the top       5
    containerfile.py: split takes the first of several pairs          4
    containerfile.py: splice appends instead of prepending            3
    containerfile.py: split returns the block without its markers     3
    containerfile.py: a refusal stops naming the lines                2
    containerfile.py: a FROM inside the block is reported too         2
    containerfile.py: packages_for stops deduplicating                1
    containerfile.py: packages_for puts apt_packages first            1
    containerfile.py: split allows a close above its open             1
    containerfile.py: split stops stripping a marker line             1
    containerfile.py: render hardcodes uid 1000                       1
    containerfile.py: render drops the container_user fallback        1
    containerfile.py: a FROM is matched case-sensitively              1
    containerfile.py: FROM lines reported for a refused file          1
    containerfile.py: rerendered splices into a file it refused       1

The wizard added one row, measured against the suite it took to **516**:

    containerfile.py: a new file is the block with no region below it  2

Nineteen for a misspelled marker in the **template** is the shape of this
module: `render` writes the marker and `split` looks for it, so a typo in the
shipped file means every block devpods writes is one it can no longer find --
it would adopt the same Containerfile over and over, each time putting another
block on top. That it is the largest count here, and that it is a mutation of a
*data file* rather than of code, is the argument for `check.sh`'s separate
check that the template's placeholders match the renderer's fields.

No mutant in this file measures zero now, but the last row did until the
tests above it were written. `rerendered` is the one write path -- check the
markers, render, splice -- and both of its callers check `split` themselves
first, so that the reason can go in a dialog *before* anything is written. That
left the function's own refusal reachable only through its contract, and a
mutant that spliced a refused file anyway broke nothing. Three tests now hold
it directly, because the promise belongs to the function every writer goes
through, not to the two pages that currently happen to ask twice.

**Round 4's three** are `SUPPORTED_BASES`, which is the list of bases devpods
has a template for. Measured against **614**.

    containerfile.py: the list holds the default and nothing else   8 failures
    containerfile.py: every base is a supported base                5
    containerfile.py: a base is matched by its name, not whole      1

Eight for a list of one is the round's own argument, measured. Two writers draw
the list as a `Select`, and a `Select` refuses a value that is not among its
options -- so a list holding only the default takes `debian:bookworm-slim` away
from the two windows that offer it, and five of the eight failures are windows
raising rather than assertions disagreeing. It is also why there are two
entries and not one: the list devpods ships with has to be a list the suite can
tell apart from the default, or "the base you picked is the base that was
written" is an assertion that passes whatever the write does.

`every base is a supported base` is the gate opened, and the five it fails are
the two halves of the same fact in both places it is said -- the row a
`devpods.toml` put there, and the warning on the page about it. `matched by its
name` is the narrowest and the one most likely to be written by somebody
tidying: `debian:bookworm` is not `debian:bookworm-slim` and `debian` with no
tag is whatever Debian released this month, so the comparison is whole or it
answers for images nobody has tried.

**Round 5 removed a row rather than adding one.** `TOOL_SETS` and
`unknown_tool_sets` are gone -- four named bundles of apt packages were a
second way to ask the one question `apt_packages` already asks -- so
`unknown_tool_sets reports nothing  2` has been struck from the table above
along with the code it measured. `packages_for` still has its two rows, and
they are the ones that matter now: it is the only place a package list is
assembled, and with the sets gone `apt_packages first` is the whole of the
order it promises. What a file that still names `tools` turns into is
`config.py`'s business, measured in `test_config.py`.

**Round 6's one** is `has_from`, which exists so that "is this a Containerfile
at all" and "whose `FROM` is this" come off one pattern. Measured against
**769**.

    containerfile.py: has_from matches the word anywhere on a line  2 failures

A substring test passes on `RUN echo FROM` and on prose that happens to name
the instruction -- which is the realistic revision an agent writes when it
explains a recipe instead of writing one, and the one case `applied_recipe` is
there to refuse.

"""

from __future__ import annotations

import pytest

from devpods.core.containerfile import (
    ALWAYS_INSTALL,
    MARKER_CLOSE,
    MARKER_OPEN,
    NEW_FILE_SKELETON,
    SUPPORTED_BASES,
    from_lines_outside_block,
    has_from,
    is_supported_base,
    new_file,
    packages_for,
    render,
    rerendered,
    splice,
    split,
    template_fields,
)
from devpods.core.models import DEFAULT_BASE_IMAGE, EnvironmentSpec

USER_TEXT = """\
# Mine, and nothing above touches it.
COPY --chown=dev:dev requirements.txt /tmp/
RUN pip install --break-system-packages -r /tmp/requirements.txt

ENV EDITOR=nvim
"""


def a_spec(**kwargs) -> EnvironmentSpec:
    base = {"container_user": "dev", "base": "debian:trixie-slim"}
    base.update(kwargs)
    return EnvironmentSpec(**base)


# -- render ------------------------------------------------------------------


def test_the_block_is_delimited_by_the_two_markers():
    block = render(a_spec(), uid=1000, gid=1000)
    lines = block.splitlines()
    # The markers are the first and last lines, with nothing outside them:
    # `splice` replaces the region between them inclusive, so a block whose own
    # first line were not a marker would leave one behind on every write.
    assert lines[0] == MARKER_OPEN
    assert lines[-1] == MARKER_CLOSE
    assert lines.count(MARKER_OPEN) == 1
    assert lines.count(MARKER_CLOSE) == 1


def test_the_answers_reach_the_block():
    block = render(a_spec(base="ubuntu:24.04", container_user="ahrymx"), uid=1000, gid=1000)
    assert "FROM ubuntu:24.04" in block
    assert "ARG USERNAME=ahrymx" in block


def test_the_uid_and_gid_are_the_ones_passed_in():
    # Not stored in devpods.toml and not hardcoded: --userns=keep-id maps the
    # host uid through, so a block built by uid 1001 against a hardcoded 1000
    # produces /workspace files owned by nobody.
    block = render(a_spec(), uid=1001, gid=1002)
    assert "ARG USER_UID=1001" in block
    assert "ARG USER_GID=1002" in block
    assert "ARG USER_UID=1000" not in block


def test_the_uid_defaults_to_this_process():
    import os

    block = render(a_spec())
    assert f"ARG USER_UID={os.getuid()}" in block
    assert f"ARG USER_GID={os.getgid()}" in block


def test_a_container_user_is_never_left_blank():
    # The block does `useradd --uid $USER_UID ... $USERNAME`, which with an
    # empty name is a build failure several minutes in. An unanswered field
    # falls back to `dev` instead.
    block = render(EnvironmentSpec(), uid=1000, gid=1000)
    assert "ARG USERNAME=dev" in block


def test_every_template_placeholder_is_filled():
    # A `{foo}` the renderer does not pass would raise KeyError; one it passes
    # and the template does not use would go unnoticed, which is what this
    # catches. `check.sh` asserts the same thing against the shipped file.
    block = render(a_spec(aliases=False), uid=1000, gid=1000)
    assert "{" not in block.replace("${", "")
    assert set(template_fields()) == {
        "base",
        "container_user",
        "uid",
        "gid",
        "apt_block",
        "aliases_block",
    }


def test_aliases_block_renders_dev_aliases_and_claude_accounts():
    spec = a_spec(aliases=True, claude_accounts=["gm", "ol"])
    block = render(spec, uid=1000, gid=1000)
    assert 'alias ls="eza --icons --group-directories-first"' in block
    assert 'alias ll="eza -la --icons --group-directories-first --git"' in block
    assert 'alias lg="lazygit"' in block
    assert "claude-gm() {" in block
    assert 'CLAUDE_CONFIG_DIR="$HOME/.claude/gm"' in block
    assert "claude-ol() {" in block
    assert 'CLAUDE_CONFIG_DIR="$HOME/.claude/ol"' in block
    assert ">> /etc/bash.bashrc" in block


def test_aliases_block_can_be_disabled():
    spec = a_spec(aliases=False, claude_accounts=["gm", "ol"])
    block = render(spec, uid=1000, gid=1000)
    assert "alias ls=" not in block
    assert "claude-gm" not in block
    assert "/etc/bash.bashrc" not in block


# -- the bases there is a template for ---------------------------------------


def test_the_default_base_is_one_devpods_renders_for():
    # The two would drift apart silently: a default outside the list is a
    # wizard that warns about its own first answer.
    assert is_supported_base(DEFAULT_BASE_IMAGE)
    assert DEFAULT_BASE_IMAGE in SUPPORTED_BASES


def test_a_base_is_matched_whole_rather_than_by_its_name():
    """The tag is the half that matters, so nothing here is a prefix match.

    `debian:bookworm-slim` is on the list and `debian:bookworm` is not -- the
    non-slim image is a different package set -- and `debian` with no tag at
    all is `debian:latest`, which is whatever Debian released this month.
    """
    assert is_supported_base("debian:bookworm-slim")
    assert not is_supported_base("debian:bookworm")
    assert not is_supported_base("debian")
    assert not is_supported_base("docker.io/library/debian:trixie-slim")


def test_an_unsupported_base_still_renders_a_block():
    """The gate is at the doors that write, not here.

    A `devpods.toml` that already names something else is read, rendered and
    kept -- the alternative is a page that cannot draw an environment it did
    not make. What the block does with it is apt, which is what the warning on
    the Containerfile page says and this test is the proof it is still true.
    """
    block = render(a_spec(base="alpine:3.20"), uid=1000, gid=1000)
    assert "FROM alpine:3.20" in block
    assert "apt-get install" in block


# -- packages ----------------------------------------------------------------


def test_the_always_installed_packages_are_in_every_block():
    block = render(EnvironmentSpec(), uid=1000, gid=1000)
    for package in ALWAYS_INSTALL:
        assert f"    {package} \\" in block


def test_the_listed_packages_are_installed_too():
    packages = packages_for(a_spec(apt_packages=["python3-venv", "ripgrep"]))
    assert "python3-venv" in packages and "ripgrep" in packages
    assert "nodejs" not in packages


def test_packages_are_in_install_order_and_not_repeated():
    # Order is the four that always arrive, then the list as it was written.
    # Asked for twice is asked for once: a duplicate in the generated block
    # reads as devpods having made a mistake.
    spec = a_spec(apt_packages=["python3", "git", "jq", "python3"])
    packages = packages_for(spec)
    assert packages[: len(ALWAYS_INSTALL)] == list(ALWAYS_INSTALL)
    assert packages == [*ALWAYS_INSTALL, "python3", "jq"]
    assert packages.count("git") == 1


def test_every_package_is_on_its_own_continued_line():
    # So a diff of two generated blocks is the packages that changed.
    block = render(a_spec(apt_packages=["jq"]), uid=1000, gid=1000)
    assert "    jq \\" in block
    assert "jq ca-certificates" not in block


# -- split -------------------------------------------------------------------


def test_a_file_with_no_markers_is_all_user_text():
    found = split(USER_TEXT)
    assert found.ok
    assert not found.has_block
    assert found.user_text == USER_TEXT


def test_an_empty_file_is_not_a_refusal():
    found = split("")
    assert found.ok
    assert not found.has_block
    assert found.user_text == ""


def test_split_separates_the_block_from_the_text_below_it():
    block = render(a_spec(), uid=1000, gid=1000)
    found = split(f"{block}\n\n{USER_TEXT}")
    assert found.ok
    assert found.block == block
    assert "COPY --chown=dev:dev" in found.user_text
    assert MARKER_OPEN not in found.user_text
    assert MARKER_CLOSE not in found.user_text


def test_split_keeps_the_markers_in_the_block_it_returns():
    # `splice` writes this value back between the same two lines, so a block
    # returned without its markers would lose them on the first round trip.
    block = render(a_spec(), uid=1000, gid=1000)
    found = split(f"{block}\n{USER_TEXT}")
    assert found.block is not None
    assert found.block.splitlines()[0] == MARKER_OPEN
    assert found.block.splitlines()[-1] == MARKER_CLOSE


def test_text_above_and_below_the_block_are_both_user_text():
    block = render(a_spec(), uid=1000, gid=1000)
    found = split(f"# above\n{block}\n# below\n")
    assert found.ok
    assert found.user_text.splitlines() == ["# above", "# below"]


def test_two_opening_markers_is_a_refusal_naming_both_lines():
    block = render(a_spec(), uid=1000, gid=1000)
    text = f"{block}\n{block}\n"
    found = split(text)
    assert not found.ok
    assert found.block is None
    assert found.reason is not None
    # The line numbers are the point: "the markers are wrong" is not something
    # anybody can act on in a file they did not write.
    assert found.open_lines == [1, len(block.splitlines()) + 1]
    for number in found.open_lines:
        assert str(number) in found.reason


def test_an_unterminated_block_is_a_refusal_naming_the_line():
    found = split(f"{MARKER_OPEN}\nFROM debian:trixie-slim\n")
    assert not found.ok
    assert found.open_lines == [1]
    assert found.close_lines == []
    assert found.reason is not None
    assert "1 opening" in found.reason
    assert "0 closing" in found.reason


def test_a_close_above_its_open_is_a_refusal():
    found = split(f"{MARKER_CLOSE}\nFROM debian\n{MARKER_OPEN}\n")
    assert not found.ok
    assert found.reason is not None
    assert "above" in found.reason


def test_a_marker_with_trailing_space_still_counts():
    # Editors strip and add trailing whitespace at will. A marker that stopped
    # being recognised because of one is a file devpods would adopt a second
    # time, ending up with two blocks.
    block = render(a_spec(), uid=1000, gid=1000)
    text = block.replace(MARKER_OPEN, f"{MARKER_OPEN}  ", 1)
    found = split(text)
    assert found.ok
    assert found.has_block


# -- splice ------------------------------------------------------------------


def test_splicing_into_a_file_with_no_block_puts_the_block_first():
    # A Containerfile starts with FROM, so appending would be a file that does
    # not build.
    block = render(a_spec(), uid=1000, gid=1000)
    out = splice(USER_TEXT, block)
    assert out.startswith(MARKER_OPEN)
    assert out.index(MARKER_CLOSE) < out.index("COPY --chown=dev:dev")


def test_splicing_into_an_empty_file_is_just_the_block():
    block = render(a_spec(), uid=1000, gid=1000)
    assert splice("", block) == f"{block}\n"
    assert splice("\n\n", block) == f"{block}\n"


def test_a_re_render_leaves_the_user_text_byte_for_byte():
    first = render(a_spec(), uid=1000, gid=1000)
    second = render(a_spec(apt_packages=["nodejs"], base="ubuntu:24.04"), uid=1000, gid=1000)
    once = splice(USER_TEXT, first)
    twice = splice(once, second)
    # Not "contains the same lines": the same text, with its blank line and its
    # order. A heredoc in somebody's Containerfile is whitespace-significant.
    assert split(twice).user_text == split(once).user_text
    assert USER_TEXT.rstrip("\n") in twice
    assert split(twice).block == second


def test_a_block_is_replaced_where_it_sits_not_moved_to_the_top():
    # Somebody who moved the block below their own ARGs meant to. Re-rendering
    # it back to the top would move THEIR lines, which is the thing this module
    # promises never to do.
    block = render(a_spec(), uid=1000, gid=1000)
    text = f"ARG MINE=1\n{block}\n# after\n"
    out = splice(text, render(a_spec(base="ubuntu:24.04"), uid=1000, gid=1000))
    assert out.splitlines()[0] == "ARG MINE=1"
    assert out.splitlines()[-1] == "# after"
    assert "FROM ubuntu:24.04" in out


def test_splicing_does_not_multiply_the_block():
    block = render(a_spec(), uid=1000, gid=1000)
    out = splice(splice(splice(USER_TEXT, block), block), block)
    assert out.count(MARKER_OPEN) == 1
    assert out.count(MARKER_CLOSE) == 1


def test_a_spliced_file_ends_in_exactly_one_newline():
    block = render(a_spec(), uid=1000, gid=1000)
    for text in ("", USER_TEXT, f"{USER_TEXT}\n\n\n", "no trailing newline"):
        out = splice(text, block)
        assert out.endswith("\n")
        assert not out.endswith("\n\n")


# -- FROM outside the block --------------------------------------------------


def test_the_blocks_own_from_is_not_reported():
    block = render(a_spec(), uid=1000, gid=1000)
    assert from_lines_outside_block(f"{block}\n{USER_TEXT}") == []


def test_a_from_below_the_block_is_reported_with_its_line_number():
    # podman takes the LAST FROM as the final stage, so one below the block
    # silently wins over the base image devpods rendered. The number has to be
    # the line in the file the user can see, not the line in the extracted text.
    block = render(a_spec(), uid=1000, gid=1000)
    text = f"{block}\n# mine\nFROM alpine\n"
    expected = len(block.splitlines()) + 2
    assert from_lines_outside_block(text) == [expected]


def test_a_from_is_recognised_whatever_its_case_and_indentation():
    assert from_lines_outside_block("  from alpine\n") == [1]
    assert from_lines_outside_block("FROMAGE=1\n") == []


def test_a_refused_file_reports_no_from_lines():
    # Nothing can be said about where the block is, so nothing is said about
    # what is outside it. The page shows the refusal instead.
    assert from_lines_outside_block(f"{MARKER_OPEN}\nFROM alpine\n") == []


# -- rerendered: the one write path ------------------------------------------


def test_the_write_path_renders_the_block_and_keeps_the_user_text():
    text = f"{MARKER_OPEN}\nFROM stale\n{MARKER_CLOSE}\n{USER_TEXT}"
    written, reason = rerendered(text, a_spec(base="debian:trixie-slim"))
    assert reason is None
    assert "FROM debian:trixie-slim" in written
    assert "FROM stale" not in written
    assert written.endswith(USER_TEXT)


def test_the_write_path_refuses_a_file_whose_markers_are_not_a_pair():
    """The refusal every caller of this function is relying on.

    Both callers check `split` themselves before they get here, to put the
    reason in a dialog *before* acting -- which left this branch reachable only
    through the function's own contract, and a mutant that spliced the file
    anyway measured zero. It is checked here because this is the function that
    promises it: anything that writes a Containerfile goes through this one
    call, and the promise is that a file with two opening markers comes back
    unwritten with its line numbers, never guessed at.
    """
    text = f"{MARKER_OPEN}\nFROM a\n{MARKER_OPEN}\nFROM b\n{MARKER_CLOSE}\n"
    written, reason = rerendered(text, a_spec())
    assert written == ""
    assert reason is not None
    assert "1, 3" in reason


def test_the_write_path_adds_a_block_to_a_file_that_has_none():
    written, reason = rerendered(USER_TEXT, a_spec())
    assert reason is None
    assert written.startswith(MARKER_OPEN)
    assert written.endswith(USER_TEXT)


# -- the file a new environment starts with ----------------------------------


def test_a_new_file_is_the_block_above_and_the_hand_written_region_below():
    """The wizard's whole output, and the one rule it inherits from `splice`.

    `new_file` is `splice` with no existing block to find, which is why it is
    one line: where the block goes is a rule with one home, and a new file is
    the degenerate case of adopting a file that has none.
    """
    text = new_file(a_spec())
    assert text.startswith(MARKER_OPEN)
    assert text.index(MARKER_CLOSE) < text.index(NEW_FILE_SKELETON.splitlines()[0])
    assert text.endswith(NEW_FILE_SKELETON)
    assert split(text).block != ""
    # Read back by the same `split` every other recipe goes through, so the
    # blank row `splice` puts between the regions is there and the trailing
    # newline is not -- `split` strips it, and the write path puts it back.
    assert split(text).user_text == f"\n{NEW_FILE_SKELETON.rstrip()}"


def test_the_skeleton_is_comments_so_a_new_environment_builds_unedited():
    # The region below the marker is the hand-written half, and it arrives
    # saying so. If any of it were an instruction, an environment created and
    # built without being edited would fail on the reader's first build -- and
    # the wizard's own text promises the opposite.
    assert [
        line for line in NEW_FILE_SKELETON.splitlines() if line and not line.startswith("#")
    ] == []
    assert "never edits down here" in NEW_FILE_SKELETON


def test_a_new_file_is_rendered_from_the_spec_like_any_other_block():
    text = new_file(a_spec(base="ubuntu:24.04", apt_packages=["nodejs"]), uid=1234, gid=5678)
    assert "FROM ubuntu:24.04" in text
    assert "nodejs" in text
    assert "1234" in text and "5678" in text


# -- is this a Containerfile at all? -----------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "FROM debian:trixie-slim\n",
        "  from debian:trixie-slim\n",
        "FROM debian:trixie-slim AS build\n",
        "# a note\nRUN echo hi\nFROM debian:trixie-slim\n",
    ],
)
def test_a_from_anywhere_counts_as_one(text):
    """One spelling of what a `FROM` line is, for both callers of it.

    `has_from` asks "is this a Containerfile at all" and
    `from_lines_outside_block` asks "whose `FROM` is this": two different
    questions off one pattern, so they cannot come to disagree about the same
    line.
    """
    assert has_from(text)


@pytest.mark.parametrize(
    "text",
    ["", "   \n", "# I would install rust here\n", "RUN echo FROM\n", "FROMAGE\n"],
)
def test_text_with_no_from_instruction_is_not_a_containerfile(text):
    """`RUN echo FROM` is the one worth the row: a word, not an instruction.

    It is also the realistic failure -- an agent that wrote about a recipe
    instead of writing one, in prose that happens to name the instruction.
    """
    assert not has_from(text)


def test_the_block_counts_as_the_files_from():
    """Which is why `has_from` looks inside the block too.

    A revision that kept devpods' markers and wrote nothing of its own below
    them is a complete Containerfile, and refusing it for having no `FROM`
    would refuse the shape the brief asks for.
    """
    only_the_block = splice("", render(a_spec()))
    assert has_from(only_the_block)
    assert from_lines_outside_block(only_the_block) == []
