#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Which stage a run is in, for naming the screens it puts up.

The ledger holds only the stages that have finished, and a manual-approval
stage's gate is held before its entry is appended (references/gates.md). Named
from the ledger alone, every screen of a gate takes the previous stage's name.
So the run keeps one more fact beside its record: the stage it last delegated,
written by a hook when the orchestrator launches that stage's subagent.

**The hook reads the delegation, the orchestrator writes nothing.** The prompt
that launches a stage names the stage skill by its path
(``skills/utadoli-<stage>/SKILL.md``, references/delegation.md), so the stage is
taken from a call the run makes anyway. A step the orchestrator had to remember
would be a step that gets forgotten, which is why the screens shown before the
run exists are moved by a hook too.

**What is kept** is ``<run>/.side/stage-in-progress.json``:
``{"stage": <name>, "seq": <the ledger's last seq then>, "at": <UTC time>}``.
It is under ``.side/``, outside the file index: it is not part of what the run
produced (references/run-and-manifest.md).

**How a screen is named** (``stage_for_screen``), first answer wins:

1. a frame label that carries the stage as one of its fields
   (``[Explanation | Stage 7/10 conclusion | ...]``);
2. the stage last delegated, while the ledger has not moved since -- once the
   stage is appended, the note is about a stage that has finished;
3. the ledger's last stage;
4. ``unknown``, before the run has recorded or delegated anything.

A stage the orchestrator runs without delegating it leaves the note on the
stage before, so its screens fall to 3.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

RUNS = (".work", "runs")
NOTE = (".side", "stage-in-progress.json")
DELEGATED = re.compile(r"skills/utadoli-([a-z]+)/SKILL\.md")
# A label field that names a stage: `Stage 7/10 conclusion`, and a re-run's
# `Stage 2'/10 source (re-run)` (references/explained-run.md).
STAGE_FIELD = re.compile(
    r"^[Ss]tage\s*(10|[1-9])[’′']?(?:\s*/\s*10)?(?:\s+[a-z-]+)?\b")


def run_directory(root):
    """The run this workspace is carrying, or None if there is not one yet."""
    runs = Path(root).joinpath(*RUNS)
    if not runs.is_dir():
        return None
    found = [path.parent for path in sorted(runs.rglob("manifest.json"))
             if ".history" not in path.parts]
    if not found:
        return None
    # Runs at one coordinate sit side by side and a workspace may hold several
    # coordinates, so several manifests are normally in reach. The one
    # being written into is the one this screen belongs to, so the most recently
    # touched manifest answers.
    return max(found, key=lambda path: (path / "manifest.json").stat().st_mtime)


def ledger_reach(run):
    """``(last seq, last stage)``; ``(0, None)`` before the run has recorded any."""
    try:
        ledger = json.loads((Path(run) / "manifest.json").read_text(
            encoding="utf-8")).get("ledger", [])
    except Exception:
        return 0, None
    seqs = [entry["seq"] for entry in ledger if isinstance(entry.get("seq"), int)]
    last = ledger[-1].get("stage") if ledger else None
    return (max(seqs) if seqs else 0), last


def stage_delegated(prompt, names):
    """The stage a subagent prompt launches, or None.

    ``names`` are the names a delegated stage may have (the ten stages and the
    dispatcher): a path to any other skill, or none, launches no stage."""
    if not isinstance(prompt, str):
        return None
    for match in DELEGATED.finditer(prompt):
        if match.group(1) in names:
            return match.group(1)
    return None


def note(run, stage):
    """Keep ``stage`` as the one the run is in. Returns False when it cannot."""
    seq, _ = ledger_reach(run)
    path = Path(run).joinpath(*NOTE)
    text = json.dumps({"stage": stage, "seq": seq,
                       "at": datetime.now(timezone.utc).strftime(
                           "%Y-%m-%dT%H:%M:%SZ")}) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        return False
    return True


def noted(run):
    """``(stage, seq)`` from the note, or None when there is none to read."""
    try:
        data = json.loads(Path(run).joinpath(*NOTE).read_text(encoding="utf-8"))
    except Exception:
        return None
    stage, seq = data.get("stage"), data.get("seq")
    if isinstance(stage, str) and stage and isinstance(seq, int):
        return stage, seq
    return None


def stage_in_label(label, stage_names):
    """The stage a label line names in one of its fields, or None."""
    inner = label.strip().strip("*").strip()
    if not (inner.startswith("[") and "]" in inner):
        return None
    for field in inner[1:inner.index("]")].split("|")[1:]:
        match = STAGE_FIELD.match(field.strip())
        if match:
            return stage_names.get(int(match.group(1)))
    return None


def stage_for_screen(labels, run, stage_names):
    """The stage a screen is named for (the module docstring has the order).

    ``labels`` are the label lines of the reply's frames, in order."""
    for label in labels:
        name = stage_in_label(label, stage_names)
        if name:
            return name
    seq, last = ledger_reach(run)
    kept = noted(run)
    if kept and kept[1] == seq:
        return kept[0]
    return last or "unknown"
