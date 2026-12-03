#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""What the person's screen says when a hook sends a screen back.

A screen sent back has already been drawn: the exit hook runs after the reply
is written, and Claude Code draws a reply as it streams. So the screen stays on
the person's terminal, and the corrected one follows it. Two lines tell the
person which of the two to answer, and nothing is hidden:

- **Under the screen sent back**, the sending hook returns ``SENT_BACK`` as its
  ``systemMessage``; Claude Code draws it right below the reply, above the
  model-facing reason it also shows.
- **Above the corrected screen**, the display hook puts ``REPLACES`` on the
  line before its first frame rule.

**Why the corrected screen can be found.** The orchestrator writes it only
after reading the reason the hook returned, so by the time it is drawn the
sending hook has finished and its note (``NOTE``) is in place. The note names
the request (``prompt_id``, the same before and after a send-back and new for
the next request) and the hash of the reply sent back. That reply itself can be
drawn after the hook ran -- its last batch races the hook -- so a whole reply
whose hash is the note's is left alone, and a reply whose frame was already
drawn before the note existed is remembered (``SEEN``) and left alone too.

Only a send-back for the reply's own content gets these lines. When the only
finding is that earlier screens could not be recorded, the reply may not be a
screen at all, and "this screen did not pass its check" would be false.

The files are under the workspace's ``.work/tmp/``, beside the other notes the
hooks pass between calls; they are not part of what the run produced.
"""
import hashlib
import json
import re
from pathlib import Path

NOTE = (".work", "tmp", "sent-back.json")
SEEN = (".work", "tmp", "framed-messages.json")
SEEN_KEPT = 200

SENT_BACK = ("utadoli: this screen did not pass its check and will be put up "
             "again. Do not answer it; answer the next screen. The message "
             "below is addressed to the run.")
REPLACES = "This screen replaces the one above, which did not pass its check."

# A frame rule, as screen_block.SCREEN_RULE reads it. Kept here so the display
# hook, called for every batch, does not import the block parser.
RULE = re.compile(r"^\s*#{4,}\s*$")


def digest(text):
    """The hash both hooks compare: the text, newline-terminated."""
    text = text if text.endswith("\n") else text + "\n"
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write(path, value):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + "\n", encoding="utf-8")
        return True
    except Exception:
        return False


def note(root, prompt_id, reply):
    """Leave the note the display hook reads. Returns whether it was written."""
    if not isinstance(prompt_id, str) or not prompt_id:
        return False
    return _write(Path(root).joinpath(*NOTE), {
        "prompt_id": prompt_id, "digest": digest(reply), "marked": False})


def mark(root, data, text):
    """``text`` with ``REPLACES`` before its first frame rule when this batch is
    the first frame of the reply that corrects the screen sent back; else
    ``text`` unchanged.

    ``data`` is the display hook's input: ``message_id``, ``prompt_id``,
    ``index`` and ``final`` are read. Any failure leaves the text as it is.
    """
    lines = text.splitlines(keepends=True)
    first = next((i for i, line in enumerate(lines) if RULE.match(line)), None)
    if first is None:
        return text
    root = Path(root)
    message = data.get("message_id")
    if not isinstance(message, str):
        return text
    seen_path = root.joinpath(*SEEN)
    seen = _read(seen_path)
    seen = seen if isinstance(seen, list) else []
    if message in seen:
        return text                         # its first frame was drawn before
    _write(seen_path, (seen + [message])[-SEEN_KEPT:])

    sent = _read(root.joinpath(*NOTE))
    if (not isinstance(sent, dict) or sent.get("marked")
            or sent.get("prompt_id") != data.get("prompt_id")):
        return text
    if (data.get("index") == 0 and data.get("final")
            and digest(text) == sent.get("digest")):
        return text                         # the reply sent back, drawn late
    sent["marked"] = True
    if not _write(root.joinpath(*NOTE), sent):
        return text
    return "".join(lines[:first]) + REPLACES + "\n\n" + "".join(lines[first:])
