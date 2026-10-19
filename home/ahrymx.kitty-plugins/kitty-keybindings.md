# 🐱 Kitty Keybindings Cheatsheet

> Auto-generated reference for Kitty terminal keybindings.

- **Total Keybindings:** 66
- **Custom / Overridden:** 14
- **Default:** 52
- **Active Conflicts:** 0

## Clipboard & Selection

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`shift`+`c` | `copy_to_clipboard` | ⚙ Default | Copy selection to clipboard |
| `ctrl`+`shift`+`o` | `pass_selection_to_program` | ⚙ Default | Pass selection to program |
| `ctrl`+`shift`+`s` | `paste_from_selection` | ⚙ Default | Paste from primary selection |
| `ctrl`+`shift`+`v` | `paste_from_clipboard` | ⚙ Default | Paste from clipboard |


## Font & Appearance

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`shift`+`backspace` | `change_font_size all 0` | ⚙ Default | Reset font size to default |
| `ctrl`+`shift`+`equal` | `change_font_size all +2.0` | ⚙ Default | Increase font size |
| `ctrl`+`shift`+`minus` | `change_font_size all -2.0` | ⚙ Default | Decrease font size |
| `ctrl`+`shift`+`plus` | `change_font_size all +2.0` | ⚙ Default | Increase font size |


## Hints & Kittens

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`shift`+`e` | `open_url_with_hints` | ⚙ Default | Open URL with hints |
| `ctrl`+`shift`+`k` | `kitten /workspace/kitty-plugins/keybindings.py` | ⚡ Custom | Open Kitty Keybindings Manager |
| `ctrl`+`shift`+`p` then `f` | `kitten hints --type path --program -` | ⚙ Default | Insert path hint |
| `ctrl`+`shift`+`p` then `h` | `kitten hints --type hash --program -` | ⚙ Default | Insert hash hint |
| `ctrl`+`shift`+`p` then `l` | `kitten hints --type line --program -` | ⚙ Default | Insert line hint |
| `ctrl`+`shift`+`p` then `n` | `kitten hints --type linenum` | ⚙ Default | Open file at line number |
| `ctrl`+`shift`+`p` then `w` | `kitten hints --type word --program -` | ⚙ Default | Insert word hint |
| `ctrl`+`shift`+`u` | `kitten unicode_input` | ⚙ Default | Open Unicode input helper |


## Layout Management

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`shift`+`l` | `next_layout` | ⚡ Custom | Switch to the next window layout |
| `ctrl`+`shift`+`z` | `toggle_layout stack` | ⚡ Custom | Toggle between a specific layout (like stack) and previous layout |


## Scrolling & History

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`shift`+`down` | `scroll_line_down` | ⚙ Default | Scroll down 1 line |
| `ctrl`+`shift`+`end` | `scroll_end` | ⚙ Default | Scroll to bottom of buffer |
| `ctrl`+`shift`+`h` | `show_scrollback` | ⚙ Default | Open scrollback in pager |
| `ctrl`+`shift`+`home` | `scroll_home` | ⚙ Default | Scroll to top of buffer |
| `ctrl`+`shift`+`j` | `scroll_line_down` | ⚙ Default | Scroll down 1 line |
| `ctrl`+`shift`+`page_down` | `scroll_page_down` | ⚙ Default | Scroll down 1 page |
| `ctrl`+`shift`+`page_up` | `scroll_page_up` | ⚙ Default | Scroll up 1 page |
| `ctrl`+`shift`+`up` | `scroll_line_up` | ⚙ Default | Scroll up 1 line |
| `ctrl`+`shift`+`x` | `scroll_to_prompt 1` | ⚙ Default | Scroll to next prompt |


## Shell & Utilities

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `alt`+`cmd`+`s` | `toggle_macos_secure_keyboard_entry` | ⚙ Default | Toggle secure keyboard entry (macOS) |
| `ctrl`+`shift`+`delete` | `clear_terminal reset active` | ⚙ Default | Reset terminal |
| `ctrl`+`shift`+`escape` | `kitty_shell window` | ⚙ Default | Open interactive Kitty shell |
| `ctrl`+`shift`+`f5` | `load_config_file` | ⚙ Default | Reload kitty configuration |
| `ctrl`+`shift`+`f6` | `debug_config` | ⚙ Default | Show kitty configuration debug info |


## Tab Management

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `ctrl`+`alt`+`shift`+`t` | `set_tab_title` | ⚙ Default | Set title of active tab |
| `ctrl`+`shift`+`,` | `move_tab_backward` | ⚙ Default | Move tab backward in bar |
| `ctrl`+`shift`+`.` | `move_tab_forward` | ⚙ Default | Move tab forward in bar |
| `ctrl`+`shift`+`left` | `previous_tab` | ⚡ Custom | Switch to the previous tab |
| `ctrl`+`shift`+`q` | `close_tab` | ⚡ Custom | Close the active tab |
| `ctrl`+`shift`+`right` | `next_tab` | ⚡ Custom | Switch to the next tab |
| `ctrl`+`shift`+`t` | `new_tab_with_cwd` | ⚡ Custom | Create a new tab in the current working directory |


## Window Management

| Key Combination | Action | Type | Description |
|:---|:---|:---:|:---|
| `alt`+`h` | `neighboring_window left` | ⚡ Custom | Focus neighboring window in the given direction (left/right/up/down) |
| `alt`+`j` | `neighboring_window down` | ⚡ Custom | Focus neighboring window in the given direction (left/right/up/down) |
| `alt`+`k` | `neighboring_window up` | ⚡ Custom | Focus neighboring window in the given direction (left/right/up/down) |
| `alt`+`l` | `neighboring_window right` | ⚡ Custom | Focus neighboring window in the given direction (left/right/up/down) |
| `ctrl`+`alt`+`enter` | `launch --location=vsplit --cwd=current` | ⚡ Custom | Launch a program in a new window, tab, or overlay |
| `ctrl`+`alt`+`shift`+`enter` | `launch --location=hsplit --cwd=current` | ⚡ Custom | Launch a program in a new window, tab, or overlay |
| `ctrl`+`shift`+`0` | `tenth_window` | ⚙ Default | Focus 10th window |
| `ctrl`+`shift`+`1` | `first_window` | ⚙ Default | Focus 1st window |
| `ctrl`+`shift`+`2` | `second_window` | ⚙ Default | Focus 2nd window |
| `ctrl`+`shift`+`3` | `third_window` | ⚙ Default | Focus 3rd window |
| `ctrl`+`shift`+`4` | `fourth_window` | ⚙ Default | Focus 4th window |
| `ctrl`+`shift`+`5` | `fifth_window` | ⚙ Default | Focus 5th window |
| `ctrl`+`shift`+`6` | `sixth_window` | ⚙ Default | Focus 6th window |
| `ctrl`+`shift`+`7` | `seventh_window` | ⚙ Default | Focus 7th window |
| `ctrl`+`shift`+`8` | `eighth_window` | ⚙ Default | Focus 8th window |
| `ctrl`+`shift`+`9` | `ninth_window` | ⚙ Default | Focus 9th window |
| `ctrl`+`shift`+`[` | `previous_window` | ⚙ Default | Focus previous window |
| `ctrl`+`shift`+`]` | `next_window` | ⚙ Default | Focus next window |
| `ctrl`+`shift`+``` | `move_window_to_top` | ⚙ Default | Move window to top/main position |
| `ctrl`+`shift`+`b` | `move_window_backward` | ⚙ Default | Move window backward |
| `ctrl`+`shift`+`enter` | `launch --cwd=current` | ⚡ Custom | Launch a program in a new window, tab, or overlay |
| `ctrl`+`shift`+`f` | `move_window_forward` | ⚙ Default | Move window forward |
| `ctrl`+`shift`+`f7` | `focus_visible_window` | ⚙ Default | Focus visible window visually |
| `ctrl`+`shift`+`f8` | `swap_with_window` | ⚙ Default | Swap with visible window |
| `ctrl`+`shift`+`n` | `new_os_window` | ⚙ Default | Open new OS window |
| `ctrl`+`shift`+`r` | `start_resizing_window` | ⚙ Default | Start resizing window |
| `ctrl`+`shift`+`w` | `close_window` | ⚙ Default | Close active window |

