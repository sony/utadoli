#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation
"""Whether a turn stopped at a stage boundary the person's answer does not cut.

The run asks once where to cut its context (``startup-boundaries``) and records
the answer as ``toolchain.operator.session_boundaries``: ``per-stage`` (the
default), ``manual-gates-only`` or ``none``. At a boundary the answer does not
cut, the run starts the next stage in the same reply (orchestrator SKILL.md
section 4, step 7). A run that stops there anyway, in prose -- "the next word
starts stage 2", "say go on" -- after the person answered "not at all", leaves
the person to push the run on by hand at every stage, and the stop leaves no
screen in ``screens/``.

The exit hook (``hooks/screen_check.py``) asks this module once per ledger
entry. A turn is sent back when all of these hold:

  - the ledger gained an entry since the last look (this turn finished a stage);
  - the entry's stage is one the answer does not cut after, and not the last;
  - no stage has been delegated since (``stage_in_progress.noted``);
  - no stop is open in the manifest, and the closing reply carries no screen
    that asks and no ``run/stopped`` block: a gate or a stop is a reason to
    wait, and those screens are checked elsewhere.

The first look only marks where the ledger is. What it does not see: the end of
the run-up, which appends no ledger entry (the guide says the same holds there).

Kept beside the run, under ``.side/`` and outside the file index:
``.side/boundary-checked.json`` = ``{"seq": <the ledger's last seq looked at>}``.

Stdlib only; never raises (a hook calls it, and a hook fails open).
"""
import json
import os
from pathlib import Path

CHECKED = (".side", "boundary-checked.json")

# The stages whose gate asks the person, before the run's last stage. The
# answer "only after the gates that ask you" cuts after these and no others.
ASKING = ("scope", "conclusion", "assessment", "report")
LAST = "verification"

ASKING_LABELS = ("Confirm", "Approve", "Reply needed")
STOPPED_BLOCK = "[run/stopped]"


def cuts_after(boundaries, stage):
    """Whether the answer cuts the context after ``stage``. An answer the run
    has not recorded, or does not know, is taken as the default."""
    if boundaries == "none":
        return False
    if boundaries == "manual-gates-only":
        return stage in ASKING
    return True


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_checked(run, seq):
    path = Path(run).joinpath(*CHECKED)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps({"seq": seq}) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        return False
    return True


def open_stops(manifest):
    """How many stops the manifest holds that nothing has resolved."""
    stops = [entry for entry in manifest.get("stops") or [] if isinstance(entry, dict)]
    stopped = sum(1 for entry in stops if entry.get("event") == "stopped")
    resolved = {entry.get("stop") for entry in stops if entry.get("event") == "resolved"}
    return max(stopped - len(resolved), 0)


def asks_or_stops(final):
    """Whether the closing reply carries a screen that asks, or a stop block."""
    if STOPPED_BLOCK in final:
        return True
    try:
        import screen_block
        return any(frame.kind == "screen" and frame.label in ASKING_LABELS
                   for frame in screen_block.frames(final))
    except Exception:
        return True                          # cannot tell: do not send back


def finding(run, final):
    """The sentence that sends the turn back, or None."""
    try:
        manifest = _read(Path(run) / "manifest.json")
        if not isinstance(manifest, dict):
            return None
        ledger = [entry for entry in manifest.get("ledger") or []
                  if isinstance(entry, dict) and isinstance(entry.get("seq"), int)]
        last = max((entry["seq"] for entry in ledger), default=0)
        checked = _read(Path(run).joinpath(*CHECKED))
        since = checked.get("seq") if isinstance(checked, dict) else None
        _write_checked(run, last)
        if not isinstance(since, int) or last <= since:
            return None                      # first look, or nothing finished
        stage = ledger[-1].get("stage")
        if not stage or stage == LAST:
            return None
        boundaries = ((manifest.get("toolchain") or {}).get("operator") or {}) \
            .get("session_boundaries")
        if cuts_after(boundaries, stage):
            return None
        from stage_in_progress import noted
        delegated = noted(run)
        if delegated and delegated[1] >= last and delegated[0] != stage:
            return None                      # the next stage was started
        if open_stops(manifest) or asks_or_stops(final or ""):
            return None
    except Exception:
        return None
    return (f"Stage {stage} is finished (ledger seq {last}), and the person "
            f"answered that this run cuts its context "
            f"{'not at all' if boundaries == 'none' else 'only after the gates that ask them'}"
            f" (session_boundaries: {boundaries}). That answer does not cut here, "
            f"so this boundary is not a stop: start the next stage now -- its "
            f"freshness and preconditions, then its delegation -- in this reply, "
            f"without asking the person to say \"go on\" (orchestrator SKILL.md "
            f"section 4, step 7).")
