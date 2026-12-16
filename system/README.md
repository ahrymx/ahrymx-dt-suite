# `system/` — the scope that needs root

Nothing is in here yet. This file is the contract the first package in it has
to hold, written down before there is one so that it is a decision rather than
whatever the first installer happened to do.

A package belongs in `system/` when it writes outside the user's home: `/etc`,
a systemd unit, an apt repository, packages installed with the package
manager. `ahrymx.sway-session` (a compositor session) and `ahrymx.nftables`
(a firewall ruleset plus its unit) are the two this repo is shaped for.

## What is the same as everywhere else

- **`package.meta`**, same keys, and `name:` equal to the directory name, in
  the `<subdomain>.<subject>` form the whole repo uses.
- **`--dry-run` and `--status`.** Both are required, and `--dry-run` must print
  the privileged commands rather than run them. A privileged step you cannot
  preview is one you have to trust blind, which is the whole reason
  `--install-deps` is opt-in.
- **One payload declaration**, from which install and `--status` are derived.
- **The one promise every installer here makes: it does not delete anything it
  did not create.** This one matters *more* under root, not less.
- **The seven-section README shape.**

## What is different, and why

- **No `--uninstall`.** A system package declares itself irreversible and does
  not offer the flag. "I installed a compositor and 40 apt packages" has no
  honest inverse, and a flag that removed some of it would be worse than one
  that removes none. `uninstall-args:` is therefore left out of
  `package.meta`, and `bootstrap --uninstall` skips the package with a message
  instead of pretending.
- **Copy only, never `--link`.** `lib/common.sh` proves ownership by asking
  whether a destination is a symlink into the checkout. A symlink from `/etc`
  into a user-writable checkout would mean root reads a path the user can
  rewrite, so the install must copy and ownership must rest on the `gen`
  kind's marker test instead.
- **`sudo` per command, never a privileged whole script.** `bootstrap` calls
  `sudo -v` once, up front, so the password is asked for at a predictable
  moment; the installer then calls `sudo` on the individual commands that need
  it. Re-execing the whole of bootstrap under sudo would run the `home` scope
  as root and leave root-owned files in a home directory — which `bootstrap`
  refuses outright, see `refuse_root_for_user_scopes`.

## Not enforced yet

The conformance tests check the population of each scope, and this one is
empty, so the three rules above are documented and not yet tested. Enforcing
them now would mean a test that passes because it examines nothing — which
measures the same whether the rule holds or not. The test goes in with the
first package.
