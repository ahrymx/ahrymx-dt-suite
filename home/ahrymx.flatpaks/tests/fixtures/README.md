# Fixtures

Written from documented shape, **not captured**. There is no flatpak on the
development box, and none in CI's Debian container, so none of these came from
a real run. Each is shaped after a source, so a difference from real output is
a bug in the fixture, not a new format:

| File | Shape taken from |
| --- | --- |
| `list.tsv` | `flatpak list --app --columns=application,name,version,branch,arch,origin,installation,ref`: tab-separated, one app per line, no header when not a terminal (flatpak's `flatpak-table-printer.c`). `com.example.Notes` has an empty version column on purpose. |
| `metadata-*` | `flatpak info --show-metadata <id>`: the GLib keyfile flatpak deploys as `metadata` (`flatpak-metadata(5)`). |
| `updates-user.tsv`, `updates-system.tsv` | `flatpak remote-ls --user/--system --updates --columns=application,name,version,branch,arch,origin,ref,download-size`. |
| `remote-info-*.txt` | `flatpak remote-info <remote> <ref>`: `Key: value` lines, the field names from `flatpak-builtins-remote-info.c`, including `End-of-life` and `End-of-life-rebase`. |
| `remote-metadata-*` | `flatpak remote-info --show-metadata <remote> <ref>`: the same keyfile as `metadata-*`. `remote-metadata-firefox` adds `home` and drops `pcsc` against `metadata-firefox`, so the upgrade diff has one of each. |
| `permission-show-firefox.tsv` | `flatpak permission-show <id>` piped: Table, Object, App, Permissions (comma-joined), Data, tab-separated with no header (`flatpak-builtins-permission-show.c`). Location's `EXACT,<timestamp>` shape is `location.c`'s. The camera's `maybe` is a word no portal stores, on purpose, and the Notes row is for another app and must be skipped. |
| `appstream.xml` | A remote's AppStream catalogue (`appstream/<remote>/<arch>/active/appstream.xml(.gz)`), AppStream's `<components>` / `<release>` schema. GIMP's id carries the old `.desktop` suffix on purpose. |

## Capturing real ones

On a machine with flatpak and Flathub, these replace the hand-written files
one for one. Read each diff before committing it: a real app's permissions
will differ from the ones the tests assert, and the tests then need updating
too.

```sh
flatpak list --app --columns=application,name,version,branch,arch,origin,installation,ref > list.tsv
flatpak info --user --show-metadata org.mozilla.firefox > metadata-firefox
flatpak remote-ls --user --updates --columns=application,name,version,branch,arch,origin,ref,download-size > updates-user.tsv
flatpak remote-ls --system --updates --columns=application,name,version,branch,arch,origin,ref,download-size > updates-system.tsv
flatpak remote-info --user flathub app/org.mozilla.firefox/x86_64/stable > remote-info-firefox.txt
flatpak remote-info --user --show-metadata flathub app/org.mozilla.firefox/x86_64/stable > remote-metadata-firefox
flatpak permission-show org.mozilla.firefox | cat > permission-show-firefox.tsv
```
