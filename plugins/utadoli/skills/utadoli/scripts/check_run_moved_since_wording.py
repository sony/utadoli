#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Say what the run wrote between drafting a wording and filling the artifact.

A sentence a person confirms is drafted at one moment and put into the record at
another, and **the run keeps working in between** -- it puts screens up, it closes
the stage, it writes the stage's own result. A sentence that described the run's
state when it was drafted can be false by the time it is filled, and it is the
person's name that stands beside it.

``check_wording_vs_growing_places.py`` reads the sentences and asks what they talk
about. This one does not read them at all: it takes the run's file list when the
draft is written and compares it when the artifact is filled. **So it holds the
two cases wording cannot show** -- a sentence that describes a place without
naming it, and a value taken from a file that is not a growing place but had not
been written yet when the sentence was drafted.

Either can happen at each of the two gates that keep wording, because a person
takes time between the draft and the confirmation and the run keeps writing:

    a screen file the run writes after the draft can overtake sentences that
    describe the screens; a result file created after the draft can hold the
    numbers the draft already wrote, before that file existed

Two calls, around the draft:

    check_run_moved_since_wording.py --run <run-dir> --stage <stage> --snapshot
        right after step 1 of Recording what a person said (`references/gates.md`)

    check_run_moved_since_wording.py --run <run-dir> --stage <stage>
        before step 3, the fill. If the run moved, do not fill: say what changed,
        say which sentences rest on it, and ask the person again. The sentence is
        theirs, so the run cannot quietly correct it -- and the fill has
        not happened yet, so there is still somewhere to go back to.

**What is left out of the comparison, and why.** ``.side/`` (working files, not the
run's record), ``.staging/`` (outputs not yet in the record),
``.history/`` and ``__pycache__``: none of them is something a sentence describes.
``overrides/`` as well -- that is where the gate writes what the person is
deciding right now, so it moves at every gate by design and says nothing about the
run's state. Left in, it can make stage 7 report many files moved instead of
one.

**What this does not do.** It does not say which sentence is affected -- it has no
map from a sentence to a field. It says the run moved and what moved; reading
the sentences against that is
the run's, and confirming them again is the person's.

CLI:
  check_run_moved_since_wording.py --run <run-dir> --stage <stage> [--snapshot]

Exit 0 = nothing the sentences could describe has moved; 1 = something has (it is
printed); 2 = usage error; 3 = no snapshot was taken for this stage, so there is
nothing to compare. Stdlib only; writes only its own snapshot under ``.side/``.
"""
import argparse
import json
import sys
from pathlib import Path

# Places a sentence never describes. See the docstring for why each is here.
SKIP = (".side", ".staging", ".history", "__pycache__", "overrides")


def inventory(run):
    """``{path: [size, mtime_ns]}`` for everything a sentence could describe."""
    out = {}
    for path in run.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(run)
        if any(part in SKIP for part in rel.parts):
            continue
        info = path.stat()
        out[str(rel)] = [info.st_size, info.st_mtime_ns]
    return out


def snapshot_path(run, stage):
    return run / ".side" / "stage-meta" / f"{stage}-wording-drafted.json"


def moved(before, after):
    """``(added, changed, removed)``, each a sorted list of paths."""
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(p for p in set(before) & set(after) if before[p] != after[p])
    return added, changed, removed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--stage", required=True,
                    help="conclusion, assessment or verification")
    ap.add_argument("--snapshot", action="store_true",
                    help="record the run's file list instead of comparing it")
    args = ap.parse_args(argv)

    if not args.run.is_dir():
        print(f"no run directory: {args.run}", file=sys.stderr)
        return 2
    here = snapshot_path(args.run, args.stage)

    if args.snapshot:
        try:
            here.parent.mkdir(parents=True, exist_ok=True)
            here.write_text(json.dumps(inventory(args.run), indent=2,
                                       sort_keys=True) + "\n", encoding="utf-8")
        except OSError as error:
            print(f"cannot write the list taken at the draft: {error}", file=sys.stderr)
            return 2
        print(f"recorded the run's file list at the draft: {here}")
        return 0

    if not here.exists():
        print(f"no list taken at the draft ({here}). "
              f"Record one with --snapshot right after writing the draft "
              f"(with nothing to compare against, this check can say nothing here)")
        return 3

    try:
        before = json.loads(here.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"cannot read the list taken at the draft: {error}", file=sys.stderr)
        return 2

    added, changed, removed = moved(before, inventory(args.run))
    if not (added or changed or removed):
        print(f"the run has written nothing since the draft "
              f"({len(before)} files compared)")
        return 0

    print(f"the run has rewritten {len(added) + len(changed) + len(removed)} files "
          f"since the draft ({len(before)} files compared)")
    for label, paths in (("added", added), ("changed", changed),
                         ("removed", removed)):
        for path in paths:
            print(f"  {label}: {path}")
    print("  Read the wording for any sentence about these files. If there "
          "is one, fix it and ask the person to confirm again.\n"
          "  The sentences are the person's, so the run cannot fix them "
          "silently. Nothing has been written yet, so this can "
          "still be undone.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
