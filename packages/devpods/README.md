# devpods

A lightweight CLI launcher using `fzf` for managing and running rootless Podman development environments.

---

## Overview

`devpods` provides a unified, zero-configuration interface to launch, manage, and re-attach to containerized workspaces. It eliminates repetitive boilerplate scripts and standardizes on the directory convention:

```text
$DEVPODS_ROOT/
├── <dev-env>/
│   ├── Containerfile  (or Dockerfile)
│   └── workspaces/
│       ├── <project-a>/
│       └── <project-b>/
```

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

---

## Installation

### Prerequisites
- [Podman](https://podman.io/docs/installation) (`podman`)
- [fzf](https://github.com/junegunn/fzf#installation) (`fzf`)

### Quick Install (Recommended)
Run the bundled install script. It automatically copies `devpods` to `~/.local/bin` and configures your shell (`~/.bashrc`, `~/.zshrc`, or `~/.profile`) so `devpods` is immediately available in your `$PATH`:

```bash
./install.sh
```

#### Installer Options
- **Symlink mode (Development)**: Links to the repository source so edits and git pulls take effect immediately without reinstalling:
  ```bash
  ./install.sh --symlink
  ```
- **Custom install directory**:
  ```bash
  ./install.sh --bin-dir /usr/local/bin
  ```
- **Uninstall**:
  ```bash
  ./install.sh --uninstall
  ```

### Makefile Install
Alternatively, you can use `make`:
```bash
make install
```
Or system-wide:
```bash
sudo make install PREFIX=/usr/local
```

---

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

---

## Configuration

| Variable | Description | Default |
| :--- | :--- | :--- |
| `DEVPODS_ROOT` | Base directory containing environment folders | `~/Projects/containers` |

Example configuration in `~/.bashrc` or `~/.zshrc`:
```bash
export DEVPODS_ROOT="$HOME/Projects/containers"
```

---

## Development & Testing

Run the automated test suite:
```bash
make test
```

Run ShellCheck:
```bash
make lint
```

---

## License
MIT
