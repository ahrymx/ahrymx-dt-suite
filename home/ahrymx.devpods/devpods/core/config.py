"""An environment's answers: `devpods.toml`, and the bash `devpods.conf` it replaced.

The TUI reads and writes `devpods.toml`. It also *reads* a `devpods.conf` left
over from the bash devpods, which was shell and got `source`d at launch -- and
that is the whole reason for the format change: a file the launcher executes
cannot be edited by a program without the program deciding what a conditional
means.

So the legacy reader never sources, never evals and never expands anything it
was not asked to. `lib/meta.sh:120` is this repo's statement of the rule for its
own parser: the right-hand side is expanded once, by the assignment, and never a
second time. Here the three recognised variables are matched by shape, their
values split with `shlex` (which strips quotes and expands nothing), and
`$HOME`, `~` and `$CONTAINER_USERNAME` are substituted because those three are
the ones the shipped example used. **Any other `$VAR`, and any `$(...)` or
backtick, makes that line unmigratable**: it is reported with its literal text
for the user to redo, never guessed at. Every line the reader did not recognise
is reported too, so a conditional nobody thought about cannot vanish quietly.
"""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

import tomli_w
import tomllib
from pydantic import BaseModel, Field

from devpods.core.models import EnvironmentSpec, Mount, Outcome
from devpods.core.paths import CONFIG_NAME, LEGACY_CONFIG_NAME

#: What the legacy reader will substitute, and nothing else.
_SAFE_EXPANSIONS = ("HOME", "CONTAINER_USERNAME")

_ASSIGN = re.compile(r"^([A-Z_][A-Z0-9_]*)\+?=(.*)$")
_UNSAFE = re.compile(r"\$\(|`|\$\{?(?!(?:" + "|".join(_SAFE_EXPANSIONS) + r")\b)[A-Za-z_]")

#: The tool sets devpods used to offer, kept for exactly one purpose: reading
#: a `devpods.toml` that still names them.
#:
#: Nothing writes `tools` any more. Named sets were a second way to ask for
#: packages beside `apt_packages`, and two controls for one question on one
#: card is a card nobody can answer -- so the sets went and the list stayed.
#: A file that has the key is **expanded, not ignored**: dropping it would
#: take `python3` and `ripgrep` out of the next build of an environment that
#: has had them for months, and the reader would find out by using the image.
#: The expansion is the sets' packages, in the order they were named, in front
#: of whatever `apt_packages` already held -- which is exactly the order
#: `packages_for` used to put them in, so a migrated file renders the block it
#: rendered before, byte for byte. A name that is not a set here installed
#: nothing then and is dropped now.
RETIRED_TOOL_SETS: dict[str, tuple[str, ...]] = {
    "build": ("build-essential", "pkg-config"),
    "python": ("python3", "python3-venv", "python3-pip"),
    "node": ("nodejs", "npm"),
    "search": ("ripgrep", "fd-find"),
}

#: Written at the top of every devpods.toml, so a file found later says what
#: wrote it and what reads it.
_HEADER = """\
# devpods environment configuration.
#
# Written and read by the devpods TUI; safe to edit by hand. This replaced the
# bash devpods.conf, which had to be `source`d -- see `devpods.conf.migrated`
# beside this file if one was migrated.
"""


class LegacyRead(BaseModel):
    """What could be recovered from a `devpods.conf`, and what could not."""

    spec: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    unmigratable: list[str] = Field(default_factory=list)
    unrecognised: list[str] = Field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.unmigratable and not self.unrecognised


def _expand_safely(value: str, container_user: str) -> str | None:
    """`value` with the three known expansions done, or None if it holds others."""
    if _UNSAFE.search(value):
        return None
    out = value
    if out.startswith("~"):
        out = os.path.expanduser(out)
    out = out.replace("${HOME}", str(Path.home())).replace("$HOME", str(Path.home()))
    if container_user:
        out = out.replace("${CONTAINER_USERNAME}", container_user)
        out = out.replace("$CONTAINER_USERNAME", container_user)
    elif "CONTAINER_USERNAME" in out:
        return None
    return out


def _mount_from_spec(spec: str) -> Mount | None:
    """`src:dst[:opts]` as a Mount, or None if it is not that shape."""
    parts = spec.split(":")
    if len(parts) == 2:
        return Mount(source=parts[0], target=parts[1], options="")
    if len(parts) == 3:
        return Mount(source=parts[0], target=parts[1], options=parts[2])
    return None


def read_legacy(path: Path) -> LegacyRead:
    """A bash `devpods.conf`, read without being run."""
    out = LegacyRead()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        out.unrecognised.append(f"{path} could not be read: {error}")
        return out

    # Array assignments may span lines, so lines are joined until the parens
    # balance before anything is matched.
    lines: list[str] = []
    pending = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pending = f"{pending} {line}".strip() if pending else line
        if pending.count("(") == pending.count(")"):
            lines.append(pending)
            pending = ""
    if pending:
        out.unrecognised.append(pending)

    for line in lines:
        match = _ASSIGN.match(line)
        if not match:
            out.unrecognised.append(line)
            continue
        name, rhs = match.group(1), match.group(2).strip()

        if name == "CONTAINER_USERNAME":
            value = _expand_safely(_one(rhs), out.spec.container_user)
            if value is None:
                out.unmigratable.append(line)
            else:
                out.spec.container_user = value
        elif name == "AUTO_MOUNT_CREDENTIALS":
            out.spec.auto_mount_credentials = _one(rhs).lower() != "false"
        elif name == "EXTRA_MOUNTS":
            out.spec.mounts.extend(_mounts_from_array(rhs, out, line))
        else:
            out.unrecognised.append(line)
    return out


def _one(rhs: str) -> str:
    """The single word on the right of an assignment, unquoted."""
    try:
        words = shlex.split(rhs, comments=True)
    except ValueError:
        return rhs
    return words[0] if words else ""


def _mounts_from_array(rhs: str, out: LegacyRead, line: str) -> list[Mount]:
    """`("-v" "src:dst:opts")` as Mounts, recording what could not be read."""
    inner = rhs.strip()
    if inner.startswith("(") and inner.endswith(")"):
        inner = inner[1:-1]
    try:
        words = shlex.split(inner, comments=True)
    except ValueError:
        out.unrecognised.append(line)
        return []

    mounts: list[Mount] = []
    for word in words:
        if word in ("-v", "--volume"):
            continue
        # Expanded to find out whether it CAN be, then stored as written: the
        # toml this is migrating into expands `~`, `$HOME` and
        # `$CONTAINER_USERNAME` itself, so keeping them is what makes the
        # migrated file say what the conf said rather than what it meant on the
        # machine the migration happened to run on.
        expanded = _expand_safely(word, out.spec.container_user)
        if expanded is None:
            out.unmigratable.append(line)
            continue
        mount = _mount_from_spec(word)
        resolved = _mount_from_spec(expanded)
        if mount is None or resolved is None:
            out.unrecognised.append(line)
            continue
        mount.resolved_source = resolved.source
        mount.resolved_target = resolved.target
        mounts.append(mount)
    return mounts


def _expand_spec_mounts(spec: EnvironmentSpec) -> None:
    """Expand `~`, `$HOME` and `$CONTAINER_USERNAME` in a spec's mounts, in place.

    The legacy reader has always done this, and a `devpods.toml` has to mean
    the same thing as the conf it replaced: the shipped example documents
    `$HOME/.ssh` as a mount source, and a spec where that reached podman
    literally would mount a freshly-created directory called `$HOME`.

    The same three expansions, and no others -- `_expand_safely` is the one
    place that list lives. A mount it refuses keeps its literal text and is
    marked `unusable`, because the person wrote it on purpose and needs to be
    told which one devpods will not run rather than finding it missing.

    The result goes in `resolved_source`/`resolved_target` and the written form
    is left alone, so `write_spec(read_spec(d))` puts back the file it read.
    Expanding in place was the first version of this and it meant the Mounts
    page could not save without baking this machine's home directory into a
    file whose own shipped example documents `$HOME/.ssh`.
    """
    for mount in spec.mounts:
        source = _expand_safely(mount.source, spec.container_user)
        target = _expand_safely(mount.target, spec.container_user)
        if source is None or target is None:
            mount.unusable = True
            mount.reason = (
                "holds something devpods will not expand: only ~, $HOME and "
                "$CONTAINER_USERNAME are substituted"
            )
            continue
        mount.resolved_source = source
        mount.resolved_target = target


def expand_retired_tool_sets(data: dict) -> dict:
    """A read `devpods.toml` with any `tools` key folded into `apt_packages`.

    In place of the document, not of the file: the key is left on disk until
    something saves the environment, and then it is gone because nothing writes
    it. See `RETIRED_TOOL_SETS` for why this expands rather than ignores.
    """
    tools = data.get("tools")
    if not isinstance(tools, list):
        return data
    named = [
        package
        for tool in tools
        for package in RETIRED_TOOL_SETS.get(tool, ())
        if isinstance(tool, str)
    ]
    existing = data.get("apt_packages")
    packages: list[str] = []
    for package in [*named, *(existing if isinstance(existing, list) else [])]:
        if package and package not in packages:
            packages.append(package)
    return {**data, "apt_packages": packages}


def read_spec(env_dir: Path) -> tuple[EnvironmentSpec, str]:
    """An environment's answers, and which file they came from.

    Returns the spec and one of `"toml"`, `"legacy"` or `""`. A `devpods.toml`
    wins when both are present: the migration leaves the conf renamed, so a
    machine holding both un-renamed is one where the user wrote the toml by hand.
    """
    toml_path = env_dir / CONFIG_NAME
    if toml_path.is_file():
        try:
            data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return EnvironmentSpec(), ""
        spec = EnvironmentSpec.model_validate(expand_retired_tool_sets(data))
        _expand_spec_mounts(spec)
        return spec, "toml"

    legacy_path = env_dir / LEGACY_CONFIG_NAME
    if legacy_path.is_file():
        return read_legacy(legacy_path).spec, "legacy"

    return EnvironmentSpec(), ""


def spec_to_document(spec: EnvironmentSpec) -> dict:
    """The spec as the mapping that gets serialised. Separated so it is testable."""
    document: dict = {
        "container_user": spec.container_user,
        "auto_mount_credentials": spec.auto_mount_credentials,
        "aliases": spec.aliases,
        "base": spec.base,
        "apt_packages": list(spec.apt_packages),
        # Written always, like `auto_mount_credentials` and unlike `mounts`:
        # it is one answer with two states rather than a list that can be
        # absent, and a file that only names it when it is on reads as a
        # file where the question was never asked.
        "persist_home": spec.persist_home,
    }
    if spec.claude_accounts:
        document["claude_accounts"] = list(spec.claude_accounts)
    if spec.mounts:
        # The written form, never the resolved one, and the label when there is
        # one -- a mount the person named keeps its name across a save.
        document["mounts"] = [
            {
                "source": m.source,
                "target": m.target,
                "options": m.options,
                **({"label": m.label} if m.label else {}),
            }
            for m in spec.mounts
        ]
    return document


def spec_to_toml(spec: EnvironmentSpec) -> str:
    """The text of a `devpods.toml`, header and all.

    Separated from `write_spec` because there are two ways a toml comes to
    exist and only one of them has a directory to write into yet: saving an
    answer on the Containerfile page, and setting up an environment that does
    not exist, where the file is handed to `create_environment` as text along
    with the recipe. One serialiser, so the file a new environment gets is the
    same file an edited one gets -- including the header, whose absence is how
    you tell a hand-written toml from devpods' at a glance.
    """
    return f"{_HEADER}\n{tomli_w.dumps(spec_to_document(spec))}"


def write_spec(env_dir: Path, spec: EnvironmentSpec) -> Outcome:
    """Write `devpods.toml`. The only writer; nothing appends to it."""
    path = env_dir / CONFIG_NAME
    try:
        path.write_text(spec_to_toml(spec), encoding="utf-8")
    except (OSError, TypeError, ValueError) as error:
        return Outcome(ok=False, message=f"could not write {path.name}", detail=str(error))
    return Outcome(ok=True, message=f"wrote {path.name}")


def migrate_legacy(env_dir: Path) -> Outcome:
    """Write the toml from the conf, then take the conf out of the way.

    The conf is renamed rather than removed: it is the user's file, it may hold
    lines the reader reported as unmigratable, and anything else on the machine
    that sources it stops finding it either way.
    """
    legacy_path = env_dir / LEGACY_CONFIG_NAME
    if not legacy_path.is_file():
        return Outcome(ok=False, message=f"no {LEGACY_CONFIG_NAME} in {env_dir.name}")

    read = read_legacy(legacy_path)
    written = write_spec(env_dir, read.spec)
    if not written.ok:
        return written

    target = env_dir / f"{LEGACY_CONFIG_NAME}.migrated"
    try:
        legacy_path.rename(target)
    except OSError as error:
        return Outcome(
            ok=False,
            message=f"wrote {CONFIG_NAME}, but {LEGACY_CONFIG_NAME} is still there",
            detail=str(error),
        )

    left = len(read.unmigratable) + len(read.unrecognised)
    detail = None if read.clean else f"{left} line(s) could not be migrated; see {target.name}"
    return Outcome(ok=True, message=f"migrated to {CONFIG_NAME}", detail=detail)
