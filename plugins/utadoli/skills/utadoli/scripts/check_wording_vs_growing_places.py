#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a wording draft for sentences about a place the run is still filling.

A sentence a person confirms goes into the record under their name, and stage
10's go into the signature. **Write what no field of the run holds; point at the
field for the rest** -- the rule the draft step carries (`references/gates.md`,
Recording what a person said, step 1). This is the part of that rule a script can
hold: **a sentence must not state the size or the completeness of a place the run
keeps adding to.** Such a sentence is true when it is drafted and false by the
time it is confirmed, and it is the person's name that stands beside it.

Three places grow at every stage, so a claim about one of them *as a whole* is a
claim about how far the run has got:

    screens/    every screen the run puts up is recorded there, at every stage,
                until the run closes
    the ledger  one row per stage completion, appended until the run closes
    checks/     a check report per stage, appended until the run closes

**Naming a file inside one of them is not a claim about the place.**
"kept in the run at checks/spdx-template-matches.json" points at one file, which
does not move; "checks/ holds eight files" counts a place that is still filling.
So a mention followed by a file name is left alone.

What it catches: one stage 10 wording can hold several sentences that the run's
own state overtakes by the time the person signs -- "screens/ holds three files"
(when there are four), "the gates for stages 8, 9 and 10 put nothing on that
record" (when stage 10 has), and "stages 8, 9 and 10 do [carry a displayed list]"
(when stage 10 does not yet). All three sit in the one wording, so flagging the
wording reaches all three.

**What this does not do.** It does not judge the sentence, and it does not compare
numbers: the sentence it looks for is one whose number *differs* from the
field's, so an equality test would look the wrong way round. It says only that a
sentence talks about a place that is still filling, and leaves the wording to the
run to rewrite before the person is asked. Nor does it see a sentence that
describes such a place without naming it -- in the example above, one of the
three does exactly that ("that record", carrying back to the sentence before
it), and is reached only because it shares a wording with the two that name. The
check that does not depend on how a sentence is worded is
``check_run_moved_since_wording.py``, which watches the run instead of the text.

CLI:
  check_wording_vs_growing_places.py --wording <overrides/<stage>-wording.yaml>

Exit 0 = no wording talks about a place that is still filling; 1 = at least one
does (they are printed); 2 = usage error. Stdlib only, read-only.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import render_wording as renderer  # noqa: E402

# Why each one, so a reader can judge an addition: the run adds to it at every
# stage, so its size and its completeness are facts about the run's progress.
# `bare` says whether the word alone means the place. `checks` is an ordinary
# English plural -- "no patch step over three checks" is not about the directory --
# so only the written-out path counts; `screens` and `ledger` are not words these
# sentences use for anything else.
GROWING = {
    "screens": ("one more each time the run shows a screen (until the run closes)", True),
    "ledger": ("one more row each time a stage ends (until the run closes)", True),
    "checks": ("one more each time a stage runs a check (until the run closes)", False),
}

# A file inside the place: `checks/spdx-template-matches.json`. That points at one
# file, which does not move, so it is not a claim about the place.
INSIDE = re.compile(r"/[\w.+-]+")


def wordings(path):
    """``{name: [line, ...]}`` for every wording the draft holds.

    The name's own line is dropped: a wording called ``ack-screens-not-recorded``
    is not a sentence about ``screens/``, and the person never reads that line as
    prose.
    """
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    out = {}
    for name in renderer.confirmed_names(lines):
        start, end = scope_renderer.find_item(lines, f"wordings.{name}")
        out[name] = lines[start:end]
    return out


def mentions(body):
    """Every place this wording names as a whole, with the line it is on."""
    found = []
    for number, line in enumerate(body, start=1):
        for place, (_, bare) in GROWING.items():
            word = place if bare else place + "/"
            # A path prefix is a normal way to name the place ("<run>/screens/"),
            # so only a word character before it rules the mention out.
            for match in re.finditer(rf"(?<![\w-]){re.escape(word)}", line):
                rest = line[match.end() - (0 if bare else 1):]
                if INSIDE.match(rest):
                    continue            # a file inside it, not the place itself
                found.append((place, number, line.strip()))
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wording", required=True, type=Path,
                    help="the run's overrides/<stage>-wording.yaml")
    args = ap.parse_args(argv)

    try:
        held = wordings(args.wording)
    except (OSError, ValueError, scope_renderer.RenderError) as error:
        print(f"cannot read the wording file: {error}", file=sys.stderr)
        return 2

    problems = []
    for name, body in held.items():
        found = mentions(body)
        if not found:
            continue
        report = [f"- {name} writes about a place that grows as long as the "
                  f"run goes on, in {len(found)} places"]
        for place in GROWING:
            here = [line for spot, _, line in found if spot == place]
            if not here:
                continue
            report.append(f"    {place} ({GROWING[place][0]})")
            report += [f"      {line}" for line in here]
        problems.append("\n".join(report))

    if problems:
        print(f"fix these before confirming ({args.wording})")
        print("\n".join(problems))
        print("  How large such a place is, and what is in it, is held by the run's "
              "fields. Point at the field instead of copying it into a sentence.\n"
              "  A sentence holds what no field of the run holds "
              "(facts outside the run, and the reason for a decision).")
        return 1
    print(f"no wording writes about a place that grows as the run goes on "
          f"({len(held)} looked at)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
