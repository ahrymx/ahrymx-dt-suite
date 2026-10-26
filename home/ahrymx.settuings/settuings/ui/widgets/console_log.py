"""Interactive console and activity log widget for SettUings."""

from __future__ import annotations

import logging
import shutil
import subprocess
import time

from rich.markup import escape
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Button, Label, RichLog, Static

logger = logging.getLogger(__name__)


class ConsoleLogPane(Widget):
    """Collapsible bottom console log displaying live system and service activity."""

    DEFAULT_CSS = """
    ConsoleLogPane {
        dock: bottom;
        height: 10;
        min-height: 1;
        max-height: 35%;
        background: $surface-darken-2;
        border-top: solid $primary 35%;
        padding: 0;
    }
    ConsoleLogPane.collapsed {
        height: 1;
        min-height: 1;
        max-height: 1;
    }
    ConsoleLogPane.collapsed #console-rich-log {
        display: none;
    }
    ConsoleLogPane #console-log-header {
        height: 1;
        align: left middle;
        padding: 0 1;
        background: $surface-darken-1;
    }
    ConsoleLogPane #console-log-title {
        color: $primary-lighten-1;
        text-style: bold;
        margin-right: 1;
    }
    ConsoleLogPane #console-log-count {
        background: $primary 25%;
        color: $primary-lighten-2;
        text-style: bold;
        padding: 0 1;
    }
    ConsoleLogPane .spacer {
        width: 1fr;
        min-width: 0;
    }
    ConsoleLogPane Button.console-btn {
        height: 1;
        min-width: 6;
        border: none;
        padding: 0 1;
        margin-left: 1;
        background: $surface;
        color: $text-muted;
    }
    ConsoleLogPane Button.console-btn:hover {
        background: $primary 30%;
        color: $primary-lighten-2;
    }
    ConsoleLogPane #console-rich-log {
        height: 1fr;
        background: $surface-darken-3;
        color: $text;
        scrollbar-size: 1 1;
        padding: 0 1;
    }
    """

    class CollapseToggled(Message):
        """Dispatched when the pane is minimized or expanded."""

        def __init__(self, collapsed: bool) -> None:
            super().__init__()
            self.collapsed = collapsed

    class LogMessage(Message):
        """Internal message dispatched to log a new entry."""

        def __init__(
            self,
            message: str,
            level: str = "INFO",
            logger_name: str = "",
            timestamp: str | None = None,
        ) -> None:
            super().__init__()
            self.message = message
            self.level = level.upper()
            self.logger_name = logger_name
            self.timestamp = timestamp or time.strftime("%H:%M:%S")

    def __init__(self, collapsed: bool = False, id: str | None = None) -> None:
        super().__init__(id=id)
        self.entry_count: int = 0
        self.collapsed: bool = collapsed
        self._buffer: list[tuple[str, str, str, str]] = []
        self._plain_lines: list[str] = []

    def compose(self) -> ComposeResult:
        btn_label = "▲ Expand" if self.collapsed else "▼ Minimize"
        with Horizontal(id="console-log-header"):
            yield Label("❯_ Console Log", id="console-log-title")
            yield Label("[ 0 logs ]", id="console-log-count")
            yield Static("", classes="spacer")
            yield Button("Copy", id="btn-console-copy", classes="console-btn")
            yield Button("Clear", id="btn-console-clear", classes="console-btn")
            yield Button(btn_label, id="btn-console-toggle", classes="console-btn")
        yield RichLog(
            id="console-rich-log",
            highlight=False,
            markup=True,
            wrap=True,
            max_lines=2000,
        )

    def on_mount(self) -> None:
        if self.collapsed:
            self.set_class(True, "collapsed")
        # Flush any buffered logs
        if self._buffer:
            for msg, lvl, name, ts in self._buffer:
                self._render_line(msg, lvl, name, ts)
            self._buffer.clear()

    def _render_line(self, message: str, level: str, logger_name: str, timestamp: str) -> None:
        try:
            rich_log = self.query_one("#console-rich-log", RichLog)
        except Exception:
            self._buffer.append((message, level, logger_name, timestamp))
            return

        lvl = level.upper()
        if lvl == "DEBUG":
            lvl_fmt = "[dim cyan]DEBUG[/]"
        elif lvl == "INFO":
            lvl_fmt = "[bold green]INFO [/]"
        elif lvl in ("WARNING", "WARN"):
            lvl_fmt = "[bold yellow]WARN [/]"
        elif lvl == "ERROR":
            lvl_fmt = "[bold red]ERROR[/]"
        elif lvl in ("CRITICAL", "FATAL"):
            lvl_fmt = "[bold red reverse]CRIT [/]"
        else:
            lvl_fmt = f"[bold]{lvl:<5}[/]"

        # Simplify logger name: e.g. settuings.services.bluetooth -> bluetooth
        if logger_name:
            comp = logger_name.split(".")[-1]
        else:
            comp = "settuings"

        formatted = (
            f"[dim]{timestamp}[/] {lvl_fmt} [bold cyan][{comp}][/] {escape(message)}"
        )
        rich_log.write(formatted)
        plain_entry = f"{timestamp} {lvl:<5} [{comp}] {message}"
        self._plain_lines.append(plain_entry)
        self.entry_count += 1
        try:
            self.query_one("#console-log-count", Label).update(
                f"[ {self.entry_count} logs ]"
            )
        except Exception:
            pass

    def write_log(
        self,
        message: str,
        level: str = "INFO",
        logger_name: str = "",
    ) -> None:
        """Log an entry directly to the console."""
        ts = time.strftime("%H:%M:%S")
        self._render_line(message, level, logger_name, ts)

    def on_console_log_pane_log_message(self, event: LogMessage) -> None:
        self._render_line(event.message, event.level, event.logger_name, event.timestamp)

    def clear_log(self) -> None:
        """Clear all console log lines."""
        try:
            self.query_one("#console-rich-log", RichLog).clear()
        except Exception:
            pass
        self._plain_lines.clear()
        self.entry_count = 0
        try:
            self.query_one("#console-log-count", Label).update("[ 0 logs ]")
        except Exception:
            pass

    def copy_logs(self) -> None:
        """Copy all console log lines to clipboard."""
        if not self._plain_lines:
            self.app.notify("Console log is empty", severity="warning")
            return

        text = "\n".join(self._plain_lines)
        self.app.copy_to_clipboard(text)

        # Sync with native Wayland / X11 clipboard if tools are present
        try:
            if shutil.which("wl-copy"):
                subprocess.run(["wl-copy"], input=text, text=True, check=False)
            elif shutil.which("xclip"):
                subprocess.run(["xclip", "-selection", "clipboard"], input=text, text=True, check=False)
        except Exception:
            pass

        count = len(self._plain_lines)
        self.app.notify(
            f"Copied {count} log line{'s' if count != 1 else ''} to clipboard!",
            severity="information",
        )

    def toggle_collapse(self) -> None:
        """Toggle between minimized and expanded height."""
        self.set_collapsed(not self.collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        """Set the collapsed state."""
        self.collapsed = collapsed
        self.set_class(self.collapsed, "collapsed")
        try:
            btn = self.query_one("#btn-console-toggle", Button)
            btn.label = "▲ Expand" if self.collapsed else "▼ Minimize"
        except Exception:
            pass
        self.post_message(self.CollapseToggled(self.collapsed))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-console-copy":
            self.copy_logs()
        elif event.button.id == "btn-console-clear":
            self.clear_log()
        elif event.button.id == "btn-console-toggle":
            self.toggle_collapse()


class TextualLogHandler(logging.Handler):
    """Logging handler directing log records from settuings to ConsoleLogPane."""

    def __init__(self, console_pane: ConsoleLogPane) -> None:
        super().__init__()
        self.console_pane = console_pane

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
            self.console_pane.post_message(
                ConsoleLogPane.LogMessage(
                    message=msg,
                    level=record.levelname,
                    logger_name=record.name,
                )
            )
        except Exception:
            pass
