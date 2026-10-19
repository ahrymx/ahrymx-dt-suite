"""System Diagnostics, Overview: what this host is and what it boots with.

This page used to be the whole of Diagnostics -- host details, a CPU/RAM
readout, and the compositor runtime card. The CPU and memory readings moved to
the Hardware tab when they grew per-core bars, swap and a sensor table, and
drives became Storage; what is left here is the host's identity and its boot
environment, which is what you look at first and change least.

The Refresh button is the one thing on this page that used to be a lie: it
called `notify("Refreshed system diagnostics")` and read nothing at all, so the
numbers on screen were whatever they had been when the page was built. It now
rebuilds, which drops what the service remembers (`views/base.py`'s
`forget_probes`) before reading the machine again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Label, Static

from settuings.ui.format import or_unknown
from settuings.ui.views.base import SettuingsView
from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.system import SystemService


class SystemView(SettuingsView):
    """Host identity, boot environment, and which WM backend answered."""

    view_title = "System Diagnostics"
    view_subtitle = "The host, its kernel, its firmware, and the compositor backend"

    def __init__(self, system_service: SystemService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = system_service

    def build(self) -> ComposeResult:
        info = self.service.get_system_info()

        with StatusCard("Host System Details"):
            with Horizontal(classes="value-row"):
                yield Label("Hostname:", classes="field-label")
                yield Static(info.hostname, classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Operating System:", classes="field-label")
                yield Static(f"{info.os_name} ({info.architecture})", classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Kernel Release:", classes="field-label")
                yield Static(info.kernel, classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("System Uptime:", classes="field-label")
                yield Static(info.uptime, classes="field-value")

        with StatusCard("Boot & Firmware"):
            with Horizontal(classes="value-row"):
                yield Label("Firmware:", classes="field-label")
                yield Static(or_unknown(info.firmware), classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Secure Boot:", classes="field-label")
                # Three states, not two. A machine whose firmware does not
                # expose the EFI variable is not a machine with Secure Boot
                # switched off, and saying "Disabled" there implies a setting
                # it does not have.
                if info.secure_boot is None:
                    yield Static("[dim]Not reported by firmware[/]", classes="field-value")
                elif info.secure_boot:
                    yield Static("[bold green]Enabled[/]", classes="field-value")
                else:
                    yield Static("[bold yellow]Disabled[/]", classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Failed Units:", classes="field-label")
                if not info.failed_units_read:
                    yield Static("[dim]systemd was not reachable[/]", classes="field-value")
                elif info.failed_units:
                    yield Static(
                        f"[bold red]{len(info.failed_units)}[/]: "
                        + ", ".join(info.failed_units[:4])
                        + (" …" if len(info.failed_units) > 4 else ""),
                        classes="field-value",
                    )
                else:
                    yield Static("[bold green]None[/]", classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Kernel Command Line:", classes="field-label")
                yield Static(
                    or_unknown(info.kernel_cmdline),
                    id="lbl-kernel-cmdline",
                    classes="field-value",
                )

        with StatusCard("Window Manager Runtime & Architecture"):
            with Horizontal(classes="value-row"):
                yield Label("Active WM Backend:", classes="field-label")
                badge_style = "bold yellow" if info.is_mock else "bold green"
                yield Static(f"[{badge_style}]{info.wm_name}[/]", classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("WM Version / State:", classes="field-label")
                yield Static(info.wm_version, classes="field-value")

            with Horizontal(classes="value-row"):
                yield Label("Pluggable Architecture:", classes="field-label")
                yield Static(
                    "Decoupled WMBackend (Sway IPC / Mock / Extensible)",
                    classes="field-value",
                )

        with Horizontal(classes="actions-row"):
            # No switcher here. This page *reports* which backend answered, and
            # choosing one is the Window Manager menu's business: the ribbon's
            # Backend row lists every registered backend, where this button
            # only ever toggled between two hardcoded names and would have gone
            # on saying "sway" or "mock" on a machine with a third. `m` is
            # still the keyboard route from any menu.
            yield Button("Refresh Diagnostics", variant="default", id="btn-refresh-diag")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-refresh-diag":
            self.rebuild()
            self.app.notify("Refreshed system diagnostics", severity="information")

    def update_system_service(self, new_service: SystemService) -> None:
        """Take a different service and read the whole view from it again."""
        self.service = new_service
        self.rebuild()
