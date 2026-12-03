#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the first screen of stage 9 report's plan: where each licence's text
comes from.

Stage 9 report's first stop opens on the screen that says what the
deliverables will be built from. Composed by the orchestrator from the plan,
that screen can miss what the person deciding needs -- a count of notices put
in and left out says nothing about where the attribution's text is taken from
-- and can copy a file's lines wrongly, with nothing to stop it. So the values
are rendered here and the block is pasted unchanged, as stage 8 assessment's
obligation list is.

**What the screen is about is where each text comes from**, the one thing the
person decides at this stop that changes what the recipient is handed. So the
block is one table, one row per concluded licence (and one more per place, where
the package's lines declaring a licence stand in for a text it does not carry):
how many obligations stage 8 assessment found for the licence, the file the
text is taken from by default, the lines taken, and what kind of place that is.
The conclusion itself is stage 7's and was approved there, so it is one line per
distribution unit, without the reasons -- ``REPORT.md`` says those.

**The documents at the top of the package are on this screen too**, in a second
table: an ``AUTHORS`` or a ``NOTICE`` there is handed to the recipient as the
licence document at the top is, and stage 7 conclusion never put it to a
person, so this is where the person first sees it. A row says the file, the
lines (the whole file), whether the rule puts it in, and where it goes: right
after the heading, or after all the groups for a document below the top that
goes with no group (``placed_after`` absent). A document below the top that
goes with a group is on that group's screen, not here. Why one is left out is a
sentence, so the orchestrator says it under the block.

**The lines are the lines the build takes, not the lines the scanner matched.**
A licence document is taken whole (``transform_report.py``, rank 1), so its row
says the whole file and counts its lines the way the build does: line breaks
written as CR LF or CR alone count once, and empty lines after the last are not
lines. That is read from the file itself, because the plan's candidate row
keeps the span the scanner matched. Every encoding the person can be asked
about writes the line break as the one byte LF, so the count does not wait on
that answer.

**A licence no obligation asks attribution for still gets one**, and the
reader who sees "none" in the obligations column and then the licence's text in
the attribution file asks which is wrong. The block prints the count, and the
reason is said under it by the orchestrator (stage 9 report's ``SKILL.md``,
The first stop): it is a sentence, and the block holds values and names only.

The words in the block are **read at run time** from the report skill's
``references/screen-names.md``; this file keeps no copy of them.

CLI:
  render_report_plan.py --run <run dir>
      --names <report skill>/references/screen-names.md [--out <path>]

Reads ``<run>/stages/report-plan.json``, ``<run>/conclusion-result.json``,
``<run>/assessment-result.json`` and the files the plan names under the run.

Exit 0 = block written; 1 = an input is missing or unreadable, the plan was
written from another conclusion, a unit has no assessment, a licence document
the plan names is not in the run, or a name is missing from the table (fail
closed -- each would print a value nobody established); 2 = usage error.
Stdlib only, read-only apart from --out.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
# The build's own line convention, so the whole file is counted as the build
# writes it (CR LF and CR alone become LF, empty lines after the last go).
from line_breaks import to_convention  # noqa: E402

BLOCK_ID = "report/built-from"

PLAN = PurePosixPath("stages") / "report-plan.json"
CONCLUSION = "conclusion-result.json"
ASSESSMENT = "assessment-result.json"
UPSTREAM = "materials/upstream/"

# A row of the name table: | `key` | name | origin |.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# The kind of place a text is taken from, by the rank the ranked search gave it
# (``license_text_source.TIER_NAMES``). Rank 1 splits in two on where the file
# sits: the package root, or a subdirectory, whose licence covers that part.
KIND_KEYS = {
    (1, True): "kind.root-document",
    (1, False): "kind.subdir-document",
    2: "kind.prose",
    3: "kind.header-comment",
    4: "kind.declaration-lines",
    5: "kind.nothing",
}

KEYS = ("title.built-from", "label.concluded", "label.package-root",
        "label.source", "column.licence", "column.obligations",
        "column.file", "column.lines", "column.kind",
        "state.no-obligation", "state.whole-file", "state.no-file",
        ) + tuple(sorted(set(KIND_KEYS.values())))
# Read only when the plan has a document this screen shows.
DOCUMENT_KEYS = ("label.documents", "column.document", "column.default",
                 "column.place", "state.put-in", "state.left-out",
                 "place.after-heading", "place.after-groups")


# The rows that say where a text comes from: a licence's, and the exception's of
# an `A WITH B` whose two texts are taken from two places (transform_report.py).
TEXT_KINDS = ("license-text", "exception-text")


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_report_plan: {message} -- fail closed\n")
    return 1


def content_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def read_names(path):
    """The name table, as ``{key: name}``. Rows without an origin are refused."""
    names = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = ROW.match(line.strip())
        if match and match.group(3).strip():
            names[match.group(1)] = match.group(2).strip()
    return names


def name_for(names, key):
    if key not in names:
        raise RenderError(f"the name table has no row for {key!r}")
    return names[key]


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def pad(text, columns):
    return text + " " * (columns - width(text))


def whole_file_lines(run_dir, rel_path):
    """How many lines the build takes when it takes ``rel_path`` whole."""
    path = run_dir / rel_path
    try:
        data, _ = to_convention(path.read_bytes())
    except OSError:
        raise RenderError(
            f"the plan takes the whole of {rel_path}, which is not in the run "
            f"({path}) -- the screen would give it lines nobody counted")
    body = data[:-1] if data.endswith(b"\n") else data
    return len(body.split(b"\n")) if body else 0


def package_root(rows):
    """``materials/upstream/<dir>`` when every place the table names is under
    it, else None (the paths are then printed as the plan has them)."""
    roots = set()
    for row in rows:
        for place in places_of(row["options"][0]):
            path = place[0]
            if not path.startswith(UPSTREAM):
                return None
            roots.add(UPSTREAM + path[len(UPSTREAM):].split("/", 1)[0])
    return roots.pop() if len(roots) == 1 else None


def places_of(option):
    """``(path, start, end)`` for each place the default takes text from."""
    if option["tier"] == 5:
        return []
    if option["tier"] == 4:
        return [(d["path"], d["start_line"], d["end_line"])
                for d in option.get("declarations") or []]
    return [(option["path"], option.get("start_line"), option.get("end_line"))]


def under_root(path, root):
    return path[len(root) + 1:] if root else path


def obligations_for(lic, units, assessed):
    """How many obligations stage 8 assessment found for ``lic`` in ``units``.

    An expression ``A WITH B`` is assessed as its licence and its exception, so
    an obligation of either counts. Counted once each (``obligation_ref``)
    however many of the units carry it.
    """
    parts = {lic, *(p.strip() for p in lic.split(" WITH "))}
    refs = set()
    for unit in units:
        if unit not in assessed:
            raise RenderError(
                f"the attribution group of {lic!r} includes {unit!r}, which "
                f"assessment-result.json has no entry for -- the screen cannot "
                f"say what stage 8 found for it")
        for row in assessed[unit].get("obligations_resolved") or []:
            if row.get("license") in parts:
                refs.add(row.get("obligation_ref"))
    return len(refs)


def table_rows(plan, groups, assessed, run_dir, names, root):
    """The table's cells, one list per line, in the plan's order."""
    out = []
    for row in plan["rows"]:
        if row.get("kind") not in TEXT_KINDS:
            continue
        lic = row["license_id"]
        if lic not in groups:
            raise RenderError(
                f"the plan has a text row for {lic!r} and no attribution group "
                f"for it -- the plan is not one transform_report.py writes")
        if row["kind"] == "exception-text":
            # The exception's text of an `A WITH B` whose two texts are taken
            # apart: its own line under the licence's, named by the exception.
            # Its obligations are counted on the licence's line (the expression).
            first = [row["part_id"], ""]
        else:
            count = obligations_for(lic, groups[lic].get("units") or [], assessed)
            first = [lic, str(count) if count else name_for(names, "state.no-obligation")]
        option = row["options"][0]
        tier = option["tier"]
        if tier == 5:
            out.append(first + [name_for(names, "state.no-file"), "",
                                name_for(names, KIND_KEYS[5])])
            continue
        if tier == 1:
            path = option["path"]
            at_root = "/" not in under_root(path, root) if root else False
            lines = (f"1-{whole_file_lines(run_dir, path)} "
                     f"({name_for(names, 'state.whole-file')})")
            out.append(first + [under_root(path, root), lines,
                                name_for(names, KIND_KEYS[(1, at_root)])])
            continue
        for n, (path, start, end) in enumerate(places_of(option)):
            lead = first if n == 0 else ["", ""]
            out.append(lead + [under_root(path, root), f"{start}-{end}",
                               name_for(names, KIND_KEYS[tier])])
    if not out:
        raise RenderError("the plan has no licence text row")
    return out


def document_rows(plan, run_dir, names, root):
    """The second table's cells: the documents this screen shows.

    A document at the top (``placed_after`` heading) and one that goes with no
    group (``placed_after`` absent); one that goes with a group is on that
    group's screen.
    """
    out = []
    for row in plan["rows"]:
        if row.get("kind") != "legal-document":
            continue
        placed_after = row.get("placed_after")
        if placed_after not in (None, "heading"):
            continue
        lines = (f"1-{whole_file_lines(run_dir, row['path'])} "
                 f"({name_for(names, 'state.whole-file')})")
        default = name_for(names, "state.put-in" if row.get("default") == "include"
                           else "state.left-out")
        place = name_for(names, "place.after-heading" if placed_after == "heading"
                         else "place.after-groups")
        out.append([under_root(row["path"], root), lines, default, place])
    return out


def aligned(cells):
    """Cells as lines, each column as wide as its widest cell."""
    widths = [max(width(line[i]) for line in cells) for i in range(len(cells[0]))]
    return ["  ".join(pad(cell, widths[i]) for i, cell in enumerate(line)).rstrip()
            for line in cells]


def labelled(label, values):
    head = f"{label}: "
    return [f"{head if i == 0 else ' ' * width(head)}{value}"
            for i, value in enumerate(values)]


def render(run_dir, names):
    """The block, as a string ending in a newline."""
    for key in KEYS:
        name_for(names, key)
    plan_path = run_dir / PLAN
    conclusion_path = run_dir / CONCLUSION
    assessment_path = run_dir / ASSESSMENT
    try:
        plan_bytes = plan_path.read_bytes()
        conclusion_bytes = conclusion_path.read_bytes()
        assessment_bytes = assessment_path.read_bytes()
        plan = json.loads(plan_bytes)
        conclusion = json.loads(conclusion_bytes)
        assessment = json.loads(assessment_bytes)
    except (OSError, ValueError) as error:
        raise RenderError(f"cannot read an input: {error}")
    based_on = (plan.get("based_on") or {}).get("content_hash")
    if based_on != content_hash(conclusion_bytes):
        raise RenderError(
            f"the plan was written from another conclusion-result.json "
            f"(based_on {based_on}, the run's is {content_hash(conclusion_bytes)})"
            f" -- write the plan again from step 1")

    groups = {g["license_id"]: g for g in plan.get("attribution_groups") or []}
    assessed = {u.get("unit"): u for u in assessment.get("units") or []}
    text_rows = [r for r in plan.get("rows") or [] if r.get("kind") in TEXT_KINDS]
    root = package_root(text_rows)

    units = [(u.get("unit", ""), u.get("concluded", ""))
             for u in conclusion.get("units") or []]
    if not units:
        raise RenderError("conclusion-result.json concludes no unit")
    unit_width = max(width(u) for u, _ in units)

    lines = [name_for(names, "title.built-from"),
             screen_block.opening_rule(BLOCK_ID)]
    lines += labelled(name_for(names, "label.concluded"),
                      [f"{pad(u, unit_width)}  {c}" for u, c in units])
    lines.append("")
    if root:
        lines += labelled(name_for(names, "label.package-root"), [root])
        lines.append("")
    header = [name_for(names, key) for key in
              ("column.licence", "column.obligations", "column.file",
               "column.lines", "column.kind")]
    lines += aligned([header] + table_rows(plan, groups, assessed, run_dir,
                                           names, root))
    documents = [row for row in plan.get("rows") or []
                 if row.get("kind") == "legal-document"
                 and row.get("placed_after") in (None, "heading")]
    if documents:
        for key in DOCUMENT_KEYS:
            name_for(names, key)
        if root and not all(d["path"].startswith(root + "/") for d in documents):
            raise RenderError(
                "a document the plan names is not under the package root the "
                "table's paths are printed under")
        lines += ["", name_for(names, "label.documents")]
        lines += aligned([[name_for(names, key) for key in
                           ("column.document", "column.lines", "column.default",
                            "column.place")]]
                         + document_rows(plan, run_dir, names, root))

    label = name_for(names, "label.source")
    indent = " " * (width(label) + 2)
    lines += ["",
              f"{label}: {plan_path.resolve()}",
              indent + content_hash(plan_bytes),
              indent + str(assessment_path.resolve()),
              indent + content_hash(assessment_bytes),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path,
                    help="the report skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    try:
        names = read_names(args.names)
    except OSError as error:
        return fail(f"cannot read the name table: {error}")
    try:
        block = render(args.run, names)
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_report_plan: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
