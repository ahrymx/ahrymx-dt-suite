"""The three update questions, and the fourth one that is refused.

What is being defended here, beyond "the arithmetic is right":

* **A verdict is never guessed.** `current`, `behind` and `unknown` are three
  answers, and the two ways of not knowing -- no local copy, and a registry
  that would not answer -- both land on `unknown` carrying different reasons.
  A page that showed `current` for an image it had never seen would be worse
  than one that showed nothing.
* **One registry ask per distinct base.** A vault whose environments all sit on
  `debian:trixie-slim` is the normal one, and a round trip per environment
  would make the page slower the more conventional the vault is.
* **An id is compared as an id, not as a string.** podman gives the same image
  id `sha256:`-prefixed, bare, and short, depending on which command printed
  it. Comparing the strings reports the entire vault as stale.

The engine is faked at the two digest methods rather than at the command table,
on purpose: the real `remote_digest` runs `skopeo` when `shutil.which` finds it,
so a test that answered canned commands would pass on this machine and shell
out to a registry on a developer's. `test_engine.py` is where the real one is
tested.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **475 passing, 0 failing** -- the suite less
`test_installer.py`, which no mutant in a Python file can reach.

    updates.py: `behind` and `current` swapped                           4 failures
    updates.py: ids compared as whole strings                            2
    updates.py: rebuild_argv drops --pull=newer                          2
    updates.py: containers() reason swallowed                            2
    updates.py: the remote digest is asked for per environment           1
    updates.py: an absent local copy reads as `behind`                   1
    updates.py: a foreign image's container is reported too              1
    updates.py: an unreadable current id counts as stale                 1
    updates.py: rebuild_argv builds a recipe that is not there           1
    updates.py: an empty base is not reported                            1

Four for the swapped verdict is the whole page in one line: `current` and
`behind` are the two answers anybody opens this for, and reversing them turns
"nothing to do" into "rebuild everything" in both directions at once.

Two for the id comparison is lower than it looks, and the arithmetic is worth
following, because it is the shape of a test that nearly proves nothing. The
mutant is `one[:shortest] == two[:shortest]` becoming `one == two`, and the
strings have already had their `sha256:` stripped by then -- so the mutant only
disagrees where the two forms are of DIFFERENT LENGTHS. Two of the four
same-image cases here are the same spelling twice and survive it; the two that
kill it are the twelve-character `podman ps` form against the seventy-one of
`image inspect --format {{.Id}}`, in both orders. Both orders are deliberate:
`min` is symmetric and a slice is not, and a comparison that truncated only the
left-hand side would pass one of them.
"""

from __future__ import annotations

import pytest
from fake_podman import DigestPodman

from devpods.core.models import ContainerInfo
from devpods.services.discovery import DiscoveryService
from devpods.services.updates import UpdatesService

LOCAL = "sha256:1111111111111111111111111111111111111111111111111111111111111111"
REMOTE = "sha256:2222222222222222222222222222222222222222222222222222222222222222"
BASE = "debian:trixie-slim"


def a_service(root, engine) -> UpdatesService:
    return UpdatesService(engine=engine, discovery=DiscoveryService(root))


def by_env(rows) -> dict[str, object]:
    return {row.dev_env: row for row in rows}


# -- the base image ----------------------------------------------------------


def test_matching_digests_are_current(root):
    engine = DigestPodman(local={BASE: (LOCAL, None)}, remote={BASE: (LOCAL, None)})
    rows, reason = a_service(root, engine).freshness()
    assert reason is None
    assert {row.state for row in rows} == {"current"}
    assert by_env(rows)["env-a"].base == BASE


def test_a_moved_tag_is_behind(root):
    engine = DigestPodman(local={BASE: (LOCAL, None)}, remote={BASE: (REMOTE, None)})
    rows, _ = a_service(root, engine).freshness()
    assert {row.state for row in rows} == {"behind"}
    row = by_env(rows)["ENV-B"]
    assert row.local_digest == LOCAL
    assert row.remote_digest == REMOTE


def test_the_registry_is_asked_once_per_distinct_base(root):
    # Both environments in the fixture sit on the default base.
    engine = DigestPodman(local={BASE: (LOCAL, None)}, remote={BASE: (LOCAL, None)})
    rows, _ = a_service(root, engine).freshness()
    assert len(rows) == 2
    assert engine.remote_asks == [BASE]
    assert engine.local_asks == [BASE]


def test_a_base_that_is_not_on_this_disk_is_unknown_and_not_behind(root):
    # The registry answers; it is the local copy that is missing. `behind`
    # would be a claim about a comparison that was never made.
    engine = DigestPodman(remote={BASE: (REMOTE, None)})
    rows, _ = a_service(root, engine).freshness()
    assert {row.state for row in rows} == {"unknown"}
    assert "no such image" in by_env(rows)["env-a"].reason


def test_a_registry_that_will_not_answer_is_unknown_with_its_reason(root):
    engine = DigestPodman(local={BASE: (LOCAL, None)})
    rows, _ = a_service(root, engine).freshness()
    assert {row.state for row in rows} == {"unknown"}
    assert by_env(rows)["env-a"].reason == "install skopeo"


def test_a_recipe_with_no_base_says_so_rather_than_asking_for_nothing(root, monkeypatch):
    engine = DigestPodman()
    service = a_service(root, engine)
    original = service.discovery.environments

    def blanked():
        environments = original()
        for env in environments:
            env.spec.base = ""
        return environments

    monkeypatch.setattr(service.discovery, "environments", blanked)
    rows, _ = service.freshness()
    assert {row.state for row in rows} == {"unknown"}
    assert "no base image" in by_env(rows)["env-a"].reason
    # And nothing was asked about the empty string.
    assert engine.remote_asks == []


def test_an_empty_vault_passes_discoverys_own_wording_through(tmp_path, monkeypatch):
    # Four things can be wrong with a root and discovery distinguishes them.
    # Flattening all four to "no environments" would lose the only sentence
    # that says which, so the reason is passed through rather than invented.
    monkeypatch.setenv("DEVPODS_ROOT", str(tmp_path))
    engine = DigestPodman()
    rows, reason = UpdatesService(engine=engine, discovery=DiscoveryService(tmp_path)).freshness()
    assert rows == []
    assert reason is not None
    assert "no environments in" in reason
    assert engine.remote_asks == []


def test_a_root_that_is_not_there_says_that_rather_than_that_it_is_empty(tmp_path, monkeypatch):
    missing = tmp_path / "gone"
    monkeypatch.setenv("DEVPODS_ROOT", str(missing))
    rows, reason = UpdatesService(
        engine=DigestPodman(), discovery=DiscoveryService(missing)
    ).freshness()
    assert rows == []
    assert reason is not None
    assert "does not exist" in reason


def test_an_empty_vault_has_nothing_running_on_an_old_image(tmp_path, monkeypatch):
    # Not an error: with no images of ours, no container can be behind one.
    # The root is the bases card's subject and it reports the reason once.
    monkeypatch.setenv("DEVPODS_ROOT", str(tmp_path))
    rows, reason = UpdatesService(
        engine=DigestPodman(), discovery=DiscoveryService(tmp_path)
    ).stale_containers()
    assert rows == []
    assert reason is None


# -- the rebuild -------------------------------------------------------------


def test_the_rebuild_pulls_a_newer_base_and_tags_the_environment(root):
    service = a_service(root, DigestPodman())
    env = service.discovery.resolve("env-a")
    argv = UpdatesService.rebuild_argv(env)
    assert argv is not None
    assert "--pull=newer" in argv
    assert "devpod-env-a:latest" in argv
    assert argv[:2] == ["podman", "build"]


def test_an_environment_with_no_recipe_has_no_rebuild(root):
    service = a_service(root, DigestPodman())
    env = service.discovery.resolve("env-a")
    env.containerfile = None
    assert UpdatesService.rebuild_argv(env) is None


# -- the containers ----------------------------------------------------------


def a_container(name: str, image: str, image_id: str, running: bool = True) -> ContainerInfo:
    return ContainerInfo(
        id=image_id[:12], name=name, image=image, image_id=image_id, running=running
    )


def test_a_container_on_a_superseded_image_is_reported(root):
    engine = DigestPodman(
        ids={"devpod-env-a:latest": (REMOTE, None)},
        containers_answer=(
            [a_container("devpod-env-a-my_project", "devpod-env-a:latest", LOCAL)],
            None,
        ),
    )
    rows, reason = a_service(root, engine).stale_containers()
    assert reason is None
    assert len(rows) == 1
    assert rows[0].dev_env == "env-a"
    assert rows[0].running_image_id == LOCAL
    assert rows[0].current_image_id == REMOTE


def test_a_container_on_the_current_image_is_not_reported(root):
    engine = DigestPodman(
        ids={"devpod-env-a:latest": (LOCAL, None)},
        containers_answer=(
            [a_container("devpod-env-a-my_project", "devpod-env-a:latest", LOCAL)],
            None,
        ),
    )
    rows, _ = a_service(root, engine).stale_containers()
    assert rows == []


@pytest.mark.parametrize(
    "running, current",
    [
        ("1111111111111111111111111111111111111111111111111111111111111111", LOCAL),
        ("111111111111", LOCAL),
        (LOCAL, "111111111111"),
    ],
)
def test_the_same_id_in_podmans_three_spellings_is_not_stale(root, running, current):
    # `podman ps` gives twelve characters, `image inspect` gives seventy-one
    # with a `sha256:` on the front. A whole-string compare calls all of these
    # stale, which is the entire vault.
    engine = DigestPodman(
        ids={"devpod-env-a:latest": (current, None)},
        containers_answer=(
            [a_container("devpod-env-a-my_project", "devpod-env-a:latest", running)],
            None,
        ),
    )
    rows, _ = a_service(root, engine).stale_containers()
    assert rows == []


def test_somebody_elses_container_is_not_this_pages_business(root):
    engine = DigestPodman(
        ids={"postgres:16": (REMOTE, None)},
        containers_answer=([a_container("some-db", "postgres:16", LOCAL)], None),
    )
    rows, _ = a_service(root, engine).stale_containers()
    assert rows == []
    # Not even asked about: the image is not one of ours.
    assert engine.id_asks == []


def test_an_image_id_that_cannot_be_read_is_not_evidence_of_staleness(root):
    engine = DigestPodman(
        containers_answer=(
            [a_container("devpod-env-a-my_project", "devpod-env-a:latest", LOCAL)],
            None,
        ),
    )
    rows, reason = a_service(root, engine).stale_containers()
    assert rows == []
    assert reason is None


def test_a_podman_that_cannot_list_containers_says_why(root):
    engine = DigestPodman(containers_answer=([], "podman ps failed: exit 125"))
    rows, reason = a_service(root, engine).stale_containers()
    assert rows == []
    assert reason == "podman ps failed: exit 125"


def test_the_current_id_is_read_once_per_image(root):
    engine = DigestPodman(
        ids={"devpod-env-a:latest": (REMOTE, None)},
        containers_answer=(
            [
                a_container("devpod-env-a-my_project", "devpod-env-a:latest", LOCAL),
                a_container("devpod-env-a-other", "devpod-env-a:latest", LOCAL),
            ],
            None,
        ),
    )
    rows, _ = a_service(root, engine).stale_containers()
    assert len(rows) == 2
    assert engine.id_asks == ["devpod-env-a:latest"]


def test_stopping_goes_through_to_the_engine(root):
    engine = DigestPodman()
    container = a_container("devpod-env-a-my_project", "devpod-env-a:latest", LOCAL)
    outcome = a_service(root, engine).stop(container)
    assert engine.stopped == ["devpod-env-a-my_project"]
    assert outcome.ok
