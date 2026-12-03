#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen's search block against the run's record and files.

``render_search.py`` says where a pattern occurs in the run's files and how
often, and the orchestrator pastes it when a gate rests on an absence. This rebuilds the block from the run's interpretation
result and its materials and compares it with what went on screen, byte for
byte -- the shape every block check has, so the thing being checked cannot
choose what it is checked against.

**What is rebuilt comes from the screen.** The pattern, its case handling, the
range and the files are all printed in the block as values, so they are read
back out of it with the name table the renderer used. What this catches is a
count the screen changed -- a "0" written over a file that has a match -- and a
block that claims a range it did not search.

The findings name differing lines by number and do not print them. This block
carries no upstream text, but it sits beside the excerpt block at the same
gates, and its findings take the same shape.

**Every block on the screen is rebuilt**, not the first: a screen that answers
several questions pastes several searches, and rebuilding only the first would
leave the second and later unchecked.

**A search the turn ran must be on screen** (``--ran``). The places a search
gives reach the person only through its block; a reply that runs one and then
says what it found in its own words can drop a file, and nothing else would
notice: a summary such as "most match once near the top; the ones with several
are ..." can leave out the one file whose matching line says that file is not
distributed. So each ``render_search.py`` call the turn made and that
succeeded must have a block on the turn's screens with the same pattern, case
handling and range (the same files, when it named files). ``--ran`` is a JSON
list of the calls' command lines, which the exit hook takes from the
transcript; ``--turn`` is the text of the turn's replies, where the blocks are
looked for (a screen put up earlier in the same turn reached the person too).
A call asking for ``--help`` is not a search.

CLI:
  check_screen_vs_search.py --screen <path> --run <run>
      --names <scope skill>/references/screen-names.md
      [--ran <json list of command lines> --turn <path>]

Exit 0 = every block matches and every search the turn ran is on screen; 1 =
one does not (the findings are printed); 2 = usage error or an input that
cannot be read; 3 = the screen carries no search block and the turn ran none.
Stdlib only, read-only.
"""
import argparse
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_search as renderer  # noqa: E402
import screen_block  # noqa: E402

SHOWN_AT_MOST = 12


def differing(shown, rebuilt):
    """The 1-based block lines where the two differ, as a short list."""
    ours, theirs = shown.splitlines(), rebuilt.splitlines()
    numbers = [i + 1 for i in range(max(len(ours), len(theirs)))
               if i >= len(ours) or i >= len(theirs) or ours[i] != theirs[i]]
    said = ", ".join(str(n) for n in numbers[:SHOWN_AT_MOST])
    if len(numbers) > SHOWN_AT_MOST:
        said += f" and {len(numbers) - SHOWN_AT_MOST} more"
    return (f"lines that differ (numbered from the block title as line 1): {said}\n"
            f"the block on screen has {len(ours)} lines and the rebuilt one "
            f"{len(theirs)}. Paste the script's output again, without "
            f"editing it")


def search_blocks(text):
    """Every search block as it appeared, in order, each with the line above
    its heading: the pattern the orchestrator searched for, which the renderer
    prints there, outside the dotted rules."""
    found, at = [], 0
    for block_id, block in screen_block.parse(text)[0]:
        where = text.find(block, at)
        if where < 0:
            where = text.find(block.split("\n", 1)[-1], at)
        at = max(where, at) + 1
        if block_id != renderer.BLOCK_ID:
            continue
        above = text[:max(where, 0)].rstrip("\n").rsplit("\n", 1)[-1]
        found.append(above + "\n" + block)
    return found


# Where a shell command ends; the words after it are not the script's arguments.
SHELL_OPERATORS = frozenset({"|", "||", "&", "&&", ";", ";;", ">", ">>", "<",
                             "(", ")"})


def ran_selection(command):
    """``(pattern, ignore_case, paths, everywhere)`` of a ``render_search.py``
    call, or None when the command is not one (or only asks for its usage).

    Read with the script's own options, so a call the script would accept is
    read the way the script reads it; what the person needs to find on screen is
    what was searched, and those four say it."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return None
    start = next((i for i, w in enumerate(words)
                  if Path(w).name == "render_search.py"), None)
    if start is None:
        return None
    args = []
    for word in words[start + 1:]:
        if word in SHELL_OPERATORS or re.fullmatch(r"\d?[<>]&?\d?", word):
            break
        args.append(word)
    if "-h" in args or "--help" in args:
        return None
    ap = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    ap.add_argument("--pattern")
    ap.add_argument("--ignore-case", action="store_true")
    ap.add_argument("--path", action="append", dest="paths", default=[])
    ap.add_argument("--all", action="store_true", dest="everywhere")
    try:
        known, _ = ap.parse_known_args(args)
    except (argparse.ArgumentError, SystemExit):
        return None
    if known.pattern is None:
        return None
    return known.pattern, known.ignore_case, known.paths, known.everywhere


def same_search(ran, stated):
    pattern, ignore_case, paths, everywhere = ran
    s_pattern, s_case, s_paths, s_everywhere = stated
    return (pattern == s_pattern and ignore_case == s_case
            and everywhere == s_everywhere
            and (everywhere or set(paths) == set(s_paths)))


def describe(ran, names):
    pattern, ignore_case, paths, everywhere = ran
    case = "case ignored" if ignore_case else "case kept"
    where = ("every file the run read" if everywhere
             else "the files " + ", ".join(paths))
    return f"pattern `{pattern}` ({case}) over {where}"


def not_on_screen(commands, turn_text, names):
    """The searches the turn ran that have no block with the same selection."""
    stated = [s for s in (selection(b, names) for b in search_blocks(turn_text))
              if s is not None]
    missing = []
    for command in commands:
        ran = ran_selection(command)
        if ran is not None and not any(same_search(ran, s) for s in stated):
            missing.append(ran)
    return missing


def value(block, names, key):
    """The text after ``<name>: `` on the block's own line for ``key``."""
    head = f"{names.get(key, '')}: "
    for line in block.splitlines():
        if names.get(key) and line.startswith(head):
            return line[len(head):]
    return None


def selection(block, names):
    """``(pattern, ignore_case, paths, everywhere)`` as the block states them,
    or None when a value the rebuild needs is not there."""
    pattern = value(block, names, "label.pattern")
    case = value(block, names, "label.case")
    reach = value(block, names, "label.range")
    if pattern is None or case is None or reach is None:
        return None
    file_label = re.escape(names.get("label.file", ""))
    paths = []
    for line in block.splitlines():
        match = file_label and re.match(rf"^{file_label}:\s+(\S.*)$", line)
        if match and match.group(1).strip() not in paths:
            paths.append(match.group(1).strip())
    return (pattern, case == names.get("state.case-ignored"), paths,
            reach == names.get("state.range-all"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path)
    ap.add_argument("--ran", type=Path,
                    help="a JSON list of the render_search.py command lines "
                         "the turn ran and that succeeded")
    ap.add_argument("--turn", type=Path,
                    help="the text of the turn's replies (with --ran)")
    args = ap.parse_args(argv)
    if (args.ran is None) != (args.turn is None):
        ap.error("--ran and --turn go together")

    try:
        blocks = search_blocks(args.screen.read_text(encoding="utf-8"))
        commands = (json.loads(args.ran.read_text(encoding="utf-8"))
                    if args.ran else [])
        turn_text = args.turn.read_text(encoding="utf-8") if args.turn else ""
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_search: cannot read the screen: {error}")
        return 2
    if not isinstance(commands, list) or not all(isinstance(c, str)
                                                 for c in commands):
        print("check_screen_vs_search: --ran is not a list of command lines")
        return 2
    if not blocks and not commands:
        return 3

    try:
        names = renderer.read_names(args.names)
    except (OSError, ValueError) as error:
        print(f"check_screen_vs_search: cannot read the input: {error}")
        return 2

    findings = []
    for ran in not_on_screen(commands, turn_text, names):
        findings.append(
            f"a search this turn ran is not on screen: {describe(ran, names)}. "
            "Paste the block render_search.py printed for it, unchanged, inside "
            "the screen: the places it found reach the person only through that "
            "block, and a retelling in your words can leave a file out")
    for number, shown in enumerate(blocks, 1):
        which = f"search block {number} of {len(blocks)}"
        stated = selection(shown, names)
        if stated is None:
            findings.append(
                f"{which} lacks the row for the pattern searched, for case, or "
                "for where it searched. Without all three there is nothing to "
                "rebuild it against")
            continue
        pattern, ignore_case, paths, everywhere = stated
        if not everywhere and not paths:
            findings.append(f"{which} says it searched the listed files, but "
                            "it has no file row")
            continue
        try:
            rebuilt = renderer.render(args.run, pattern, ignore_case,
                                      [] if everywhere else paths, everywhere,
                                      names)
        except renderer.RenderError as error:
            findings.append(f"{which}: cannot build the block from this run's "
                            f"records: {error}")
            continue
        except (OSError, ValueError) as error:
            print(f"check_screen_vs_search: cannot read the input: {error}")
            return 2
        if shown != rebuilt:
            findings.append(f"{which} does not match the one rebuilt from this "
                            f"run's records and files\n" + differing(shown, rebuilt))

    if not findings:
        return 0
    print("check_screen_vs_search: " + "\n".join(findings))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
