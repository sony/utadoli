#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Say which calls of a turn stopped the run without the run recording it.

A call that ended a way the run cannot go past is a stop (``stop_causes``,
``failed_call_key``): a script that fell over, ``containers/run.sh`` refusing on
the machine's account, preflight.py refusing the image, the signing screen's
tool refusing to build it, the format check refusing a record a stage's tool
wrote. Left to the orchestrator's memory, such a stop can go unrecorded, with a
screen of its own put up instead that names a cause it guessed. The exit hook hands
this check the failed calls and the turn's text, so that recording is not left
to anyone's memory.

**Two sources of failed calls.**

  - **The tools' own lines** (``--tree``): every set tool writes an ending
    other than 0 to the working tree's ``.work/failed-calls.jsonl``
    (``failed_call_lines``), however the call was joined to other commands.
    A line is held when its ending is a stop, it was written after the run
    opened (``run.created_at``; preflight.py before that has no run to stop),
    and no stop covers it. A stop covers a line when it names the same tool,
    ending and record and is still open (the same ending again while a stop is
    open is that stop met again), or when it was recorded at or after the
    line's moment. Turns are not read: a line not yet covered is held on every
    turn until it is, so nothing depends on telling one turn from the next.
  - **The calls of this turn** (``--calls``), from the conversation's record by
    the hook: the one ending no tool can write a line for -- run.sh refusing
    where the shell stands, outside any run's tree -- and a call the turn made
    alone. A call that a held line already names is said once, from the line.

For each call whose ending is a stop it asks two things:

  - **Is it recorded?** An open stop in the manifest whose ``call`` names the
    same tool and ending (and the same record, for the format check). If not,
    it prints the ``run_stop.py record --failed-call`` command to run.
  - **Are its screens up?** The turn's text carries a ``run/stopped`` block. If
    not, it prints the ``render_stop_screen.py`` command for that stop. Whether
    the block is the stop's own is ``check_screen_vs_stopped.py``'s to say; the
    exit hook runs both. Asked for a call of this turn, and, with
    ``--recorded-this-turn`` (the manifest holds a stop recorded this turn), for
    the newest open stop.

A run with no manifest yet has nothing to record a stop in (preflight.py runs
before the run is opened), so it is not held here.

**A stopping check that found something is held too**:
``check_run_consistency.py`` 1, ``check_declared_vs_built.py`` 3 and
``check_spdx_ids.py`` 3 (``stop_causes.STOPPING_CHECK_ENDINGS``). Such a stop
is recorded from the check's report (``run_stop.py record --consistency`` and
the rest), so a line is covered by a stop under the check's keys that is still
open or was recorded at or after it, and the command it prints names the
report, not ``--failed-call``. With ``--recorded-this-turn`` (the manifest holds a
stop recorded this turn, in any form) it asks for the screens of the newest open
stop, whatever recorded it.

**A later pass of the same check covers the line too**:
the orchestrator slipped in its own call, fixed it and ran the check again, and
the check passed. A pass covers a line when it was written by the same check
(``.work/check-passes.jsonl``, ``failed_call_lines``) after the line, over the
same run and the same subject (``check_subject``: the stage for
``check_run_consistency.py``, the targets for ``check_spdx_ids.py``), and the
report its ``--out`` names says the check found nothing. A pass with no
``--out``, or whose report cannot be read or now says otherwise, covers
nothing: the line stays held, as before. Nothing is written to ``stops``, so
"has this run stopped" still answers as it did; the covered line stays in
``failed-calls.jsonl`` and ``check_screens.py`` counts it after the run (G22).
A stop already recorded is resolved as before (``run_stop.py resolve --how
re-run``).

What it does not do: decide which calls the turn made. It reads the list it is
given, and the tree's file.

CLI:
  check_failed_calls.py --run <run-dir> --calls <calls.json> --turn <turn.txt>
      [--tree <working tree>] [--recorded-this-turn]

``calls.json`` is a list of ``{"tool": <path>, "exit": <int>, "target":
<path or null>}``: the script (or ``containers/run.sh``) by its path inside the
plugin or an absolute one, and the file the call checked.

Exit 0 = no call stopped the run unrecorded or unshown; 1 = one or more did (the
lines say which and what to run); 2 = usage error or an input that cannot be
read. Stdlib only, read-only.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import failed_call_lines  # noqa: E402
import manifest  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402
from render_run_stopped import BLOCK_ID as STOPPED_BLOCK  # noqa: E402

# held_lines names a stopping check's ending by its record option under this
# prefix, so findings can tell it from a failed call's catalog key.
CHECK_PREFIX = "check:"

PLUGIN_ROOT = manifest.PLUGIN_JSON.parents[1]


def plugin_relative(tool):
    """A tool's path inside the plugin, or None when it is not one of its files."""
    path = Path(str(tool))
    if not path.is_absolute():
        path = PLUGIN_ROOT / path
    try:
        return path.resolve().relative_to(PLUGIN_ROOT.resolve()).as_posix()
    except (OSError, ValueError):
        return None


def run_relative(run, target):
    """The checked file's path inside the run, or None."""
    if not target:
        return None
    path = Path(str(target))
    if not path.is_absolute():
        path = Path(run) / path
    try:
        return path.resolve().relative_to(Path(run).resolve()).as_posix()
    except (OSError, ValueError):
        return None


def same_call(entry, tool, code, target):
    call = entry.get("call") or {}
    if call.get("tool") != tool or call.get("exit") != code:
        return False
    return target is None or (call.get("target") or {}).get("path") == target


def recorded(stops, tool, code, target):
    """The open stop recording this call, or None."""
    for entry in stops:
        if same_call(entry, tool, code, target):
            return entry
    return None


def covered(doc, line, tool, code, target):
    """Whether a stop covers a tool's line: one for the same call that is still
    open, or that was recorded at or after the line was written."""
    still_open = {e.get("n") for e in manifest.open_stops(doc)}
    for entry in doc.get("stops") or []:
        if entry.get("event") != "stopped" or not same_call(entry, tool, code, target):
            continue
        if entry.get("n") in still_open or str(entry.get("at", "")) >= line["at"]:
            return True
    return False


def check_covered(doc, line, prefixes):
    """Whether a stop recorded from a stopping check's report covers its line:
    one under the check's keys that is still open, or that was recorded at or
    after the line was written."""
    still_open = {e.get("n") for e in manifest.open_stops(doc)}
    for entry in doc.get("stops") or []:
        if entry.get("event") != "stopped" or entry.get("call"):
            continue
        if not str(entry.get("check", "")).startswith(prefixes):
            continue
        if entry.get("n") in still_open or str(entry.get("at", "")) >= line["at"]:
            return True
    return False


# What a stopping check's report says when it found nothing, by the check.
PASSED_VERDICTS = {
    "skills/utadoli/scripts/check_run_consistency.py": "consistent",
    "skills/utadoli/scripts/check_declared_vs_built.py": "satisfied",
    "skills/utadoli/scripts/check_spdx_ids.py": "satisfied",
}


def _options(args):
    """``(options, positionals)`` of a call's arguments: each ``--name value``
    pair (the last one wins), and the words that are no option's value."""
    options, positional, rest = {}, [], list(args or [])
    while rest:
        word = rest.pop(0)
        if word.startswith("--"):
            name, eq, value = word.partition("=")
            if eq:
                options[name] = value
            elif rest and not rest[0].startswith("--"):
                options[name] = rest.pop(0)
            else:
                options[name] = None
        else:
            positional.append(word)
    return options, positional


def _absolute(value, cwd):
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = Path(cwd or ".") / path
    try:
        return path.resolve().as_posix()
    except OSError:
        return None


def check_subject(tool, args, cwd):
    """What a stopping check's call was over, or None when it cannot be said:
    the run, and the stage (``check_run_consistency.py``) or the targets
    (``check_spdx_ids.py``; none named = every output of the run). Two calls
    over the same subject check the same thing, so the later one's verdict
    stands for both."""
    options, positional = _options(args)
    run = _absolute(options.get("--run-dir"), cwd)
    if run is None:
        return None
    if tool.endswith("check_run_consistency.py"):
        return (run, options.get("--stage"))
    if tool.endswith("check_spdx_ids.py"):
        targets = [_absolute(t, cwd) for t in positional]
        if None in targets:
            return None
        return (run, tuple(sorted(targets)))
    return (run,)


def passed_over(line, tool, passes):
    """The pass that covers a stopping check's line, or None: the same check,
    written after the line, over the same subject, whose ``--out`` report says
    it found nothing."""
    subject = check_subject(tool, line.get("args"), line.get("cwd"))
    if subject is None:
        return None
    for given in passes:
        if plugin_relative(given.get("tool")) != tool or given.get("exit") != 0:
            continue
        if not isinstance(given.get("at"), str) or given["at"] <= line["at"]:
            continue
        if check_subject(tool, given.get("args"), given.get("cwd")) != subject:
            continue
        out = _absolute(_options(given.get("args"))[0].get("--out"), given.get("cwd"))
        if out is None:
            continue
        try:
            report = json.loads(Path(out).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        verdict = ((report.get("overall") or {}).get("verdict")
                   if isinstance(report, dict) else None)
        if verdict == PASSED_VERDICTS.get(tool):
            return given
    return None


def covered_by_pass(run, tree):
    """The tree's stopping-check lines a later pass covers, for this run:
    ``[(line, pass)]``. What the screens check counts after the run."""
    try:
        doc = manifest.load(Path(run))
    except Exception:  # noqa: BLE001 -- no manifest, no run to count for
        return []
    opened = str((doc.get("run") or {}).get("created_at") or "")
    passes = failed_call_lines.read(tree, failed_call_lines.PASSES)
    out = []
    for line in failed_call_lines.read(tree):
        if not isinstance(line.get("at"), str) or line["at"] < opened:
            continue
        tool = plugin_relative(line["tool"])
        if tool is None or stop_causes.check_ending(tool, line["exit"]) is None:
            continue
        subject = check_subject(tool, line.get("args"), line.get("cwd"))
        if subject is None or subject[0] != _absolute(str(run), None):
            continue
        given = passed_over(line, tool, passes)
        if given is not None:
            out.append((line, given))
    return out


def shows_a_stop(turn):
    blocks, _ = screen_block.parse(turn)
    return any(block_id == STOPPED_BLOCK for block_id, _ in blocks)


def record_line(run, tool, code, key, target):
    more = f" --target {target}" if target else ""
    return (f"{tool} ended with exit {code}, which stops the run ({key}), and "
            f"the run has recorded no stop for it. Record it before saying "
            f"anything: run_stop.py record --run {run} --after <the stage the "
            f"run is at> --failed-call --tool {tool} --exit {code}{more}. Then "
            f"put up the screens render_stop_screen.py prints for the stop it "
            f"names, and write none of their sentences yourself.")


def check_record_line(run, tool, code, option):
    return (f"{tool} ended with exit {code}: the check found something that "
            f"stops the run, and the run has recorded no stop for it. Record "
            f"it before saying anything, from the check's report: run_stop.py "
            f"record --run {run} --after <the stage the run is at> {option} "
            f"<the check's report>. Then put up the screens "
            f"render_stop_screen.py prints for the stops it names, and write "
            f"none of their sentences yourself -- not the cause, and not a way "
            f"to go on.")


def screen_line(run, tool, code, n):
    return (f"{tool} ended with exit {code} and the run recorded it as stop "
            f"{n}, but this turn put up none of its screens. Put up the first of "
            f"the screens render_stop_screen.py --run {run} --stop {n} prints, "
            f"as printed.")


def held_lines(run, doc, tree, passed=None):
    """``(tool, exit, target, key)`` for each of the tree's lines that stops
    the run, was written after it opened, and no stop covers -- nor, for a
    stopping check, a later pass (``passed_over``). Each line a pass covered
    is added to ``passed`` as ``(tool, exit, target)``."""
    opened = str((doc.get("run") or {}).get("created_at") or "")
    passes = failed_call_lines.read(tree, failed_call_lines.PASSES)
    out, seen = [], set()
    for line in failed_call_lines.read(tree):
        if not isinstance(line.get("at"), str) or line["at"] < opened:
            continue
        tool = plugin_relative(line["tool"])
        code = line["exit"]
        if tool is None:
            continue
        target = run_relative(run, failed_call_lines.target_of(
            tool, line.get("args"), line.get("cwd")))
        key = stop_causes.failed_call_key(tool, code, stop_causes.final_path(target))
        if (tool, code, target) in seen:
            continue
        if key is None:
            found = stop_causes.check_ending(tool, code)
            if found is None or check_covered(doc, line, found[1]):
                continue
            if passed_over(line, tool, passes) is not None:
                if passed is not None:
                    passed.add((tool, code, target))
                continue
            seen.add((tool, code, target))
            out.append((tool, code, target, CHECK_PREFIX + found[0]))
            continue
        if covered(doc, line, tool, code, target):
            continue
        seen.add((tool, code, target))
        out.append((tool, code, target, key))
    return out


def findings(run, calls, turn, tree=None, recorded_this_turn=False):
    run = Path(run)
    if not (run / "manifest.json").is_file():
        return []
    doc = manifest.load(run)
    stops = manifest.open_stops(doc)
    out, seen, passed = [], set(), set()
    if tree is not None:
        for tool, code, target, key in held_lines(run, doc, tree, passed):
            seen.add((tool, code, target))
            if key.startswith(CHECK_PREFIX):
                out.append(check_record_line(run, tool, code, key[len(CHECK_PREFIX):]))
            else:
                out.append(record_line(run, tool, code, key, target))
    for given in calls:
        tool = plugin_relative(given.get("tool"))
        code = given.get("exit")
        if tool is None or not isinstance(code, int):
            continue
        target = run_relative(run, given.get("target"))
        key = stop_causes.failed_call_key(tool, code, stop_causes.final_path(target))
        if (tool, code, target) in seen:
            continue
        if key is None:
            found = stop_causes.check_ending(tool, code)
            # A check this turn ran that the tree's line shows a later pass
            # covered: the line is the record of it, and it is covered.
            if (tool, code, target) in passed:
                continue
            if found is not None and not any(
                    str(e.get("check", "")).startswith(found[1]) and not e.get("call")
                    for e in stops):
                seen.add((tool, code, target))
                out.append(check_record_line(run, tool, code, found[0]))
            continue
        seen.add((tool, code, target))
        entry = recorded(stops, tool, code, target)
        if entry is None:
            out.append(record_line(run, tool, code, key, target))
        elif not shows_a_stop(turn):
            out.append(screen_line(run, tool, code, entry.get("n")))
    if recorded_this_turn and not shows_a_stop(turn) and not any(
            "put up none of its screens" in line for line in out):
        if stops:
            entry = stops[-1]
            call = entry.get("call")
            if call:
                out.append(screen_line(run, call["tool"], call["exit"], entry.get("n")))
            else:
                out.append(
                    f"The run recorded stop {entry.get('n')} ({entry.get('check')}) "
                    f"this turn, but put up none of its screens. Put up the first "
                    f"of the screens render_stop_screen.py --run {run} --stop "
                    f"{entry.get('n')} prints, as printed.")
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", required=True)
    p.add_argument("--calls", required=True)
    p.add_argument("--turn", required=True)
    p.add_argument("--tree", help="the working tree whose .work/failed-calls.jsonl "
                   "holds the tools' own lines")
    p.add_argument("--recorded-this-turn", action="store_true",
                   help="the manifest holds a stop recorded this turn (any form)")
    args = p.parse_args(argv)
    try:
        calls = json.loads(Path(args.calls).read_text(encoding="utf-8"))
        turn = Path(args.turn).read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        print(f"check_failed_calls: {e}", file=sys.stderr)
        return 2
    if not isinstance(calls, list):
        print("check_failed_calls: --calls holds no list", file=sys.stderr)
        return 2
    found = findings(args.run, [c for c in calls if isinstance(c, dict)], turn,
                     args.tree, args.recorded_this_turn)
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
