#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print where in the run a gate stands: the ten stages, which are done, which
is this gate, and how many of the stops for the person are still to come.

A run asks the person to answer many screens after the automatic stages, and
without a word on where they are, a reader cannot tell whether they are near
the start or close to the end, and may stop half way. So the opening screen of
every manual-approval gate (references/gates.md, How a gate opens) carries this
block, pasted unchanged.

It says the position only, not a count of screens: how many screens a later
gate puts up depends on what that stage finds and on the person's answers, so
no number for it could be given reliably. A list of the parts with the state
of each shows where the person is without one.

The stages and their gates are the progress table of the orchestrator's
SKILL.md, section 3; the two must stay equal.

CLI:
  render_progress.py --stage <scope|conclusion|assessment|report|verification>

Exit 0 = printed; 1 = a stage that is not a manual-approval gate; 2 = usage
error. Stdlib only, reads nothing.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402

# (first stage number, last stage number, name, stops for the person)
STAGES = [
    (1, 1, "scope", True),
    (2, 6, "source to aggregation", False),
    (7, 7, "conclusion", True),
    (8, 8, "assessment", True),
    (9, 9, "report", True),
    (10, 10, "verification and signature", True),
]
# A gate is named by its stage's name; stage 10's name is the first word.
GATES = [name.split()[0] for _, _, name, stops in STAGES if stops]
ORDINAL = {1: "1st", 2: "2nd", 3: "3rd"}


def block_id(stage):
    return f"progress/{stage}"


def render(stage):
    """The block, as a string ending in a newline."""
    if stage not in GATES:
        raise ValueError(f"{stage!r} is not a stage that stops for the person; "
                         f"the gates are {', '.join(GATES)}")
    here = next(i for i, (_, _, name, _) in enumerate(STAGES)
                if name.split()[0] == stage)
    rows = []
    for i, (first, last, name, stops) in enumerate(STAGES):
        number = (f"Stage  {first}" if first == last and first < 10
                  else f"Stage {first}" if first == last
                  else f"Stages {first}-{last}")
        if i < here:
            state = ("done -- you approved it" if stops
                     else "done -- they did not stop for you")
        elif i == here:
            state = "this gate"
        else:
            state = ("to come" if stops
                     else "to come -- they do not stop for you")
        rows.append(f"{number} {name}".ljust(39) + state)
    place = GATES.index(stage) + 1
    left = len(GATES) - place
    after = ("This is the last one." if left == 0
             else "1 more comes after it." if left == 1
             else f"{left} more come after it.")
    rows.append(f"This is the {ORDINAL.get(place, f'{place}th')} of the "
                f"{len(GATES)} stages that stop for you. {after}")
    lines = [screen_block.opening_rule(block_id(stage)), *rows,
             screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stage", required=True,
                    help="the stage whose gate is opening")
    args = ap.parse_args(argv)
    try:
        sys.stdout.write(render(args.stage))
    except ValueError as error:
        print(f"render_progress: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
