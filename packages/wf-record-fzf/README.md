# wf-record-fzf 🚀

A fast, interactive, and portable **fzf CLI wrapper** for [`wf-recorder`](https://github.com/ammen99/wf-recorder) (Wayland screen recorder).

---

## 🎯 Three Main Actions + Stateful Settings

**`wf-record-fzf`** puts the **3 primary recording actions** at your fingertips right when you launch it:

```text
Portable Wayland Screen Recorder
State: [Res: 1080p FHD] [Audio: 🔊 Desktop] [FPS: 60] [Format: MP4]
Dir:   ./recordings
Shortcuts: [Ctrl+A] Audio | [Ctrl+R] Res | [Ctrl+F] FPS | [ESC] Exit

▶ 🖥️   Record Full Screen
▶ ✂️   Record Selected Region (slurp)
▶ 🎞️   Record Animated GIF (slurp / 15 FPS)
─────────────────────────────────────────────────────────────────
⚙️  Resolution:    1080p FHD
⚙️  Audio Source:  🔊 Desktop
⚙️  Framerate:     60 FPS
⚙️  Video Format:  MP4 (libx264)
⚙️  Save Location: ./recordings
⚙️  Filename Mode: Auto (Timestamp)
```

### 🎬 The 3 Primary Actions
1. **`▶ 🖥️ Record Full Screen`**: Instant full display capture using active video settings (Resolution preset, Audio, FPS, Codec).
2. **`▶ ✂️ Record Selected Region`**: Interactive area / active window selection using `slurp` and active video settings.
3. **`▶ 🎞️ Record Animated GIF`**: Dedicated animated GIF mode with its own parameters (`-c gif -m gif`, 15 FPS, region selection, muted audio, `.gif` extension).

---

## 💼 100% Portable App

Everything is self-contained in the script's directory:
- **Persistent State**: `$APP_DIR/.wf-record-fzf.state`
- **Default Recordings Folder**: `$APP_DIR/recordings/`
- Zero config pollution: Place this folder anywhere (USB stick, git repo, `~/.local/bin/`) and it retains its settings and outputs locally.

---

## ⚙️ Stateful Settings

Any setting you change in the settings sub-menus is automatically saved:
- **Resolution**: `Native`, `4K UHD`, `1440p QHD`, `1080p FHD`, `720p HD`, `480p SD`, or `Custom FFmpeg filter`.
- **Audio**: `🔇 Muted`, `🔊 Desktop / System Audio`, `🎙️ Microphone`, or specific device picker.
- **Framerate**: `60 FPS`, `30 FPS`, `120 FPS`, `15 FPS`, or `Custom`.
- **Video Format**: `MP4 (H.264 / AAC)`, `MKV`, `WebM (VP9 / Opus)`, `Hardware-Accelerated VAAPI (MP4)`.
- **Save Location**: `./recordings`, `~/Videos/Recordings`, `$HOME`, or custom path.
- **Filename Mode**: `Auto (Timestamp)` (instant start) or `Prompt Every Time`.

### ⚡ Live Keyboard Shortcuts inside FZF
- <kbd>Ctrl</kbd> + <kbd>A</kbd> $\rightarrow$ Cycle audio modes (`Desktop` $\rightarrow$ `Mic` $\rightarrow$ `Muted`)
- <kbd>Ctrl</kbd> + <kbd>R</kbd> $\rightarrow$ Cycle resolution presets (`Native` $\rightarrow$ `1080p` $\rightarrow$ `720p` $\rightarrow$ `4K` $\rightarrow$ `1440p`)
- <kbd>Ctrl</kbd> + <kbd>F</kbd> $\rightarrow$ Cycle framerates (`60` $\rightarrow$ `30` $\rightarrow$ `120` $\rightarrow$ `15`)

---

## 📦 Dependencies

| Package | Purpose | Required |
| :--- | :--- | :--- |
| `wf-recorder` | Wayland screen recording tool | **Yes** |
| `fzf` | Interactive fuzzy terminal interface | **Yes** |
| `slurp` | Region & window selection | For region / GIF modes |
| `pipewire-pulse` / `pulseaudio` | Audio capture (`pactl` / `wpctl`) | For audio capture |
| `libnotify` (`notify-send`) | Desktop notifications | Optional |
| `wl-clipboard` (`wl-copy`) | Copy saved path to clipboard | Optional |

---

## 🚀 Installation & Quick Start

```bash
chmod +x wf-record-fzf

# Run interactive menu
./wf-record-fzf
```

### CLI / Keybinding Shortcuts

```bash
# Instant full screen video
./wf-record-fzf --full

# Instant region video
./wf-record-fzf --region

# Instant animated GIF
./wf-record-fzf --gif

# Check status or stop recording
./wf-record-fzf --status
./wf-record-fzf --stop
./wf-record-fzf --toggle
```

---

## ⌨️ Window Manager Keybindings

### Hyprland (`~/.config/hypr/hyprland.conf`)
```ini
# Open interactive menu
bind = $mainMod SHIFT, R, exec, kitty --class clip-term -e /path/to/wf-record-fzf

# Full screen video recording
bind = $mainMod, Print, exec, /path/to/wf-record-fzf --full

# Region video recording
bind = $mainMod SHIFT, Print, exec, /path/to/wf-record-fzf --region

# Region GIF recording
bind = $mainMod CTRL, Print, exec, /path/to/wf-record-fzf --gif

# Stop active recording
bind = $mainMod ALT, R, exec, /path/to/wf-record-fzf --stop
```

### Sway (`~/.config/sway/config`)
```ini
bindsym $mod+Shift+r exec foot --app-id=floating -e /path/to/wf-record-fzf
bindsym $mod+Ctrl+r exec /path/to/wf-record-fzf --stop
```

---

## 🧪 Tests

```bash
./tests/test_wf_record.sh
```
