#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check each block of what the plan puts in the attribution file for a group
against the plan.

The block ``render_report_group_facts.py`` prints is the whole of what a
stage 9 report group's screen tells the person besides the quoted notices: a
copy that dropped a text that can be chosen, or turned "left out" into "put
in", has the person approve a file that is not the one the build writes. The
group a block is about is in the line above its opening rule, so this renders
the block again from the run's plan for that group and demands that the copy
on the screen is equal to it, byte for byte.

What it does not do: judge the prose around the block. Stage 9's guide asks
for none there; no check holds a screen to that yet.

CLI:
  check_screen_vs_report_group_facts.py --screen <path> --run <run>

Exit 0 = every such block matches; 1 = one does not (the difference is
printed); 2 = usage error, or a screen or plan that cannot be read; 3 = the
screen carries no such block. Stdlib only, read-only.
"""
import argparse
import difflib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_report_group_facts as renderer  # noqa: E402
import screen_block  # noqa: E402

HEADING = "What the plan puts in the attribution file for "


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--run", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        text = args.screen.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"check_screen_vs_report_group_facts: {error}")
        return 2
    shown = [block for block_id, block in screen_block.parse(text)[0]
             if block_id == renderer.BLOCK_ID]
    if not shown:
        return 3
    status = 0
    for block in shown:
        heading = block.splitlines()[0]
        if not heading.startswith(HEADING):
            status = 1
            print(f"the block [{renderer.BLOCK_ID}] on screen lost the line "
                  f"above it that names its group ({HEADING!r}...)")
            continue
        group = heading[len(HEADING):].strip()
        try:
            rebuilt = renderer.render(args.run, group)
        except renderer.FactsError as error:
            status = 1
            print(f"the block [{renderer.BLOCK_ID}] on screen names a group the "
                  f"plan does not hold: {error}")
            continue
        except (OSError, ValueError) as error:
            print(f"check_screen_vs_report_group_facts: {error}")
            return 2
        if block == rebuilt:
            continue
        status = 1
        diff = difflib.unified_diff(rebuilt.splitlines(), block.splitlines(),
                                    fromfile="rebuilt", tofile="on screen",
                                    lineterm="", n=1)
        print(f"the block [{renderer.BLOCK_ID}] for {group} on screen is not "
              f"what render_report_group_facts.py prints from the plan:")
        print("\n".join(list(diff)[:24]))
    return status


if __name__ == "__main__":
    sys.exit(main())
