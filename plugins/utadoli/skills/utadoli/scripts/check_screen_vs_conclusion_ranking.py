#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's ranking block against the order the run decided.

Stage 7's gate pastes which decision points come first, and why, as a block that
``render_conclusion_ranking.py`` built. This rebuilds the block from
the run's ordering and compares it with what went on screen, byte for byte. The
same shape as ``check_screen_vs_reach.py``: the checker renders its own block and
demands a match, so the thing being checked cannot choose what it is checked
against.

**The ranks come from the screen, not from a flag.** Which decision points went
on one screen is the orchestrator's judgement (`references/gates.md`, one
decision per screen), so nothing outside the screen knows them. The rank lines
are read back out of the pasted block using the same name table the renderer
used, and those ranks are what is rebuilt. A screen naming a rank the run never
produced therefore fails at the rebuild rather than at the comparison, and says
so in those words.

What it catches is a screen presenting an order the run did not decide. The
commonest shape is not an invented rank but a **re-ordered** one -- the run put
the licenses whose identity is unsettled first, and the pasted version leads with
the batch-approvable rows, which is exactly the failure the ordering exists to
prevent (the reader then meets the hardest items last).

**The block for what the gate approves once is checked here too**
(``conclusion/settled``). It is a second view of the same ordering, built by the
same renderer from the same name table, and it takes no argument the screen
would have to say: it is rebuilt whole and compared the same way. A screen that
shrank a count, changed a unit's license, dropped a condition that moved cells,
or swapped a sampled file for one the run did not choose is held.

What it does not do: grade the prose around the block. The prose beside it is
the orchestrator's and is not judged here -- no LLM grading an LLM.
The cell state and the reason code stay off screen, so the sentence
saying why an item needs a person is outside the block and outside this check.

CLI:
  check_screen_vs_conclusion_ranking.py --screen <path>
      --ordering <run>/gate-ordering/conclusion.json
      --names <conclusion skill>/references/screen-names.md

Exit 0 = the block matches the ordering; 1 = it does not (the findings are
printed); 2 = usage error or an input that cannot be read; 3 = the screen carries
no ranking block, so there was nothing to check (not a failure -- most screens
are not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_conclusion_ranking as renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text, block_id=renderer.BLOCK_ID):
    """The first block of that kind as it appeared, or None."""
    for found_id, block in screen_block.parse(text)[0]:
        if found_id == block_id:
            return block
    return None


def ranks_in(block, names):
    """The ranks the block presents, in the order it presents them.

    Read with the name table's own label, so the reading follows the table the
    renderer wrote the block with rather than a second copy of its layout.
    """
    label = re.escape(names.get("label.rank", ""))
    if not label:
        return []
    head = re.compile(rf"^{label}\s+(\d+)")
    found = []
    for line in block.splitlines():
        match = head.match(line)
        if match:
            rank = int(match.group(1))
            if rank not in found:
                found.append(rank)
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
    ap.add_argument("--ordering", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        text = args.screen.read_text(encoding="utf-8")
    except OSError as error:
        print(f"check_screen_vs_conclusion_ranking: cannot read the screen: {error}")
        return 2
    shown = first_block(text)
    settled = first_block(text, renderer.BLOCK_SETTLED)
    if shown is None and settled is None:
        return 3

    try:
        ordering = json.loads(args.ordering.read_text(encoding="utf-8"))
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_conclusion_ranking: cannot read the input: {error}")
        return 2

    if settled is not None:
        try:
            rebuilt = renderer.render_settled(ordering, names, args.ordering.resolve())
        except renderer.RenderError as error:
            print(f"check_screen_vs_conclusion_ranking: cannot build the block of "
                  f"what is approved once from this run's order: {error}")
            return 1
        if settled != rebuilt:
            print("check_screen_vs_conclusion_ranking: the block of what is "
                  "approved once does not match the one rebuilt from this run's "
                  "order")
            print(differences(settled, rebuilt))
            return 1
        if shown is None:
            return 0

    ranks = ranks_in(shown, names)
    if not ranks:
        print("check_screen_vs_conclusion_ranking: the block on screen has no ranked "
              "row. The block shows the order this run decided, so without a "
              "rank there is nothing to rebuild it against")
        return 1

    try:
        rebuilt = renderer.render(ordering, ranks, names, args.ordering.resolve())
    except renderer.RenderError as error:
        # The ordering cannot produce this block at all, so a block on screen is
        # not one this run could have produced.
        print(f"check_screen_vs_conclusion_ranking: cannot build the block from "
              f"this run's order: {error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_conclusion_ranking: the block does not match the one "
          "rebuilt from this run's order")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
