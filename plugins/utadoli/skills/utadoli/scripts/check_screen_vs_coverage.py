#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's coverage block against the declaration and the comparison
report.

Stage 8's screen of the declared premise shows the six declared `usage` values and how far this
run was able to check each one, as a block that ``render_scope.py`` built. This
rebuilds the block from the declaration and the report and compares it with what went on screen, byte for byte. The same shape as
``check_screen_vs_reach.py``: the checker renders its own block and demands a
match, so the thing being checked cannot choose what it is checked against.

What it catches is a screen claiming more backing than the run has. The six
decide which obligations the whole run selects, and most of them are facts about
what is provided that no file in the run records -- so a screen that presents all six
as confirmed hands the reader a premise nobody established. The commonest shape
is not a wrong value but a **raised** state: *not checked* replaced with
*checked*, or the tally line edited to say fewer unchecked items than there are.

What it does not do: grade the prose around the block. The prose beside it is
the orchestrator's and is not judged here -- no LLM grading an LLM.
**A sentence outside the block that says the declaration is fully confirmed is
still not caught**: what this closes is that the reader now has the run's own
count on the same screen to hold it against.

CLI:
  check_screen_vs_coverage.py --screen <path> --scope <distribution-scope.yaml>
      --report <declared-vs-built.json>
      --names <scope skill>/references/screen-names.md

Exit 0 = the block matches the data; 1 = it does not (the findings are printed);
2 = usage error or an input that cannot be read; 3 = the screen carries no
coverage block, so there was nothing to check (not a failure -- most screens are
not this screen). Needs PyYAML to read the declaration; stdlib otherwise,
read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The coverage block as it appeared, or None."""
    for block_id, block in screen_block.parse(text)[0]:
        if block_id == renderer.BLOCK_COVERAGE:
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
    ap.add_argument("--scope", required=True, type=Path)
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"cannot read the screen: {error}", file=sys.stderr)
        return 2
    if shown is None:
        print("this screen has no block of how far the run checked "
              "(nothing to check)")
        return 3

    try:
        import yaml
    except ImportError:
        print("PyYAML is required (to read the declaration file)", file=sys.stderr)
        return 2
    try:
        scope = yaml.safe_load(args.scope.read_text(encoding="utf-8")) or {}
        report = json.loads(args.report.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"cannot read the input: {error}", file=sys.stderr)
        return 2

    try:
        rebuilt = renderer.render_coverage(
            scope, report, names,
            [args.scope.resolve(), args.report.resolve()])
    except renderer.RenderError as error:
        print(f"cannot rebuild the block: {error}", file=sys.stderr)
        return 2

    if shown.rstrip("\n") == rebuilt.rstrip("\n"):
        print("the block matches the one rebuilt from the declaration and the comparison record")
        return 0

    print("the block on screen does not match the one rebuilt from the declaration and the comparison record. "
          "Paste the block unchanged (any explanation goes outside the block)")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
