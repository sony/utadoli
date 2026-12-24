#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the obligation list for one distribution unit as the block the gate pastes.

Stage 8's manual-approval gate has to show what the licenses demand. An LLM
composing those sentences itself can get the obligation wrong in three ways that
all mislead the reader: say an
obligation that fired is not required, narrow its condition, or state a way of
satisfying it that does not satisfy it. None of the three is caught by reading
the sentence -- they are caught by comparing it with the data. So the sentences
are not composed here at all: this script builds them from
``assessment-result.json`` and the orchestrator pastes the block unchanged.
Prose around the block is the orchestrator's own; the block is not.

**Every display word in the block is read at run time** from the assessment
skill's ``references/screen-sentences.md``; this file keeps no copy of any of
it. That makes the property directly checkable -- replace the table and nothing
of the original may survive in the block -- which is how a renderer's "it holds
no text of its own" is checked.

**Values that come from the obligation data are printed as they are.** The
licenses' own use cases, conditions and attributes are English, there are
dozens of them (IF conditions, and spellings under EXCEPT IF) and the set grows
whenever OSADL revises the data. Translating them would put a reading of the
license into the shipped tool, which the tool does not do; the ``obligation_ref``
line is already printed verbatim for the same reason. Only the labels around
them are this tool's own words, and those come from the table.

**The empty answer is printed too**. An obligation with no condition
and one whose condition the block simply did not mention look the same on a
screen that goes quiet, and many of the pinned licenses carry no condition at
all. So "the obligation data states no condition" is a value the block prints,
never "unconditional", which would read a meaning out of an absence.

**A condition the declaration said no to is printed too**. The
assessment stage records those in ``selection.conditions_not_fired`` with how
many obligations sat under them and which actions they carried, and the block
gives them a group of their own. Without it the no would be the one outcome that
leaves no trace: a true condition shows its name on the item, an unevaluable one
raises a notice, and only the no would go quiet -- so a short list would read as
a property of the license rather than as the result of one declared value.

**An obligation in front of a person says why it is there**. Two
different situations arrive at the same manual-review line: the mapping table
lists the atom and routes it to a person, or the table has no row for it and the
fallback put it there with no action assigned by anyone. The run records which
(``mapping_status``), and the same holds for the attributes hanging under an
obligation (``attributes_no_row``) -- an attribute with no row changes no action,
so the obligation reads lighter than it is. Both are read from the
artifact rather than looked up here, and an artifact that carries neither fails
the render: a blank where the state should be is exactly the reading this says
out loud.

Deterministic: same input, same bytes. The check that compares what reached the
screen against this output depends on it.

CLI:
  render_obligations.py --assessment <assessment-result.json> --unit <name>
      --names <assessment skill>/references/screen-sentences.md [--out <path>]

Exit 0 = block written; 1 = the unit is not in the file, or an action has no
screen sentence (fail closed -- an unnamed obligation must not reach a person);
2 = usage error. Stdlib only, read-only apart from --out.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402

# This block's id, printed inside its opening rule so that a hook reading a turn
# can tell this block from the ones the other stages' renderers produce, and
# re-render the right one to compare against. The rules themselves --
# their character, their width, where the id sits -- are `screen_block`'s.
BLOCK_ID = "obligations/list"

# A row of the canon table: | `key` | name on screen | origin |. Same shape as
# the other name tables, so the check that holds them all reads this one too.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|$")

# The three tables in the canon file, by the heading each one sits under. Two of
# them are read in order -- the actions decide the order items appear within a
# group, the places decide the order of the groups -- so they are kept apart
# rather than merged into one mapping.
SECTIONS = ("## Actions", "## Group headings", "## Block labels and states")
ACTIONS, PLACES, NAMES = SECTIONS

# The names this file asks for by key. A key missing from the table fails the
# render rather than reaching a screen unnamed, the same way an action does.
REQUIRED = ("title.obligations", "label.concluded", "label.source-licenses",
            "label.condition", "label.condition-not-judged",
            "label.attribute", "label.grounds",
            "label.source", "heading.none", "heading.unconditional",
            "unconditional.license-text", "unconditional.copyright",
            "mark.prohibition", "state.no-condition", "state.no-attribute",
            "label.assignment", "state.assigned-by-table",
            "state.no-table-row", "label.attribute-no-row", "state.none",
            "heading.not-fired", "state.none-not-fired",
            "heading.not-distributed", "label.declared-from",
            "label.actions-under-condition", "label.obligations-if-true")

# The mapping_status values the assessment result may carry, and the state each
# one is said with. A value the run records and this table has no
# entry for fails the render rather than being printed as itself or dropped: the
# whole point of the field is that the reader is told which of the two it is.
ASSIGNMENT_STATES = {
    "mapped": "state.assigned-by-table",
    "no-row": "state.no-table-row",
}


def unit_line(names, unit, concluded):
    """The block's first line: which distribution unit, and what it concluded.

    Built here rather than written, and read back by the same function on the
    checking side, so the one word of its own in it lives in the table with the
    rest.
    """
    return f"{unit} ({name_for(names, 'label.concluded')}: {concluded})"

# Printed whatever fired: the concluded license's text as the package carries it
# and the source's copyright notices go into the deliverables even where no
# obligation asks for them. Without
# it a short list reads as "then almost nothing has to be done". Named rather
# than said in a sentence, because a block holds values and names only; the keys are in the order they are shown.
UNCONDITIONAL = ("unconditional.license-text", "unconditional.copyright")


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_obligations: {message} -- fail closed\n")
    return 1


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def read_sentences(path):
    """The canon file as ``{section heading: {key: name}}``.

    Headings are matched by prefix so that a parenthetical after the heading --
    "Group headings (where it is met)" -- does not have to be repeated here.
    """
    tables = {name: {} for name in SECTIONS}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = next((s for s in SECTIONS if line.startswith(s)), None)
            continue
        if current is None:
            continue
        match = ROW.match(line.strip())
        if match:
            tables[current][match.group(1)] = match.group(2).strip()
    return tables


def name_for(names, key):
    if key not in names:
        raise RenderError(f"the canon table has no row for {key!r}")
    return names[key]


def obligations_for(unit, action_name):
    """The resolved obligations that this action came from, in a stable order."""
    rows = [o for o in unit.get("obligations_resolved", [])
            if o.get("action") == action_name]
    return sorted(rows, key=lambda o: (o.get("license", ""),
                                       o.get("obligation_ref", "")))


def atom_name(ref):
    """The obligation atom at the end of an obligation_ref."""
    return ref.rsplit("/", 1)[-1] if ref else ""


def labelled(label, values, lines):
    """``     <label>: <first>`` and the rest aligned under it.

    One value per line. Joined on one line they run past any terminal width --
    GPL-3.0's written offer carries five attributes -- and a wrapped line hides
    where one requirement ends and the next begins, which is exactly the reading
    this list exists to prevent.
    """
    head = f"     {label}: "
    for i, value in enumerate(values):
        lines.append(f"{head if i == 0 else ' ' * width(head)}{value}")


def detail_lines(rows, lines, names):
    """The required-by / condition / how-it-is-met / grounds lines shared by every item.

    The condition and the attribute lines are printed whether or not the data
    has any: an item that omits them reads as an item nobody looked
    at, and the reader has nothing to hold the prose below the block against.
    """
    licenses = sorted({o.get("license", "") for o in rows if o.get("license")})
    labelled(name_for(names, "label.source-licenses"), [", ".join(licenses)], lines)

    # A condition that held and one this run could not judge are different
    # answers, so they get different lines: under one label, the second would
    # read as having held. "No condition" is said only when neither is there.
    held = sorted({o["condition"] for o in rows
                   if o.get("condition") and o.get("status") != "conditional"})
    unjudged = sorted({o["condition"] for o in rows
                       if o.get("condition") and o.get("status") == "conditional"})
    if held or not unjudged:
        labelled(name_for(names, "label.condition"),
                 [" / ".join(held)] if held
                 else [name_for(names, "state.no-condition")], lines)
    if unjudged:
        labelled(name_for(names, "label.condition-not-judged"), unjudged, lines)

    attributes = sorted({a for o in rows for a in (o.get("attributes") or [])})
    labelled(name_for(names, "label.attribute"),
             attributes or [name_for(names, "state.no-attribute")], lines)
    if attributes:
        # Only where there are attributes to have a row for. With none, the line
        # above has already said so, and silence here carries no meaning.
        labelled(name_for(names, "label.attribute-no-row"),
                 no_row_attributes(rows) or [name_for(names, "state.none")],
                 lines)

    labelled(name_for(names, "label.grounds"),
             [row.get("obligation_ref", "") for row in rows], lines)


def no_row_attributes(rows):
    """The attribute segments these obligations recorded as having no row.

    Read from the run's own artifact rather than looked up here: which table has
    which row is what the assessment stage applied, and a second lookup at
    display time would be a second answer to one question. A row that
    has attributes but no ``attributes_no_row`` is an artifact the check never
    ran against, so the render fails rather than printing a reassuring blank.
    """
    out = set()
    for row in rows:
        if not row.get("attributes"):
            continue
        if "attributes_no_row" not in row:
            raise RenderError(
                f"{row.get('obligation_ref')!r} has attributes but no "
                "attributes_no_row: the transform did not write it -- re-run "
                "transform_assessment.py")
        out.update(row["attributes_no_row"])
    return sorted(out)


def assignment_state(row, names):
    """The state saying why this obligation reached a person."""
    status = row.get("mapping_status")
    key = ASSIGNMENT_STATES.get(status)
    if key is None:
        raise RenderError(
            f"{row.get('obligation_ref')!r} has mapping_status {status!r}, and "
            f"this block says one of {sorted(ASSIGNMENT_STATES)}: without it the "
            "screen cannot say whether the table routed this obligation to a "
            "person or had no row for it at all")
    return name_for(names, key)


def render_action(action, unit, lines, tables):
    names = tables[NAMES]
    name = action.get("action")
    sentence = tables[ACTIONS].get(name)
    if sentence is None:
        raise KeyError(name)
    rows = obligations_for(unit, name)

    # manual-review is a receptacle, not an instruction: several unrelated
    # obligations land in it, and "A person decides" alone does not say which. So it
    # gets a line per obligation, naming the atom. **The direction goes on the
    # line itself**: under a heading that says what must be done, a prohibition
    # reads as a duty, which is the opposite of what the license says. The other actions already carry their direction in the
    # vocabulary, so it is not applied again.
    if name == "manual-review":
        for row in rows:
            mark = (f" ({name_for(names, 'mark.prohibition')})"
                    if row.get("kind") == "must-not" else "")
            lines.append(f" · {sentence}: {atom_name(row.get('obligation_ref'))}{mark}")
            # Directly under the item, before "Required by": what the reader needs next is
            # why this one is in front of them at all, and the two ways it can
            # get here look identical on this line.
            labelled(name_for(names, "label.assignment"),
                     [assignment_state(row, names)], lines)
            detail_lines([row], lines, names)
        return

    lines.append(f" · {sentence}")
    detail_lines(rows, lines, names)


def render(unit, tables, source_path):
    """The block for one distribution unit, as a string ending in a newline."""
    names = tables[NAMES]
    for key in REQUIRED:
        name_for(names, key)
    lines = [name_for(names, "title.obligations"),
             screen_block.opening_rule(BLOCK_ID),
             unit_line(names, unit.get("unit"), unit.get("concluded"))]

    # What the answer "no copies are distributed" left off the list, before the
    # list itself: without it a short or empty list reads as what the license
    # asks for. The count is the assessment stage's, never recomputed here.
    selection = unit.get("selection") or {}
    not_distributed = selection.get("use_cases_not_fired")
    if not_distributed is not None:
        left_out = sum(row.get("obligations", 0) for row in not_distributed)
        lines += ["", f"■ {name_for(names, 'heading.not-distributed')}: {left_out}"]

    actions = unit.get("actions", [])
    empty = []
    order = list(tables[ACTIONS])
    for place, heading in tables[PLACES].items():
        here = [a for a in actions if a.get("materialized_in") == place]
        if not here:
            # The empty groups are named together at the end rather than each
            # taking a heading of its own: the reader still learns that the
            # group exists and fired nothing, without four headings for two
            # obligations.
            empty.append(heading)
            continue
        lines.append("")
        lines.append(f"■ {heading}")
        for action in sorted(here, key=lambda a: order.index(a.get("action"))
                             if a.get("action") in order else len(order)):
            render_action(action, unit, lines, tables)

    if empty:
        lines += ["", f"■ {name_for(names, 'heading.none')}: {' / '.join(empty)}"]

    # The conditions the declaration answered no to. It belongs with
    # what did not fire rather than with what always applies, so it goes before the
    # unconditional group. Read from the artifact, never recomputed here: which
    # conditions came out false is what the assessment stage evaluated, and a
    # second evaluation at display time would be a second answer to one question
    # (the same rule as attributes_no_row).
    not_fired = selection.get("conditions_not_fired") or []
    heading = name_for(names, "heading.not-fired")
    if not_fired:
        lines += ["", f"■ {heading}"]
        for row in not_fired:
            lines.append(f" · {row.get('condition', '')}")
            labelled(name_for(names, "label.source-licenses"),
                     [row.get("license", "")], lines)
            labelled(name_for(names, "label.declared-from"),
                     [row.get("declared_from", "")], lines)
            labelled(name_for(names, "label.actions-under-condition"),
                     [" / ".join(row.get("actions") or [])], lines)
            labelled(name_for(names, "label.obligations-if-true"),
                     [str(row.get("obligations", ""))], lines)
    elif not_distributed is None:
        # The empty answer is a value here too: a run that skipped nothing and a screen that never mentions it
        # look the same when the block goes quiet. Not said where no copies are
        # distributed: that answer did leave obligations out, as said above.
        lines += ["", f"■ {heading}: {name_for(names, 'state.none-not-fired')}"]

    lines += ["", f"■ {name_for(names, 'heading.unconditional')}"]
    lines += [f" · {name_for(names, key)}" for key in UNCONDITIONAL]

    # Where the block came from, so the reader can open it. A block carries its
    # origin, never a claim about itself.
    label = name_for(names, "label.source")
    lines += ["",
              f"{label}: {source_path}",
              " " * (width(label) + 2) + content_hash(source_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--unit", required=True,
                    help="the distribution unit to render (one screen per unit)")
    ap.add_argument("--names", required=True, type=Path,
                    help="the assessment skill's references/screen-sentences.md")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    try:
        data = json.loads(args.assessment.read_text(encoding="utf-8"))
        tables = read_sentences(args.names)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")

    units = [u for u in data.get("units", []) if u.get("unit") == args.unit]
    if not units:
        known = ", ".join(u.get("unit", "?") for u in data.get("units", []))
        return fail(f"no unit named {args.unit!r} in {args.assessment} "
                    f"(the file has: {known})")

    try:
        block = render(units[0], tables, args.assessment.resolve())
    except KeyError as error:
        return fail(f"action {error.args[0]!r} has no screen sentence in "
                    f"references/screen-sentences.md, so the list is not "
                    f"rendered (an obligation must not reach a person unnamed)")
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_obligations: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
