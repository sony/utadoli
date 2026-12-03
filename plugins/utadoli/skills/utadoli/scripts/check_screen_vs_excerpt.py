#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's upstream excerpt markers against the run's record and files.

Stage 7's gate quotes the grounds of its decisions, and stages 9 and 10 the
notices and the deliverables, as a block ``render_excerpt.py`` builds from the
places the record holds. The block goes to the person's screen only: the
orchestrator writes a one-line marker, ``{{upstream/excerpt --run <run> ...}}``,
and the display hook replaces it with the block as the reply is drawn. The
transcript, and so this check, sees the marker.

**What is checked is that each marker builds.** The display hook and this check
build the block with the same function from the same marker, so a marker that
builds here was a block on the person's screen, and one that does not was a
line saying it could not be built. What a failure catches is a screen whose
grounds the run cannot show: a record that no longer matches its files (the
rebuild fails on the hash), a place the record does not hold, a run outside the
workspace, options that do not parse.

**A block pasted into the reply is held.** The orchestrator cannot have built
one -- the entry hook stops it from running ``render_excerpt.py`` -- so a block
in the transcript is either typed out or copied from somewhere, and either way
the upstream lines would be in the model's context, which is what the marker
exists to avoid.

**The findings name the marker by line and say why it does not build, and print
no upstream line.** The reasons ``render_excerpt.py`` gives are about places,
hashes and counts; the finding goes back to the orchestrator.

CLI:
  check_screen_vs_excerpt.py --screen <path> --workspace <workspace>
      --names <scope skill>/references/screen-names.md

Exit 0 = every marker builds; 1 = one does not, or a block was pasted (the
findings are printed); 2 = usage error or an input that cannot be read; 3 = the
screen carries no marker and no pasted block, so there was nothing to check
(not a failure -- most screens are not this screen). Stdlib only, read-only.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_excerpt as renderer  # noqa: E402
import screen_block  # noqa: E402

PASTED = ("check_screen_vs_excerpt: this reply pastes a block of upstream text into "
          "its body. Keep upstream text out of your reply: instead of the "
          "block write a single marker line naming the same place, "
          "`{{upstream/excerpt --run <run> ...}}`. On the person's screen that line "
          "is replaced with the block")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--workspace", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        text = args.screen.read_text(encoding="utf-8")
    except OSError as error:
        print(f"check_screen_vs_excerpt: cannot read the screen: {error}")
        return 2
    pasted = any(block_id == renderer.BLOCK_ID
                 for block_id, _ in screen_block.parse(text)[0])
    found = renderer.markers(text)
    if not pasted and not found:
        return 3

    try:
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_excerpt: cannot read the input: {error}")
        return 2

    findings = [PASTED] if pasted else []
    for index, options in found:
        try:
            renderer.from_marker(options, names, args.workspace)
        except renderer.RenderError as error:
            findings.append(f"check_screen_vs_excerpt: the marker on line {index + 1} "
                            f"of the reply cannot build a block from this run's "
                            f"records and files (the person's screen shows only "
                            f"that it could not): {error}")
    if not findings:
        return 0
    print("\n".join(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
