#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the attribute->action rows against the obligation DB a run fetched.

Companion to ``check_atom_actions.py`` for the other half of an OSLOC
obligation. An atom may carry an ``ATTRIBUTE`` subtree; most attributes describe
the manner of performance, a few name an act of their own and carry an action.
The authoritative table is the assessment skill's
``references/attribute-actions.md``, one row per exact attribute term; the
assessment transform reads it through ``obligation_rules.py`` in the same skill,
and so does this check, so there is one copy and nothing to compare it with:

  1. The table is well formed: every row names a term, gives a known action or
     ``manner``, holds no double quotation mark, and no term is listed twice.
  2. Every attribute in the pinned obligation DB has a row.

Check 2 matters more here than on the atom side, and in the opposite direction.
An unknown *atom* falls to manual-review, which reaches a person. An unknown
*attribute* changes no action at all, so the obligation reads lighter than it is
and nobody is asked. In the pinned DB, the one source-provision duty in MPL-2.0's
binary-delivery entry is an attribute, so reading atoms alone gives its unit no
provide-source action at the distribution gate. That is also why the rows are
exact terms and never patterns.

It also reports, without failing, rows the pinned DB no longer has -- a row can
legitimately outlive a pin, but a *revised* spelling shows up only here -- and,
with --readable-out, writes the fetched attributes with their rows as a Markdown
table into the run's work area.

Exit 0 when everything agrees; every problem is listed and exit 1 otherwise
(same convention as check_atom_actions.py).

  check_attribute_actions.py \\
      --table ../utadoli-assessment/references/attribute-actions.md \\
      --obligation-db .work/obligations/osloc/<ver> \\
      --out .work/stage-meta/_runup/obligation-mapping-attributes.json \\
      --readable-out .work/stage-meta/_runup/obligation-mapping-attributes.md

With --in-play the uncovered attributes are narrowed to the ones a given
assessment-result.json actually recorded. **The assessment gate does not need
this**: the run records the segments with no row on the obligation
itself (`attributes_no_row`) and the block names them. This mode answers the
same question from the table's side. The segment rule here is the one
``transform_assessment.attributes_without_row`` uses, and the two have to stay
the same.

Standard library only (runs with the container python3).
"""
import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
# The table module lives beside the transform that applies the same rows.
sys.path.insert(0, str(_HERE.parents[1] / "utadoli-assessment" / "scripts"))
from obligation_mapping import db_timestamp, write_report  # noqa: E402
import obligation_rules  # noqa: E402


def name_of(key):
    return key.split(" | ")[0].strip()


def db_attributes(db_dir):
    """attribute -> set(license) over the whole DB."""
    found = {}

    def walk(node, lic):
        if not isinstance(node, dict):
            return
        for raw, sub in node.items():
            if name_of(raw) == "ATTRIBUTE":
                for value in (sub or {}):
                    found.setdefault(name_of(value), set()).add(lic)
                    walk(sub[value], lic)
                continue
            walk(sub, lic)

    db_dir = Path(db_dir)
    if not db_dir.is_dir():
        sys.exit(f"check_attribute_actions: obligation DB dir not found: {db_dir} "
                 "-- fail closed")
    loaded = 0
    for path in sorted(db_dir.glob("*.json")):
        if path.name == "pin.json":
            continue
        walk(json.loads(path.read_text(encoding="utf-8")), path.stem)
        loaded += 1
    if not loaded:
        sys.exit(
            f"check_attribute_actions: no obligation JSON in {db_dir} -- an empty "
            "DB would make 'fully covered' vacuously true (fail closed)"
        )
    return found


def attributes_in_play(assessment_path):
    """The attributes an assessment result recorded, leaf by leaf.

    attributes[] entries are "A / B" paths, and a path segment may itself be an
    IF condition rather than an attribute, so every segment except an "IF ..."
    one counts.
    """
    result = json.loads(Path(assessment_path).read_text(encoding="utf-8"))
    found = set()
    for unit in result.get("units") or []:
        for obligation in unit.get("obligations_resolved") or []:
            for path in obligation.get("attributes") or []:
                for segment in path.split(" / "):
                    if not segment.startswith("IF "):
                        found.add(segment)
    return found


def _cell(text):
    return text.replace("|", "\\|")


def write_readable(path, table_path, db_dir, attributes, table):
    """The fetched attributes, one row each, with the row that lists them."""
    uncovered = [a for a in sorted(attributes) if a not in table]
    lines = [
        "# Obligation attributes and the rows that list them",
        "",
        f"- obligation DB: `{db_dir}` (OSLOC {db_timestamp(db_dir)})",
        f"- table: `{table_path}`",
        f"- attributes: {len(attributes)}; listed: "
        f"{len(attributes) - len(uncovered)}; with no row (change no action): "
        f"{len(uncovered)}",
        "",
        "This table holds the obligation DB's own terms as fetched. It belongs in "
        "the work area.",
        "",
        "| attribute (as fetched) | row | action | checklists |",
        "|---|---|---|---|",
    ]
    for value in sorted(attributes):
        action = table.get(value)
        lines.append(
            f"| {_cell(value)} | {'listed' if action else '(no row)'} | "
            f"{action or '(none: changes no action)'} | "
            f"{_cell(', '.join(sorted(attributes[value]))) if not action else len(attributes[value])} |")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--table", required=True,
                    help="the assessment skill's references/attribute-actions.md")
    ap.add_argument("--obligation-db", required=True, help="pinned OSLOC JSON dir")
    ap.add_argument("--in-play", metavar="ASSESSMENT_RESULT",
                    help="narrow the uncovered attributes to the ones this "
                         "assessment-result.json actually recorded")
    ap.add_argument("--out", metavar="REPORT",
                    help="write the report stage 1's precondition reads. "
                         "In a run this is .work/stage-meta/_runup/"
                         "obligation-mapping-attributes.json; without it nothing "
                         "is recorded and stage 1 will refuse to start")
    ap.add_argument("--readable-out", metavar="PATH",
                    help="write the fetched attributes and their rows as a "
                         "Markdown table; in a run, .work/stage-meta/_runup/"
                         "obligation-mapping-attributes.md")
    args = ap.parse_args()

    problems = []
    try:
        table = obligation_rules.parse_attributes(args.table)
    except obligation_rules.RuleError as error:
        table = None
        problems.extend(f"attribute-table: {p}" for p in error.problems)

    in_db = db_attributes(args.obligation_db)
    uncovered = []
    if table is not None:
        uncovered = sorted(v for v in in_db if v not in table)
        if args.in_play:
            recorded = attributes_in_play(args.in_play)
            narrowed = [v for v in uncovered if v in recorded]
            print(f"in play: {len(recorded)} attribute(s) recorded by {args.in_play}; "
                  f"{len(narrowed)} of them have no row in the mapping table")
            for value in narrowed:
                print(f"  uncovered-and-in-play (nothing grouped it): {value}")
        for value in uncovered:
            problems.append(f"db-attribute-not-in-table (add a row): {value}")
        for value in sorted(set(table) - set(in_db)):
            print(f"note: table-attribute-not-in-db (retired spelling, or kept for "
                  f"another pin): {value}")
        if args.readable_out:
            written = write_readable(args.readable_out, args.table,
                                     args.obligation_db, in_db, table)
            print(f"readable table: {written}")
    elif args.readable_out:
        print("readable table: not written -- the attribute table did not parse")

    if args.out:
        # Written on both verdicts, for the reason in check_atom_actions.py:
        # stage 1 requires that the check ran against this database and this
        # table, not that it passed.
        write_report(args.out, "attribute-actions",
                     "not-consistent" if problems else "consistent",
                     args.obligation_db,
                     {"table_attributes": len(table) if table is not None else None,
                      "db_attributes": len(in_db),
                      "problems": len(problems), "uncovered": len(uncovered)},
                     problems)
    if problems:
        for problem in problems:
            print(problem)
        print(f"NOT consistent: {len(problems)} problem(s)")
        return 1
    print(f"consistent: the table's {len(table)} rows are well formed and list "
          f"every one of the pinned DB's {len(in_db)} attributes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
