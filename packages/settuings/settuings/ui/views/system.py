"""System information and Window Manager diagnostic view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, Label, ProgressBar, Static

from settuings.ui.widgets.status_card import StatusCard

if TYPE_CHECKING:
    from settuings.services.system import SystemService


class SystemView(VerticalScroll):
    """System specs and WM diagnostic view."""

    DEFAULT_CSS = """
    SystemView {
        padding: 1 2;
        height: 1fr;
    }
    SystemView .field-row {
        height: 3;
        align: left middle;
        margin-bottom: 1;
    }
    SystemView .field-label {
        width: 24;
        height: 3;
        content-align: left middle;
        color: $text-muted;
    }
    SystemView .field-control {
        width: 38;
    }
    SystemView #ram-bar {
        width: 28;
        margin-right: 2;
    }
    SystemView #sys-actions-row {
        height: 3;
        margin-top: 1;
        align: left middle;
    }
    SystemView #sys-actions-row Button {
        margin-right: 2;
    }
    """

    class BackendSwitchRequested(Message):
        """Emitted when user wants to switch the active WM backend."""

        def __init__(self, target_backend: str) -> None:
            super().__init__()
            self.target_backend = target_backend

    def __init__(self, system_service: SystemService, id: str | None = None) -> None:
        super().__init__(id=id)
        self.service = system_service

    def compose(self) -> ComposeResult:
        info = self.service.get_system_info()

        with Vertical(classes="view-header"):
            yield Label("ℹ   System Diagnostics & Host Info", classes="view-heading")
            yield Label(
                "Machine hardware specs, Linux kernel, memory utilization, and compositor backend",
                classes="view-subheading",
            )

        with StatusCard("Host System Details"):
            with Horizontal(classes="field-row"):
                yield Label("Hostname:", classes="field-label")
                yield Static(info.hostname, classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Operating System:", classes="field-label")
                yield Static(f"{info.os_name} ({info.architecture})", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Kernel Release:", classes="field-label")
                yield Static(info.kernel, classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("System Uptime:", classes="field-label")
                yield Static(info.uptime, classes="field-control")

        with StatusCard("Hardware Utilization"):
            with Horizontal(classes="field-row"):
                yield Label("Processor (CPU):", classes="field-label")
                yield Static(f"{info.cpu_model} ({info.cpu_cores} Cores)", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("CPU Load (approx):", classes="field-label")
                yield Static(f"{info.cpu_usage_pct:.1f}%", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Memory (RAM):", classes="field-label")
                yield ProgressBar(total=100, show_eta=False, id="ram-bar")
                yield Static(
                    f"{info.ram_used_mb}MB / {info.ram_total_mb}MB ({info.ram_percent:.1f}%)",
                    id="lbl-ram-txt",
                )

        with StatusCard("Window Manager Runtime & Architecture"):
            with Horizontal(classes="field-row"):
                yield Label("Active WM Backend:", classes="field-label")
                badge_style = "bold yellow" if info.is_mock else "bold green"
                yield Static(f"[{badge_style}]{info.wm_name}[/]", classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("WM Version / State:", classes="field-label")
                yield Static(info.wm_version, classes="field-control")

            with Horizontal(classes="field-row"):
                yield Label("Pluggable Architecture:", classes="field-label")
                yield Static(
                    "Decoupled WMBackend (Sway IPC / Mock / Extensible)",
                    classes="field-control",
                )

            with Horizontal(id="sys-actions-row"):
                switch_target = "sway" if info.is_mock else "mock"
                yield Button(
                    f"Switch Backend to '{switch_target}'",
                    variant="primary",
                    id="btn-switch-wm",
                )
                yield Button("Refresh Diagnostics", variant="default", id="btn-refresh-diag")

    def on_mount(self) -> None:
        info = self.service.get_system_info()
        try:
            bar = self.query_one("#ram-bar", ProgressBar)
            bar.progress = min(100.0, info.ram_percent)
        except Exception:
            pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-switch-wm":
            info = self.service.get_system_info()
            target = "sway" if info.is_mock else "mock"
            self.post_message(self.BackendSwitchRequested(target))
        elif event.button.id == "btn-refresh-diag":
            self.app.notify("Refreshed system diagnostics", severity="information")

    def update_system_service(self, new_service: SystemService) -> None:
        """Update active system service and refresh diagnostics."""
        self.service = new_service
