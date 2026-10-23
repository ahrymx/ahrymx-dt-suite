"""The page that answers "what is this image, and is anything using it".

Three rules are asserted here, and they are the three things the page knows
that `podman images` on its own does not.

* **An image is joined to its containers by id, not by reference.** A container
  keeps running on the image it started from after the tag has moved to a new
  build, so matching on `localhost/devpod-env-a:latest` would credit the new
  image with the old one's container -- backwards for a Remove button whose
  whole question is "is anything using this".
* **A dangling image is shown, and is read and removed by id.** It is where the
  disk went, so hiding it would hide the answer; it has no reference, so both
  `image rm` and `image inspect` take its id.
* **The card under the list is the row under the cursor, and is not a toggle.**
  It used to be an Inspect button whose two states had to be explained. Now it
  is always there and answers to the arrow key -- repainted in place rather
  than by a rebuild, because a rebuild would re-read `podman images` and move
  the cursor out from under the key that caused it.

What this page no longer does has two tests of its own rather than a gap.
Setting an environment's base image was a third card here, with an environment
chooser on it, which meant the page about podman's disk wrote `devpods.toml`
and re-rendered a Containerfile block. `base` is a field in the Containerfile
page's answers window, which is where it was always written from; nine tests
went with the card, and the three outcomes its confirmation enumerated are what
that page's Block column and recipe card now draw. Its wizard door went too:
the dead end it answered -- "there is no environment to give a base image to"
-- cannot occur on a page that has nothing to say about an empty vault.

Mutants planted one at a time, the suite run, the file restored, the count
recorded. Baseline: **531 passing, 0 failing**. Rows marked
with a dagger are this round's and were measured against that suite; the rest
are Phase-3 numbers against **431**, the suite less `test_installer.py`, which
no mutant in a Python file can reach -- a count is a fact about a suite at a
moment.

    images.py: the card describes the first image, not the cursor's †    7 failures
    images.py: images are joined to containers by reference              4
    images.py: the Selected image card is empty on the first draw †      3
    images.py: a dangling image is inspected by its empty reference †    2
    images.py: a highlighted row rebuilds the page †                     2
    images.py: moving the image cursor does not repaint the card †       2
    images.py: Remove is offered for an image in use                     1
    images.py: a dangling image is removed by reference                  1
    images.py: a failed inspect is drawn as an empty card †              1
    images.py: a stopped container is not marked stopped                 1
    images.py: an image's labels are not shown                           1
    images.py: the Remove dialog drops the bytes                         1
    images.py: the card is drawn even when the list could not be read †  1
    images.py: the dangling sentence is dropped                          1
    images.py: the disk figure is one image's, not the sum               1
    images.py: the images fill is not prevented from announcing †        1
    images.py: the layer count is not counted                            1

A highlight handler that rebuilds was worth **thirty** failures through Phase
4, and is worth two now. That fall is the point rather than a weakening. It was
thirty because the rebuild never settled: `DataTable.add_row` announces a
`RowHighlighted` for row 0, the rebuilt table announced it again, and nearly
every test in this file touches that table, so nearly every test hung and the
harness's wait failed rather than an assertion. Wrapping the fill in `prevent`
broke the loop -- a rebuild now re-fills, announces nothing and settles -- so
what the mutant costs is the body being thrown away under the arrow key that
caused it, which only `id(table)` can see.

It used to be the one kind of row in this package whose number was approximate,
because a timeout count depends on machine load: this mutant measured 29 and 30
on two runs of the same sweep, and the mounts page's version measured 8, 10 and
11. Both are assertion counts now, which is the better reason to trust them.
What the row is for is that it is not zero.

Four for matching containers by reference is the rule in the docstring above,
and it is low only because the fixtures contain one image a container is on.
That is the case the number is about: `localhost/devpod-env-a:latest` and the
dangling image below it were the *same* reference until a build moved the tag,
so the join has to be by id, and the Remove button is the control that gets it
wrong in the dangerous direction.

**One row is here because it first measured zero**, and it is the one worth
reading twice. `build` used to clear a remembered `_inspecting` id when its
image left the list, and `_remove_answered` cleared it too; both measured zero,
because the lookup that answered to it drew nothing when the id was absent from
the list it had just read. No ordering distinguished them -- including an image
removed by somebody else's `podman rmi` between rebuilds -- so the two
clearings were deleted. What replaced the id is the *position*, which is also
what makes the Selected image card right by construction: there is nothing to
clear, because `min(self._row, len(self._images) - 1)` is a row that exists.
The mutant now disables the clamp itself.

**Nine rows went away with the two cards this page lost, and two more were
replaced.** `base is not written into the spec` was the largest at 3; seven
others were worth 1 each -- the base card drawn with no images, the base
controls not following the cursor, a dangling image offered as a base, a
not-a-pair Containerfile taking the no-block branch, `_selected_env` ignoring
the app's environment, choosing an environment not telling the app, and Inspect
unable to put its own card away -- and `app.py: the Local page is built without
discovery` went with them, because the page no longer takes a discovery
service. The two replaced are `a dangling image is inspected by reference`,
which the Selected image card's own read measures, and `the details card is
drawn for an image that has gone`, which is the clamp row above.

**Two rows measured zero here, and in both the fill's own announcement was
answering for the code.** The Selected image card was painted by the row-0
highlight `add_row` posts, so dropping the explicit paint after the fill
changed nothing -- and the `prevent` that stops that announcement changed
nothing either, because the cursor restore puts the card right in the end. The
pair is separable only by counting arrivals, which
`test_the_pages_own_fill_never_reaches_the_highlight_handler` does. The same
two rows, with the same mechanism and the same repair, are on the Mounts page;
this one is where the shape was copied from.
"""

from __future__ import annotations

import json
from pathlib import Path

import tomllib
from fake_podman import CannedPodman, fixture
from textual.widgets import Button, DataTable, Label, Static
from ui_helpers import answer_dialog, press_button, wait_built, watch_highlights

from devpods.core.containerfile import MARKER_CLOSE, MARKER_OPEN
from devpods.services.engine import _Ran
from devpods.ui.app import DevpodsApp
from devpods.ui.views.images import ImagesView
from devpods.ui.widgets.status_card import StatusCard

SIZE = (140, 45)

DEVPOD_IMAGE_ID = "9f1bcb2a3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f"
DEBIAN_IMAGE_ID = "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b"
DANGLING_IMAGE_ID = "deadbeef00112233445566778899aabbccddeeff00112233445566778899aabb"
DEBIAN_REFERENCE = "docker.io/library/debian:trixie-slim"


def an_app(root, engine=None, **kwargs) -> DevpodsApp:
    app = DevpodsApp(root=root, initial_category="local", **kwargs)
    app.engine = engine or CannedPodman({"image rm": "untagged\n"})
    return app


def text_of(widget) -> str:
    return str(widget.render())


def page_text(view) -> str:
    """Everything the page has written down.

    `Static` rather than `Label`, and `render()` rather than `.renderable`:
    `Label` is a `Static` subclass, so one query covers both the hint lines and
    the details block, and `render()` is what each of them actually answers to
    in this version of Textual.
    """
    return "\n".join(text_of(widget) for widget in view.query(Static))


def card_titles(view) -> list[str]:
    return [str(card.title) for card in view.query(StatusCard)]


def rows_of(table: DataTable) -> list[list[str]]:
    return [
        [str(cell) for cell in table.get_row_at(index)]
        for index in range(table.row_count)
    ]


def image_rows(view) -> list[list[str]]:
    return rows_of(view.query_one("#table-images", DataTable))


async def highlight(view, pilot, row: int) -> None:
    """Put the cursor on a row the way an arrow key would."""
    table = view.query_one("#table-images", DataTable)
    table.cursor_coordinate = (row, 0)
    await pilot.pause()


class ForgettingPodman(CannedPodman):
    """A podman whose image list actually shrinks when one is removed.

    `CannedPodman` answers from a fixed table, which is right for every test
    about parsing and wrong for the two about what the page shows *after* a
    removal: with a static list the image comes back, and a page that failed to
    forget it would pass.
    """

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._images = json.loads(fixture("images.json"))
        self.removed: list[str] = []

    def _run(self, args: list[str], timeout: float) -> _Ran:
        if args[:2] == ["image", "rm"]:
            self.calls.append(list(args))
            target = args[-1]
            self.removed.append(target)
            self._images = [
                entry
                for entry in self._images
                if entry.get("Id") != target
                and f"{entry.get('Repository')}:{entry.get('Tag')}" != target
            ]
            return _Ran(ok=True, stdout="untagged\n")
        if args[:3] == ["images", "--format", "json"]:
            self.calls.append(list(args))
            return _Ran(ok=True, stdout=json.dumps(self._images))
        return super()._run(args, timeout)


def write_recipe(root: Path, body: str) -> Path:
    path = root / "env-a" / "Containerfile"
    path.write_text(body, encoding="utf-8")
    return path


def adopted_recipe(root: Path) -> Path:
    """env-a's Containerfile with a devpods block in it, and lines of its own."""
    return write_recipe(
        root,
        f"{MARKER_OPEN}\nFROM debian:trixie-slim\nRUN echo generated\n{MARKER_CLOSE}\n"
        "\n# mine, and not devpods' to touch\nRUN echo mine\n",
    )


def toml_of(root: Path, env: str = "env-a") -> dict:
    return tomllib.loads((root / env / "devpods.toml").read_text(encoding="utf-8"))


# -- podman is not here ------------------------------------------------------


async def test_a_missing_podman_is_a_panel_with_the_reason_on_it(root):
    engine = CannedPodman(available=False, unavailable_reason="podman exited 125 while probing")
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "podman exited 125 while probing" in page_text(view)
        assert len(view.query("#table-images")) == 0
        assert view.query_one("#btn-engine-recheck", Button)


# -- the table ---------------------------------------------------------------


async def test_every_image_is_a_row_with_its_reference_size_and_age(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = image_rows(view)
        assert [row[0] for row in rows] == [
            "localhost/devpod-env-a:latest",
            DEBIAN_REFERENCE,
            "<none>:<none>",
        ]
        assert [row[1] for row in rows] == [
            DEVPOD_IMAGE_ID[:12],
            DEBIAN_IMAGE_ID[:12],
            DANGLING_IMAGE_ID[:12],
        ]
        # Powers of 1000, as podman prints them: 412827648 is 412.8 MB and not
        # 393.7 MiB, because a page that disagreed with `podman images` by 7%
        # would send somebody looking for the difference.
        assert rows[0][2] == "413 MB"
        assert rows[1][2] == "80.5 MB"


async def test_the_container_on_an_image_is_named_in_its_row(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = image_rows(view)
        assert rows[0][4] == "devpod-env-a-my_project"
        # Nothing is on the other two, and the blank is a dash rather than an
        # empty cell: "nothing here to say" has one spelling in this program.
        assert rows[1][4] == "—"
        assert rows[2][4] == "—"


async def test_a_stopped_container_is_named_as_stopped(root):
    # Both halves matter: the image is not free to remove, and the person has
    # to know the container is already stopped or they will go looking for one
    # to stop.
    containers = json.dumps(
        [
            {
                "Id": "cc00",
                "Names": ["devpod-env-a-old"],
                "Image": DEBIAN_REFERENCE,
                "ImageID": DEBIAN_IMAGE_ID,
                "State": "exited",
                "Status": "Exited (0) 2 hours ago",
            }
        ]
    )
    app = an_app(root, CannedPodman({"ps -a --format json": containers}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert image_rows(view)[1][4] == "devpod-env-a-old (stopped)"


async def test_an_image_is_joined_to_its_container_by_id_not_by_reference(root):
    """The container's `Image` string says the new build; its id says the old.

    This is what podman actually reports after a rebuild: the tag has moved to
    a fresh image, and the running container is still on the one it started
    from, which is now dangling. Matching on the reference would put the
    container on the newly built image -- the one that is safe to remove --
    and leave the dangling one looking unused.
    """
    containers = json.dumps(
        [
            {
                "Id": "aa11",
                "Names": ["devpod-env-a-my_project"],
                "Image": "localhost/devpod-env-a:latest",
                "ImageID": DANGLING_IMAGE_ID,
                "State": "running",
                "Status": "Up 3 minutes",
            }
        ]
    )
    app = an_app(root, CannedPodman({"ps -a --format json": containers}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        rows = image_rows(view)
        assert rows[2][4] == "devpod-env-a-my_project"
        assert rows[0][4] == "—"


async def test_the_card_says_how_many_images_and_how_much_disk(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "3 image(s)" in text
        assert "494 MB on disk" in text
        assert "1 of them dangling" in text


async def test_no_images_says_where_one_comes_from(root):
    app = an_app(root, CannedPodman({"images --format json": "[]"}))
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        text = page_text(view)
        assert "no images yet" in text
        assert "Launch" in text and "Registry" in text
        assert len(view.query("#table-images")) == 0
        # No base card either: there is no image to set as one.
        assert "Set as an environment's base image" not in card_titles(view)


async def test_a_read_that_failed_is_shown_rather_than_an_empty_list(root):
    engine = CannedPodman(
        {"images --format json": _Ran(ok=False, reason="permission denied talking to podman")}
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "permission denied talking to podman" in page_text(view)
        assert len(view.query("#table-images")) == 0


async def test_highlighting_a_row_does_not_rebuild_the_page(root):
    # Asserted as table identity, because a rebuilt page draws a table that
    # looks the same -- and identity is now the only thing that can see it. The
    # fill is wrapped in `prevent`, so a rebuilding handler no longer loops on
    # its own announcement; it just throws the page away under the arrow key.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        table = view.query_one("#table-images", DataTable)
        before = (id(table), table.row_count)
        await highlight(view, pilot, 1)
        await highlight(view, pilot, 2)
        table_now = view.query_one("#table-images", DataTable)
        assert (id(table_now), table_now.row_count) == before
        assert view._row == 2


async def test_the_pages_own_fill_never_reaches_the_highlight_handler(root, monkeypatch):
    """The same assertion the Mounts and Launch pages make, for the same reason.

    `prevent` around the fill does not change where the cursor ends up, so
    removing it measured **zero** against every other test here. What it
    changes is whether the handler is entered for a move nobody made: the first
    `add_row` announces a highlight for row 0, and the only way to see the
    refusal is to count arrivals. It is also what makes the explicit
    `_refresh_detail()` after the fill the one paint that answers, which is
    what the Selected-image rows measure.
    """
    heard = watch_highlights(monkeypatch, ImagesView)
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert heard == []
        # Scoped to the fill: the person's own move still arrives.
        await highlight(view, pilot, 1)
    assert heard == ["table-images"]


# -- the Selected image card -------------------------------------------------


def detail_text(view) -> str:
    return text_of(view.query_one("#image-detail", Static))


async def test_the_card_draws_the_fields_worth_a_line(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 1)
        text = detail_text(view)
        assert f"Image: {DEBIAN_REFERENCE}" in text
        assert f"Id: {DEBIAN_IMAGE_ID}" in text
        assert "Digest: sha256:2b7f0dcb" in text
        assert "Architecture: amd64" in text
        # Counted rather than listed: two layers is the useful fact, and the
        # sha256 of each is not.
        assert "Layers: 2" in text
        assert "org.opencontainers.image.vendor=Debian" in text


async def test_the_card_is_there_without_being_asked_for(root):
    # There is no Inspect toggle. The card under a list is the row under the
    # cursor, which is not a thing to be in two states about.
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Selected image" in card_titles(view)
        assert not view.query("#btn-image-inspect")
        assert detail_text(view).startswith("Image: ")


async def test_the_card_follows_the_cursor_without_a_rebuild(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        detail = view.query_one("#image-detail", Static)
        await highlight(view, pilot, 1)
        assert DEBIAN_IMAGE_ID in detail_text(view)
        await highlight(view, pilot, 2)
        # A dangling image is inspected by id: it has no reference to pass.
        assert f"Image: {DANGLING_IMAGE_ID}" in detail_text(view)
        # The same widget throughout -- repainted, not recomposed.
        assert view.query_one("#image-detail", Static) is detail


async def test_an_inspect_that_failed_says_so_in_the_card(root):
    engine = CannedPodman(
        {"image inspect": _Ran(ok=False, reason="no such image in local storage")}
    )
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "no such image in local storage" in detail_text(view)


async def test_no_images_means_a_card_with_nothing_to_inspect(root):
    engine = CannedPodman({"images --format json": "[]"})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Selected image" in card_titles(view)
        assert not view.query("#image-detail")
        assert "podman holds no images" in page_text(view)


async def test_a_list_that_could_not_be_read_draws_no_card_at_all(root):
    # A card about the row under the cursor, with no list to have a cursor in,
    # would be a second place reporting the same failure.
    engine = CannedPodman({"images --format json": _Ran(ok=False, reason="podman is broken")})
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert "Selected image" not in card_titles(view)
        assert "podman is broken" in page_text(view)


# -- removing ----------------------------------------------------------------


async def test_removing_asks_first_and_names_the_bytes(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 1)
        await press_button(app, pilot, "#btn-image-remove")
        await pilot.pause()
        question = str(app.screen.query_one(".dialog-question", Label).render())
        detail = "\n".join(str(label.render()) for label in app.screen.query(Label))
        assert DEBIAN_REFERENCE in question
        assert "80.5 MB" in detail
        assert "nothing in your environment directories changes" in detail
        assert not any(call[:2] == ["image", "rm"] for call in app.engine.calls)


async def test_cancelling_the_remove_dialog_removes_nothing(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 1)
        await press_button(app, pilot, "#btn-image-remove")
        await answer_dialog(app, pilot, "#btn-dialog-no")
        assert not any(call[:2] == ["image", "rm"] for call in app.engine.calls)
        assert len(image_rows(view)) == 3


async def test_a_tagged_image_is_removed_by_its_reference(root):
    engine = ForgettingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 1)
        await press_button(app, pilot, "#btn-image-remove")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
        assert engine.removed == [DEBIAN_REFERENCE]
        assert [row[0] for row in image_rows(view)] == [
            "localhost/devpod-env-a:latest",
            "<none>:<none>",
        ]


async def test_a_dangling_image_is_removed_by_its_id(root):
    # There is no reference to pass: `podman image rm '<none>:<none>'` is an
    # error, and the id is the only name the image has.
    engine = ForgettingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 2)
        await press_button(app, pilot, "#btn-image-remove")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        await wait_built(app, pilot)
        assert engine.removed == [DANGLING_IMAGE_ID]
        assert len(image_rows(view)) == 2


async def test_an_image_a_container_is_on_is_not_offered_for_removal(root):
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 0)
        await press_button(app, pilot, "#btn-image-remove")
        await pilot.pause()
        # No dialog, and the notification names the container rather than
        # saying "in use": the answer is to go and stop that one.
        assert len(app.screen.query(".dialog")) == 0
        assert any(
            "devpod-env-a-my_project" in notification.message
            for notification in app._notifications
        )
        assert not any(call[:2] == ["image", "rm"] for call in app.engine.calls)


async def test_the_card_describes_another_image_once_one_is_removed(root):
    # The card is the row under the cursor, so an image that has gone cannot
    # be the thing it is describing. Two clearings of a remembered id used to
    # answer this and both measured zero; the position is the whole answer.
    engine = ForgettingPodman()
    app = an_app(root, engine)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        await highlight(view, pilot, 1)
        assert DEBIAN_IMAGE_ID in detail_text(view)
        await press_button(app, pilot, "#btn-image-remove")
        await answer_dialog(app, pilot, "#btn-dialog-yes")
        view = await wait_built(app, pilot)
        # Asserted on the heading line, which the page writes from the list it
        # has just read. The Id below it comes out of `podman image inspect`,
        # and `CannedPodman` answers that from one fixed document.
        assert detail_text(view).splitlines()[0] == f"Image: {DANGLING_IMAGE_ID}"


# -- what this page no longer does -------------------------------------------


async def test_the_page_does_not_set_an_environments_base_image(root):
    """The removed surface, asserted as a fact rather than left as a gap.

    This page used to carry a third card with an environment chooser on it:
    `base` written into `devpods.toml` and the Containerfile block rendered
    again, from the page about podman's disk. Nine tests covered it. It is a
    field in the Containerfile page's answers, which is where it was always
    written from, so this was a second route to one answer -- and the three
    outcomes its confirmation enumerated are what that page's Block column and
    recipe card now draw.
    """
    app = an_app(root)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert card_titles(view) == ["Images", "Selected image"]
        assert not view.query("#btn-image-base")
        assert not view.query("#table-environments")
        # And no environment service to read one with.
        assert not hasattr(view, "discovery")


async def test_an_empty_root_is_not_this_pages_problem(tmp_path, monkeypatch):
    """A page about podman's disk has nothing to say about an empty vault.

    It used to carry a wizard door, because its base card dead-ended on "there
    is no environment to give a base image to". That dead end is gone with the
    card, and the page reads the same with no environments as with two.
    """
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("DEVPODS_ROOT", str(empty))
    app = an_app(empty)
    async with app.run_test(size=SIZE) as pilot:
        view = await wait_built(app, pilot)
        assert card_titles(view) == ["Images", "Selected image"]
        assert not view.query("#btn-new-env")
