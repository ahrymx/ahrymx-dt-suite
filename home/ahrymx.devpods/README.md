# devpods

## What it is

A Textual TUI for the whole life of a rootless-Podman development
environment: the Containerfile that builds it, what gets mounted into it, the
images it is made of, and what the vault of them costs.

**What is on screen today is four rows: Environments, Images, Statistics and
Agent.**

*Launch* is the environments under the root, their workspaces, the command that
would be run, a build that streams into a log, and the launch itself.
*Containerfile* owns a marker-delimited block inside the recipe and leaves
everything outside it alone -- it is re-rendered from `devpods.toml`, never
edited, and a file whose markers are not exactly one pair is refused by line
number rather than guessed at. *Mounts* is the **extra** mounts, stored in each environment's `devpods.toml`,
and the one answer that decides whether the container keeps a home at all.
The workspace you picked is mounted at `/workspace` by every launch and is not
an entry on that page -- `core/plan.py` puts it there, nothing can turn it off,
and a list of mounts that did not include the obvious one would read as a list
with something missing. The page says so in one line and this paragraph is the
rest of it. It also tells you the one thing nothing else could: a mount whose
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
*not* here -- `base` is a list in the Containerfile page's answers window,
which is where it was always written from, and a second route to it on the page
about podman's disk meant this page had an environment chooser and wrote
`devpods.toml`.
*Registry* searches the registries in `registries.conf` and streams a pull into
a log; an empty result says which of the three empty answers it is, and a pull
of a bare repository name says the `:latest` it is about to take rather than
pretending the search chose a tag. *Reclaim* is `podman system df` with a prune
per category. Its two columns are podman's own: **Size** is what a category
costs on disk, and **Reclaimable** is the part of that size nothing is using --
an image no container is on and nothing is built from, a stopped container, the
layer cache a build left behind. A category whose Reclaimable is zero still has
a Size, which is why the page shows both. One rule: the figure comes before the
act -- every button
carries the bytes podman says it can reclaim, the confirmation repeats them,
and a category with nothing to reclaim shows the zero with the button disabled
rather than disappearing. Volumes have a figure and no button on purpose:
devpods never creates one, so a volume podman holds is somebody else's data.

*Statistics* is two readings of one vault, and they are two readings because
they go stale at different speeds and fail for different reasons. **The vault**
is what you have: one row per environment carrying the size of the image it
built to, how many workspaces it holds and how many of its containers are up,
over a summary line that answers "how much of this machine is devpods" without
anyone reading down a column. *Built* is taken off the image list rather than
asked per environment -- `podman image exists` is one round trip apiece and the
answer is already in the document the sizes come from, and two reads taken a
moment apart can call an environment built and have no size for it. The sizes
are devpods' own images only; the whole disk is Reclaim's, and the card says so
in one line. **Running now** is one `podman stats` sample per container of
devpods' own that is up, with the one act on the page beside it: Stop. Three
podman asks draw all of it however many environments there are -- `images`
once, `ps -a` once, `stats` once -- because counting is not worth a round trip
each, which is exactly what the page this replaced cost.

**Whose container is it** is decided by image **id** first and by name second,
and the second route is not an edge case. A reference is
`localhost/devpod-env-a:latest` in one command's output and
`devpod-env-a:latest` in the name devpods asked podman for, so the id is the
only thing that compares cleanly -- but a rebuild moves the tag, and a
container that was already running keeps an id no image list holds any more.
That one is claimed by its *name*, which is a tie-break and not evidence:
`devpod-a-b-c` is environment `a` holding workspace `b-c` or `a-b` holding `c`,
and the string cannot say which. So the id is asked first, the longest name
match breaks the tie when it has to, and a container devpods clearly made but
cannot place is listed with a dash and is still stoppable -- hiding it would
hide a running container and take away the only control that deals with it.
A container that is neither is somebody else's and is left alone: devpods is
not a container manager for the machine.

**Every figure is from the moment the page was read.** There is no timer, and
that is a decision rather than an omission -- this package has no timers,
reactives or polling anywhere, and a page that re-read every few seconds would
put a `podman stats` sample on the event loop forever for a number nobody is
watching. Refresh reads again, and so does `r`.

**A zero is not a blank.** A development shell sitting at a prompt really does
cost 0.0% of a CPU, and a `podman stats` that could not read a cgroup really
has nothing to say; the first is drawn as itself and the second as a dash,
which is why the figures are optional rather than defaulting to zero. The two
also fail apart: `podman ps` failing leaves nothing to say and is the one thing
returned as a reason, while `podman stats` failing -- rootless it wants cgroups
v2 with the cpu and memory controllers delegated -- leaves the containers
perfectly well known, so it is said once above a table that is still drawn.

**What this page replaced, and what came off with it.** It was an *Updates*
page: a table comparing the digest the registry serves for each base against
the local copy's, a `--pull=newer` rebuild, and a list of containers still on a
superseded image. The freshness table is gone, and `skopeo` with it -- it was
the one optional dependency devpods had, for one column that answered "somebody
pushed to a tag" rather than "something here needs doing". The rebuild moved to
the Launch page as a second button beside the build it is one flag away from,
which is where it reads as a choice rather than as a separate feature. Stop
moved here. And the third part of that page had a defect that no test could
see: it matched `container.image` against the name devpods asked for, which
podman never prints, so on a real machine the list was empty whatever was
running -- its tests passed because they hand-wrote containers with the
`localhost/` prefix left off. The prefix is pinned in `core/naming.py` now, in
both directions, and a mutant that compares the bare name costs six tests.

**Nothing in devpods upgrades anything inside a container.** No `apt upgrade`
in a running environment, no package list, no "update all". The recipe is the
only description of an environment, so a change belongs in the recipe --
otherwise the next rebuild silently undoes it and there is no way to see the
difference between "the recipe says so" and "somebody ran apt in it once".

It replaces a 526-line bash script that did one of those things. The old
`devpods` was an `fzf` picker over a directory convention, a `podman build` if
the image was missing, and a `podman run` that put you in a shell. Everything
*around* that launch — writing the recipe, deciding on mounts, knowing which
images exist and what they cost on disk, seeing what is running and what it
costs — was done by hand, in an editor and a shell, against a
config file that was sourced bash.

**An environment is a directory holding a Containerfile (or a Dockerfile) and a
`devpods.toml`, with a `workspaces/` directory beside them.** That is the whole
definition, and it is the definition devpods discovers by: a directory under the
root with a recipe in it is an environment, whether devpods made it or you did.
The directory convention is unchanged, and still the only thing devpods
assumes:

```text
$DEVPODS_ROOT/
├── <dev-env>/
│   ├── Containerfile  (or Dockerfile)
│   ├── devpods.toml
│   ├── home/           (only if you asked for a persistent home)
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

Nothing under the containers root is claimed, the agent's drop included: it
lives in `<root>/devpods-agent/out/`, beside that environment's workspaces,
and an uninstall that removed it would remove work — the same reason the
installer has never heard of your workspaces.

Run as root, the first four rows move: `/usr/local/bin/devpods`,
`/usr/share/applications/devpods.desktop`, and the venv and uninstaller under
`/opt/devpods`. The `app` row does not move, because it is written by the
program rather than placed by the installer and `/opt/devpods` is not writable
by whoever starts devpods — so a system-wide install names two directories, and
`--payload` shows both. Tests that let the defaults stand have to derive that
triple from the effective uid the way `install.sh` derives it from `EUID`; the
repo's `./check --strict` runs every suite as root inside a container, so one
that spells out `~/.local` asserts the branch that machine never takes and goes
green on every developer box while failing on the only gate.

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
take the rest of the run with it. `PodmanService.seed_home` is replaced the same
way and for the same reason: it starts a container with `subprocess.run`
directly rather than through `_run`, so the fake podman does not cover it, and a
test that pressed `Seed from the image` would copy a real image's home into a
real directory on the machine running the suite.

Every test file's docstring carries its own measured mutant table -- each mutant
planted, the suite run, the file restored, the failure count recorded. 549 of
them across twenty-seven files: 541 Python mutants and 8 shell mutants against the
19 tests of `test_installer.py` on its own, which is all an `install.sh` mutant
can reach. That total is a count of the rows in those docstrings, re-counted
from the source every round rather than carried forward by addition -- the
running number had once drifted by thirteen, in the direction a number kept by
adding and not by counting always drifts, and rows retired with the code they
measured are the reason it can. It is also one higher than the previous recount
plus this round's own arithmetic, which is the same lesson a second time:
a total that disagrees with a count is settled by counting again, not by
reasoning about the difference. The drop-beside-the-environment round's
recount found eight rows in `test_claude.py` and `test_ui_improvements.py`,
two files added after the last count and never counted. The agent round's recount found the opposite
hazard, and the round after it found that the recount had only half fixed it:
a counter that reads the tables has to admit the rows written `1 (546)` -- a
count followed by the baseline it was measured against -- **and** the rows
where a long label leaves only one space before the number. Twenty rows are
spelled the first way and ten the second. A counter that demands two spaces
and a bare digit misses both, and the first repair was made by adding the
difference back rather than by counting again, which is the thing this
paragraph says not to do: a count is only settled by a counter that reads
every spelling a table actually uses. Every Python count through Phase 3 was re-measured on one baseline at
the end of that phase -- **431 passing**, the suite less `test_installer.py` --
which is why some read higher than the phase that planted them: a count is a
fact about a suite at a moment, not a property of a mutant. The clearest cases
are `a devpods.toml no longer wins over a conf`, 6 in Phase 1 and 23 now,
because every page added since writes a toml the reader then has to prefer; and
`human_bytes divides by 1024`, 6 before Phase 3 and 14 now, because three new
pages are about what things cost on disk. Phase 4's own 25 rows were measured
against Phase 4's suite, which the phase took to **475**, the wizard's 29
against the suite it took to **515**, the layout round's 44 against **531**,
the drawer round's 16 against **545**, the UX round's 28 against **563**, the
fill round's 7 against **572**, round 3's 24 against **603**, round 4's 16
against **614** and **615**, and round 5's 8 against **623**; each table
says which baseline its numbers belong to, and a row planted after a repair says which later suite it was
measured against.

Where a mutant measures **zero** the table says so and says why, because a test
proves nothing until a mutant has been measured against it. Thirteen rows sit
at zero -- fourteen zeros, since one row covers two halves of the same
redundancy -- and each one names what covers it instead. Six are equivalent mutants -- a
redundant `shutil.which`, a clamp no output can see, a strip-and-test that
`shlex.split` already does, a `priority=True` on a letter binding that Textual
strips from the chain before the priority pass reads it, a guard in the shared
environment list that every page hosting one also holds, because what a page
does with the message is decide whether to rebuild, and the wizard's
`value=DEFAULT_BASE_IMAGE`, which agrees with the *order* of `SUPPORTED_BASES`
-- a `Select` opens on its first row, and the default is the first row today.
That `Select` one is the only zero kept for what it would catch rather than for
what it covers: reorder the tuple and the line is the difference between the
default and whatever is now at the top. A seventh has since **left the table**:
`agent_spec` built from a module-level `apt_packages` list measured zero because
pydantic copies a list on validation, and the agent spec asks for no packages
at all now -- a row whose code is gone is not a zero worth keeping but a row
about something that is not there, which is a different thing from the two
below. The next two are the
zeros whose code is **gone**: each row is kept so that the line is not put
back, which is the only use a measured zero has once the code it measured has
been deleted. Two are the two halves of one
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

Fifty-one more measured zero and were **answered** rather than written up,
which is the other half of the rule -- forty-eight by repairing the test, and
three by deleting the code it could not see. Each had a passing test that could not tell
the mutant from the original: a workspace name that was already safe, a directory
order that happened to be alphabetical, a byte count that was never a string, a
`None` the caller was told had been saved, a half-filled mount tested with only
one half missing, a page that had never been opened cold on the environment the
app remembers. Two of Phase 2's four needed a test that reaches a page *after* a
rebuild with an unsaved draft in hand -- which typing deliberately does not
cause -- so both went through a tool chip. Both of those tests are gone, along
with the four others the draft needed: the state they reached cannot be reached
now that the answers are a window, which is the argument above read from the
other end. The chips are gone too, and what a test presses for that count now
is the package field itself -- typing in it changes a line inside the window
rather than a draft the page is holding. The tables name the missing input in
each case.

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

**The fill round's one zero was a stylesheet rule, and the rule went rather than
the test.** Making the Containerfile editor a fraction of the page meant making
every box between it and the screen a fraction too, since a fraction of `auto`
is nothing -- and `Collapsible`'s own `Contents`, which is one of them, turned
out not to need it. Setting it back to `auto` changed no assertion in the suite,
and measuring the geometry at six terminal sizes said why: the editor fills
either way, because an `auto` box passes the room it was given through to its
children, and the explicit fraction's only effect was to end the file one row
above the card's bottom edge instead of flush with it. **A rule whose whole
effect is a row of air it did not mean to take is deleted, not asserted.**

**Round 3's two zeros were both a string nothing read, and the third was a line
that went.** One was a window label: the add-a-mount window became the edit
window too, and the id of its button deliberately did not change -- a test that
presses Save should not have to know which act it is in -- so every assertion
went on pressing the right button while it was labelled `Add`. The other is the
sharper one, because it is a trap any shared string can set: the missing-podman
sentence moved into `ui/format.py` so that five pages say it identically, and
the page test then asserted `NO_PODMAN in text`, which is the same string on
both sides of the comparison. A mutant that trimmed the sentence trimmed the
assertion with it. **A constant cannot be the assertion about its own
contents**; the words are pinned on the one page that cannot answer anything
without podman, with the constant asserted beside them so the other four still
owe it. The third is `editor_command`'s strip-and-test, measured at zero and
then deleted: `shlex.split` answers `[]` for unset, for empty and for
whitespace alike, so the two lines before it said what it already said.

**Round 7 added a kind of zero row that had not appeared before: one measured
by putting code back.** Two expressions were deleted for being unreachable --
`disabled=self._highlighted() is None` on the statistics page's Stop button,
and `disabled=selected.containerfile is None` on both of the Launch page's
builds -- and in each case the deletion is the answer to a measured zero. A
deleted line cannot be mutated, so the row that remains plants it *back* and
records that the suite does not notice: that is the only form the evidence can
take once the code is gone, and it is what stops the line being added again by
a reader who thinks the control should be able to refuse. Both are the same
mistake, found two ways. The Stop button is drawn only after its card has
returned for an empty list and the row index is clamped into the list it
indexes, so there is always a row to stop; a selected environment always has a
recipe, because `DiscoveryService._read_environments` skips a directory
without one. In both cases a test had been written that asserted the two
halves agreed about the dead expression -- `plain.disabled == pull.disabled`
is the clearest -- which is **an assertion that agrees with the mutant**, the
failure Phase 4 met three times and this round met twice more.

**One of round 7's zeros is planted in a test file rather than in the
package**, which is the only place that particular blind spot could live. The
list of page ids that `test_every_page_with_nothing_on_it_opens_the_wizard`
walks still named `updates` after the page was renamed, and nothing failed:
`resolve_domain_and_subcat` answers an unknown id with the first page of the
first domain, by design, so a stale setting opens the app instead of failing
it. The walk therefore visited Launch twice and never opened the fourth door.
With the id corrected, taking that door off the statistics page costs two
tests. **A parametrised walk over ids needs a mutant on the list of ids, not
only on the things it walks.**

**Round 7's other three zeros were each a page with one container in it.** The
missing-figures line said `{len(unknown)} of {len(self._live)}`, and both
tests of it failed the whole sample, so the count and the total were one
number and the mutant printed the right sentence -- which is the *second* time
this package has met that exact shape, the first being the page this replaced
and its "could not tell for 2 of 2". The cursor restore and the row clamp were
invisible together, because no test had rebuilt the page with the cursor
anywhere but row 0: every other test moves the cursor and then acts, and a
rebuild is the only thing that can lose it. The repairs are a `podman stats`
that answers for one of two containers, a refresh with the cursor on row 1,
and a stop of the last row with a podman that then forgets it -- which is the
one gesture that shortens the list under an index already in it. **A fixture
with one of everything cannot tell a count from a total, or a restore from a
reset.**

`check.sh` is what keeps the rule alive for the files the later phases add: it
fails if a `tests/test_*.py` has no table.

`tests/test_installer.py` runs `install.sh` for real into a scratch `HOME` with
both XDG variables redirected as well, installs, runs the launcher, and then
runs the generated uninstaller. It is the half the repo's golden trace cannot
assert: the trace says what was placed, this says that it works.

## A persistent home

Every launch is `--rm`, which is deliberate: the container is the image plus
your workspace, and nothing else, so it is never in a state you cannot
reproduce from the recipe. The cost is that **everything the container wrote
outside your workspace is gone when you leave** -- shell history, the state a
tool keeps in a dotfile, a config file you edited inside the container, a
sign-in that is not one of the two credential directories devpods mounts. The
usual way to lose an afternoon with this tool was to configure something inside
a container and then exit it.

`persist_home = true` in an environment's `devpods.toml` -- the **Persistent
home** card on the Mounts page -- mounts `<env>/home/` as the container's
`/home/<user>`. The files are yours, on your disk, beside the recipe they
belong to, so you can put a config file there from your own editor and the
container has it on the next launch. It is off by default, because mounting a
home over the image's hides whatever the image put there.

**Why a bind mount and not a named volume.** A volume would be seeded from the
image automatically, which is exactly the part of this that is awkward by hand.
But a volume lives in podman's storage under a name, and the point of the
directory is that you can open it: edit a dotfile in your own editor, read it
with `grep`, put it under version control if you want to. A volume you have to
`podman cp` into is a worse version of the problem it solves.

**Why `:z` and not `:Z`.** Two workspaces of one environment can run at the
same time, and `:Z` relabels the directory with a *private* SELinux category
belonging to one container. The second launch would relabel it again and cut the
first container off from its own home, mid-run. `z` is the shared label, which
is the correct answer for a directory two containers may legitimately hold at
once -- and it is the one option here that is not a preference.

**Seeding is a copy out of the built image, once.** A home mounted over the
image's hides the `.bashrc`, the `.profile` and anything else the base put
there, so a fresh persistent home is a container with no shell configuration at
all. `Seed from the image` runs the environment's own image once and copies
`/home/<user>/.` out of it -- with `--userns=keep-id`, so the files land owned
by you and are editable. It is offered **only into an empty directory**: that
emptiness is the whole safety here, which is why the button is disabled rather
than asking you to confirm. There is nothing to overwrite, so there is nothing
to warn about.

What that costs, stated plainly: **a rebuild's new dotfiles never appear**. The
seed is a one-time copy, not a sync, and once the directory has something in it
devpods will not touch it again. If you change the base image and want its home
again, empty the directory yourself and seed it a second time. The alternative
-- devpods reconciling a home against an image on every build -- is devpods
deciding which of your files are yours, and it would get that wrong.

The credential mounts nest **inside** the home, and they still win. devpods
puts the home mount in front of them on the command line, so a runtime that
mounts in the order it is given binds `/home/<user>` first and
`/home/<user>/.claude` on top of it; podman sorting by destination depth is a
second reason rather than the one being relied on. Turning the home on does not
change where your tokens come from.

What the nesting *does* cost is visible in the directory: the runtime creates a
missing bind destination before it mounts it, and that destination is inside a
read-write bind mount of your own directory. So one launch leaves an empty
`.claude/` and `.gemini/` in `<env>/home/` -- and an empty `.ssh/` and `.npm/`
if you use mounts like the ones in the shipped example -- and `--rm` does not
take them away again. They are harmless, and devpods knows about them: the card
reports what is in the directory, but the seed asks a different question,
"is there anything here that is not an empty directory", because a gate that
counted mountpoints would refuse the seed on every environment that had ever
been launched. Seed once, or never.

Making the directory is not what turns the home on, and turning the home off
does not remove the directory. The answer is the key in `devpods.toml`; the
directory is just a directory, and taking files away is never a side effect of
a toggle.

## The agent

devpods can build an environment from a few screens of answers and hand one
file to `$EDITOR`. What it could not do is help you *decide* what belongs in a
recipe. The **Agent** row is a session of Claude Code with every environment's
Containerfile mounted, and the wizard's **create with AI** route is the same
session with a new environment as its subject.

**It is an environment like any other, and that is the whole design.**
`devpods-agent` is a directory under your containers root with a Containerfile
and a `devpods.toml`, created on demand from the Agent page. So Build, Images,
the Statistics count and Reclaim all act on it with no code that knows it is
special. Its name is refused everywhere you could type it and shown as
`devpods' own` in the Containerfile page's list.

**But it is restricted to its answers and a rebuild.** devpods writes the whole
recipe: the generated block on a **fixed base** (`debian:trixie-slim`, whatever
`devpods.toml` says, because the tail is written against it), then node and
`npm install -g @anthropic-ai/claude-code`, taking root for both and switching
back, because the block leaves you unprivileged. What you can change is the
container user and the extra apt packages, in **Edit answers…** on the
Containerfile page, where the base is shown and not offered. That page has no
editor door, no Edit and no Adopt for it; if the file on disk is not devpods'
recipe it says it is out of date and offers **Re-render**. A build on the Agent
page writes devpods' recipe over whatever is there before it runs, which is also
how an existing environment picks up a newer tail. It is left off the pages
whose controls would not reach it: Launch (a session is its only way in), Mounts
(a session's mounts are fixed, and it keeps no persistent home), and Choose
environment (a session proposing devpods' own recipe would propose nothing, and
a drop for it is shown and never applicable).

**Node comes from nodejs.org, not from apt, and the first build is why.**
Debian trixie ships node 20.19.2 and the CLI declares `engines: node >=22`, so
apt's node installs it with an `EBADENGINE` warning and then runs it on a
runtime its own package says is unsupported -- a build that succeeds and an
image that may not work. The tail pins the **major** and lets the patch float
(`https://nodejs.org/dist/latest-v24.x`), checks the tarball against the
checksum published beside it, and unpacks it into `/usr/local`, so a rebuild
picks up that line's security releases the way `--pull=newer` picks up a base
image. `curl` and `ca-certificates` come from the packages every devpods block
installs, which is the one thing this recipe needs from the half above it.
The `npm install` names the package twice -- once as
`--allow-scripts`, because the published wrapper ships a 500-byte placeholder
where the binary goes and the package's own postinstall is what replaces it
with the native one. npm 11 runs that script and warns that it is not covered
by an allow-list; a version that enforced the warning would leave the
placeholder behind, and the placeholder exits 1 saying the binary is not
installed. The build then runs `claude --version` by the bare name, which is
the name the session hands the container: the image exists to run one program,
so a build that cannot run it should fail where you are already reading a log.

Node pulls a wide tree, so this image is much larger than a normal devpods
environment and the build needs the network; a failure lands in the build log,
which is what the log is for -- and **Copy log** puts the whole of it on the
clipboard, including the lines too wide or too far back to be on screen.

**The environment roots are mounted read-only, and the drop is the one
writable place.** A session sees every recipe at `/envs` and can write exactly
one place: `/out`, which is `<root>/devpods-agent/out` on the host -- beside
that environment's `workspaces/`, next to the recipe it belongs to -- and is
also the session's working directory. The session sees it twice, read-only
under `/envs` and writable at `/out`; the `/out` mount's `:z` relabels only
`out/`, which holds no workspace, so the SELinux note below does not apply to
it. `devpods-agent`'s build context now includes `out/`, which costs nothing
because its recipe copies nothing from the context; a persistent `home/` is
already in the same position. Before this, the drop was
`~/.local/share/devpods/agent/out`. devpods does not move it and no longer
reads it: move what you want to keep into the new folder by hand. So the agent *proposes* and you *apply*: every
write to an environment still goes through `DiscoveryService`, which backs the
old file up, refuses a file whose markers are not a single pair, and re-renders
devpods' own block from `devpods.toml`. A revision cannot change the base
image, the packages or the uid mapping by writing a different `FROM` into the
region devpods owns -- whatever it writes between the markers is replaced.

**The drop contract is one filename in one place.** A session writes
`/out/<environment>/Containerfile`; nothing else in `/out` is read, the
directories already there are the only environments it may write for. The
**Dropped files** section of the Agent page is always there -- also with an
empty drop, and also without podman, because the files are on disk either way --
and lists every file in the drop at any depth, with its size, when it changed,
and for a revision whether it can be applied. Four buttons act on the
highlighted row: **Edit** hands it to `$EDITOR` the way the Containerfile page
does; **Make…** asks for a path inside the drop (it suggests
`<chosen environment>/Containerfile`), makes it empty and opens it; **Trash**
moves it to the desktop trash after one confirmation, through `gio trash` when
GLib is installed and otherwise by writing the freedesktop.org home trash
(`~/.local/share/Trash`) itself, `.trashinfo` included, so a file manager can
restore it; and **Apply to the environment**, offered only on a revision that
can be applied, is one press per environment with a confirmation that names
the backup and the re-render. A revision whose
directory name is not an environment here is **shown and not applied**: that
name is the agent's only way of saying who a revision is for, and a typo in it
must not land somewhere.

**Choose environment** is a drop-down of the environments under the root,
devpods' own excepted, starting on the one the other pages are pointed at. A session for an
environment that does not exist yet starts from the wizard's **create with AI**
route instead.

**The brief is a `CLAUDE.md` in the drop**, which is what Claude Code ingests
as memory for its working directory -- so the harness is a file the agent reads
rather than a prompt devpods assembles. It is rewritten before every session,
because a brief left over from the last one is a session told to work on the
wrong thing. It says where things are, the one output path, which half of the
file is devpods' (with the block quoted verbatim), the two rules that break a
build, and the one thing a capable agent will otherwise assume its way past:

**there is no podman in that container, so the agent cannot build or test what
it writes.** That is deliberate -- mounting the socket would hand an agent the
ability to build and run arbitrary images on your machine -- and it is the
weakest part of the feature rather than a flaw in it. The loop is: write, exit,
build on the Launch page, and start another session if it failed. The brief
says so explicitly, because an agent that is not told will claim it verified a
recipe it never ran.

**The session suspends devpods rather than streaming into a page.** What is on
the other end is an interactive program that wants the terminal, so devpods
steps aside -- `app.suspend()`, the same door `$EDITOR` goes through -- and
reads the drop when it comes back. Not `os.execvp`: devpods has to still be
running afterwards to read what the session wrote, which is why the session is
not a `LaunchPlan` and cannot become one. `~/.claude` is mounted writable, and
created if it is absent, so a sign-in inside the session is kept; `~/.claude.json`
beside it is mounted only when you already have one, because `podman run -v`
creates a missing source as a *directory* and the CLI wants a file.

**There is no `--dangerously-skip-permissions`.** The session is interactive
and those prompts are yours to answer inside it.

**One SELinux note.** `/envs` is mounted `ro` with no relabel, which is against
this repo's own house style, and the reason is that `:z` relabels the source
**recursively** to the shared label while every workspace launch mounts `:Z` --
a private category. Relabelling the containers root shared would strip that
category from every workspace under it and could cut off a container running on
one, mid-run. So on an enforcing box a session may be denied reads instead.
That is the right way round: a session that cannot read is recoverable, and
somebody's broken workspace is not.

**What the suite cannot reach**, and what therefore has to be tried by hand on
a box with podman: the session itself. `run_session` is patched autouse for
every test -- unpatched it would suspend the test runner and hand its terminal
to a container -- and the headless driver cannot suspend at all. So the argv,
the brief, the drop reader, the refusals and both routes are tested, and
`app.suspend()` behaving from inside the wizard's modal is not.

## How it is put together

Four rows in the left column: `Environments`, holding `Launch`,
`Containerfile`, `Mounts`; `Images`, holding `Local`, `Registry`, `Reclaim`;
`Statistics`, holding one page; and `Agent`, holding one page. `ui/navigation.py`
is a string table and
`register_domain` / `register_subcat` are the only way a page arrives, so each
of those rows is a table entry plus a view module and nothing else. `Statistics`
and `Agent` share their ids with their own single pages under rule 2 in that
file, which is what
lets `nav('stats')` mean the page without inventing a second name for it, and
`resolve_domain_and_subcat` answers for a domain by its first page — which is
why a single-page domain draws no pill row.

`Agent` is a row of its own rather than a fourth pill under `Environments`, and
that is a judgement about subject rather than about count: `Environments`' own
subtitle is "Pick a workspace and land in it", and the Agent page is about the
agent's environment and the drop. Five existing navigation tests then cover it
for free — that a row leads to a page that exists, is reachable from the menu,
declares only services the app has, has exactly one number key in menu order,
and opens.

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

**A card says one line, and this file says why.** Every hint and warning in the
interface is one short sentence: what the card is, or what is wrong with it.
None of them explains itself any more. That is a measured rule and not a habit
-- `test_a_card_says_its_one_line_and_leaves_the_rest_to_the_readme` reads every
hint out of the source, follows the module constants and the `.format()`
templates a page writes them as, and refuses one over a hundred characters; the
longest left is 91. A hundred rather than eighty because the limit is on the
source, and a hint is read at the width devpods is actually used at: at eighty
columns a hundred characters is already two rows, and three rows of reasoning
above a control push the control itself under the fold. The paragraphs that used
to be on the cards are in this file, where somebody who wants to understand the
program is already reading -- what an environment is, why `/workspace` is
mounted by every launch, what Reclaimable means, why a mount devpods cannot
expand is left out, what the markers in a Containerfile are for.

A **confirm dialog is not a card** and the rule stops at its edge. A window
whose entire job is the sentence before something destructive has the room for
it, and that is where the detail a card gives up is allowed to live: `Remove
<image>?` still says that the layers another image shares are not freed, and
`Stop <container>?` still says that the run used `--rm` so there is nothing to
come back to. The scan knows the difference because it looks for the classes a
card's hint is drawn with, not for long strings.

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
is the one case this page could not fix at all before the editor was in it. The escape from a
refusal cannot itself be a restricted editor, so the page keeps a second door --
and that door now leads **out of devpods**. `Open in <editor>` suspends the
interface, runs `$VISUAL` or `$EDITOR` on the file in the terminal devpods was
started from, and re-reads the file when it exits. It replaced a window with a
`TextArea` in it, which was devpods reading the whole file, handing it to a
widget and writing it back -- three chances to lose a byte, in service of being
a worse editor than the one the reader already has.

It is `$EDITOR` and not `xdg-open`, which was the shape first asked for. devpods
is a terminal program: the editor its reader has chosen is almost always a
terminal editor, and a desktop handler on a box with no desktop -- a server, a
tty, an ssh session, which is where development containers live -- opens nothing
and reports nothing. The failure mode of a headless `xdg-open` is silence. One
path that always works beats two paths where the second one is quiet.

The command is resolved as a **question before it is an act**: `$VISUAL` then
`$EDITOR` (the POSIX order -- a file is a full-screen job), honoured as written
so `EDITOR="code -w"` keeps its flag and only `code` has to be on PATH, then
`sensible-editor`, `editor`, `nano`, `vi`. A variable naming something that is
not there is a **named reason** -- `$EDITOR is set to mcedit, which is not on
PATH` -- and never a quiet fall through to `nano`, because the person who set it
is the only one who can fix it. The button says which editor it will start, and
on a box with none it still draws, says `Open in an editor`, and names `$EDITOR`
when pressed: this is the one page that owns a refusal, and a door that vanishes
exactly when it is needed is worse than a door that explains itself.

**The editor is as tall as the terminal allows.** It was a fixed fourteen rows,
and fourteen was wrong in both directions: on a 46-row terminal with three
environments the last lines of the file were below the fold, and on a tall one
there were blank rows under the card that the page refused to use. It is a
fraction now -- of the card, which is a fraction of the page -- so every row the
terminal gains is a row of the file, and the buttons stay above it because the
file runs to the card's bottom edge by construction.

The one number left is the card's **minimum of twenty rows**, and it is on the
card rather than on the editor because a fraction does not grow for its
contents: an editor with a minimum of its own was simply drawn outside a card
too short to hold it. One level up, the body outgrows the viewport instead, the
page offers a scrollbar, and the editor is whatever is left inside a card that
is all there -- six rows of file at 80x24, which is small, but it is the file.
The body is what makes that possible, and it is spelt `height: auto` with
`min-height: 100%` rather than `height: 1fr`: a body clamped to the viewport
clips, because the view's virtual size is then the body's own region and no
scrollbar ever appears.

**The base image is a list, not a field.** `base` was free text whose only
validation was "empty means the default", so `alpine:3.20` saved cleanly,
rendered a block and failed on that block's first `RUN`. The generated block is
apt from end to end -- `DEBIAN_FRONTEND`, `apt-get install
--no-install-recommends`, a cleared `/var/lib/apt/lists` -- the four names it
installs whatever you answer are Debian package names (`ca-certificates`,
`curl`, `git`, `less`) and so is everything the reader adds, and the container
user is made with `groupadd` and `useradd -s /bin/bash`. None of that is a preference, it is the template; and nothing about
an image reference says whether the template fits it.
`registry.example.com/team/debian-base:1` is apt and `org/alpine-python` is
not, and neither reference says which. So the honest unit is not "a distro
devpods supports" but **a base devpods has a template for**, which is a list:
`SUPPORTED_BASES`.

Two entries, both Debian: `debian:trixie-slim`, the default, and
`debian:bookworm-slim`. The second is not padding. With one entry the only
choice *is* the default, and "the base you picked is the base that was written"
cannot be asserted at all -- every round trip passes whether the write works or
not -- so a list of one is a list nothing can measure. What an entry has to
earn is narrow: apt, `shadow`'s `useradd`, `/bin/bash`, and **uid 1000 free**,
because the block's `useradd` is unguarded and a base that already ships a user
at 1000 fails the build on it. That last rule is why `ubuntu:24.04` is not on
the list, convenient as it would be: noble's own image ships an `ubuntu` user
at uid 1000. A second *family* -- Alpine, Fedora -- is not a row either. It is
a second template and a second package table, and this constant turns into a
record of templates on the day one exists.

The two `Select`s keep Textual's own key handling, and that is a premise that
expired before it shipped. Both were first given `type_to_search=False`, on the
reasoning that a focused list would eat keys belonging to the fields under it.
A collapsed `Select` binds `enter`, `space` and the arrows and nothing else --
`type_to_search` is the overlay's, and the overlay is open only while somebody
is looking at the list -- so the argument's whole effect was to take type-ahead
away from the one moment it helps. It was deleted rather than measured: a
mutant can only be planted on a line that does something.

What they do not keep is how Textual draws them. A `Select` is **three rules**
in `devpods.tcss` -- the width, the resting border and the focused one -- and
without them the base question is a full-width box with a heavier edge than
anything else on the card, twice as wide as the two fields under it and
starting in a different column. One question that looks like a different kind
of question. Both of the border rules are there because the app's stylesheet
outranks a widget's `DEFAULT_CSS` in both directions: it is what lets the
resting border be `round`, and it is why dropping the focused rule would not
hand the control back to Textual but simply leave a focused list looking
unfocused.

Both writers draw the list and neither draws a box: the wizard and the answers
window. **An environment devpods did not make can still name anything**, and
what it names is kept: its base is offered as a row of its own labelled `(in
this file)`, and saving the window leaves it exactly as it was. Rewriting it to
the default the moment somebody opened the answers would change a build nobody
asked to change, and the reader would find out when the image was rebuilt. The
page says what it costs rather than the window alone, beside the warning about
a `FROM` of their own and for the same reason -- the page is what is read
first, and the window may never be opened: `alpine:3.20 is not a base devpods
renders for; the block installs with apt.` `render` itself is not gated. It
renders whatever the file says, because a page that cannot draw an environment
it did not make is worse than a page with a warning on it.

**Tool sets are gone, and the package field is the only way to ask.** There
were four of them -- `build`, `python`, `node`, `search` -- drawn as chips on
the answers card, each a named bundle of Debian package names, and beside them
a field called `Extra apt packages`. Two controls, one question: both ended up
in the same `RUN`, in the same `apt-get install` line, and nothing on the card
said which one a package belonged in. `python` was `python3`, `python3-pip`,
`python3-venv` -- three names a reader who wanted them could type, and four
names they could not see without reading the source. A set is a default
somebody else chose, and the only thing it saves is typing; what it costs is a
second vocabulary for the same answer, a warning for a set name that no longer
exists, and a card where the obvious control is the wrong one.

A file that still names them is **read as the packages they stood for**, not
ignored and not refused. `RETIRED_TOOL_SETS` in `core/config.py` is the four
lists, kept as a read-only record: nothing offers them, nothing writes them,
and `expand_retired_tool_sets` folds a `tools` key into `apt_packages` as the
document is read. The order is the contract. `packages_for` put the sets'
packages in front of the file's own list, so the expansion does too, and a
`devpods.toml` written before this round renders the **same block** after it --
byte for byte, not merely the same packages. A silent migration that reorders
an `apt-get` line is a diff in every environment and a rebuild nobody asked
for. A name that was never a set installed nothing before and is dropped now
rather than becoming a package name of its own, a package a set named and the
file also listed is installed once, and `tools = 5` is a key left alone instead
of a crash with an environment behind it. The key itself stays on disk until
something saves the environment, and then it is gone, because there is no
writer left that could put it back.

The field takes **the width of the window**, with its label above it rather
than beside it, and the two questions with fixed answers -- the base list and
the container user -- keep the capped column. That is not decoration: a package
list is as long as a toolchain, and in a 36-column box the beginning of it
scrolls out of sight while the end is still being typed. It stays **one line**
rather than growing into a text area, which was the other half of the ask and
was withdrawn deliberately: the answer is comma separated, so a taller box
holds the same list while costing the window rows that an 80x24 terminal does
not have to spare. What is under it is the count -- `6 apt package(s) in the
generated block.` in the answers window, the full list on the wizard's step --
and it answers the keystroke rather than the save, because it is the only
consequence of the field that is visible without closing the window.

One rename came with them: `.tool-chip` is `.chip`, and there is a single chip
left in the program -- the wizard's `mount credentials` toggle. A class named
after the four controls it no longer styles is the kind of name that gets
copied.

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
form a window: the answers (`ui/dialogs/answers.py`) and a mount's three fields
(`ui/dialogs/mount.py`, which holds both of its own refusals -- a mount with one
end, and a target podman would read as a named volume -- because they are
reasons the fields are wrong rather than reasons the write failed, and the
fields still exist to be corrected). `ui/dialogs/raw_file.py` is gone: the whole
file is the reader's own editor's job now, and nothing in devpods reads or writes
a Containerfile end to end.

**That mount window does both acts.** `Edit highlighted…` opens it on the mount
under the cursor with the three fields already filled, the title saying `Edit
the mount in <env>` and the button saying `Save`; adding opens the same window
empty. Two windows would have been two places to get a refusal wrong, and the
alternative to editing at all was what it used to be -- remove the row and type
all three answers again to change one character of one of them. What the window
does not ask about it does not take away: the three answers are merged into the
mount that was opened, so a `label` somebody wrote into `devpods.toml` by hand
survives an edit, and the expansions `read_spec` filled in are cleared because
they are about to be computed again from a source that may have changed. An edit
that changed nothing writes nothing, since a rewritten toml is a changed mtime
and a notification about a change nobody made.
Section counts: Containerfile five or six down to two, Mounts four to three,
Local three to two.

One widget is shared rather than copied. `ui/widgets/stream_log.py` is the
`podman` command that takes minutes and has to stay readable while it runs: the
Launch page's two builds, the Registry page's pull and the Agent page's
image build. It was two copies of the same twenty lines until the
third call site arrived, which is where `views/registry.py` had said it would
be extracted. What it owns is the awkward part rather than the reading: a
rebuild throws the `RichLog` away with the rest of the body, so the lines live
on the helper and are replayed into the new widget, and a line arriving from
the worker thread between the old widget going and the new one arriving has to
be allowed to find nothing. It holds the one thread in the package, for the one
reason given in `services/engine.py`: every other read here costs milliseconds.

What it does not own is how it looks. The page passes the id of the `RichLog` to
write into, and one rule in `ui/styles/devpods.tcss` names all four ids,
because four declarations is how four mountings of one widget come to look
different. So a fourth call site needs a line in the stylesheet as well as a
`StreamLog`: without it the pane has no height, Textual sizes it to its
content, and the card grows line by line through a build until it has pushed
the rest of the page off the bottom -- with nothing raised and no query failing.
`test_every_log_pane_the_views_mount_is_styled` is the assertion that the two
lists agree, in the same shape as the menu-against-pages tests beside it.

The same split is why **Copy log** is a rule and not a button. Copying belongs
to the helper -- it is taken from the remembered lines, not from the `RichLog`,
which does not wrap and so holds only what fits the card -- but the button
itself is drawn by each page, beside that page's Cancel. Four cards is four
chances to be the one without it, and nothing fails when a page is: the log is
still there and still scrolls, and you find out by reaching for a button that
was on the page you used last. `test_every_log_card_offers_to_copy_what_is_in_it`
is the sibling assertion, and it checks the branch as well as the button,
because a button with no branch is silent when pressed. The copy itself is
OSC 52, which is the terminal's business: kitty allows clipboard writes by
default, a terminal that refuses says nothing back, and the notification
therefore reports the line count it sent rather than a success it cannot see.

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
environment section's actions row; Statistics has no such section, so its door is
the empty-state card's alone.

Two modules are deliberate **copies** of settuings' rather than imports —
`services/lazy.py` and `ui/layouts.py` — because devpods installs into its own
virtualenv and the repo's rule is that each package stands alone. Both say so
in their docstring, and a fix belongs in both copies.

`legacy/` is the 0.1.0 bash devpods and its example config. It is dead code,
kept for one purpose: the installer compares `~/Programs/devpods` against it to
decide whether the old install is devpods' to remove.
