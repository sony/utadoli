#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's stop block against the run's own record of its stops.

A screen that says where the run stopped pastes a block ``render_run_stopped.py``
built from ``manifest.json``'s ``stops``. This rebuilds the block for
every stop the run recorded and demands that the one on screen is one of them,
byte for byte -- the same shape as ``check_screen_vs_closed.py``: the checker
renders its own block, so what is checked cannot choose what it is checked
against.

**Any recorded stop, not only the latest open one.** A run stopped by two checks
at once puts up two screens, one per stop, and a run resumed on a version that
was not fixed puts the same screen up again; both are screens of a stop the run
holds. What it catches is a screen whose cause, check, file, hash or state is not
one the run recorded -- above all a cause the orchestrator guessed, which is the
failure the record exists to remove.

What it does not do: grade the prose around the block.

CLI:
  check_screen_vs_stopped.py --screen <path> --run <run-dir>
      --names <orchestrator skill>/references/screen-names.md

Exit 0 = the block matches a recorded stop; 1 = it matches none (the closest
difference is printed); 2 = usage error or an input that cannot be read; 3 = the
screen carries no stop block, so there was nothing to check. Stdlib only,
read-only.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_run_stopped as renderer  # noqa: E402
import render_scope as scope_renderer  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402


def blocks_on(text):
    return [block for block_id, block in screen_block.parse(text)[0]
            if block_id == renderer.BLOCK_ID]


def recorded_numbers(run):
    manifest = json.loads((Path(run) / "manifest.json").read_text(encoding="utf-8"))
    return [e["n"] for e in manifest.get("stops") or [] if e.get("event") == "stopped"]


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
        print(f"check_screen_vs_stopped: cannot read the screen: {error}")
        return 2
    if not shown:
        return 3
    try:
        names = scope_renderer.read_names(args.names)
        numbers = recorded_numbers(args.run)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_stopped: cannot read the input: {error}")
        return 2

    rebuilt, errors = [], []
    for n in numbers:
        try:
            rebuilt.append(renderer.render_stopped(args.run, names, n))
        except (scope_renderer.RenderError, screen_block.BlockError,
                stop_causes.UnknownCheck) as error:
            errors.append(f"stop {n}: {error}")

    findings = []
    for block in shown:
        if block in rebuilt:
            continue
        if not rebuilt:
            findings.append("the block names a stop, and this run's records hold none "
                            "that can be built"
                            + (": " + "; ".join(errors) if errors else ""))
            continue
        closest = max(rebuilt, key=lambda r: difflib.SequenceMatcher(
            None, r, block).ratio())
        findings.append("the block does not match any stop rebuilt from this run's "
                        "records; against the closest one:\n"
                        + differences(block, closest))
    if not findings:
        return 0
    print("check_screen_vs_stopped: " + "\n".join(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
