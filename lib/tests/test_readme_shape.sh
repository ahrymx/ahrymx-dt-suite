#!/usr/bin/env bash
#
# Conformance: all six READMEs answer the same questions in the same order.
#
# Six packages written at six different times had six different shapes: one
# opened with Features, one with Overview, one with Architecture; three called
# installation "Installation", "Quick Start & Installation" and "Installation &
# Usage"; two never said what they place and one said it wrongly. Nothing was
# missing so much as unfindable -- if you want to know what a package will do to
# your machine, you had to read the whole file to find out whether it said.
#
# The shape, which this enforces:
#
#   # <title>
#   ## What it is        ## Dependencies
#   ## Install           ## Uninstall
#   ## Flags             ## Tests
#   ## What it places
#
# In that order, as the first seven level-2 headings. Whatever else a package
# wants to say -- keys, presets, architecture, window manager rules -- follows
# after, under its own headings and in its own voice. The spine is the contract;
# the content stays each package's own.
#
# Three of the sections are also checked against the code rather than for mere
# presence, because those are the ones that go stale silently:
#
#   - Flags must name every flag `install.sh --help` names
#   - Uninstall must name the arguments package.meta uninstalls with
#   - Tests must name check.sh, and package.meta's test command if it has one
#
# Mutants run, with the number of checks each turns red. Every one of these is a
# change somebody would make by accident, and none of them is visible in a diff
# of the code:
#
#   4  rename a spine heading ("## Flags" -> "## Options")
#   1  move a package's own section in front of Install
#   1  empty a spine section, leaving the heading
#   1  add an installer flag and not document it
#   1  stop naming, under Uninstall, the arguments package.meta removes with
#   1  paraphrase the test command instead of giving it
#   1  list what a package places without pointing at --payload
#   1  add a second level-1 heading
#   1  use a spine heading twice
#   1  drop the independence contract from the root README
#   1  drop a package's row from the root README's table
#
# The last one is why that check reads the table rather than grepping the file:
# four of the six names also appear in prose about something else, so a plain
# grep passed for a package the table had never listed.
#
# Deliberately no `set -e`: every check runs.

# shellcheck disable=SC2154  # META_* come from meta_load's eval

set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd -- "$HERE/../.." && pwd)"

# shellcheck source-path=SCRIPTDIR/../..
# shellcheck source=lib/common.sh
. "$REPO/lib/common.sh"
# shellcheck source=lib/meta.sh
. "$REPO/lib/meta.sh"

META_PACKAGES="$REPO/packages"

PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); }
no() {
    FAIL=$((FAIL + 1))
    printf 'FAIL: %s\n' "$1" >&2
    [ $# -lt 3 ] || printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
}
is() { if [ "$2" = "$3" ]; then ok; else no "$1" "$2" "$3"; fi; }

SCRATCH="$(mktemp -d)"
trap 'rm -rf "$SCRATCH"' EXIT

# The spine, in order.
SPINE=("What it is" "Install" "Flags" "What it places" "Dependencies" "Uninstall" "Tests")

# All level-2 headings, in document order, with the "## " stripped.
headings() { sed -n 's/^## //p' -- "$1"; }

# How many level-1 headings the file has, ignoring fenced code blocks.
titles() {
    awk '
        /^```/ { fence = !fence; next }
        !fence && /^# / { n++ }
        END { print n + 0 }
    ' "$1"
}

# One section's body: everything after its heading, up to the next level-2
# heading. awk rather than sed, because the section name can contain anything.
section() {  # section FILE NAME
    awk -v want="## $2" '
        $0 == want { inside = 1; next }
        inside && /^## / { exit }
        inside { print }
    ' "$1"
}

# Every flag-looking word in a blob of text. The leading boundary keeps a
# mid-word dash (wf-record-yad, --opt=VALUE) from being read as a flag, and the
# trailing cut at "=" means --target=DIR and --target are the same flag.
flags_in() {
    grep -oE '(^|[^A-Za-z0-9=_-])--?[A-Za-z][A-Za-z0-9-]*' <<< "$1" \
        | sed -E 's/^[^-]*//' \
        | sort -u
}

mapfile -t PACKAGES < <(meta_list)
is "there are packages to test" 1 "$([ "${#PACKAGES[@]}" -gt 0 ] && echo 1 || echo 0)"

for pkg in "${PACKAGES[@]}"; do
    dir="$REPO/packages/$pkg"
    readme="$dir/README.md"

    if [ -s "$readme" ]; then ok
    else no "$pkg: README.md exists and is not empty" "present" "missing or empty"; continue; fi

    if ! meta_load "$dir" >/dev/null 2>&1; then
        no "$pkg: package.meta parses" "parses" "does not"; continue
    fi

    #==========================================================================
    # The title, then the spine
    #==========================================================================

    # Exactly one level-1 heading, and it is the first line: a README that
    # opens with a section has nothing to tell you what you are reading. Fenced
    # blocks are skipped, or every `# comment` in a bash example would count.
    is "$pkg: one level-1 heading" 1 "$(titles "$readme")"
    case "$(head -1 -- "$readme")" in
        '# '*) ok ;;
        *)     no "$pkg: README starts with its title" "# ..." "$(head -1 -- "$readme")" ;;
    esac

    mapfile -t HEADS < <(headings "$readme")

    for want in "${SPINE[@]}"; do
        n=0
        for h in ${HEADS[@]+"${HEADS[@]}"}; do
            [ "$h" = "$want" ] && n=$((n + 1))
        done
        is "$pkg: '## $want' appears exactly once" 1 "$n"
    done

    # The first seven headings ARE the spine, in order. Checking the prefix
    # rather than filtering for the spine's names is what forbids a package
    # putting its own section in front of Install.
    got=""
    for i in 0 1 2 3 4 5 6; do
        got="$got${HEADS[i]-<missing>}|"
    done
    want_s=""
    for h in "${SPINE[@]}"; do want_s="$want_s$h|"; done
    is "$pkg: the first seven sections are the spine, in order" "$want_s" "$got"

    # Every spine section says something. An empty one passes a heading check
    # and tells the reader nothing, which is the failure this whole file exists
    # to prevent.
    for want in "${SPINE[@]}"; do
        body="$(section "$readme" "$want" | grep -cvE '^[[:space:]]*$')"
        if [ "$body" -gt 0 ]; then ok
        else no "$pkg: '## $want' has a body" "some text" "empty"; fi
    done

    #==========================================================================
    # Flags, against install.sh --help
    #==========================================================================

    help_out="$( cd "$dir" && HOME="$SCRATCH/home" bash install.sh --help 2>&1 )"
    mapfile -t help_flags < <(flags_in "$help_out")
    readme_flags="$(flags_in "$(section "$readme" "Flags")")"

    # Non-vacuity: a package whose help names two flags would make the
    # comparison below meaningless. Six installers, each with at least six.
    if [ "${#help_flags[@]}" -ge 6 ]; then ok
    else no "$pkg: --help names enough flags to compare" ">= 6" "${#help_flags[@]}"; fi

    missing=""
    for f in ${help_flags[@]+"${help_flags[@]}"}; do
        grep -qx -- "$f" <<< "$readme_flags" || missing="$missing $f"
    done
    if [ -z "$missing" ]; then ok
    else no "$pkg: the Flags section names every flag --help does" \
            "all of them" "missing:$missing"; fi

    #==========================================================================
    # Uninstall and Tests, against package.meta
    #==========================================================================

    # package.meta uninstalls with these arguments; the README has to tell a
    # reader the same ones, or the documented removal is not the one bootstrap
    # performs.
    un="$(section "$readme" "Uninstall")"
    for arg in ${META_uninstall_args:-}; do
        case "$arg" in
            -*) if grep -qF -- "$arg" <<< "$un"; then ok
                else no "$pkg: Uninstall names $arg, which package.meta uninstalls with" \
                        "$arg" "not mentioned"; fi ;;
        esac
    done

    tests="$(section "$readme" "Tests")"
    if grep -qF 'check.sh' <<< "$tests"; then ok
    else no "$pkg: Tests names check.sh" "check.sh" "not mentioned"; fi

    # A package with a test suite has to say how to run it, and say it the way
    # package.meta does -- the whole command, verbatim, so a reader running what
    # the README shows runs what ./check runs. Nothing stops a package
    # mentioning a shorter alias as well (`make test`); this is about the one
    # that has to be there.
    if [ -n "${META_test:-}" ]; then
        if grep -qF -- "$META_test" <<< "$tests"; then ok
        else no "$pkg: Tests gives package.meta's test command verbatim" \
                "$META_test" "not in the Tests section"; fi
    fi

    #==========================================================================
    # What it places, which must point at the one declaration
    #==========================================================================

    # Prose goes stale; --payload cannot, because install, uninstall and
    # --status all read the same rows. Every package has to hand the reader
    # that command rather than only a list.
    if grep -qF -- '--payload' <<< "$(section "$readme" "What it places")"; then ok
    else no "$pkg: 'What it places' points at --payload" "--payload" "not mentioned"; fi
done

#==============================================================================
# The root README is the other half: it has to name every package
#==============================================================================

root="$REPO/README.md"

# A row in the "What is in it" table, not a mention anywhere in the file: half
# these names turn up in prose about something else ("devpods' PATH line"), so a
# plain grep would pass for a package the table never listed.
for pkg in "${PACKAGES[@]}"; do
    if grep -qE "^\| \`$pkg\`" "$root"; then ok
    else no "the root README's package table has a row for $pkg" \
            "| \`$pkg\` | ..." "no row"; fi
done

# And it has to say what independent means, since that is the claim the whole
# per-package shape rests on.
for phrase in "Independent" "lib/common.sh"; do
    if grep -qF -- "$phrase" "$root"; then ok
    else no "the root README says '$phrase'" "$phrase" "not mentioned"; fi
done

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
