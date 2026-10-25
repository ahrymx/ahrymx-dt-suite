"""The one shape an environment section takes, on every page that has one.

Three pages let you pick an environment -- Launch, Containerfile, Mounts -- and
until this widget each drew its own control: Launch a `DataTable`, the other two
a row of chips. Two shapes for one question meant the page you were on decided
whether you could see which environment had a legacy conf, how many workspaces
it had, or whether its recipe held a devpods block. So the shape is fixed here
and only two things vary: **the columns** (what is worth knowing on that page)
and **the buttons** below the list (what that page can do about it).

**Why this can be a `DataTable` now, when `EnvironmentChooser` could not.** That
widget's docstring gave the reason it was a row of buttons: filling a table
makes it announce a highlight, a page that rebuilds on that announcement
rebuilds forever, and every page with a table has to remember to install the
gate. That premise expired. `MessagePump.prevent` refuses the announcement **at
the source** -- `post_message` asks `check_message_enabled`, which reads the
`ContextVar` stack `prevent` pushes onto, so nothing is queued and no handler is
entered -- and because the fill happens inside this widget's own `on_mount`, the
refusal is in the same synchronous call as the `add_row` that would announce. It
is not a gate a page can forget to install and not a frame a scheduler can
reorder: there is no page involved. `views/launch.py` carries the long version
of what the frame-ordered answer cost.

**A highlight that reaches the handler is therefore the person's.** The widget
posts `Chosen` for it, with the environment's *name* -- never a widget id, since
a directory name may hold spaces, dots or a leading digit and none of those make
a legal Textual id -- and stops the `RowHighlighted` so a host page's own
handler never has to tell this table apart from its other ones.

The cursor is the selection. There is no second marker for "current", because a
list with a highlighted row and a separately-marked current row can show two
different answers to one question.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.widgets import Button, DataTable, Label

from devpods.core.agent import AGENT_MARK
from devpods.core.models import Environment
from devpods.ui.widgets.status_card import StatusCard

#: A column is its heading and the cell it reads off an environment. A callable
#: rather than an attribute name so a page can spell a column it alone needs --
#: the Containerfile page's `Block`, which has to read the file -- in its own
#: module, by closing over whatever it takes to answer.
Column = tuple[str, Callable[[Environment], str]]


def config_label(env: Environment) -> str:
    """Which file this environment's answers come from.

    Shared because all three pages want it and each of them acts on it: Launch
    because a legacy conf is read but never written, the Containerfile page
    because that is where migration is offered, Mounts because a mount added to
    an environment on defaults creates the toml.
    """
    if env.has_toml:
        return "devpods.toml"
    if env.has_legacy_conf:
        return "devpods.conf (legacy)"
    return "defaults"


#: The columns worth sharing. A page builds its own tuple from these plus
#: whatever only it can answer, so the first column is the same everywhere and
#: the rest say what that page is for.
#: devpods' own environment is marked here rather than per page, so one edit
#: marks it on Launch, the Containerfile page and Mounts at once. It costs no
#: column width, and the row's key is still the real name -- `add_row` keys on
#: `env.name`, which is what selection resolves through.
NAME: Column = (
    "Environment",
    lambda env: f"{env.name} ({AGENT_MARK})" if env.reserved else env.name,
)
RECIPE: Column = ("Recipe", lambda env: env.recipe_name)
WORKSPACES: Column = ("Workspaces", lambda env: str(len(env.workspaces)))
MOUNTS: Column = ("Mounts", lambda env: str(len(env.spec.mounts)))
CREDENTIALS: Column = (
    "Credentials",
    lambda env: "on" if env.spec.auto_mount_credentials else "off",
)
#: Whether this environment keeps a container home. A word and not a count,
#: like `CREDENTIALS` above it: one answer with two states, and how many files
#: are in the directory is what the Mounts page's own card is for.
HOME: Column = ("Home", lambda env: "kept" if env.spec.persist_home else "—")
CONFIG: Column = ("Config", config_label)


class EnvironmentList(DataTable):
    """Every environment, one per row, the current one under the cursor."""

    class Chosen(Message):
        """Posted when the person moves the cursor to another environment."""

        def __init__(self, name: str) -> None:
            super().__init__()
            self.name_chosen = name

    def __init__(
        self,
        environments: Sequence[Environment],
        columns: Sequence[Column],
        current: str | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id, cursor_type="row", zebra_stripes=True)
        self._environments = list(environments)
        self._columns = list(columns)
        self._current = current

    def on_mount(self) -> None:
        # The refusal and the fill in one synchronous block: see the module
        # docstring. Everything `add_row` and the cursor move would announce is
        # this widget's own doing, and none of it is news to anybody.
        with self.prevent(DataTable.RowHighlighted):
            self.add_columns(*(heading for heading, _ in self._columns))
            target = 0
            for index, env in enumerate(self._environments):
                self.add_row(*(cell(env) for _, cell in self._columns), key=env.name)
                if env.name == self._current:
                    target = index
            if self._environments:
                self.cursor_coordinate = (target, 0)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        """Turn the person's highlight into a `Chosen`, and eat the rest."""
        # Stopped whatever happens: a host page has other tables, and none of
        # them should have to know which of its rows belong to this widget.
        event.stop()
        name = event.row_key.value
        if name is None:
            return
        # Deliberately NOT guarded on `name == self._current`. That clause was
        # here and measured zero, because every host page holds the same guard
        # of its own -- it has to, since what it does with a `Chosen` is decide
        # whether to rebuild -- so the widget's copy could never be the one
        # that answered. See this file's row in `test_ui_launch.py`.
        self._current = name
        self.post_message(self.Chosen(name))


def environment_section(
    *,
    environments: Sequence[Environment],
    columns: Sequence[Column],
    current: str | None,
    hints: Iterable[str] = (),
    notes: Iterable[Label] = (),
    buttons: Iterable[Button] = (),
    title: str = "Environment",
) -> ComposeResult:
    """Compose the card, the list, the page's own notes and its buttons.

    A function rather than a widget, for the reason `views/base.py` gives: a
    page's `build()` is a generator and the cards are `with` blocks in it, so a
    shared section composes by being `yield from`-ed. It also keeps the buttons
    the caller's: they are built at the call site, with that page's ids, and
    this only decides where they go.

    `hints` go above the list because they describe the list -- where it was
    read from, what counts as an environment. `notes` go below it because they
    are about the row that is current, and a warning above a list reads as being
    about all of it.
    """
    with StatusCard(title):
        for hint in hints:
            yield Label(hint, classes="field-hint")
        yield EnvironmentList(environments, columns, current, id="table-environments")
        yield from notes
        actions = list(buttons)
        if actions:
            with Horizontal(classes="actions-row"):
                yield from actions
