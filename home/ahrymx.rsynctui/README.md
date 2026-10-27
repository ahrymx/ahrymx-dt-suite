# rsynctui

Space-conservative Textual TUI frontend for `rsync` with saved sync profiles, dry-run diff visualization, real-time monitoring, run history audit trail, and non-intrusive connection sanity checks.

## What it is

`rsynctui` is a five-tab terminal frontend for `rsync`. Unlike multi-domain tools that dedicate a left sidebar to navigation, `rsynctui` eliminates the sidebar completely and places a compact horizontal tab ribbon directly beneath the header (`[1. Profiles]  [2. Plan & Diff]  [3. Monitor]  [4. History]  [5. Connections]`), dedicating 100% of the terminal width to sync profiles, itemized diffs, live transfer telemetry, and connection diagnostics.

## Install

```sh
./install.sh          # interactive prompts for paths
./install.sh -y       # non-interactive install with defaults
./rsynctui-run        # run directly from the checkout in an editable .venv
```

## Flags

| Flag | What it does |
| --- | --- |
| `--bin-dir <PATH>` | Where the `rsynctui` launcher goes (default: `~/.local/bin`) |
| `--app-dir <PATH>` | Where the virtualenv lives (default: `~/.local/share/rsynctui`) |
| `--desktop-dir <PATH>` | Where `rsynctui.desktop` goes (default: `~/.local/share/applications`) |
| `--terminal <CMD>` | Terminal command prefix for the desktop launcher |
| `--no-desktop` | Skip creating the `.desktop` entry |
| `-y`, `--yes` | Accept every default without prompting |
| `-n`, `--dry-run` | Print what would happen and touch nothing |
| `--uninstall` | Remove what this installer placed |
| `--status` | Report whether each destination is installed |
| `--payload` | List what this package would place |
| `-h`, `--help` | Show help message |

Every option that takes a value also accepts `--opt=VALUE`.

## What it places

Run `./install.sh --payload` to list every destination this package manages:

- `~/.local/bin/rsynctui` — generated launcher script
- `~/.local/share/rsynctui/venv` — isolated Python virtual environment
- `~/.local/share/rsynctui/uninstall.sh` — standalone uninstall helper
- `~/.local/share/applications/rsynctui.desktop` — desktop entry

## Dependencies

- `rsync` — underlying file synchronization engine
- `python3` and `python3-venv` — runtime and isolated virtual environment
- `openssh-client` (optional) — required for remote SSH sync targets and silent SSH handshakes

Python libraries (`textual`, `rich`, `tomli-w`) are installed automatically into the package's private virtualenv.

## Uninstall

```sh
./install.sh --uninstall -y
```

Or run `~/.local/share/rsynctui/uninstall.sh` directly.

## Tests

```sh
./check.sh
python3 -m pytest -q tests
```

## Tabs Overview

1. **Profiles (`[1. Profiles]`)**: Saved sync jobs on the left, full profile summary on the right (source, destination, flags, exclusions, connection target), and two primary action buttons at the bottom: **Plan & Diff** and **Run Direct**.
2. **Plan & Diff (`[2. Plan & Diff]`)**: Runs `rsync --dry-run --itemize-changes` in the background and categorizes changes into color-coded additions (green), modifications (yellow), and deletions (red), with an **Approve & Sync** button.
3. **Monitor (`[3. Monitor]`)**: Live dashboard showing active profile, transfer speed, ETA, overall progress bar, live scrollable transfer log, and a clean **Abort** button that terminates the process group without leaving hanging tasks.
4. **History (`[4. History]`)**: Audit trail reading directly from `~/.config/ahrymx.rsynctui/history.jsonl` for instant startup without any database daemon.
5. **Connections (`[5. Connections]`)**: Sanity checker for SSH aliases and NAS mounts with a 2-second non-intrusive **Refresh Status** check.
