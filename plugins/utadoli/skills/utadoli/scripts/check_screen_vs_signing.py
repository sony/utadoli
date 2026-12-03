#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a signing screen's blocks against the run's own verification result.

The screen that asks for the signature pastes the blocks ``render_signing.py``
built -- the files the signature names, and the files not yet deliverable -- and so does the screen after a signature that left the run open
(``verification/signed-open``), and the one saying what changed since the last
signature of a run it left open (``verification/since-last-signature``). This rebuilds each block on the screen
from the run's finalized verification result, its verdict record, its withheld
entries and the files on disk, and demands that the two are equal,
byte for byte: the checker renders its own block, so what is checked cannot
choose what it is checked against (the same shape as
``check_screen_vs_closed.py``).

What it catches is a path, a hash, a cause or a finding that the run does not
hold -- above all a file named as signed that stage 10 never read, and a cause
the orchestrator wrote in its own words. What it does not do: grade the prose
around the blocks.

CLI:
  check_screen_vs_signing.py --screen <path> --run <run-dir>
      --names <orchestrator skill>/references/screen-names.md

Exit 0 = every signing block matches; 1 = one does not (the difference is
printed); 2 = usage error or an input that cannot be read; 3 = the screen
carries no signing block, so there was nothing to check. Stdlib only, read-only.
"""
import argparse
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_signing as renderer  # noqa: E402
import render_scope as scope_renderer  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402


def blocks_on(text):
    return [(block_id, block) for block_id, block in screen_block.parse(text)[0]
            if block_id in renderer.BLOCKS]


def differences(shown, rebuilt):
    diff = list(difflib.unified_diff(rebuilt.splitlines(), shown.splitlines(),
                                     fromfile="rebuilt", tofile="on screen",
                                     lineterm="", n=1))
    return "\n".join(diff[:24])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        shown = blocks_on(args.screen.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"check_screen_vs_signing: cannot read the screen: {error}")
        return 2
    if not shown:
        return 3
    try:
        names = scope_renderer.read_names(args.names)
    except OSError as error:
        print(f"check_screen_vs_signing: cannot read the input: {error}")
        return 2

    findings = []
    for block_id, block in shown:
        try:
            rebuilt = renderer.render(args.run, names, block_id)
        except (scope_renderer.RenderError, screen_block.BlockError,
                stop_causes.UnknownCheck) as error:
            findings.append(f"the [{block_id}] block cannot be rebuilt from this "
                            f"run: {error}")
            continue
        if block != rebuilt:
            findings.append(f"the [{block_id}] block disagrees with what is rebuilt "
                            "from this run's records:\n"
                            + differences(block, rebuilt))
    if not findings:
        return 0
    print("check_screen_vs_signing: " + "\n".join(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
