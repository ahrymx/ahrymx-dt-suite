"""Test fixtures for rsynctui."""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

import pytest

FAKE_RSYNC_SCRIPT = """#!/usr/bin/env python3
import os
import shutil
import sys

args = sys.argv[1:]
dry_run = "--dry-run" in args or "-n" in args
delete = "--delete" in args
progress2 = "--info=progress2" in args

# Positional arguments (last two non-flag arguments)
positionals = []
skip_next = False
for a in args:
    if skip_next:
        skip_next = False
        continue
    if a in ("-e",):
        skip_next = True
        continue
    if a.startswith("-"):
        continue
    positionals.append(a)

if len(positionals) < 2:
    sys.stderr.write("rsync error: syntax or usage error (code 1)\\n")
    sys.exit(1)

src = positionals[-2]
dst = positionals[-1]

if not os.path.exists(src):
    sys.stderr.write(f"rsync: link_stat {src!r} failed: No such file or directory (2)\\n")
    sys.exit(23)

os.makedirs(dst, exist_ok=True)

src_files = {}
for root, dirs, files in os.walk(src):
    rel_root = os.path.relpath(root, src)
    for f in sorted(files):
        rel = f if rel_root == "." else os.path.join(rel_root, f)
        src_files[rel] = os.path.join(root, f)

dst_files = {}
for root, dirs, files in os.walk(dst):
    rel_root = os.path.relpath(root, dst)
    for f in sorted(files):
        rel = f if rel_root == "." else os.path.join(rel_root, f)
        dst_files[rel] = os.path.join(root, f)

transferred_bytes = 0
transferred_files = 0

if delete:
    for rel, dpath in sorted(dst_files.items()):
        if rel not in src_files:
            sys.stdout.write(f"*deleting   {rel}\\n")
            if not dry_run:
                os.remove(dpath)

total_count = max(1, len(src_files))
for idx, (rel, spath) in enumerate(sorted(src_files.items()), 1):
    dpath = os.path.join(dst, rel)
    sz = os.path.getsize(spath)
    if rel not in dst_files:
        sys.stdout.write(f">f+++++++++ {rel}\\n")
        transferred_bytes += sz
        transferred_files += 1
        if not dry_run:
            os.makedirs(os.path.dirname(dpath), exist_ok=True)
            shutil.copy2(spath, dpath)
    else:
        with open(spath, "rb") as f1, open(dpath, "rb") as f2:
            same = f1.read() == f2.read()
        if not same:
            sys.stdout.write(f">f.st...... {rel}\\n")
            transferred_bytes += sz
            transferred_files += 1
            if not dry_run:
                shutil.copy2(spath, dpath)
    if progress2 and not dry_run:
        pct = int((idx * 100) / total_count)
        rem = total_count - idx
        sys.stdout.write(
            f"  {transferred_bytes:,}  {pct}%   12.50MB/s    0:00:01 (xfr#{transferred_files}, to-chk={rem}/{total_count})\\r"
        )
        sys.stdout.flush()

sys.stdout.write(f"\\nNumber of files: {len(src_files)}\\n")
sys.stdout.write(f"Number of regular files transferred: {transferred_files}\\n")
sys.stdout.write(f"Total transferred file size: {transferred_bytes:,} bytes\\n")
sys.exit(0)
"""


@pytest.fixture(autouse=True)
def isolated_config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ensure no test ever reads or writes the real ~/.config/ahrymx.rsynctui."""
    cfg = tmp_path / "rsynctui_config"
    monkeypatch.setenv("RSYNCTUI_CONFIG_DIR", str(cfg))

    if shutil.which("rsync") is None:
        bin_dir = tmp_path / "fake_bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        rsync_bin = bin_dir / "rsync"
        rsync_bin.write_text(FAKE_RSYNC_SCRIPT, encoding="utf-8")
        rsync_bin.chmod(rsync_bin.stat().st_mode | stat.S_IEXEC)
        old_path = os.environ.get("PATH", "")
        monkeypatch.setenv("PATH", f"{bin_dir}:{old_path}")

    return cfg
