"""The generated Containerfile block, and the file it lives in.

One invariant, and everything here exists to keep it: **the block is never
edited, only re-rendered.** devpods owns a marker-delimited region rendered
whole from `devpods.toml`; everything outside the markers is the user's and is
never read, moved or rewritten.

That is what makes a generated Containerfile safe to own. The alternative --
finding the `FROM` line and changing it, finding the `apt-get install` and
adding a package to it -- is a program editing a file by guessing at its
structure, and it goes wrong the first time somebody writes two `FROM`s for a
multi-stage build. Here there is nothing to guess: the region between the
markers is replaced, and if the markers are not exactly one pair devpods
refuses to write and says which lines it found.

Three functions, all pure:

* `render(spec)` -- the block, from an `EnvironmentSpec` and the host's uid.
* `split(text)` -- the block and the user's text, or a refusal naming lines.
* `splice(text, block)` -- the file with this block in it.

**Where the block goes.** First, when there is not one already: a Containerfile
starts with `FROM`, so a block appended to the bottom would be a file that does
not build. When there *is* one, it is replaced where it sits -- a user who
moved the block below some `ARG`s of their own meant to, and re-rendering it
back to the top would move their lines instead of ours.

**The uid is not stored.** `--userns=keep-id` maps your host uid to the same
uid inside the container, so the block's `USER_UID` has to be the uid of
whoever is building it. Storing it in `devpods.toml` would make an environment
directory copied to another machine, or shared, build a container whose files
in `/workspace` belong to nobody. So it is read at render time and `render`
takes it as an argument for the tests to pin.
"""

from __future__ import annotations

import os
import re
from importlib import resources
from pathlib import Path

from pydantic import BaseModel, Field

from devpods.core.claude import discover_claude_accounts
from devpods.core.models import DEFAULT_BASE_IMAGE, EnvironmentSpec

MARKER_OPEN = "# >>> devpods generated >>>"
MARKER_CLOSE = "# <<< devpods generated <<<"

#: Installed into every generated block, whatever else is asked for. Small on
#: purpose: these are the packages the Containerfile itself needs to be true --
#: `ca-certificates` so anything can fetch over TLS, `git` because a workspace
#: is a checkout, `curl` and `less` because every other instruction people add
#: assumes them. Anything with an opinion in it is `apt_packages`, which is the
#: reader's own list and the only other thing the block installs.
ALWAYS_INSTALL = ("ca-certificates", "curl", "git", "less")

#: The bases devpods renders a block for, in the order a field offers them.
#:
#: Not a suggestion and not a default somebody may type over: the template
#: below is **apt**, start to finish -- `DEBIAN_FRONTEND`, `apt-get install
#: --no-install-recommends`, `/var/lib/apt/lists` -- and the packages people
#: name are Debian package names. A base without apt produces a file
#: that fails on the block's first `RUN`, which is why this is a list and not
#: an `Input`. Nothing can be told from an image reference either: a private
#: `registry.example.com/team/debian-base:1` is apt and an `org/alpine-python`
#: is not, so the only honest test is whether devpods has a template for it.
#:
#: **Two rules an entry has to meet.** It must install with apt and have
#: `groupadd`/`useradd` and `/bin/bash`; and **uid 1000 must be free in it**,
#: because the block's `useradd` is unguarded on purpose -- a base that already
#: holds a uid-1000 user fails the build, and some do (check before adding
#: one). Both entries here are Debian, which is one template and one set of
#: package names.
#:
#: A second *family* is not a third string: it needs its own template and its
#: own package-name table, so this becomes a record then. `base` in
#: `devpods.toml` stays the image reference either way.
SUPPORTED_BASES: tuple[str, ...] = (DEFAULT_BASE_IMAGE, "debian:bookworm-slim")

_TEMPLATE_FIELDS = ("base", "container_user", "uid", "gid", "apt_block", "aliases_block")

_FROM_LINE = re.compile(r"^\s*FROM\s", re.I)


class Split(BaseModel):
    """What `split` found: a block, the user's text, or a reason it refused."""

    ok: bool = True
    block: str | None = None
    user_text: str = ""
    reason: str | None = None
    #: 1-based line numbers of every marker seen, so a refusal can name them.
    open_lines: list[int] = Field(default_factory=list)
    close_lines: list[int] = Field(default_factory=list)

    @property
    def has_block(self) -> bool:
        return self.block is not None


def _template() -> str:
    """The shipped `Containerfile.tmpl`.

    Read through `importlib.resources` rather than by path: the installed app
    runs out of a wheel in a virtualenv, where `__file__`-relative paths are
    right by accident and only while the layout does not change.
    """
    return (
        resources.files("devpods.templates")
        .joinpath("Containerfile.tmpl")
        .read_text(encoding="utf-8")
    )


def packages_for(spec: EnvironmentSpec) -> list[str]:
    """Every apt package the block will install, in install order, deduplicated.

    Order is `ALWAYS_INSTALL`, then `apt_packages` as the reader wrote them.
    Deduplicated because asking for `git` again is a reasonable thing to do by
    hand and a duplicate in the generated block looks like devpods made a
    mistake.
    """
    out: list[str] = []
    for name in (*ALWAYS_INSTALL, *spec.apt_packages):
        if name and name not in out:
            out.append(name)
    return out


def is_supported_base(image: str) -> bool:
    """Whether `SUPPORTED_BASES` holds this image.

    Compared whole, because a tag is the half that matters: `debian:latest`
    follows stable and will one day be an apt release this template has never
    been run against, so matching on `debian` would answer yes to an image
    nobody has tried.
    """
    return image in SUPPORTED_BASES


def aliases_for(spec: EnvironmentSpec, home: Path | None = None) -> str:
    """The generated dev & Claude Code multi-account aliases block, or empty string.

    Appended to `/etc/bash.bashrc` so that interactive shells always execute
    the aliases and account functions, even when `persist_home` mounts
    `<env>/home` over `/home/<user>`.
    """
    if not spec.aliases:
        return ""
    accounts = (
        list(spec.claude_accounts)
        if spec.claude_accounts
        else discover_claude_accounts(home)
    )
    lines = [
        "",
        "",
        "# Setup bashrc environment with ChronoAnvil / JS development & AI aliases",
        "RUN printf '%s\\n' \\",
        "    '' \\",
        "    'export COLORTERM=truecolor' \\",
        '    \'export CLAUDE_CONFIG_DIR="$HOME/.claude"\' \\',
        "    '' \\",
        '    \'alias ls="eza --icons --group-directories-first"\' \\',
        '    \'alias ll="eza -la --icons --group-directories-first --git"\' \\',
        '    \'alias tree="eza --tree --icons"\' \\',
        '    \'alias cat="bat --paging=never --style=plain"\' \\',
        '    \'alias lg="lazygit"\' \\',
    ]
    for acc in accounts:
        lines.extend([
            f"    'claude-{acc}() {{' \\",
            f"    '    export CLAUDE_CONFIG_DIR=\"$HOME/.claude/{acc}\"' \\",
            f"    '    export XDG_CONFIG_HOME=\"$HOME/.claude/{acc}/.config\"' \\",
            f"    '    mkdir -p \"$HOME/.claude/{acc}/.config/claude-code\"' \\",
            f"    '    ln -sf \"$HOME/.claude/{acc}/.claude.json\" \"$HOME/.claude.json\" 2>/dev/null || true' \\",
            "    '    command claude \"$@\"' \\",
            "    '}' \\",
        ])
    lines.append("    >> /etc/bash.bashrc")
    return "\n".join(lines)


def render(
    spec: EnvironmentSpec,
    *,
    uid: int | None = None,
    gid: int | None = None,
    home: Path | None = None,
) -> str:
    """The generated block, markers included, for `spec`.

    `uid`/`gid` default to this process's -- see the module docstring for why
    they are not in `devpods.toml`.
    """
    packages = packages_for(spec)
    # Each package on its own line with a continuation, so a diff of two
    # generated blocks is the packages that changed rather than one long line.
    apt_block = "\n".join(f"    {name} \\" for name in packages)
    rendered = _template().format(
        base=spec.base,
        container_user=spec.container_user or "dev",
        uid=os.getuid() if uid is None else uid,
        gid=os.getgid() if gid is None else gid,
        apt_block=apt_block,
        aliases_block=aliases_for(spec, home=home),
    )
    return rendered.strip("\n")


def split(text: str) -> Split:
    """Separate the generated block from the user's text.

    Refuses on anything but zero or one well-formed pair, naming the lines it
    found. Never guesses which pair is real: a file with two opening markers is
    one somebody edited by hand or merged badly, and overwriting the wrong
    region loses work that has no copy anywhere.
    """
    lines = text.splitlines()
    opens = [i + 1 for i, line in enumerate(lines) if line.strip() == MARKER_OPEN]
    closes = [i + 1 for i, line in enumerate(lines) if line.strip() == MARKER_CLOSE]
    found = Split(open_lines=opens, close_lines=closes)

    if not opens and not closes:
        found.user_text = text
        return found

    if len(opens) != 1 or len(closes) != 1:
        found.ok = False
        found.reason = (
            f"expected one pair of devpods markers, found {len(opens)} opening "
            f"(line{'s' if len(opens) != 1 else ''} "
            f"{', '.join(map(str, opens)) or 'none'}) and {len(closes)} closing "
            f"(line{'s' if len(closes) != 1 else ''} "
            f"{', '.join(map(str, closes)) or 'none'})"
        )
        return found

    start, end = opens[0], closes[0]
    if end < start:
        found.ok = False
        found.reason = (
            f"the closing devpods marker is on line {end}, above the opening "
            f"one on line {start}"
        )
        return found

    found.block = "\n".join(lines[start - 1 : end])
    before = lines[: start - 1]
    after = lines[end:]
    found.user_text = "\n".join([*before, *after])
    return found


def splice(text: str, block: str) -> str:
    """`text` with `block` as its generated region.

    Assumes `split(text).ok`; the caller checks, because a refusal is something
    the page has to show rather than something to raise past it.
    """
    lines = text.splitlines()
    opens = [i for i, line in enumerate(lines) if line.strip() == MARKER_OPEN]
    closes = [i for i, line in enumerate(lines) if line.strip() == MARKER_CLOSE]

    if len(opens) == 1 and len(closes) == 1 and closes[0] >= opens[0]:
        replaced = [*lines[: opens[0]], *block.splitlines(), *lines[closes[0] + 1 :]]
        return _joined(replaced)

    # No block yet: the block goes first, because `FROM` has to.
    body = text.lstrip("\n")
    if not body.strip():
        return _joined(block.splitlines())
    return _joined([*block.splitlines(), "", *body.splitlines()])


def _joined(lines: list[str]) -> str:
    """Lines as a file: one trailing newline, never two, never none."""
    return "\n".join(lines).rstrip("\n") + "\n"


#: What sits below the markers in a brand-new Containerfile.
#:
#: Comments rather than instructions, because a new environment has to BUILD:
#: the generated block is already a complete recipe, and a skeleton that
#: shipped a real `RUN` nobody asked for would be a build failure on an
#: environment the person has not edited yet. What it is for is to say, in the
#: file itself, where the hand-written half goes -- the one thing the page
#: explains that the file otherwise does not.
NEW_FILE_SKELETON = """\
# Everything below this line is yours. devpods re-renders
# the block above and never edits down here.
#
# Anything `apt_packages` in devpods.toml cannot say goes here:
#
#   RUN cargo install just
#   COPY etc/motd /etc/motd
"""


def new_file(
    spec: EnvironmentSpec,
    *,
    uid: int | None = None,
    gid: int | None = None,
    home: Path | None = None,
) -> str:
    """The whole Containerfile a new environment starts with.

    `splice` rather than string concatenation, deliberately: where the block
    goes is a rule with one home, and "the block goes first, because `FROM`
    has to" is that rule's own comment. A new file is just the degenerate case
    of splicing into text that has no block yet, so it takes the same path as
    adopting somebody else's file and cannot drift from it.
    """
    return splice(NEW_FILE_SKELETON, render(spec, uid=uid, gid=gid, home=home))


def rerendered(
    text: str,
    spec: EnvironmentSpec,
    *,
    uid: int | None = None,
    gid: int | None = None,
    home: Path | None = None,
) -> tuple[str, str | None]:
    """`text` with devpods' block rendered again from `spec`, or a refusal.

    The three calls this wraps -- check the markers, render, splice -- are the
    whole write path, and they have two callers: the Containerfile page's write
    button, and `core/agent.applied_recipe`, which is how a revision an agent
    session dropped gets devpods' own block rather than whatever the agent
    wrote between the markers. One function, because a second copy of the
    sequence is a second place the marker check could be left out, and leaving
    it out is what overwrites a region somebody edited by hand.

    Returns `("", reason)` when the file's markers are not a single pair. The
    caller shows the reason: a refusal is a thing to say on the page, not an
    exception to raise past it.
    """
    found = split(text)
    if not found.ok:
        return "", found.reason or "the markers are not a single pair"
    return splice(text, render(spec, uid=uid, gid=gid, home=home)), None


def has_from(text: str) -> bool:
    """Whether `text` holds a `FROM` instruction anywhere, block included.

    The one spelling of what counts as a `FROM` line, so a caller asking "is
    this a Containerfile at all" and `from_lines_outside_block` asking "whose
    `FROM` is this" cannot come to disagree about the same line.
    """
    return any(_FROM_LINE.match(line) for line in text.splitlines())


def from_lines_outside_block(text: str) -> list[int]:
    """1-based line numbers of `FROM` instructions outside the generated block.

    What the adopt dialog asks about. An adopted file whose own `FROM` survives
    below devpods' block is a two-stage build nobody meant to write: podman
    takes the last `FROM` as the final stage, so the block's base image is
    silently not the one that gets run.
    """
    found = split(text)
    if not found.ok:
        return []
    # Line numbers have to be the ones in the file the user can see, so the
    # original text is scanned and the block's range excluded rather than
    # numbering the extracted user text, whose lines have moved.
    inside: set[int] = set()
    if found.has_block and found.open_lines and found.close_lines:
        inside = set(range(found.open_lines[0], found.close_lines[0] + 1))
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if number not in inside and _FROM_LINE.match(line)
    ]


def template_fields() -> tuple[str, ...]:
    """The placeholders `render` fills. Read by `check.sh`, not by the app."""
    return _TEMPLATE_FIELDS
