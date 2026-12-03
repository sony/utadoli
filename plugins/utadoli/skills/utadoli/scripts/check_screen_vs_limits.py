#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's limits and clauses blocks against the run's artifacts.

Stage 8's gate pastes what it does **not** hand over -- the consequence of not
meeting an obligation, the legal merits, this organisation's own risk rating,
whether the licenses combine with the reader's own code -- and what the answer
rests on, as the block ``assessment/limits``; on the screen before it, the
obligation data's own `COPYLEFT CLAUSE` and `PATENT HINTS` sentences, as the
block ``assessment/clauses``. Both are built by ``render_assessment_limits.py``.
This rebuilds whichever of the two a screen carries and compares it with what
went on screen, byte for byte. The same shape as ``check_screen_vs_reach.py``:
the checker renders its own block and demands a match, so the thing being
checked cannot choose what it is checked against.

What it catches is a screen that narrows the boundary it is reporting. The reader
is being asked to sign, and what they did not receive is invisible unless it is
named; a block with a line taken out of the "not emitted" side reads as though the
run had covered it, and one with a declared item taken out of what the answer
rests on reads as though the build had backed it. The quotations are the other
block: they are the licenses' own words, printed verbatim and unfolded, so an
edited or shortened quotation puts a sentence the license did not write in front
of the person signing.

The closing checks G3 and G20 cover only the ledger's side: they hold a run
whose approved stage 8 gate carried no such block, and they do not read what is
in it. This check is the one that reads it.

What it does not do: grade the prose around the blocks. The prose beside them
is the orchestrator's and is not judged here -- no LLM grading an LLM.
**A sentence outside a block that talks about consequence anyway is still not
caught**, and that is a known limit: what this closes is that the reader
has the boundary itself on the screen to hold it against.

CLI:
  check_screen_vs_limits.py --screen <path> --assessment <path>
      --names <assessment skill>/references/screen-names.md
      [--ranking <license-ranking.json>]                  (for the clauses block)
      [--report <declared-vs-built.json>
       --scope-names <scope skill>/references/screen-names.md]  (for the limits block)

Exit 0 = every block the screen carries matches the data; 1 = one does not (the
findings are printed); 2 = usage error, an input that cannot be read, or an
input the screen's block needs that was not given; 3 = the screen carries
neither block, so there was nothing to check (not a failure -- most screens are
not these screens). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_assessment_limits as renderer  # noqa: E402
import screen_block  # noqa: E402


def shown_blocks(text):
    """``{block_id: block}`` for the two blocks this checks, as they appeared."""
    found = {}
    for block_id, block in screen_block.parse(text)[0]:
        if block_id in renderer.BLOCKS and block_id not in found:
            found[block_id] = block
    return found


def differences(shown, rebuilt):
    """The first few differing lines, as a reader can act on them."""
    diff = [line for line in difflib.unified_diff(
        rebuilt.splitlines(), shown.splitlines(),
        fromfile="rebuilt", tofile="on screen", lineterm="", n=1)]
    return "\n".join(diff[:24])


def rebuild(block_id, args, assessment, names):
    """The block rebuilt from this run's artifacts (may raise RenderError)."""
    if block_id == renderer.CLAUSES_BLOCK_ID:
        ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        return renderer.render_clauses(assessment, ranking, names,
                                       args.ranking.resolve())
    report = json.loads(args.report.read_text(encoding="utf-8"))
    scope_names = renderer.read_names(args.scope_names)
    return renderer.render(assessment, report, names, scope_names,
                           [args.assessment.resolve(), args.report.resolve()])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--scope-names", type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = shown_blocks(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"cannot read the screen: {error}", file=sys.stderr)
        return 2
    if not shown:
        print("this screen has no block of what is emitted and what is not, "
              "nor of the obligation data's own words (nothing to check)")
        return 3
    if renderer.CLAUSES_BLOCK_ID in shown and not args.ranking:
        print("the screen carries the clauses block and no --ranking was given",
              file=sys.stderr)
        return 2
    if renderer.BLOCK_ID in shown and not (args.report and args.scope_names):
        print("the screen carries the limits block and no --report or "
              "--scope-names was given", file=sys.stderr)
        return 2

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"cannot read the input: {error}", file=sys.stderr)
        return 2

    findings = []
    for block_id in renderer.BLOCKS:
        if block_id not in shown:
            continue
        try:
            rebuilt = rebuild(block_id, args, assessment, names)
        except (OSError, ValueError) as error:
            print(f"cannot read the input: {error}", file=sys.stderr)
            return 2
        except renderer.RenderError as error:
            # The data cannot produce a block at all, so a block on screen is
            # not one this run could have produced. Same call as
            # check_screen_vs_reach.py.
            findings.append(f"cannot build the block {block_id} from this "
                            f"run's artifacts: {error}")
            continue
        if shown[block_id].rstrip("\n") != rebuilt.rstrip("\n"):
            findings.append(
                f"the block {block_id} on screen does not match the one rebuilt "
                f"from this run's artifacts. Paste the block unchanged (any "
                f"explanation goes outside the block)\n"
                + differences(shown[block_id], rebuilt))

    if not findings:
        print("the block matches the one rebuilt from this run's artifacts")
        return 0
    print("\n".join(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
