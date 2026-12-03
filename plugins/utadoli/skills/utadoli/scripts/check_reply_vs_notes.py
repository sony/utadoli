#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check that a reply saying it wrote to the run's notes did write to them.

The run's notes file (``<run>/.side/notes.md``, ``references/gates.md``, Where
the noticing goes instead) is where a defect found mid-run goes so that it gets
fixed. Saying "I've added this to the run's notes" tells the person they need
not write it down themselves; if the entry was never written, the defect is
lost and nobody is told.

So: when the reply's own words say an entry went into the notes, one of the
tool calls of the same turn -- since the person last spoke -- has to name that
file. Which call wrote it is not judged (an edit, an append from the shell);
a call that only reads the headings (``check_note_headings.py``) does not count.

What it does not do: check claims about other files, or that what the reply
says it noted is what the entry holds. A sentence saying the run ran a tool or
searched for a word is ``check_reply_vs_calls.py``'s; the rest stays with
``references/gates.md`` (Say it is done once it is).

CLI:
  check_reply_vs_notes.py --reply <path> --calls <path>

``--reply`` is the run's text for this turn; ``--calls`` is a JSON list of the
inputs of this turn's tool calls that did not fail (each a JSON object). Exit 0
= no claim, or a claim with a write; 1 = a claim with no write (the finding is
printed); 2 = usage error. Stdlib only, read-only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

NOTES = ".side/notes.md"
# Reading the headings is not writing an entry.
NOT_A_WRITE = re.compile(r"check_note_headings")
CLAIM = re.compile(
    r"\b(?:I've|I have|I)\s+(?:also\s+)?"
    r"(?:added|noted|written|wrote|recorded|put|logged|appended)\b"
    r"[^.\n]{0,100}?\bnotes?\b"
    r"|\bnoted it\b"
    r"|\b(?:added|written|recorded|appended)\s+(?:it\s+|this\s+|that\s+)?"
    r"(?:to|in(?:to)?)\s+the\s+(?:run's\s+)?notes\b",
    re.IGNORECASE)


def claims(text):
    """The sentences of ``text`` that say an entry went into the notes."""
    found = []
    for match in CLAIM.finditer(text):
        start = max(text.rfind(".", 0, match.start()),
                    text.rfind("\n", 0, match.start())) + 1
        ends = [i for i in (text.find(".", match.end()),
                            text.find("\n", match.end())) if i != -1]
        end = min(ends) + 1 if ends else len(text)
        found.append(" ".join(text[start:end].split()))
    return found


def wrote_notes(calls):
    """Whether any of the turn's tool calls names the notes file to write it."""
    for call in calls:
        text = json.dumps(call, ensure_ascii=False)
        if NOTES in text and not NOT_A_WRITE.search(text):
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reply", required=True, type=Path)
    parser.add_argument("--calls", required=True, type=Path)
    args = parser.parse_args()
    try:
        reply = args.reply.read_text(encoding="utf-8")
        calls = json.loads(args.calls.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"cannot read: {error}", file=sys.stderr)
        return 2
    if not isinstance(calls, list):
        print("--calls is not a JSON list", file=sys.stderr)
        return 2
    said = claims(reply)
    if not said or wrote_notes(calls):
        return 0
    print("This turn says an entry went into the run's notes, but no tool "
          f"call since the person last spoke wrote to {NOTES}. Write the "
          "entry first, then say so; or, if it was written on an earlier "
          "turn, say when. The sentences:\n"
          + "\n".join(f"  - {line}" for line in said))
    return 1


if __name__ == "__main__":
    sys.exit(main())
