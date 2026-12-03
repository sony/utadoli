#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print the question and the choices of a screen that asks the person to
decide, and say what follows the answer.

Every [Confirm], [Approve] and [Reply needed] screen of a gate carries this
block, pasted unchanged; the orchestrator writes the frame's label, the
explanation and the evidence around it, in the person's language. The words
and the ways on are ``references/gate-screens.json``'s, so a choice the set has
no path for cannot reach the screen, and the hooks recognise the block by the
``gate/<key>`` in its opening rule (``gate_screen.judge``). The stage 1 usage
screens (``render_scope.py --screen``) and the signing screens
(``render_signing_screen.py``) are printed by their own tools and are not here.

CLI:
  render_gate_screen.py --screen <key> [--run <run>]
      [--path <run-relative path> ...] [--item <item>] [--unit <unit>]
      [--group <license id>] [--check <check id>] [--stage <stage>]
      The block. A screen with placeholders reads their values from the run
      (``gate_values.py``): give --run, and the selector that says which
      entry of the record the screen is about -- the file (--path) for stage
      7's screens, the item for stage 1's, the unit for stage 8's, the group
      for stage 9's, the check for stage 10's, the stage for the wording file.
      ``--list`` says which screen takes which. A selector the record does not
      hold is refused. There is no way to pass a value's text: what sits
      between the dotted rules is the record's, never the caller's.
  render_gate_screen.py --after <key> --answer <number> [--answer <number> ...]
      [--run <run> --path <run-relative path> ... | --group <license id>]
      What follows that answer: the choice, its way on, the expression it
      names (``expression:``, for a choice that names one), and the sentence of
      the guide that says how to take it. Give the same --run and selectors
      the screen was printed with. Do not choose a way the table does not give.
      Stage 9 report's heading, group and approval screens number the ways the
      plan offers (``gate_values.offers_for``); a group's and the approval's
      take several numbers (one --answer each), and each choice that changes
      the plan prints ``choose: ROW=OPTION``, the ``--choose`` of
      ``transform_report.py decide``, and each that goes back to a screen
      prints ``back to:`` with that screen.
  render_gate_screen.py --list
      The keys, with each screen's label, placeholders and selectors.

**Why the tool reads the licenses, and the orchestrator does not list them.**
A choice the person reads as one of the ways the tool offers has to be the
run's, not a list typed for the screen: a list without one of the licenses
is a trap: a proposal approved as it stands can leave Zlib out of a file
that carries Zlib AND Info-ZIP. So the licenses come from the
record the stage's script wrote, in its order, each once.

Exit 0 = printed; 1 = a key, value or answer the table does not take (said on
stdout); 2 = usage error or an unreadable table.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_screen  # noqa: E402
import gate_values  # noqa: E402

MACHINE = Path("stages") / "conclusion-machine.json"
NOT_A_LICENSE = {"NOASSERTION", "NONE"}


def run_candidates(run, paths):
    """The licenses the run's stage 7 machine record holds for ``paths``:
    each file's evidence expressions (not its markers) and candidate values,
    in the record's order, each once, NOASSERTION and NONE left out. Raises
    GateError when the record has no file for a path."""
    record = json.loads((Path(run) / MACHINE).read_text(encoding="utf-8"))
    files = {cell.get("path"): cell for cell in record.get("files") or []}
    found = []
    for path in paths:
        cell = files.get(path)
        if cell is None:
            raise gate_screen.GateError(
                f"{MACHINE} has no file {path!r}; the screen would offer the "
                f"licenses of a file this run did not conclude")
        values = [e.get("expression") for e in cell.get("evidence") or []
                  if e.get("kind") != "marker"]
        values += [c.get("value") for c in cell.get("candidates") or []]
        for value in values:
            if value and value not in NOT_A_LICENSE and value not in found:
                found.append(value)
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--screen", help="the screen's key in the table")
    what.add_argument("--after", help="the screen whose answer to look up")
    what.add_argument("--list", action="store_true", help="list the screens")
    ap.add_argument("--answer", type=int, action="append", default=[],
                    help="the number the person gave; repeat it for each number "
                         "on a screen that takes several")
    ap.add_argument("--run", type=Path,
                    help="the run, for a screen whose choices are its licenses")
    ap.add_argument("--path", action="append", default=[], dest="paths",
                    help="a run-relative path of a file on the screen; repeatable")
    ap.add_argument("--item", help="stage 1: the declaration's item the screen is about")
    ap.add_argument("--unit", help="stage 8: the unit the screen is about")
    ap.add_argument("--group", help="stage 9: the license id of the group")
    ap.add_argument("--check", help="stage 10: the id of the manual check")
    ap.add_argument("--stage", help="the wording file: whose stage it is")
    ap.add_argument("--table", type=Path, default=gate_screen.TABLE)
    args = ap.parse_args(argv)

    try:
        table = gate_screen.load(args.table)
    except (OSError, ValueError, KeyError) as error:
        print(f"render_gate_screen: cannot read the table: {error}")
        return 2

    if args.list:
        for screen in table["screens"]:
            names = {m.group(1) for line in gate_screen.lines_of(screen)
                     for m in gate_screen.PLACEHOLDER.finditer(line)}
            takes = " ".join("--" + ("path" if n == "paths" else n)
                             for n in gate_values.SELECTORS.get(screen["key"], ()))
            names |= {"offers"} if screen.get("offers") else set()
            run = "--run" if screen["key"] in gate_values.READERS else ""
            print(f"{screen['key']}\t[{screen['label']}]\t{' '.join(sorted(names))}"
                  f"\t{' '.join(x for x in (run, takes) if x)}")
        return 0

    key = args.screen or args.after
    candidates = None
    selectors = {"paths": args.paths, "item": args.item, "unit": args.unit,
                 "group": args.group, "check": args.check, "stage": args.stage}
    try:
        screen = gate_screen.screen_of(table, key) if key else None
        if screen is not None and screen.get("offers"):
            offers = gate_values.offers_for(args.run, key, selectors)
            if args.screen:
                values = gate_values.values_for(args.run, key, selectors)
                sys.stdout.write(gate_screen.render(table, key, values,
                                                    offers=offers))
                return 0
            for choice, word, then in gate_screen.after_many(
                    table, key, args.answer, offers):
                print(f"choice: {choice['key']}")
                print(f"then: {word}")
                if choice.get("choose"):
                    print(f"choose: {choice['choose']}")
                if choice.get("back_to"):
                    print(f"back to: {choice['back_to']}")
                if choice.get("stage"):
                    print(f"sent back to: {choice['stage']}")
                print(then["says"])
                print(f"(the guide: {then['section']})")
            return 0
        if screen is not None and screen.get("candidates"):
            if args.run is None or not args.paths:
                print(f"render_gate_screen: the screen {key!r} offers the run's "
                      f"licenses; give --run and a --path for each file on it")
                return 2
            try:
                candidates = run_candidates(args.run, args.paths)
            except (OSError, ValueError) as error:
                print(f"render_gate_screen: cannot read {args.run / MACHINE}: {error}")
                return 2
        if args.screen:
            if key not in gate_values.READERS:
                given = [n for n, v in selectors.items() if v]
                if args.run is not None or given:
                    print(f"render_gate_screen: the screen {key!r} has no values "
                          f"to read; it takes no --run or selector")
                    return 2
                values = {}
            else:
                values = gate_values.values_for(args.run, key, selectors)
            sys.stdout.write(gate_screen.render(table, args.screen, values,
                                                candidates))
            return 0
        if (args.run is not None or args.paths) and candidates is None:
            print(f"render_gate_screen: --run and --path after an answer are only "
                  f"for a screen whose choices are the run's licenses; {key!r} "
                  f"is not one")
            return 2
        if len(args.answer) != 1:
            print(f"render_gate_screen: --after {key} needs one --answer")
            return 2
        choice, word, then, expression = gate_screen.after(
            table, args.after, args.answer[0], candidates)
    except (gate_screen.GateError, gate_values.ValueError_) as error:
        print(f"render_gate_screen: {error}")
        return 1
    print(f"choice: {choice}")
    print(f"then: {word}")
    if expression is not None:
        print(f"expression: {expression}")
    print(then["says"])
    print(f"(the guide: {then['section']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
