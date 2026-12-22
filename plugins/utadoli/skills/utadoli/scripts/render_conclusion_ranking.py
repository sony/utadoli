#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that says which decision points come first, and why.

Stage 7's gate faces a list, and the run decides its order:
`order_gate_items.py` reads the conclusion, the pinned obligation data, the
scanner's categories and this run's usage declaration, and returns rows carrying
a rank, the burden complying would take, the marks that fire, and the sentence
saying why each row is where it is. **Without this block none of that reaches
a screen as a value.** The order is visible, so the reader would see what the
ranking produced and never the ranking itself, and everything said about it on
screen would be the orchestrator's own prose with nothing to hold it against.

That is the asymmetry the stage 8 screens remove too:
the run holds the values, the screen speaks about them in composed sentences, and
no check can compare the two because there is nothing on the screen to compare.

**What is one block is one decision, not a fixed number of rows.** `references/
gates.md` already answers this -- a screen carries one decision, and how many
items make up that decision is the orchestrator's judgement, not the reader's. So
this takes the ranks the orchestrator put on one screen (`--ranks`) and returns
one block for them. Rows that came out equal share a rank and are printed as one
group carrying how many they are: numbering them off would put a difference on
screen that the ordering did not find.

**Only values and names go in.** The rank, the concluded expression, the burden's
display name (its handle stays in the record, as the reason code does), and the
run's own English sentences -- why the row
is here, what each firing mark says, what was assumed, what the organisation's
policy decided. No causation and no reassurance: the reading is the
orchestrator's, outside the block.

**The run's sentences stay in the language the run wrote them in.** They are
values (`why_here`, `marks[].says`, an assumption's `quote`), and translating one
here would make it this script's sentence and give the run two versions of the
same value. The words inside the block are only the labels and the
burden names, **read at run time** from the conclusion skill's
`references/screen-names.md` rather than copied into this file.

**A second block, for what the gate approves once** (`--settled`). The cells
the script settled and no condition moved are not walked rank by rank: they are
approved once, on the screen after the last one asked about. That screen is the
only thing standing between the person and an approval that covers most of the
package, so it carries, as values: how many cells were settled, each
distribution unit with the license concluded for it (what stage 8 assessment
takes the obligations from), per way of
settling the run's sentence for it with the count, the expressions and the
path of every file under the expression concluded for it, which
conditions were checked over every decided cell and how many each moved to be
asked one at a time (one not checked says so, rather than reading as a zero),
and the files the ordering sampled for the person to check. The same ordering,
the same name table and the same checker as the ranking block: both are views of
one record.

CLI:
  render_conclusion_ranking.py --ordering <run>/gate-ordering/conclusion.json \
      (--ranks 1[,2,...] | --settled) \
      --names <conclusion skill>/references/screen-names.md [--out <path>]

Exit 0 = block written; 1 = the ordering cannot be read, carries no items, or a
rank asked for is not in it, or a name is missing (fail closed -- an unnamed
value must not reach a person); 2 = usage error. Stdlib only, read-only apart
from --out.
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
# The seven values and their order are license_tier's, and this file holds no
# copy of them: a name table row whose handle is not one of these fails the
# render, and a handle with no row fails it too, so the two doors agree.
from license_tier import BURDEN_ORDER  # noqa: E402

BLOCK_ID = "conclusion/ranking"
BLOCK_SETTLED = "conclusion/settled"

# A row of the name table: | `key` | name | origin |.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# The parts of a premise and of an organisation's overlay, each with the name
# table key that labels it. Written out rather than dumped as JSON: what reaches
# a person is the value beside a name they can read, never this tool's internal
# field names. A field the record does not carry prints no line --
# these are optional parts of one record, unlike the per-group lines above, where
# an absent line would be read as an absent fact.
ASSUMPTION_FIELDS = (
    ("assumes", "label.assumes"),
    ("source", "label.assumption-source"),
    ("quote", "label.assumption-quote"),
    ("not_observed", "label.not-observed"),
)
POLICY_FIELDS = (
    ("license", "label.concluded"),
    ("effect", "label.policy-effect"),
    ("organisation_says", "label.policy-said"),
    ("clause_quote", "label.policy-clause"),
    ("clause_source", "label.policy-clause-source"),
)

KEYS = (
    "title.ranking",
    "label.rank", "label.rank-size", "label.concluded", "label.cells",
    "label.burden", "label.why-here", "label.marks", "label.assumptions",
    "label.policy", "label.source", "label.state",
    "state.no-mark", "state.no-assumption", "state.not-in-unit",
    "state.needs-person", "state.machine-overrode",
    "label.asked-alone",
    "title.settled", "label.settled-cells", "label.decided-cells",
    "label.asked-cells", "label.settled-by", "label.sampled",
    "label.not-asked-cells", "label.not-asked-undecided",
    "label.conditions", "label.moved", "state.not-checked",
    "label.returned-by-sample", "label.sample", "label.sample-rule",
    "label.content-hash", "state.none",
    "label.units-settled", "label.units-alone", "label.unit",
) + tuple(key for _, key in ASSUMPTION_FIELDS) \
  + tuple(key for _, key in POLICY_FIELDS) \
  + tuple(f"burden.{handle}" for handle in BURDEN_ORDER)


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_conclusion_ranking: {message} -- fail closed\n")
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


def parse_ranks(text):
    """The ranks the orchestrator put on one screen, in the order given.

    Given in the order they are to be read, not sorted here: which rows make one
    decision and in which order they are shown is the orchestrator's judgement
    (gates.md, one decision per screen), and re-sorting would quietly overrule it.
    """
    ranks = []
    for piece in text.split(","):
        piece = piece.strip()
        if not piece.isdigit():
            raise RenderError(f"{piece!r} is not a rank")
        rank = int(piece)
        if rank not in ranks:
            ranks.append(rank)
    if not ranks:
        raise RenderError("no rank was given")
    return ranks


def field_lines(record, fields, names, indent):
    """One record's parts, each on its own line behind the name that labels it.

    Values are printed as they stand and never folded: a premise's quote is the
    primary source's own wording, and a phrase broken across lines is no longer
    the phrase.
    """
    lines = []
    for field, key in fields:
        value = record.get(field)
        if value:
            lines.append(f"{indent}{name_for(names, key)}: {value}")
    return lines


def group_lines(rank, items, names):
    """One rank: what it concluded, what complying takes, and why it is here.

    Every line is printed for every group. A group with no firing mark and no
    assumption says so on its own line, because "nothing fired" and "this run did
    not look" are different facts and an omitted line reads as neither.
    """
    first = items[0]
    head = f"{name_for(names, 'label.rank')} {rank}"
    if first.get("rank_size", 1) > 1:
        head += f" ({name_for(names, 'label.rank-size')}: {first['rank_size']})"
    lines = [head]
    for item in items:
        # Concluded and count on one line, so a rank holding several entries
        # reads as a list rather than as the same entry printed twice. What
        # separates two entries at one rank is the cell's state and its reason
        # code, and neither goes on a screen: the orchestrator says
        # why each needs a person, in plain words, outside the block.
        cells = item.get("cell_count")
        entry = f"   {name_for(names, 'label.concluded')}: {item.get('concluded') or ''}"
        if cells is not None:
            entry += f" / {name_for(names, 'label.cells')}: {cells}"
        lines.append(entry)
        # Behind a label, like every other line. Without one a reader cannot
        # tell a state from the reason line above it, and the two are different
        # kinds of fact (a reader without the context misses exactly this).
        state = name_for(names, "label.state")
        for flag, key in (("in_shipping_unit", "state.not-in-unit"),
                          ("needs_person", "state.needs-person"),
                          ("machine_overrode_inheritance", "state.machine-overrode")):
            said = item.get(flag)
            if key == "state.not-in-unit":
                said = not said
            if said:
                lines.append(f"      {state}: {name_for(names, key)}")
        # Why the gate asks about this one cell by cell, in the run's sentence.
        # The handle stays off screen, as the reason code does.
        for reason in item.get("ask_alone") or []:
            lines.append(f"      {name_for(names, 'label.asked-alone')}: "
                         f"{reason.get('says')}")

        handle = item.get("burden")
        if handle not in BURDEN_ORDER:
            raise RenderError(
                f"rank {rank} carries the burden {handle!r}, which is not one of "
                f"the values this block can name")
        # The handle stays off screen too: the name is what the person reads, and
        # the handle is a record key that stays unchanged when a name is changed.
        burden_name = name_for(names, f"burden.{handle}")
        lines.append(f"      {name_for(names, 'label.burden')}: {burden_name}")
        why = item.get("why_here")
        if not why:
            raise RenderError(f"rank {rank} carries no why_here")
        lines.append(f"      {name_for(names, 'label.why-here')}: {why}")

        lines.append(f"      {name_for(names, 'label.marks')}:")
        firing = [mark for mark in item.get("marks") or []
                  if mark.get("state") == "fires"]
        if not firing:
            lines.append(f"        {name_for(names, 'state.no-mark')}")
        for mark in firing:
            lines.append(f"        {mark.get('license')} / {mark.get('mark')}: "
                         f"{mark.get('says')}")

        lines.append(f"      {name_for(names, 'label.assumptions')}:")
        assumptions = item.get("assumptions") or []
        if not assumptions:
            lines.append(f"        {name_for(names, 'state.no-assumption')}")
        for assumption in assumptions:
            lines += field_lines(assumption, ASSUMPTION_FIELDS, names, "        ")

        for note in item.get("policy") or []:
            lines.append(f"      {name_for(names, 'label.policy')}:")
            lines += field_lines(note, POLICY_FIELDS, names, "        ")
    return lines


def render(ordering, ranks, names, ordering_path):
    """The block, as a string ending in a newline."""
    items = ordering.get("items") or []
    if not items:
        raise RenderError("the ordering carries no decision point")

    by_rank = {}
    for item in items:
        by_rank.setdefault(item.get("rank"), []).append(item)

    lines = [name_for(names, "title.ranking"),
             screen_block.opening_rule(BLOCK_ID)]
    for rank in ranks:
        if rank not in by_rank:
            raise RenderError(
                f"the ordering has no rank {rank}; the screen would name a "
                f"decision point this run did not produce")
        lines += group_lines(rank, by_rank[rank], names)

    label = name_for(names, "label.source")
    lines += ["",
              f"{label}: {ordering_path}",
              " " * (width(label) + 2) + content_hash(ordering_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def render_settled(ordering, names, ordering_path):
    """The block for what the gate approves once, as a string ending in a newline.

    Every line is printed whatever its value: a zero moved, an empty sample and
    a condition not checked are each said, because an omitted line reads as
    none of them.
    """
    settled = ordering.get("settled")
    if not isinstance(settled, dict):
        raise RenderError(
            "the ordering carries no settled section; it was built by an earlier "
            "version -- order the gate again")
    lines = [name_for(names, "title.settled"),
             screen_block.opening_rule(BLOCK_SETTLED),
             f"{name_for(names, 'label.decided-cells')}: {settled.get('decided_cells')}",
             f"{name_for(names, 'label.asked-cells')}: {settled.get('asked_one_at_a_time')}",
             f"{name_for(names, 'label.settled-cells')}: {settled.get('cell_count')}"]
    # The cells the gate does not ask about at all. An ordering built by an
    # earlier version has no section, and asked about every file.
    not_asked = ordering.get("not_asked")
    if isinstance(not_asked, dict):
        lines += [f"{name_for(names, 'label.not-asked-cells')}: {not_asked.get('cell_count')}"
                  f" / {name_for(names, 'label.not-asked-undecided')}: "
                  f"{not_asked.get('undecided')}",
                  f"   {not_asked.get('says')}"]
    # What stage 8 takes the obligations from: an approval that listed only
    # files would not show it.
    units = settled.get("units")
    if not isinstance(units, list):
        raise RenderError(
            "the ordering lists no distribution units; it was built by an earlier "
            "version -- order the gate again")
    once = [unit for unit in units if unit.get("asked") == "approved-once"]
    alone = [unit for unit in units if unit.get("asked") != "approved-once"]
    lines += ["", f"{name_for(names, 'label.units-settled')}: {len(once)}"]
    if once:
        lines.append(f"   {settled.get('units_say')}")
    for unit in once:
        lines.append(f"   {name_for(names, 'label.unit')}: {unit.get('unit')}")
        lines.append(f"      {name_for(names, 'label.concluded')}: "
                     f"{unit.get('concluded')}")
    # Named without a license: the value is the person's, given on its own screen.
    lines.append(f"{name_for(names, 'label.units-alone')}: {len(alone)}")
    lines += [f"   {name_for(names, 'label.unit')}: {unit.get('unit')}"
              for unit in alone]
    lines += ["", f"{name_for(names, 'label.settled-by')}:"]
    methods = settled.get("methods") or []
    if not methods:
        lines.append(f"   {name_for(names, 'state.none')}")
    for method in methods:
        if not method.get("says"):
            raise RenderError(
                f"the way of settling {method.get('machine_reason_code')!r} "
                "carries no sentence")
        lines.append(f"   {method['says']}")
        lines.append(f"      {name_for(names, 'label.cells')}: {method.get('cell_count')}"
                     f" / {name_for(names, 'label.sampled')}: {method.get('sampled')}")
        for entry in method.get("concluded") or []:
            lines.append(f"      {name_for(names, 'label.concluded')}: "
                         f"{entry.get('expression')} / {name_for(names, 'label.cells')}: "
                         f"{entry.get('cell_count')}")
            # Every file the approval covers, by its path. A count alone left
            # the reader asking which files they were approving.
            paths = entry.get("paths")
            if not isinstance(paths, list) or len(paths) != entry.get("cell_count"):
                raise RenderError(
                    f"the way of settling {method.get('machine_reason_code')!r} does "
                    f"not list the path of each file it concluded "
                    f"{entry.get('expression')!r} for; it was built by an earlier "
                    "version -- order the gate again")
            lines += [f"         {path}" for path in paths]

    lines += ["", f"{name_for(names, 'label.conditions')}:"]
    for condition in settled.get("conditions") or []:
        moved = (condition.get("moved") if condition.get("checked")
                 else name_for(names, "state.not-checked"))
        lines.append(f"   {condition.get('says')}")
        lines.append(f"      {name_for(names, 'label.moved')}: {moved}")
    for method in settled.get("returned_by_sample") or []:
        lines.append(f"   {name_for(names, 'label.returned-by-sample')}: "
                     f"{method.get('says')}")

    lines += ["", f"{name_for(names, 'label.sample')}:",
              f"   {name_for(names, 'label.sample-rule')}: {settled.get('sample_rule')}"]
    sample = settled.get("sample") or []
    if not sample:
        lines.append(f"   {name_for(names, 'state.none')}")
    hash_label = name_for(names, "label.content-hash")
    for cell in sample:
        lines.append(f"   {cell.get('path')}")
        lines.append(f"      {hash_label}: {cell.get('content_hash')}")

    label = name_for(names, "label.source")
    lines += ["",
              f"{label}: {ordering_path}",
              " " * (width(label) + 2) + content_hash(ordering_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ordering", required=True, type=Path,
                    help="the run's gate-ordering/conclusion.json")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--ranks",
                       help="the ranks this screen carries, comma-separated, in "
                            "the order they are shown")
    which.add_argument("--settled", action="store_true",
                       help="the block for the cells the gate approves once")
    ap.add_argument("--names", required=True, type=Path,
                    help="the conclusion skill's references/screen-names.md")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    try:
        ordering = json.loads(args.ordering.read_text(encoding="utf-8"))
        names = read_names(args.names)
        if args.settled:
            block = render_settled(ordering, names, args.ordering)
        else:
            block = render(ordering, parse_ranks(args.ranks), names, args.ordering)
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
