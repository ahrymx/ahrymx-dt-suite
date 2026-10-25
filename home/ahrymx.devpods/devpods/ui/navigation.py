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
   see the comment on `DevpodsApp.action_nav`.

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


DOMAINS: list[DomainCategory] = [
    DomainCategory(
        id="environments",
        label="Environments",
        icon="\U0001f4e6",
        subtitle="Pick a workspace and land in it",
        subcategories=[
            SubCategory(
                id="launch",
                label="Launch",
                icon="⚡",
                description="Choose an environment and a workspace, and go",
            ),
            SubCategory(
                id="containerfile",
                label="Containerfile",
                icon="\U0001f4dd",
                description="The generated block, and the file around it",
            ),
            SubCategory(
                id="mounts",
                label="Mounts",
                icon="\U0001f5c2",
                description="What the container can see of your machine",
            ),
        ],
    ),
    DomainCategory(
        id="images",
        label="Images",
        icon="\U0001f4bd",
        subtitle="What podman holds, and what it costs",
        subcategories=[
            SubCategory(
                id="local",
                label="Local",
                icon="\U0001f4e6",
                description="Every image on this machine, and what uses it",
            ),
            SubCategory(
                id="registry",
                label="Registry",
                icon="\U0001f50d",
                description="Search the registries, and pull what you need",
            ),
            SubCategory(
                id="reclaim",
                label="Reclaim",
                icon="\U0001f9f9",
                description="What podman is using, and what it can give back",
            ),
        ],
    ),
    DomainCategory(
        id="stats",
        label="Statistics",
        icon="\U0001f4ca",
        subtitle="What the vault holds, and what is running",
        subcategories=[
            # One page, so the ribbon draws no pills. It shares its domain's id
            # under rule 2 above, which is what lets `nav('stats')` mean the
            # page without a second name for the same thing.
            SubCategory(
                id="stats",
                label="Statistics",
                icon="\U0001f4ca",
                description="Environments and images counted, and what is up now",
            ),
        ],
    ),
    DomainCategory(
        id="agent",
        label="Agent",
        icon="\U0001f916",
        subtitle="Write a recipe with Claude Code",
        subcategories=[
            # One page, sharing its domain's id under rule 2, as Statistics does.
            #
            # A row of its own rather than a fourth tab under Environments:
            # that menu is "pick a workspace and land in it", and this page
            # lands nowhere -- its subjects are the agent's own environment and
            # what a session wrote.
            SubCategory(
                id="agent",
                label="Agent",
                icon="\U0001f916",
                description="A session that reads every recipe and drops revisions",
            ),
        ],
    ),
]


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
