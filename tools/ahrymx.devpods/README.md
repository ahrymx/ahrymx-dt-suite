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

Copies `payload/` to `~/Programs/devpods` and stops there. Nothing is added to
`$PATH` and no launcher is written: run it as `~/Programs/devpods/devpods` when
you want it.

That is the whole of the `tools/` contract, and it is why this installer is
four lines long — `lib/install-tool.sh` is the one implementation, shared by
every package in the scope. `payload/` is the part that gets copied; everything
beside it (this README, `check.sh`, `package.meta`, `tests/`) is repo plumbing
and stays here.

It used to install onto `$PATH`, via a marker-delimited block in your shell rc.
That went when devpods moved to `tools/`: a scope whose rule is "copied, and you
invoke it by hand" cannot also be editing `~/.bashrc`. `git log` has the old
installer, its PATH-claim predicate, and the eight tests that held it.

`install.sh` needs `lib/install-tool.sh` from the repo root, so run it where it
sits; it does not work as a single file copied out of the checkout.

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

`--link` is the one to use while developing: `~/Programs/devpods` becomes a
symlink to `payload/` in the checkout, so edits and `git pull` take effect
without reinstalling.

## What it places

| Destination | What it is |
| --- | --- |
| `~/Programs/devpods/` | a copy of `payload/` — the `devpods` script and `devpods.conf.example` |

One row, declared once in `lib/install-tool.sh`, from which install,
`--uninstall`, `--status` and `--payload` are all derived. Anything already at
that path is moved to `devpods.bak.<timestamp>` first, and a destination whose
content already matches is left alone rather than backed up again.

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

Removes `~/Programs/devpods` if it is the directory the installer put there,
and reports anything it finds that it did not create rather than deleting it.
Nothing outside that one directory is touched — there is no `$PATH` line and no
launcher to take back.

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
