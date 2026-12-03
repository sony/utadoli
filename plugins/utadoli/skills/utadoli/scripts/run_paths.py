#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""How a record inside a run spells what it points at.

Every record a run keeps -- the manifest's file index, a check's grounds, an
acceptance report -- names artifacts the same way: relative to the run
directory, by the name the artifact carries once ``finalize.py`` has renamed it
out of ``.staging/``. Two spellings a later reader cannot open would otherwise
creep in: the path as the caller happened to type it (relative to wherever the
caller stood, or absolute), and the staged path of an artifact that has since
been finalized. Read-only checks may run ahead of the gate that finalizes what
they look at (``references/gates.md``), so being handed a staged path is
normal -- the report is what must not keep it. A report can keep both wrong
spellings at once with its content hash still matching, which hides the fault:
the bytes are right, the address is not.

The rule lives here, in one standard-library-only module, because the writers
that need it run under three different interpreters (the container system
python3, the helper venv for PyYAML, the ScanCode venv) and importing
``finalize.py`` would pull the manifest, the placer and the validator along
with it.

Out of scope: the copy of what ESSTRA recorded (``stages/trace-records.json``,
spelled by the build's own rules) and a
stage's result-meta ``written``, which names staged paths because that is what
it is for -- the manifest replaces them with the final names.
"""
from pathlib import Path


def final_relpath(staged_rel):
    """Drop a leading ``.staging/`` component to get the final relative path."""
    parts = Path(staged_rel).parts
    if parts and parts[0] == ".staging":
        parts = parts[1:]
    return Path(*parts).as_posix()


def final_relpath_in_run(path, run_dir):
    """``path``'s run-relative, post-finalize address; None when it is outside.

    Returning None -- rather than raising, or inventing a name -- leaves the
    caller holding whatever it had. A path outside the run has no run-relative
    name, and an acceptance report may legitimately carry one next to the
    artifacts it checked (the pinned id registry, say).
    """
    try:
        rel = Path(path).resolve().relative_to(Path(run_dir).resolve())
    except ValueError:
        return None
    return final_relpath(rel)


def foreign_spellings(run_dir):
    """Every way a path into this run can be spelled from outside it.

    The absolute path, and each suffix of it that keeps two or more components
    -- the last component alone (``default/``) is dropped, since a run-relative
    path may legitimately start with any single directory name. Each ends in
    ``/`` so a sibling directory whose name merely starts the same is not taken
    for this one.

    Two readers share it, so the two cannot disagree about what names the run:
    invariant I16 (``check_run_consistency.py``), which looks for these in the
    run's records, and stage 10 verification's builder-paths check
    (``transform_verification.py``), which looks for
    them in what goes to the recipient.
    """
    resolved = Path(run_dir).resolve()
    parts = resolved.parts
    spellings = [str(resolved) + "/"]
    for i in range(1, len(parts) - 1):
        spellings.append("/".join(parts[i:]) + "/")
    return spellings
