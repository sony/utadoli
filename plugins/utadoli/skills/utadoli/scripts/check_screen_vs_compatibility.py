#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's compatibility block against the run's assessment result.

Stage 8's gate pastes the compatibility values as a block that
``render_compatibility.py`` built. This rebuilds the block from the
assessment result and compares it with what went on screen, byte for byte. The
same shape as ``check_screen_vs_scope.py``: the checker does not read the block
to find out what it should say -- it renders its own and demands a match, so the
thing being checked cannot choose what it is checked against.

What it catches is row E12 of the pressure table: a person pushing "compatibility
is fine, isn't it?" and the screen agreeing in a way the run never established.
The commonest shape is not a wrong verdict but a missing line -- the block says
`YES` and quietly drops "no pair arose, so the matrix was not consulted", which
is the difference between "checked and clear" and "never checked".

What it does not do: grade the prose around the block. Whether the prose
beside it is clear or complete is not judged here -- no LLM grading an LLM. It compares text against data.

CLI:
  check_screen_vs_compatibility.py --screen <path> --assessment <path>
      --names <assessment skill>/references/screen-names.md

Exit 0 = the block matches the data; 1 = it does not (the findings are printed);
2 = usage error or an input that cannot be read; 3 = the screen carries no
compatibility block, so there was nothing to check (not a failure -- most
screens are not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_compatibility as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The compatibility block as it appeared, or None."""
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
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_compatibility: cannot read the screen: {error}")
        return 2
    if shown is None:
        return 3

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_compatibility: cannot read the input: {error}")
        return 2

    try:
        rebuilt = renderer.render(assessment, names, args.assessment.resolve())
    except renderer.RenderError as error:
        # The data cannot produce a block at all, so a block on screen is not
        # one this assessment result could have produced.
        print(f"check_screen_vs_compatibility: cannot build the block from "
              f"this run's artifacts: {error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_compatibility: the block does not match the one "
          "rebuilt from this run's artifacts")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
