#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's closing block against the run's own records.

The last screen of a run pastes how the run closed as a block that
``render_run_closed.py`` built. This rebuilds the block from the
verdict record, the attestation and the index, and compares it with what went on
screen, byte for byte. The same shape as ``check_screen_vs_reach.py``: the
checker renders its own block and demands a match, so the thing being checked
cannot choose what it is checked against.

What it catches is a closing screen that states an outcome the run's records do
not hold -- a signature on a run that closed unsigned, a name or a timestamp that
is not the one in the verdict record, an attestation path the reader cannot open,
or a content hash that belongs to an earlier version of a record that was written
twice. The last of those arises when a finalized name is overwritten with
``cp``, and a closing summary that carries no hash at all leaves nothing to
compare.

What it does not do: grade the prose around the block. The sentences beside it --
what the reader may do now, and the closing line -- are the orchestrator's and are
not judged here (no LLM grading an LLM). Their wording is prescribed in
the verification skill's SKILL.md (Recording, step 7), which is a rule a person
reads rather than a check.

CLI:
  check_screen_vs_closed.py --screen <path> --run <run-dir>
      --names <verification skill>/references/screen-names.md

Exit 0 = the block matches the records; 1 = it does not (the findings are
printed); 2 = usage error or an input that cannot be read; 3 = the screen carries
no closing block, so there was nothing to check (not a failure -- most screens are
not this screen). Stdlib only, read-only.
"""
import argparse
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_run_closed as renderer  # noqa: E402
import render_scope as scope_renderer  # noqa: E402
import screen_block  # noqa: E402


def first_block(text):
    """The closing block as it appeared, or None."""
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
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = first_block(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_closed: cannot read the screen: {error}")
        return 2
    if shown is None:
        return 3

    try:
        names = scope_renderer.read_names(args.names)
    except OSError as error:
        print(f"check_screen_vs_closed: cannot read the input: {error}")
        return 2

    try:
        rebuilt = renderer.render_closed(args.run, names)
    except (scope_renderer.RenderError, screen_block.BlockError) as error:
        # The records cannot produce a block at all, so a block on screen is not
        # one this run could have produced.
        print(f"check_screen_vs_closed: cannot build the block from this run's records: "
              f"{error}")
        return 1

    if shown == rebuilt:
        return 0
    print("check_screen_vs_closed: the block does not match the one "
          "rebuilt from this run's records")
    print(differences(shown, rebuilt))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
