#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Assemble what ships into a working tree, and refuse to leave it broken.

Whoever holds this repository can see more than an installed plugin does: the
rest of the repository, and the runs that came before. That is not what an
installed plugin sees, and it is not what the runs should see: a stage that can
read an earlier run's records reports the source URL and archive SHA-256 that
the interview is supposed to ask a person for. This tool builds the view an install gives: the plugin
directory, and nothing else (the container toolchain and the entry
README are inside it, so they travel with an install).

**A run made from that view sees what an install gives**, so what it shows
holds for an install too. The same plugin directory is what ``pack_handoff.py`` packs
for a handoff.

The workspace keeps its own ``.work/`` (runs, and the pinned reference data that
``fetch_*.py`` downloads there). It is never touched by the copy, so runs and the
reference data survive re-copying. Only the copied set is replaced, wholesale, so
that a file deleted in the repository also disappears from the workspace.

**A run meant to start from nothing needs none of that.** Re-copying into a used
workspace leaves the previous attempt's runs, its pinned reference data (which may
be out of date) and its accumulated permissions in place, and a run opening there
starts with all of it in reach. ``--fresh`` starts it from nothing:
the existing workspace moves to ``<dest>.history/<YYYYMMDD>/`` and the new one is
built from nothing. Nothing is deleted -- a run body is write-once and never
committed, so the moved-aside workspace holds the only copy of the runs it carried.

Safety: a workspace is marked with ``.utadoli-prepared``. A
non-empty destination without that marker is refused, so pointing --dest at the
wrong directory cannot delete anything. The marker also records the source
commit, since the copy is the only moment it is knowable -- a workspace is a
plain directory, so ``git`` cannot answer there and ``preflight.py`` would record
no version for the run's ``pipeline_provenance``.

CLI: ``prepare_workspace.py [--dest DIR] [--source DIR] [--fresh] [--without-set]``
  --dest       where the workspace lives (default: ~/utadoli-runs)
  --source     the repository root to copy from (default: this script's parent)
  --fresh      move an existing workspace aside first, for a run that starts from nothing
  --without-set make the workspace without copying the set, for a run that uses the
               plugin installed into Claude Code (/plugin install)
Exit: 0 made (and copied, unless --without-set); 2 usage / refused.

Interpreter: standard library only.
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# What an install would copy: the plugin directory, whole. It is
# replaced wholesale on every copy, so a file deleted in the repository also
# disappears here. Anything outside it stays in the repository.
#
# Naming more than an install carries (plugins/, containers/, README.md, say)
# would let the copy pass while an install is missing the container tooling
# entirely.
_PLUGIN_REL = Path("plugins") / "utadoli"  # where it lives in the repo
_PLUGIN_NAME = "utadoli"                   # what it is called here

# Text that must read differently in the workspace than in the repository.
# Empty: the entry README reads true in both places. Add
# ``(relative path, old, new)`` here only for a passage that cannot.
_REPLACEMENTS = ()

_MARKER = ".utadoli-prepared"
_MARKER_TEXT = """\
# utadoli workspace
# Written by prepare_workspace.py. The directory beside this
# marker is a copy of what ships: edit the originals, then run the copy again.
# The runs and the pinned reference data under .work/ are not copied and survive.
# The line below names the version of the originals this copy was taken from.
# preflight.py reads it: a workspace is a plain directory, not a clone, so git
# has nothing to answer here and a run would otherwise record no version at all.
source-commit: {commit}
"""
# The marker of a workspace with no copied set (--without-set). Runs there use the
# plugin installed into Claude Code, so nothing beside this marker is a copy of
# what ships, and preflight.py does not read this file: it looks for the marker
# beside the plugin it runs from, and an installed plugin has none.
_MARKER_TEXT_WITHOUT_SET = """\
# utadoli workspace (no copied set)
# Written by prepare_workspace.py --without-set. Runs here use the plugin installed
# into the runtime, not a copy beside this marker. The runs and the pinned
# reference data under .work/ survive, as in any workspace.
"""
_UNKNOWN_COMMIT = "unknown"
_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def fail(message, code=2):
    print(f"prepare_workspace: {message}", file=sys.stderr)
    return code


def source_commit(source):
    """The source tree's HEAD commit, or None when git cannot answer.

    The copy is a copy, not a clone, so this is the only moment the commit is
    knowable. Recording it keeps a run able to name the version of the makers
    that produced it (``pipeline_provenance.commit``) instead of
    recording nothing.
    """
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None if r.returncode == 0 else None


def uncommitted_in_copy_set(source):
    """How many of the copied files differ from the recorded commit, or None.

    The commit above names a *committed* state, so copying from a tree with
    pending edits records a version the copy does not actually match -- a run
    would then claim makers it did not use. Say so rather than fail: the fix is
    to commit and copy again, which is the caller's call, not this tool's.
    """
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "--",
                        str(_PLUGIN_REL)], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return len([line for line in r.stdout.splitlines() if line.strip()])


def retire_workspace(dest):
    """Move an existing workspace aside so the next one starts from nothing.

    A run starts from nothing only if the workspace does. The copied set is replaced
    wholesale on every copy, but ``.work/`` is not: the runs, the pinned reference
    data and the permissions accumulated by every previous attempt all stay.
    Keeping them suits one workspace carrying one long-running run. It is wrong
    when each run is meant to start from nothing -- the previous run's
    explanation logs, working files and scratch files would all sit there when the
    next opens, and the pinned reference data could be out of date.

    Moved, not deleted: a run body is write-once and never committed, so deleting a
    workspace loses the only copy of every run it held. The destination is
    ``<dest>.history/<YYYYMMDD>[-N]/``, beside the workspace the way a retired run
    sits beside the config labels.

    Returns the path it moved to, None when there was nothing to move, or an exit
    code when it refuses.
    """
    if not dest.exists():
        return None
    if not (dest / _MARKER).exists():
        return fail(f"{dest} carries no {_MARKER} marker, so it is not a workspace "
                    f"this tool made; refusing to move it aside")
    day = datetime.now().strftime("%Y%m%d")
    history = dest.with_name(dest.name + ".history")
    target, k = history / day, 2
    while target.exists():
        target = history / f"{day}-{k}"
        k += 1
    history.mkdir(parents=True, exist_ok=True)
    os.replace(dest, target)
    return target


def ensure_workspace(dest, commit, without_set=False):
    """Create or validate the destination. Returns None if it must not be used."""
    if not dest.exists():
        dest.mkdir(parents=True)
    elif not dest.is_dir():
        return fail(f"not a directory: {dest}")
    elif not (dest / _MARKER).exists() and any(dest.iterdir()):
        return fail(f"{dest} is not empty and carries no {_MARKER} marker; "
                    f"refusing to replace anything in it")
    text = (_MARKER_TEXT_WITHOUT_SET if without_set
            else _MARKER_TEXT.format(commit=commit or _UNKNOWN_COMMIT))
    (dest / _MARKER).write_text(text, encoding="utf-8")
    return None


def copy_set(source, dest):
    """Replace the copied set in dest. Returns the list of what was copied.

    The plugin lands directly under the workspace, not under a ``plugins/``
    level: the workspace stands for the working tree an installed plugin is
    used from, and the run data (``.work/``) sits beside the plugin there.
    """
    src = source / _PLUGIN_REL
    if not src.is_dir():
        return fail(f"missing in the source tree: {src}")
    shutil.rmtree(dest / _PLUGIN_NAME, ignore_errors=True)
    shutil.copytree(src, dest / _PLUGIN_NAME, ignore=_IGNORE)
    return [_PLUGIN_NAME + "/"]


def apply_replacements(dest):
    """Apply the workspace-specific wordings. Returns how many were applied."""
    applied = 0
    for rel, old, new in _REPLACEMENTS:
        path = dest / rel
        text = path.read_text(encoding="utf-8")
        if old not in text:
            print(f"prepare_workspace: replacement text not found in {rel}; "
                  f"the wording changed and the rule is stale", file=sys.stderr)
            continue
        path.write_text(text.replace(old, new), encoding="utf-8")
        applied += 1
    return applied


def main(argv=None):
    ap = argparse.ArgumentParser(prog="prepare_workspace.py")
    ap.add_argument("--dest", default="~/utadoli-runs",
                    help="the workspace (default: ~/utadoli-runs)")
    ap.add_argument("--source", help="repository root to copy from (default: this script's parent)")
    ap.add_argument("--fresh", action="store_true",
                    help="move an existing workspace aside first, so the new one "
                         "starts with no runs, no pinned reference data and no "
                         "accumulated permissions")
    ap.add_argument("--without-set", action="store_true",
                    help="make the workspace without copying the set into it, for a "
                         "run that uses the plugin installed into Claude Code "
                         "(/plugin install); a set copied earlier is removed")
    args = ap.parse_args(argv)

    dest = Path(args.dest).expanduser().resolve()
    source = Path(args.source).expanduser().resolve() if args.source \
        else Path(__file__).resolve().parent.parent

    if args.fresh:
        retired = retire_workspace(dest)
        if isinstance(retired, int):
            return retired
        if retired is None:
            print(f"prepare_workspace: no workspace at {dest} yet, so there was "
                  f"nothing to move aside", file=sys.stderr)
        else:
            print(f"prepare_workspace: moved the previous workspace aside to "
                  f"{retired} (nothing deleted)", file=sys.stderr)
    refusal = ensure_workspace(dest, source_commit(source), args.without_set)
    if refusal is not None:
        return refusal
    if args.without_set:
        # A set left from an earlier copy would sit in the working tree of a run
        # that is meant to see only the installed plugin, so it goes.
        shutil.rmtree(dest / _PLUGIN_NAME, ignore_errors=True)
        print(f"prepare_workspace: made {dest} with no copied set; start Claude "
              f"Code there with the plugin installed (/plugin install)",
              file=sys.stderr)
        return 0
    copied = copy_set(source, dest)
    if isinstance(copied, int):
        return copied
    applied = apply_replacements(dest)
    note = f", {applied} wording(s) replaced" if applied else ""
    print(f"prepare_workspace: copied {', '.join(copied)} from {source} to {dest}{note}",
          file=sys.stderr)
    pending = uncommitted_in_copy_set(source)
    if pending:
        print(f"prepare_workspace: {pending} copied file(s) are not committed, so the "
              f"source-commit in the marker names a state this copy does not match. "
              f"A run started here would record makers it did not use -- commit, then "
              f"copy again.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
