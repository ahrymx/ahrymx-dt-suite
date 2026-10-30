"""The menu: what is in the sidebar, and which page each row leads to.

Two records, both frozen, because the menu is a description of the app and not a
reading off the machine. A `DomainCategory` is one sidebar row; a `SubCategory`
is one page inside it, drawn as a pill in the ribbon when its domain holds more
than one.

TWO ID RULES, which the registration functions enforce rather than document:

1. A domain id must not collide with a *different* domain's page id. Navigation
   resolves a single string, and a string that could mean either is a bug you
   find by clicking.
2. A domain may share its id with its own first page. Then `action_nav` needs
   its `exact` flag to tell "that menu, where I left it" from "that page" --
   see the comment on `FlatpaksApp.action_nav`.

Pages are added here as they are implemented, not in advance. A menu row that
leads to a page that does not exist yet is a click that does nothing, which is
the one failure this file can cause.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SECTION_MAIN = "main"

SECTION_ORDER = (SECTION_MAIN,)
SECTION_LABELS = {SECTION_MAIN: ""}


@dataclass(frozen=True)
class SubCategory:
    """One page."""

    id: str
    label: str
    icon: str
    description: str


@dataclass(frozen=True)
class DomainCategory:
    """One sidebar row, holding one or more pages."""

    id: str
    label: str
    icon: str
    subtitle: str
    subcategories: list[SubCategory] = field(default_factory=list)
    section: str = SECTION_MAIN


def _single(id: str, label: str, icon: str, subtitle: str, description: str) -> DomainCategory:
    """A menu row holding one page that shares its id, under rule 2 above.

    Every row here is one page, so the ribbon draws no pills and `nav('apps')`
    means the page without a second name for it.
    """
    return DomainCategory(
        id=id,
        label=label,
        icon=icon,
        subtitle=subtitle,
        subcategories=[SubCategory(id=id, label=label, icon=icon, description=description)],
    )


DOMAINS: list[DomainCategory] = [
    _single(
        "apps",
        "Apps",
        "\U0001f4e6",
        "Every installed app, and what it may touch",
        "Pick an app, then grant or revoke what it asks for",
    ),
    _single(
        "upgrades",
        "Upgrades",
        "\u2b06",
        "What is waiting, and what it would change",
        "Pending updates, their permission changes, and release notes",
    ),
    _single(
        "global",
        "Global Settings",
        "\U0001f310",
        "One override for every app",
        "Flatpak's global override: applies to every app, an app's own override wins",
    ),
    _single(
        "overview",
        "Overview",
        "\U0001f4ca",
        "Who holds which permission",
        "Every permission in effect, and the apps that hold it",
    ),
]


@dataclass(frozen=True)
class PageTab:
    """One section of a page, drawn as a pill in the ribbon like a page is.

    A page's tabs are not pages: they switch what one page shows without
    building a new one, so the app list and the unsaved draft stay put. The
    ribbon draws them where a menu's pages would go, because there is no
    menu here with more than one page to compete for the row.
    """

    id: str
    label: str
    icon: str


#: The permission form's sections, on both pages that draw it.
FORM_TABS: tuple[PageTab, ...] = (
    PageTab("tab-overview", "Overview", "\U0001f4cb"),
    PageTab("tab-share", "Share", "\U0001f517"),
    PageTab("tab-socket", "Socket", "\U0001f50c"),
    PageTab("tab-device", "Device", "\U0001f5a5"),
    PageTab("tab-allow", "Allow", "\u2705"),
    PageTab("tab-filesystem", "Filesystem", "\U0001f4c1"),
    PageTab("tab-bus", "Bus", "\U0001f68c"),
)

#: Page id → the tabs the ribbon draws for it.
PAGE_TABS: dict[str, tuple[PageTab, ...]] = {"apps": FORM_TABS, "global": FORM_TABS}


def _rebuild_maps() -> None:
    """Recompute the lookups. Called after every registration."""
    DOMAIN_MAP.clear()
    SUBCAT_MAP.clear()
    SUBCAT_DOMAIN.clear()
    for domain in DOMAINS:
        DOMAIN_MAP[domain.id] = domain
        for subcat in domain.subcategories:
            SUBCAT_MAP[subcat.id] = subcat
            SUBCAT_DOMAIN[subcat.id] = domain.id


DOMAIN_MAP: dict[str, DomainCategory] = {}
SUBCAT_MAP: dict[str, SubCategory] = {}
SUBCAT_DOMAIN: dict[str, str] = {}
_rebuild_maps()


def register_domain(domain: DomainCategory) -> None:
    """Add a sidebar row. Refuses an id that already means something else."""
    if domain.id in DOMAIN_MAP:
        raise ValueError(f"a domain called {domain.id!r} is already registered")
    colliding = SUBCAT_DOMAIN.get(domain.id)
    if colliding is not None and colliding != domain.id:
        raise ValueError(
            f"{domain.id!r} is already a page of the {colliding!r} menu; "
            "navigation resolves one string and could not tell them apart"
        )
    DOMAINS.append(domain)
    _rebuild_maps()


def register_subcat(domain_id: str, subcat: SubCategory) -> None:
    """Add a page to an existing sidebar row."""
    domain = DOMAIN_MAP.get(domain_id)
    if domain is None:
        raise ValueError(f"there is no {domain_id!r} menu to add a page to")
    if subcat.id in SUBCAT_MAP:
        raise ValueError(f"a page called {subcat.id!r} is already registered")
    if subcat.id in DOMAIN_MAP and subcat.id != domain_id:
        raise ValueError(
            f"{subcat.id!r} is already a menu; a page may only share an id with "
            "the menu it is the first page of"
        )
    domain.subcategories.append(subcat)
    _rebuild_maps()


def resolve_domain_and_subcat(category_id: str) -> tuple[str, str]:
    """`(domain id, page id)` for anything the menu or a binding can name.

    A domain id resolves to its first page. An unknown id resolves to the first
    page of the first domain, so a stale setting opens the app rather than
    failing it.
    """
    if category_id in SUBCAT_DOMAIN:
        return SUBCAT_DOMAIN[category_id], category_id
    domain = DOMAIN_MAP.get(category_id)
    if domain is not None and domain.subcategories:
        return domain.id, domain.subcategories[0].id
    first = DOMAINS[0]
    return first.id, first.subcategories[0].id


def navigable_view_ids() -> list[str]:
    """Every page id, in menu order."""
    return [s.id for d in DOMAINS for s in d.subcategories]


def populated_sections() -> list[str]:
    """The sections that actually hold a row.

    The sidebar draws headings only when more than one does. With a single
    section a heading is a label over the whole list saying nothing.
    """
    return [s for s in SECTION_ORDER if any(d.section == s for d in DOMAINS)]
