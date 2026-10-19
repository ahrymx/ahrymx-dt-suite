# nftables-generator

## What it is

A single self-contained HTML page that builds an `nftables` ruleset from a few
answers — interfaces, which services to let in, whether to forward, what to log
— and hands you the finished `nftables.conf` to paste.

It is a page rather than a script because writing a firewall is the kind of
thing you want to see all of before you commit to it: every rule the answers
imply is visible at once, and nothing is applied to the machine. Generating is
the whole job; installing the result is yours.

Open it from the filesystem, with no server and no network:

```bash
xdg-open ~/Programs/nftables-generator/nftables-generator.html
```

## Install

From this package directory:

```bash
./install.sh
```

Copies `payload/` to `~/Programs/nftables-generator` and stops there. Nothing
is added to `$PATH`, no `.desktop` entry is written, and no browser is
registered for it.

The installer is four lines: `lib/install-tool.sh` is the one implementation,
shared by every package under `tools/`. `payload/` is the part that gets
copied; this README, `check.sh` and `package.meta` are repo plumbing and stay
here.

## Flags

All of them come from the shared installer, so they mean the same thing here as
in every other package:

```
    --copy               Copy payload/ into place (default)
    --link               Symlink back into this checkout instead
-n, --dry-run            Print what would happen, change nothing
    --uninstall          Remove what the installer created
    --programs-dir DIR   Install under DIR instead of ~/Programs
    --status             Report whether each destination is installed
    --payload            List what this package would place
-h, --help               Show this help message
```

## What it places

| Destination | What it is |
| --- | --- |
| `~/Programs/nftables-generator/` | a copy of `payload/` — the one HTML file |

`./install.sh --payload` prints that row on a machine where none of it is, and
`--status` prints the same row with its state instead of its source.

Anything already at that path is moved to `nftables-generator.bak.<timestamp>`
first, and a destination whose content already matches is left alone rather
than backed up again.

## Dependencies

None to install. It needs a browser, and any of them will do — there is no
JavaScript framework, no build step and no network request.

`check.sh` enforces that: a remote `<script>` is an error, because the page is
opened from a `file://` URL and a generator whose logic never arrives produces
nothing. A remote stylesheet is a warning instead — the page currently pulls
two families from Google Fonts, and offline it falls back to the local stack
and renders plainer. One verdict for both would either excuse a broken tool or
fail a working one.

## Uninstall

```bash
./install.sh --uninstall
```

Removes `~/Programs/nftables-generator` if it is the directory the installer
put there, and reports anything it finds that it did not create rather than
deleting it.

## Tests

```bash
./check.sh
```

There is no test suite: the package is one static file and one shared
installer, and `lib/tests/test_install_tool.sh` already holds that installer to
the payload contract. What `check.sh` adds is the two things only this package
can answer — that the page is there and is HTML, and that it loads nothing it
cannot load offline.
