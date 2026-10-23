"""Every image podman holds on this machine, and what each one is for.

`podman images` is a list of references and sizes. What it cannot tell you is
the thing you actually want to know before removing one: **what is using it.**
So this page joins the image list to `podman ps -a` by image id, shows the
containers each image is running, and refuses to offer Remove for an image a
container is on -- with the container named, because "image is in use" without
saying by what is a dead end.

Two shapes are worth knowing before reading the code.

* **A dangling image is shown, by id.** `<none>:<none>` is an image whose tag
  moved on -- the layers of the build before last. It is listed because it is
  where the disk went, and it is removed by id, since it has no reference to
  name.
* **The page is a list and the row under the cursor, and that is all it is.**
  It used to carry a third card that set an environment's base image, which
  meant this page had an environment chooser, wrote `devpods.toml` and
  re-rendered a Containerfile block -- three things that belong to the
  Containerfile page, reached from the page about podman's disk. `base` is a
  field in that page's answers, which is where it was always written from; this
  surface was a second route to it and has been removed. One consequence worth
  keeping: the three outcomes it enumerated in its confirmation (block
  re-rendered, no block so the FROM is yours, markers refused) are exactly what
  the Containerfile page's own Block column and recipe card draw, so they are
  now a state you can see rather than a sentence you were told.

**The details are not a toggle.** There used to be an Inspect button that
opened a card and pressed again to close it: a control whose two states had to
be explained, for a card that is the obvious other half of a list. The card is
always there and answers to the cursor, repainted in place rather than by a
rebuild, which costs one `podman image inspect` per row the person moves to --
the reason `_DETAIL_FIELDS` is a short fixed list rather than the whole
document.

The highlighted row is recorded and repaints one card: a page that *rebuilt* on
`RowHighlighted` would rebuild forever, because filling a `DataTable` announces
row 0 (`views/mounts.py` carries the long version of that).
"""

from __future__ import annotations

import logging

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Label, Static

from devpods.core.models import ContainerInfo, LocalImage
from devpods.services.engine import PodmanService
from devpods.ui.dialogs.confirm import ConfirmDialog
from devpods.ui.format import human_age, human_bytes, or_dash, truncate
from devpods.ui.views.base import DevpodsView
from devpods.ui.widgets.status_card import StatusCard

logger = logging.getLogger(__name__)

#: Fields of `podman image inspect` worth a line, in the order they are drawn.
#: A fixed list rather than the whole document: the real one is ~200 lines of
#: layer history and container config, and a page that printed all of it would
#: be a worse `podman image inspect` than the one in the terminal.
_DETAIL_FIELDS: tuple[tuple[str, str], ...] = (
    ("Id", "Id"),
    ("Digest", "Digest"),
    ("Created", "Created"),
    ("Architecture", "Architecture"),
    ("Os", "Os"),
    ("Author", "Author"),
)


class ImagesView(DevpodsView):
    """The local image list, what uses each one, and what to do with it."""

    view_title = "Local images"
    view_subtitle = "Every image on this machine, and what uses it"

    def __init__(
        self,
        engine: PodmanService | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.engine = engine or PodmanService()
        self._images: list[LocalImage] = []
        self._containers: list[ContainerInfo] = []
        #: Which image row the cursor is on. An index, not an id: the table is
        #: thrown away by every rebuild and the list is read again, so what
        #: survives is the position the person left it in.
        self._row = 0

    # -- the page -------------------------------------------------------------

    def build(self) -> ComposeResult:
        state = self.engine.get_state()
        if not state.available:
            with StatusCard("Podman is not available"):
                yield Label(or_dash(state.unavailable_reason), classes="field-error")
                yield Label(
                    "devpods drives rootless podman. Install it with "
                    "`sudo apt install podman`, then press r to look again.",
                    classes="field-hint",
                )
                yield Button("Look again", variant="primary", id="btn-engine-recheck")
            return

        images, reason = self.engine.images()
        self._containers, _ = self.engine.containers()
        self._images = self._with_users(images)

        with StatusCard("Images"):
            if reason is not None:
                yield Label(reason, classes="field-error")
            elif not self._images:
                yield Label(
                    "podman has no images yet. Build one from the Launch page, "
                    "or pull a base image from the Registry page.",
                    classes="field-hint",
                )
            else:
                total = sum(image.size for image in self._images)
                dangling = [image for image in self._images if image.dangling]
                yield Label(
                    f"{len(self._images)} image(s), {human_bytes(total)} on disk"
                    + (
                        f" -- {len(dangling)} of them dangling, which is the "
                        "layers of a build whose tag has moved on."
                        if dangling
                        else "."
                    ),
                    classes="field-hint",
                )
                yield DataTable(id="table-images", cursor_type="row")
                with Horizontal(classes="actions-row"):
                    yield Button(
                        "Remove highlighted", variant="error", id="btn-image-remove"
                    )

        # Not drawn when the list itself could not be read: the card under a
        # list is the row under the cursor, and there is no list.
        if reason is None:
            yield from self._selected_card()

    def _selected_card(self) -> ComposeResult:
        """The other half of the list: the row under the cursor, in full.

        Composed empty and filled by `_refresh_detail`, because what goes in it
        answers to the cursor and the cursor moves without a rebuild. One
        `Static` rather than a card per field, so the repaint is one update and
        not a remount -- and the reference is the first line in it rather than
        the card's title, since a `Collapsible`'s title is not where a value
        that changes belongs.
        """
        with StatusCard("Selected image"):
            if not self._images:
                yield Label(
                    "Nothing to show: podman holds no images.",
                    classes="field-hint",
                )
                return
            yield Label(
                "What podman knows about the highlighted row. Read with "
                "`podman image inspect`, which is why it is a fixed handful of "
                "fields and not the whole document.",
                classes="field-hint",
            )
            yield Static("", classes="code-block", id="image-detail")

    def after_build(self) -> None:
        if not self._images:
            return
        try:
            table = self.query_one("#table-images", DataTable)
        except Exception:
            return
        # Refused for the reason `views/mounts.py` sets out at length: the
        # fill's own row-0 highlight would write 0 over the row being restored
        # just below, and it would paint the card, which made the explicit
        # paint after the block measure zero.
        with self.prevent(DataTable.RowHighlighted):
            table.add_columns("Image", "Id", "Size", "Age", "Used by")
            for image in self._images:
                table.add_row(
                    truncate(image.reference, 40),
                    image.id[:12],
                    human_bytes(image.size),
                    human_age(image.created),
                    ", ".join(image.used_by) if image.used_by else "—",
                )
            row = min(self._row, len(self._images) - 1)
            if row > 0:
                table.cursor_coordinate = (row, 0)
        self._refresh_detail()

    # -- readings -------------------------------------------------------------

    def _with_users(self, images: list[LocalImage]) -> list[LocalImage]:
        """Each image with the containers that are on it.

        Matched by image **id**, not by reference: a container keeps running on
        the image it was started from after the tag has moved to a new build,
        and matching on `localhost/devpod-env-a:latest` would credit the new
        image with the old one's container -- which is exactly backwards for a
        page whose Remove button asks whether anything is using this.
        """
        by_id: dict[str, list[str]] = {}
        for container in self._containers:
            if not container.image_id:
                continue
            label = container.name or container.id[:12]
            if container.running:
                by_id.setdefault(container.image_id, []).append(label)
            else:
                by_id.setdefault(container.image_id, []).append(f"{label} (stopped)")
        return [image.model_copy(update={"used_by": by_id.get(image.id, [])}) for image in images]

    def _detail_lines(self, image: LocalImage, data: dict) -> list[str]:
        lines = [f"{label}: {or_dash(data.get(key))}" for label, key in _DETAIL_FIELDS]
        lines.append(f"Size: {human_bytes(image.size)}")
        layers = ((data.get("RootFS") or {}).get("Layers")) or []
        lines.append(f"Layers: {len(layers) if isinstance(layers, list) else 0}")
        labels = data.get("Labels") or {}
        if isinstance(labels, dict) and labels:
            lines.append("Labels:")
            lines.extend(f"  {key}={value}" for key, value in sorted(labels.items()))
        if image.used_by:
            lines.append("Used by: " + ", ".join(image.used_by))
        return lines

    def _highlighted(self) -> LocalImage | None:
        """The image under the cursor, by position.

        By position rather than by id: the table is thrown away by every
        rebuild and `podman images` is read again, so the row index is the only
        thing that survives. An id would need clearing every time an image went
        away, and the lookup that answered to it used to be its own method --
        `_details_card` -- whose two clearing sites both measured zero in the
        mutation sweep because neither could change what was on screen.
        """
        if not self._images:
            return None
        return self._images[min(self._row, len(self._images) - 1)]

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Record the row and repaint the card that answers to it.

        Deliberately not a rebuild -- see the docstring. A rebuild on every
        arrow key would also re-read `podman images` and move the cursor out
        from under the key that caused it.
        """
        if event.data_table.id == "table-images":
            self._row = event.cursor_row
            self._refresh_detail()

    def _refresh_detail(self) -> None:
        """Fill the Selected image card for the row now highlighted."""
        try:
            detail = self.query_one("#image-detail", Static)
        except Exception:
            # The card is on the page but empty: there are no images.
            return
        image = self._highlighted()
        if image is None:  # pragma: no cover - the card is not drawn without one
            return
        # By id for a dangling image, which has no reference to inspect.
        reference = image.id if image.dangling else image.reference
        data, reason = self.engine.inspect_image(reference)
        if reason is not None:
            detail.update(reason)
            return
        detail.update(
            "\n".join([f"Image: {reference}", *self._detail_lines(image, data)])
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "btn-engine-recheck":
            self.rebuild()
        elif button_id == "btn-image-remove":
            self._confirm_remove()

    # -- actions --------------------------------------------------------------

    def _confirm_remove(self) -> None:
        image = self._highlighted()
        if image is None:
            return
        if image.used_by:
            # Podman would refuse this too, with a message about a container
            # id. Said here instead, with the names, because the answer is "go
            # and stop that container" and the id does not tell you which.
            self.notify(
                f"{image.reference} is used by {', '.join(image.used_by)}. "
                "Stop the container first; devpods does not force-remove an "
                "image out from under a running one.",
                severity="warning",
            )
            return
        reference = image.reference if not image.dangling else image.id[:12]
        self.app.push_screen(
            ConfirmDialog(
                f"Remove {reference}?",
                f"{human_bytes(image.size)} of layers are freed, less whatever "
                "another image shares. Only podman's copy is removed -- nothing "
                "in your environment directories changes, and the next build "
                "makes it again.",
                confirm_label="Remove",
                destructive=True,
            ),
            lambda answer: self._remove_answered(image, bool(answer)),
        )

    def _remove_answered(self, image: LocalImage, confirmed: bool) -> None:
        if not confirmed:
            return
        # By id for a dangling image, which has no reference to name, and by
        # reference otherwise, so the tag goes with it.
        target = image.id if image.dangling else image.reference
        outcome = self.engine.remove_image(target)
        self.notify(
            outcome.message,
            severity="information" if outcome.ok else "error",
        )
        self.rebuild()
