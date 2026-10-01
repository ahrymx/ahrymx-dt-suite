"""Navigation domains and sub-categories configuration for settuings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SubCategory:
    """Sub-category descriptor."""

    id: str
    label: str
    icon: str
    description: str


@dataclass(frozen=True)
class DomainCategory:
    """Top-level merged domain containing multiple sub-categories."""

    id: str
    label: str
    icon: str
    subtitle: str
    subcategories: list[SubCategory]


DOMAINS: list[DomainCategory] = [
    DomainCategory(
        id="hardware",
        label="🖥   Displays & Hardware",
        icon="🖥",
        subtitle="Monitors, Inputs, Sound",
        subcategories=[
            SubCategory("displays", "🖥  Displays & Layout", "🖥", "Arrange monitors and resolution"),
            SubCategory("inputs", "⌨  Input Devices", "⌨", "Touchpad, keyboard, mouse"),
            SubCategory("audio", "🔊  Audio & Sound", "🔊", "Master volume and devices"),
        ],
    ),
    DomainCategory(
        id="desktop",
        label="🎨  Desktop & Styling",
        icon="🎨",
        subtitle="Themes, WM Gaps, Appearance",
        subcategories=[
            SubCategory("appearance", "🎨  Appearance & Theme", "🎨", "GTK, fonts, colors"),
            SubCategory("wm", "🪟  Window Manager", "🪟", "Gaps, borders, focus"),
        ],
    ),
    DomainCategory(
        id="power_net",
        label="⚡  Network & Power",
        icon="⚡",
        subtitle="Wi-Fi, Bluetooth, Battery",
        subcategories=[
            SubCategory("network", "📶  Network & Wi-Fi", "📶", "Interfaces and access points"),
            SubCategory("bluetooth", "ᛒ  Bluetooth", "ᛒ", "Pairing, devices, and radio"),
            SubCategory("power", "🔋  Power & Battery", "🔋", "Energy profile and timeouts"),
        ],
    ),
    DomainCategory(
        id="workflows",
        label="🚀  Workflows & Binds",
        icon="🚀",
        subtitle="Autostart, Shortcuts, Default Apps",
        subcategories=[
            SubCategory("startup", "🚀  Startup & Autostart", "🚀", "XDG autostart and exec"),
            SubCategory("shortcuts", "📱  App Shortcuts", "📱", "Application desktop entries"),
            SubCategory("default_apps", "⭐  Default Applications", "⭐", "MIME defaults"),
        ],
    ),
    DomainCategory(
        id="system_ops",
        label="⚙   System & Services",
        icon="⚙",
        subtitle="Systemd Daemons, Diagnostics",
        subcategories=[
            SubCategory("services", "⚙   Services & Daemons", "⚙", "Systemd user units"),
            SubCategory("system", "ℹ   System Diagnostics", "ℹ", "Host diagnostics and IPC"),
        ],
    ),
]

# Quick lookup mappings
SUBCAT_TO_DOMAIN: dict[str, str] = {}
SUBCAT_MAP: dict[str, SubCategory] = {}
DOMAIN_MAP: dict[str, DomainCategory] = {}

for domain in DOMAINS:
    DOMAIN_MAP[domain.id] = domain
    for subcat in domain.subcategories:
        SUBCAT_TO_DOMAIN[subcat.id] = domain.id
        SUBCAT_MAP[subcat.id] = subcat


def resolve_domain_and_subcat(category_or_domain: str) -> tuple[str, str]:
    """Resolve any domain or subcat ID to (domain_id, subcat_id)."""
    if category_or_domain in DOMAIN_MAP:
        domain = DOMAIN_MAP[category_or_domain]
        return domain.id, domain.subcategories[0].id
    if category_or_domain in SUBCAT_TO_DOMAIN:
        domain_id = SUBCAT_TO_DOMAIN[category_or_domain]
        return domain_id, category_or_domain
    return "hardware", "displays"


def register_subcat(domain_id: str, subcat: SubCategory) -> bool:
    """Register a new subcategory into an existing domain category.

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
    )

    for idx, d in enumerate(DOMAINS):
        if d.id == domain_id:
            DOMAINS[idx] = new_domain
            break

    DOMAIN_MAP[domain_id] = new_domain
    SUBCAT_TO_DOMAIN[subcat.id] = domain_id
    SUBCAT_MAP[subcat.id] = subcat
    return True

