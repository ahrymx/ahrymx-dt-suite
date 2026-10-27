"""Tab navigation definitions for rsynctui."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TabSpec:
    """One top-level tab in the horizontal ribbon beneath the header."""

    id: str
    number: int
    title: str
    pill_label: str
    subtitle: str


TABS: tuple[TabSpec, ...] = (
    TabSpec(
        id="profiles",
        number=1,
        title="Profiles",
        pill_label="[1. Profiles]",
        subtitle="The Launchpad — saved sync jobs, summary & quick launch",
    ),
    TabSpec(
        id="plan_diff",
        number=2,
        title="Plan & Diff",
        pill_label="[2. Plan & Diff]",
        subtitle="The Safety Net — dry-run additions, modifications & deletions",
    ),
    TabSpec(
        id="monitor",
        number=3,
        title="Monitor",
        pill_label="[3. Monitor]",
        subtitle="The Live Dashboard — speed, ETA, progress & streaming transfer log",
    ),
    TabSpec(
        id="history",
        number=4,
        title="History",
        pill_label="[4. History]",
        subtitle="The Audit Trail — instant record of past transfers",
    ),
    TabSpec(
        id="connections",
        number=5,
        title="Connections",
        pill_label="[5. Connections]",
        subtitle="The Sanity Checker — 2-second SSH handshake & NAS mount verification",
    ),
)

TAB_MAP: dict[str, TabSpec] = {t.id: t for t in TABS}
TAB_IDS: tuple[str, ...] = tuple(t.id for t in TABS)
