#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Display hook: put the upstream excerpt block on the person's screen, in
place of the one-line marker the orchestrator wrote, and nowhere else.

Upstream text is shown to the person without
passing through the orchestrator's context. At a gate the orchestrator writes
``{{upstream/excerpt --run <run> ...}}`` on a line of its own, naming the places
the run's record holds; this hook, called by the harness as the reply is drawn,
replaces that line with the block ``render_excerpt.py`` builds from the record
and the run's files, re-hashed. **Claude Code's ``MessageDisplay`` changes only
what is rendered: the transcript and what Claude sees keep the original text**
(the hooks reference's MessageDisplay section), so the model never reads the
lines it put in front of the person, and an instruction planted in them has no
model to reach.

**What the person sees when it cannot build the block.** The marker stays, with
a line under it saying the block could not be built and why -- a record that no
longer matches its files, a run outside the workspace. The exit hook
(``screen_check.py``) builds the same block from the same marker and sends the
turn back, so the orchestrator learns of it there, without the lines. If this
hook fails or times out, the harness shows the original text: the marker, and
no upstream line. Either way the failure leaves the person short of the
passage, never shown one the record does not place.

**A line is quoted once per reply.** Two markers of one reply often reach the
same lines (a cell's detections and the lines asked around them), and the
second block stands for those with one line (``render_excerpt``'s "A line goes
on one screen once"). The markers can arrive in different batches, so the
lines a reply has quoted are kept between its batches in
``<workspace>/.work/tmp/excerpt-seen/<message_id>.json``, written after the
batch is printed and removed with the reply's last batch.

**It also marks the screen that replaces one sent back.** When a hook sends a
screen back, the person's terminal keeps it, so the first frame of the reply
that corrects it gets one line above it saying it replaces the screen above
(``sent_back.mark``). Like the excerpt it reaches the screen only, never
the transcript.

**And it holds a screen that asks until it can judge it.** A frame labelled
[Confirm], [Approve] or [Reply needed] is kept off the screen from its
opening rule to its closing rule (``held_frames``, its state under
``.work/tmp/held-frames/<message_id>.json``), then drawn whole when
``gate_screen.judge`` passes it -- the question and the choices are a block
``render_gate_screen.py`` printed -- and otherwise drawn as one line saying a
screen is being rebuilt. A frame that tells is let through as soon
as its label line shows it does not ask, so only screens that ask wait. A
deciding frame still open when the reply ends is drawn as that one line too.

**Fast, because the harness waits for it.** It is called for every reply the
orchestrator streams, with no matcher to narrow it, and on an interactive
screen once per batch of finished lines; Claude Code holds each batch until it
returns (up to the timeout set in ``hooks.json``). A batch with neither a
marker nor a frame rule (nor a last piece that may start one,
``held_frames.concerns``) is let through at the cost of a few string tests, and a block of over a hundred lines builds in
a few hundredths of a second.

Contract (Claude Code ``MessageDisplay``): read the event JSON on stdin; print
``hookSpecificOutput`` with ``hookEventName: "MessageDisplay"`` and
``displayContent`` to replace the batch's ``delta`` on screen, nothing to show it
as it is. **``displayContent`` at the top level of the output is ignored**
(checked by hand on Claude Code 2.1.312: the hook ran and the screen kept the
original, in ``claude -p`` and on an interactive screen alike). Outside a
run's working tree it does nothing (``upstream_places.session_workspace``).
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

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent / "skills"
SCRIPTS = SKILLS / "utadoli" / "scripts"
NAMES = SKILLS / "utadoli-scope" / "references" / "screen-names.md"
sys.path.insert(0, str(SCRIPTS))


_table = []


def judge(label, body):
    """``gate_screen.judge``, with the table read once per call of the hook."""
    import gate_screen
    if not _table:
        _table.append(gate_screen.load())
    return gate_screen.judge(label, body, _table[0]).passes


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    delta = data.get("delta")
    if not isinstance(delta, str):
        return
    has_marker = "{{" in delta
    try:
        from upstream_places import session_workspace
        import held_frames
    except Exception:
        return                               # the harness shows the original
    has_rule = held_frames.concerns(delta)
    if not (has_marker or has_rule):
        # The middle of a held frame carries neither, and is still held.
        workspace = session_workspace(data) if data.get("message_id") else None
        if workspace is None or not held_frames.pending(workspace, data):
            return
    else:
        workspace = session_workspace(data)
    if workspace is None:
        return
    shown = delta
    try:
        shown = held_frames.feed(workspace, data, delta, judge)
    except Exception:
        shown = delta                        # drawn as written; the exit hook still judges
    has_marker = "{{" in shown
    has_rule = "####" in shown
    if has_rule:
        try:
            import sent_back
            shown = sent_back.mark(workspace, data, shown)
        except Exception:
            shown = delta
    seen_file = seen = None
    if has_marker:
        try:
            import render_excerpt
            if render_excerpt.markers(shown):
                names = render_excerpt.read_names(NAMES)
                message = data.get("message_id")
                if message:
                    seen_file = render_excerpt.seen_path(workspace, message)
                    seen = render_excerpt.load_seen(seen_file)
                shown = render_excerpt.expand(shown, names, workspace, seen)
        except Exception:
            seen_file = None
            # the marker stays on screen
    if shown != delta:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "MessageDisplay",
            "displayContent": shown,
        }}, ensure_ascii=False))
        sys.stdout.flush()
    # Kept after the screen is printed, so a hook stopped in between leaves a
    # line quoted twice, never one left out as "above" that never was.
    seen_lines(data, workspace, seen_file, seen)


def seen_lines(data, workspace, seen_file, seen):
    """Keep the record of the lines this reply has quoted for its next batch
    (``render_excerpt.seen_path``), and remove it with the reply's last batch."""
    try:
        import render_excerpt
        if seen_file is not None and seen and not data.get("final"):
            render_excerpt.save_seen(seen_file, seen)
            return
        message = data.get("message_id")
        if message and data.get("final"):
            render_excerpt.seen_path(workspace, message).unlink(missing_ok=True)
    except Exception:
        pass

if __name__ == "__main__":
    main()
