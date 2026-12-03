#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Hold a deciding frame off the person's screen until it is whole, then draw
it or one line in its place.

The display hook (``excerpt_display.py``) is called once per batch of finished
lines, in order, and what it returns replaces that batch on screen only
(Claude Code's ``MessageDisplay``; the transcript keeps the original). A frame
of thirty lines arrives over several batches, and whether it is a screen a tool
printed (``gate_screen.judge``) cannot be told from its first one. So:

- outside a frame, a line goes through;
- at a frame's opening rule, the lines are held;
- at the first non-blank line, the label decides: a frame that tells or stops
  ([For information], [Action needed], ...) is let out at once and its lines go
  through as they come, so it is never held back; a deciding frame ([Confirm],
  [Approve], [Reply needed]) stays held;
- at a held frame's closing rule, ``judge`` decides: the frame is drawn whole,
  or ``REBUILDING`` is drawn in its place;
- at the reply's last batch (``final``), a frame still held never closed, so it
  cannot be a tool's; a deciding one becomes ``REBUILDING``, any other is let out.

A batch can end in the middle of a line. Its unfinished last piece is kept,
drawn as nothing, and put in front of the next batch, so every line is judged
whole: a line of the ``gate/`` block cut in two would not match what
``render_gate_screen.py`` printed, and a screen the tool printed would be drawn
as ``REBUILDING``. The piece waits one batch; at ``final`` it is fed as it is.
Lines end at ``\\n`` only, as on the screen (``str.splitlines`` would also cut
at characters the screen does not break at).

Measured on Claude Code 2.1.331: an empty
``displayContent`` hides the batch, a later batch may return more lines than it
holds and they are drawn in order, batches come in ``index`` order about 0.1 s
apart, and the last carries ``final``. If the hook fails or times out, Claude
Code draws the original batch, and the exit hook still sends the screen back,
with the lines that say a screen was sent back (``sent_back``) -- never worse
than before.

The state between batches is one small file per reply,
``<workspace>/.work/tmp/held-frames/<message_id>.json``, removed at ``final``.
"""
import json
import re
from pathlib import Path

PLACE = (".work", "tmp", "held-frames")
RULE = re.compile(r"^\s*#{4,}\s*$")
LABEL = re.compile(r"^\s*\*\*\[\s*([A-Za-z ]+?)\s*[|\]]")
LINES = re.compile(r"[^\n]*\n|[^\n]+$")
REBUILDING = ("utadoli: a screen is being rebuilt by the run's own tool and "
              "will follow. Nothing to answer here.\n")


def _state_path(root, message):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(message))[:120]
    return Path(root).joinpath(*PLACE) / f"{safe}.json"


def concerns(delta):
    """Whether this batch may touch a frame: it holds a rule's marks, or ends
    in a piece that may be the start of a rule (a batch can end after one #)."""
    if "####" in delta:
        return True
    last = delta.rsplit("\n", 1)[-1]
    return "#" in last and not last.strip(" \t#")


def pending(root, data):
    """Whether this reply has lines held from an earlier batch."""
    message = data.get("message_id")
    return bool(message) and _state_path(root, message).is_file()


def _read(path):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(state, dict):
            state.setdefault("partial", "")
            return state
    except (OSError, ValueError):
        pass
    return _fresh()


def _fresh():
    return {"mode": "outside", "held": [], "label": None, "partial": ""}


def _write(path, state):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def step(state, line, judge):
    """Feed one line; return the text to draw for it (possibly empty)."""
    mode = state["mode"]
    if mode == "outside":
        if RULE.match(line):
            state.update(mode="holding", held=[line], label=None)
            return ""
        return line
    if mode == "passing":
        if RULE.match(line):
            state["mode"] = "outside"
        return line
    # holding
    state["held"].append(line)
    if state["label"] is None:
        if RULE.match(line):                 # an empty frame: let it out
            out = "".join(state["held"])
            state.update(mode="outside", held=[])
            return out
        if not line.strip():
            return ""
        found = LABEL.match(line)
        label = found.group(1) if found else ""
        state["label"] = label
        if label not in DECIDING:
            out = "".join(state["held"])
            state.update(mode="passing", held=[])
            return out
        return ""
    if RULE.match(line):
        held = state["held"]
        state.update(mode="outside", held=[], label=None)
        body = [l.rstrip("\n") for l in held[1:-1]]
        verdict = judge(state_label(held), body)
        return "".join(held) if verdict else REBUILDING
    return ""


def state_label(held):
    for line in held[1:]:
        if line.strip():
            found = LABEL.match(line)
            return found.group(1) if found else ""
    return ""


DECIDING = ("Confirm", "Approve", "Reply needed")


def finish(state):
    """What is drawn for lines still held when the reply ends."""
    if state["mode"] != "holding" or not state["held"]:
        return ""
    if state["label"] in DECIDING:
        return REBUILDING
    return "".join(state["held"])


def feed(root, data, delta, judge):
    """The text to draw for this batch, given the reply's state so far.

    ``judge(label, body_lines)`` returns true when the frame may be drawn. The
    returned text equals ``delta`` when nothing was held or released."""
    message = data.get("message_id")
    if not message:
        return delta
    path = _state_path(root, message)
    exists = path.is_file()
    if not exists and not concerns(delta):
        return delta
    state = _read(path) if exists else _fresh()
    lines = LINES.findall(state["partial"] + delta)
    state["partial"] = ""
    final = data.get("final")
    if lines and not lines[-1].endswith("\n") and not final:
        state["partial"] = lines.pop()       # the rest of it comes in the next batch
    out = [step(state, line, judge) for line in lines]
    if final:
        out.append(finish(state))
        try:
            path.unlink()
        except OSError:
            pass
    elif state["mode"] == "outside" and not state["held"] and not state["partial"]:
        if exists:
            try:
                path.unlink()
            except OSError:
                pass
    else:
        _write(path, state)
    return "".join(out)
