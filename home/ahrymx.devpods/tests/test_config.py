"""`devpods.toml`, and the bash `devpods.conf` it replaced.

The conf was shell and got `source`d at launch, which is the whole reason for
the format change: a file the launcher EXECUTES cannot be edited by a program
without the program deciding what a conditional means. So the legacy reader
never sources, never evals, and substitutes exactly three things -- `~`,
`$HOME`, `$CONTAINER_USERNAME`. Anything else makes that line unmigratable, and
it is reported with its literal text rather than guessed at.

What this file is defending:

* **Nothing is silently dropped.** A line the reader did not recognise is
  listed; a mount it refused to expand is listed. The migration dialog shows
  both, and an empty report has to mean the file was fully understood.
* **A toml mount means the same thing as a conf mount.** The shipped example
  documents `$HOME/.ssh` as a source, and a toml path that reached podman
  literally would mount a freshly-created directory called `$HOME`. The legacy
  reader always expanded; `read_spec`'s toml branch had to learn to.
* **The conf is renamed, never removed.** It is the user's file, it may hold
  lines reported as unmigratable, and anything else on the machine that sources
  it stops finding it either way.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. **Re-measured in Phase 2**, which gave this module two pages of
readers, and again at the end of Phase 3: every count below is against that
baseline of **431 passing, 0 failing** -- the suite less `test_installer.py`,
which no mutant in a Python file can reach. Phase 4 took the suite to 475 and
re-measured only the rows it added.

    config.py: a devpods.toml no longer wins over a conf               23 failures
    config.py: $CONTAINER_USERNAME removed from the safe list           5
    config.py: _expand_spec_mounts not called from read_spec            4
    config.py: _UNSAFE stops matching an unknown $VAR                   4
    config.py: a refused mount dropped instead of marked                2
    config.py: an unrecognised line silently ignored                    2
    config.py: migrate_legacy removes the conf instead of renaming it   2
    config.py: a saved mount is written expanded                        2
    config.py: AUTO_MOUNT_CREDENTIALS read as a truthy string           1
    config.py: _UNSAFE stops matching $(...)                            1
    config.py: the continuation join never closes its parens            1

The wizard added one row, measured against the suite it took to **516**:

    config.py: the toml text arrives without its header                 3

Twenty-three for the precedence is not one assertion repeated: every test that
reads a spec out of a directory holding both files is reading the toml because
the conf lost, and as of Phase 2 that includes every Containerfile- and
Mounts-page test, each of which writes a toml the reader then has to prefer.
That is the number that says the compatibility reader cannot quietly take over
from the format that replaced it. It was six in Phase 1, which is the clearest
evidence here that a count is a fact about a suite at a moment rather than a
property of a mutant.

**Two for the expanded save** is a defect this file found before any page could
use it. `_expand_spec_mounts` overwrote `Mount.source`, so `spec_to_document`
wrote what the mount meant on *this* machine: the Mounts page's first save
would have replaced somebody's `$HOME/.ssh` with `/home/you/.ssh`, in a file
whose own shipped example documents the `$HOME` form. The fix was
`resolved_source`/`resolved_target` beside the written answers rather than over
them, and the two failures are the two sides of it -- the round trip here, and
`test_ui_mounts.py` asserting that a page write preserves a mount it is not
touching.

**Round 5's five** are the migration that replaced tool sets. The four named
bundles are gone from the program; a `devpods.toml` that still lists them is
read as the packages they stood for. Measured against **623**.

    config.py: a tools key is ignored rather than expanded            5 failures
    config.py: the named packages go behind the file's own list       3
    config.py: a tools key that is not a list is walked anyway        1
    config.py: a package named twice is listed twice                  1
    config.py: a name that was never a set is kept as a package       1

Five for ignoring the key is the reason the round is a migration and not a
deletion: two of those failures are this file's round trip, and the other three
are the block. `packages_for` put the sets' packages in front of the file's own
list, so the expansion has to as well -- the three for the order are the
promise that a file written before this round renders the **same block** after
it, byte for byte, rather than a block with the same packages in a new order.
A diff per environment is what a silent migration is supposed to avoid.

The two narrow ones are both about what the expansion is allowed to invent. A
set name devpods never had installed nothing before, so keeping it as a package
name would turn a typo in an old file into an apt failure the file never had;
and a package named by a set *and* listed by hand was installed once, because
`packages_for` deduplicated. The wrong-type row is the guard that makes
`tools = 5` a key that is left alone rather than a `TypeError` with an
environment behind it -- a string would be walked a character at a time and
come to nothing either way, which is why the test asserts both.

No mutant in this file measured zero.

**Round 8's two** are the container home's answer, measured against **834**.

    models.py: the home is on by default                      7 failures
    config.py: the home answer is written only when it is on  2

The default is the row that reaches furthest, and the spread is the point: a
`persist_home` that defaulted to ON would mount a directory over the home of
every environment that has never been asked, so the seven failures are in three
files -- this one's round trip, the plan's mount list, and the Mounts page,
which would draw a card about a home nobody turned on. The default is the
answer that changes nothing about an existing launch.

Writing the key only when it is true measures two because the file is the
record: the Mounts page's toggle reads the state back out of it, and an answer
that is absent when it is `false` reads as a question nobody was asked.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devpods.core.config import (
    RETIRED_TOOL_SETS,
    expand_retired_tool_sets,
    migrate_legacy,
    read_legacy,
    read_spec,
    spec_to_document,
    spec_to_toml,
    write_spec,
)
from devpods.core.containerfile import ALWAYS_INSTALL, packages_for
from devpods.core.models import EnvironmentSpec, Mount

CONF = """\
# devpods environment configuration
CONTAINER_USERNAME="dev"
AUTO_MOUNT_CREDENTIALS="true"
EXTRA_MOUNTS+=("-v" "$HOME/.ssh:/home/${CONTAINER_USERNAME}/.ssh:ro")
EXTRA_MOUNTS+=("-v" "/srv/data:/data:z")
"""


def write(path: Path, name: str, text: str) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    target = path / name
    target.write_text(text, encoding="utf-8")
    return target


# -- devpods.toml ------------------------------------------------------------


def test_a_spec_round_trips_through_the_file(tmp_path):
    spec = EnvironmentSpec(
        container_user="dev",
        auto_mount_credentials=False,
        aliases=False,
        claude_accounts=["gm", "ol"],
        base="debian:trixie-slim",
        apt_packages=["build-essential", "ripgrep"],
        mounts=[Mount(source="/srv/data", target="/data", options="ro")],
    )
    assert write_spec(tmp_path, spec).ok
    back, source = read_spec(tmp_path)
    assert source == "toml"
    assert back.container_user == "dev"
    assert back.auto_mount_credentials is False
    assert back.aliases is False
    assert back.claude_accounts == ["gm", "ol"]
    assert back.apt_packages == ["build-essential", "ripgrep"]
    assert [m.spec for m in back.mounts] == ["/srv/data:/data:ro"]
    assert back.persist_home is False


def test_the_written_file_says_what_wrote_it(tmp_path):
    # A devpods.toml found on a machine a year from now has to name the program
    # that reads it; the header is the only thing that can.
    write_spec(tmp_path, EnvironmentSpec())
    text = (tmp_path / "devpods.toml").read_text(encoding="utf-8")
    assert text.startswith("#")
    assert "devpods" in text.splitlines()[0]


def test_a_spec_with_no_mounts_writes_no_mounts_table(tmp_path):
    write_spec(tmp_path, EnvironmentSpec())
    assert "mounts" not in spec_to_document(EnvironmentSpec())
    assert "[[mounts]]" not in (tmp_path / "devpods.toml").read_text(encoding="utf-8")


def test_a_toml_mount_is_expanded_like_a_conf_one(tmp_path):
    # Without this a documented `$HOME/.ssh` reaches podman literally and
    # podman creates a host directory called `$HOME`.
    write(tmp_path, "devpods.toml", """\
container_user = "dev"
[[mounts]]
source = "$HOME/.ssh"
target = "/home/$CONTAINER_USERNAME/.ssh"
options = "ro"
""")
    spec, source = read_spec(tmp_path)
    assert source == "toml"
    mount = spec.mounts[0]
    # What reaches podman is expanded...
    assert mount.spec == f"{Path.home()}/.ssh:/home/dev/.ssh:ro"
    assert mount.host_path == f"{Path.home()}/.ssh"
    assert mount.container_path == "/home/dev/.ssh"
    # ...and what the file said is still what the file said, which is what
    # makes a save from the Mounts page put `$HOME` back rather than this
    # machine's home directory.
    assert mount.source == "$HOME/.ssh"
    assert mount.target == "/home/$CONTAINER_USERNAME/.ssh"
    assert mount.unusable is False


def test_a_spec_read_and_written_back_is_the_same_file(tmp_path):
    # The round trip the Mounts page depends on: every change there is a write
    # of the whole spec, so an expansion that happened on the way in would be
    # saved over the text the person wrote. Asserted on the document rather
    # than the bytes, because the header and key order are tomli-w's business.
    body = """\
container_user = "dev"
[[mounts]]
source = "$HOME/.ssh"
target = "/home/$CONTAINER_USERNAME/.ssh"
options = "z,ro"
label = "ssh keys"
"""
    write(tmp_path, "devpods.toml", body)
    spec, _ = read_spec(tmp_path)
    write_spec(tmp_path, spec)
    again, _ = read_spec(tmp_path)
    assert spec_to_document(again) == spec_to_document(spec)
    assert "$HOME/.ssh" in (tmp_path / "devpods.toml").read_text(encoding="utf-8")
    assert again.mounts[0].label == "ssh keys"


def test_a_toml_mount_devpods_will_not_expand_is_kept_and_marked(tmp_path):
    # Kept rather than dropped: the person wrote it on purpose and needs to be
    # told which one will not run, not to find it missing.
    write(tmp_path, "devpods.toml", """\
[[mounts]]
source = "$PROJECT_ROOT/src"
target = "/src"
""")
    spec, _ = read_spec(tmp_path)
    assert len(spec.mounts) == 1
    assert spec.mounts[0].unusable is True
    assert "$HOME" in spec.mounts[0].reason
    assert spec.mounts[0].source == "$PROJECT_ROOT/src"  # literal, for display


def test_an_unreadable_toml_is_the_defaults_and_no_source(tmp_path):
    write(tmp_path, "devpods.toml", "this is not toml {{{")
    spec, source = read_spec(tmp_path)
    assert source == ""
    assert spec == EnvironmentSpec()


def test_an_environment_with_no_config_is_the_defaults(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    spec, source = read_spec(tmp_path)
    assert source == ""
    assert spec.base == EnvironmentSpec().base


# -- a file that still names tool sets ---------------------------------------


def test_a_tools_key_arrives_as_the_packages_it_named(tmp_path):
    """Expanded, not ignored. Dropping it changes an image somebody is using.

    Named sets were a second way to ask for packages beside `apt_packages`,
    and two controls for one question is a card nobody can answer -- so the
    sets went. What they stood for did not: a file that has had `python` in it
    for months must keep installing `python3` the next time it is built, and
    the only place that can be arranged is the read.
    """
    write(tmp_path, "devpods.toml", 'tools = ["python"]\napt_packages = ["jq"]\n')
    spec, source = read_spec(tmp_path)
    assert source == "toml"
    assert spec.apt_packages == ["python3", "python3-venv", "python3-pip", "jq"]


def test_the_expansion_renders_the_block_the_file_rendered_before(tmp_path):
    # The sets' packages go in FRONT of the file's own list, because that is
    # where `packages_for` used to put them. Any other order is a Containerfile
    # that changes the first time it is read by this version, which is the one
    # thing a migration must not do.
    write(tmp_path, "devpods.toml", 'tools = ["build", "search"]\napt_packages = ["jq"]\n')
    spec, _ = read_spec(tmp_path)
    assert packages_for(spec) == [
        *ALWAYS_INSTALL,
        *RETIRED_TOOL_SETS["build"],
        *RETIRED_TOOL_SETS["search"],
        "jq",
    ]


def test_a_package_asked_for_twice_is_listed_once(tmp_path):
    # A file naming `python` and `python3` is an ordinary thing to have written
    # by hand, and a duplicate here becomes a duplicate in the saved list, which
    # is a file that looks like devpods made a mistake.
    write(tmp_path, "devpods.toml", 'tools = ["python"]\napt_packages = ["python3"]\n')
    spec, _ = read_spec(tmp_path)
    assert spec.apt_packages.count("python3") == 1


def test_a_name_that_was_never_a_tool_set_is_dropped(tmp_path):
    # `pyhton` installed nothing when sets were real -- `packages_for` looked
    # it up and got nothing back -- so dropping it now loses nothing. It is not
    # a package name either: taking it literally would be devpods inventing an
    # apt package out of somebody's typo.
    write(tmp_path, "devpods.toml", 'tools = ["pyhton"]\napt_packages = ["jq"]\n')
    spec, _ = read_spec(tmp_path)
    assert spec.apt_packages == ["jq"]


@pytest.mark.parametrize("written", ['tools = "python"', "tools = 5"])
def test_a_tools_key_that_is_not_a_list_is_left_alone(tmp_path, written):
    # Hand-written files are the reason this reader exists at all, and
    # `tools = "python"` must not be the thing that stops an environment being
    # read. The packages that are there are still the packages. The number is
    # the case that says the guard is a guard: a string would be walked a
    # character at a time and come to nothing, an integer cannot be walked at
    # all, and the one that raises is the one nobody would write on purpose.
    write(tmp_path, "devpods.toml", f"{written}\napt_packages = [\"jq\"]\n")
    spec, _ = read_spec(tmp_path)
    assert spec.apt_packages == ["jq"]


def test_the_key_is_gone_from_a_file_that_gets_saved(tmp_path):
    # The expansion is of the document, not of the file: the key sits on disk
    # until something writes the environment. A save that kept it would expand
    # the same packages again on the next read, and twice over is how a list
    # grows a copy of itself.
    write(tmp_path, "devpods.toml", 'tools = ["search"]\n')
    spec, _ = read_spec(tmp_path)
    assert write_spec(tmp_path, spec).ok
    text = (tmp_path / "devpods.toml").read_text(encoding="utf-8")
    assert "tools" not in text
    assert "ripgrep" in text


def test_nothing_writes_a_tools_key():
    # The other half, at the one place a document is built: a spec has no
    # `tools` attribute to write, and the document says so rather than this
    # being true only of the files the tests happen to look at.
    assert "tools" not in spec_to_document(EnvironmentSpec())
    assert not hasattr(EnvironmentSpec(), "tools")


def test_the_expansion_is_a_function_of_the_document_alone():
    # Called at the read, but it is the document that decides -- so it can be
    # asked directly, which is what the page and the window both rely on.
    assert expand_retired_tool_sets({"tools": ["node"]})["apt_packages"] == ["nodejs", "npm"]
    assert expand_retired_tool_sets({"apt_packages": ["jq"]}) == {"apt_packages": ["jq"]}


# -- the legacy conf ---------------------------------------------------------


def test_the_shipped_conf_example_is_read_in_full(tmp_path):
    conf = write(tmp_path, "devpods.conf", CONF)
    read = read_legacy(conf)
    assert read.clean, (read.unmigratable, read.unrecognised)
    assert read.spec.container_user == "dev"
    assert read.spec.auto_mount_credentials is True
    assert [m.spec for m in read.spec.mounts] == [
        f"{Path.home()}/.ssh:/home/dev/.ssh:ro",
        "/srv/data:/data:z",
    ]


def test_the_real_shipped_example_parses_cleanly():
    # The file install.sh ships as templates/devpods.conf.legacy.example. If it
    # documents a shape the reader cannot read, the example is the bug.
    example = Path(__file__).parent.parent / "devpods" / "templates" / "devpods.conf.legacy.example"
    read = read_legacy(example)
    assert read.unmigratable == []
    assert read.unrecognised == []


def test_auto_mount_credentials_false_is_the_only_false(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'AUTO_MOUNT_CREDENTIALS="false"\n')
    assert read_legacy(conf).spec.auto_mount_credentials is False


def test_auto_mount_credentials_anything_else_is_true(tmp_path):
    # "true", "yes", "1" -- the bash version tested against the string "false"
    # and nothing else, and changing that now would turn mounts off for someone.
    for value in ("true", "yes", "1"):
        conf = write(tmp_path, "devpods.conf", f'AUTO_MOUNT_CREDENTIALS="{value}"\n')
        assert read_legacy(conf).spec.auto_mount_credentials is True


def test_a_mount_with_an_unknown_variable_is_reported_not_guessed(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=("-v" "$PROJECTS/x:/x:z")\n')
    read = read_legacy(conf)
    assert read.spec.mounts == []
    assert read.unmigratable == ['EXTRA_MOUNTS+=("-v" "$PROJECTS/x:/x:z")']
    assert read.clean is False


def test_a_command_substitution_is_reported_not_run(tmp_path):
    # The one thing sourcing the file would have done that reading it must not.
    for rhs in ('"$(pwd)/x:/x:z"', '"`pwd`/x:/x:z"'):
        conf = write(tmp_path, "devpods.conf", f"EXTRA_MOUNTS+=(\"-v\" {rhs})\n")
        read = read_legacy(conf)
        assert read.spec.mounts == []
        assert len(read.unmigratable) == 1


def test_a_line_nobody_thought_about_is_listed(tmp_path):
    # A conditional, a function, an export of something else: all unrecognised,
    # because a conf line that vanishes quietly is the failure mode of a reader
    # that is not a shell.
    conf = write(tmp_path, "devpods.conf", 'if [ -d /opt ]; then echo hi; fi\n')
    read = read_legacy(conf)
    assert read.unrecognised == ['if [ -d /opt ]; then echo hi; fi']


def test_an_unknown_assignment_is_listed_too(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_PORTS+=("-p" "8080:8080")\n')
    assert read_legacy(conf).unrecognised == ['EXTRA_PORTS+=("-p" "8080:8080")']


def test_a_mount_array_may_span_lines(tmp_path):
    # bash arrays wrap, and a reader that matched line by line would see two
    # halves and recognise neither.
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=(\n  "-v"\n  "/a:/b:z"\n)\n')
    read = read_legacy(conf)
    assert [m.spec for m in read.spec.mounts] == ["/a:/b:z"]
    assert read.clean


def test_an_unterminated_array_is_reported(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=(\n  "-v" "/a:/b:z"\n')
    read = read_legacy(conf)
    assert read.unrecognised  # the pending join, named rather than swallowed


def test_a_two_part_mount_has_no_options(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=("-v" "/a:/b")\n')
    mount = read_legacy(conf).spec.mounts[0]
    assert mount.options == ""
    assert mount.spec == "/a:/b"


def test_a_four_part_mount_is_not_a_mount(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=("-v" "/a:/b:z:extra")\n')
    read = read_legacy(conf)
    assert read.spec.mounts == []
    assert read.unrecognised


def test_a_tilde_source_is_expanded(tmp_path):
    conf = write(tmp_path, "devpods.conf", 'EXTRA_MOUNTS+=("-v" "~/.config:/c:z")\n')
    mount = read_legacy(conf).spec.mounts[0]
    assert mount.host_path == f"{Path.home()}/.config"
    # Kept as written, because the toml it migrates into expands `~` itself and
    # a migrated file that holds one machine's home directory is a migration
    # that cannot be copied anywhere.
    assert mount.source == "~/.config"


def test_container_username_in_a_mount_before_it_is_known_is_refused(tmp_path):
    # The order the file is read in is the order bash would have expanded it:
    # a reader that substituted a value it had not reached yet would be
    # inventing the path.
    conf = write(tmp_path, "devpods.conf",
                 'EXTRA_MOUNTS+=("-v" "/a:/home/${CONTAINER_USERNAME}/a:z")\n'
                 'CONTAINER_USERNAME="dev"\n')
    read = read_legacy(conf)
    assert read.spec.mounts == []
    assert len(read.unmigratable) == 1


def test_a_conf_that_cannot_be_read_says_so(tmp_path):
    read = read_legacy(tmp_path / "nothing-here.conf")
    assert read.unrecognised
    assert "could not be read" in read.unrecognised[0]


def test_read_spec_falls_back_to_the_conf(tmp_path):
    write(tmp_path, "devpods.conf", CONF)
    spec, source = read_spec(tmp_path)
    assert source == "legacy"
    assert spec.container_user == "dev"


def test_a_toml_wins_over_a_conf(tmp_path):
    # The migration renames the conf, so a machine holding both un-renamed is
    # one where the user wrote the toml by hand.
    write(tmp_path, "devpods.conf", CONF)
    write(tmp_path, "devpods.toml", 'container_user = "written-by-hand"\n')
    spec, source = read_spec(tmp_path)
    assert source == "toml"
    assert spec.container_user == "written-by-hand"


# -- migration ---------------------------------------------------------------


def test_migration_writes_the_toml_and_renames_the_conf(tmp_path):
    write(tmp_path, "devpods.conf", CONF)
    outcome = migrate_legacy(tmp_path)
    assert outcome.ok, outcome.detail
    assert (tmp_path / "devpods.toml").is_file()
    assert not (tmp_path / "devpods.conf").exists()
    assert (tmp_path / "devpods.conf.migrated").is_file()
    # Renamed, not rewritten: the user's own file, byte for byte.
    assert (tmp_path / "devpods.conf.migrated").read_text(encoding="utf-8") == CONF


def test_migration_says_how_much_was_left_behind(tmp_path):
    write(tmp_path, "devpods.conf", CONF + 'EXTRA_MOUNTS+=("-v" "$X/y:/y:z")\n')
    outcome = migrate_legacy(tmp_path)
    assert outcome.ok
    assert outcome.detail is not None
    assert "1 line(s)" in outcome.detail
    assert "devpods.conf.migrated" in outcome.detail


def test_a_clean_migration_has_nothing_to_report(tmp_path):
    write(tmp_path, "devpods.conf", CONF)
    assert migrate_legacy(tmp_path).detail is None


def test_migrating_nothing_is_refused_by_name(tmp_path):
    outcome = migrate_legacy(tmp_path)
    assert not outcome.ok
    assert "devpods.conf" in outcome.message


# -- the text, without a directory to put it in ------------------------------


def test_the_toml_text_is_the_same_text_write_spec_writes(tmp_path):
    """One serialiser, two callers.

    The wizard has answers and no directory yet -- `create_environment` takes
    the file as text -- so the text had to come out from under `write_spec`.
    This is the assertion that keeps the two from drifting: a new
    environment's toml is the file an edited environment gets, header and all.
    """
    spec = EnvironmentSpec(
        container_user="dev",
        base="ubuntu:24.04",
        apt_packages=["python3"],
        mounts=[Mount(source="$HOME/code", target="/code", options="z")],
    )
    write_spec(tmp_path, spec)
    assert (tmp_path / "devpods.toml").read_text(encoding="utf-8") == spec_to_toml(spec)


def test_the_text_carries_the_header_that_says_what_wrote_it():
    # The header's absence is how a hand-written toml is told from devpods' at
    # a glance, so a file created by the wizard has to have it too.
    text = spec_to_toml(EnvironmentSpec())
    assert text.startswith("# devpods environment configuration.")
    assert "devpods.conf" in text


def test_the_text_reads_back_as_the_spec_it_was_written_from(tmp_path):
    spec = EnvironmentSpec(base="ubuntu:24.04", apt_packages=["nodejs", "jq"])
    (tmp_path / "devpods.toml").write_text(spec_to_toml(spec), encoding="utf-8")
    read, source = read_spec(tmp_path)
    assert source == "toml"
    assert (read.base, read.apt_packages) == ("ubuntu:24.04", ["nodejs", "jq"])


def test_the_home_answer_is_written_whether_it_is_on_or_off(tmp_path):
    """Always, like `auto_mount_credentials` and unlike `mounts`.

    One answer with two states, not a list that can be absent: a file naming
    the key only when it is on reads as a file where nobody was ever asked, and
    the Mounts page's toggle would have nothing to show the state of.
    """
    for answer in (True, False):
        spec = EnvironmentSpec(container_user="dev", persist_home=answer)
        assert write_spec(tmp_path, spec).ok
        text = (tmp_path / "devpods.toml").read_text(encoding="utf-8")
        assert f"persist_home = {str(answer).lower()}" in text
        back, _ = read_spec(tmp_path)
        assert back.persist_home is answer


def test_a_file_written_before_the_home_existed_reads_as_off(tmp_path):
    """Every toml on disk today has no `persist_home`, and has to keep working.

    The default is the one that changes nothing about a launch, which is also
    why it is off rather than on: mounting a home over the one the image made
    hides the shell config the image put there.
    """
    (tmp_path / "devpods.toml").write_text(
        'container_user = "dev"\nbase = "debian:trixie-slim"\n', encoding="utf-8"
    )
    back, source = read_spec(tmp_path)
    assert source == "toml"
    assert back.persist_home is False
