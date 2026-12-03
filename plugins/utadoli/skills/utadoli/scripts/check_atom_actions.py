#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the atom->action rules against the obligation DB a run fetched.

The authoritative rules are the assessment skill's ``references/atom-actions.md``
-- data the run reads, so it travels with the plugin. The assessment transform
reads them from there through ``obligation_rules.py`` in the same skill, and so
does this check: there is one copy of the rules, and nothing to compare it with.
What this check holds the rules against is the obligation DB:

  1. The rule table is well formed: every row has a one-word verb, words for
     its object and qualifier, a known action, and no double quotation mark (a
     rule names OSLOC's words, never quoted text); no rule is always taken first
     by an earlier one.
  2. Every atom in the pinned obligation DB is covered by some rule. An atom no
     rule covers falls to manual-review in the transform, with no action
     assigned by anyone; here it is a problem, and the trigger to read the
     checklist it came from.

It also prints, without failing, the rules that matched no atom of this DB. A
rule can legitimately outlive a pin, so that is a note rather than an error --
but an atom revised upstream shows up there, and a revision can change the
action (a credit line moving into advertising does).

**What a person reads is the readable table** (--readable-out): every atom the
DB holds, as fetched, with its kind, what the rules read it as, the rule that
matched and the action. It holds OSLOC's text, so it is written into the run's
work area and never into the plugin.

Exit 0 when the table is well formed and covers the DB; every problem is listed
and exit 1 otherwise.

  check_atom_actions.py \\
      --table ../utadoli-assessment/references/atom-actions.md \\
      --obligation-db .work/obligations/osloc/<ver> \\
      --out .work/stage-meta/_runup/obligation-mapping-atoms.json \\
      --readable-out .work/stage-meta/_runup/obligation-mapping-atoms.md

With --in-play the uncovered atoms are narrowed to the ones a given
assessment-result.json actually fired. **The assessment gate does not need
this**: the run records per obligation whether a rule covered it
(`mapping_status`) and the obligation block says it, so the screen's answer comes
out of the artifact. This mode answers the same question from the rule table's
side, for the atoms one run actually fired.

Standard library only (runs with the container python3).
"""
import argparse
import json
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
# The rules module lives beside the transform that applies the same rules.
sys.path.insert(0, str(_HERE.parents[1] / "utadoli-assessment" / "scripts"))
from obligation_mapping import db_timestamp, write_report  # noqa: E402
import obligation_rules  # noqa: E402

KINDS = {"YOU MUST": "must", "YOU MUST NOT": "must-not"}


def name_of(key):
    return key.split(" | ")[0].strip()


def db_atoms(db_dir):
    """atom -> {"kinds": set, "licenses": set} over the whole DB."""
    atoms = {}

    def walk(node, lic):
        if not isinstance(node, dict):
            return
        for k, v in node.items():
            if k in KINDS:
                for atom_key, sub in (v or {}).items():
                    entry = atoms.setdefault(name_of(atom_key),
                                             {"kinds": set(), "licenses": set()})
                    entry["kinds"].add(KINDS[k])
                    entry["licenses"].add(lic)
                    walk(sub, lic)
            elif isinstance(v, dict):
                walk(v, lic)

    if not Path(db_dir).is_dir():
        sys.exit(f"check_atom_actions: obligation DB dir not found: {db_dir} -- fail closed")
    loaded = 0
    for fp in sorted(Path(db_dir).glob("*.json")):
        if fp.name == "pin.json":
            continue
        walk(json.loads(fp.read_text(encoding="utf-8")), fp.stem)
        loaded += 1
    if not loaded:
        sys.exit(
            f"check_atom_actions: no obligation JSON in {db_dir} -- an empty DB "
            "would make 'fully covered' vacuously true (fail closed)"
        )
    return atoms


def atoms_in_play(assessment_path):
    """The atoms an assessment result fired, out of each obligation_ref.

    An obligation_ref reads `osloc:<license>#<use case>/<KIND>/<atom>`, and the
    kind is the only delimiter that can be relied on: a use-case name never
    contains "YOU MUST", while an atom may well contain a "/" (one of them is a
    URL). So the split is on the first kind marker, and everything after it is
    the atom.
    """
    result = json.loads(Path(assessment_path).read_text(encoding="utf-8"))
    found = set()
    for unit in result.get("units") or []:
        for ob in unit.get("obligations_resolved") or []:
            ref = ob.get("obligation_ref") or ""
            m = re.search(r"/(?:YOU MUST NOT|YOU MUST)/(.+)$", ref)
            if m:
                found.add(m.group(1).strip())
    return found


def _cell(text):
    return text.replace("|", "\\|")


def write_readable(path, table_path, db_dir, atoms, matched):
    """The fetched atoms, one row each, with the rule that took them.

    Written for a person, and only into the run's work area: the atom column is
    the DB's own text, quoted sentences and all.
    """
    uncovered = [a for a in sorted(atoms) if matched[a] is None]
    lines = [
        "# Obligation atoms and the rules that took them",
        "",
        f"- obligation DB: `{db_dir}` (OSLOC {db_timestamp(db_dir)})",
        f"- rules: `{table_path}`",
        f"- atoms: {len(atoms)}; covered by a rule: {len(atoms) - len(uncovered)}; "
        f"covered by none (manual-review, no-row): {len(uncovered)}",
        "",
        "This table holds the obligation DB's own text. It belongs in the work "
        "area and nowhere else.",
        "",
    ]
    if uncovered:
        lines += ["## Atoms no rule covers", "",
                  "| atom (as fetched) | kind | read as | checklists |",
                  "|---|---|---|---|"]
        for atom in uncovered:
            entry = atoms[atom]
            lines.append(
                f"| {_cell(atom)} | {', '.join(sorted(entry['kinds']))} | "
                f"{_cell(obligation_rules.normalize(atom))} | "
                f"{_cell(', '.join(sorted(entry['licenses'])))} |")
        lines.append("")
    lines += ["## Every atom", "",
              "| atom (as fetched) | kind | read as | rule (line: verb \\| object \\| qualifier) | action | checklists |",
              "|---|---|---|---|---|---|"]
    for atom in sorted(atoms):
        entry = atoms[atom]
        rule = matched[atom]
        rule_text = f"{rule.line}: {rule.label()}" if rule else "(no rule)"
        action = rule.action if rule else f"{obligation_rules.FALLBACK_ACTION} (no-row)"
        lines.append(
            f"| {_cell(atom)} | {', '.join(sorted(entry['kinds']))} | "
            f"{_cell(obligation_rules.normalize(atom))} | {_cell(rule_text)} | "
            f"{action} | {len(entry['licenses'])} |")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--table", required=True,
                    help="the assessment skill's references/atom-actions.md")
    ap.add_argument("--obligation-db", required=True, help="pinned OSLOC JSON dir")
    ap.add_argument("--in-play", metavar="ASSESSMENT_RESULT",
                    help="narrow the uncovered atoms to the ones this "
                         "assessment-result.json actually fired")
    ap.add_argument("--out", metavar="REPORT",
                    help="write the report stage 1's precondition reads. "
                         "In a run this is "
                         ".work/stage-meta/_runup/obligation-mapping-atoms.json; "
                         "without it nothing is recorded and stage 1 will refuse "
                         "to start")
    ap.add_argument("--readable-out", metavar="PATH",
                    help="write the fetched atoms, the rule each one matched and "
                         "its action as a Markdown table. It holds the DB's own "
                         "text, so it goes into the work area: in a run, "
                         ".work/stage-meta/_runup/obligation-mapping-atoms.md")
    args = ap.parse_args()

    problems = []
    try:
        rules = obligation_rules.parse_rules(args.table)
    except obligation_rules.RuleError as error:
        rules = None
        problems.extend(f"rule-table: {p}" for p in error.problems)

    in_db = db_atoms(args.obligation_db)
    uncovered = []
    if rules is not None:
        matched = {atom: obligation_rules.match(rules, atom) for atom in in_db}
        uncovered = sorted(a for a, rule in matched.items() if rule is None)
        if args.in_play:
            fired = atoms_in_play(args.in_play)
            narrowed = [a for a in uncovered if a in fired]
            print(f"in play: {len(fired)} atom(s) fired by {args.in_play}; "
                  f"{len(narrowed)} of them are covered by no rule")
            for atom in narrowed:
                print(f"  uncovered-and-in-play (no action was assigned): {atom}")
        for atom in uncovered:
            problems.append(f"db-atom-not-covered (add a rule, or let it fall to "
                            f"manual-review): {atom}")
        # Not a problem: a rule may outlive a pin. Printed because an atom
        # revised upstream shows up here, and a revision can change the action.
        used = {id(rule) for rule in matched.values() if rule is not None}
        for rule in rules:
            if id(rule) not in used:
                print(f"note: rule-matched-no-atom (kept for another pin, or its "
                      f"atom was revised): line {rule.line}: {rule.label()}")
        if args.readable_out:
            written = write_readable(args.readable_out, args.table,
                                     args.obligation_db, in_db, matched)
            print(f"readable table: {written}")
    elif args.readable_out:
        print("readable table: not written -- the rule table did not parse")

    if args.out:
        # Written on both verdicts. What stage 1 requires is that the check ran
        # against this database and these rules, not that it passed -- an
        # uncovered atom falls to manual-review, and the rules must not be
        # edited mid-run (obligation_mapping.py).
        write_report(args.out, "atom-actions",
                     "not-consistent" if problems else "consistent",
                     args.obligation_db,
                     {"rules": len(rules) if rules is not None else None,
                      "db_atoms": len(in_db),
                      "problems": len(problems), "uncovered": len(uncovered)},
                     problems)
    if problems:
        for p in problems:
            print(p)
        print(f"NOT consistent: {len(problems)} problem(s)")
        return 1
    print(f"consistent: {len(rules)} rules are well formed and cover every one of "
          f"the pinned DB's {len(in_db)} atoms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
