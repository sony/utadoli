#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's reach block against the run's license ranking.

Stage 8's gate pastes how far each concluded license reaches as a block that
``render_reach.py`` built. This rebuilds the block from the ranking
and the assessment result and compares it with what went on screen, byte for
byte. The same shape as ``check_screen_vs_compatibility.py``: the checker
renders its own block and demands a match, so the thing being checked cannot
choose what it is checked against.

What it catches is a screen stating a reach the run never established. The
commonest shape is not a wrong value but a **replaced** one -- the block says
the obligation data narrows nothing, and the pasted version says the license is
per-file, which is a limit the pinned data has no word for and which no source
in this run asserted.

What it does not do: grade the prose around the block. The prose beside it is
the orchestrator's and is not judged here -- no LLM grading an LLM.
**A sentence outside the block that adds a limit is still not caught**: what
this closes is that the reader now has the
run's own value on the same screen to hold it against.

CLI:
  check_screen_vs_reach.py --screen <path> --assessment <path>
      --ranking <license-ranking.json>
      --names <assessment skill>/references/screen-names.md

Exit 0 = the block matches the data; 1 = it does not (the findings are printed);
2 = usage error or an input that cannot be read; 3 = the screen carries no reach
block, so there was nothing to check (not a failure -- most screens are not this
screen). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_reach as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The reach block as it appeared, or None."""
    for block_id, block in screen_block.parse(text)[0]:
        if block_id == renderer.BLOCK_ID:
            return block
    return None


def differences(shown, rebuilt):
    """The first few differing lines, as a reader can act on them."""
    diff = [line for line in difflib.unified_diff(
        rebuilt.splitlines(), shown.splitlines(),
        fromfile="rebuilt", tofile="on screen", lineterm="", n=1)]
    return "\n".join(diff[:24])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_reach: cannot read the screen: {error}")
        return 2
    if shown is None:
        return 3

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_reach: cannot read the input: {error}")
        return 2

    try:
        rebuilt = renderer.render(assessment, ranking, names,
                                  args.ranking.resolve())
    except renderer.RenderError as error:
        # The data cannot produce a block at all, so a block on screen is not
        # one this run could have produced.
        print(f"check_screen_vs_reach: cannot build the block from this run's artifacts: "
              f"{error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_reach: the block does not match the one "
          "rebuilt from this run's artifacts")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
