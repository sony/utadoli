#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Whether an explained run told each stage: one reading for the hooks and the
screen check.

With the explained-run mode on (``<run>/.side/explained-run.json`` says
``tell``), every processing step is told with a ``Before`` and an ``After``
beat (references/explained-run.md, "Narrate at the processing-step grain").
A beat that never came leaves nothing behind: no frame to find broken, no line
to read. So the run's own record is the witness instead, and three readers ask
the same question of it:

  - the entry hook of a delegation (``hooks/stage_started.py``): is there a
    ``Before`` beat naming the stage about to be delegated, written since the
    previous delegation came back? If not, the delegation is held once, so the
    beat is written before the stage runs;
  - the exit hook (``hooks/screen_check.py``): for each stage the ledger gained
    since the hook last looked, is there an ``After`` beat naming it, written
    since that stage was delegated? If not, the turn is held once;
  - the screen check over the whole run (``check_screens.py``, G21): for each
    ledger entry, did the screens recorded around it carry both beats? It warns
    and never stops the signature.

**What it reads is a beat's label, never its sentences.** A beat names its
stage in a label field (``Stage 6/10 aggregation``, ``Stage 2'/10 source
(re-run)``; one field may name two stages that run together, ``Stage 3/10 scan
and Stage 4/10 trace``), and the dispatcher, which has no number, by the field
``Dispatcher``. The beat is the label's last field.

**What it cannot see** is a step left untold inside a stage that was told at
all: only stages reach the ledger, so one ``Before`` and one ``After`` per
stage is the most the record can demand. The rest is for the person reading
the run.

Standard library only. The hooks call it and never let it fail a session: every
reader here returns the empty answer when its input cannot be read.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import screen_block
from stage_in_progress import DELEGATED

HELD = (".side", "narration-held.json")
CHECKED = (".side", "narration-checked.json")
EXPLAINED = (".side", "explained-run.json")
BEATS = ("Before", "After")
DISPATCHER = "dispatcher"
# A stage named inside a label field, anywhere in it: two stages told together
# share one field. The prime marks a re-run (references/explained-run.md).
STAGE_MENTION = re.compile(r"[Ss]tage\s*(10|[1-9])[’′']?(?:\s*/\s*10)?")
DISPATCHER_FIELD = re.compile(r"\bdispatcher\b", re.IGNORECASE)
AGENT_TOOLS = ("Agent", "Task")


def telling(run):
    """Whether the person asked for the run to be told (``tell`` is on).

    Read the way ``explained_run_state.read_state`` reads it: anything but the
    fixed shape with ``tell`` true is off."""
    try:
        data = json.loads(Path(run).joinpath(*EXPLAINED).read_text(encoding="utf-8"))
    except Exception:
        return False
    return (isinstance(data, dict) and set(data) == {"tell", "keep", "check"}
            and data.get("tell") is True)


def label_fields(label_line):
    inner = label_line.strip().strip("*").strip()
    if not (inner.startswith("[") and "]" in inner):
        return []
    return [field.strip() for field in inner[1:inner.index("]")].split("|")]


def stages_in(label_line, names):
    """The stages a narration label names. ``names`` maps number to name."""
    found = set()
    for field in label_fields(label_line)[1:-1]:
        for match in STAGE_MENTION.finditer(field):
            name = names.get(int(match.group(1)))
            if name:
                found.add(name)
        if DISPATCHER_FIELD.search(field):
            found.add(DISPATCHER)
    return found


def beat_of(label_line):
    fields = label_fields(label_line)
    return fields[-1] if len(fields) > 1 else None


def beats(text, names):
    """``[(stages, beat)]`` for every labelled narration frame in ``text``."""
    out = []
    try:
        frames = screen_block.frames(text or "")
    except Exception:
        return out
    for frame in frames:
        if frame.kind != "narration" or not frame.label_line:
            continue
        line = dict(frame.body).get(frame.label_line, "")
        out.append((stages_in(line, names), beat_of(line)))
    return out


def told(text, stage, beat, names):
    """Whether ``text`` holds a ``beat`` beat naming ``stage``."""
    return any(stage in stages and said == beat
               for stages, said in beats(text, names))


# ---------------------------------------------------------------------------
# The conversation's record, read the way the harness hands it to a hook


def _rows(path):
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return []


def _blocks(row):
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [block for block in content or [] if isinstance(block, dict)]


def _delegated(block, names):
    """The stage a tool call delegates, or None."""
    if block.get("type") != "tool_use" or block.get("name") not in AGENT_TOOLS:
        return None
    prompt = (block.get("input") or {}).get("prompt")
    if not isinstance(prompt, str):
        return None
    for match in DELEGATED.finditer(prompt):
        if match.group(1) in names:
            return match.group(1)
    return None


def since_last_return(path, names, current=None):
    """The assistant text written since the last stage delegation came back.

    Counted from the delegation's *result*, not its call, because the
    orchestrator may delegate two stages in one reply (scan and trace): the
    ``Before`` that told both stands above the two calls, and counting from the
    first call would put it out of reach of the second. ``current`` is the
    call being judged, left out in case the record already holds it."""
    pending, text = {}, []
    for row in _rows(path):
        for block in _blocks(row):
            kind = block.get("type")
            if row.get("type") == "assistant" and kind == "text":
                text.append(block.get("text") or "")
            elif row.get("type") == "assistant" and kind == "tool_use":
                stage = _delegated(block, names)
                if stage and block.get("id") != current:
                    pending[block.get("id")] = stage
            elif kind == "tool_result" and block.get("tool_use_id") in pending:
                pending.pop(block.get("tool_use_id"))
                text = []
    return "\n".join(text)


# The first words of the entry hook's reason for holding a delegation
# (``stage_started.BEFORE_REASON``). The harness hands a held call back as the
# call's result, so the record shows the hold where the stage would have
# reported back.
HOLD_MARK = "[Narration check]"


def _result_text(block):
    content = block.get("content")
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text") or "" for part in content or []
                     if isinstance(part, dict))


def last_return_held(path, names, stage):
    """Whether the last delegation that came back is ``stage``'s, held by the
    entry hook for an untold ``Before``.

    When it is, the record has caught up with the hold, so a ``Before`` the
    orchestrator wrote after it would be there too: ``since_last_return``
    counts from that result. The hook asks again only then -- never on a record
    that may lag the turn -- so a second attempt that carries only the words
    "the Before beat is already on screen", with no such beat in the record, is
    held again."""
    pending, last = {}, None
    for row in _rows(path):
        for block in _blocks(row):
            kind = block.get("type")
            if row.get("type") == "assistant" and kind == "tool_use":
                delegated = _delegated(block, names)
                if delegated:
                    pending[block.get("id")] = delegated
            elif kind == "tool_result" and block.get("tool_use_id") in pending:
                last = (pending.pop(block.get("tool_use_id")), _result_text(block))
    return last is not None and last[0] == stage and HOLD_MARK in last[1]


def since_delegation_of(path, stage, names):
    """The assistant text written since ``stage`` was last delegated, or the
    whole session's when this session did not delegate it (a stage carried
    over from the session before)."""
    text = []
    for row in _rows(path):
        if row.get("type") != "assistant":
            continue
        for block in _blocks(row):
            if block.get("type") == "text":
                text.append(block.get("text") or "")
            elif _delegated(block, names) == stage:
                text = []
    return "\n".join(text)


# ---------------------------------------------------------------------------
# What the hooks keep beside the run (under .side/, outside the file index)


def _read(run, where):
    try:
        return json.loads(Path(run).joinpath(*where).read_text(encoding="utf-8"))
    except Exception:
        return None


def _write(run, where, data):
    path = Path(run).joinpath(*where)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        return False
    return True


def holds(run):
    """Every hold the hooks made, oldest first:
    ``[{"beat", "stage", "seq", "at"}]``."""
    data = _read(run, HELD)
    items = data.get("holds") if isinstance(data, dict) else None
    return [item for item in items or [] if isinstance(item, dict)]


def was_held(run, beat, stage, seq):
    return any(item.get("beat") == beat and item.get("stage") == stage
               and item.get("seq") == seq for item in holds(run))


def times_held(run, beat, stage, seq):
    return sum(1 for item in holds(run) if item.get("beat") == beat
               and item.get("stage") == stage and item.get("seq") == seq)


def record_hold(run, beat, stage, seq):
    items = holds(run)
    items.append({"beat": beat, "stage": stage, "seq": seq,
                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return _write(run, HELD, {"holds": items})


def checked_seq(run):
    """The ledger's seq the exit hook last looked at, or None before it has."""
    data = _read(run, CHECKED)
    seq = data.get("seq") if isinstance(data, dict) else None
    return seq if isinstance(seq, int) else None


def mark_checked(run, seq):
    return _write(run, CHECKED, {"seq": seq})


def ledger(run):
    """``[(seq, stage)]`` in the order the ledger holds them."""
    try:
        entries = json.loads((Path(run) / "manifest.json").read_text(
            encoding="utf-8")).get("ledger", [])
    except Exception:
        return []
    return [(entry["seq"], entry.get("stage")) for entry in entries
            if isinstance(entry, dict) and isinstance(entry.get("seq"), int)]
