"""Starting a session, and reading what it left behind.

`core/agent.py` is what the agent environment *is*; this is what devpods *does*
about it, and the three properties worth defending are all about the boundary
between a container's output and a file on disk.

**A refusal is a named reason before it is an act.** `session_command` answers
`(argv, reason)` for the three ways a session cannot start -- no podman, no
environment, no image -- in the order a person has to fix them, because that
answer is what disables the button and what is drawn above it. Nothing here
raises; a page is still on screen.

**devpods applies; the session proposes.** `apply` never writes `drop.text`:
it goes through `applied_recipe`, which re-renders devpods' block, and through
`backup_recipe` before `write_recipe`. The test that matters asserts the
forged block does **not** land, because that is the difference between a
feature and a hole in the one rule the whole package rests on.

**The drop is read whatever the session's last word was.** A container that
exited 1 may well have written the file first, so an exit code is reported and
is not taken as "nothing happened" -- `run_editor`'s own reasoning.

`run_session` is the seam. `tests/conftest.py` patches it autouse, so the two
tests that exercise the real one hold it captured at import, as
`tests/test_editor.py` does -- and for a worse reason: unpatched it suspends
the interface and hands the terminal to a container.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **769 passing, 0 failing**
-- the suite less `test_installer.py`, which no mutant in a Python file can
reach.

    agent.py (service): prepare does not write the brief            5 failures
    agent.py (service): a revision is applied without re-rendering  4
    agent.py (service): the image is asked about before the env     2
    agent.py (service): a drop for an unknown env is applicable     2
    agent.py (service): applying takes the revision out of the drop 2
    agent.py (service): ensure_environment rewrites what is there   1
    agent.py (service): a bad exit means the drop is not read       1
    agent.py (service): the drop takes every file, not one filename 1
    agent.py (service): the interface is not suspended              1
    agent.py (service): the recipe is written before it is backed up 0 -> 1
    agent.py (service): the drop root is the root's own out/         2 (146)
    agent.py (service): files reads one level, not every depth      17 (146)
    agent.py (service): the brief is not told apart                 2 (146)
    agent.py (service): make_file does not ask if it is there       2 (146)
    agent.py (service): a link out of the drop is listed            1 (146)
    agent.py (service): make_file lets .. through                   1 (146)
    agent.py (service): make_file takes an absolute path            1 (146)
    agent.py (service): make_file follows a link out                1 (146)
    agent.py (service): trash_file trashes outside the drop         1 (146)
    agent.py (service): a drop for devpods' own is applicable    2 (308)
    agent.py (service): a build never rewrites the recipe        1 (308)
    agent.py (service): a build always rewrites the recipe       1 (308)

**The five for the brief is the Agent page and the wizard both.** Without it a
session starts in a directory with no `CLAUDE.md` in it, which is not an error
anywhere -- the container runs, the agent reads no instructions, and whatever
it writes lands outside the one path devpods reads. The only thing that can
notice is a test that looks for the file.

**The last row measured zero, and the repair is the backup's contents.**
`backup_recipe` copies whatever the file says when it runs, so swapping it with
`write_recipe` still produces a `Containerfile.bak.<stamp>` -- and a test that
asserted the glob matched agreed with the bug. What a backup is for is the text
that was there before, so that is what the test reads now. It is the same
mistake as the retired updates page's two zeros: the assertion was about the shape
of the outcome rather than about the thing the code is for.

**The trash guard bites at 1 although it is unreachable through the page.**
`files()` only ever yields a file inside the drop, so no gesture can reach it --
but the guard is tested as the function's own contract, by handing `trash_file`
a row that points outside the drop and one that points at the drop itself. That
is deliberate: "cannot happen" is a claim about today's callers. It replaced
`remove_drop`'s drop-root guard, which left with the Remove button; its two
rows went with it.

**Seventeen for one level instead of every depth** is the Dropped files table
being made of `files()`: every page test that reads a row of it reads a nested
path.

The rows marked `(146)` were measured in the drop-beside-the-environment round
against the four agent test files (`test_agent_service`, `test_trash`,
`test_ui_agent`, `test_agent`: 146 passing), which are the only files that
import what they mutate.

The rows marked `(308)` were measured in the devpods-agent restriction round
against the six files that import what they mutate (`test_agent`,
`test_agent_service`, `test_ui_agent`, `test_ui_containerfile`,
`test_ui_launch`, `test_ui_mounts`: 308 passing, under xdist).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fake_podman import CannedPodman

import devpods.services.agent as agent_module
from devpods.core.agent import (
    AGENT_CLI_PACKAGE,
    AGENT_ENV_NAME,
    BRIEF_NAME,
    DROP_RECIPE,
    SessionBrief,
    agent_recipe,
    agent_spec,
)
from devpods.core.containerfile import MARKER_CLOSE, MARKER_OPEN, render
from devpods.core.models import DEFAULT_BASE_IMAGE
from devpods.services.agent import AgentService
from devpods.services.discovery import DiscoveryService

#: The real seam, captured before `no_session` can replace the attribute.
real_run_session = agent_module.run_session

AGENT_IMAGE = f"devpod-{AGENT_ENV_NAME}:latest"


def service(root: Path, base: Path, **podman) -> AgentService:
    """An AgentService over a tmp root and a tmp drop, with no real podman."""
    podman.setdefault("images_built", (AGENT_IMAGE,))
    return AgentService(
        engine=CannedPodman(**podman), discovery=DiscoveryService(root), base=base
    )


def brief(target: str = "env-a", **fields) -> SessionBrief:
    return SessionBrief(target=target, block=render(agent_spec()), **fields)


class FakeApp:
    """An app whose `suspend()` records that it was entered."""

    def __init__(self) -> None:
        self.suspended = 0

    def suspend(self):
        app = self

        class Suspension:
            def __enter__(self):
                app.suspended += 1

            def __exit__(self, *_):
                return False

        return Suspension()


class Completed:
    def __init__(self, returncode: int) -> None:
        self.returncode = returncode


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch) -> Path:
    """A home of the suite's own.

    `prepare` makes `~/.claude`, and it is the one place this feature touches
    the user's home -- so the suite must not be the thing that creates it on
    the box it runs on.
    """
    where = tmp_path / "home"
    where.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: where))
    return where


# -- where things are --------------------------------------------------------


def test_the_drop_root_is_beside_the_agent_environments_workspaces(root):
    """`<root>/devpods-agent/out`: an argument only so the suite can move it."""
    agent = AgentService(discovery=DiscoveryService(root))
    assert agent.base == root / AGENT_ENV_NAME / "out"
    assert agent.base.parent == (root / AGENT_ENV_NAME / "workspaces").parent


def test_a_session_mounts_the_drop_from_inside_the_root(root_with_agent, monkeypatch):
    """The argv names the new path at `/out`, writable, beside `/envs` read-only."""
    agent = AgentService(
        engine=CannedPodman(images_built=(AGENT_IMAGE,)),
        discovery=DiscoveryService(root_with_agent),
    )
    argv, reason = agent.session_command(brief())
    assert reason is None
    volumes = [argv[index + 1] for index, word in enumerate(argv) if word == "-v"]
    assert f"{root_with_agent / AGENT_ENV_NAME / 'out'}:/out:z" in volumes
    assert f"{root_with_agent}:/envs:ro" in volumes


def test_the_image_is_the_one_an_ordinary_environment_of_that_name_would_have(root, agent_base):
    """No special naming: the agent environment is an environment.

    Which is what makes Build, the Launch page's two builds, the Statistics
    count and Reclaim act on it with no code that knows it is special.
    """
    assert service(root, agent_base).image() == AGENT_IMAGE


# -- readiness, as a named reason --------------------------------------------


def test_with_no_podman_the_reason_is_podmans_own(root, agent_base):
    """Not a reason of this service's invention: podman already said why."""
    ready = service(root, agent_base, available=False).readiness()
    assert not ready.has_env
    assert ready.reason is not None
    assert "podman" in ready.reason


def test_with_no_environment_the_reason_names_the_door_that_makes_it(root, agent_base):
    ready = service(root, agent_base).readiness()
    assert not ready.has_env
    assert ready.reason is not None
    assert AGENT_ENV_NAME in ready.reason
    assert "Create" in ready.reason


def test_with_the_environment_but_no_image_the_reason_is_build_it(root_with_agent, agent_base):
    ready = service(root_with_agent, agent_base, images_built=()).readiness()
    assert ready.has_env
    assert not ready.has_image
    assert ready.reason is not None
    assert "built" in ready.reason


def test_with_both_there_is_no_reason_left(root_with_agent, agent_base):
    ready = service(root_with_agent, agent_base).readiness()
    assert ready.has_env and ready.has_image
    assert ready.reason is None


def test_the_reasons_come_in_the_order_they_have_to_be_fixed(root, agent_base):
    """podman, then the environment, then the image.

    A box with no podman has no image either, and saying so would send the
    person to a Build button that cannot work.
    """
    reason = service(root, agent_base, available=False, images_built=()).readiness().reason
    assert reason is not None
    assert "podman" in reason


# -- the command -------------------------------------------------------------


def test_a_session_with_no_image_is_refused_and_not_attempted(root_with_agent, agent_base):
    argv, reason = service(root_with_agent, agent_base, images_built=()).session_command(brief())
    assert argv == []
    assert reason is not None


def test_a_session_with_no_target_is_refused_by_name(root_with_agent, agent_base):
    """One session is about one environment: that is what makes the drop a path."""
    argv, reason = service(root_with_agent, agent_base).session_command(brief(" "))
    assert argv == []
    assert reason is not None
    assert "name it" in reason


def test_the_command_mounts_the_root_read_only_and_runs_the_cli(root_with_agent, agent_base):
    argv, reason = service(root_with_agent, agent_base).session_command(brief())
    assert reason is None
    assert argv[:2] == ["podman", "run"]
    assert f"{root_with_agent}:/envs:ro" in argv
    assert f"{agent_base}:/out:z" in argv
    assert argv[-2:] == [AGENT_IMAGE, "claude"]


def test_resolving_the_command_writes_nothing(root_with_agent, agent_base):
    """The refusal comes before the drop is prepared, and so does the argv.

    A refusal discovered after `prepare` is one the person reads with a
    directory already made for a session that never ran.
    """
    service(root_with_agent, agent_base).session_command(brief())
    assert not agent_base.exists()


# -- making the reserved environment -----------------------------------------


def test_the_reserved_environment_is_made_through_discovery(root, agent_base):
    """Decision 2, asserted: the write is `DiscoveryService`'s.

    Not this service writing two files into the root itself -- devpods' own
    environment is not an exception to the rule about who writes environments.
    """
    outcome, environment = service(root, agent_base).ensure_environment()
    assert outcome.ok
    assert environment is not None
    assert environment.name == AGENT_ENV_NAME
    assert (root / AGENT_ENV_NAME / "devpods.toml").is_file()
    recipe = (root / AGENT_ENV_NAME / DROP_RECIPE).read_text(encoding="utf-8")
    assert AGENT_CLI_PACKAGE in recipe
    assert "USER root" in recipe


def test_making_it_twice_does_not_write_a_second_time(root, agent_base):
    """Idempotent, because the Create button survives the environment it made.

    The recipe is left alone on the second call: somebody may have edited it on
    the Containerfile page, which the card says they may.
    """
    agent = service(root, agent_base)
    agent.ensure_environment()
    recipe = root / AGENT_ENV_NAME / DROP_RECIPE
    recipe.write_text("FROM debian:trixie-slim\n# mine\n", encoding="utf-8")
    outcome, environment = agent.ensure_environment()
    assert outcome.ok
    assert environment is not None
    assert "# mine" in recipe.read_text(encoding="utf-8")


def test_the_environment_it_makes_is_marked_as_devpods_own(root, agent_base):
    """What decision 1 promises the lists show, at the source of the flag."""
    agent = service(root, agent_base)
    agent.ensure_environment()
    found = agent.discovery.resolve(AGENT_ENV_NAME)
    assert found is not None
    assert found.reserved
    assert not agent.discovery.resolve("env-a").reserved


# -- preparing the drop ------------------------------------------------------


def test_prepare_writes_the_brief_and_the_one_directory(root_with_agent, agent_base, home):
    outcome = service(root_with_agent, agent_base).prepare(brief("env-a"))
    assert outcome.ok
    assert (agent_base / BRIEF_NAME).is_file()
    assert (agent_base / "env-a").is_dir()
    assert (home / ".claude").is_dir()


def test_prepare_makes_no_directory_for_an_environment_the_session_is_not_about(
    root_with_agent, agent_base
):
    """The brief says the directories under `/out` are the only ones to write for.

    So there is exactly one, and a revision that came back for anything else is
    a drop devpods lists and refuses -- which is what `known` is for.
    """
    service(root_with_agent, agent_base).prepare(brief("env-a"))
    assert not (agent_base / "ENV-B").exists()


def test_the_brief_is_rewritten_every_time(root_with_agent, agent_base):
    """devpods owns that filename.

    A brief left over from the last session is a session told to work on the
    wrong environment -- and Claude Code reads it as memory without being asked.
    """
    agent = service(root_with_agent, agent_base)
    agent.prepare(brief("env-a", wanted="rust"))
    agent.prepare(brief("ENV-B", wanted="go"))
    text = (agent_base / BRIEF_NAME).read_text(encoding="utf-8")
    assert "go" in text
    assert "rust" not in text


def test_a_home_that_cannot_be_written_is_not_a_failed_session(
    root_with_agent, agent_base, monkeypatch
):
    """The session will run; a sign-in inside it simply will not be kept.

    Refusing here would refuse the whole feature over the one part of it that
    is a convenience -- and it is the one part that touches the user's home.
    """
    real_mkdir = Path.mkdir

    def refuse_claude(self, *args, **kwargs):
        if self.name == ".claude":
            raise OSError("read-only file system")
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", refuse_claude)
    outcome = service(root_with_agent, agent_base).prepare(brief())
    assert outcome.ok
    assert (agent_base / BRIEF_NAME).is_file()


def test_a_drop_that_cannot_be_made_is_a_failed_session(
    root_with_agent, agent_base, monkeypatch
):
    """The other half, and the opposite answer.

    Without the drop there is nowhere for a revision to land, so the session is
    not worth starting -- and the message names the path, because on a full or
    read-only `$XDG_DATA_HOME` that is the only actionable thing devpods knows.
    """

    def refuse(self, *args, **kwargs):
        raise OSError("read-only file system")

    monkeypatch.setattr(Path, "mkdir", refuse)
    outcome = service(root_with_agent, agent_base).prepare(brief())
    assert not outcome.ok
    assert str(agent_base) in outcome.message


# -- reading the drop --------------------------------------------------------


def write_drop(base: Path, dev_env: str, text: str) -> Path:
    directory = base / dev_env
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / DROP_RECIPE
    path.write_text(text, encoding="utf-8")
    return path


def test_an_empty_drop_lists_nothing(root_with_agent, agent_base):
    assert service(root_with_agent, agent_base).drops() == []


def test_a_revision_is_listed_with_its_length_and_no_reason(root_with_agent, agent_base):
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\nRUN echo one\n")
    drops = service(root_with_agent, agent_base).drops()
    assert [d.dev_env for d in drops] == ["env-a"]
    assert drops[0].lines == 2
    assert drops[0].known
    assert drops[0].applicable


def test_the_brief_beside_the_revisions_is_not_one(root_with_agent, agent_base):
    """One filename in one place: that is the whole contract.

    `CLAUDE.md` sits in the drop root and devpods wrote it, so a reader that
    took every file would offer devpods' own instructions as a recipe.
    """
    agent = service(root_with_agent, agent_base)
    agent.prepare(brief("env-a"))
    assert agent.drops() == []
    assert (agent_base / BRIEF_NAME).is_file()


def test_a_file_the_contract_does_not_name_is_not_a_revision(root_with_agent, agent_base):
    (agent_base / "env-a").mkdir(parents=True)
    (agent_base / "env-a" / "notes.md").write_text("FROM debian\n", encoding="utf-8")
    assert service(root_with_agent, agent_base).drops() == []


def test_a_revision_for_an_environment_that_is_not_here_is_shown_and_refused(
    root_with_agent, agent_base
):
    """The directory name is the agent's only way of saying who a revision is for.

    So a typo in it must not land somewhere: shown, with the reason, and not
    applicable.
    """
    write_drop(agent_base, "env-typo", "FROM debian:trixie-slim\n")
    drop = service(root_with_agent, agent_base).drops()[0]
    assert drop.dev_env == "env-typo"
    assert not drop.known
    assert not drop.applicable
    assert drop.reason is not None


def test_a_revision_that_is_not_a_containerfile_carries_the_pure_layers_reason(
    root_with_agent, agent_base
):
    """`applied_recipe`'s words, not a second copy of them."""
    write_drop(agent_base, "env-a", "# I would install rust here\n")
    drop = service(root_with_agent, agent_base).drops()[0]
    assert drop.known
    assert not drop.applicable
    assert drop.reason is not None and "FROM" in drop.reason


def test_one_revision_can_be_asked_for_by_name(root_with_agent, agent_base):
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    agent = service(root_with_agent, agent_base)
    assert agent.drop_for("env-a") is not None
    assert agent.drop_for("ENV-B") is None


# -- the session -------------------------------------------------------------


def test_a_session_prepares_then_runs_then_reads(
    root_with_agent, agent_base, session_writes
):
    calls = session_writes(agent_base, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    outcome, drops = service(root_with_agent, agent_base).start(FakeApp(), brief("env-a"))
    assert outcome.ok
    assert len(calls) == 1
    assert [d.dev_env for d in drops] == ["env-a"]
    assert "RUN echo new" in drops[0].text


def test_a_session_that_exited_badly_still_has_its_drop_read(
    root_with_agent, agent_base, session_writes
):
    """The editor's own reasoning: the file may well have been written first.

    A revision that is on disk should be offered whatever the container's last
    word was -- the person can read it and decide.
    """
    session_writes(agent_base, "env-a", "FROM debian:trixie-slim\n", ok=False)
    outcome, drops = service(root_with_agent, agent_base).start(FakeApp(), brief("env-a"))
    assert not outcome.ok
    assert [d.dev_env for d in drops] == ["env-a"]


def test_a_refused_session_is_not_run_and_the_drop_is_still_listed(
    root_with_agent, agent_base, no_session
):
    """The page redraws from what came back, so a refusal answers drops too."""
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    agent = service(root_with_agent, agent_base, images_built=())
    outcome, drops = agent.start(FakeApp(), brief("env-a"))
    assert not outcome.ok
    assert no_session == []
    assert [d.dev_env for d in drops] == ["env-a"]


def test_the_seam_suspends_the_interface(monkeypatch, root_with_agent, agent_base):
    """The real `run_session`, held from before the autouse patch.

    Decision 3: devpods steps aside and the terminal is the container's. Not
    streamed into a widget, and not `os.execvp` -- devpods comes back.
    """
    monkeypatch.setattr(agent_module.subprocess, "run", lambda argv, check=False: Completed(0))
    app = FakeApp()
    outcome = real_run_session(app, ["podman", "run", "-it", AGENT_IMAGE, "claude"])
    assert outcome.ok
    assert app.suspended == 1


def test_a_session_that_cannot_be_started_is_a_report_not_a_traceback(monkeypatch):
    """Including the headless driver's own refusal to suspend at all.

    A page is still on screen when this returns, so it has to return.
    """

    def explode(argv, check=False):
        raise OSError("no such file")

    monkeypatch.setattr(agent_module.subprocess, "run", explode)
    outcome = real_run_session(FakeApp(), ["podman", "run"])
    assert not outcome.ok
    assert "no such file" in outcome.message


def test_a_bad_exit_is_reported_with_its_code(monkeypatch):
    monkeypatch.setattr(agent_module.subprocess, "run", lambda argv, check=False: Completed(130))
    outcome = real_run_session(FakeApp(), ["podman", "run"])
    assert not outcome.ok
    assert "130" in outcome.message


# -- applying ----------------------------------------------------------------


def test_applying_backs_up_first_and_writes_the_rerendered_file(root_with_agent, agent_base):
    """The backup's CONTENTS, not its existence.

    `backup_recipe` copies whatever the file says when it runs, so a backup
    taken after the write produces a `.bak.<stamp>` holding the new text --
    which is a file that looks like an undo and is not one. Measured: asserting
    the glob alone, swapping the two lines changed nothing.
    """
    agent = service(root_with_agent, agent_base)
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\nRUN echo new\n")
    env = agent.discovery.resolve("env-a")
    before = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
    outcome = agent.apply(env, agent.drop_for("env-a"))
    assert outcome.ok
    assert "kept as" in outcome.message
    backups = list((root_with_agent / "env-a").glob("Containerfile.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == before
    written = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
    assert MARKER_OPEN in written and MARKER_CLOSE in written
    assert "RUN echo new" in written


def test_applying_never_ships_the_agents_own_copy_of_the_block(root_with_agent, agent_base):
    """THE one. A session can write anything between the markers and lose it.

    So a revision cannot change the base image, the packages or the uid mapping
    behind `devpods.toml`'s back, however faithfully it reproduced the block it
    was shown.
    """
    agent = service(root_with_agent, agent_base)
    write_drop(
        agent_base,
        "env-a",
        f"{MARKER_OPEN}\nFROM alpine:edge\nRUN touch /forged\n{MARKER_CLOSE}\nRUN echo mine\n",
    )
    env = agent.discovery.resolve("env-a")
    assert agent.apply(env, agent.drop_for("env-a")).ok
    written = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
    assert "alpine:edge" not in written
    assert "/forged" not in written
    assert "RUN echo mine" in written


def test_a_revision_that_cannot_be_applied_leaves_the_recipe_alone(root_with_agent, agent_base):
    agent = service(root_with_agent, agent_base)
    write_drop(agent_base, "env-a", "# just a note\n")
    env = agent.discovery.resolve("env-a")
    before = (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8")
    outcome = agent.apply(env, agent.drop_for("env-a"))
    assert not outcome.ok
    assert "env-a" in outcome.message
    assert (root_with_agent / "env-a" / DROP_RECIPE).read_text(encoding="utf-8") == before
    assert not list((root_with_agent / "env-a").glob("Containerfile.bak.*"))


def test_applying_keeps_the_revision_in_the_drop(root_with_agent, agent_base):
    """It is the only copy of what the session said.

    And applying it twice does nothing a third time, so there is no reason to
    take it away on the person's behalf -- Remove is its own button.
    """
    agent = service(root_with_agent, agent_base)
    path = write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    agent.apply(agent.discovery.resolve("env-a"), agent.drop_for("env-a"))
    assert path.is_file()


# -- devpods owns the whole recipe -------------------------------------------


def test_a_build_of_a_current_recipe_writes_nothing(root_with_agent, agent_base):
    recipe = root_with_agent / AGENT_ENV_NAME / DROP_RECIPE
    before = recipe.stat().st_mtime_ns
    argv, reason = service(root_with_agent, agent_base).build_argv()
    assert reason is None
    assert argv is not None and str(recipe) in argv
    assert recipe.stat().st_mtime_ns == before


def test_a_build_puts_devpods_recipe_back_over_an_old_or_edited_one(root_with_agent, agent_base):
    """What lets an existing environment pick up a newer tail without recreating it."""
    recipe = root_with_agent / AGENT_ENV_NAME / DROP_RECIPE
    recipe.write_text("FROM debian:trixie-slim\nRUN echo old tail\n", encoding="utf-8")
    argv, reason = service(root_with_agent, agent_base).build_argv()
    assert reason is None and argv is not None
    assert recipe.read_text(encoding="utf-8") == agent_recipe(agent_spec())


def test_the_build_ignores_a_base_the_answers_name(root_with_agent, agent_base):
    toml = root_with_agent / AGENT_ENV_NAME / "devpods.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(DEFAULT_BASE_IMAGE, "ubuntu:24.04"),
        encoding="utf-8",
    )
    service(root_with_agent, agent_base).build_argv()
    text = (root_with_agent / AGENT_ENV_NAME / DROP_RECIPE).read_text(encoding="utf-8")
    assert f"FROM {DEFAULT_BASE_IMAGE}" in text
    assert "ubuntu" not in text


def test_a_drop_for_devpods_own_environment_is_shown_and_not_applicable(
    root_with_agent, agent_base
):
    write_drop(agent_base, AGENT_ENV_NAME, "FROM debian:trixie-slim\n")
    drop = service(root_with_agent, agent_base).drop_for(AGENT_ENV_NAME)
    assert drop is not None and drop.known
    assert not drop.applicable
    assert "devpods writes this recipe itself" in drop.reason


# -- the files in the drop ---------------------------------------------------


def test_files_lists_every_file_at_any_depth_with_its_kind(root_with_agent, agent_base):
    agent = service(root_with_agent, agent_base)
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    (agent_base / "CLAUDE.md").write_text("brief\n", encoding="utf-8")
    (agent_base / "env-a" / "notes").mkdir()
    (agent_base / "env-a" / "notes" / "why.md").write_text("because\n", encoding="utf-8")
    rows = agent.files()
    assert [(row.rel, row.kind) for row in rows] == [
        ("CLAUDE.md", "brief"),
        ("env-a/Containerfile", "recipe"),
        ("env-a/notes/why.md", "file"),
    ]
    recipe = rows[1]
    assert recipe.drop is not None and recipe.applicable
    assert rows[2].size == len("because\n")
    assert not rows[0].applicable


def test_files_of_a_missing_drop_is_empty(root_with_agent, agent_base):
    assert service(root_with_agent, agent_base).files() == []


def test_a_link_out_of_the_drop_is_not_a_row(root_with_agent, agent_base, tmp_path):
    """Edit and Trash act on what a row names; a row must stay inside the drop."""
    outside = tmp_path / "secret.txt"
    outside.write_text("no\n", encoding="utf-8")
    agent_base.mkdir(parents=True)
    (agent_base / "leak").symlink_to(outside)
    (agent_base / "kept.txt").write_text("yes\n", encoding="utf-8")
    assert [row.rel for row in service(root_with_agent, agent_base).files()] == ["kept.txt"]


def test_make_file_writes_an_empty_file_and_its_folders(root_with_agent, agent_base):
    agent = service(root_with_agent, agent_base)
    outcome, made = agent.make_file("  env-a/notes/plan.md ")
    assert outcome.ok
    assert made == agent_base / "env-a" / "notes" / "plan.md"
    assert made.is_file() and made.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize(
    ("typed", "said"),
    [
        ("", "Name the file"),
        ("   ", "Name the file"),
        ("/etc/passwd", "relative to the drop"),
        ("env-a/../../escape", "cannot leave the drop"),
    ],
)
def test_make_file_refuses_with_its_own_reason(root_with_agent, agent_base, typed, said):
    outcome, made = service(root_with_agent, agent_base).make_file(typed)
    assert not outcome.ok and made is None
    assert said in outcome.message


def test_make_file_refuses_a_file_that_is_there(root_with_agent, agent_base):
    agent = service(root_with_agent, agent_base)
    path = write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    outcome, made = agent.make_file("env-a/Containerfile")
    assert not outcome.ok and made is None
    assert "already in the drop" in outcome.message
    assert path.read_text(encoding="utf-8") == "FROM debian:trixie-slim\n"


def test_make_file_refuses_a_path_through_a_link_out_of_the_drop(
    root_with_agent, agent_base, tmp_path
):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    agent_base.mkdir(parents=True)
    (agent_base / "door").symlink_to(outside)
    outcome, made = service(root_with_agent, agent_base).make_file("door/new.txt")
    assert not outcome.ok and made is None
    assert "leads out of the drop" in outcome.message
    assert not (outside / "new.txt").exists()


def test_trashing_a_file_moves_it_and_leaves_the_environment(
    root_with_agent, agent_base, tmp_path, monkeypatch
):
    monkeypatch.setattr("devpods.services.trash.shutil.which", lambda name: None)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    agent = service(root_with_agent, agent_base)
    write_drop(agent_base, "env-a", "FROM debian:trixie-slim\n")
    write_drop(agent_base, "ENV-B", "FROM debian:trixie-slim\n")
    row = next(row for row in agent.files() if row.rel == "env-a/Containerfile")
    outcome = agent.trash_file(row)
    assert outcome.ok
    assert not (agent_base / "env-a" / DROP_RECIPE).exists()
    assert (agent_base / "ENV-B" / DROP_RECIPE).is_file()
    assert (root_with_agent / "env-a" / DROP_RECIPE).is_file()


def test_a_file_outside_the_drop_is_never_trashed(root_with_agent, agent_base, tmp_path):
    """Cannot happen through `files()`; guarded because Trash acts on a path."""
    from devpods.core.agent import DropFile

    outside = tmp_path / "keep.txt"
    outside.write_text("mine\n", encoding="utf-8")
    agent_base.mkdir(parents=True)
    agent = service(root_with_agent, agent_base)
    for path in (outside, agent_base):
        outcome = agent.trash_file(DropFile(rel=path.name, path=path))
        assert not outcome.ok
    assert outside.is_file() and agent_base.is_dir()
