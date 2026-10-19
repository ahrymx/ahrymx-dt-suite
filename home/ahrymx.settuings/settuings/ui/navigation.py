"""Navigation sections, domains and sub-categories for settuings.

The left column is two **sections**, and which one a domain belongs to is the
whole point of the arrangement:

    PLUGINS & BACKENDS      something pluggable answers for this page
      Window Manager        -> Sway (or mock), and its displays/inputs/gaps/exec
      Waybar Taskbar        -> registered by a plugin, not written here

    SYSTEM                  the machine itself, one entry per subsystem
      Appearance & Theme, Audio & Sound, Network & Wi-Fi, Bluetooth,
      Power & Battery, Services & Daemons, Apps & Defaults, Diagnostics

Everything in the first section is served by a swappable implementation, so the
pages under it change meaning when the backend does -- which is why those
domains are the only ones that draw a backend row. Everything in the second
section talks to the one system that is there.

Two id rules hold this together and both have bitten:

1. A **domain id must not collide with a different domain's subcat id**.
   `resolve_domain_and_subcat` looks at domains first, so a domain named `wm`
   would quietly steal `--view wm` from the gaps page waybar deep-links to.
   `register_domain` refuses such an id rather than shadowing it.
2. A domain **deliberately shares its id with its own first subcat**
   (`audio` the domain holds `audio` the page, `system` the menu holds `system`
   the Overview tab). That is not a collision: rule 1 is about a *different*
   domain's page. But "it resolves to the same page either way" is only true
   while the domain has **one** page -- `system` grew to three and the shared
   id then meant two different things, a menu and its first tab. `app.py`'s
   `action_nav` takes an `exact` flag to say which was meant; without it the
   remembered-page branch won and Overview could not be reached from its own
   tab. Every single-page domain here is one new tab away from that, so the
   flag is the rule, not a patch for Diagnostics.

`LEGACY_VIEW_IDS` keeps the five domain ids this file used to export working as
`--view` arguments, because they were documented and are in people's scripts.
"""

from __future__ import annotations

from dataclasses import dataclass

SECTION_BACKENDS = "backends"
SECTION_SYSTEM = "system"

# Render order of the sidebar sections, and the heading each one wears.
SECTION_ORDER: tuple[str, ...] = (SECTION_BACKENDS, SECTION_SYSTEM)
SECTION_LABELS: dict[str, str] = {
    SECTION_BACKENDS: "PLUGINS & BACKENDS",
    SECTION_SYSTEM: "SYSTEM",
}

# The one backend family that exists today. A domain naming it gets the backend
# row above its tabs; the string, rather than an import, is what keeps this
# module from depending on settuings.wm.
BACKEND_KIND_WM = "wm"


@dataclass(frozen=True)
class SubCategory:
    """One page: a tab within a domain.

    `label` carries **no icon**, unlike a domain's. A tab is 4 columns wider
    with one, and a domain with five tabs has no 4 columns to give: the pills
    box scrolls with its scrollbar hidden, so a tab that does not fit is not
    clipped or marked, it is simply gone. `icon` is still here -- it names the
    domain a plugin's page is promoted into (see `register_domain`).
    """

    id: str
    label: str
    icon: str
    description: str


@dataclass(frozen=True)
class DomainCategory:
    """One row in the left column, holding one or more pages."""

    id: str
    label: str
    icon: str
    subtitle: str
    subcategories: list[SubCategory]
    section: str = SECTION_SYSTEM
    # Non-empty means "this domain is served by a swappable backend of this
    # kind": the ribbon draws a row of them above the tabs.
    backend_kind: str = ""


DOMAINS: list[DomainCategory] = [
    DomainCategory(
        id="window_manager",
        label="🪟  Window Manager",
        icon="🪟",
        subtitle="Compositor: displays, inputs, layout, keys, startup",
        section=SECTION_BACKENDS,
        backend_kind=BACKEND_KIND_WM,
        subcategories=[
            SubCategory("displays", "Displays", "🖥", "Monitors, and the workspaces on them"),
            SubCategory("inputs", "Inputs", "⌨", "Touchpad, keyboard, mouse"),
            SubCategory("wm", "Layout", "🪟", "Gaps, borders, focus policy"),
            SubCategory("wm_keys", "Keybindings", "⌘", "Keyboard shortcuts and overrides"),
            SubCategory("wm_exec", "Startup", "🚀", "exec and exec_always directives"),
        ],
    ),
    DomainCategory(
        id="appearance",
        label="🎨  Appearance & Theme",
        icon="🎨",
        subtitle="GTK theme, icons, fonts",
        subcategories=[
            SubCategory("appearance", "Appearance & Theme", "🎨", "GTK, fonts, colors"),
        ],
    ),
    DomainCategory(
        id="audio",
        label="🔊  Audio & Sound",
        icon="🔊",
        subtitle="Master volume and devices",
        subcategories=[
            SubCategory("audio", "Audio & Sound", "🔊", "Master volume and devices"),
        ],
    ),
    DomainCategory(
        id="network",
        label="📶  Network & Wi-Fi",
        icon="📶",
        subtitle="Interfaces and access points",
        subcategories=[
            SubCategory("network", "Network & Wi-Fi", "📶", "Interfaces and access points"),
        ],
    ),
    DomainCategory(
        id="bluetooth",
        label="ᛒ  Bluetooth",
        icon="ᛒ",
        subtitle="Pairing, devices, and radio",
        subcategories=[
            SubCategory("bluetooth", "Bluetooth", "ᛒ", "Pairing, devices, and radio"),
        ],
    ),
    DomainCategory(
        id="power",
        label="🔋  Power & Battery",
        icon="🔋",
        subtitle="Energy profile and timeouts",
        subcategories=[
            SubCategory("power", "Power & Battery", "🔋", "Energy profile and timeouts"),
        ],
    ),
    DomainCategory(
        id="services",
        label="⚙   Services & Daemons",
        icon="⚙",
        subtitle="Systemd user units",
        subcategories=[
            SubCategory("services", "Services & Daemons", "⚙", "Systemd user units"),
        ],
    ),
    DomainCategory(
        id="apps",
        label="🚀  Apps & Defaults",
        icon="🚀",
        subtitle="Autostart, shortcuts, MIME defaults",
        subcategories=[
            SubCategory("startup", "Autostart", "🚀", "XDG autostart desktop entries"),
            SubCategory("shortcuts", "Shortcuts", "📱", "Application desktop entries"),
            SubCategory("default_apps", "Defaults", "⭐", "MIME and portal defaults"),
        ],
    ),
    DomainCategory(
        id="block_devices",
        label="💿  Devices",
        icon="💿",
        subtitle="PCI hardware, and mounting the drives attached to it",
        # Second to last, immediately above Diagnostics, because the two are
        # read next to each other: Diagnostics tells you a drive is unhealthy
        # and this is where you unmount it.
        #
        # The domain id matches neither of its pages, which is the
        # `window_manager` shape rather than the `audio` one. A two-tab domain
        # that shares its id with a tab is the trap rule 2 at the top of this
        # file describes -- `--view block_devices` would mean both the menu and
        # its first page, and which one won would depend on `action_nav`'s
        # `exact` flag. Not sharing the id costs nothing here: nobody has
        # `--view block_devices` in a script yet, since this menu is new.
        #
        # `pci` and not `hardware`: Diagnostics already owns a page called
        # Hardware (CPU, memory, fans), and rule 1 forbids taking an id that
        # another domain's page answers to. The two pages are different
        # questions anyway -- that one is live readings, this one is inventory.
        subcategories=[
            SubCategory("pci", "PCI Devices", "🔌", "Everything on the bus, and its driver"),
            SubCategory("drives", "Drives", "💿", "Mount, unmount, and set mount points"),
        ],
    ),
    DomainCategory(
        id="system",
        label="ℹ   System Diagnostics",
        icon="ℹ",
        subtitle="Host, hardware, storage and SMART",
        # Three pages, for the same reason the compositor has five: this was
        # one page holding host details, a CPU/RAM readout and the compositor
        # backend, and adding temperatures, swap, boot/firmware and a drives
        # table would have made it six cards deep. `system` stays first so
        # waybar's `settuings-launch --view system` still lands on Overview.
        subcategories=[
            SubCategory("system", "Overview", "ℹ", "Host, kernel, firmware, compositor"),
            SubCategory("hardware", "Hardware", "🔧", "CPU, memory, temperatures and fans"),
            SubCategory("storage", "Storage", "💾", "Drives, capacity and SMART health"),
        ],
    ),
]

# The domain ids this module exported before the two sections existed, each
# pointing at where that menu's first page lives now. `--view desktop` was in
# the README and in shell history; it still opens Appearance.
#
# `hardware` is no longer one of them. It used to alias Displays, because the
# old sidebar had a HARDWARE row holding displays and inputs -- and it is now
# a real page id, Diagnostics' CPU/memory/sensors tab. `--view hardware` still
# resolves and still opens a real page; it opens the page actually named that.
# Shadowing a live id with an alias is the one thing rule 1 at the top of this
# file forbids, so the alias had to go rather than win.
LEGACY_VIEW_IDS: dict[str, str] = {
    "desktop": "appearance",
    "power_net": "network",
    "workflows": "startup",
    "system_ops": "services",
}

# Where navigation lands when asked for something it has never heard of.
FALLBACK_DOMAIN = "window_manager"
FALLBACK_SUBCAT = "displays"

# Quick lookup mappings
SUBCAT_TO_DOMAIN: dict[str, str] = {}
SUBCAT_MAP: dict[str, SubCategory] = {}
DOMAIN_MAP: dict[str, DomainCategory] = {}


def _index(domain: DomainCategory) -> None:
    DOMAIN_MAP[domain.id] = domain
    for subcat in domain.subcategories:
        SUBCAT_TO_DOMAIN[subcat.id] = domain.id
        SUBCAT_MAP[subcat.id] = subcat


for _domain in DOMAINS:
    _index(_domain)


def domains_in_section(section: str) -> list[DomainCategory]:
    """Every domain in `section`, in the order they were registered."""
    return [d for d in DOMAINS if d.section == section]


def navigable_view_ids() -> list[str]:
    """Every id `resolve_domain_and_subcat` resolves to a real page.

    Includes the pages plugins have registered, so this is only the whole truth
    after plugin discovery has run.
    """
    ids = set(DOMAIN_MAP) | set(SUBCAT_TO_DOMAIN) | set(LEGACY_VIEW_IDS)
    return sorted(ids)


def resolve_domain_and_subcat(category_or_domain: str) -> tuple[str, str]:
    """Resolve any domain, page or legacy id to (domain_id, subcat_id)."""
    if category_or_domain in DOMAIN_MAP:
        domain = DOMAIN_MAP[category_or_domain]
        return domain.id, domain.subcategories[0].id
    if category_or_domain in SUBCAT_TO_DOMAIN:
        domain_id = SUBCAT_TO_DOMAIN[category_or_domain]
        return domain_id, category_or_domain
    aliased = LEGACY_VIEW_IDS.get(category_or_domain)
    if aliased is not None and aliased in SUBCAT_TO_DOMAIN:
        return SUBCAT_TO_DOMAIN[aliased], aliased
    return FALLBACK_DOMAIN, FALLBACK_SUBCAT


def register_domain(domain: DomainCategory) -> bool:
    """Add a whole new row to the left column, usually for a plugin.

    Refused, rather than merged or shadowed, if the id is already a domain or is
    another domain's page -- see rule 1 at the top of this file.
    """
    if domain.id in DOMAIN_MAP:
        return False
    owner = SUBCAT_TO_DOMAIN.get(domain.id)
    if owner is not None and owner != domain.id:
        return False
    if not domain.subcategories:
        return False

    DOMAINS.append(domain)
    _index(domain)
    return True


def register_subcat(domain_id: str, subcat: SubCategory) -> bool:
    """Add one more page to an existing domain.

    Updates DOMAINS, DOMAIN_MAP, SUBCAT_TO_DOMAIN, and SUBCAT_MAP idempotently.
    """
    if domain_id not in DOMAIN_MAP:
        return False

    domain = DOMAIN_MAP[domain_id]
    for existing in domain.subcategories:
        if existing.id == subcat.id:
            return False

    new_subcats = list(domain.subcategories) + [subcat]
    new_domain = DomainCategory(
        id=domain.id,
        label=domain.label,
        icon=domain.icon,
        subtitle=domain.subtitle,
        subcategories=new_subcats,
        section=domain.section,
        backend_kind=domain.backend_kind,
    )

    for idx, d in enumerate(DOMAINS):
        if d.id == domain_id:
            DOMAINS[idx] = new_domain
            break

    _index(new_domain)
    return True
