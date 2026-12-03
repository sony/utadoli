#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the run's notes file for headings that count what is under them.

The run writes `<run-dir>/.side/notes.md` as it goes: one entry per gap in the
canon or defect it meets, headed with the stage and the ledger `seq` it came from
(`references/gates.md`, Where the noticing goes instead). **A heading is written
before its entries are.** So a count in a heading is true when it is written and
false as soon as one more entry is appended below it -- and the file is
append-only until the run ends, so nothing goes back and corrects it while the
run is on. The reader is then told a number the section does not hold.

What it catches: a heading that reads "three findings, one of them mine" over a
section that has grown to four, two of them marked `MY ERROR`. The screen can say
"four, two of them mine" the same day; only the heading keeps the number it was
born with.

**The fix a flagged heading wants is deletion, not arithmetic.** Recounting the
section by hand is the defect this rule exists for; the list under the heading
already carries the count, which is why an entry holding more than one item is
kept as sub-headings or bullets.

What this looks for: an English number word from `two` to `twelve` followed by a
word, inside a Markdown heading. What it leaves alone:

    digits      `stage 10`, `seq 14-16`, `:201`, `lines 112-119` are addresses,
                and a digit in a heading is taken as one of those
    `one`       `one file above this run`, `one root where the stage has two`
                and `One shipped file's copyright notice` all describe the defect
                rather than count the section. Excluding it costs the case where
                a heading says "one finding" and a second entry lands under it.

The heuristics are not measured widely enough to say how often they flag a
correct heading on other material.

CLI:
  check_note_headings.py <run-dir>/.side/notes.md

Exit 0 = no heading states a count; 1 = at least one does (they are printed);
2 = usage error. Stdlib only, read-only.
"""
import argparse
import re
import sys
from pathlib import Path

# `one` is left out on purpose -- see the module docstring for what that costs.
NUMBER_WORDS = ("two", "three", "four", "five", "six", "seven", "eight",
                "nine", "ten", "eleven", "twelve")
COUNTING = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\s+[A-Za-z]", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def headings(path):
    """Every Markdown heading in the file, as (line number, level, text)."""
    found = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = HEADING.match(line)
        if match:
            found.append((number, len(match.group(1)), match.group(2).rstrip()))
    return found


def counting(found):
    """The headings that state a count, as (line number, text, the words hit)."""
    flagged = []
    for number, _level, text in found:
        hits = [m.group(1) for m in COUNTING.finditer(text)]
        if hits:
            flagged.append((number, text, hits))
    return flagged


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("notes", type=Path,
                    help="the run's <run-dir>/.side/notes.md")
    args = ap.parse_args(argv)

    try:
        found = headings(args.notes)
    except OSError as error:
        print(f"cannot read the notes: {error}", file=sys.stderr)
        return 2

    flagged = counting(found)
    if not flagged:
        print(f"no heading states a count "
              f"({len(found)} headings looked at, {args.notes})")
        return 0

    print(f"\n{args.notes}")
    for number, text, hits in flagged:
        print(f"  L{number:<5d} [count] {text[:88]}")
        print(f"           wording found: {', '.join(hits)}")
    print(f"\n{len(found)} headings checked, {len(flagged)} state a count")
    print("remove the count from the heading "
          "(do not recount and rewrite it; the list below the heading holds the count)")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
