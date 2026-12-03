#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print what stage 9 report's plan says for one attribution group, as the
group's screen (``report-group``) puts it to the person.

**Why this exists.** The group's screen used to have the orchestrator say, in
its own sentences, where the group's license text comes from, what else could
be chosen, how many notices go in, which names are not treated as rights
holders and why, and the tallies. Each of those is a value of the plan, and a
run retelling them put this tool's own design on the screen beside them: that
other files carry the same text "but cannot be chosen, because the conclusion
gate did not ask about them", that a document "is a document, not a name".
A guide rule against such sentences leaves the
orchestrator writing them; a block the tool prints from the plan does not. So
the screen is this block, the excerpt block (``--group <id> --plan``) and the
question (``render_gate_screen.py --screen report-group``), and stage 9's guide
asks for no sentence of the orchestrator's around them. The exit hook holds
this block against the plan (``check_screen_vs_report_group_facts.py``).

**What it prints**, in the order the guide asks for them: the text (or, for
``A WITH B``, the license's and the exception's), each with where it comes
from by default, which kind of file that is and whether the tool changes it;
the other texts that can be chosen (only the ones that can: an option the plan
marks not selectable is one no screen offers); for a group with no full text,
what was looked for and not found and what stands in its place; the package's
own documents that go with the group; the notices, counted, with the ones read
in more than one spelling; the lines not put in as rights holders and the text
not read as a name, each by file and line with the plan's reason; whether the
package has a document listing its authors; and the tallies. A notice's words
and a name are upstream text and are not printed here: the excerpt block
quotes them with the same file and lines.

CLI:
  render_report_group_facts.py --run <run> --group <license id>

Exit 0 = printed; 1 = the plan has no such group (said on stdout); 2 = usage
error or an unreadable plan. Stdlib only, read-only.
"""
import argparse
import json
import re
import sys
import textwrap
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
from gate_values import in_package  # noqa: E402

BLOCK_ID = "report/group-facts"
PLAN = Path("stages") / "report-plan.json"

KIND = {
    "license-document": "a license document",
    "prose-carrying-the-full-text": "a document that carries the full text",
    "source-header-comment": "a source file's header comment",
    "declaring-lines": "lines that declare the license",
}


BUILT = re.compile(r"^materials/build-generated/[^/]+/")
WIDTH = 80


class FactsError(Exception):
    """A group the plan does not hold."""


def named(path):
    """A file from the package's top directory, and a file the build made
    named as such (it is not in the package as downloaded)."""
    path = str(path or "")
    if BUILT.match(path):
        return BUILT.sub("", path, count=1) + " (made by the build)"
    return in_package(path)


def wrapped(lines):
    """Each line folded at the screen's width, its continuation indented
    under its own text."""
    out = []
    for line in lines:
        if len(line) <= WIDTH:
            out.append(line)
            continue
        lead = len(line) - len(line.lstrip(" "))
        hang = lead + 2
        out += textwrap.wrap(line, WIDTH, initial_indent="",
                             subsequent_indent=" " * hang,
                             break_long_words=False, break_on_hyphens=False)
    return out


def kind_of(option):
    return KIND.get(option.get("tier_name"), option.get("tier_name") or "a file")


def lines_of(option):
    start, end = option.get("start_line"), option.get("end_line")
    if start is None:
        return ""
    return f", lines {start}-{end}" if end not in (None, start) else f", line {start}"


def changes_of(option):
    transforms = option.get("transforms") or []
    if not transforms:
        return "used as the file has it"
    return "changed by the tool: " + ", ".join(t.replace("-", " ") for t in transforms)


def place(path, location):
    start, _, end = str(location or "").partition("-")
    where = named(path)
    if not start:
        return where
    return f"{where} line {start}" if end in ("", start) else f"{where} lines {start}-{end}"


def span_of(option, provenance):
    """Where the default text is read: the whole file, or its lines. The
    group's own record (``license_text``) says it for the default, and an
    option the lines its text spans."""
    if provenance and provenance.get("path") == option.get("path"):
        start, _, end = str(provenance.get("location") or "").partition("-")
        if provenance.get("extent") == "whole-file":
            return f", the whole file (lines {start}-{end or start})"
        if start:
            return f", lines {start}-{end}" if end not in ("", start) else f", line {start}"
    return lines_of(option)


def declared_at(option):
    """Each place a rank 4 option's declaring lines are read at, or the
    option's own place when it names no declarations."""
    places = option.get("declarations") or []
    if not places:
        return None
    return "; ".join(
        f"{named(d.get('path'))}{lines_of(d)}" for d in places)


def text_lines(row, label, provenance=None, part=False):
    """The lines for one text row: the license's, or a part of ``A WITH B``
    (``part``: the other part's text is carried, so this one missing does not
    leave the group with its notices alone)."""
    out = []
    options = row.get("options") or []
    passed = row.get("ranks_passed_over")
    if passed is not None and not row.get("lands_in"):
        out.append(f"{label}: no file in the package carries it, and no lines "
                   f"declare it.")
        out += [f"  Looked for {KIND.get(t.get('tier_name'), t.get('tier_name'))}: "
                f"{t.get('why')}" for t in passed]
        if part:
            out.append("  Nothing is written in this part's place; the other "
                       "part's text and this group's notices are, and "
                       "LICENSES/ gets no file for this part.")
        else:
            out.append("  The attribution file carries this group's copyright "
                       "notices alone, and LICENSES/ gets no file for it.")
        out.append("  REPORT.md hands the text to whoever provides the software.")
        out.append("  There is no text to choose.")
        return out
    default = next((o for o in options if o.get("id") == row.get("default")),
                   options[0] if options else None)
    if default is None:
        return [f"{label}: the plan holds no text."]
    if passed is not None:
        out.append(f"{label}: no file in the package carries the full text.")
        out += [f"  Looked for {KIND.get(t.get('tier_name'), t.get('tier_name'))}: "
                f"{t.get('why')}" for t in passed]
        where = declared_at(default) or (f"{named(default.get('path'))}"
                                         f"{span_of(default, provenance)}")
        out.append(f"  In its place: {where} ({kind_of(default)}), "
                   f"{changes_of(default)}.")
        out.append("  LICENSES/ gets no file for it: that folder holds only "
                   "full texts.")
    else:
        out.append(f"{label}: {named(default.get('path'))}"
                   f"{span_of(default, provenance)} ({kind_of(default)}), "
                   f"{changes_of(default)}.")
    others = [o for o in options
              if o is not default and o.get("selectable") is not False]
    if not others:
        out.append("  No other text can be chosen.")
    else:
        out.append(f"  Other texts you can choose instead: {len(others)}.")
        # One row a line, set in under its lead, with no bullet: the block goes
        # on a screen outside any code fence, and a line that starts the way a
        # markdown list does is drawn as one (gates.md, Nothing inside the frame
        # may start a line the way markdown starts a construct). The same for
        # the rows of names below.
        out += [f"    {named(o.get('path'))}{lines_of(o)} ({kind_of(o)})"
                for o in others]
    return out


def document_lines(row):
    path = named(row.get("path"))
    roles = row.get("roles") or []
    why = []
    if row.get("scanner_legal"):
        why.append("the scanner classified it as a legal file")
    if "license" in roles:
        why.append("it is mainly license text")
    if "author" in roles:
        why.append("it is mainly a list of authors")
    included = row.get("default") == "include"
    out = [f"Package document {path}: "
           f"{'put in' if included else 'left out'} by default"
           f"{'' if included else ' (' + str(row.get('why_left_out')) + ')'}; "
           f"a document because {' and '.join(why) or 'the plan lists it as one'}."]
    out.append("  Put in, the whole file follows the group's text, before its "
               "notices, with no file name above it.")
    return out


def render(run, group_id):
    plan = json.loads((Path(run) / PLAN).read_text(encoding="utf-8"))
    group = next((g for g in plan.get("attribution_groups") or []
                  if g.get("license_id") == group_id), None)
    if group is None:
        raise FactsError(f"the plan has no attribution group {group_id!r}")
    rows = plan.get("rows") or []
    of = [r for r in rows if r.get("license_id") == group_id]
    text_row = next((r for r in of if r.get("kind") == "license-text"), None)
    exception_row = next((r for r in of if r.get("kind") == "exception-text"), None)

    out = [f"What the plan puts in the attribution file for {group_id}",
           screen_block.opening_rule(BLOCK_ID)]
    if exception_row is not None:
        out += text_lines(text_row or {}, f"The license's text ({text_row.get('part_id')})"
                          if text_row else "The license's text",
                          group.get("license_text"), part=True)
        out += text_lines(exception_row,
                          f"The exception's text ({exception_row.get('part_id')})",
                          group.get("exception_text"), part=True)
    else:
        out += text_lines(text_row or {}, f"The text of {group_id}",
                          group.get("license_text"))

    placed = {f"license-text:{group_id}"}
    if group.get("main"):
        placed.add("heading")
    documents = [r for r in rows if r.get("kind") == "legal-document"
                 and r.get("placed_after") in placed]
    for row in documents:
        out.append("")
        out += document_lines(row)

    tally = group.get("tally") or {}
    spellings = sum(1 for r in of if r.get("kind") == "notice-spelling")
    left_out = len(group.get("copyright_notices_left_out") or [])
    out.append("")
    out.append(f"Copyright notices: {tally.get('distinct_notices', 0)} distinct, "
               f"from {tally.get('copyright_findings', 0)} found in the "
               f"{tally.get('files_examined', 0)} files of this group, all put "
               f"in by default; {left_out} left out.")
    if spellings:
        out.append(f"  Read in more than one spelling: {spellings}. Each goes in "
                   f"once, in the spelling read first; the other spellings are "
                   f"offered as a change.")
    names = group.get("names_not_treated_as_rights_holders") or []
    if names:
        out.append(f"Not put in as a rights holder: {len(names)}.")
        out += [f"    {place(n.get('path'), n.get('location'))}: "
                f"{n.get('why_not_a_rights_holder')}" for n in names]
    else:
        out.append("Not put in as a rights holder: none.")
    not_names = group.get("detections_not_read_as_names") or []
    if not_names:
        out.append(f"Not read as a name: {len(not_names)}.")
        out += [f"    {place(n.get('path'), n.get('location'))}: "
                f"{n.get('why_not_a_name')}" for n in not_names]
    authors_docs = [r for r in rows if r.get("kind") == "legal-document"
                    and "author" in (r.get("roles") or [])]
    if authors_docs:
        out.append("A document listing the package's authors: " + ", ".join(
            f"{named(r.get('path'))} ("
            f"{'put in whole' if r.get('default') == 'include' else 'left out'}"
            f" by default)" for r in authors_docs) + ".")
    else:
        out.append("The package has no document listing its authors.")
    out.append(f"Author lines found: {tally.get('author_lines_found', 0)}, of "
               f"which naming a rights holder already in a notice: "
               f"{tally.get('author_lines_naming_a_holder', 0)}. "
               f"Lines you added: {tally.get('added_by_person', 0)}; notices "
               f"you took out: {tally.get('left_out_by_person', 0)}.")
    body = wrapped(out[2:])
    return "\n".join(out[:2] + body + [screen_block.closing_rule(), ""])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--group", required=True)
    args = ap.parse_args(argv)
    try:
        sys.stdout.write(render(args.run, args.group))
    except FactsError as error:
        print(f"render_report_group_facts: {error}")
        return 1
    except (OSError, ValueError) as error:
        print(f"render_report_group_facts: {error}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
