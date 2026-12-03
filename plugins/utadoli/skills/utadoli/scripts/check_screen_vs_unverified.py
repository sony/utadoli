#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's unverified block against the declaration and the report.

Stage 10's [Reply needed] screen of the five values, before the signature, shows the five
declared values no file in the run records, as a block that ``render_scope.py``
built (its values are a block because the run holds them, so the screen cannot
be allowed to say them differently). This rebuilds the block from the declaration
and the comparison report and compares it with what went on screen, byte for byte. The same shape as
``check_screen_vs_coverage.py``: the checker renders its own block and demands a
match, so the thing being checked cannot choose what it is checked against.

What it catches is a screen that shortens the list. These five are the part of
the declaration the run never verified, and the person is about to sign on them;
a block with a row taken out, or a declared value replaced, hands the signer a premise
this run did not establish and the ledger will then carry their name against it.
The commonest shape is not a wrong value but a **missing row** -- the reader
counts five in the earlier screen and four here, and has no way to tell which
reading is the run's.

This check goes with the stage's instruction to paste the block: without that
instruction the five are written out in prose, and there is no block to compare.

What it does not do: grade the prose around the block. The prose beside it is
the orchestrator's and is not judged here -- no LLM grading an LLM.
**A sentence outside the block that says the five were confirmed after all is
still not caught**; what this closes is that the reader has the run's own list on
the same screen to hold it against.

CLI:
  check_screen_vs_unverified.py --screen <path> --scope <distribution-scope.yaml>
      --report <declared-vs-built.json>
      --names <scope skill>/references/screen-names.md

Exit 0 = the block matches the data; 1 = it does not (the findings are printed);
2 = usage error or an input that cannot be read; 3 = the screen carries no
unverified block, so there was nothing to check (not a failure -- most screens
are not this screen). Needs PyYAML to read the declaration; stdlib otherwise,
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
    """The unverified block as it appeared, or None."""
    for block_id, block in screen_block.parse(text)[0]:
        if block_id == renderer.BLOCK_UNVERIFIED:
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
        print("this screen has no block of items this run cannot check "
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
        rebuilt = renderer.render_unverified(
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
