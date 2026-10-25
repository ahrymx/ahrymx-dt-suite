"""The vault counted, and what is running in it.

`CannedPodman` and nothing else: every read this service makes -- `podman
images`, `podman ps -a`, `podman stats` -- goes through `_run`, so the real
parsers do the work and the fixtures stand in for the machine. The one act,
`stop`, goes the same way, which is why what is asserted about it is the argv
podman would have been given.

**The two attribution routes are both exercised by the shipped fixtures, and
that is not a coincidence.** `containers.json` holds two containers:
`devpod-env-a-my_project`, whose `ImageID` is the id of the first image in
`images.json`, and `devpod-env-b-notes`, whose id is in neither. So the first is
placed by image id and the second can only be placed by name -- which is the
state a container is in after its environment has been rebuilt underneath it.

**One defect the page this replaced had, measured rather than argued.** Its
`stale_containers` matched `container.image` against `image_name(env)` --
`devpod-env-a:latest` -- while podman reports `localhost/devpod-env-a:latest`,
which `containers.json` has said all along. Nothing matched, so on a real
machine that card was empty whatever was running; its tests passed because they
hand-wrote containers with the prefix left off. `test_naming.py` pins the
prefix now, and `test_a_container_is_placed_by_the_reference_podman_actually_prints`
below is the regression for it.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **796 passing, 0 failing** -- the round-7 suite less
`test_installer.py`, which no mutant in a Python file can reach. The last row
was re-measured after the repair below, against **797**.

    stats.py: a container is matched on the bare image reference   6
    stats.py: stopped containers are listed as running             5
    models.py: image_bytes counts a row instead of its size        3
    stats.py: an unbuilt environment reports a size of zero        3
    stats.py: a stats refusal is returned, not put on the row      3
    stats.py: a container it cannot place is dropped               2
    stats.py: a podman that cannot answer blanks the page          1
    stats.py: stats is asked even with nothing up                  1
    stats.py: a sample is handed to whichever container is left    1
    stats.py: ids are compared whole rather than on the shorter    1
    models.py: stopped is not clamped at zero                      1
    stats.py: attribution is by name before image id               0 -> 1 (797)

**The zero was a missing disagreement, and the two routes agreeing is the
normal case.** Swapping them over -- name first, image id second -- killed
nothing, because every container in every fixture is placed the same way by
either route: the id is in the image list *and* the name prefix is
unambiguous. The order only shows when they disagree, which needs a container
name two environments could claim. The test at the end of the attribution
section builds one: `devpod-env-a-my-proj` is `env-a`'s
workspace `my-proj` or `env-a-my`'s workspace `proj`, the name route breaks
that tie by length and answers `env-a-my`, and the image id -- the image the
container is actually running on -- answers `env-a`. **A fallback that is never
asked for a case the first route gets wrong is not measured by any number of
cases the first route gets right.**
"""

from __future__ import annotations

import pytest
from fake_podman import STATS_KEY, CannedPodman

from devpods.core.models import VaultTotals
from devpods.services.discovery import DiscoveryService
from devpods.services.engine import _Ran
from devpods.services.stats import StatsService


def a_service(root, engine=None) -> StatsService:
    return StatsService(engine=engine or CannedPodman(), discovery=DiscoveryService(root))


def by_env(rows) -> dict:
    return {row.dev_env: row for row in rows}


# -- the vault ---------------------------------------------------------------


def test_every_environment_is_counted_once(root):
    rows, reason = a_service(root).vault()
    assert reason is None
    assert sorted(row.dev_env for row in rows) == ["ENV-B", "env-a"]


def test_the_built_environment_carries_the_size_of_its_image(root):
    """Built and the size come from one document, so they cannot disagree.

    `engine.image_exists` would be one `podman image exists` per environment
    and the answer is already in the list the sizes come from -- and two reads
    taken a moment apart can say an environment is built and have no size for
    it.
    """
    rows = by_env(a_service(root).vault()[0])
    assert rows["env-a"].built is True
    assert rows["env-a"].image_size == 412827648
    assert rows["env-a"].image == "devpod-env-a:latest"


def test_an_environment_with_no_image_has_no_size_rather_than_zero(root):
    """`None` is not 0 B. There is no image, so there is nothing to report."""
    rows = by_env(a_service(root).vault()[0])
    assert rows["ENV-B"].built is False
    assert rows["ENV-B"].image_size is None


def test_workspaces_are_counted_from_the_vault_not_from_podman(root):
    rows = by_env(a_service(root).vault()[0])
    assert rows["env-a"].workspaces == 2
    assert rows["ENV-B"].workspaces == 0


def test_a_container_is_placed_by_the_reference_podman_actually_prints(root):
    """The regression for the defect in the module docstring.

    `containers.json` says `localhost/devpod-env-a:latest`, which is what
    podman prints for an image it built here. An attribution that compared that
    to `devpod-env-a:latest` would credit this environment with nothing.
    """
    rows = by_env(a_service(root).vault()[0])
    assert rows["env-a"].containers == 1
    assert rows["env-a"].running == 1


def test_a_container_whose_image_is_gone_is_still_its_environments(root):
    """Placed by name, which is the ordinary state after a rebuild.

    `devpod-env-b-notes` runs on an image id that is in no image list, because
    rebuilding moved the tag. The name still says whose it is.
    """
    rows = by_env(a_service(root).vault()[0])
    assert rows["ENV-B"].containers == 1
    # It has exited, so it counts as a container and not as one that is up.
    assert rows["ENV-B"].running == 0


def test_an_empty_vault_passes_discoverys_own_wording_through(root, tmp_path):
    """Four cases -- missing, not a directory, unreadable, empty -- one sentence.

    Discovery's wording is better than anything this service could invent for
    any of them, and a missing root and an empty one want different actions.
    """
    rows, reason = StatsService(
        engine=CannedPodman(), discovery=DiscoveryService(tmp_path / "nope")
    ).vault()
    assert rows == []
    assert reason and "nope" in reason


def test_a_podman_that_cannot_answer_still_leaves_the_counted_half(root):
    """An environment is an environment whether or not podman can say what it built.

    The recipe and the workspaces are read from the disk, so a failed image or
    container read costs those two columns and nothing else. Returning a reason
    here would blank a page that has most of its answers.
    """
    engine = CannedPodman({
        "images --format json": _Ran(ok=False, reason="podman is broken"),
        "ps -a --format json": _Ran(ok=False, reason="podman is broken"),
    })
    rows, reason = a_service(root, engine).vault()
    assert reason is None
    counted = by_env(rows)
    assert counted["env-a"].workspaces == 2
    assert counted["env-a"].built is False
    assert counted["env-a"].containers == 0


def test_the_agent_environment_is_marked_as_devpods_own(root_with_agent):
    from devpods.core.agent import AGENT_ENV_NAME

    rows = by_env(a_service(root_with_agent).vault()[0])
    assert rows[AGENT_ENV_NAME].reserved is True
    assert rows["env-a"].reserved is False


# -- the totals --------------------------------------------------------------


def test_the_totals_are_derived_from_the_rows_under_them(root):
    rows, _ = a_service(root).vault()
    totals = VaultTotals.of(rows)
    assert totals.environments == 2
    assert totals.built == 1
    assert totals.image_bytes == 412827648
    assert totals.workspaces == 2
    assert totals.containers == 2
    assert totals.running == 1
    assert totals.stopped == 1


def test_an_unbuilt_environment_adds_nothing_to_the_total_size(root):
    """`None` has to total as nothing, not raise and not count as a row."""
    rows, _ = a_service(root).vault()
    assert all(row.image_size is None or row.image_size > 0 for row in rows)
    assert VaultTotals.of(rows).image_bytes == 412827648


def test_stopped_never_goes_negative():
    """A clamp rather than arithmetic, because the two counts come from one walk.

    They cannot disagree today. If they ever do -- a container counted as up
    that is not in the total -- a negative "stopped" on the summary line is a
    worse answer than a zero.
    """
    assert VaultTotals(containers=1, running=3).stopped == 0


def test_the_totals_of_nothing_are_zeros_and_not_a_crash():
    totals = VaultTotals.of([])
    assert (totals.environments, totals.built, totals.image_bytes) == (0, 0, 0)


# -- what is running ---------------------------------------------------------


def test_only_running_containers_are_listed(root):
    """The exited one is counted on the vault card and absent from this one.

    `podman stats` reports running containers only, so a stopped container here
    would be a row with no figures beside rows that have them -- which reads as
    a failure rather than as a container that is not up.
    """
    rows, reason = a_service(root).live()
    assert reason is None
    assert [row.container.name for row in rows] == ["devpod-env-a-my_project"]


def test_the_figures_are_joined_to_the_container_that_earned_them(root):
    rows, _ = a_service(root).live()
    row = rows[0]
    assert row.dev_env == "env-a"
    assert row.stats is not None
    assert row.stats.cpu_percent == 2.4
    assert row.stats.mem_bytes == 310000000
    assert row.stats.pids == 18


def test_a_ps_that_cannot_answer_is_the_one_thing_returned_as_a_reason(root):
    """The invariant the rest of the package keeps: a reason means no rows."""
    engine = CannedPodman({"ps -a --format json": _Ran(ok=False, reason="no podman socket")})
    rows, reason = a_service(root, engine).live()
    assert rows == []
    assert reason == "no podman socket"


def test_stats_failing_leaves_the_containers_known_and_says_why_on_the_row(root):
    """Rootless `podman stats` wants cgroups v2 with the controllers delegated.

    Without them the containers run and list perfectly well. So this is NOT
    returned as a reason -- that would blank a table that can still be drawn --
    and rides on each row instead, which is what lets the page keep treating
    "there is a reason" and "there are no rows" as one case.
    """
    engine = CannedPodman({STATS_KEY: _Ran(ok=False, reason="cgroups v2 required")})
    rows, reason = a_service(root, engine).live()
    assert reason is None
    assert len(rows) == 1
    assert rows[0].stats is None
    assert rows[0].figures_reason == "cgroups v2 required"


def test_stats_is_not_asked_at_all_when_nothing_of_ours_is_up(root):
    """It is the slowest read on the page: it samples a cgroup before it answers.

    With nothing on screen for it to fill in, asking it is a second of nothing.
    """
    engine = CannedPodman({"ps -a --format json": "[]"})
    rows, reason = a_service(root, engine).live()
    assert (rows, reason) == ([], None)
    assert not any(call[:1] == ["stats"] for call in engine.calls)


def test_somebody_elses_container_is_left_alone(root):
    """devpods is not a container manager for the machine.

    The one rule carried over wholesale from the page this replaced. A
    container of somebody else's image being up is true and none of devpods'
    business, and offering to stop it would make this page something it is not.
    """
    engine = CannedPodman({
        "ps -a --format json": """[{"Id": "ff00", "Names": ["postgres"],
            "Image": "docker.io/library/postgres:16", "ImageID": "abcdef",
            "State": "running", "Status": "Up 2 days"}]""",
    })
    rows, _ = a_service(root, engine).live()
    assert rows == []


def test_a_container_devpods_named_but_cannot_place_is_still_listed(root):
    """Ours, unattributable, and stoppable -- which is why it is not dropped.

    A rebuild moves the tag and the container keeps the id the tag has left
    behind; if the environment has also been renamed, no name places it either.
    Dropping it would hide a running container and take away the one control
    that deals with it.
    """
    engine = CannedPodman({
        "ps -a --format json": """[{"Id": "ff00", "Names": ["devpod-gone-proj"],
            "Image": "localhost/devpod-gone:latest", "ImageID": "abcdef",
            "State": "running", "Status": "Up 2 days"}]""",
    })
    rows, _ = a_service(root, engine).live()
    assert len(rows) == 1
    assert rows[0].dev_env == ""


def test_the_image_id_settles_a_name_two_environments_could_claim(root):
    """Added after measurement: swapping the two routes over killed no test.

    `devpod-env-a-my-proj` is two readings and the string cannot say which --
    environment `env-a` holding workspace `my-proj`, or `env-a-my` holding
    `proj`. The name route breaks that tie by length, so on its own it answers
    `env-a-my`; the image id answers `env-a`, which is the image the container
    is actually running on. The id is evidence and the length is a guess, which
    is why the ORDER matters and not just that both routes exist.
    """
    (root / "env-a-my" / "workspaces").mkdir(parents=True)
    (root / "env-a-my" / "Containerfile").write_text(
        "FROM debian:trixie-slim\n", encoding="utf-8"
    )
    engine = CannedPodman({
        "ps -a --format json": """[{"Id": "ff00", "Names": ["devpod-env-a-my-proj"],
            "Image": "localhost/devpod-env-a:latest",
            "ImageID": "9f1bcb2a3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f",
            "State": "running", "Status": "Up 2 days"}]""",
    })
    rows, _ = a_service(root, engine).live()
    assert [row.dev_env for row in rows] == ["env-a"]


@pytest.mark.parametrize(
    "stats_id",
    ["aa11bb22cc33dd44ee55ff6677889900aabbccddeeff00112233445566778899", "aa11bb22cc33"],
)
def test_figures_match_on_the_id_in_either_of_podmans_two_lengths(root, stats_id):
    """`podman ps` gives 64 characters; `podman stats` has given both.

    The name is tried first because it is the one field both commands spell
    identically -- so this fake withholds it, to make the id the only route.
    """
    engine = CannedPodman({
        STATS_KEY: f'[{{"id": "{stats_id}", "name": "", "cpu_percent": "9.0%"}}]',
    })
    rows, _ = a_service(root, engine).live()
    assert rows[0].stats is not None
    assert rows[0].stats.cpu_percent == 9.0


def test_a_sample_for_a_container_we_do_not_know_is_not_handed_to_another(root):
    """One sample belongs to one container, and a miss is a miss.

    Matching loosely -- falling back to "the only row there is" -- would put
    somebody else's CPU figure beside a devpods container, which is worse than
    a dash.
    """
    engine = CannedPodman({
        STATS_KEY: '[{"id": "99999999", "name": "postgres", "cpu_percent": "90%"}]',
    })
    rows, _ = a_service(root, engine).live()
    assert len(rows) == 1
    assert rows[0].stats is None


# -- the act -----------------------------------------------------------------


def test_stopping_passes_the_container_name_to_podman(root):
    engine = CannedPodman({"stop": "devpod-env-a-my_project\n"})
    service = a_service(root, engine)
    rows, _ = service.live()
    outcome = service.stop(rows[0].container)
    assert outcome.ok
    assert ["stop", "devpod-env-a-my_project"] in engine.calls


def test_a_stop_podman_refuses_is_reported_and_not_swallowed(root):
    engine = CannedPodman({"stop": _Ran(ok=False, reason="no such container")})
    service = a_service(root, engine)
    rows, _ = service.live()
    outcome = service.stop(rows[0].container)
    assert not outcome.ok
    assert outcome.detail == "no such container"


def test_nothing_on_this_page_builds_prunes_or_removes_anything():
    """The whole surface of the service, pinned as a list.

    The page this replaced offered a rebuild; that is the Launch page's now,
    beside the build it is one flag away from. Disk is the Reclaim page's. A
    statistics page that grew an act would be a fourth place to rebuild from.
    """
    public = sorted(
        name
        for name in vars(StatsService)
        if not name.startswith("_") and callable(getattr(StatsService, name))
    )
    assert public == ["live", "stop", "vault"]
