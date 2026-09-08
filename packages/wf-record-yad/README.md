# wf-record-yad 🚀

A fast, interactive, and portable **native GTK GUI wrapper** for [`wf-recorder`](https://github.com/ammen99/wf-recorder) (Wayland screen recorder) powered by **`yad`** (supports YAD 14.100 and up).

---

## 🎯 Action Launcher + Stateful Settings Form

**`wf-record-yad`** launches directly into a sleek, space-efficient GTK dashboard (~450×140px) with **4x1 primary recording actions** and a dedicated row below for Settings and Close:

```text
╔════════════════════════════════════════════════════════════════════════════════════╗
║                   wf-record-yad  Wayland Recorder                                  ║
║   1080p FHD  •  60 FPS  •  MP4  •  🔊 Desktop  •  📁 ~/Videos/Recordings          ║
╠════════════════════════════════════════════════════════════════════════════════════╣
║     [ Full Screen ]    [ Window ]    [ Region ]    [ GIF ]                         ║
║                                                                                    ║
║                     [ Settings ]      [ Close ]                                    ║
╚════════════════════════════════════════════════════════════════════════════════════╝
```

### 🎬 The 4 Primary Actions
1. **`🖥️ Full Screen`**: Instant full display capture using active video settings (Resolution preset, Audio, FPS, Codec).
2. **`🪟 Window`**: Interactive active window selection using `slurp` (snaps directly to Hyprland/Sway windows via compositor IPC) with active video settings.
3. **`✂️ Selected Region`**: Interactive area selection using `slurp` and active video settings.
4. **`🎞️ Animated GIF`**: Dedicated animated GIF mode with its own parameters (`-c gif -m gif`, 15 FPS, region selection, muted audio, `.gif` extension).

### ⚙️ Stateful Settings Dialog
Clicking **`⚙️ Settings...`** opens a comprehensive GTK form to customize and persist settings:
- **Resolution Preset**: `Native`, `4K UHD`, `1440p QHD`, `1080p FHD`, `720p HD`, `480p SD`, or `Custom FFmpeg filter`.
- **Audio Source**: `🔊 Desktop / System Audio`, `🎙️ Microphone`, `🔇 Muted`, or custom device identifier.
- **Framerate**: `60 FPS`, `30 FPS`, `120 FPS`, `15 FPS`, or custom.
- **Dedicated GIF Framerate**: `15 FPS`, `12 FPS`, `20 FPS`, `30 FPS`.
- **Video Format**: `MP4 (H.264 / AAC)`, `MKV`, `WebM (VP9 / Opus)`, `Hardware-Accelerated VAAPI (MP4)`.
- **Save Location**: Native GTK directory selector (`./recordings`, `~/Videos/Recordings`, etc.).
- **Filename Mode**: `Auto (Timestamp)` (instant start) or `Prompt Every Time` (via GTK entry dialog).
- **Desktop Notifications**: Enable/disable `notify-send` alerts.
- **Clipboard Integration**: Enable/disable automatic path copying with `wl-copy`.

---

## 💼 100% Portable App

Everything is self-contained in the script's directory:
- **Persistent State**: `$APP_DIR/.wf-record-yad.state`
- **Default Recordings Folder**: `$APP_DIR/recordings/`
- Zero config pollution: Place this folder anywhere (USB stick, git repo, `~/.local/bin/`) and it retains its settings and outputs locally.

---

## 📦 Dependencies

| Package | Purpose | Required |
| :--- | :--- | :--- |
| `wf-recorder` | Wayland screen recording engine | **Yes** |
| `yad` (>= 14.1 / 14.100+) | Modern GTK dialog interface | **Yes** |
| `slurp` | Region & window selection | For window / region / GIF modes |
| `jq` | Window geometry JSON query (`hyprctl` / `swaymsg`) | For window snapping mode |
| `pipewire-pulse` / `pulseaudio` | Audio capture (`pactl` / `wpctl`) | For audio capture |
| `libnotify` (`notify-send`) | Desktop notifications | Optional |
| `wl-clipboard` (`wl-copy`) | Copy saved path to clipboard | Optional |

---

## 🚀 Installation & Quick Start

```bash
# Install to ~/.local/bin and install .desktop entry (default: symlink)
./install.sh

# Or copy instead of symlink
./install.sh --copy

# Launch interactive GTK launcher
wf-record-yad
```

### CLI / Keybinding Shortcuts

```bash
# Instant full screen video
./wf-record-yad --full

# Instant window selection video
./wf-record-yad -w
./wf-record-yad --window

# Instant region video
./wf-record-yad --region

# Instant animated GIF
./wf-record-yad --gif

# Check status or stop recording
./wf-record-yad --status
./wf-record-yad --stop
./wf-record-yad --toggle

# Non-interactive overrides
./wf-record-yad --full --res 1080p -a desktop -r 60 -o my_recording.mp4
```

---

## 🪟 Built-in Floating Mode for Tiling Window Managers

`wf-record-yad` is built specifically for Wayland tiling window managers (Hyprland, Sway, River, i3) with built-in parameters to ensure dialogs **float centered automatically**:

- **`--window-type=dialog`**: Communicates standard EWMH dialog window type to window managers, which automatically triggers floating behavior in Sway, i3, and Hyprland.
- **`--fixed`**: Locks window geometry, preventing tiling layouts from auto-expanding or snapping the dialog.
- **`--center`**: Centers the dialog squarely on the screen.
- **`--borders=15`**: Adds clean padding inside the dialog.

### Floating CLI Controls

```bash
# Explicitly launch with float mode (default)
./wf-record-yad --float

# Launch with dialog always kept on top
./wf-record-yad --on-top

# Launch in tile mode (disables floating dialog hints)
./wf-record-yad --no-float
```

### Window Manager Rules (Optional)

While `--window-type=dialog` floats automatically in most modern window managers, you can add explicit window rules matching the window title:

#### Hyprland (`~/.config/hypr/hyprland.conf`)
```ini
windowrulev2 = float, title:^(wf-record-yad.*)$
windowrulev2 = center, title:^(wf-record-yad.*)$
```

#### Sway (`~/.config/sway/config`)
```ini
for_window [title="^wf-record-yad.*"] floating enable, move position center
```

#### i3 (`~/.config/i3/config`)
```ini
for_window [title="^wf-record-yad.*"] floating enable
```

---

## ⌨️ Window Manager Keybindings

Because `wf-record-yad` is a native GTK GUI, **no terminal emulator is required**!

### Hyprland (`~/.config/hypr/hyprland.conf`)
```ini
# Open interactive GUI launcher (floats centered)
bind = $mainMod SHIFT, R, exec, /path/to/wf-record-yad

# Full screen video recording
bind = $mainMod, Print, exec, /path/to/wf-record-yad --full

# Window video recording (snaps to active window)
bind = $mainMod CTRL, Print, exec, /path/to/wf-record-yad --window

# Region video recording
bind = $mainMod SHIFT, Print, exec, /path/to/wf-record-yad --region

# Region GIF recording
bind = $mainMod ALT, Print, exec, /path/to/wf-record-yad --gif

# Stop active recording
bind = $mainMod ALT, R, exec, /path/to/wf-record-yad --stop
```

### Sway (`~/.config/sway/config`)
```ini
bindsym $mod+Shift+r exec /path/to/wf-record-yad
bindsym $mod+Ctrl+r exec /path/to/wf-record-yad --stop
bindsym $mod+Print exec /path/to/wf-record-yad --full
bindsym $mod+Ctrl+Print exec /path/to/wf-record-yad --window
bindsym $mod+Shift+Print exec /path/to/wf-record-yad --region
bindsym $mod+Alt+Print exec /path/to/wf-record-yad --gif
```

---

## 📊 Waybar Integration

`wf-record-yad` includes native support for Waybar custom modules via the `--waybar` flag.

### JSON Output
When run with `wf-record-yad --waybar`, it outputs real-time status formatted for Waybar:
- **Idle State**: Displays ``, tooltip with quick action guide, class `"idle"`.
- **Recording State**: Displays `● REC`, tooltip with active output file name and PID, class `"recording"`.

### Waybar Configuration (`config.jsonc`)
Add `"custom/wf-record"` to your `modules-right` or preferred section:

```jsonc
"custom/wf-record": {
    "format": "{}",
    "return-type": "json",
    "interval": 2,
    "exec": "wf-record-yad --waybar",
    "on-click": "wf-record-yad",
    "on-click-right": "wf-record-yad --stop",
    "on-click-middle": "wf-record-yad --window",
    "tooltip": true
}
```

### Waybar Styling (`style.css`)
```css
#custom-wf-record {
    background-color: #1a1b26;
    color: #7aa2f7;
    padding: 0 10px;
    margin: 3px 0;
    border-radius: 9999px;
    border: 1px solid rgba(255, 255, 255, 0.08);
}

#custom-wf-record.recording {
    background-color: #f7768e;
    color: #1a1b26;
    animation: blink-rec 1s infinite alternate;
}

@keyframes blink-rec {
    to {
        background-color: #db4b4b;
        color: #ffffff;
    }
}
```

### SettUings TUI Integration
You can toggle the screen recorder module directly inside the **SettUings** TUI (`settuings`):
- Navigate to the **Waybar** tab.
- Look under the **"Taskbar Modules & Shortcut Links"** card.
- Toggle **Screen Recorder (wf-record-yad)** on or off. Changes are automatically saved to your Waybar `config.jsonc`.

---

## 🧪 Tests

Run the comprehensive test suite:

```bash
./tests/test_wf_record.sh
```
