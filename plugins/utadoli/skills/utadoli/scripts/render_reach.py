#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that says how far each concluded license reaches, and on
whose word.

The run computes this for the ranking: `license_tier`'s reach, one of eight
values, decided from two independent sources (the pinned obligation database
and the scanner's license category). **Without this block it reaches no
screen.** Ordering the conclusion gate also uses it, and there the reader sees
the order the reach produced, never the reach itself.

That would leave the same asymmetry render_compatibility.py removes. Stage 8's gate
prints the obligation data's English verbatim inside a block and leaves the
explanation to the orchestrator, outside it, because translating the licenses' own
words would put a reading of the license into the shipped tool. So
**how far a license goes is said on screen by the orchestrator alone**, and the
check that reads the prose outside the block looks only for denials of an
obligation that fired -- a sentence that *adds* a limit the data never stated
("MPL-2.0's copyleft is per file") passes it untouched. Nothing on the screen
contradicts it, because nothing on the screen says anything.

**The empty answer is the point.** Few of the pinned licenses carry wording
that narrows the reach ("Of the Library" -- the LGPL family); most carry none,
MPL-2.0 among them. A block that prints the narrowing wording
when there is one and goes quiet when there is not would read, in the quiet
case, as "nothing to say
here". So an empty list prints as a value: the data narrows nothing. The block
is rendered, not written, and only names and the run's values may enter it.

**Only values and names go in.** The reach value and its name, what each source
said, any disagreement between them, and the narrowing wording verbatim. No
causation and no reassurance: the explanation is the orchestrator's,
outside the block.

The words inside the block are **read at run time** from the assessment
skill's `references/screen-names.md`, not copied into this file.

CLI:
  render_reach.py --assessment <assessment-result.json> \
      --ranking <license-ranking.json> \
      --names <assessment skill>/references/screen-names.md [--out <path>]

Exit 0 = block written; 1 = an input is unreadable, or the ranking carries no
reach material (fail closed -- printing "no narrowing
wording" from a ranking that never looked would state a fact nobody
established); 2 = usage error. Stdlib only, read-only apart from --out.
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
# The set of licenses this gate speaks about is one question with one answer.
# Stage 8's limits block already answers it -- read from `units[].concluded`,
# for the reason its docstring gives -- so this imports that answer rather than
# writing a second one that can drift from it.
from render_assessment_limits import licenses_in_play  # noqa: E402

BLOCK_ID = "assessment/reach"

# A row of the name table: | `key` | name | origin |.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# Every reach value the run can produce, in the order license_tier ranks them.
# Kept here as keys only: the display name for each lives in the name table, and a
# value the table has no row for fails the render rather than reaching a screen
# unnamed.
REACH_VALUES = ("network", "not-open-source", "unidentified", "work",
                "library", "file", "notice", "none")

KEYS = (
    "title.reach",
    "label.concluded", "label.reach", "label.said-by-db",
    "label.said-by-scanner", "label.scope-words", "label.disagreement",
    "label.source",
    "state.no-scope-word", "state.scanner-absent", "state.db-absent",
) + tuple(f"reach.{value}" for value in REACH_VALUES)


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_reach: {message} -- fail closed\n")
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


def license_lines(lic, entry, names):
    """One license: its reach, what each source said, and the narrowing wording.

    Every line is printed for every license. A source that said nothing says so
    on its own line, because "this run did not take the scanner's categories"
    and "the scanner had no category for this license" are different facts and
    an omitted line reads as neither.
    """
    if entry is None:
        raise RenderError(
            f"the units you provide conclude {lic!r} and the run's license ranking "
            f"has no row for it -- the gate cannot say how far that license "
            f"reaches")
    reach = entry.get("reach")
    if reach is None or "scope_qualifiers" not in entry:
        # A ranking built by an earlier version of this set has neither, and printing
        # "the data narrows nothing" from it would state a fact nobody looked
        # for. Same stop the limits block makes for its clause material.
        raise RenderError(
            f"the run's license ranking carries no reach material for {lic!r}; "
            f"it was built by an earlier version and has to be rebuilt, or "
            f"the screen would say the data narrows nothing without anyone "
            f"having looked")
    if reach not in REACH_VALUES:
        raise RenderError(
            f"the ranking gives {lic!r} the reach {reach!r}, which is not one "
            f"of the values this block can name")

    sources = (entry.get("sources") or {}).get(lic) or {}
    said_by_db = sources.get("obligation_db") or name_for(names, "state.db-absent")
    scanner = sources.get("scancode_category") or name_for(names,
                                                           "state.scanner-absent")
    lines = [f"{lic}",
             f"   {name_for(names, 'label.reach')}: {reach}"
             f" ({name_for(names, f'reach.{reach}')})",
             f"   {name_for(names, 'label.said-by-db')}: {said_by_db}",
             f"   {name_for(names, 'label.said-by-scanner')}: {scanner}"]

    qualifiers = entry.get("scope_qualifiers")
    lines.append(f"   {name_for(names, 'label.scope-words')}:")
    if qualifiers is None:
        lines.append(f"     {name_for(names, 'state.db-absent')}")
    elif not qualifiers:
        lines.append(f"     {name_for(names, 'state.no-scope-word')}")
    else:
        # Verbatim and never folded: it is the licenses' own wording, and a
        # phrase broken across lines is no longer the phrase.
        lines += [f'     "{qualifier}"' for qualifier in qualifiers]

    for note in entry.get("disagreements") or []:
        lines.append(f"   {name_for(names, 'label.disagreement')}: {note}")
    return lines


def render(assessment, ranking, names, ranking_path):
    """The block, as a string ending in a newline."""
    licenses = licenses_in_play(assessment)
    if not licenses:
        raise RenderError("the assessment result concludes no license")

    judged = ranking.get("licenses") or {}
    lines = [name_for(names, "title.reach"),
             screen_block.opening_rule(BLOCK_ID)]
    for lic in licenses:
        lines += license_lines(lic, judged.get(lic), names)

    label = name_for(names, "label.source")
    lines += ["",
              f"{label}: {ranking_path}",
              " " * (width(label) + 2) + content_hash(ranking_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--ranking", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path,
                    help="the assessment skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        ranking = json.loads(args.ranking.read_text(encoding="utf-8"))
        names = read_names(args.names)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")

    try:
        block = render(assessment, ranking, names, args.ranking.resolve())
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_reach: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
