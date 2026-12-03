#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's built-from block against the run's report plan.

Stage 9 report's first stop pastes, as a block ``render_report_plan.py`` built,
where each licence's text is taken from. This rebuilds the block from the run
and compares it with what went on screen, byte for byte -- the same shape as
``check_screen_vs_reach.py``: the checker renders its own block, so the thing
being checked cannot choose what it is checked against.

What it catches is a screen that gives a file or lines the build does not take
-- a licence document the build takes whole said as the span the scanner
matched -- or an obligation count stage 8 assessment did not record.

What it does not do: grade the prose around the block, which is the
orchestrator's.

CLI:
  check_screen_vs_report_plan.py --screen <path> --run <run dir>
      --names <report skill>/references/screen-names.md

Exit 0 = the block matches the run; 1 = it does not, or the run cannot build
one (the findings are printed); 2 = usage error or a screen that cannot be
read; 3 = the screen carries no built-from block (not a failure -- most screens
are not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_report_plan as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The built-from block as it appeared, or None."""
    for block_id, block in screen_block.parse(text)[0]:
        if block_id == renderer.BLOCK_ID:
            return block
    return None


def differences(shown, rebuilt):
    """The first few differing lines, as a reader can act on them."""
    diff = list(difflib.unified_diff(
        rebuilt.splitlines(), shown.splitlines(),
        fromfile="rebuilt", tofile="on screen", lineterm="", n=1))
    return "\n".join(diff[:24])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except OSError as error:
        print(f"check_screen_vs_report_plan: cannot read an input: {error}")
        return 2
    if shown is None:
        return 3

    try:
        rebuilt = renderer.render(args.run, names)
    except renderer.RenderError as error:
        print("check_screen_vs_report_plan: cannot build the block from this "
              f"run's files: {error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_report_plan: the block does not match the one "
          "rebuilt from this run's files")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
