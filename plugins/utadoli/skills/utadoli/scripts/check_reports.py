#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Read a check's report that another script was handed by path, one way.

The orchestrator runs a check, keeps its report, and passes the path to the
script that needs it. A report can be missing, empty (the check refused its own
call and the shell had already made the file), cut off, or another check's. None
of these is a finding, and none is a fault of the tool: the check is run again
and the call made again. So every reader comes through here and gets
``MissingReport``, which the caller ends as a refused call, having written
nothing. An uncaught exception instead would stop the run until a fixed version
came out, and a report read as "nothing found" would pass what nobody checked.

Importable only; no CLI. Standard library only.
"""
import json
from pathlib import Path


class MissingReport(FileNotFoundError):
    """A check whose report is needed and was not passed, or cannot be read as
    that check's report.

    The call is refused rather than the check coming out needs-review: a check
    the tool decides (``check_kind: auto``) never waits on a person, and a
    report the orchestrator forgot is mended by running it and calling again,
    not by a fixed version. A FileNotFoundError, so
    ``check_run_consistency.py --stage`` refuses the same way (exit 2).
    """


def read_report(path, tool, listing):
    """``tool``'s report at ``path``, as an object.

    ``listing`` is the field in which that report lists what it looked at; no
    other check's report has it. Without it, or without ``overall``, the file is
    not that report, and reading it on would find nothing in it.
    """
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise MissingReport(
            f"{path} cannot be read as {tool}'s report ({error}): run {tool} again, "
            "writing its report with --out, and call again with that file") from error
    if not (isinstance(report, dict) and isinstance(report.get(listing), list)
            and isinstance(report.get("overall"), dict)):
        raise MissingReport(
            f"{path} is not {tool}'s report (it holds no {listing!r} list with an "
            f"'overall' verdict): pass the file {tool} wrote with --out")
    return report
