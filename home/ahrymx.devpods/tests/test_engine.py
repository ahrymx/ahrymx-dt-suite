"""Rootless podman, asked questions -- with the answers canned.

There is no podman on this machine and none in CI's `debian:trixie-slim`, which
makes the fake mandatory rather than convenient: a test that read the real
engine would pass with every parser broken, because every parser would be handed
nothing. `CannedPodman` substitutes `_run`, the single place a subprocess is
started, so everything above it here is the real code (see
`tests/fake_podman.py`).

Three things are asserted that are not parsing:

* **`shutil.which` is asked first.** A missing podman has to become a NAMED
  reason on the page, not an exception and not an empty list -- the bash tool
  exited 127 with a message that scrolled past, and that is the failure this
  whole service shape exists to replace.
* **A size may arrive as an int or as `"1.7GB (20%)"`.** Current podman gives
  `RawSize`; older podman gives humanised strings. Reading only one is how every
  figure on the reclaim page becomes zero on somebody's machine.
* **stderr is kept verbatim.** A podman refusal names what it refused, and
  editing that helps nobody.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **431 passing, 0 failing** -- the Phase-3 suite less
`test_installer.py`, which no mutant in a Python file can reach. Phase 4 took
the suite to 475 and re-measured only the rows it added, so these are the
Phase-3 numbers: a count is a fact about a suite at a moment.

    engine.py: _bytes_from ignores the unit suffix                 6 failures
    engine.py: Names parsed with partition instead of rpartition   1
    engine.py: Official read as bool() alone                       1
    engine.py: Total/Active put through _bytes_from                1
    engine.py: _bytes_from reads Size before RawSize               1
    engine.py: _run stops asking shutil.which                      1
    engine.py: a non-zero exit reported as `exit N` only           1
    engine.py: a timeout reported as a generic failure             1
    engine.py: dangling decided only by the Dangling field         1
    engine.py: empty stdout treated as unreadable JSON             1
    engine.py: prune accepts any kind                              1
    engine.py: ps State compared case-sensitively                  1
    engine.py: remote_digest stops naming skopeo                   1
    engine.py: _load_state stops asking shutil.which               0

**The zero is on record rather than repaired.** `_load_state` asking
`shutil.which` is genuinely redundant: `_run` asks the same question before
starting a subprocess, so the `EngineState` built without the check is
identical, field for field, to the one built with it. The proof is the row above
it -- `_run stops asking shutil.which` measures 1 -- so the question is asked
once and tested once, and the copy in `_load_state` is an early return, not a
second guard. Removing both would not measure zero.
"""

from __future__ import annotations

import subprocess

import pytest
from fake_podman import CannedPodman, StreamingPodman, fixture

import devpods.services.engine as engine_module
from devpods.services.engine import PodmanService, _bytes_from, _Ran, _when

# -- the probe ---------------------------------------------------------------


def test_a_missing_podman_is_a_named_reason(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda _name: None)
    service = PodmanService()
    state = service.get_state()
    assert state.available is False
    assert "apt install podman" in (state.unavailable_reason or "")


def test_a_missing_podman_stops_every_command_before_it_starts(monkeypatch):
    # `which` first, not a failed Popen: a page asking four questions would
    # otherwise pay four process spawns to be told the same thing.
    monkeypatch.setattr(engine_module.shutil, "which", lambda _name: None)

    def refuse(*args, **kwargs):
        raise AssertionError("no subprocess should be started")

    monkeypatch.setattr(engine_module.subprocess, "run", refuse)
    service = PodmanService()
    images, reason = service.images()
    assert images == []
    assert "apt install podman" in (reason or "")


def test_the_probe_reads_version_and_rootless(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    document = '{"version": {"Version": "5.4.1"}, "host": {"security": {"rootless": true}}}'

    class Probed(PodmanService):
        def _run(self, args, timeout):
            assert args[:1] == ["info"]
            return _Ran(ok=True, stdout=document)

    state = Probed().get_state()
    assert state.available is True
    assert state.version == "5.4.1"
    assert state.rootless is True


def test_unreadable_info_is_unavailable_with_a_reason(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")

    class Garbled(PodmanService):
        def _run(self, args, timeout):
            return _Ran(ok=True, stdout="not json at all")

    state = Garbled().get_state()
    assert state.available is False
    assert "could not be read" in (state.unavailable_reason or "")


# -- how a command fails -----------------------------------------------------


def test_a_non_zero_exit_keeps_stderr_verbatim(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    message = 'Error: devpod-x:latest: image not known'
    monkeypatch.setattr(
        engine_module.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 125, "", message + "\n"),
    )
    _, reason = PodmanService().images()
    assert reason == message


def test_an_exit_with_no_stderr_at_least_names_the_code(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        engine_module.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 7, "", "  \n"),
    )
    _, reason = PodmanService().images()
    assert reason == "exit 7"


def test_a_timeout_says_which_command_and_how_long(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")

    def expire(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout", 0))

    monkeypatch.setattr(engine_module.subprocess, "run", expire)
    _, reason = PodmanService().images()
    assert "podman images" in (reason or "")
    assert "did not finish within" in (reason or "")


def test_a_podman_that_cannot_be_run_says_so(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")

    def blow_up(*args, **kwargs):
        raise OSError("Permission denied")

    monkeypatch.setattr(engine_module.subprocess, "run", blow_up)
    _, reason = PodmanService().images()
    assert "could not be run" in (reason or "")
    assert "Permission denied" in (reason or "")


def test_unreadable_json_is_a_reason_naming_the_command():
    service = CannedPodman({"images --format json": "{{{ not json"})
    images, reason = service.images()
    assert images == []
    assert "unreadable JSON" in (reason or "")


def test_no_output_at_all_is_an_empty_list_not_an_error():
    # `podman images` on a machine with no images prints nothing on some
    # versions, and an error there would read as a broken page.
    service = CannedPodman({"images --format json": ""})
    images, reason = service.images()
    assert images == []
    assert reason is None


# -- images ------------------------------------------------------------------


def test_images_are_read_from_the_fixture():
    images, reason = CannedPodman().images()
    assert reason is None
    assert [i.reference for i in images] == [
        "localhost/devpod-env-a:latest",
        "docker.io/library/debian:trixie-slim",
        "<none>:<none>",
    ]
    assert images[0].size == 412827648


def test_an_image_with_no_repository_is_dangling():
    images, _ = CannedPodman().images()
    assert images[2].dangling is True
    assert images[0].dangling is False


def test_a_repository_is_recovered_from_Names_when_the_field_is_absent():
    # Older podman omits Repository/Tag and gives only Names. rpartition, not
    # partition: `docker.io/library/debian:trixie-slim` has two colons' worth
    # of ambiguity and the tag is after the LAST one.
    document = '[{"Id": "abc", "Names": ["registry:5000/team/app:v2"], "Size": 1}]'
    images, _ = CannedPodman({"images --format json": document}).images()
    assert images[0].repository == "registry:5000/team/app"
    assert images[0].tag == "v2"


def test_a_name_with_no_tag_at_all_keeps_the_whole_name():
    document = '[{"Id": "abc", "Names": ["localhost/x"], "Size": 1}]'
    images, _ = CannedPodman({"images --format json": document}).images()
    assert images[0].repository == "localhost/x"
    assert images[0].tag == ""


def test_a_list_that_is_not_a_list_is_a_reason():
    service = CannedPodman({"images --format json": '{"Images": []}'})
    images, reason = service.images()
    assert images == []
    assert "not a list" in (reason or "")


def test_created_is_read_as_unix_seconds_or_as_rfc_3339():
    images, _ = CannedPodman().images()
    assert images[0].created is not None and images[0].created.year == 2025
    assert images[1].created is not None and images[1].created.year == 2026


@pytest.mark.parametrize("value", [None, "", "not a date", [], {}])
def test_an_unreadable_creation_time_is_simply_absent(value):
    assert _when(value) is None


# -- containers --------------------------------------------------------------


def test_containers_are_read_with_their_running_state():
    containers, reason = CannedPodman().containers()
    assert reason is None
    assert [c.name for c in containers] == ["devpod-env-a-my_project", "devpod-env-b-notes"]
    assert containers[0].running is True
    assert containers[1].running is False
    assert containers[1].status == "Exited (0) 2 hours ago"


def test_the_running_state_is_compared_without_case():
    # podman has reported both "running" and "Running".
    document = '[{"Id": "a", "Names": ["x"], "State": "Running"}]'
    containers, _ = CannedPodman({"ps -a --format json": document}).containers()
    assert containers[0].running is True


def test_the_image_id_is_kept_because_that_is_how_staleness_is_spotted():
    containers, _ = CannedPodman().containers()
    assert containers[0].image_id.startswith("9f1bcb2a")


# -- sizes -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1024, 1024),
        (1024.6, 1024),
        ("0B", 0),
        ("512kB", 512_000),
        ("1.7GB", 1_700_000_000),
        ("340MB (20%)", 340_000_000),
        ("4.2 TB", 4_200_000_000_000),
        ("1.5GiB", 1_500_000_000),
        ("", 0),
        ("unknown", 0),
        (None, 0),
        (True, 0),
    ],
)
def test_a_size_may_arrive_as_an_int_or_as_a_humanised_string(value, expected):
    assert _bytes_from(value) == expected


def test_disk_usage_prefers_the_raw_integers():
    rows, reason = CannedPodman().disk_usage()
    assert reason is None
    assert [r.kind for r in rows] == ["Images", "Containers", "Local Volumes"]
    assert rows[0].size == 494406860          # RawSize, not "494.4MB"
    assert rows[0].reclaimable == 81579212    # RawReclaimable, not "81.6MB (16%)"


def test_disk_usage_falls_back_to_the_humanised_strings():
    # The shape older podman emits. Without this every figure on the reclaim
    # page is zero, which looks like "nothing to reclaim".
    service = CannedPodman({"system df --format json": fixture("system-df-humanised.json")})
    rows, _ = service.disk_usage()
    assert rows[0].size == 1_700_000_000
    assert rows[0].reclaimable == 340_000_000


def test_total_and_active_are_counts_not_sizes():
    # Four images, two of them in use. Through _bytes_from a count would still
    # parse, and silently mean something else.
    rows, _ = CannedPodman().disk_usage()
    assert (rows[0].total, rows[0].active) == (3, 1)


# -- search ------------------------------------------------------------------


def test_search_reads_the_registry_rows():
    hits, reason = CannedPodman().search("debian")
    assert reason is None
    assert hits[0].name == "docker.io/library/debian"
    assert hits[0].stars == 4871


def test_official_is_the_marker_being_non_empty_not_merely_present():
    # podman gives `"Official": "[OK]"` or `"Official": ""`, and both are
    # strings: bool() alone would call every row official.
    hits, _ = CannedPodman().search("debian")
    assert hits[0].official is True
    assert hits[1].official is False


def test_an_empty_search_term_asks_nothing():
    service = CannedPodman()
    hits, reason = service.search("   ")
    assert (hits, reason) == ([], None)
    assert service.calls == []


def test_search_passes_the_limit_through():
    service = CannedPodman()
    service.search("debian", limit=5)
    assert ["--limit", "5"] == [a for a in service.calls[0] if a in ("--limit", "5")]


# -- inspection --------------------------------------------------------------


def test_inspect_image_unwraps_the_single_element_list():
    document, reason = CannedPodman().inspect_image("debian:trixie-slim")
    assert reason is None
    assert document["Architecture"] == "amd64"


def test_inspect_image_of_something_that_answers_nothing_says_so():
    service = CannedPodman({"image inspect": "[]"})
    document, reason = service.inspect_image("gone")
    assert document == {}
    assert "nothing readable" in (reason or "")


def test_image_exists_asks_podman_rather_than_listing_everything():
    service = CannedPodman(images_built=("devpod-env-a:latest",))
    assert service.image_exists("devpod-env-a:latest") is True
    assert service.image_exists("devpod-env-z:latest") is False
    assert service.calls[0][:2] == ["image", "exists"]


def test_image_id_and_digest_strip_the_trailing_newline():
    service = CannedPodman({
        "image inspect --format {{.Id}}": "sha256:abc\n",
        "image inspect --format {{.Digest}}": "sha256:def\n",
    })
    assert service.image_id("x") == ("sha256:abc", None)
    assert service.image_digest("x") == ("sha256:def", None)


# -- freshness ---------------------------------------------------------------


def test_without_skopeo_the_reason_names_the_tool_to_install(monkeypatch):
    # A freshness page showing "unknown" for every environment with no reason
    # is indistinguishable from one that is broken.
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: None)
    service = CannedPodman({"manifest inspect": _Ran(ok=False, reason="no such host")})
    digest, reason = service.remote_digest("debian:trixie-slim")
    assert digest == ""
    assert "skopeo" in (reason or "")
    assert "no such host" in (reason or "")


def test_podman_manifest_inspect_answers_when_it_can(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: None)
    service = CannedPodman({"manifest inspect": '{"digest": "sha256:aaa"}'})
    assert service.remote_digest("debian:trixie-slim") == ("sha256:aaa", None)


def test_a_manifest_with_no_digest_still_says_to_install_skopeo(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: None)
    service = CannedPodman({"manifest inspect": '{"schemaVersion": 2}'})
    digest, reason = service.remote_digest("x")
    assert digest == ""
    assert "skopeo" in (reason or "")


def test_skopeo_is_preferred_when_it_is_there(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    seen: list[list[str]] = []

    def fake_run(argv, **kwargs):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "sha256:from-skopeo\n", "")

    monkeypatch.setattr(engine_module.subprocess, "run", fake_run)
    digest, reason = PodmanService().remote_digest("debian:trixie-slim")
    assert (digest, reason) == ("sha256:from-skopeo", None)
    assert seen[0][0] == "skopeo"
    assert seen[0][-1] == "docker://debian:trixie-slim"


def test_a_skopeo_refusal_is_reported_with_its_own_words(monkeypatch):
    monkeypatch.setattr(engine_module.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        engine_module.subprocess,
        "run",
        lambda argv, **k: subprocess.CompletedProcess(argv, 1, "", "unauthorized\n"),
    )
    digest, reason = PodmanService().remote_digest("private/x")
    assert digest == ""
    assert "unauthorized" in (reason or "")


# -- acts --------------------------------------------------------------------


def test_removing_an_image_reports_the_reference_either_way():
    ok = CannedPodman({"image rm": "deadbeef\n"}).remove_image("devpod-x:latest")
    assert ok.ok and "devpod-x:latest" in ok.message
    bad = CannedPodman({"image rm": _Ran(ok=False, reason="image is in use")})
    outcome = bad.remove_image("devpod-x:latest")
    assert not outcome.ok
    assert outcome.detail == "image is in use"


def test_removing_an_image_can_be_forced():
    service = CannedPodman({"image rm": ""})
    service.remove_image("x", force=True)
    assert "--force" in service.calls[0]


def test_stopping_a_container_names_it():
    service = CannedPodman({"stop": ""})
    assert service.stop_container("devpod-env-a-p").ok
    assert service.calls[0] == ["stop", "devpod-env-a-p"]


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("images", ["image", "prune", "--force"]),
        ("containers", ["container", "prune", "--force"]),
        ("cache", ["builder", "prune", "--force"]),
    ],
)
def test_each_prune_is_its_own_command(kind, expected):
    service = CannedPodman({" ".join(expected): "reclaimed 0B\n"})
    assert service.prune(kind).ok
    assert service.calls[0] == expected


def test_pruning_something_that_is_not_a_category_is_refused_without_running():
    # A typo'd kind must not fall through to a prune of something else.
    service = CannedPodman()
    outcome = service.prune("everything")
    assert not outcome.ok
    assert service.calls == []


# -- streaming ---------------------------------------------------------------


def test_a_stream_that_cannot_be_started_is_a_reason_not_an_exception():
    # The real `stream` asks shutil.which first, and there is no podman here.
    stream, reason = PodmanService().stream(["podman", "build", "-t", "x", "."])
    assert stream is None
    assert "podman is not installed" in (reason or "")


def test_a_stream_of_something_that_is_not_podman_names_that_binary():
    stream, reason = PodmanService().stream(["buildah", "bud", "."])
    assert stream is None
    assert "buildah is not installed" in (reason or "")


def test_the_stub_stream_is_read_the_way_a_real_one_is():
    service = StreamingPodman(build_lines=["STEP 1/1", "COMMIT"])
    stream, reason = service.stream(["podman", "build", "-t", "x", "."])
    assert reason is None
    assert list(stream.lines()) == ["STEP 1/1", "COMMIT"]


def test_pull_argv_is_built_here_so_the_page_can_show_it():
    assert PodmanService.pull_argv("debian:trixie-slim") == [
        "podman", "pull", "debian:trixie-slim",
    ]


# -- added after measurement -------------------------------------------------
#
# Three mutants measured zero against the fixtures above, each because the
# fixture happened to agree with the mutant. The fixtures stay as they are --
# they are podman's documented shape -- and the distinguishing cases are
# written inline here instead.


def test_a_count_that_arrives_as_a_string_is_not_a_count():
    # `_count` refuses anything but an int, and `_bytes_from` would happily
    # parse "4". Putting Total through the size reader measured zero while
    # every fixture count was an int, which is every count podman emits today.
    document = '[{"Type": "Images", "Total": "4", "Active": "2", "RawSize": 10}]'
    rows, _ = CannedPodman({"system df --format json": document}).disk_usage()
    assert (rows[0].total, rows[0].active) == (0, 0)
    assert rows[0].size == 10


def test_an_image_with_no_names_and_no_dangling_field_is_still_dangling():
    # Deciding only by `Dangling` measured zero: the fixture's untagged image
    # carries both. Older podman emits neither for an image whose tags have
    # been removed, and an untagged image with a repository of "" is exactly
    # what the reclaim page is for.
    document = '[{"Id": "abc", "Names": [], "Size": 1}]'
    images, _ = CannedPodman({"images --format json": document}).images()
    assert images[0].dangling is True
    assert images[0].reference == "<none>:<none>"


def test_an_official_marker_of_only_spaces_is_not_official():
    # `bool()` alone measured zero against `"Official": ""`. A marker of blanks
    # is the shape that tells the two apart, and it is what a registry that
    # pads its columns sends.
    document = '[{"Name": "x", "Official": "   "}]'
    hits, _ = CannedPodman({"search --format json": document}).search("x")
    assert hits[0].official is False
