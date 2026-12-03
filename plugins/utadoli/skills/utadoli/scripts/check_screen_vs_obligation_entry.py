#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's obligation-entry blocks against the run's own files.

When a person asks what a condition would require, the orchestrator pastes the
obligation data's entry as a block that ``render_obligation_entry.py`` built.
This rebuilds the block for every distribution unit in the assessment result and
compares each block on the screen with them, byte for byte. The same shape as
``check_screen_vs_reach.py``: the checker renders its own block and demands a
match, so the thing being checked cannot choose what it is checked against.

What it catches is a screen that moved a condition, dropped an obligation, or
put a mark the run never recorded -- the mistake this block exists for (saying
that modifying zlib changes what binary delivery requires, while the entry
attaches ``Software modification`` only under ``Source code delivery``) would have to be
written into the tree itself to reach the screen, and this is where it stops.

What it does not do: grade the prose below the block. **A sentence outside the
block that misreads the tree is still not caught** here; what this closes is
that the reader has the data's own tree on the same screen to hold it against.
The check that reads every reply for what this tool does not say
(``check_wording_vs_obligations.py --unsaid-only``) runs beside it.

CLI:
  check_screen_vs_obligation_entry.py --screen <path> --assessment <path>
      --ranking <license-ranking.json> --root <workspace root>
      --names <assessment skill>/references/screen-names.md
      [--sentences <assessment skill>/references/screen-sentences.md]

``--sentences`` defaults to the table beside ``--names``, as the renderer's does.

Exit 0 = every block matches a unit's rebuild; 1 = one does not (the findings
are printed); 2 = usage error or an input that cannot be read; 3 = the screen
carries no such block, so there was nothing to check (not a failure -- most
screens are not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_obligation_entry as renderer  # noqa: E402
import screen_block  # noqa: E402


def blocks_on(text):
    """Every obligation-entry block as it appeared."""
    return [block for block_id, block in screen_block.parse(text)[0]
            if block_id == renderer.BLOCK_ID]


def differences(shown, rebuilt):
    """The first few differing lines, as a reader can act on them."""
    diff = [line for line in difflib.unified_diff(
        rebuilt.splitlines(), shown.splitlines(),
        fromfile="rebuilt", tofile="on screen", lineterm="", n=1)]
    return "\n".join(diff[:24])


def closest(shown, rebuilt):
    """The rebuild that shares the most lines with what was shown."""
    return max(rebuilt, key=lambda candidate: difflib.SequenceMatcher(
        None, candidate.splitlines(), shown.splitlines()).ratio())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", required=True, type=Path)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    ap.add_argument("--sentences", type=Path)
    args = ap.parse_args(argv)

    try:
        shown = blocks_on(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_obligation_entry: cannot read the screen: {error}")
        return 2
    if not shown:
        return 3

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
        handed = renderer.read_handed(
            renderer.sentences_path(args.names, args.sentences))
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_obligation_entry: cannot read the input: {error}")
        return 2

    rebuilt, errors = [], []
    for unit in assessment.get("units") or []:
        try:
            rebuilt.append(renderer.render(assessment, ranking, args.root,
                                           unit.get("unit"), names, handed))
        except (renderer.RenderError, OSError, ValueError) as error:
            errors.append(f"{unit.get('unit')}: {error}")
    if not rebuilt:
        # The data cannot produce a block at all, so a block on screen is not
        # one this run could have produced.
        print("check_screen_vs_obligation_entry: cannot build the block from "
              "this run's artifacts: " + "; ".join(errors or ["no unit"]))
        return 1

    for block in shown:
        if block in rebuilt:
            continue
        print("check_screen_vs_obligation_entry: the block does not match the "
              "one rebuilt from this run's artifacts")
        print(differences(block, closest(block, rebuilt)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
