# Debian 13 (Trixie) Minimal Setup: Base Packages & Configuration

A copy-pasteable reference guide for configuring a fresh **Debian 13 ("Trixie")** installation without a Desktop Environment (e.g. netinst with standard system utilities only).

This setup installs a complete, Wayland-native workstation foundation with:
- **Sway** (Wayland tiling compositor, status bar, audio, hardware control, session management)
- **nftables** (kernel packet filtering firewall)
- **Flatpak** (sandboxed application runtime with Flathub)
- **Fish** (interactive shell)
- **Kitty** (upstream GPU-accelerated terminal emulator)
- **Yazi** (upstream terminal file manager with full media previewers)
- **XDG** (user directories, desktop portals, MIME handlers, and D-Bus session bus)
- System dependencies for the dotfiles and tools in `linux_configs_n_scripts`

---

## Table of Contents

1. [Pre-flight: Debian 13 Repositories & Base Tools](#1-pre-flight-debian-13-repositories--base-tools)
2. [Sway & Wayland Desktop Stack](#2-sway--wayland-desktop-stack)
3. [nftables Firewall](#3-nftables-firewall)
4. [Flatpak & Flathub](#4-flatpak--flathub)
5. [Fish Shell](#5-fish-shell)
6. [Kitty Terminal Emulator (Upstream)](#6-kitty-terminal-emulator-upstream)
7. [Yazi File Manager (Upstream & Previewers)](#7-yazi-file-manager-upstream--previewers)
8. [XDG & Desktop Portals](#8-xdg--desktop-portals)
9. [Repository Companion Dependencies](#9-repository-companion-dependencies)
10. [All-in-One Copy-Paste Quickstart](#10-all-in-one-copy-paste-quickstart)

---

## 1. Pre-flight: Debian 13 Repositories & Base Tools

Debian 13 uses the deb822 source format in `/etc/apt/sources.list.d/debian.sources`. Ensure `contrib`, `non-free`, and `non-free-firmware` are enabled to support GPU drivers and Wi-Fi cards:

```bash
# Check current sources
cat /etc/apt/sources.list.d/debian.sources 2>/dev/null || cat /etc/apt/sources.list
```

If `non-free-firmware` is missing, add it to the `Components:` line in `/etc/apt/sources.list.d/debian.sources`, then refresh and upgrade:

```bash
sudo apt update && sudo apt upgrade -y
```

Install essential base utilities:

```bash
sudo apt install -y \
  build-essential \
  ca-certificates \
  curl \
  wget \
  git \
  sudo \
  gnupg \
  unzip
```

---

## 2. Sway & Wayland Desktop Stack

A minimal install does not contain display servers, seat managers, or audio daemons. This stack provides the full Wayland environment:

### APT Packages

```bash
sudo apt install -y \
  sway \
  swaybg \
  swayidle \
  swaylock \
  waybar \
  wofi \
  xwayland \
  pipewire \
  pipewire-pulse \
  wireplumber \
  pavucontrol \
  playerctl \
  brightnessctl \
  wl-clipboard \
  grim \
  slurp \
  wf-recorder \
  yad \
  polkit-kde-agent-1 \
  libgl1-mesa-dri \
  mesa-vulkan-drivers
```

### Purpose of Key Packages
- `sway`, `swaybg`, `swayidle`, `swaylock`: Core compositor, wallpaper renderer, idle daemon, and screen locker.
- `waybar`: Customizable Wayland status bar (configured by `ahrymx.waybar`).
- `wofi`: Application launcher and menu for Wayland.
- `xwayland`: X11 compatibility layer for applications that do not yet support Wayland natively.
- `pipewire`, `pipewire-pulse`, `wireplumber`: Modern low-latency audio/video server and session manager.
- `brightnessctl`, `playerctl`, `pavucontrol`: Display brightness control, media playback control, and audio mixer GUI.
- `grim`, `slurp`, `wf-recorder`, `yad`: Screenshot capture, screen region selector, and recording GUI (used by `ahrymx.wf-record-yad`).
- `polkit-kde-agent-1`: Graphical authentication agent required for GUI privilege escalation (e.g., partition management, network prompts).
- `mesa-vulkan-drivers`, `libgl1-mesa-dri`: Hardware OpenGL and Vulkan acceleration drivers.

### User Group Configuration
For non-root access to displays, inputs, and render nodes:

```bash
sudo usermod -aG video,input,render "$USER"
```

---

## 3. nftables Firewall

`nftables` is the modern default Linux packet classification framework replacing `iptables`.

### Installation & Service Enablement

```bash
sudo apt install -y nftables
sudo systemctl enable --now nftables
```

### Baseline Workstation Ruleset (`/etc/nftables.conf`)

A safe default workstation configuration allows all outbound connections, drops unsolicited inbound connections, and accepts established sessions:

```nftables
#!/usr/sbin/nft -f

flush ruleset

table inet filter {
    chain input {
        type filter hook input priority filter; policy drop;

        # Accept loopback traffic
        iif "lo" accept

        # Accept established and related connections
        ct state established,related accept

        # Drop invalid packets
        ct state invalid drop

        # Accept ICMP (ping)
        ip protocol icmp accept
        ip6 nexthdr ipv6-icmp accept
    }

    chain forward {
        type filter hook forward priority filter; policy drop;
    }

    chain output {
        type filter hook output priority filter; policy accept;
    }
}
```

Apply and verify:

```bash
sudo systemctl restart nftables
sudo nft list ruleset
```

*(Note: Custom rulesets can also be generated interactively with `tools/ahrymx.nftables-generator` in this repository).*

---

## 4. Flatpak & Flathub

Flatpak provides sandboxed desktop applications without polluting base Debian system libraries.

### Installation & Repository Setup

```bash
sudo apt install -y flatpak

# Add Flathub remote repository
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

---

## 5. Fish Shell

Fish is a user-friendly command-line shell with autosuggestions, syntax highlighting, and completion out of the box.

### Installation & Login Shell Setup

```bash
sudo apt install -y fish
```

To set Fish as your default interactive login shell:

```bash
chsh -s "$(which fish)"
```

Add `~/.local/bin` to Fish's universal PATH:

```fish
fish_add_path ~/.local/bin
```

---

## 6. Kitty Terminal Emulator (Upstream)

In this repository, `ahrymx.settuings`, `ahrymx.waybar`, and `ahrymx.devpods` explicitly look for `${HOME}/.local/kitty.app/bin/kitty`. Upstream installation ensures access to the latest Kitty graphics protocol features and Wayland fixes.

### Upstream Installer

```bash
# Run the official upstream installer into ~/.local/kitty.app
curl -L https://sw.kovidgoyal.net/kitty/installer.sh | sh /dev/stdin
```

### Symlinks, Terminfo, and Desktop Integration

```bash
# Create local bin and applications directories
mkdir -p ~/.local/bin ~/.local/share/applications

# Symlink kitty and kitten into PATH
ln -sf ~/.local/kitty.app/bin/kitty ~/.local/kitty.app/bin/kitten ~/.local/bin/

# Copy desktop integration files
cp ~/.local/kitty.app/share/applications/kitty.desktop ~/.local/share/applications/
cp ~/.local/kitty.app/share/applications/kitty-open.desktop ~/.local/share/applications/

# Update icon and binary paths in the desktop entries
sed -i "s|Icon=kitty|Icon=$(readlink -f ~)/.local/kitty.app/share/icons/hicolor/256x256/apps/kitty.png|g" ~/.local/share/applications/kitty*.desktop
sed -i "s|Exec=kitty|Exec=$(readlink -f ~)/.local/kitty.app/bin/kitty|g" ~/.local/share/applications/kitty*.desktop

# Install terminfo so terminal capabilities work system-wide and over SSH
sudo apt install -y kitty-terminfo || ln -sf ~/.local/kitty.app/share/terminfo ~/.terminfo

# Recommended fonts
sudo apt install -y fonts-jetbrains-mono fonts-font-awesome
```

---

## 7. Yazi File Manager (Upstream & Previewers)

Debian 13 does not package `yazi` in its official APT repositories. Install the official precompiled binary directly from GitHub releases (or via Cargo), and install the companion preview packages via APT.

### Upstream Binary Installation

```bash
mkdir -p ~/.local/bin

# Fetch latest release binary
YAZI_VER=$(curl -s https://api.github.com/repos/sxyazi/yazi/releases/latest | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/')
curl -Lo /tmp/yazi.zip "https://github.com/sxyazi/yazi/releases/download/${YAZI_VER}/yazi-x86_64-unknown-linux-musl.zip"

# Unpack and place binaries
unzip -q -o /tmp/yazi.zip -d /tmp/
cp /tmp/yazi-x86_64-unknown-linux-musl/yazi /tmp/yazi-x86_64-unknown-linux-musl/ya ~/.local/bin/
chmod +x ~/.local/bin/yazi ~/.local/bin/ya
rm -rf /tmp/yazi.zip /tmp/yazi-x86_64-unknown-linux-musl
```

*(Alternative via Rust: `cargo install --locked yazi-fm yazi-cli`)*

### APT Helper Tools for Yazi Previews & Navigation

Install the companion packages required for rich media, archive, PDF, and code previews:

```bash
sudo apt install -y \
  ripgrep \
  fd-find \
  fzf \
  zoxide \
  ffmpegthumbnailer \
  p7zip-full \
  poppler-utils \
  jq \
  imagemagick \
  chafa
```

On Debian, `fd-find` installs as `fdfind`. Symlink it to `fd` so Yazi and other tools find it on `$PATH`:

```bash
ln -sf "$(which fdfind)" ~/.local/bin/fd
```

---

## 8. XDG & Desktop Portals

XDG specifications standardize user directories, default application associations, and Wayland desktop integration (file choosers, screen sharing).

### APT Packages

```bash
sudo apt install -y \
  xdg-user-dirs \
  xdg-utils \
  xdg-desktop-portal \
  xdg-desktop-portal-wlr \
  xdg-desktop-portal-gtk \
  dbus-user-session \
  libglib2.0-bin
```

### Initialize Standard User Directories

Create `~/Desktop`, `~/Documents`, `~/Downloads`, `~/Music`, `~/Pictures`, `~/Videos`:

```bash
xdg-user-dirs-update
```

### Configure Portal Routing for Sway

Sway uses `xdg-desktop-portal-wlr` for screencasting and screenshots, and falls back to `xdg-desktop-portal-gtk` for file choosers and desktop settings. Create `~/.config/xdg-desktop-portal/portals.conf`:

```bash
mkdir -p ~/.config/xdg-desktop-portal
cat <<'EOF' > ~/.config/xdg-desktop-portal/portals.conf
[preferred]
default=gtk
org.freedesktop.impl.portal.ScreenCast=wlr
org.freedesktop.impl.portal.Screenshot=wlr
EOF
```

---

## 9. Repository Companion Dependencies

To run the rest of the packages in `linux_configs_n_scripts` (including `ahrymx.settuings`, `ahrymx.waybar`, `ahrymx.devpods`, and `ahrymx.usb-notify`), install the following companion system packages:

```bash
sudo apt install -y \
  python3 \
  python3-venv \
  python3-pip \
  podman \
  network-manager \
  bluez \
  udisks2 \
  smartmontools \
  lm-sensors \
  pciutils \
  libnotify-bin
```

---

## 10. All-in-One Copy-Paste Quickstart

Run this entire script block on a clean minimal Debian 13 installation to install and configure everything in one pass:

```bash
#!/usr/bin/env bash
set -e

echo "=== 1. Updating APT and installing base packages ==="
sudo apt update && sudo apt upgrade -y

sudo apt install -y \
  build-essential ca-certificates curl wget git sudo gnupg unzip \
  sway swaybg swayidle swaylock waybar wofi xwayland \
  pipewire pipewire-pulse wireplumber pavucontrol playerctl brightnessctl \
  wl-clipboard grim slurp wf-recorder yad polkit-kde-agent-1 \
  libgl1-mesa-dri mesa-vulkan-drivers \
  nftables \
  flatpak \
  fish \
  kitty-terminfo fonts-jetbrains-mono fonts-font-awesome \
  ripgrep fd-find fzf zoxide ffmpegthumbnailer p7zip-full poppler-utils jq imagemagick chafa \
  xdg-user-dirs xdg-utils xdg-desktop-portal xdg-desktop-portal-wlr xdg-desktop-portal-gtk \
  dbus-user-session libglib2.0-bin \
  python3 python3-venv python3-pip podman network-manager bluez udisks2 smartmontools lm-sensors pciutils libnotify-bin

echo "=== 2. Setting up user groups and services ==="
sudo usermod -aG video,input,render "$USER"
sudo systemctl enable --now nftables

echo "=== 3. Configuring Flatpak Flathub ==="
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

echo "=== 4. Initializing XDG user directories and portal config ==="
xdg-user-dirs-update
mkdir -p ~/.config/xdg-desktop-portal
cat <<'EOF' > ~/.config/xdg-desktop-portal/portals.conf
[preferred]
default=gtk
org.freedesktop.impl.portal.ScreenCast=wlr
org.freedesktop.impl.portal.Screenshot=wlr
EOF

echo "=== 5. Installing Kitty (Upstream) ==="
mkdir -p ~/.local/bin ~/.local/share/applications
curl -L https://sw.kovidgoyal.net/kitty/installer.sh | sh /dev/stdin
ln -sf ~/.local/kitty.app/bin/kitty ~/.local/kitty.app/bin/kitten ~/.local/bin/
cp ~/.local/kitty.app/share/applications/kitty.desktop ~/.local/share/applications/
cp ~/.local/kitty.app/share/applications/kitty-open.desktop ~/.local/share/applications/
sed -i "s|Icon=kitty|Icon=$(readlink -f ~)/.local/kitty.app/share/icons/hicolor/256x256/apps/kitty.png|g" ~/.local/share/applications/kitty*.desktop
sed -i "s|Exec=kitty|Exec=$(readlink -f ~)/.local/kitty.app/bin/kitty|g" ~/.local/share/applications/kitty*.desktop

echo "=== 6. Installing Yazi (Upstream) ==="
YAZI_VER=$(curl -s https://api.github.com/repos/sxyazi/yazi/releases/latest | grep '"tag_name":' | sed -E 's/.*"([^"]+)".*/\1/')
curl -Lo /tmp/yazi.zip "https://github.com/sxyazi/yazi/releases/download/${YAZI_VER}/yazi-x86_64-unknown-linux-musl.zip"
unzip -q -o /tmp/yazi.zip -d /tmp/
cp /tmp/yazi-x86_64-unknown-linux-musl/yazi /tmp/yazi-x86_64-unknown-linux-musl/ya ~/.local/bin/
chmod +x ~/.local/bin/yazi ~/.local/bin/ya
rm -rf /tmp/yazi.zip /tmp/yazi-x86_64-unknown-linux-musl
ln -sf "$(which fdfind)" ~/.local/bin/fd

echo "=== 7. Setting default shell to Fish ==="
chsh -s "$(which fish)"

echo "=== Setup complete! Log out and log back in (or reboot) to apply group memberships and shell changes ==="
```
