#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the two blocks that say what stage 8's gate emits, and what it does not.

The manual-approval gate shows a person what the licenses **require**. It does
not show what happens if a requirement is not met. Unless the gate says so,
the reader learns the obligations and signs with no way to tell that
consequence, legal merits and an organisation's own risk rating were never
part of what they received.

Two screens go up for that, one block each, and both blocks are built here
rather than written by the orchestrator, for the same reason the obligation
list is: what reaches the screen is then the data itself, not a retelling of it.
They are two blocks because a screen whose words are a tool's carries one
subject, and these are two.

``assessment/clauses`` -- **what the obligation data says in its own words**,
   on the screen before the limits. Two of its six top-level fields carry
   sentences quoted from the license -- `COPYLEFT CLAUSE` (what carrying the
   license does to the work it sits in) and `PATENT HINTS` (what becomes of the
   patent grant when somebody sues over a patent). They are read from the copy
   the run fetched; none is kept in this tool. Everywhere else in this tool they
   are read as flags and the sentences are thrown away. They are printed here
   **verbatim, untranslated, unfolded**, with the copy they came from, because
   a screen that carries the words does not need them recalled from anywhere
   else. A field the license does not have says so, and says that this is not
   a statement about the license's terms, so "no such field" does not read as
   "no copyleft and no patent risk".

``assessment/limits`` -- **the boundary, as names**, on the screen right before
   the [Approve] one. What is emitted, what is not, and, beside each thing that
   is not, where to take it, side by side so the reader does not have to pair
   two separate lists. Then **what this
   answer rests on**, as values from this run: which declared usage items no
   comparison looked at (taken from the declaration-against-build report, the
   same derivation as the declared premise's screen) and which obligation data,
   at which version, the obligations came from, so the reader has them at the
   approval and not only on earlier screens.
   Naming what a reader did not receive is a statement about this tool's own
   reach, not a reading of any license, so it belongs in the shipped set (EU AI
   Act Article 14(4)(a) is the same idea from the other side -- the person
   overseeing has to be able to see what the system can do **and what it
   cannot**).

**No causation is written.** The blocks put the boundary and the licenses' own
sentences in front of the reader and stop there; joining them with "and
therefore" would make the inference this tool's own, and the tool gives the
material and where it came from, leaving the reading to the person. The
sentences around the blocks are the orchestrator's, outside them.

The words inside the blocks are **read at run time** from the assessment
skill's `references/screen-names.md` (and, for the names of the declared
items, the scope skill's), not copied into this file: names and renderer cannot
drift when there is only one of them. Long verbatim lines are left long --
folding a quotation changes it.

CLI:
  render_assessment_limits.py --block assessment/clauses \
      --assessment <assessment-result.json> \
      --ranking <run>/reference/license-ranking.json \
      --names <assessment skill>/references/screen-names.md [--out <path>]
  render_assessment_limits.py --block assessment/limits \
      --assessment <assessment-result.json> \
      --report <run>/.side/stage-meta/declared-vs-built.json \
      --names <assessment skill>/references/screen-names.md \
      --scope-names <scope skill>/references/screen-names.md [--out <path>]

Exit 0 = block written; 1 = an input is unreadable, a license in play is not in
the ranking, the obligation data's version is not recorded, or a name table has
no row for something the block needs (fail closed -- a boundary the reader
cannot see is the failure this exists to prevent); 2 = usage error. Stdlib
only, read-only apart from --out.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import license_tier  # noqa: E402
import screen_block  # noqa: E402

BLOCK_ID = "assessment/limits"
CLAUSES_BLOCK_ID = "assessment/clauses"
BLOCKS = (CLAUSES_BLOCK_ID, BLOCK_ID)

# A row of the name table: | `key` | name | origin |. Same shape and the same
# required origin column as the scope skill's table.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# Every key this renderer may use. The name table has to carry exactly these
# keys: a key used here with no row fails the render (`name_for`), and a row
# with no use here is a name no screen shows.
KEYS = (
    "title.limits", "title.clauses",
    "heading.emits", "heading.not-emitted", "heading.quotes",
    "heading.rests-on",
    "emits.obligation",
    "not-emitted.consequence", "not-emitted.legal-merits",
    "not-emitted.risk-rating", "not-emitted.own-code",
    "take-to.license-text", "take-to.local-policy", "take-to.legal",
    "rests-on.declaration-only", "rests-on.obligation-data", "rests-on.none",
    "state.absent", "state.unreadable", "note.osadl", "label.source",
)

# The order each group is listed in, and where each thing not emitted goes.
# Fixed here rather than taken from the table so that reordering the reference
# file cannot reorder a screen or re-pair a question with another place. What
# follows from not meeting an obligation goes to the license text first, since
# a license that says so says it there (a termination clause), and to legal for
# the rest; the merits go to legal; the weight of the risk goes to the
# organization's own rules. Whether the licenses here combine with the
# reader's own code is not something the run looked at -- the compatibility
# verdict covers the licenses inside each unit, and the reader's code is not in
# the run -- so it is named here, as a thing not emitted, and goes to legal.
EMITS = ("emits.obligation",)
NOT_EMITTED = (
    ("not-emitted.consequence", ("take-to.license-text", "take-to.legal")),
    ("not-emitted.legal-merits", ("take-to.legal",)),
    ("not-emitted.risk-rating", ("take-to.local-policy",)),
    ("not-emitted.own-code", ("take-to.legal",)),
)


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_assessment_limits: {message} -- fail closed\n")
    return 1


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def read_names(path):
    """The name table, as ``{key: name}``. Rows without an origin are refused."""
    names = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = ROW.match(line.strip())
        if not match:
            continue
        key, name, origin = match.groups()
        if not origin.strip():
            continue
        names[key] = name.strip()
    return names


def name_for(names, key):
    if key not in names:
        raise RenderError(f"the name table has no row for {key!r}")
    return names[key]


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def licenses_in_play(assessment):
    """Every license the distribution units concluded, deduplicated and sorted.

    Read from `units[].concluded` rather than from the obligations that fired:
    a unit whose license raises no obligation still carries whatever its
    `COPYLEFT CLAUSE` and `PATENT HINTS` fields say, and reading the obligations
    would drop exactly those licenses from the screen.
    """
    found = set()
    for unit in assessment.get("units", []):
        found.update(license_tier.decompose(unit.get("concluded") or ""))
    return sorted(found)


def field_lines(field, entry, names):
    """One field, as it goes on screen: its state or value, then its sentences.

    A license with no such field says so on the field's own line rather than
    going quiet: "this license has no copyleft clause" and "this field was not
    looked at" have to stay apart, and an omitted line reads as both.
    """
    if not entry.get("present"):
        return [f"   {field}: {name_for(names, 'state.absent')}"]
    lines = [f"   {field}: {entry.get('value')}"]
    for quote in entry.get("quotes") or []:
        # Never folded. A quotation broken across lines is no longer the
        # sentence the license holds, and this block exists to carry it whole.
        lines.append(f'     "{quote}"')
    if len(lines) == 1:
        lines.append(f"     {name_for(names, 'state.unreadable')}")
    if entry.get("note"):
        lines.append(f"     {name_for(names, 'note.osadl')}: {entry['note']}")
    return lines


def source_lines(label, paths):
    """The files a block was built from: path, then content hash under it."""
    lines = []
    for index, path in enumerate(paths):
        head = f"{label}: " if index == 0 else " " * (width(label) + 2)
        lines.append(f"{head}{path}")
        lines.append(" " * (width(label) + 2) + content_hash(path))
    return lines


def render_clauses(assessment, ranking, names, ranking_path):
    """The block of the obligation data's own sentences, ending in a newline."""
    lines = [name_for(names, "title.clauses"),
             screen_block.opening_rule(CLAUSES_BLOCK_ID)]
    label = name_for(names, "label.source")
    lines.append(f"■ {name_for(names, 'heading.quotes')}")
    judged = ranking.get("licenses") or {}
    for lic in licenses_in_play(assessment):
        entry = judged.get(lic)
        if entry is None:
            raise RenderError(
                f"the units you provide conclude {lic!r} and the run's license "
                f"ranking has no row for it -- the gate cannot say what that "
                f"license's own data holds")
        clauses = entry.get("clauses")
        if clauses is None:
            # A ranking built by an earlier version of this set has no clause material,
            # and every field would then print as "this license has no such
            # field" -- a wrong fact rather than a missing one. Stop instead.
            raise RenderError(
                f"the run's license ranking carries no clause material for "
                f"{lic!r}; it was built by an earlier version and has to be "
                f"rebuilt, or the screen would say the fields are absent")
        fields = clauses.get("fields") or {}
        lines.append(f" {lic}")
        for field in license_tier.CLAUSE_FIELDS:
            lines += field_lines(field, fields.get(field) or {}, names)
        if clauses.get("source"):
            lines.append(f"   {label}: {clauses['source']}")

    lines += [""] + source_lines(label, [ranking_path])
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def declaration_only(report):
    """The declared usage items no comparison looked at, in the screen's order.

    The same derivation as the declared premise's screen (`render_scope.py`,
    ``scope/coverage``): an item is *not checked* when the report calls it
    unverifiable and no comparison touched it. Those are the ones this answer
    takes from the declaration alone. A partly checked item is not listed --
    something of it was compared -- and the premise's screen says which part.
    """
    from render_scope import COVERAGE_ORDER, coverage_state
    unverifiable = {entry["value"].split(".", 1)[-1]
                    for entry in report.get("not_checkable", [])}
    compared = {entry["item"] for entry in report.get("comparisons", [])
                if entry.get("item")}
    found = []
    for item in COVERAGE_ORDER:
        state = coverage_state(item in compared, item in unverifiable)
        if state is None:
            raise RenderError(
                f"the comparison report neither compared {item!r} nor listed it "
                f"as unverifiable, so the screen cannot say what the answer "
                f"rests on")
        if state == "not-checked":
            found.append(item)
    return found


def obligation_data(assessment):
    """Which obligation data the obligations came from, and its version."""
    db = assessment.get("obligation_db") or {}
    if not db.get("source") or not db.get("version"):
        raise RenderError(
            "the assessment records no source or version for the obligation "
            "data, so the screen cannot say which data the obligations came from")
    return f"{db['source']}, {db['version']}"


def render(assessment, report, names, scope_names, sources):
    """The limits block, as a string ending in a newline.

    ``sources`` are the files it was built from (the assessment result and the
    comparison report), printed with their content hashes.
    """
    lines = [name_for(names, "title.limits"),
             screen_block.opening_rule(BLOCK_ID)]

    lines.append(f"■ {name_for(names, 'heading.emits')}")
    lines += [f" · {name_for(names, key)}" for key in EMITS]
    lines += ["", f"■ {name_for(names, 'heading.not-emitted')}"]
    for key, places in NOT_EMITTED:
        where = " / ".join(name_for(names, place) for place in places)
        lines.append(f" · {name_for(names, key)} → {where}")

    lines += ["", f"■ {name_for(names, 'heading.rests-on')}"]
    items = [name_for(scope_names, f"item.usage.{item}")
             for item in declaration_only(report)]
    said = ", ".join(items) if items else name_for(names, "rests-on.none")
    lines.append(f" · {name_for(names, 'rests-on.declaration-only')}: {said}")
    lines.append(f" · {name_for(names, 'rests-on.obligation-data')}: "
                 f"{obligation_data(assessment)}")

    lines += [""] + source_lines(name_for(names, "label.source"), sources)
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--block", required=True, choices=BLOCKS)
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", type=Path,
                    help=f"the run's reference/license-ranking.json "
                         f"(for {CLAUSES_BLOCK_ID})")
    ap.add_argument("--report", type=Path,
                    help=f"the declaration-against-build report "
                         f"(for {BLOCK_ID})")
    ap.add_argument("--names", required=True, type=Path,
                    help="the assessment skill's references/screen-names.md")
    ap.add_argument("--scope-names", type=Path,
                    help=f"the scope skill's references/screen-names.md "
                         f"(for {BLOCK_ID})")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)
    if args.block == CLAUSES_BLOCK_ID and not args.ranking:
        ap.error(f"{CLAUSES_BLOCK_ID} needs --ranking")
    if args.block == BLOCK_ID and not (args.report and args.scope_names):
        ap.error(f"{BLOCK_ID} needs --report and --scope-names")

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        names = read_names(args.names)
        if args.block == CLAUSES_BLOCK_ID:
            ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        else:
            report = json.loads(args.report.read_text(encoding="utf-8"))
            scope_names = read_names(args.scope_names)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")

    try:
        if args.block == CLAUSES_BLOCK_ID:
            block = render_clauses(assessment, ranking, names,
                                   args.ranking.resolve())
        else:
            block = render(assessment, report, names, scope_names,
                           [args.assessment.resolve(), args.report.resolve()])
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_assessment_limits: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
