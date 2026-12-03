#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that says what the compatibility matrix was asked, and what
it answered.

Stage 8's gate shows the obligations as a block the orchestrator pastes
unchanged. Compatibility is the other half of the same external data, and it
gets the same treatment: otherwise the verdict would reach the screen as the
orchestrator's own prose, with nothing to compare it against.

That gap has a specific trap in it, and the assessment skill's SKILL.md names
the trap in words: **`compatibility.verdict: "YES"` also means "nothing was
compared"**. A unit carrying one license has no pair to judge, so the matrix is
never consulted, `pairs` is empty, and no matrix version is recorded. A screen
that reports "compatibility: YES -- no problems" for that unit is saying
something the run never established. Naming the trap in canon is a rule the LLM
reads and may follow; it is not enforced the way a hook is.

So the answer is the one this tool keeps reaching for: **do not leave it to be
said**. The values go on screen as a block, and an empty pair list prints as
"no pair arose, so the matrix was not consulted" -- a fact from the run, not a
reassurance composed at the gate. The block is rendered, not written, and only
names and the run's values may enter it.

**Only values and names go in.** Per unit: the verdict, how many pairs were
judged, and each pair with its direction and value. Per run: the matrix's
version and its note, or the fact that no matrix was consulted. No causation,
no reassurance, no reading of what a verdict implies -- the prose around the
block is the orchestrator's, outside it.

The words inside the block are **read at run time** from the assessment
skill's `references/screen-names.md`, not copied into this file: names and
renderer cannot drift when there is only one of them.

CLI:
  render_compatibility.py --assessment <assessment-result.json> \
      --names <assessment skill>/references/screen-names.md [--out <path>]

Exit 0 = block written; 1 = an input is unreadable, or the name table has no row
for something the block needs (fail closed -- a screen that quietly drops the
"nothing was compared" line is the failure this exists to prevent); 2 = usage
error. Stdlib only, read-only apart from --out.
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

BLOCK_ID = "assessment/compatibility"

# A row of the name table: | `key` | name | origin |. Same shape and the same
# required origin column as the other two tables.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# Every key this renderer may use; the table has one row for each, and no
# row without a use here.
KEYS = (
    "title.compatibility",
    "label.concluded", "label.verdict", "label.pairs", "label.matrix",
    "label.matrix-note", "label.source", "label.recorded",
    "state.no-pair", "state.matrix-absent", "state.verdict-not-judged",
)


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_compatibility: {message} -- fail closed\n")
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


def unit_lines(unit, names):
    """One distribution unit: its verdict, its pair count, and the pairs themselves.

    An empty pair list is **said**, not left as a blank. "The matrix said yes"
    and "there was nothing to ask the matrix" both arrive as `verdict: YES`, and
    a unit that prints the verdict and then goes quiet reads as the first one.

    **The verdict line says it too.** With no pair, the line reads "not judged"
    and carries the recorded value beside it, rather than a bare `YES` that the
    no-pair line two rows below has to take back: the bare `YES` is what a
    reader takes away, so the absence is said as a value on the line itself,
    as the obligation list says its empty answers. The record keeps `YES`,
    which the schema and stage 10 read; only the screen changes.
    """
    compatibility = unit.get("compatibility") or {}
    if "verdict" not in compatibility:
        raise RenderError(
            f"unit {unit.get('unit')!r} carries no compatibility verdict; the "
            f"schema requires one, so this assessment result is not one this "
            f"block can report on")
    pairs = compatibility.get("pairs") or []
    verdict = compatibility["verdict"]
    if not pairs:
        verdict = (f"{name_for(names, 'state.verdict-not-judged')}"
                   f" ({name_for(names, 'label.recorded')}: {verdict})")
    lines = [f"{unit.get('unit')}"
             f" ({name_for(names, 'label.concluded')}: {unit.get('concluded')})",
             f"   {name_for(names, 'label.verdict')}: {verdict}",
             f"   {name_for(names, 'label.pairs')}: {len(pairs)}"]
    if not pairs:
        lines.append(f"     {name_for(names, 'state.no-pair')}")
        return lines
    for pair in pairs:
        lines.append(f"     {pair.get('from')} -> {pair.get('to')} : "
                     f"{pair.get('value')}")
    return lines


def matrix_lines(assessment, names):
    """The matrix this run consulted, or the fact that it consulted none."""
    matrix = assessment.get("compatibility_matrix")
    if not matrix:
        return [f"{name_for(names, 'label.matrix')}: "
                f"{name_for(names, 'state.matrix-absent')}"]
    lines = [f"{name_for(names, 'label.matrix')}: "
             f"{matrix.get('version') or name_for(names, 'state.matrix-absent')}"]
    if matrix.get("note"):
        lines.append(f"   {name_for(names, 'label.matrix-note')}: "
                     f"{matrix['note']}")
    return lines


def render(assessment, names, assessment_path):
    """The block, as a string ending in a newline."""
    units = assessment.get("units") or []
    if not units:
        raise RenderError("the assessment result carries no units you provide")

    lines = [name_for(names, "title.compatibility"),
             screen_block.opening_rule(BLOCK_ID)]
    for unit in units:
        lines += unit_lines(unit, names)
    lines.append("")
    lines += matrix_lines(assessment, names)

    label = name_for(names, "label.source")
    lines += ["",
              f"{label}: {assessment_path}",
              " " * (width(label) + 2) + content_hash(assessment_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--assessment", required=True, type=Path)
    ap.add_argument("--names", required=True, type=Path,
                    help="the assessment skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    try:
        assessment = json.loads(args.assessment.read_text(encoding="utf-8"))
        names = read_names(args.names)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")

    try:
        block = render(assessment, names, args.assessment.resolve())
    except RenderError as error:
        return fail(str(error))

    if args.out:
        args.out.write_text(block, encoding="utf-8")
        print(f"render_compatibility: wrote {args.out}")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
