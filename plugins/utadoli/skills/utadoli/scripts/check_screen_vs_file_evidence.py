#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's per-file block against what the run recorded for those files.

Stage 7's gate opens files one at a time and pastes what the scanner read as a
block that ``render_file_evidence.py`` built. This rebuilds the block
from the run's own two records and compares it with what went on screen, byte for
byte. The same shape as ``check_screen_vs_conclusion_ranking.py``: the checker
renders its own block and demands a match, so the thing being checked cannot
choose what it is checked against.

**The paths come from the screen, not from a flag.** Which files went on one
screen is the orchestrator's judgement (`references/gates.md`, one decision per
screen), so nothing outside the screen knows them. The file lines are read back
out of the pasted block using the same name table the renderer used, and those
paths are what is rebuilt. A screen naming a file the run never read therefore
fails at the rebuild rather than at the comparison, and says so in those words.

What it catches is a screen saying something about
a file that the run's record does not say. The commonest is not an invented file
but an **edited count** -- a zero written beside a row the run recorded a match
for -- which is what a byte comparison is for.

What it does not do: grade the prose around the block. The prose beside it is
the orchestrator's and is not judged here -- no LLM grading an LLM.
Whether the orchestrator drew the right conclusion from these values is the
person's to judge at the gate, which is why the values are on the screen at all.

CLI:
  check_screen_vs_file_evidence.py --screen <path>
      --interpretation <run>/stages/interpretation-result.json
      --scan <run>/stages/scan-result.json
      --names <conclusion skill>/references/screen-names.md

Exit 0 = the block matches the records; 1 = it does not (the findings are
printed); 2 = usage error or an input that cannot be read; 3 = the screen carries
no per-file block, so there was nothing to check (not a failure -- most screens
are not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_file_evidence as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The per-file block as it appeared, or None."""
    for block_id, block in screen_block.parse(text)[0]:
        if block_id == renderer.BLOCK_ID:
            return block
    return None


def paths_in(block, names):
    """The paths the block presents, in the order it presents them.

    Read with the name table's own label, so the reading follows the table the
    renderer wrote the block with rather than a second copy of its layout.
    """
    label = re.escape(names.get("label.file", ""))
    if not label:
        return []
    head = re.compile(rf"^{label}:\s+(\S.*)$")
    found = []
    for line in block.splitlines():
        match = head.match(line)
        if match:
            path = match.group(1).strip()
            if path not in found:
                found.append(path)
    return found


def differences(shown, rebuilt):
    """The first few differing lines, as a reader can act on them."""
    diff = [line for line in difflib.unified_diff(
        rebuilt.splitlines(), shown.splitlines(),
        fromfile="rebuilt", tofile="on screen", lineterm="", n=1)]
    return "\n".join(diff[:24])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--interpretation", required=True, type=Path)
    ap.add_argument("--scan", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_file_evidence: cannot read the screen: {error}")
        return 2
    if shown is None:
        return 3

    try:
        interpretation = json.loads(args.interpretation.read_text(encoding="utf-8"))
        scan = json.loads(args.scan.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_file_evidence: cannot read the input: {error}")
        return 2

    paths = paths_in(shown, names)
    if not paths:
        print("check_screen_vs_file_evidence: the block on screen has no file "
              "row. The block shows what this run read from each file, so "
              "without a file there is nothing to rebuild it against")
        return 1

    try:
        rebuilt = renderer.render(interpretation, scan, paths, names,
                                  args.interpretation.resolve(),
                                  args.scan.resolve())
    except renderer.RenderError as error:
        # The records cannot produce this block at all, so a block on screen is
        # not one this run could have produced.
        print(f"check_screen_vs_file_evidence: cannot build the block from "
              f"this run's records: {error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_file_evidence: the block does not match the one "
          "rebuilt from this run's records")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
