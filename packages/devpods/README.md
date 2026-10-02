# devpods

## What it is

A lightweight CLI launcher using `fzf` for managing and running rootless Podman development environments.

`devpods` provides a unified, zero-configuration interface to launch, manage, and re-attach to containerized workspaces. It eliminates repetitive boilerplate scripts and standardizes on the directory convention:

```text
$DEVPODS_ROOT/
├── <dev-env>/
│   ├── Containerfile  (or Dockerfile)
│   └── workspaces/
│       ├── <project-a>/
│       └── <project-b>/
```

## Install

From this package directory:

```bash
./install.sh
```

Copies `devpods` into `~/.local/bin` and, if that directory is not already on your `$PATH`,
adds it through a marker-delimited block in your shell rc (`~/.bashrc`, `~/.zshrc` or
`~/.profile`) — only inside the markers, so uninstall removes exactly its own lines.

`make install` runs the same installer with `--no-path` (distro packaging has no shell rc
to edit), and honours `DESTDIR` and `PREFIX`, so `sudo make install PREFIX=/usr/local`
installs system-wide. The Makefile is a thin wrapper, not a second install path — and
`./check.sh` asserts every flag it passes is one `install.sh` accepts.

`install.sh` needs `lib/common.sh` from the repo root, so run it where it sits; it does not
work as a single file copied out of the checkout.

## Flags

```
-s, --symlink        Symlink to the repository script instead of copying
-b, --bin-dir DIR    Custom installation directory (default: ~/.local/bin)
-n, --dry-run        Print what would happen, change nothing
    --no-path        Do not touch the shell rc (for distro packaging)
-u, --uninstall      Remove devpods and the PATH line it added
    --status         Report whether each destination is installed
    --payload        List what this package would place
-h, --help           Show this help message
```

`--symlink` is the one to use while developing: it links to the script in the checkout, so
edits and `git pull` take effect without reinstalling.

## What it places

```
~/.local/bin/devpods          the launcher
~/.bashrc                     one marked block, only if ~/.local/bin is not on $PATH
```

`./install.sh --payload` prints the list for the paths you are actually using (including
which rc file it picked). It is the same declaration install, uninstall and `--status` all
read, so it cannot drift from what the script does.

## Dependencies

- [Podman](https://podman.io/docs/installation) (`podman`)
- [fzf](https://github.com/junegunn/fzf#installation) (`fzf`)

```bash
sudo apt install podman fzf
```

## Uninstall

```bash
./install.sh --uninstall
```

Removes the launcher and the block it added to your shell rc. A copy whose bytes we still
recognise is removed; one you edited is reported as kept.

## Tests

```bash
./check.sh                   # verify this package's files agree with each other
bash tests/test_devpods.sh   # the test suite, also: make test
make lint                    # ShellCheck
```

`./check.sh` is the one that catches drift between files: a variable the example config sets
that the script never reads, or a flag the Makefile passes that `install.sh` would refuse.

---

## Features

- **Interactive Selection**: Uses `fzf` for fast fuzzy searching across available development environments and projects.
- **Direct CLI Bypass**: Non-interactive execution via `devpods [dev-env] [project]`.
- **Automated Image Lifecycle**:
  - Automatically builds missing images tagged as `devpod-<dev-env>:latest`.
  - Supports `--rebuild` (`-r`) to force image rebuilds.
  - Normalizes repository tags to strictly lowercase, sanitized formats.
- **Session Re-attachment**:
  - Automatically detects if `devpod-<dev-env>-<project>` is already running and re-attaches via `podman exec -it` (preferring `/bin/bash`, falling back to `/bin/sh`).
- **Rootless & Secure**:
  - Configured with `--userns=keep-id` for rootless user UID mapping.
  - Uses `:Z` volume relabeling for SELinux compatibility.
  - Mounts targets to `/workspace` inside the container.
- **Workspace Auto-creation**:
  - Allows creating new workspace directories on the fly from the interactive menu or via CLI arguments.
- **Passthrough Commands**:
  - Pass commands to run directly in the container: `devpods <dev-env> <project> -- <command> [args...]`.

## Usage

### 1. Interactive Mode
Simply run `devpods`:
```bash
devpods
```
1. Select a development environment from the list of folders containing a `Containerfile`.
2. Select an existing workspace or choose `[+ Create new workspace]`.

### 2. Direct Invocation
Skip `fzf` prompts by supplying the environment and project names:
```bash
devpods tui-dev my-project
```

### 3. Force Image Rebuild
Rebuild the container image before starting:
```bash
devpods tui-dev my-project --rebuild
# or
devpods -r
```

### 4. Run Specific Commands
Run one-off commands inside the container:
```bash
devpods tui-dev my-project -- make test
devpods tui-dev my-project -- htop
```

### 5. List Environments & Workspaces
View a tree summary of all environments and active projects:
```bash
devpods --list
```

### 6. Dry Run Mode
Inspect the exact `podman` build and run commands without executing them:
```bash
devpods tui-dev my-project --dry-run
```

## Configuration

| Variable | Description | Default |
| :--- | :--- | :--- |
| `DEVPODS_ROOT` | Base directory containing environment folders | `~/Projects/containers` |

Example configuration in `~/.bashrc` or `~/.zshrc`:
```bash
export DEVPODS_ROOT="$HOME/Projects/containers"
```

Each environment may also carry a `devpods.conf` next to its `Containerfile`, sourced at
launch. `devpods.conf.example` in this package is the annotated template: the container
username, whether host credentials are auto-mounted, and any `EXTRA_MOUNTS`. `./check.sh`
asserts the example only sets variables `devpods` actually reads.

## License

MIT
