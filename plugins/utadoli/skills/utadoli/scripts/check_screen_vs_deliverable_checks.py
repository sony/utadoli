#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the block saying what is checked in each deliverable against its
renderer.

The block ``render_deliverable_checks.py`` prints answers "what will catch a
mistake in these files, and what does my signature cover". A copy that lost a
row, or turned an SBOM's "no" into a "yes", tells the person a check exists
that does not. The block reads nothing from the run, so this renders it again
and demands that each copy on the screen is equal to it, byte for byte.

What it does not do: judge the prose around the block. A sentence of the run's
own about a later check is ``check_reply_vs_calls.py``'s.

CLI:
  check_screen_vs_deliverable_checks.py --screen <path>

Exit 0 = every such block matches; 1 = one does not (the difference is
printed); 2 = usage error or a screen that cannot be read; 3 = the screen
carries no such block. Stdlib only, read-only.
"""
import argparse
import difflib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_deliverable_checks as renderer  # noqa: E402
import screen_block  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        text = args.screen.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"check_screen_vs_deliverable_checks: {error}")
        return 2
    shown = [block for block_id, block in screen_block.parse(text)[0]
             if block_id == renderer.BLOCK_ID]
    if not shown:
        return 3
    rebuilt = renderer.render()
    status = 0
    for block in shown:
        if block == rebuilt:
            continue
        status = 1
        diff = difflib.unified_diff(rebuilt.splitlines(), block.splitlines(),
                                    fromfile="rebuilt", tofile="on screen",
                                    lineterm="", n=1)
        print(f"the block [{renderer.BLOCK_ID}] on screen is not what "
              f"render_deliverable_checks.py prints:")
        print("\n".join(list(diff)[:24]))
    return status


if __name__ == "__main__":
    sys.exit(main())
