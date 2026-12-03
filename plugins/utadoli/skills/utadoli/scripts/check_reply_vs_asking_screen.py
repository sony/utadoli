#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check that the word that turns a page was not taken as an answer.

A screen that tells ends with the ``go-on`` sentence ("say "next", and the next
one comes up"), so "next" is the word a reader learns for moving on. A screen
that asks ends with numbered choices instead, and **"next" is not one of them**
("next" is not a gate's answer and is not recorded). When a reader
types "next" at a screen that asks, the run is not to pick a choice for them
-- picking one would put the run's decision into the record as the person's.
It puts the same question up again and says which answers it takes
(``references/gates.md``, Offer the answer as numbered choices).

What this checks, given the reply the person answered, what they typed, and
what the run put out after it:

1. The reply ended on a screen that asks -- a [Confirm], [Approve] or
   [Reply needed] frame -- with two or more numbered choices.
2. What the person typed is the go-on word and nothing else.
3. Then what the run put out after it must carry that screen again: a frame of
   the same label whose title line or numbered choices are the same. When the
   screen carries a block of the table of gate screens (``gate/<key>``),
   the block itself has to come again, values and all: every
   screen of one key has the same choices, so the next item's screen would
   otherwise pass as this one put up again.

What it does not do: judge any other reply that is not a number. "Yes" or "the
first one" can mean a choice, and telling which is the run's reading of the
person. The go-on word is the one reply whose meaning the tool itself taught.
The word is read from the ``go-on`` row of ``stop-sentences.md``, so a reader
answering in a language the run translated that sentence into is not caught.

CLI:
  check_reply_vs_asking_screen.py --asked <path> --person <path> --reply <path>
                                  --sentences <stop-sentences.md>

Exit 0 = the screen was put up again (or nothing to check); 1 = the run moved
on (the finding is printed); 2 = usage error; 3 = the person's reply was not
the go-on word at a screen that asks, so there was nothing to check. Stdlib
only, read-only.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_screen  # noqa: E402
import screen_block  # noqa: E402

ASKING = ("Confirm", "Approve", "Reply needed")
CHOICE = re.compile(r"^\s*(\d+)\.\s+\S")
GO_ON_ROW = re.compile(r"^\|\s*`go-on`\s*\|([^|]*)\|")
QUOTED_WORD = re.compile(r"[\"“]([^\"”]+)[\"”]")


def go_on_word(sentences):
    """The word the ``go-on`` sentence tells the reader to say, lower case."""
    for line in sentences.read_text(encoding="utf-8").splitlines():
        row = GO_ON_ROW.match(line)
        if row:
            word = QUOTED_WORD.search(row.group(1))
            if word:
                return word.group(1).strip().lower()
    return None


def gate_of(frame):
    """The frame's one ``gate/`` block as ``(key, lines)``, or ``None``."""
    blocks = gate_screen.gate_blocks("\n".join(line for _, line in frame.body))
    if len(blocks) != 1:
        return None
    key, lines = blocks[0]
    return key, tuple(line.rstrip() for line in lines)


def asking_screen(text):
    """``(label, title, choices, gate)`` of the screen ``text`` ends on, if it
    asks. ``gate`` is its ``gate/`` block (``gate_of``), or ``None``.

    Only the last screen counts: a reply puts its screens up one at a time and
    the reader answers the one in front of them, which is the last."""
    screens = [frame for frame in screen_block.frames(text)
               if frame.kind == "screen" and frame.closed is not None]
    if not screens or screens[-1].label not in ASKING:
        return None
    last = screens[-1]
    title = next((line.strip() for number, line in last.body
                  if number == last.label_line), "")
    choices = tuple(" ".join(line.split()) for _, line in last.body
                    if CHOICE.match(line))
    if len(choices) < 2:
        return None
    return last.label, title, choices, gate_of(last)


def put_up_again(screen, text):
    """Whether ``text`` carries ``screen`` again (same label, and the same
    title or the same choices: a run asking again may reword one of them)."""
    label, title, choices, gate = screen
    for frame in screen_block.frames(text):
        if frame.kind != "screen" or frame.label != label:
            continue
        if gate is not None:
            if gate_of(frame) == gate:
                return True
            continue
        again = next((line.strip() for number, line in frame.body
                      if number == frame.label_line), "")
        again_choices = tuple(" ".join(line.split()) for _, line in frame.body
                              if CHOICE.match(line))
        if again == title or again_choices == choices:
            return True
    return False


def typed_word(text):
    """What the person typed, without case, quotes, end punctuation or space."""
    return text.strip().strip("\"'“”‘’").strip().rstrip(".!。！").strip().lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--asked", required=True, type=Path)
    parser.add_argument("--person", required=True, type=Path)
    parser.add_argument("--reply", required=True, type=Path)
    parser.add_argument("--sentences", required=True, type=Path)
    args = parser.parse_args()
    try:
        asked = args.asked.read_text(encoding="utf-8")
        person = args.person.read_text(encoding="utf-8")
        reply = args.reply.read_text(encoding="utf-8")
        word = go_on_word(args.sentences)
    except OSError as error:
        print(f"cannot read: {error}", file=sys.stderr)
        return 2
    if not word:
        print("no go-on word in the sentence table", file=sys.stderr)
        return 2

    screen = asking_screen(asked)
    if screen is None or typed_word(person) != word:
        return 3
    if put_up_again(screen, reply):
        return 0
    label, title, choices, _ = screen
    print(f'The person answered "{person.strip()}" at a [{label}] screen '
          f"({title}). That word turns the page on a screen that tells; "
          f"it is not one of this screen's choices, so it is not an answer "
          f"(references/gates.md, Offer the answer as numbered choices). Do "
          f"not choose for the person and do not go on. Put the same screen up "
          f"again, with one line above it saying it needs one of its numbers "
          f"({', '.join(c.split('.')[0].strip() for c in choices)}).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
