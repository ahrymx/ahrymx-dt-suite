# devpods

## What it is

A Textual TUI for the whole life of a rootless-Podman development
environment: the Containerfile that builds it, what gets mounted into it, the
images it is made of, and whether any of them have moved on.

**What is on screen today is three rows: Environments, Images and Updates.**

*Launch* is the environments under the root, their workspaces, the command that
would be run, a build that streams into a log, and the launch itself.
*Containerfile* owns a marker-delimited block inside the recipe and leaves
everything outside it alone -- it is re-rendered from `devpods.toml`, never
edited, and a file whose markers are not exactly one pair is refused by line
number rather than guessed at. *Mounts* is what the container can see of your
machine, including the one thing nothing else could tell you: a mount whose
source devpods will not expand is left out of every launch and says so, because
`podman run -v '$WORKTREE/x:/x'` does not fail -- it creates a host directory
called `$WORKTREE` and mounts that.

*Local* is every image podman holds, joined to `podman ps -a` **by image id**
so that it can say what is using each one -- a container keeps running on the
image it started from after the tag has moved, and matching on the reference
would credit the new image with the old one's container. Remove is refused for
an image a container is on, with the container named; a dangling image is shown
because it is where the disk went, and removed by id because it has no
reference. The page is the list and the row under the cursor: the selected
image's `podman image inspect` fields are a card that is always there rather
than a button that opens and closes. Setting an environment's base image is
*not* here -- `base` is a field in the Containerfile page's answers window,
which is where it was always written from, and a second route to it on the page
about podman's disk meant this page had an environment chooser and wrote
`devpods.toml`.
*Registry* searches the registries in `registries.conf` and streams a pull into
a log; an empty result says which of the three empty answers it is, and a pull
of a bare repository name says the `:latest` it is about to take rather than
pretending the search chose a tag. *Reclaim* is `podman system df` with a prune
per category, and one rule: the figure comes before the act -- every button
carries the bytes podman says it can reclaim, the confirmation repeats them,
and a category with nothing to reclaim shows the zero with the button disabled
rather than disappearing. Volumes have a figure and no button on purpose:
devpods never creates one, so a volume podman holds is somebody else's data.

*Updates* is one page for three questions, because the answer to each is the
input to the next. **Has the base moved?** A tag points at whatever the
registry last pushed to it, so the table compares the digest the registry
serves against the digest of the local copy and says `up to date`, `a newer
base exists` or `could not tell` -- and `could not tell` is a third answer
rather than a blank, because a base nobody has pulled and a registry nobody can
reach want different actions and say which. One round trip per *distinct* base,
not one per environment: a vault whose environments all sit on
`debian:trixie-slim` is the normal one, and asking per environment would make
the page slower the more conventional the vault is. **Rebuild on the newer
base** is `podman build --pull=newer` for the highlighted environment,
streaming into the same log pane the Launch and Registry pages use.
**Is anything still running on the old image?** A rebuild moves the tag, but a
container keeps the image *id* it started from, so those are listed with both
ids -- compared as ids and not as strings, since podman prints the same one
twelve characters long in `podman ps` and seventy-one with a `sha256:` on the
front in `image inspect`, and comparing them whole reports the entire vault as
stale. The only act offered is Stop: the run used `--rm`, so a stopped
container is gone and the next launch is on the new image, and a "recreate"
button would recreate nothing.

**Nothing in devpods upgrades anything inside a container.** No `apt upgrade`
in a running environment, no package list, no "update all". The recipe is the
only description of an environment, so a change belongs in the recipe --
otherwise the next rebuild silently undoes it and there is no way to see the
difference between "the recipe says so" and "somebody ran apt in it once".

It replaces a 526-line bash script that did one of those things. The old
`devpods` was an `fzf` picker over a directory convention, a `podman build` if
the image was missing, and a `podman run` that put you in a shell. Everything
*around* that launch — writing the recipe, deciding on mounts, knowing which
images exist and what they cost on disk, noticing that the base image was
rebuilt three weeks ago — was done by hand, in an editor and a shell, against a
config file that was sourced bash.

The directory convention is unchanged, and still the only thing devpods
assumes:

```text
$DEVPODS_ROOT/
├── <dev-env>/
│   ├── Containerfile  (or Dockerfile)
│   ├── devpods.toml
│   └── workspaces/
│       ├── <project-a>/
│       └── <project-b>/
```

`DEVPODS_ROOT` defaults to `~/Projects/containers` and is remembered in
`~/.config/devpods/settings.toml`, along with the environment and workspace you
last picked. The variable wins over the file, so a one-off root can be exported
for a single run without the interface writing it down.

**Making one is a wizard, not a convention you have to know.** `n`, or the
"New environment" button that every page with nothing on it now draws, asks
four questions -- what it is called, what is in the image, how it runs -- shows
what is about to be written, and then writes it: the directory, the recipe, the
`devpods.toml`, `workspaces/` and one workspace inside it. It finishes by
selecting the new environment everywhere and landing on the page that owns the
one half it cannot write for you. That half is the region below the closing
marker, and it arrives as a comment saying so, because the generated block is
already a complete recipe: a new environment builds before anything is edited.
The build is not started from the wizard -- it takes minutes, it already has a
log pane on three pages, and a modal is the wrong place to be unable to leave.
Until this existed, `create_environment` had sat in the service layer since the
first phase with no caller anywhere in the interface, and four pages told the
reader to go and make a directory somewhere else.

Running `devpods` opens the interface. There is no other mode: the flags the
script had are pages now, and `--dry-run` in particular is not a mode because
the command devpods would run is always on screen before it runs it.
Confirming a launch **replaces** the process with `podman run`, so leaving the
container returns you to your shell rather than back to the TUI.

Rootless podman only. There is no docker code path.

## Install

From this package directory:

```bash
./install.sh
```

It asks where to put three things, then builds a virtualenv and installs
devpods into it:

| What | Default |
| --- | --- |
| launcher | `~/.local/bin/devpods` |
| virtualenv and app data | `~/.local/share/devpods` |
| desktop entry | `~/.local/share/applications/devpods.desktop` |

`./install.sh -y` accepts every default without asking, which is what
`bootstrap` does.

`install.sh` needs `lib/common.sh` from the repo root, so run it where it sits;
it walks up to find it and does not work as a single file copied out of the
checkout. The virtualenv it builds, and devpods inside it, are standalone.

**Upgrading from the old devpods** is one `./install.sh`. The previous version
was a `tools/` package, which meant it was copied to `~/Programs/devpods` and
invoked by hand. The installer reclaims that: it compares the directory against
`legacy/` and removes it if the bytes match, recognises the symlink a
`--link`-mode install left, and if you had edited your copy it says so and
leaves it alone rather than guessing.

`./devpods-run` is the development path instead: an editable virtualenv in this
checkout, so an edit here is live the next time you run it.

## Flags

```
    --bin-dir PATH       Path for the launcher (default: ~/.local/bin)
    --app-dir PATH       Path for the virtualenv and app data
    --desktop-dir PATH   Path for the .desktop entry
    --terminal CMD       Terminal command prefix for the desktop entry
    --no-desktop         Skip the desktop entry
-y, --yes                Non-interactive: accept the defaults without asking
-n, --dry-run            Print what would happen and touch nothing (implies -y)
                         Every option above also accepts --opt=VALUE
    --uninstall          Remove what this installer created
    --status             Report whether each destination is installed
    --payload            List what this package would place
-h, --help               Show this help message
```

`--copy` and `--link` are refused rather than ignored. This package builds a
virtualenv and writes its launcher from a heredoc, so there is nothing to copy
or symlink, and accepting either silently would be a lie about what happened.

The application itself takes no options beyond `--help` and `--version`, which
argparse provides. That is deliberate — see **What it is**.

## What it places

`./install.sh --payload` is the answer, and it is derived from the one
declaration in `install.sh` that install, uninstall and `--status` are all
derived from:

```
gen    ~/.local/bin/devpods                            (generated launcher)
gen    ~/.local/share/applications/devpods.desktop     (generated)
tree   ~/.local/share/devpods/venv                     (built; proved by pyvenv.cfg)
gen    ~/.local/share/devpods/uninstall.sh             (generated)
app    ~/.local/share/devpods/crash.log                (written by the program)
```

Two further rows appear only on a machine that has the old install:
`~/Programs/devpods/devpods` and `~/Programs/devpods/devpods.conf.example`.
They are claimed only when one of them is actually present — a row that can
never exist makes `--status` read "partially installed" forever, which this
repo learned from devpods' own `$PATH` block.

Nothing is written to your shell configuration. Nothing outside those paths is
touched, and your environments — Containerfiles, `devpods.toml`, workspaces —
are yours: devpods reads and edits them where they live under `DEVPODS_ROOT`
and the installer has never heard of them.

## Dependencies

| Package | Why |
| --- | --- |
| `podman` | everything devpods builds and runs. Rootless. |
| `python3` | the application |
| `python3-venv` | `python3 -m venv`, the first thing the installer does |
| `skopeo` | optional. Reads a registry digest without pulling, which is how base-image freshness is answered. Without it devpods falls back to `podman manifest inspect` and says so on the page. |

`textual`, `rich`, `pydantic` and `tomli-w` are Python dependencies and are
installed into the virtualenv by the installer. They are not apt packages and
are not in `package.meta`.

devpods runs without podman: it starts, says on the page that podman is not
available and why, and offers to look again. It cannot build or launch
anything until podman is installed.

## Uninstall

```bash
./install.sh --uninstall
```

`--uninstall -y` skips the confirmation, which is what `bootstrap` passes.

Or, without this checkout, the helper the installer generated:

```bash
~/.local/share/devpods/uninstall.sh
```

Both remove only what carries this installer's marker, take the application
directory apart row by row rather than `rm -rf`-ing it, and remove the
directory itself only once it is empty. A file you put there survives, and is
named.

Neither touches anything under `DEVPODS_ROOT`. Your environments, images and
workspaces are not devpods' to delete.

## Tests

```bash
./check.sh                      # the package agrees with itself
python3 -m pytest -q tests      # the suite
```

`check.sh` runs without pip, a virtualenv, textual or podman, because the
failures it exists to catch are the quiet packaging ones: a stylesheet that
does not ship, a template the wheel left out, an entry point naming a function
nobody wrote, a marker the uninstaller no longer recognises. Its header carries
the measured mutant table — each mutant planted, the script run, the file
restored.

The suite stands in a fake podman for every engine call. This box and CI's
Debian container both deliberately have none, so the JSON fixtures are written
from documented shapes rather than captured, and each says so in a comment.
Expect one pass on a machine with podman to correct field names. The fake
replaces `PodmanService._run`, the one place a subprocess is started, so every
parser above it is the real code being tested rather than the fake being tested.

`os.execvp` is replaced by a recorder for the whole suite, autouse. That is a
safety net before it is a test seam: a test that reached the launch path without
it would not fail, it would replace the pytest process with a `podman run` and
take the rest of the run with it.

Every test file's docstring carries its own measured mutant table -- each mutant
planted, the suite run, the file restored, the failure count recorded. 339 of
them across twenty files: 332 Python mutants and 7 shell mutants against the
19 tests of `test_installer.py` on its own, which is all an `install.sh` mutant
can reach. Every Python count through Phase 3 was re-measured on one baseline at
the end of that phase -- **431 passing**, the suite less `test_installer.py` --
which is why some read higher than the phase that planted them: a count is a
fact about a suite at a moment, not a property of a mutant. The clearest cases
are `a devpods.toml no longer wins over a conf`, 6 in Phase 1 and 23 now,
because every page added since writes a toml the reader then has to prefer; and
`human_bytes divides by 1024`, 6 before Phase 3 and 14 now, because three new
pages are about what things cost on disk. Phase 4's own 25 rows were measured
against Phase 4's suite, which the phase took to **475**, the wizard's 29
against the suite it took to **515**, the layout round's 44 against **531**,
the drawer round's 16 against **545**, and the UX round's 28 against **563**;
each table says which baseline its numbers belong to, and a row planted after a
repair says which later suite it was measured against.

Where a mutant measures **zero** the table says so and says why, because a test
proves nothing until a mutant has been measured against it. Seven rows sit at
zero -- eight zeros, since one row covers two halves of the same redundancy --
and each one names what covers it instead. Four are equivalent mutants -- a
redundant `shutil.which`, a clamp no output can see, a `priority=True` on a
letter binding that Textual strips from the chain before the priority pass
reads it, and a guard in the shared environment list that every page hosting
one also holds, because what a page does with the message is decide whether to
rebuild. That last one is the only zero whose code is **gone**: the row is kept
so that the guard is not put back. Two are the two halves of one
redundancy by design: `ui/app.py` and `ui/views/base.py` both import
`ui/layouts` for its side effect, so removing either alone changes nothing,
while removing **both** costs 178 tests -- the registration is tested, the
redundancy is not, and the comment on each import is what keeps the second from
being tidied away. One is a rule that is still vacuous and says so:
`action_nav`'s `exact` flag only changes an answer when a domain is registered
sharing its id with its own first page. The last has no single-run
symptom at all (`rm -rf build/` matters on the *second* install from an edited
checkout, so `check.sh` asserts the line instead).

**One of Phase 2's eight zeros was repaired by Phase 3 existing**, which is the
argument for writing a zero down instead of deleting the test. The tab strip
sets an `active` class on the pill group of the menu you are in, and the
stylesheet draws only that group -- a mutant that activated every group changed
nothing while `Environments` was the only menu with pills, because every
assertion about *which* menu's pills are showing had one candidate. Registering
`Images`, with three pages of its own, is what made the class observable; the
row now measures 1. The test was never wrong, the application was too small.

Forty-two more measured zero and were **answered** rather than written up,
which is the other half of the rule -- forty by repairing the test, and
two by deleting the code it could not see. Each had a passing test that could not tell
the mutant from the original: a workspace name that was already safe, a directory
order that happened to be alphabetical, a byte count that was never a string, a
`None` the caller was told had been saved, a half-filled mount tested with only
one half missing, a page that had never been opened cold on the environment the
app remembers. Two of Phase 2's four needed a test that reaches a page *after* a
rebuild with an unsaved draft in hand -- which typing deliberately does not
cause -- so both went through a tool chip. Both of those tests are gone, along
with the four others the draft needed: the state they reached cannot be reached
now that the answers are a window, which is the argument above read from the
other end. A chip is still what a test presses, but what it changes is a count
inside the window rather than a draft the page is holding. The tables name the
missing input in each case.

Phase 3's four are worth reading as a set, because each is a different way for
a green test to prove nothing. One needed a direct test of a *contract*:
`rerendered` is the one write path, and both of its callers check the markers
themselves before acting, so the function's own refusal was reachable only
through its promise. One needed two roots that disagree: a page that built its
own `DiscoveryService` instead of taking the app's read `DEVPODS_ROOT`, which
every other test sets to the same directory it gives the app. One needed the
search that finds **nothing**, because filling a `DataTable` announces a
`RowHighlighted` for row 0 and resets the cursor whether the page asks or not --
the framework was doing the work the assertion was crediting to the code. And
one was not repaired but **deleted**: two places cleared the id of the image
whose details are open, and neither could change what is drawn, because the
card's own lookup already answers for an image that has gone.

Phase 4's three are a set too, and all three are the same failure: **the
assertion agreed with the mutant**. One page's comment said that rebuilding on a
highlighted row "would rebuild forever" -- true of the page it was copied from,
false here, because this page refuses its own fill's announcement at the source,
so the rebuild re-fills, announces nothing and settles with the cursor back
where it was. Every state assertion held; what rebuilding actually costs is the
body being thrown away and mounted again, so the repair is widget *identity*.
One needed a vault where the environments disagree: with both on one base, every
row that could not be checked made the count and the total the same number, so
"could not tell for 2 of 2" is what the bug prints as well -- and moving one
environment onto a second base is what turned up the fact that the page reads
the declared base rather than a `FROM` line off the disk, which the service now
says in as many words. And one needed the command to be run **twice**: the log
assigns its line list rather than appending to it, which is the same thing on a
first run and two commands in one scroll on a second.

The wizard's three are two of one kind and one of another. **Two were guards
that cannot run**, and the zeros are what sent me to read Textual's own key
dispatch. `Screen._binding_chain` builds the chain from the focused widget's
ancestors and then drops every key that widget says it consumes -- every
printable character, for an `Input` -- *before* the priority pass walks it, so
`priority=True` on a letter cannot take it away from a text field; that row is
left at zero as an equivalent mutant, and the test beside it defends what a
reader meets (`n` is a letter in every box) rather than the flag.
`_modal_binding_chain` truncates the chain at the modal on top, so the app's
`n` never reaches the wizard while the wizard is open -- which made the guard
against stacking a second one unreachable. That one was answered by **deleting
the guard**, with its test kept as the statement of the fact that allows the
deletion. The third is the shape Phase 3 already met: a both-ends-or-neither
mount check that no sequence of presses can reach, because the step refuses
first, so it is tested as the function's own contract.

**The layout round's fifteen are one discovery told three times, plus three
older tests that had quietly stopped biting.** The discovery is about pages
that remember a table row: each of them restores the cursor in `after_build`,
and once it does, `prevent(DataTable.RowHighlighted)` around the fill stops
changing where anything ends up -- the restore announces the right row last
either way. So the fill's own row-0 announcement was silently doing the work
three *other* lines were being credited with, and all five rows measured zero
together: the mounts detail line's first paint and its repaint, the images
card's first paint, and the two wrappers themselves. One assertion repeated
three times is the repair, and it is not about the page at all -- it counts
*arrivals* at the highlight handler, because what the refusal buys is that the
handler is never entered for a move nobody made. The Launch page is where that
matters most concretely: its handler calls `remember_workspace`, which writes
`last_workspace` to the settings file, so an unrefused announcement records a
workspace the person never chose. **A handler whose side effect leaves the
process cannot be allowed to run on a move nobody made**, and no amount of
reading the page afterwards can see the difference.

The three older tests are each a different way to agree with a mutant. One
moved a table cursor to row 0 **where it already was**, so the gesture posted
nothing and the handler under test was never reached -- a no-op gesture agrees
with everything, and it had been passing for a phase. Three asserted that
pressing escape on a window wrote nothing, which is equally true of a window
that ignores escape and stays open; each now asserts that the screen came back.
And one mutant was replaced rather than repaired, because the mutant was the
problem: it rebuilt a two-element list from a `set`, and `list({"python",
"node"})` comes out in the original order often enough -- hash order, different
per process -- that the row measured zero with the code behaving correctly. **A
mutant whose outcome is a coin toss measures nothing.**

**The UX round's three zeros are each a thing nobody asserted about a page that
passed.** Cancelling an edit left the refusal behind as well as the draft; the
draft half is unobservable by construction, and the refusal half was a red line
on a preview of a file that is by then exactly what is on disk -- no test
refused a save and then cancelled. The page editor's height stopped mattering
the moment its buttons moved above the file, and what twenty rows pushes off the
screen is the bottom of the file, so the number is asserted as a region inside
the screen's. And vertical padding on a menu tile is *honoured*: every row was
still there, one row lower, the tile quietly four rows tall with its air above
the icon instead of under the label, and not one prompt changed -- repaired by
asserting the list's `virtual_size`, which is the tile rule measured where it is
drawn. The same probe produced a claim that had to be withdrawn: an option
taller than its list renders blank, which is true of an auto-height
`OptionList` and false of this one, which is `1fr`. **A measurement is about the
thing measured**, and a nine-line probe is not the widget it stands in for.

`check.sh` is what keeps the rule alive for the files the later phases add: it
fails if a `tests/test_*.py` has no table.

`tests/test_installer.py` runs `install.sh` for real into a scratch `HOME` with
both XDG variables redirected as well, installs, runs the launcher, and then
runs the generated uninstaller. It is the half the repo's golden trace cannot
assert: the trace says what was placed, this says that it works.

## How it is put together

Three rows in the left column: `Environments`, holding `Launch`,
`Containerfile`, `Mounts`; `Images`, holding `Local`, `Registry`, `Reclaim`;
and `Updates`, holding one page. `ui/navigation.py` is a string table and
`register_domain` / `register_subcat` are the only way a page arrives, so each
of those rows is a table entry plus a view module and nothing else. `Updates`
shares its id with its own single page under rule 2 in that file, which is what
lets `nav('updates')` mean the page without inventing a second name for it, and
`resolve_domain_and_subcat` answers for a domain by its first page — which is
why a single-page domain draws no pill row.

The second row is also what made the tab strip testable. While `Images` was
still a phase away, `Environments` was the only row with pills, so every
assertion about *which* row's pills are showing was true of a page with one
candidate; the mutant that stopped grouping pills by row measured zero against
a green suite. Adding the row was the repair, and the sweep below measures it
at 1 rather than 0.

The tab strip over the page composes every pill for every row **once**, and
navigating only moves a class. That is not a style preference: a widget removed
while Textual's test harness is waiting for it to drain its queue never answers,
so the first version of the strip — which rebuilt its pills on each navigation —
was dead code while `Environments` held one page and four hanging tests the
moment it held three.

**The chrome is as small as it can be while still saying where you are.** The
left column collapses to a drawer of icons -- the chevron in its brand box, or
`ctrl+b` -- and eleven columns is what a two-cell icon plus the air around it
needs. The width alone is not the collapse: a row still reading
`📦  Environments  (3)` at eleven columns is a clipped word rather than an icon,
so the rows are relabelled. Refilling an `OptionList` announces a highlight, and announcing one
is how that widget asks the app to navigate, so the refill is wrapped in
`prevent(OptionList.OptionHighlighted)` and the highlight is put back on the
same *domain* rather than the same row number -- a drawer draws no section
headings, so everything under one moves up. The one row the drawer still spends
on the bottom card is `podman: not found`: a version is a fact you go and look
up, and that is the reason nothing on any page will work. The collapse is
remembered in `settings.toml`, which costs the rule that goes with every stored
toggle here -- the widget is handed the state and draws it, and only the
chevron and the key post the message the app writes on. A first draw that
announced its own state would rewrite the file on every launch.

**A menu row is a three-line tile in both states**: the icon over its words,
or the icon alone with a blank line above and below. That is the whole of
"a bigger icon" in a terminal, which cannot scale a glyph -- what grows is the
space around it and the band the highlight paints. Three lines either way is a
rule rather than a coincidence: a row that changed height when the chevron was
worked would move every other row under the cursor, in the one gesture that is
supposed to change nothing but the width. The tiles are centred by `text-align`
on the list, because the same property on `.option-list--option` is ignored --
and vertical padding there is worse than ignored: `padding: 1 0` on an option
renders every row blank, measured, which is why the air in a tile is a line of
text and not a style.

**Both header rows are padded by the width of the column beside them.** The
padding is what keeps a centred title clear of the menu, so it comes off with
the menu -- a title padded for thirty columns sits visibly right of centre in
exactly the state the drawer exists for. The class that carries it goes on the
screen, because no selector reaches sideways from the header to
`Sidebar.-collapsed`.

**The header says which menu you are in**, under the environment root. That row
exists because the drawer can take the name off the screen altogether:
collapsed, the menu you are in is an icon and a highlight, and the column that
used to spell it out is the one with no room left. It is a `Label` *inside* the
docked container that holds the header, not a second docked widget -- two
widgets docked to the same edge do not stack, they overlap, and the first
version put the menu on row zero and the header underneath it where nothing but
a region assertion could see it. The header block is the same three rows it
always was: the title, the menu, and the rule under them.

Two things left that chrome rather than moving. The root is no longer in the
bottom card of the column: it is the window's subtitle, across the whole width,
and two copies of one path cost four rows of a thirty-column column to say it
twice. And every page used to open with its own heading and subtitle, four rows
above its first card -- while the active pill two rows up was already the title
and the ribbon's description line was already the subtitle. Six of the seven
subtitles were character-for-character the description `navigation.py` holds.
The frame a view composes is its body and nothing else now; `view_title`
survives because the placeholder and the error card say it.

The cards gave back two rows each on top of that. A `StatusCard` was spending a
blank row under its title and another inside its bottom edge, over and above
the one between cards -- nine blank rows on a four-card page, when the bar down
the left edge is already what says where one card ends and the next begins. On
the Launch page the three changes together move `The command` four rows up and
bring its buttons on screen at the height the vault is normally read at.

Two rules the pages that write hold to, both of them visible in the tests.
**What the file says is what the file keeps**: a mount is stored as the person
wrote it (`$HOME/.ssh`), with what it resolves to on this machine kept beside it
rather than written over it, so reading a `devpods.toml` and saving it back is
the same file. And **a block is never rendered from unsaved answers** -- which is now a fact
about the shape rather than a rule the page enforces. The answers are a modal
(`ui/dialogs/answers.py`), so there is no moment at which fields and a block
are on screen together: the dialog is handed a spec, returns one or nothing,
and the page redraws from the file. The first version was a card beside the
block, and being a card is what made it expensive -- it forced the page to hold
a *draft*, compared against the file on every keystroke to decide whether Save
was live, whether the write had to be refused and whether to say "unsaved", and
to survive a rebuild that throws the fields away. Moving it did not hide that
machinery, it deleted it, along with the six tests that guarded the state it
could get into.

**The Containerfile page shows the file, in an editor.** It used to show the
block devpods *would* render, which answers a question nobody arrives with
("what does `devpods.toml` say?") and hides the one they do ("what is in my
Containerfile?"). Now it is the file off the disk, markers and all, in a
`TextArea` that is read-only and unfocusable until `Edit` is pressed -- a
focused `TextArea` eats printable keys, and the app's own `n`/`r`/`e`/`q` would
stop working on a page somebody was merely reading. The counts stay, because
"would a re-render change anything" is the question the button beside them
answers.

Putting an editor on the page does not relax the invariant, it moves where the
invariant is enforced: a save is compared against the block on disk and
**refused by line number** if anything inside the markers differs -- the markers
themselves included, so deleting the block is the same refusal as editing a
line of it. `Lines 1-32 are inside the devpods block. devpods renders those;
edit the answers instead. Nothing was written.` A file whose markers were
already unreadable has no block to protect, so any save of it goes through: that
is the one case this page could not fix at all before the editor was in it. The
`Open Containerfile…` window stays beside the environment list and keeps no
such rule, because the escape from every refusal cannot itself be a restricted
editor. Two editors on one file, one restricted and one not, and which is which
is the point.

The patterns are `home/ahrymx.settuings`': services that read the machine on
the first question rather than in their constructor, a compose/build split so
the first frame never waits on a subprocess, views registered by string so
opening one page imports nothing of the others, and one stylesheet rather than
per-widget CSS.

**Every page that picks an environment draws the same list.** Three do --
Launch, Containerfile, Mounts -- and each used to draw its own control: Launch
a `DataTable`, the other two a row of chips. Two shapes for one question meant
the page you were on decided whether you could see which environment had a
legacy conf, how many workspaces it had, or whether its recipe held a devpods
block. `ui/widgets/env_list.py` fixes the shape and varies two things: the
columns, built from shared `Column` pairs plus whatever only that page can
answer, and the buttons under the list, which stay the caller's. The cursor is
the selection, with no second marker for "current" -- a list with a highlighted
row and a separately-marked current row can show two answers to one question.

That it can be a `DataTable` at all is a premise that expired.
`EnvironmentChooser` was a row of buttons because filling a table makes it
announce a highlight, a page that rebuilds on that announcement rebuilds
forever, and every page with a table had to remember to install the gate.
`MessagePump.prevent` refuses the announcement at the source, and because the
fill happens in the widget's own `on_mount`, the refusal is in the same
synchronous call as the `add_row` that would announce -- not a gate a page can
forget and not a frame a scheduler can reorder. The widget also stops the
`RowHighlighted` and posts a `Chosen` carrying the environment's *name*, since
a directory name may hold spaces, dots or a leading digit and none of those
make a legal Textual id.

What is left on each page is the list and what that page is about, with every
form a window: the answers and the raw Containerfile
(`ui/dialogs/raw_file.py`, the one place devpods hands the whole file over,
because when the markers are not a single pair there is nothing it can safely
rewrite), and a mount's three fields (`ui/dialogs/add_mount.py`, which holds
both of its own refusals -- a mount with one end, and a target podman would
read as a named volume -- because they are reasons the fields are wrong rather
than reasons the write failed, and the fields still exist to be corrected).
Section counts: Containerfile five or six down to two, Mounts four to three,
Local three to two.

One widget is shared rather than copied. `ui/widgets/stream_log.py` is the
`podman` command that takes minutes and has to stay readable while it runs: the
Launch page's build, the Registry page's pull and the Updates page's
`--pull=newer` rebuild. It was two copies of the same twenty lines until the
third call site arrived, which is where `views/registry.py` had said it would
be extracted. What it owns is the awkward part rather than the reading: a
rebuild throws the `RichLog` away with the rest of the body, so the lines live
on the helper and are replayed into the new widget, and a line arriving from
the worker thread between the old widget going and the new one arriving has to
be allowed to find nothing. It holds the one thread in the package, for the one
reason given in `services/engine.py`: every other read here costs milliseconds.

What it does not own is how it looks. The page passes the id of the `RichLog` to
write into, and one rule in `ui/styles/devpods.tcss` names all three ids,
because three declarations is how three mountings of one widget come to look
different. So a fourth call site needs a line in the stylesheet as well as a
`StreamLog`: without it the pane has no height, Textual sizes it to its
content, and the card grows line by line through a build until it has pushed
the rest of the page off the bottom -- with nothing raised and no query failing.
`test_every_log_pane_the_views_mount_is_styled` is the assertion that the two
lists agree, in the same shape as the menu-against-pages tests beside it.

One button id is drawn by four pages and handled by none of them. Every page
that can be empty yields a `btn-new-env`, and `Button.Pressed` bubbles to the
app unless a handler stops it -- so `DevpodsApp.on_button_pressed` is the
wizard's single caller rather than four identical branches that could drift,
and the pages' own handlers still run first because they stop only the buttons
that are theirs. Textual ids need to be unique among siblings and not in the
program, which is what makes one name on four pages legal in the first place.
The cost is that the id is a contract in two places at once, so
`test_every_page_with_nothing_on_it_opens_the_wizard` walks all four pages with
an empty vault: a page that loses the button loses the only door it has. Three
of them keep the door when environments *do* exist, because it sits in their
environment section's actions row; Updates has no such section, so its door is
the empty-state card's alone.

Two modules are deliberate **copies** of settuings' rather than imports —
`services/lazy.py` and `ui/layouts.py` — because devpods installs into its own
virtualenv and the repo's rule is that each package stands alone. Both say so
in their docstring, and a fix belongs in both copies.

`legacy/` is the 0.1.0 bash devpods and its example config. It is dead code,
kept for one purpose: the installer compares `~/Programs/devpods` against it to
decide whether the old install is devpods' to remove.
