#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that says where a pattern occurs in the run's files, and
how often -- without the lines themselves.

A gate sometimes rests on an absence: a reason sentence says "no NonCommercial
term appears anywhere in this file", and the orchestrator checks it before the
person relies on it. Running `grep -n` over the upstream file and reading what
comes back would be reading upstream text: every line that matched would reach
the model. **Whether something is there is answered by where
and how often, and neither needs the text.** So this prints, per file, the count
and the line numbers, and the orchestrator pastes the block unchanged (a search
that checks for "nowhere" returns the places and the count only).

**A file with no match is printed with its zero** (the empty answer is
said as a value). A block that listed only the hits would let "this file was not
searched" and "this file has none" read the same. Searching the whole run is the
exception: there the files without a match are said as one count, because a row
per file would bury the hits under every file the run read, and the count of
files searched is printed beside it so the two still add up.

**The files are the ones the run's record holds, hashed again first.** A path is
taken only if `interpretation-result.json` carries it, and the file must hash to
the record's value (the same check `render_excerpt.py` makes, through the same
class): a search over bytes the run did not conclude on would answer a question
about a different file.

**The pattern is printed as given, on the line above the block.** It is the
orchestrator's text, not upstream's, so it stands outside the dotted rules
(what sits between them is never a model's words), and the
person needs it, right beside the block, to judge what "no match" covers: a pattern
too narrow finds nothing for a reason that has nothing to do with the file. Its
case handling is printed as a value for the same reason. A pattern matches
within one line (Python's `re.search` over each line), and the lines are the
file's own, decoded as UTF-8 with undecodable bytes replaced -- a term split over
a line break is not found, which is the limit the person reads "0" against.

CLI:
  render_search.py --run <run> --pattern <regular expression> [--ignore-case] \
      (--path <run-relative cell path> ... | --all) \
      --names <scope skill>/references/screen-names.md [--out <path>]

Exit 0 = block written; 1 = an input cannot be read, a path is not in the run,
a hash does not match, the pattern does not compile, or a name is missing (fail
closed); 2 = usage error. Stdlib only, read-only apart from --out.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
from render_conclusion_ranking import RenderError, read_names, name_for  # noqa: E402
from render_excerpt import INTERPRETATION, Materials, content_hash, width  # noqa: E402

BLOCK_ID = "upstream/search"

# Line numbers printed per file before the rest are said as a count. Enough for
# the person to open the hits that matter; past it, a row of numbers stops being
# something anyone reads.
SHOWN_LINES = 20

KEYS = (
    "title.search", "label.pattern", "label.case", "state.case-ignored",
    "state.case-kept", "label.range", "state.range-all", "state.range-given",
    "label.file", "label.hits", "label.hit-lines", "label.more-lines",
    "label.searched-files", "label.no-hit-files", "label.source",
)


def fail(message):
    sys.stderr.write(f"render_search: {message} -- fail closed\n")
    return 1


def compiled(pattern, ignore_case):
    try:
        return re.compile(pattern, re.IGNORECASE if ignore_case else 0)
    except re.error as error:
        raise RenderError(f"the pattern does not compile ({error})")


def file_lines(path, expected, matcher, materials, names):
    """One file's rows: its hash, how many lines matched, and which."""
    lines = materials.lines(path, expected)
    hits = [n for n, line in enumerate(lines, 1) if matcher.search(line)]
    out = [f"{name_for(names, 'label.file')}: {path}",
           f"   {expected}",
           f"   {name_for(names, 'label.hits')}: {len(hits)}"]
    if hits:
        said = ", ".join(str(n) for n in hits[:SHOWN_LINES])
        out.append(f"   {name_for(names, 'label.hit-lines')}: {said}")
        if len(hits) > SHOWN_LINES:
            out.append(f"   {name_for(names, 'label.more-lines')}: "
                       f"{len(hits) - SHOWN_LINES}")
    return out, bool(hits)


def render(run, pattern, ignore_case, paths, everywhere, names):
    """The block, as a string ending in a newline."""
    run = run.resolve()
    interpretation_path = run / INTERPRETATION
    record = interpretation_path.read_bytes()
    interpretation = json.loads(record.decode("utf-8"))
    findings = {}
    for finding in interpretation.get("file_findings") or []:
        path = finding.get("path")
        if path in findings:
            raise RenderError(f"the interpretation result carries {path!r} "
                              f"twice")
        findings[path] = finding.get("content_hash")

    matcher = compiled(pattern, ignore_case)
    materials = Materials(run)
    case = "state.case-ignored" if ignore_case else "state.case-kept"
    reach = "state.range-all" if everywhere else "state.range-given"
    # The pattern is the orchestrator's text, so it stands above the block,
    # outside the dotted rules: what sits between them is the run's values
    # and the table's words, never a model's.
    lines = [f"{name_for(names, 'label.pattern')}: {pattern}",
             name_for(names, "title.search"),
             screen_block.opening_rule(BLOCK_ID),
             f"{name_for(names, 'label.case')}: {name_for(names, case)}",
             f"{name_for(names, 'label.range')}: {name_for(names, reach)}",
             ""]

    if everywhere:
        searched = sorted(findings)
        if not searched:
            raise RenderError("the interpretation result carries no files; "
                              "there is nothing to search")
        missed = 0
        for path in searched:
            rows, hit = file_lines(path, findings[path], matcher, materials,
                                   names)
            if hit:
                lines += rows
            else:
                missed += 1
        lines += ["",
                  f"{name_for(names, 'label.searched-files')}: {len(searched)}",
                  f"{name_for(names, 'label.no-hit-files')}: {missed}"]
    else:
        for path in paths:
            if path not in findings:
                raise RenderError(
                    f"the interpretation result has no {path!r}; the screen "
                    f"would answer for a file this run did not read")
            lines += file_lines(path, findings[path], matcher, materials,
                                names)[0]

    label = name_for(names, "label.source")
    pad = " " * (width(label) + 2)
    lines += ["",
              f"{label}: {interpretation_path}",
              pad + content_hash(record),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path,
                    help="the run directory (the one holding stages/ and "
                         "materials/)")
    ap.add_argument("--pattern", required=True,
                    help="a Python regular expression, matched within one line")
    ap.add_argument("--ignore-case", action="store_true")
    where = ap.add_mutually_exclusive_group(required=True)
    where.add_argument("--path", action="append", dest="paths",
                       help="a run-relative cell path to search; repeatable, "
                            "printed in the order given")
    where.add_argument("--all", action="store_true", dest="everywhere",
                       help="search every file the run's record holds")
    ap.add_argument("--names", required=True, type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    try:
        names = read_names(args.names)
        block = render(args.run, args.pattern, args.ignore_case,
                       args.paths or [], args.everywhere, names)
    except RenderError as error:
        return fail(str(error))
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input ({error})")

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
