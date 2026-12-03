#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the obligation data's entry for each license of one distribution unit,
with this run's marks on it, as the block the orchestrator pastes when a person
asks what a condition would require.

The obligation list (``render_obligations.py``) answers "what does this run
require". A person at the gate often asks the next question -- "and if I modify
it?", "and if I provide the source?", "and over a network?". Answered from the
orchestrator's own reading, the entry can be read wrong -- for example, that
modifying zlib selects another part of the checklist for providing
``libz.so.1``, while the Zlib entry attaches ``IF Software modification`` only
under ``Source code delivery`` -- and the record of what the person confirmed
then carries the same mistake. Shown the entry, such a misreading is visible at
once. So the entry is not retold here either: **the
tree is printed as the data has it**, and the explanation goes below the block,
where the reader can hold it against the tree directly above: a script builds
the block, and the orchestrator only pastes it, so being pressed changes
nothing that is pasted.

**What the marks say, and nothing more.** A use case carries whether the
declared distribution form selected it in this run (read from the run's license
ranking, the one place that reads the data's use-case keys). A condition under a
selected use case carries what the run recorded for it: it held (an obligation
under it fired), it did not hold (the declaration said no, and the run recorded
which declared value said so), it was not judged (no declared value answers
it, and the run recorded its obligations as conditional), or this run has no
record of it. The last is a value too, not silence: a condition that holds only
attributes is not evaluated at all, and one below a condition that did not hold
is never reached, so "no record" is what the run actually has. Conditions under a use case the run did not select carry no mark: the
use case's own mark already says that nothing below it was evaluated. Exemptions
(``EXCEPT IF``), choices (``EITHER`` / ``OR``) and everything under an
obligation (``ATTRIBUTE``, a condition on an attribute) are printed unmarked;
their outcome is the obligation list's to show.

**Only the use cases are printed** (the ``USE CASE`` field). The two fields
that carry the license's own sentences, ``COPYLEFT CLAUSE`` and ``PATENT
HINTS``, are the limits block's (``render_assessment_limits.py``), and the
compatibility lists are the compatibility block's. A second copy of either
would be a second place to drift.

**Only values and names go in.** The data's keys verbatim and unfolded (they
are the licenses' own vocabulary; translating them would put a reading of the
license into the shipped tool), the declared values the marks come from, and
names read at run time from the assessment skill's ``references/screen-names.md``.
No causation and no reassurance.

**What goes in anyway closes the block.** The tree says what the data requires;
it does not say what the deliverables carry. A person who reads "Forward
License text" under a use case this run did not select can take it that a
binary goes out without the license text, while the obligation list on the
screen before said the text goes in even where no obligation asks for it. So
the block ends with that same group, its
heading and its two items, read from the obligation list's own table
(``--sentences``) and keyed by the list's own tuple: one wording on both
screens, and no copy here.

CLI:
  render_obligation_entry.py --assessment <assessment-result.json> \
      --ranking <run>/reference/license-ranking.json \
      --root <workspace root> --unit <name> \
      --names <assessment skill>/references/screen-names.md \
      [--sentences <assessment skill>/references/screen-sentences.md] [--out <path>]

``--root`` is where the assessment result's ``obligation_db.path`` is read
from (it is written relative to the workspace root). ``--sentences`` defaults to
the table beside ``--names``: both are the assessment skill's references.

Exit 0 = block written; 1 = an input is unreadable, the unit is not in the
assessment, a license has no row in the ranking, or either table has no row
for something the block needs (fail closed -- an entry that cannot be shown
whole must not be shown in part); 2 = usage error. Stdlib only, read-only apart
from --out.
"""
import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
import render_obligations  # noqa: E402  (the obligation list: its table and group)
from render_reach import read_names  # noqa: E402  (one reader of the table)

BLOCK_ID = "obligations/entry"

INDENT = "  "

KEYS = (
    "title.entry", "label.unit", "label.declared", "label.source",
    "mark.use-case-selected", "mark.use-case-not-selected",
    "mark.condition-holds", "mark.condition-does-not-hold",
    "mark.condition-not-judged", "mark.condition-no-record", "state.db-absent",
)

# What goes into the deliverables even where no obligation asks for it: the
# obligation list's heading and items, in the list's own order.
HANDED = ("heading.unconditional",) + render_obligations.UNCONDITIONAL

# The keys of a use case's body whose children are again bodies. Everything
# else under a body is printed unmarked, as written.
OBLIGATION_KEYS = ("YOU MUST", "YOU MUST NOT")


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_obligation_entry: {message} -- fail closed\n")
    return 1


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def name_for(names, key):
    if key not in names:
        raise RenderError(f"the name table has no row for {key!r}")
    return names[key]


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def name_of(key):
    """The handle of an OSLOC key: the part before ' | ', the same reading the
    assessment stage makes (``transform_assessment.name_of``)."""
    return key.split(" | ")[0].strip()


def value_text(value):
    """A declared value as the declaration file spells it."""
    return value if isinstance(value, str) else json.dumps(value)


class Marks:
    """What this run recorded about one license, for the marks on its tree."""

    def __init__(self, unit, lic, selected):
        self.lic = lic
        self.selected = {name_of(key) for key in selected}
        resolved = [ob for ob in unit.get("obligations_resolved") or []
                    if ob.get("license") == lic]
        not_fired = [nf for nf in
                     (unit.get("selection") or {}).get("conditions_not_fired") or []
                     if nf.get("license") == lic]
        # Every row counts as reaching its conditions, conditional ones too: a
        # condition below one that was not judged is still evaluated. Which
        # condition was not judged is read from its own record, because a row's
        # condition joins every condition above it and cannot say which one it was.
        self.fired = {(ob.get("use_case"), ob.get("condition"))
                      for ob in resolved if ob.get("condition")}
        self.unjudged = {(nj.get("use_case"), nj.get("condition"))
                         for nj in (unit.get("selection") or {}).get(
                             "conditions_not_judged") or []
                         if nj.get("license") == lic}
        self.not_fired = {(nf.get("use_case"), nf.get("condition")): nf
                          for nf in not_fired}

    def condition(self, use_case, condition, names):
        """The mark for one condition, as a name with its value if it has one."""
        nested = condition + " / "
        if (use_case, condition) in self.unjudged:
            return name_for(names, "mark.condition-not-judged")
        if any(uc == use_case and (cond == condition or cond.startswith(nested))
               for uc, cond in self.fired):
            return name_for(names, "mark.condition-holds")
        if any(uc == use_case and cond.startswith(nested)
               for uc, cond in (*self.not_fired, *self.unjudged)):
            # A nested condition was evaluated, which the assessment only does
            # once the one above it held.
            return name_for(names, "mark.condition-holds")
        entry = self.not_fired.get((use_case, condition))
        if entry is not None:
            declared = entry.get("declared_from")
            mark = name_for(names, "mark.condition-does-not-hold")
            return f"{mark} ({declared})" if declared else mark
        return name_for(names, "mark.condition-no-record")


def marked(line, mark):
    return f"{line}   [{mark}]"


def plain_tree(node, depth, out):
    """Everything below a point the marks do not reach, as written."""
    for key, child in node.items():
        if isinstance(child, dict):
            out.append(INDENT * depth + key)
            plain_tree(child, depth + 1, out)
        else:
            out.append(INDENT * depth + f"{key}: {json.dumps(child)}")


def body_tree(node, depth, use_case, condition, marks, names, out):
    """One body of a use case: obligations, conditions, exemptions, choices.

    ``marks`` is None under a use case the run did not select, and then nothing
    below carries a mark."""
    for key, child in node.items():
        line = INDENT * depth + key
        if not isinstance(child, dict):
            out.append(INDENT * depth + f"{key}: {json.dumps(child)}")
            continue
        out.append(line)
        if key in OBLIGATION_KEYS:
            plain_tree(child, depth + 1, out)
        elif key == "IF":
            for cond_key, sub in child.items():
                cond = name_of(cond_key)
                nested = cond if condition is None else f"{condition} / {cond}"
                cond_line = INDENT * (depth + 1) + cond_key
                if marks is not None:
                    cond_line = marked(cond_line,
                                       marks.condition(use_case, nested, names))
                out.append(cond_line)
                if isinstance(sub, dict):
                    body_tree(sub, depth + 2, use_case, nested, marks, names, out)
        elif key in ("EXCEPT IF", "EITHER", "OR"):
            for sub_key, sub in child.items():
                out.append(INDENT * (depth + 1) + sub_key)
                if isinstance(sub, dict):
                    body_tree(sub, depth + 2, use_case, condition, marks, names,
                              out)
        else:
            plain_tree(child, depth + 1, out)


def license_lines(unit, lic, ranking, db_dir, names):
    """One license: its entry's use cases with the marks, then its source."""
    entry = (ranking.get("licenses") or {}).get(lic)
    if entry is None:
        raise RenderError(
            f"the unit you provide concludes {lic!r} and the run's license ranking "
            f"has no row for it -- the block cannot say which use cases this "
            f"run selected")
    form = ((unit.get("selection") or {}).get("from") or {}).get(
        "distribution-form")
    fires = (entry.get("use_cases") or {}).get("fires_when") or {}
    if form not in fires:
        raise RenderError(
            f"the run's license ranking has no selected use cases for {lic!r} "
            f"in the distribution form {form!r}")

    path = db_dir / f"{lic}.json"
    lines = [lic]
    if not path.is_file():
        return lines + [INDENT + name_for(names, "state.db-absent")]
    data = json.loads(path.read_text(encoding="utf-8")).get(lic) or {}
    use_cases = data.get("USE CASE")
    if not isinstance(use_cases, dict) or not use_cases:
        lines.append(INDENT + name_for(names, "state.db-absent"))
    else:
        marks = Marks(unit, lic, fires[form])
        lines.append(INDENT + "USE CASE")
        for uc_key, body in use_cases.items():
            uc = name_of(uc_key)
            chosen = uc in marks.selected
            mark = name_for(names, "mark.use-case-selected" if chosen
                            else "mark.use-case-not-selected")
            lines.append(marked(INDENT * 2 + uc_key, mark))
            if isinstance(body, dict):
                body_tree(body, 3, uc, None, marks if chosen else None, names,
                          lines)
    label = name_for(names, "label.source")
    resolved = path.resolve()
    lines += [f"{INDENT}{label}: {resolved}",
              " " * (width(INDENT + label) + 2) + content_hash(resolved)]
    return lines


def find_unit(assessment, unit_name):
    for unit in assessment.get("units") or []:
        if unit.get("unit") == unit_name:
            return unit
    raise RenderError(f"the unit you provide {unit_name!r} is not in the "
                      f"assessment result")


SENTENCES = "screen-sentences.md"


def sentences_path(names_path, given=None):
    """The obligation list's table: as given, or the one beside the name table."""
    return given if given is not None else names_path.with_name(SENTENCES)


def read_handed(path):
    """The rows of the obligation list's table this block uses, as {key: name}."""
    return render_obligations.read_sentences(path)[render_obligations.NAMES]


def render(assessment, ranking, root, unit_name, names, handed):
    """The block, as a string ending in a newline.

    ``handed`` is the obligation list's table (``read_handed``)."""
    unit = find_unit(assessment, unit_name)
    licenses = unit.get("licenses") or []
    if not licenses:
        raise RenderError(f"the unit you provide {unit_name!r} concludes no license")
    db_rel = (assessment.get("obligation_db") or {}).get("path")
    if not db_rel:
        raise RenderError("the assessment result names no obligation database")
    db_dir = Path(root) / db_rel

    lines = [name_for(names, "title.entry"),
             screen_block.opening_rule(BLOCK_ID),
             f"{name_for(names, 'label.unit')}: {unit_name}",
             f"{name_for(names, 'label.declared')}:"]
    declared = (unit.get("selection") or {}).get("from") or {}
    lines += [f"{INDENT}{key}: {value_text(value)}"
              for key, value in declared.items()]
    for lic in licenses:
        lines.append("")
        lines += license_lines(unit, lic, ranking, db_dir, names)
    heading, *items = (name_for(handed, key) for key in HANDED)
    lines += ["", heading] + [INDENT + item for item in items]
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", required=True, type=Path)
    ap.add_argument("--root", required=True, type=Path,
                    help="the workspace root the assessment's obligation_db.path "
                         "is relative to")
    ap.add_argument("--unit", required=True)
    ap.add_argument("--names", required=True, type=Path,
                    help="the assessment skill's references/screen-names.md")
    ap.add_argument("--sentences", type=Path,
                    help="the assessment skill's references/screen-sentences.md "
                         "(the obligation list's table; default: beside --names)")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        names = read_names(args.names)
        handed = read_handed(sentences_path(args.names, args.sentences))
        block = render(assessment, ranking, args.root, args.unit, names, handed)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_obligation_entry: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
