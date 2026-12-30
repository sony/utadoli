#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The working tree's record of the set's calls that ended other than 0.

``<working tree>/.work/failed-calls.jsonl`` holds one JSON line per call of a
set tool that ended other than 0, written by the tool's own side:

  containers/entry.py   every set script run through ``containers/run.sh``
  containers/run.sh     its own 69, and 70 when the names check of ``--build``
                        could not run
  preflight.py          its own endings (it runs on the host, not through run.sh)

**Why the tools write it.** Whether a call stopped the run is read from its
ending (``stop_causes.failed_call_key``). The conversation's record holds a
call's exit code only when the tool was called alone: a call joined to another
command with ``;`` ends with the other's code, and calls are joined often
enough that the record alone leaves most endings unreadable, stops among them.
A line the tool writes holds
however the call was made, by the orchestrator or by a subagent. The same shape
as the run's ledger: the record is written by what wraps the work, not by the
model.

**What a line holds.** ``at`` (UTC, as the manifest writes it), ``tool`` (the
script, or ``containers/run.sh``, by its path inside the set), ``exit``,
``args`` (what the script was handed) and ``cwd`` (where it ran, so a relative
argument can be read). A script that fell over adds ``fault``: the exception's
type, where in the set it was raised, and the file it was reading -- never the
exception's words, which can quote that file. Every ending other than 0 is written, findings included;
which of them stop the run is ``stop_causes``'s to say, in one place, when the
file is read.

**Written only where ``.work/`` already is.** The set makes ``.work/`` at its
first step, in the tree the run lives in. A call made from anywhere else -- the
home directory, ``/``, inside the set -- has no tree to write in, and making
``.work/`` there would turn the set's hooks on for it. So nothing is made; such a
refusal is left to the conversation's record (the exit hook still reads a call
made alone).

**Never in the tool's way.** Writing is one appended line; any error is ignored
and the tool's own ending is what the caller gets.

**A stopping check that passed is written too, to its own file**
(``.work/check-passes.jsonl``, the same fields, ``exit`` 0). Only the checks
whose ending can stop the run (``stop_causes.STOPPING_CHECK_ENDINGS``) are
written there. A check that found something, run again by the orchestrator
over the same stage of the same run after it fixed its own slip, and passing,
covers the earlier ending (``check_failed_calls.py``); without a line for the
pass, nothing would say the pass happened, since a 0 is not written to
``failed-calls.jsonl``. The failed line stays where
it is: the screens check counts it after the run. A script that had fallen over
and now ran through is written there as well, so the next fall is counted from
one again (``times_fallen_over``).

CLI (for ``containers/run.sh``, which has no Python of its own around it):
  failed_call_lines.py append --tool <path> --exit N [-- args...]

Exit 0 always for ``append`` (a line not written is not the caller's failure);
2 = usage error. Stdlib only.
"""
import os
import sys

# run.sh runs this on the host from the installed copy, which has to stay byte
# for byte what was installed: no bytecode is written into it.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import json  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

RELATIVE = Path(".work") / "failed-calls.jsonl"
PASSES = Path(".work") / "check-passes.jsonl"
PLUGIN_ROOT = Path(__file__).resolve().parents[3]
VALIDATE = "skills/utadoli/scripts/validate.py"


def stopping_checks():
    """The checks whose ending can stop the run, by their path inside the set
    (``stop_causes.STOPPING_CHECK_ENDINGS``; read from there, not copied)."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "stop_causes", Path(__file__).resolve().parent / "stop_causes.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return frozenset(module.STOPPING_CHECK_ENDINGS)
    except Exception:  # noqa: BLE001 -- no pass line is never the tool's failure
        return frozenset()


def now_iso():
    """The moment, as ``manifest.now_iso`` writes it, so the two compare as text."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def plugin_relative(tool):
    """A tool's path inside the set, or the path as given when it is outside."""
    path = Path(str(tool))
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.resolve().relative_to(PLUGIN_ROOT).as_posix()
    except (OSError, ValueError):
        return str(tool)


def append(tool, code, args=(), cwd=None, fault=None):
    """Write one line for a call that ended ``code``; True when written.

    A 0 is written, to ``PASSES``, only for a stopping check and for a script
    that had fallen over since it last ran to its end. ``fault`` is how a
    script fell over (``containers/entry.py``)."""
    if not code:
        if plugin_relative(tool) not in stopping_checks() \
                and not falls_since_it_ran(cwd or os.getcwd(), tool):
            return False
        return _write(PASSES, tool, 0, args, cwd)
    return _write(RELATIVE, tool, code, args, cwd, fault)


def falls_since_it_ran(tree, tool):
    """The faults of ``tool``'s calls that fell over since one of its calls
    last came to an ending of its own (a pass, a finding, a refusal)."""
    name = plugin_relative(tool)
    passed = max((str(line.get("at")) for line in read(tree, PASSES)
                  if line["tool"] == name), default="")
    faults = []
    for line in read(tree):
        if line["tool"] != name:
            continue
        if line.get("fault") is None:
            faults = []
        elif str(line.get("at")) > passed:
            faults.append(line["fault"])
    return faults


def times_fallen_over(tree, tool, fault):
    """How many times ``tool`` fell over this way since it last ran to its end."""
    return falls_since_it_ran(tree, tool).count(fault)


def _write(relative, tool, code, args, cwd, fault=None):
    cwd = Path(cwd or os.getcwd())
    work = cwd / relative.parent
    try:
        if not work.is_dir():
            return False
        line = {"at": now_iso(), "tool": plugin_relative(tool),
                "exit": int(code), "args": [str(a) for a in args], "cwd": str(cwd)}
        if fault is not None:
            line["fault"] = fault
        line = json.dumps(line, ensure_ascii=False)
        fd = os.open(str(cwd / relative), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, (line + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        return True
    except (OSError, ValueError, TypeError):
        return False


def read(tree, relative=RELATIVE):
    """Every line the tree's file holds, as dicts; a line that is not one is
    skipped. Empty when there is no file. ``relative=PASSES`` reads the
    stopping checks' passes."""
    try:
        text = (Path(tree) / relative).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for raw in text.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict) and isinstance(line.get("exit"), int) \
                and isinstance(line.get("tool"), str):
            out.append(line)
    return out


def working_tree(run_dir):
    """The working tree a run lives in (``<tree>/.work/runs/...``), or None for
    a run directory outside one."""
    parts = Path(run_dir).resolve().parts
    if ".work" not in parts:
        return None
    return Path(*parts[:parts.index(".work")])


def target_of(tool, args, cwd):
    """The record a call checked, as an absolute path, or None.

    Only ``validate.py`` checks a record (``validated_record``)."""
    return validated_record(args, cwd) if tool == VALIDATE else None


def validated_record(args, cwd):
    """The file ``validate.py --schema S [--run R] <file>`` checked: its last
    plain argument, read from where it ran. The exit hook reads a call in the
    conversation's record the same way."""
    positional, rest = [], list(args or [])
    while rest:
        word = rest.pop(0)
        if word in ("--schema", "--run"):
            rest = rest[1:]
        elif not word.startswith("-"):
            positional.append(word)
    return str(Path(cwd or ".", positional[-1])) if positional else None


def main(argv):
    if len(argv) < 5 or argv[0] != "append" or argv[1] != "--tool" \
            or argv[3] != "--exit":
        print("failed_call_lines: usage: failed_call_lines.py append --tool <path> "
              "--exit N [-- args...]", file=sys.stderr)
        return 2
    try:
        code = int(argv[4])
    except ValueError:
        print(f"failed_call_lines: --exit {argv[4]!r} is not a number", file=sys.stderr)
        return 2
    rest = argv[5:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    append(argv[2], code, rest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
