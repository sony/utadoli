#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Read and write the three explained-run declarations for one run.

The orchestrator remembers what the person asked for -- and only that -- beside
the run's record, at ``<run-dir>/.side/explained-run.json``
(references/explained-run.md, "Carrying the choice across sessions"). Three
declarations are kept, matching the three the reference defines: ``tell``
(narrate as the run goes), ``keep`` (write the explanation log), ``check`` (run
the log checker at the stage boundaries). All three default to off.

**The file belongs to one run because it sits inside it**. A file
named by the coordinate alone (such as
``<work-dir>/explained-run-state/<coordinate>.json``, which is not read) would
let a later run at the same coordinate inherit the declarations. Inside the run
that cannot happen -- a run's own directory cannot be another run's -- so the
file carries neither the run's ``created_at`` nor its coordinate, and there is
nothing to compare.

Usage:

    explained_run_state.py read  --run <run-dir>
    explained_run_state.py write --run <run-dir> [--tell on|off] [--keep on|off]
                                 [--check on|off]

Both print one JSON object on stdout:

    {"tell": true, "keep": true, "check": false, "state": "ok",
     "path": "/.../<run>/.side/explained-run.json"}

``state`` says how the answer was reached, so the orchestrator can say why it is
about to ask the way it asks:

    ok           the file was read; its values are authoritative
    absent       no file yet -- the default, all three off
    unreadable   the file is there but could not be opened -- off
    malformed    not JSON, or not the shape the reference fixes -- off
    written      (write only) the declarations were stored

Resuming without asking is allowed only when ``state`` is ``ok``
(references/explained-run.md); every other state makes the generic offer.

Exit 0 = the command did its job. A read that falls back to off is still a
success: falling back is the documented behaviour, not a failure. 1 = the write
could not be completed. 2 = usage, including a run directory that is not there.

Standard library only. A read never writes; a write replaces the file
atomically, so an interrupted write cannot leave a half-written file behind.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from manifest import side_dir  # noqa: E402  (sibling helper, stdlib-only)

STATE_FILE = "explained-run.json"
DECLARATIONS = ("tell", "keep", "check")


def state_path(run):
    return side_dir(run) / STATE_FILE


def all_off(path, state):
    """The answer when nothing usable was stored: every declaration off."""
    return {**{name: False for name in DECLARATIONS}, "state": state,
            "path": str(path)}


def parse_stored(data):
    """The three declarations, or None when the object is not the fixed shape.

    Exactly the three keys, each a boolean: an extra key means the file was
    written by something that knows more than this reference does, and the safe
    reading of "I do not know what this is" is off, not on.
    """
    if not isinstance(data, dict) or set(data) != set(DECLARATIONS):
        return None
    if not all(isinstance(data.get(name), bool) for name in DECLARATIONS):
        return None
    return {name: data[name] for name in DECLARATIONS}


def read_state(run):
    path = state_path(run)
    if not path.exists():
        return all_off(path, "absent")
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return all_off(path, "unreadable")
    try:
        data = json.loads(raw)
    except ValueError:
        return all_off(path, "malformed")
    declarations = parse_stored(data)
    if declarations is None:
        return all_off(path, "malformed")
    return {**declarations, "state": "ok", "path": str(path)}


def write_state(run, declarations):
    path = state_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({name: declarations[name] for name in DECLARATIONS},
                      ensure_ascii=False) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    os.replace(tmp, path)
    return {**declarations, "state": "written", "path": str(path)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    declaration_help = {
        "tell": "narrate while the run goes",
        "keep": "write the explanation log",
        "check": "run the log checker at the stage boundaries",
    }

    p = sub.add_parser("read", help="report the stored declarations, or the defaults")
    p.add_argument("--run", required=True, help="the run directory")

    p = sub.add_parser("write", help="store the declarations the person just stated")
    p.add_argument("--run", required=True, help="the run directory")
    for name in DECLARATIONS:
        p.add_argument(f"--{name}", choices=("on", "off"), default="off",
                       help=f"{declaration_help[name]} (default off)")

    args = ap.parse_args(argv)

    run = Path(args.run)
    if not run.is_dir():
        print(f"explained_run_state: no run directory at {run}", file=sys.stderr)
        return 2

    if args.cmd == "read":
        result = read_state(run)
    else:
        declarations = {name: getattr(args, name) == "on" for name in DECLARATIONS}
        try:
            result = write_state(run, declarations)
        except OSError as exc:
            print(f"explained_run_state: could not write the declarations: {exc}",
                  file=sys.stderr)
            return 1

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
