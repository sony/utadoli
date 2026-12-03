#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Run one of the set's scripts, and end an exception it did not catch with exit 70.

run.sh hands every set script to the toolchain container as
``python3 <set>/containers/entry.py <script> [args...]``.

**Why.** A script that falls over is not a check that found something, but
Python ends an uncaught exception with exit 1 -- the same value most of the set's
checks use for "findings". A tool that falls over is a common way for a run to
stop, and under exit 1 the run cannot record it as a stop of its own kind: the
caller reads the exit code of a check that never ran. 70 is BSD ``sysexits.h``'s
``EX_SOFTWARE`` (an internal software error), a code no script of the set
chooses for itself.

**One place for every script.** The scripts that run in the container end in
several different ways (``sys.exit(main(...))``, ``main()``, ...). This entry
covers whatever run.sh runs, so no script needs its own change, and a script
added later is covered as well.

**Nothing else changes.** The script runs as ``__main__`` with its own path in
``__file__``, its own arguments in ``sys.argv``, and its own directory first on
``sys.path`` (where Python puts it when the script is run directly), so its
sibling imports work as they did. Every exit the script chooses comes through
unchanged, a ``SystemExit`` with a message included, and so does Ctrl-C. Only
an exception the script did not catch becomes 70, with its traceback.

**It writes the ending down.** An ending other than 0 is appended to the working
tree's ``.work/failed-calls.jsonl`` (``failed_call_lines.py`` in the
orchestrator's scripts says what a line holds and why): the exit code the caller
sees is the tool's only when the tool was called alone, and the line holds
however the call was joined. A stopping check that ended 0 is written to
``.work/check-passes.jsonl`` instead, so a later pass can cover an earlier
finding of the same check (``failed_call_lines.py``). Writing never changes the
ending; a set without that module, or a tree without ``.work/``, gets no line.

Exit: the script's own; 70 = it ended in an exception it did not catch; 2 =
no script named, or no such file. Stdlib only.
"""
import importlib.util
import os
import runpy
import sys
import traceback

SOFTWARE_ERROR = 70
LINES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "skills", "utadoli", "scripts", "failed_call_lines.py")


def note(script, code, args, cwd):
    """Append the ending to the tree's record (in ``cwd``, where the script was
    started: a script may change directory); never in the script's way. A 0
    is handed on too: the module writes it only for a stopping check."""
    try:
        spec = importlib.util.spec_from_file_location("failed_call_lines", LINES)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.append(os.path.abspath(script), code, args, cwd)
    except Exception:  # noqa: BLE001 -- a line not written is not the script's failure
        pass


def ending(exit_code):
    """The process ending a ``SystemExit`` gives, as Python makes it."""
    if exit_code is None:
        return 0
    if isinstance(exit_code, int):
        return exit_code
    return 1


def main(argv):
    if not argv:
        print("entry.py: usage: entry.py <script.py> [args...]", file=sys.stderr)
        return 2
    script = argv[0]
    if not os.path.isfile(script):
        print(f"entry.py: no such script: {script}", file=sys.stderr)
        return 2
    args, cwd = list(argv[1:]), os.getcwd()
    sys.argv = list(argv)
    sys.path[0] = os.path.dirname(os.path.abspath(script))
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as done:
        note(script, ending(done.code), args, cwd)
        raise
    except KeyboardInterrupt:
        raise
    except BaseException:  # noqa: BLE001 -- the one thing this entry exists for
        traceback.print_exc()
        print(f"entry.py: {os.path.basename(script)} ended in an exception it did "
              f"not catch -- exit {SOFTWARE_ERROR}: a fault in the tool, not a "
              f"finding of a check", file=sys.stderr)
        note(script, SOFTWARE_ERROR, args, cwd)
        return SOFTWARE_ERROR
    note(script, 0, args, cwd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
