#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Entry hook of a stage's delegation: keep the stage the run is now in, and,
in an explained run, hold a delegation that was not told first.

A screen is recorded under the stage it belongs to, and the ledger cannot say
which one that is while a stage runs: an entry is appended only when the stage
ends, and a manual-approval stage holds its gate before that. The orchestrator
launches every stage by handing a subagent the stage skill's path
(``skills/utadoli-<stage>/SKILL.md``, references/delegation.md), so this hook
reads the stage from that prompt and keeps it at
``<run>/.side/stage-in-progress.json`` with the ledger's last seq
(``stage_in_progress.note``). The exit hook (``screen_check.py``) names screens
from it until the ledger moves on.

**The orchestrator writes nothing for this.** The stage is taken from a call
the run makes anyway, the way the screens shown before the run exists are
moved in by a hook rather than by a step someone has to remember.

**An explained run's delegation goes after its ``Before`` beat.** When the run
is told (``.side/explained-run.json`` says ``tell``) and nothing written since
the last delegation came back is a ``Before`` beat naming this stage
(``narration_beats.py``), the call is denied, with the reason saying which
beat to write. The next attempt at the same stage, with the ledger where it
was, is denied again only when the record already shows that hold as the
call's result (``last_return_held``): then a beat written after it would be in
the record too, so its absence is the beat's, not the record's lag. A record
that does not show the hold yet may lag the turn, and the attempt goes ahead.
And a stage is held at most ``MOST_HOLDS`` times at one place in the ledger, so
a hook that could refuse a delegation for ever cannot wedge the run. Asking
only once let a run answer "the Before beat is already on screen" with none
written, and go ahead. Each hold is kept in ``.side/narration-held.json``, which the screen check
counts after the run. A beat that never came leaves nothing on any screen, so
without this a run that stops telling halfway is seen by no check.

**Otherwise it never blocks and never answers.** Whatever goes wrong -- a
prompt naming no stage, no run yet, a file that cannot be written -- the call
goes ahead as if this hook were not there, and the screens are named after the
ledger's last stage.

Contract (Claude Code ``PreToolUse``, matched on ``Agent`` in ``hooks.json``):
read the event JSON on stdin; print nothing to let the call go, or
``hookSpecificOutput`` with ``permissionDecision: "deny"`` to hold it. Outside
a run's working tree it does nothing (``upstream_places.session_workspace``).
"""
import json
import os
import sys
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "utadoli" / "scripts"
sys.path.insert(0, str(SCRIPTS))

# The dispatcher runs as a stage of its own in the ledger, so a delegation to it
# moves the run on like one to any of the ten.
HELPERS = ("dispatcher",)

BEFORE_REASON = (
    "[Narration check] This run is explained (the person asked for it to be "
    "told), and this delegation of {stage} was not told first: nothing since "
    "the last delegation came back is a Before beat naming {stage} "
    "(references/explained-run.md, \"Narrate at the processing-step grain\"). "
    "Put the Before beat on screen -- the + rules, the label {label}, "
    "What it does / Why / Grounds / Inputs / Checks / If it passes -- and then "
    "delegate again. Whether it is on screen is read from the record of this "
    "conversation, not from what you say: a next delegation with no Before "
    "beat written after this message is held again.")

# How many times one stage's delegation is held at one place in the ledger.
MOST_HOLDS = 3


def label_for(stage, names):
    number = {name: number for number, name in names.items()}.get(stage)
    field = f"Stage {number}/10 {stage}" if number else "Dispatcher"
    return f"**[Explanation | {field} | Step 3/6 delegation | Before]**"


def main():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Agent":
            return
        from check_screens import STAGE_NAMES
        from stage_in_progress import (ledger_reach, note, run_directory,
                                       stage_delegated)
        from upstream_places import session_workspace
        stage = stage_delegated((data.get("tool_input") or {}).get("prompt"),
                                set(STAGE_NAMES.values()) | set(HELPERS))
        if stage is None:
            return
        workspace = session_workspace(data)
        if workspace is None:
            return
        run = run_directory(workspace)
        if run is None:
            return
        note(run, stage)
        hold_untold(data, run, stage, STAGE_NAMES, ledger_reach(run)[0])
    except Exception:
        return                              # fail open; see the docstring


def hold_untold(data, run, stage, names, seq):
    import narration_beats as beats
    if not beats.telling(run):
        return
    names_all = set(names.values()) | set(HELPERS)
    text = beats.since_last_return(data.get("transcript_path"), names_all,
                                   current=data.get("tool_use_id"))
    if beats.told(text, stage, "Before", names):
        return
    held = beats.times_held(run, "Before", stage, seq)
    if held and not beats.last_return_held(data.get("transcript_path"),
                                           names_all, stage):
        return                              # the record may lag; let it go
    if held >= MOST_HOLDS:
        return                              # never wedge the run; counted
    if not beats.record_hold(run, "Before", stage, seq):
        return                              # cannot keep the count; fail open
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": BEFORE_REASON.format(
            stage=stage, label=label_for(stage, names)),
    }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
