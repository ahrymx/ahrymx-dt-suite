"""What is on disk: the environments under the root, and their workspaces.

The convention is the bash devpods': an environment is a directory holding a
`Containerfile` or a `Dockerfile`, and its workspaces are the directories under
`workspaces/`. A directory with neither recipe is not an environment -- that is
what keeps a stray `notes/` folder out of the list.

The one assertion here that is not about listing is the sharpest. **A workspace
path is the name the listing gave, verbatim.** `_read_workspaces` reads real
directory names, so `my project` is a directory called `my project`; a path that
went through `workspace_dirname` would point at `my_project`, which does not
exist -- and `podman run -v` CREATES a missing source directory, so the launch
would succeed into an empty `/workspace` and the person's files would appear to
be gone. Sanitising belongs to `create_workspace`, which is choosing a name
rather than repeating one.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    discovery.py: a directory with no recipe is an environment   7 failures
    discovery.py: create_workspace does not sanitise             3
    discovery.py: workspace_path sanitises the name again        3
    discovery.py: create_workspace overwrites an existing one    2
    paths.py: CONTAINERFILE_NAMES prefers Dockerfile             1
    paths.py: Dockerfile no longer recognised                    1
    discovery.py: an absent root falls through to the walk       1
    discovery.py: resolve() stops matching case-insensitively    1
    discovery.py: the environments list is not sorted            1
    discovery.py: workspaces listed including plain files        1

The wizard added `set_up_environment` and these four rows, measured against
the suite it took to **516**:

    discovery.py: the first workspace is never made                4
    discovery.py: the vault is not re-read before resolving        4
    discovery.py: a missing first workspace fails the whole act    2
    discovery.py: the environment handed back has no workspace     1

`the environments list is not sorted` measured **zero** twice before it bit.
`iterdir` returns whatever order the directory hash gives, and on both earlier
attempts that order was already alphabetical -- once by luck, once because the
fixture name added to force it (`AAA-env`) sorted first anyway. It bites now
only because the test monkeypatches `Path.iterdir` to answer *backwards*, which
is the one way to make the sort the thing being tested rather than the disk.

**Round 6's three** are `set_up_environment` taking a recipe somebody else
wrote, which is how an agent session's revision and devpods' own agent
environment both reach the vault. Measured against **769**.

    discovery.py: a ready-made recipe is ignored and rendered instead 5 failures
    discovery.py: the reserved directory is not marked                2
    discovery.py: an empty recipe is written rather than refused       1

The five is both callers at once: the wizard's AI route and
`AgentService.ensure_environment`. Rendering from the spec instead does not
fail -- it writes a perfectly good Containerfile that is not the one the
session wrote, and on devpods' own environment it writes one with no CLI in it.


**Round 8's three** are `<env>/home`, the directory an environment's container
home is. Measured against **834**.

    discovery.py: the home count skips dotfiles         3 failures
    discovery.py: making the home twice is a failure    2
    discovery.py: a missing home reads as existing      2

Counting the dotfiles is the one that matters most and reads as the least: a
seeded home is `.bashrc` and `.profile` and nothing else, so a count that
skipped them would report the exact state the Mounts page has a warning for --
empty, no shell config -- about the state the seed was pressed to reach.

A missing directory and an empty one are two answers rather than a reason,
because the page says a different sentence for each: one of them is the state
before the first seed, the other is a mount that will give the container a home
with nothing in it.

**Round 8's second pass: two rows for `home_files`.** Measured against
**838**.

    discovery.py: an empty directory counts as contents     2 failures
    discovery.py: every directory is skipped, full or not    1

The question came from asking whether the credential mounts still work with a
persistent home. They do -- they nest inside it and the host's copy wins -- but
the OCI runtime creates a missing bind *destination* before it mounts it, and
that destination is inside a read-write bind mount of the person's own
directory. So one launch leaves `.claude/` and `.gemini/` in `<env>/home`,
empty, and `--rm` does not take them away. A gate that counted them would have
refused the seed on every environment that had ever been launched, which is
every environment anybody would want to seed: **seed once, or never.**

So there are two counts and they answer two questions. `home_entries` is what
the card displays, because it is what `ls -a` would say and a count that
quietly skipped entries reads as wrong to anyone who looked. `home_files` is
what the seed asks, because the gate's reason is not writing over anything and
an empty directory is nothing -- `cp -a src/. dest/` merges into one without
touching it.

The second row is the over-correction, and it is one rather than two because
only one test puts something *in* a directory. A gate that skipped every
directory would let a seed run over a `.config/` tree, which is the shape a
real dotfile collection has.
"""

from __future__ import annotations

from pathlib import Path

from devpods.core.models import EnvironmentSpec
from devpods.core.paths import containerfile_in
from devpods.services.discovery import DiscoveryService


def test_the_root_fixture_lists_both_environments(root):
    service = DiscoveryService(root)
    assert [e.name for e in service.environments()] == ["env-a", "ENV-B"]


def test_a_directory_with_no_recipe_is_not_an_environment(root):
    # `not-an-env` exists in the fixture for exactly this assertion.
    assert (root / "not-an-env").is_dir()
    assert "not-an-env" not in [e.name for e in DiscoveryService(root).environments()]


def test_a_dockerfile_counts_as_a_recipe(root):
    (root / "docker-env").mkdir()
    (root / "docker-env" / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")
    env = DiscoveryService(root).resolve("docker-env")
    assert env is not None
    assert env.recipe_name == "Dockerfile"


def test_containerfile_wins_when_both_are_present(root):
    # podman prefers Containerfile and so must the page that shows which file
    # a build will use.
    (root / "env-a" / "Dockerfile").write_text("FROM alpine\n", encoding="utf-8")
    assert containerfile_in(root / "env-a").name == "Containerfile"


def test_workspaces_are_listed_in_case_insensitive_order(root):
    env = DiscoveryService(root).resolve("env-a")
    assert env is not None
    assert env.workspaces == ["my project", "other"]


def test_a_file_under_workspaces_is_not_a_workspace(root):
    (root / "env-a" / "workspaces" / "notes.txt").write_text("x", encoding="utf-8")
    env = DiscoveryService(root).resolve("env-a")
    assert env is not None
    assert "notes.txt" not in env.workspaces


def test_an_environment_with_no_workspaces_directory_lists_none(root):
    (root / "bare").mkdir()
    (root / "bare" / "Containerfile").write_text("FROM alpine\n", encoding="utf-8")
    env = DiscoveryService(root).resolve("bare")
    assert env is not None
    assert env.workspaces == []


def test_a_workspace_path_is_the_name_the_listing_gave(root):
    # Verbatim. See the module docstring: this is the assertion that stops a
    # launch landing in an empty directory podman made for it.
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    assert env is not None
    path = service.workspace_path(env, "my project")
    assert path.name == "my project"
    assert path.is_dir()


def test_resolve_matches_exactly_first(root):
    service = DiscoveryService(root)
    assert service.resolve("ENV-B").name == "ENV-B"


def test_resolve_falls_back_to_a_case_insensitive_match(root):
    # The name may have been typed or remembered; the directory may be `ENV-B`.
    # Refusing it would be a refusal with no visible cause.
    assert DiscoveryService(root).resolve("env-b").name == "ENV-B"


def test_resolve_says_nothing_for_a_name_that_is_not_there(root):
    assert DiscoveryService(root).resolve("gone") is None


def test_an_absent_root_is_a_reason_not_an_exception(tmp_path):
    service = DiscoveryService(tmp_path / "nowhere")
    assert service.environments() == []
    assert "does not exist" in (service.get_state().unavailable_reason or "")


def test_a_root_that_is_a_file_says_so(tmp_path):
    target = tmp_path / "root-file"
    target.write_text("x", encoding="utf-8")
    service = DiscoveryService(target)
    assert "not a directory" in (service.get_state().unavailable_reason or "")


def test_an_empty_root_says_what_an_environment_is(tmp_path):
    # The reason is the page's whole content in that state, so it has to carry
    # the convention rather than just "none found".
    service = DiscoveryService(tmp_path)
    reason = service.get_state().unavailable_reason or ""
    assert "Containerfile" in reason and "Dockerfile" in reason


def test_the_probe_is_deferred_until_something_asks(root):
    # LazyState: constructing a service must not walk the disk, which is what
    # lets the app hold one before any page is built.
    service = DiscoveryService(root)
    from devpods.services.lazy import LazyState

    descriptor = type(service).__dict__["_state"]
    assert isinstance(descriptor, LazyState)
    assert not descriptor.is_loaded(service)
    service.environments()
    assert descriptor.is_loaded(service)


def test_creating_a_workspace_sanitises_the_name_it_was_given(root):
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    outcome = service.create_workspace(env, "New Project")
    assert outcome.ok, outcome.detail
    assert (root / "env-a" / "workspaces" / "New_Project").is_dir()


def test_creating_a_workspace_that_exists_is_refused(root):
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    outcome = service.create_workspace(env, "other")
    assert not outcome.ok
    assert "already exists" in outcome.message
    assert (root / "env-a" / "workspaces" / "other").is_dir()


def test_a_name_with_no_letters_or_digits_is_refused(root):
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    for name in ("", "   ", "...", "___"):
        outcome = service.create_workspace(env, name)
        assert not outcome.ok, name


def test_creating_an_environment_writes_both_files(root):
    service = DiscoveryService(root)
    outcome = service.create_environment("new env", "FROM alpine\n", 'base = "alpine"\n')
    assert outcome.ok, outcome.detail
    # An environment with no recipe is not an environment -- discovery would
    # not list it and the page you were sent to would be empty.
    assert (root / "new_env" / "Containerfile").is_file()
    assert (root / "new_env" / "devpods.toml").is_file()
    assert (root / "new_env" / "workspaces").is_dir()
    assert DiscoveryService(root).resolve("new_env") is not None


def test_creating_an_environment_that_exists_is_refused(root):
    outcome = DiscoveryService(root).create_environment("env-a", "FROM alpine\n", "")
    assert not outcome.ok
    assert (root / "env-a" / "Containerfile").read_text(encoding="utf-8").startswith("FROM debian")


def test_the_environment_carries_its_config_source(root):
    (root / "env-a" / "devpods.toml").write_text('container_user = "dev"\n', encoding="utf-8")
    (root / "ENV-B" / "devpods.conf").write_text('CONTAINER_USERNAME="old"\n', encoding="utf-8")
    service = DiscoveryService(root)
    env_a = service.resolve("env-a")
    env_b = service.resolve("ENV-B")
    assert env_a.has_toml and not env_a.has_legacy_conf
    assert env_b.has_legacy_conf and not env_b.has_toml
    assert env_a.spec.container_user == "dev"
    assert env_b.spec.container_user == "old"


def test_the_root_comes_from_the_environment_when_none_was_given(root, monkeypatch):
    # DEVPODS_ROOT is set by the fixture. A service built with no root asks
    # `resolve_root`, which is where the variable-beats-settings order lives.
    service = DiscoveryService()
    assert service.root == root
    assert [e.name for e in service.environments()] == ["env-a", "ENV-B"]


def test_the_environments_are_sorted_rather_than_in_directory_order(root, monkeypatch):
    # Added after measurement, twice. `iterdir` returns the order the directory
    # hash gives, which is neither creation nor alphabetical -- and creating an
    # environment that sorts first still measured zero, because the hash put it
    # first anyway. So the order is FORCED here rather than hoped for: the root
    # is listed backwards, and only the sort can put it right.
    real_iterdir = Path.iterdir

    def backwards(self: Path):
        entries = list(real_iterdir(self))
        if self == root:
            entries.sort(key=lambda p: p.name.lower(), reverse=True)
        return iter(entries)

    monkeypatch.setattr(Path, "iterdir", backwards)
    assert [e.name for e in DiscoveryService(root).environments()] == ["env-a", "ENV-B"]


# -- setting one up ----------------------------------------------------------


def test_setting_up_an_environment_leaves_it_ready_to_build(root):
    """Everything the wizard needs, in one call, including the re-read.

    The vault changed under a state that was read before it did, so the
    `Environment` handed back can only exist because `set_up_environment`
    forgets the cached read -- twice: once so `resolve` sees the directory at
    all, and once so the environment carries the workspace, because the page
    it lands on fills a table from exactly that list.
    """
    service = DiscoveryService(root)
    assert service.resolve("My_New_Env") is None

    outcome, environment = service.set_up_environment(
        "My New Env", EnvironmentSpec(apt_packages=["python3"]), "first-project"
    )
    assert outcome.ok
    assert environment is not None
    # Not what was typed: `workspace_dirname` decides the directory name, and
    # re-deriving it at the call site would be a second copy of that rule.
    assert environment.name == "My_New_Env"
    assert environment.workspaces == ["first-project"]
    assert environment.has_toml
    assert environment.containerfile is not None
    assert environment.spec.apt_packages == ["python3"]
    assert (root / "My_New_Env" / "workspaces" / "first-project").is_dir()


def test_a_first_workspace_is_optional(root):
    outcome, environment = service_for(root).set_up_environment("solo", EnvironmentSpec())
    assert outcome.ok
    assert environment is not None
    assert environment.workspaces == []
    assert (root / "solo" / "workspaces").is_dir()


def test_a_first_workspace_that_could_not_be_made_is_not_a_failure(root):
    # The environment is there and it builds. Failing the whole act would send
    # the reader looking for an environment that exists, and the Launch page
    # makes workspaces as its day job -- so the reason is carried in `detail`.
    outcome, environment = service_for(root).set_up_environment(
        "solo", EnvironmentSpec(), "..."
    )
    assert outcome.ok
    assert environment is not None
    assert environment.workspaces == []
    assert outcome.detail is not None
    assert "no first workspace" in outcome.detail


def test_a_name_already_taken_is_refused_with_nothing_written(root):
    before = sorted(p.name for p in root.iterdir())
    outcome, environment = service_for(root).set_up_environment("env-a", EnvironmentSpec())
    assert not outcome.ok
    assert environment is None
    assert "already exists" in outcome.message
    assert sorted(p.name for p in root.iterdir()) == before


def service_for(root: Path) -> DiscoveryService:
    return DiscoveryService(root)


# -- a recipe somebody else wrote --------------------------------------------


def test_set_up_renders_the_recipe_from_the_spec_when_none_is_given(root):
    """The wizard's manual route, unchanged: the file comes from the answers."""
    service = DiscoveryService(root)
    spec = EnvironmentSpec(base="debian:bookworm-slim")
    outcome, environment = service.set_up_environment("thing", spec)
    assert outcome.ok
    assert environment is not None
    text = containerfile_in(environment.path).read_text(encoding="utf-8")
    assert "FROM debian:bookworm-slim" in text
    # The skeleton `new_file` adds, which a ready-made recipe would not have.
    assert "Anything" in text


def test_set_up_writes_a_given_recipe_verbatim(root):
    """Two callers want this: an agent session's revision, and devpods' own
    agent environment -- neither of which is rendered from a spec alone.

    Verbatim, and the caller owns making it safe first: `applied_recipe` is
    what puts a session's text through `rerendered`, so devpods' block is the
    one that ships. Doing that here would be a second renderer.
    """
    service = DiscoveryService(root)
    spec = EnvironmentSpec(base="debian:bookworm-slim")
    recipe = "FROM debian:trixie-slim\nRUN echo handed-in\n"
    outcome, environment = service.set_up_environment("thing", spec, recipe=recipe)
    assert outcome.ok
    assert environment is not None
    assert containerfile_in(environment.path).read_text(encoding="utf-8") == recipe
    # The spec still lands beside it: it is what the answers window reads and
    # what every later re-render comes from.
    assert (environment.path / "devpods.toml").read_text(encoding="utf-8").count("bookworm")


def test_an_empty_recipe_is_refused_rather_than_written(root):
    """It would make a directory discovery lists and no page can build.

    The realistic cause is a session that reported a recipe and wrote a blank
    file, which is exactly the case that must not reach the vault.
    """
    service = DiscoveryService(root)
    outcome, environment = service.set_up_environment(
        "thing", EnvironmentSpec(), recipe="   \n"
    )
    assert not outcome.ok
    assert environment is None
    assert "nothing in it" in outcome.message
    assert not (root / "thing").exists()


def test_the_reserved_directory_reads_back_marked_as_devpods_own(root):
    """The flag is discovery's, not the model's.

    `core/models.py` cannot ask `core/agent.py` -- agent imports models -- so
    the one place that knows a directory is devpods' own is the walk that found
    it.
    """
    from devpods.core.agent import AGENT_ENV_NAME

    (root / AGENT_ENV_NAME).mkdir()
    (root / AGENT_ENV_NAME / "Containerfile").write_text("FROM x\n", encoding="utf-8")
    service = DiscoveryService(root)
    assert service.resolve(AGENT_ENV_NAME).reserved
    assert not service.resolve("env-a").reserved


# -- the container home ------------------------------------------------------


def test_the_home_directory_is_made_by_the_one_thing_that_writes_under_the_root(root):
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    outcome = service.create_home(env)
    assert outcome.ok
    assert (root / "env-a" / "home").is_dir()


def test_making_the_home_twice_is_not_a_failure(root):
    """Both callers may find it already there: the toggle and the seed.

    A second press that reported a failure would read as "something is wrong
    with this directory" about a directory that is exactly as wanted.
    """
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    assert service.create_home(env).ok
    second = service.create_home(env)
    assert second.ok
    assert "already" in second.message


def test_the_home_count_includes_dotfiles(root):
    """A seeded home is `.bashrc` and `.profile` and nothing else.

    A count that skipped the dotfiles would report the one state this page has
    a warning for -- empty -- about the state it is trying to reach.
    """
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    home = root / "env-a" / "home"
    home.mkdir()
    (home / ".bashrc").write_text("# mine\n", encoding="utf-8")
    (home / ".profile").write_text("", encoding="utf-8")
    assert service.home_entries(env) == (2, True)


def test_a_home_that_is_not_there_is_not_an_error(root):
    """The state before the first seed, not a failure to name.

    Two answers rather than a `(value, reason)` pair because the page says a
    different sentence for each: a directory that is not there yet, and one
    that is there and empty.
    """
    service = DiscoveryService(root)
    assert service.home_entries(service.resolve("env-a")) == (0, False)
    (root / "env-a" / "home").mkdir()
    assert service.home_entries(service.resolve("env-a")) == (0, True)


def test_a_launchs_leftover_mountpoints_do_not_count_as_contents(root):
    """The one case that would have made the seed unreachable.

    The runtime creates a missing bind destination before it mounts it, and
    `/home/<user>/.claude` is inside `/home/<user>`, so the first launch of an
    environment with a persistent home leaves empty directories here and `--rm`
    does not remove them. The card still reports them, because somebody who
    looks in the directory will see them; the seed does not, because there is
    nothing in them to write over.
    """
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    home = root / "env-a" / "home"
    home.mkdir()
    (home / ".claude").mkdir()
    (home / ".gemini").mkdir()
    assert service.home_entries(env) == (2, True)
    assert service.home_files(env) == 0


def test_a_file_in_the_home_is_what_stops_a_seed(root):
    """And a directory with something in it is a file's worth of reason too."""
    service = DiscoveryService(root)
    env = service.resolve("env-a")
    home = root / "env-a" / "home"
    home.mkdir()
    (home / ".bashrc").write_text("# mine\n", encoding="utf-8")
    assert service.home_files(env) == 1
    (home / ".config").mkdir()
    (home / ".config" / "starship.toml").write_text("", encoding="utf-8")
    assert service.home_files(env) == 2


def test_a_home_that_is_not_there_holds_no_files(root):
    """Asked before `create_home`, every launch, and it must not raise."""
    service = DiscoveryService(root)
    assert service.home_files(service.resolve("env-a")) == 0


def test_making_the_home_is_not_what_turns_it_on(root):
    """The directory is not the answer; `persist_home` is.

    The difference from `workspaces/`, where the directory IS the definition:
    a `home/` somebody made by hand must not start mounting anything.
    """
    from devpods.core.plan import home_mount

    service = DiscoveryService(root)
    env = service.resolve("env-a")
    assert service.create_home(env).ok
    assert home_mount(env.spec, env.path) is None
