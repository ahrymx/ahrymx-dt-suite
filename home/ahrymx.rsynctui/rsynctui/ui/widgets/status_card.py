"""Diagnostic card widget for a connection target in the Connections tab."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widget import Widget
from textual.widgets import Label

from rsynctui.core.models import ConnectionTarget


class ConnectionStatusCard(Widget):
    """Space-conservative diagnostic row/card for an SSH server or NAS mount."""

    def __init__(self, target: ConnectionTarget, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="conn-card")
        self.target = target

    def compose(self) -> ComposeResult:
        badge_text, badge_cls = self._badge_for(self.target)
        with Horizontal(classes="conn-card-row"):
            yield Label(badge_text, id=f"conn-badge-{self.target.id}", classes=f"conn-badge {badge_cls}")
            with Vertical(classes="conn-card-main"):
                with Horizontal(classes="conn-card-title-row"):
                    yield Label(self.target.name, classes="conn-name")
                    yield Label(f"[{self.target.type_badge}]", classes="conn-type-tag")
                    yield Label(self.target.target_display, classes="conn-endpoint")
                yield Label(
                    self._detail_line(self.target),
                    id=f"conn-detail-{self.target.id}",
                    classes="conn-detail",
                )

    def refresh_from_target(self, target: ConnectionTarget) -> None:
        self.target = target
        badge_text, badge_cls = self._badge_for(target)
        badge = self.query_one(f"#conn-badge-{target.id}", Label)
        badge.update(badge_text)
        for cls in ("badge-ok", "badge-fail", "badge-checking", "badge-unknown"):
            badge.set_class(cls == badge_cls, cls)
        detail = self.query_one(f"#conn-detail-{target.id}", Label)
        detail.update(self._detail_line(target))

    @staticmethod
    def _badge_for(target: ConnectionTarget) -> tuple[str, str]:
        st = target.status
        if st == "online":
            return "● ONLINE", "badge-ok"
        if st == "mounted":
            return "● MOUNTED", "badge-ok"
        if st == "checking":
            return "◌ CHECKING", "badge-checking"
        if st == "unmounted":
            return "✗ UNMOUNTED", "badge-fail"
        if st in ("offline", "error"):
            return "✗ OFFLINE", "badge-fail"
        return "? UNCHECKED", "badge-unknown"

    @staticmethod
    def _detail_line(target: ConnectionTarget) -> str:
        checked = f" (checked {target.last_checked})" if target.last_checked else ""
        return f"{target.status_detail}{checked}"
