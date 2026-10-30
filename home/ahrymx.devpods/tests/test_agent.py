"""The agent environment's own recipe, its brief, and the drop contract.

`core/agent.py` is pure the way `core/containerfile.py` is: no subprocess, no
writes, no environment reads. So everything the feature *promises* can be
asserted here, without podman and without a session -- which matters, because
the one thing the suite can never run is a session.

Three things carry the feature and each has its own section below:

* **The recipe.** devpods writes the whole file for its own environment, top
  and bottom, and it is the only recipe where that is true. The bottom half
  installs the CLI as root and switches back, because the generated block ends
  unprivileged -- a tail that forgot either half is a build failure on the one
  environment nobody hand-edits.
* **The brief.** The only thing devpods says to the agent, so what it leaves out
  is what the agent will get wrong. Four sentences are load-bearing: the roots
  are read-only, there is one output path, the markers are devpods', and there
  is no podman in there.
* **What comes back.** `applied_recipe` is the gate, and its whole job is to
  delegate: devpods' block is re-rendered over whatever a session wrote, so a
  revision cannot change the base image by writing a different `FROM` into the
  region devpods owns.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **769 passing, 0 failing**
-- the suite less `test_installer.py`, which no mutant in a Python file can
reach.

    agent.py: a revision is taken as written, not re-rendered   8 failures
    agent.py: the CLI install line is dropped entirely          6 (777)
    agent.py: the reserved name is not refused at all           6
    agent.py: a revision with no FROM at all is accepted        5
    agent.py: the recipe is concatenated, so the tail is first  4
    agent.py: is_agent_env stops matching case-insensitively    3
    agent.py: an empty revision is not refused                  3
    agent.py: the tail never switches back from root            2
    agent.py: the CLI goes in above the node fetch              2 (777)
    agent.py: the tail does not take root first                 2
    agent.py: agent_spec is a module constant                   1
    agent.py: node is taken from apt again                      1 (777)
    agent.py: the install stops allowing the package's script  1 (779)
    agent.py: the build does not check that the CLI runs       1 (779)
    agent.py: the node major drops under the engine declared    1 (777)
    agent.py: the tail is not raw, so the fetch joins up        1 (777)
    containerfile.py: ALWAYS_INSTALL loses curl                 1 (777)
    agent.py: the brief does not say the roots are read-only    1
    agent.py: the brief drops the no-second-FROM rule           1
    agent.py: the brief does not say there is no podman in here 1
    agent.py: the brief does not quote the block it protects    1
    agent.py: the brief is the same for a new environment       1
    agent.py (core): ordinary keeps devpods' own                 4 (308)
    agent.py (core): pinned keeps the file's base                2 (308)
    agent.py (core): agent_recipe renders the unpinned spec      1 (308)

**The eight is the right shape for this module.** `a revision is taken as
written` is the one mistake the whole feature would be a hole without, and it
is seen from four suites at once -- here, the service, the page and the
wizard's AI route -- because every door onto the drop goes through the same
call. A row at 8 for one `return` is the measurement saying so.

**The six for the reserved name is a door, not a refusal.** Dropping it does
not merely let a reader take the name: the wizard then creates
`devpods-agent` as an ordinary environment, and the Agent page's Create finds
it already there and leaves it alone -- so devpods' own environment would be
whatever somebody else wrote, with devpods' own name on it.

**The brief's rows are all 1, and that is what they are worth.** Each sentence
has exactly one test that reads it, because a brief is prose: there is nothing
else in the program that can disagree with it. They are measured anyway, and
the measurement is the only thing standing between a contract and a comment --
the no-podman paragraph especially, which exists because a capable agent asked
to write a recipe will otherwise try to build it, find nothing, and report
success.

**The equivalent mutant that used to sit at zero has gone with its code.**
`agent_spec` once passed `apt_packages=list(AGENT_PACKAGES)`, and sharing that
list measured 0 -- pydantic validates a list and keeps a copy, so appending to
`spec.apt_packages` could never reach the module's. The spec asks for no
packages at all now, so the row is not a zero worth keeping but a row about
code that is not here; `agent_spec is a module constant` is the spelling of
that mistake the suite can still see, and it is the row that stayed.

**The node rows are small on purpose, and one of them is the only guard there
is.** Nothing in the package can tell that node 20 is too old for the CLI: the
image builds, npm prints `EBADENGINE` and carries on, and the failure is a
runtime one on a machine this suite never reaches. `the node major drops under
the engine declared` is a test reading a number against a floor, which is a
weak thing to measure and the strongest thing available -- the alternative is
finding out from a session that will not start.

**`the tail is not raw, so the fetch joins up` is a bug that happened.** The
constant was first written as a plain f-string, where a trailing backslash is
Python's own line continuation: the `RUN` arrived as one long line with every
backslash eaten, which still looks like a Containerfile and still builds.
The row is here because the diff of that mistake is invisible.

The rows marked `(308)` were measured in the devpods-agent restriction round
against the six files that import what they mutate (`test_agent`,
`test_agent_service`, `test_ui_agent`, `test_ui_containerfile`,
`test_ui_launch`, `test_ui_mounts`: 308 passing, under xdist).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from devpods.core.agent import (
    AGENT_CLI,
    AGENT_CLI_PACKAGE,
    AGENT_ENV_NAME,
    AGENT_NODE_MAJOR,
    DROP_RECIPE,
    ENVS_TARGET,
    OUT_TARGET,
    SessionBrief,
    agent_recipe,
    agent_spec,
    applied_recipe,
    brief_text,
    drop_recipe,
    is_agent_env,
    reserved_name_problem,
    stray_from_lines,
)
from devpods.core.containerfile import (
    DEFAULT_BASE_IMAGE,
    MARKER_CLOSE,
    MARKER_OPEN,
    packages_for,
    render,
    split,
)
from devpods.core.models import EnvironmentSpec


@pytest.fixture
def spec() -> EnvironmentSpec:
    return agent_spec()


# -- the reserved name -------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["devpods-agent", "DevPods-Agent", "DEVPODS-AGENT", "  devpods-agent  "],
)
def test_the_reserved_name_is_recognised_however_it_is_cased(name):
    """Case-insensitively, because `DiscoveryService.resolve` is.

    If `DevPods-Agent` resolves to devpods' own directory then it has to be
    refused as devpods' own directory, or the refusal is one a reader walks
    around by holding shift.
    """
    assert is_agent_env(name)
    assert reserved_name_problem(name) is not None


@pytest.mark.parametrize("name", ["devpods", "agent", "devpods-agents", "my-agent", ""])
def test_everything_else_is_an_ordinary_name(name):
    assert not is_agent_env(name)
    assert reserved_name_problem(name) is None


def test_the_refusal_says_where_the_environment_comes_from_instead():
    """A refusal is a named reason AND the next thing to do.

    Also short enough for a card: the house rule is 100 source characters, and
    this one is drawn in the wizard's error line.
    """
    problem = reserved_name_problem(AGENT_ENV_NAME)
    assert problem is not None
    assert AGENT_ENV_NAME in problem
    assert "Agent page" in problem
    assert len(problem) <= 100


# -- the spec ----------------------------------------------------------------


def test_the_agent_asks_apt_for_nothing_of_its_own(spec):
    """Node does NOT come from apt, and the EBADENGINE warning is why.

    Debian trixie ships node 20.19.2 and `@anthropic-ai/claude-code` declares
    `engines: node >=22`, so apt's node installs the CLI with a warning and
    then runs it on a runtime the package says is unsupported. Measured on a
    real build on 2026-10-24. The tail fetches node instead, so there is
    nothing left for `apt_packages` to carry.
    """
    assert spec.apt_packages == []
    assert "nodejs" not in render(spec)


def test_the_recipe_can_fetch_with_what_every_block_already_installs(spec):
    """The tail's one dependency on the block above it, pinned here.

    `curl` and `ca-certificates` come from `ALWAYS_INSTALL`, which is why the
    tail asks for neither. Trimming that tuple would break this recipe and
    nothing else in the package, so the coupling is asserted where it is
    relied on rather than left to be discovered by a failed build.
    """
    packages = packages_for(spec)
    assert "curl" in packages
    assert "ca-certificates" in packages


def test_the_agent_spec_is_a_fresh_record_each_time():
    """Not a module constant, because the list in it is mutable.

    One shared record is one object every caller could append to, and the one
    that did would change what every later build installs.
    """
    first, second = agent_spec(), agent_spec()
    assert first is not second
    first.apt_packages.append("cowsay")
    first.base = "debian:bookworm-slim"
    assert "cowsay" not in agent_spec().apt_packages
    assert agent_spec().base == DEFAULT_BASE_IMAGE


def test_the_agent_runs_as_a_user_and_mounts_credentials(spec):
    """Both are required for the session to be worth starting.

    No container user means `plan.session_mounts` has no `/home/<user>` to aim
    the sign-in at; credentials off would mean signing in on every run.
    """
    assert spec.container_user
    assert spec.auto_mount_credentials
    assert spec.base == DEFAULT_BASE_IMAGE


# -- the recipe --------------------------------------------------------------


def test_the_agent_recipe_is_one_well_formed_block_with_from_first(spec):
    """The same shape every devpods recipe has, by the same `splice`.

    `FROM` first is not a preference: a Containerfile whose first instruction
    is not `FROM` does not build, which is why `splice` owns that decision and
    this recipe goes through it rather than concatenating.
    """
    text = agent_recipe(spec, uid=1000, gid=1000)
    found = split(text)
    assert found.ok
    assert found.has_block
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines[0] == MARKER_OPEN
    assert text.index("FROM ") < text.index(MARKER_CLOSE)


def test_the_agent_recipe_installs_the_cli_below_the_closing_marker(spec):
    """devpods' own lines go in the half devpods tells everyone else is theirs.

    The one recipe where that is true, and the only reason it is allowed: this
    environment is devpods', so the comment at the top of the tail says so.
    """
    text = agent_recipe(spec, uid=1000, gid=1000)
    below = text.split(MARKER_CLOSE, 1)[1]
    assert AGENT_CLI_PACKAGE in below
    assert "npm install -g" in below


def test_the_tail_fetches_a_node_new_enough_for_the_cli(spec):
    """The pinned line, and the floor it may not go under.

    `@anthropic-ai/claude-code` declares `engines: node >=22`. apt cannot meet
    that on trixie, which is why the tail fetches node at all, so a major
    below 22 here would put the image back where the EBADENGINE warning came
    from -- with the fetch still in place to say it had been thought about.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    assert int(AGENT_NODE_MAJOR) >= 22
    # The constant reaches the URL through the ARG, so both halves are pinned:
    # a major that only reached the ARG would download whatever `$NODE_MAJOR`
    # happened to be empty against.
    assert f"ARG NODE_MAJOR={AGENT_NODE_MAJOR}" in below
    assert "nodejs.org/dist/latest-v$NODE_MAJOR.x" in below
    # The checksum comes from the same listing the filename did: it catches a
    # truncated download, which is the failure a long build actually has.
    assert "sha256sum -c -" in below


def test_the_install_allows_the_one_script_it_needs(spec):
    """The postinstall is what puts the real binary in place.

    The published wrapper ships a 500-byte placeholder at `bin/claude.exe`, and
    the package's own postinstall replaces it with the native binary for the
    platform. npm 11 runs it and warns that it is not covered by an
    allow-list; a version that enforced that warning would leave the
    placeholder, which exits 1 saying the binary is not installed. Naming the
    package is how this image keeps working through that change.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    assert f"--allow-scripts={AGENT_CLI_PACKAGE}" in below


def test_the_build_proves_the_cli_runs(spec):
    """A build that cannot run `claude` is a failed build, not a bad session.

    By the bare name, because that is what `plan.session_argv` hands the
    container: the check and the session do the same lookup. Without it the
    one thing this image is for is first tried on the far side of a suspend,
    with the terminal already handed over.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    assert f"{AGENT_CLI} --version" in below
    assert below.index("npm install -g") < below.index(f"{AGENT_CLI} --version")


def test_node_is_installed_before_the_cli_that_runs_on_it(spec):
    """Order, not just presence: `npm` is the node that was just unpacked.

    The tarball puts npm in `/usr/local/bin`, which precedes `/usr/bin` on the
    default path. Installing the CLI first would run it through apt's npm --
    or through none at all, since apt's node is no longer asked for.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    assert below.index("nodejs.org") < below.index("npm install -g")


def test_the_fetch_is_one_instruction_and_keeps_its_continuations(spec):
    r"""Every line of the fetch but its last ends in a backslash.

    A Containerfile is shell: the `RUN` is one instruction spread over lines,
    and `\` is what spreads it. This is here because the constant was written
    as a plain f-string once, where `\` at the end of a line is Python's own
    continuation and was eaten -- leaving a recipe that still looked right in
    a diff. `AGENT_TAIL` is raw now, and this is what says so.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    # The instruction is however many lines it takes to reach one that does not
    # continue -- walked rather than sliced to the next `RUN`, so the comment
    # block between them is not read as part of it.
    run: list[str] = []
    for line in below[below.index("RUN set -eux") :].splitlines():
        run.append(line)
        if not line.endswith("\\"):
            break
    assert len(run) > 5
    assert all(line.endswith("\\") for line in run[:-1])


def test_the_tail_takes_root_and_gives_it_back(spec):
    """Both halves, in that order, and both load-bearing.

    `Containerfile.tmpl` ends on `USER $USERNAME`, so the hand-written region
    starts unprivileged: without `USER root` the global npm install fails the
    build, and without switching back the image RUNS as root -- which is the
    one thing `--userns=keep-id` and the whole uid-matching block exist to
    avoid.
    """
    below = agent_recipe(spec, uid=1000, gid=1000).split(MARKER_CLOSE, 1)[1]
    root_at = below.index("USER root")
    back_at = below.index("USER $USERNAME")
    assert root_at < below.index("npm install -g") < back_at


def test_the_tail_needs_no_substitution_to_name_the_user(spec):
    """`$USERNAME` is still in scope below the markers, so the tail is a constant.

    The ARG is declared inside the generated block and the template is a single
    stage. That is what lets this be a constant beside `NEW_FILE_SKELETON`
    rather than a second template with its own field registry to keep in step.
    """
    text = agent_recipe(spec, uid=1000, gid=1000)
    assert "ARG USERNAME=" in text
    assert text.count("FROM ") == 1
    below = text.split(MARKER_CLOSE, 1)[1]
    assert "$USERNAME" in below
    # Nothing left unexpanded: a stray `{` here would mean the tail went
    # through `.format` somewhere and lost a field.
    assert "{" not in below


# -- the brief ---------------------------------------------------------------


@pytest.fixture
def brief() -> SessionBrief:
    return SessionBrief(
        envs=["env-a", "ENV-B"],
        target="env-a",
        wanted="rust and ripgrep",
        block=render(agent_spec()),
    )


def test_the_brief_says_the_roots_are_read_only(brief):
    """The first thing an agent would otherwise try is editing a recipe in place."""
    text = brief_text(brief)
    assert ENVS_TARGET in text
    assert "read-only" in text


def test_the_brief_names_the_one_output_path(brief):
    """The whole drop contract in one sentence.

    An agent that writes a recipe anywhere else has done the work and devpods
    will never see it: nothing outside `<out>/<env>/Containerfile` is read.
    """
    text = brief_text(brief)
    assert f"{OUT_TARGET}/<environment>/{DROP_RECIPE}" in text


def test_the_brief_says_the_block_is_devpods_and_quotes_it(brief):
    """Both halves: whose it is, and what it currently says.

    Quoted verbatim because the instruction is "write the whole file, markers
    included" -- an agent told that without being shown the block has to invent
    one, and the one it invents is the thing devpods is about to overwrite.
    """
    text = brief_text(brief)
    assert MARKER_OPEN in text
    assert MARKER_CLOSE in text
    assert "re-renders" in text
    assert brief.block in text


def test_the_brief_forbids_a_second_from(brief):
    """The failure that is silent: podman takes the LAST `FROM` as the stage.

    So an agent that adds its own does not get an error -- it gets an image
    built on a base devpods did not choose and still believes it did.
    """
    text = brief_text(brief)
    assert "FROM" in text
    assert "final stage" in text


def test_the_brief_says_there_is_no_podman_in_the_container(brief):
    """The one an agent will otherwise assume its way past.

    A capable agent asked to write a recipe will try to build it, find nothing,
    and -- this is the failure -- may report success anyway. So the brief says
    it cannot, and says who builds it instead.
    """
    text = brief_text(brief)
    assert "no podman" in text
    assert "cannot build" in text.lower()


def test_the_brief_lists_what_the_session_can_see(brief):
    """What is there, so the agent does not have to guess at names."""
    text = brief_text(brief)
    assert "`env-a`" in text
    assert "`ENV-B`" in text


def test_the_brief_carries_what_the_person_typed(brief):
    assert "rust and ripgrep" in brief_text(brief)


def test_a_brief_with_nothing_typed_says_to_ask(brief):
    """Rather than an empty quote, which reads as a request for nothing."""
    text = brief_text(brief.model_copy(update={"wanted": "   "}))
    assert "ask" in text


def test_a_brief_for_a_new_environment_says_it_does_not_exist_yet(brief):
    """The two cases read differently and want different work.

    A revision starts from a recipe that is there; a new environment starts
    from nothing, and an agent told to "read the existing one" would go looking
    for a directory that is not in the list.
    """
    existing = brief_text(brief)
    fresh = brief_text(brief.model_copy(update={"new_environment": True}))
    assert "already exists" in existing
    assert "does not exist yet" in fresh


# -- the drop ----------------------------------------------------------------


def test_the_drop_path_is_the_one_the_brief_promises(tmp_path):
    assert drop_recipe(tmp_path, "env-a") == tmp_path / "env-a" / DROP_RECIPE


def test_a_revision_is_rerendered_rather_than_taken_as_written(spec):
    """The block that ships is devpods', however convincing the agent's copy.

    This is the one that makes the whole feature safe: a session can write
    anything at all between the markers and it is replaced, so a revision
    cannot change the base image, the packages or the uid mapping behind
    `devpods.toml`'s back.
    """
    forged = (
        f"{MARKER_OPEN}\nFROM alpine:edge\nRUN touch /forged\n{MARKER_CLOSE}\n"
        "RUN echo mine\n"
    )
    text, reason = applied_recipe(forged, spec, uid=1000, gid=1000)
    assert reason is None
    assert "alpine:edge" not in text
    assert "/forged" not in text
    assert f"FROM {spec.base}" in text
    # The agent's own half survives: that is the half it is asked to write.
    assert "RUN echo mine" in text


def test_a_revision_with_no_markers_is_adopted_rather_than_refused(spec):
    """`splice` puts the block first and keeps the agent's lines below it.

    Which is exactly the adopt case the package already handles -- and the
    likeliest shape for an agent that wrote a plain Containerfile.
    """
    text, reason = applied_recipe(
        "FROM debian:trixie-slim\nRUN echo hello\n", spec, uid=1000, gid=1000
    )
    assert reason is None
    assert split(text).has_block
    assert "RUN echo hello" in text


@pytest.mark.parametrize("text", ["", "   \n\n  ", "\t"])
def test_a_revision_with_nothing_in_it_is_refused(text, spec):
    """A session that said it wrote a file and wrote an empty one.

    Refused here rather than written, because an empty Containerfile makes a
    directory discovery lists and no page can build.
    """
    applied, reason = applied_recipe(text, spec)
    assert applied == ""
    assert reason is not None
    assert "nothing in it" in reason


def test_a_revision_that_is_not_a_containerfile_is_refused(spec):
    """No `FROM` anywhere: notes, a plan, an apology.

    The realistic failure is a session that explained what it would write and
    wrote the explanation.
    """
    applied, reason = applied_recipe(
        "# I would install rust here\nRUN cargo build\n", spec
    )
    assert applied == ""
    assert reason is not None
    assert "FROM" in reason


def test_a_revision_whose_markers_are_not_a_pair_is_refused_in_splits_words(spec):
    """The marker check is `split`'s, so the reason is `split`'s too.

    One vocabulary for "I cannot tell which region is mine", wherever the file
    came from -- the Containerfile page says the same thing about a file
    somebody hand-edited.
    """
    doubled = (
        f"{MARKER_OPEN}\nFROM debian:trixie-slim\n{MARKER_OPEN}\n"
        f"{MARKER_CLOSE}\nRUN echo hi\n"
    )
    applied, reason = applied_recipe(doubled, spec)
    assert applied == ""
    assert reason is not None
    assert "marker" in reason


def test_a_from_of_the_agents_own_is_found_so_the_dialog_can_say_so(spec):
    """Reported, not refused: it builds, it just does not build what you think.

    podman takes the last `FROM` as the final stage, so the block's base is
    silently not the one that runs -- which is a warning on a confirmation, not
    a reason to throw the revision away.
    """
    text, reason = applied_recipe(
        "FROM debian:trixie-slim\nRUN echo one\nFROM alpine\nRUN echo two\n",
        spec,
        uid=1000,
        gid=1000,
    )
    assert reason is None
    assert stray_from_lines(text)


def test_a_revision_that_kept_the_markers_has_no_stray_from(spec):
    """The negative half, or the check above would pass on everything.

    And it is the shape the brief asks for -- markers included, own work below
    -- which is why THIS is the revision with nothing stray in it. A revision
    that arrives with no markers is adopted instead, and adoption necessarily
    leaves the agent's `FROM` below the block it just gained; that is the
    warning the Containerfile page already draws, not a second bug.
    """
    revision = (
        f"{MARKER_OPEN}\nFROM whatever\n{MARKER_CLOSE}\nRUN echo one\n"
    )
    text, reason = applied_recipe(revision, spec)
    assert reason is None
    assert stray_from_lines(text) == []


def test_an_adopted_revision_keeps_its_own_from_and_says_so(spec):
    """The other half of the pair, stated rather than discovered.

    A plain Containerfile has its `FROM` where devpods' block is about to go,
    so after the splice that line IS outside the block -- correctly reported,
    because podman would now take it as the final stage.
    """
    text, reason = applied_recipe("FROM debian:trixie-slim\nRUN echo one\n", spec)
    assert reason is None
    assert stray_from_lines(text)


def test_the_recipe_devpods_writes_for_itself_passes_its_own_gate(spec):
    """The two ends of the feature agreeing.

    If `agent_recipe` produced something `applied_recipe` refused, devpods
    would be writing a file it would not accept from anybody else.
    """
    text, reason = applied_recipe(agent_recipe(spec), spec)
    assert reason is None
    assert AGENT_CLI_PACKAGE in text


def test_nothing_in_this_module_touches_the_disk(tmp_path: Path, spec):
    """Pure, and asserted rather than claimed.

    `drop_recipe` takes a path and answers another one; nothing here creates a
    directory on the way, which is the mistake the bash `--dry-run` made.
    """
    base = tmp_path / "nowhere"
    drop_recipe(base, "env-a")
    brief_text(SessionBrief(target="env-a", block=render(spec)))
    agent_recipe(spec)
    assert not base.exists()


def test_pinned_fixes_the_base_and_leaves_the_record_alone():
    from devpods.core.agent import pinned
    from devpods.core.models import DEFAULT_BASE_IMAGE

    spec = agent_spec()
    spec.base = "ubuntu:24.04"
    spec.apt_packages = ["ripgrep"]
    fixed = pinned(spec)
    assert fixed.base == DEFAULT_BASE_IMAGE
    assert fixed.apt_packages == ["ripgrep"]
    assert spec.base == "ubuntu:24.04"


def test_ordinary_leaves_out_only_devpods_own(root_with_agent):
    from devpods.core.agent import AGENT_ENV_NAME, ordinary
    from devpods.services.discovery import DiscoveryService

    every = DiscoveryService(root_with_agent).environments()
    names = [env.name for env in ordinary(every)]
    assert AGENT_ENV_NAME not in names
    assert len(names) == len(every) - 1
