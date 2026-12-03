#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Prompt hook: do not let a person's message carry back into the model the
upstream lines the run put on their screen only.

Upstream text reaches the person's screen and no model: the orchestrator
writes a one-line marker, and the display hook (``excerpt_display.py``)
replaces it with the quoted lines as the reply is drawn. **The one road left from those lines back into a model is the person**:
copying a line off the screen into a reply puts it in the orchestrator's
context, and an instruction planted in it would reach the one model that holds
tools. The gates already ask for answers by number ("instruction-like 2 is
harmless"; stage 7 conclusion's Gate), and a decision needs nothing more. A
request is not a guard, though, and a paste looks like the natural way to
point at a line.

**So this holds the message itself.** Claude Code calls it on every message
the person sends, before the model sees it. It rebuilds, from this session's
transcript, every block the display hook put on the screen -- the same markers
through the same function (``render_excerpt.shown_upstream``), so what it
holds against is exactly what was shown -- and when the message carries one of
those upstream strings, it blocks the message. The hooks reference (UserPromptSubmit,
``decision: "block"``) says a blocked prompt never reaches Claude and the
``reason`` is shown to the user and not added to context. The reason says how
to point at the line instead: by its number in the block, or by its file and
line, and that what a line means is the upstream reader's to say.

**What counts as carrying a string.** Whitespace is dropped and case folded on
both sides, so a line copied with the block's line number in front of it, or
broken by the terminal's wrapping, is still found. A shown string counts when
it holds at least ``MIN_CHARS`` characters other than whitespace; then the
message carries it if the string is inside the message, or if one line of the
message, of that length or more, is inside the string (a fragment of a long
line). Shorter strings pass: a right holder's name ("Mark Adler") is shorter,
and names already reach the orchestrator as values (file names, names a build
decides, version strings); an instruction worth planting is longer.

**What it does not hold.** Text the person copies from anywhere else -- the
upstream file opened in their own editor, the project's web page -- was never
on the screen as a block, and this does not know it: that road stays open.

**It fails open.** A transcript it cannot read, or a block it cannot rebuild,
lets the message through: blocking every message on a fault of this hook would
leave the person unable to answer the run at all, and what passes then is no
more than passes in a session without this hook. The blocked message stays in the
session's transcript file on disk (Claude Code writes it there with the
block). That file is outside the run, so the entry hook does not stop a model
from reading it: the message is kept out of the model's context, not out of
its reach. No step of the run reads its own transcript, and nothing upstream
can reach a model to ask it to.

Contract (Claude Code ``UserPromptSubmit``): read the event JSON on stdin --
``prompt``, ``transcript_path``, ``cwd`` -- and print
``{"decision": "block", "reason": ...}`` to block, nothing to let the message
through. Outside a run's working tree it does nothing
(``upstream_places.session_workspace``).
"""
import json
import os
import re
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

# The shortest shown string, counted without whitespace, that a message is held
# against. See the docstring: names are shorter, planted instructions longer.
MIN_CHARS = 20
SPACE = re.compile(r"\s+")

REASON = (
    "This message was not sent to the model. It carries {count} of the upstream "
    "lines this run showed on your screen only.\n\n"
    "Those lines come from the package's files, which nobody on the run's side "
    "wrote. The run shows them to you and keeps them away from the model that "
    "holds the tools, so that an instruction written into a file has no model "
    "to reach. Pasting a line back would hand it to that model.\n\n"
    "Point at the line instead, and send the message again without the "
    "upstream text:\n"
    "- by its number in the block, for example \"instruction-like 2 is "
    "harmless\";\n"
    "- or by its file and line, for example \"the LICENSE line 3 is the "
    "grant\".\n"
    "To ask what a line means, ask for it by its file and line; the run hands "
    "the place to the upstream reader, a model that holds no tools.")


def squeezed(text):
    return SPACE.sub("", text).casefold()


def assistant_texts(path):
    """The text of every assistant turn in the transcript, oldest first."""
    texts = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("type") != "assistant":
                continue
            content = (entry.get("message") or {}).get("content")
            if isinstance(content, str):
                texts.append(content)
            elif isinstance(content, list):
                texts += [block.get("text") or "" for block in content
                          if isinstance(block, dict)
                          and block.get("type") == "text"]
    return texts


def carried(prompt, strings):
    """How many of the shown strings the message carries."""
    whole = squeezed(prompt)
    pieces = [piece for piece in (squeezed(line) for line in prompt.splitlines())
              if len(piece) >= MIN_CHARS]
    count = 0
    for string in {squeezed(s) for s in strings}:
        if len(string) < MIN_CHARS:
            continue
        if string in whole or any(piece in string for piece in pieces):
            count += 1
    return count


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    prompt = data.get("prompt")
    transcript = data.get("transcript_path")
    if not isinstance(prompt, str) or not prompt.strip() or not transcript:
        return
    try:
        import render_excerpt
        from upstream_places import session_workspace
        workspace = session_workspace(data)
        if workspace is None:
            return
        texts = [text for text in assistant_texts(transcript) if "{{" in text]
        if not texts:
            return
        names = render_excerpt.read_names(NAMES)
        strings = render_excerpt.shown_upstream(texts, names, workspace)
    except Exception:
        return                               # fail open; see the docstring
    count = carried(prompt, strings)
    if count:
        print(json.dumps({"decision": "block",
                          "reason": REASON.format(count=count)},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
