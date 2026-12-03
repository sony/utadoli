#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the stage 1 declaration as the blocks a gate pastes.

The declaration decides which obligations the whole run selects, so a value the
orchestrator restates in its own words is a value nobody checked. These blocks
are built here and pasted unchanged; this module is the renderer for
the ones whose material is the declaration.

**Nothing in a block is written here.** Two kinds of text may enter one: a value from the run's own artifacts, and a name that stands 1:1
against a set of values. The names live in the scope skill's
``references/screen-names.md`` and are read at run time -- this module holds no
copy of them. That is a property anyone can check: replace every name in that
file and re-render, and nothing of the original may survive in the output.
Sentences -- why the run stopped, how to fix it, what it costs to correct later --
are the orchestrator's to write **outside** the block.

A block also carries **where it came from** rather than a claim about itself: the
absolute path and content hash of each file it was built from. A reader can open
those; a claim like "no paraphrasing here" is not something a reader can check.

Blocks rendered here:

  ``scope/unverified``   the values this run cannot compare against anything,
                         shown before the signature (stage 10 verification).
                         Numbered, because the gate asks about the five as one
                         question and a reader points at them by number.

  ``scope/coverage``     the six declared values and how far this run was able
                         to check each one, shown on stage 8's screen of the
                         declared premise.

  ``scope/confirmed``    what was just written to the declaration: the item's
                         lines, the file's path and content hash, and the
                         range. With ``--answer``, what one answer on a choice
                         screen wrote: the answer line and every value the
                         answer derived. It is the whole record of a write,
                         the content hash included, where ``--line`` below is
                         what a screen carries of it.

The line rendered here (``--line``): what the stage 1 gate puts at the head of
the next screen after a write. It names the item and its range --
for an answer, every value the answer derived as well -- and carries no content
hash. This is the one place in that gate where a screen makes a claim about the
file's state, so the exit hook holds it against the file.

Screens rendered here (``--screen``): the choice screens on which the
stage 1 gate asks how the component is used, and the lines the gate's opening
screen carries about them. Their words are the scope skill's
``references/usage-choices.json``, read at run time and printed as they stand:
these are sentences, so they are not in the name table, and they are not a
block either, because they claim nothing about a file. The one line this adds
is on the screen that asks whether the source was changed -- which choice is
the candidate, from the build steps already confirmed, decided by the same
pattern the declaration-against-build check uses.

CLI:
  render_scope.py --block scope/unverified --scope <distribution-scope.yaml>
                  --report <declared-vs-built.json> --names <screen-names.md>
                  [--out <path>]
  render_scope.py --block scope/confirmed --scope <distribution-scope.yaml>
                  --item usage.coupling --names <screen-names.md> [--out <path>]
  render_scope.py --block scope/confirmed --scope <distribution-scope.yaml>
                  --answer where-copies-go --choices <usage-choices.json>
                  --names <screen-names.md> [--out <path>]
  render_scope.py --line --scope <distribution-scope.yaml> --names <screen-names.md>
                  (--item package.version |
                   --answer where-copies-go --choices <usage-choices.json>)
  render_scope.py --screen where-copies-go|how-used|how-other-oss-uses|
                           upstream-changed|opening
                  --choices <usage-choices.json>
                  [--scope <distribution-scope.yaml>]   (upstream-changed only)

Exit 0 = block written; 1 = an input is missing a value the block needs, or a
name is missing from the table (fail closed -- an unnamed value must not reach a
person); 2 = usage error. Needs PyYAML to read the declaration; stdlib otherwise,
read-only apart from --out.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scope_usage  # noqa: E402
import screen_block  # noqa: E402
from check_declared_vs_built import PATCH_STEP  # noqa: E402

BLOCK_UNVERIFIED = "scope/unverified"
BLOCK_CONFIRMED = "scope/confirmed"
BLOCK_COVERAGE = "scope/coverage"

# A row of the name table: | `key` | name | origin |. The origin column is
# required: a row whose origin is empty says nothing about where the name came
# from, which is the one thing the table exists to record.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$")

# Every key this renderer may use. The check holds this 1:1 against the table, so
# a name added to the table without a use, or used without a row, fails there
# rather than on someone's screen.
KEYS = (
    "item.usage.modified", "item.usage.coupling", "item.usage.distribution",
    "item.usage.partner", "item.usage.network-service", "item.usage.user-product",
    "value.usage.modified.true", "value.usage.modified.false",
    "value.usage.coupling.mere-aggregation", "value.usage.coupling.process-call",
    "value.usage.coupling.dynamic-link", "value.usage.coupling.static-link",
    "value.usage.coupling.source-integration",
    "value.usage.distribution.external", "value.usage.distribution.internal",
    "value.usage.distribution.none",
    "value.usage.partner.proprietary", "value.usage.partner.other-oss",
    "value.usage.partner.standalone",
    "value.usage.network-service.true", "value.usage.network-service.false",
    "value.usage.user-product.true", "value.usage.user-product.false",
    "state.undeclared", "state.unknown",
    "why.coupling", "why.distribution", "why.partner", "why.network-service",
    "why.user-product",
    "state.checked", "state.partly-checked", "state.not-checked", "state.total",
    "compare.undeclared-installation", "compare.declared-not-installed",
    "compare.patch-step-with-unmodified", "compare.coupling-vs-shipped-form",
    "compare.untraced-shipped-unit",
    "outcome.satisfied", "outcome.needs-review", "outcome.blocked",
    "outcome.skipped",
    "column.item", "column.declared", "column.why", "column.checked",
    "label.count", "label.other-comparisons",
    "title.unverified", "title.coverage", "title.confirmed",
    "label.source", "label.lines",
)

# The order the six declared items appear in. Fixed here for the same reason as
# UNVERIFIED_ORDER below: two runs of the same shape read the same way.
COVERAGE_ORDER = ("modified", "coupling", "distribution", "partner",
                  "network-service", "user-product")

# A key line in the declaration: the indentation, and the name before the colon.
# List entries (`- name: ...`) deliberately do not match -- an item is addressed
# by its key, and a list is addressed whole.
KEY = re.compile(r"^(?P<indent>\s*)(?P<key>[A-Za-z_][A-Za-z0-9_-]*):")

# The order the five appear in. Fixed here rather than taken from the report so
# that two runs of the same shape read the same way; the report's own order
# follows its comparison list, which is about checking, not about reading.
UNVERIFIED_ORDER = ("coupling", "distribution", "partner", "network-service",
                    "user-product")


class RenderError(Exception):
    """A value or a name the block needs is not there."""


def fail(message):
    sys.stderr.write(f"render_scope: {message} -- fail closed\n")
    return 1


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def read_names(path):
    """The name table, as ``{key: name}``. Rows without an origin are refused."""
    names = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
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


def pad(text, size):
    return text + " " * max(0, size - width(text))


def is_comment(line):
    return line.strip().startswith("#")


def children(lines, lo, hi, parent_indent):
    """``(key, index, indent)`` for each key one level inside ``lines[lo:hi]``.

    One level, not all of them: the first key deeper than the parent sets the
    level, and only keys at exactly that indentation are that parent's. A line
    at or above the parent's own indentation ends the span.
    """
    level, found, index = None, [], lo
    while index < hi:
        line = lines[index]
        if line.strip() and not is_comment(line):
            match = KEY.match(line)
            indent = (len(match.group("indent")) if match
                      else len(line) - len(line.lstrip()))
            if indent <= parent_indent:
                break
            if level is None:
                level = indent
            if indent == level and match:
                found.append((match.group("key"), index, indent))
        index += 1
    return found


def extent(lines, start, level, hi):
    """The last index belonging to the key at ``start``.

    **A field's own comment lines belong to it.** The declaration is read at the
    gate with those comments in place -- they are what makes the file
    self-explanatory (stage 1 SKILL.md) -- so an excerpt that dropped them would
    show the person less than the file holds. A pure comment line therefore does
    not end the span; the next key at or above this one's indentation does.
    """
    index = start + 1
    while index < hi:
        line = lines[index]
        if line.strip() and not is_comment(line):
            if len(line) - len(line.lstrip()) <= level:
                break
        index += 1
    end = index - 1
    while end > start and not lines[end].strip():
        end -= 1                            # a blank line separates, not belongs
    return end


def find_item(lines, item):
    """``(start, end)``, 1-indexed and inclusive, for a dotted item path."""
    lo, hi, parent = 0, len(lines), -1
    start = end = None
    for key in item.split("."):
        here = next((c for c in children(lines, lo, hi, parent) if c[0] == key),
                    None)
        if here is None:
            raise RenderError(f"the declaration has no {item!r} (looking for "
                              f"{key!r})")
        _, start, level = here
        end = extent(lines, start, level, hi)
        lo, hi, parent = start + 1, end + 1, level
    return start + 1, end + 1


def addressable(lines):
    """Every item path this renderer can address: top level, and one below.

    Derived from the file rather than listed here. A list of names in this
    module would be a second place to keep current whenever the gate's set of
    decisions changes.
    """
    found = []
    for key, start, level in children(lines, 0, len(lines), -1):
        found.append(key)
        end = extent(lines, start, level, len(lines))
        for child, _, _ in children(lines, start + 1, end + 1, level):
            found.append(f"{key}.{child}")
    return found


def render_confirmed(scope, item, names):
    """The block reporting what was written for one item.

    Returns ``(block, excerpt)``: the block as it goes on screen, and the
    declaration's own lines it carries. The caller needs the excerpt separately
    to answer a second question -- whether those exact lines were shown to the
    person before they were written.
    """
    lines = scope.read_text(encoding="utf-8").splitlines()
    start, end = find_item(lines, item)
    excerpt = lines[start - 1:end]
    label = name_for(names, "label.source")
    body = [name_for(names, "title.confirmed"),
            screen_block.opening_rule(BLOCK_CONFIRMED)]
    body += excerpt
    body += ["",
             f"{label}: {scope.resolve()}",
             " " * (width(label) + 2) + content_hash(scope),
             f"{name_for(names, 'label.lines')}: {start}-{end}",
             screen_block.closing_rule(), ""]
    return "\n".join(body), excerpt


def answer_parts(scope, screen_key, choices):
    """The item paths one answer wrote, in the order the block shows them.

    The answer line first, then each value the answer derived. Which values
    those are is derived again from the answers the file holds, not taken from
    the caller: a block that showed fewer than the answer wrote would leave a
    written value nobody saw reported.
    """
    import yaml
    data = yaml.safe_load(scope.read_text(encoding="utf-8")) or {}
    answers = data.get(scope_usage.ANSWERS_KEY) or {}
    if screen_key not in answers:
        raise RenderError(f"the declaration holds no answer to {screen_key!r}")
    try:
        derived = scope_usage.derive(answers, choices)
    except scope_usage.AnswerError as error:
        raise RenderError(str(error)) from error
    parts = [f"{scope_usage.ANSWERS_KEY}.{screen_key}"]
    parts += [f"usage.{item}" for item in COVERAGE_ORDER
              if derived["screens"].get(item) == screen_key]
    return parts


def render_answer(scope, screen_key, names, choices):
    """The block reporting what one answer on a choice screen wrote.

    Returns ``(block, excerpts)``, ``excerpts`` being ``[(item path, lines)]``
    so the check can hold each part against what derived it. One block per
    answer, not one per value: the answer is the one
    thing the person did.
    """
    lines = scope.read_text(encoding="utf-8").splitlines()
    excerpts, ranges, body_lines = [], [], []
    for path in answer_parts(scope, screen_key, choices):
        start, end = find_item(lines, path)
        excerpt = lines[start - 1:end]
        excerpts.append((path, excerpt))
        ranges.append(f"{start}-{end}")
        if body_lines:
            body_lines.append("")
        body_lines += excerpt
    label = name_for(names, "label.source")
    body = [name_for(names, "title.confirmed"),
            screen_block.opening_rule(BLOCK_CONFIRMED)]
    body += body_lines
    body += ["",
             f"{label}: {scope.resolve()}",
             " " * (width(label) + 2) + content_hash(scope),
             f"{name_for(names, 'label.lines')}: {', '.join(ranges)}",
             screen_block.closing_rule(), ""]
    return "\n".join(body), excerpts


def line_part(lines, path, names, usage=None):
    """One item of a write's line: its path, its name, its value, its range.

    The name rides with the path when the table has one (the six usage items):
    the path is the file's own key, which the person has seen only if the
    item's proposal was put in front of them, and a usage value written from
    an answer never was. The value is said only when ``usage`` is given, which
    is for the values an answer derived -- on this line is the only place they
    reach a screen.
    """
    start, end = find_item(lines, path)
    said = path
    if f"item.{path}" in names:
        said += f" ({names[f'item.{path}']})"
    if usage is not None:
        item = path.split(".", 1)[1]
        said += f": {declared_value(names, item, scope_usage.value_of(usage, item))}"
    return f"{said}, {name_for(names, 'label.lines')} {start}-{end}", (path, start, end)


def render_line(scope, names, item=None, answer=None, choices=None):
    """The one line that tells a write, at the head of the next screen.

    A write is not a screen of its own. The line says which item was
    written and where in the file, and for an answer on a choice screen, every
    value the answer derived. **It carries no content hash** -- a value no
    reader can read on a screen; the hook keeps the hash in the run's
    ``scope-writes/`` record instead. The words are the name table's, so the
    line is held to the same rule as the blocks: nothing in it is written here.

    Returns ``(line, parts)``, ``parts`` being ``[(item path, start, end)]``,
    1-indexed and inclusive, so the check can hold the ranges against what
    changed in the file.
    """
    text = scope.read_text(encoding="utf-8")
    lines = text.splitlines()
    if answer is not None:
        import yaml
        usage = (yaml.safe_load(text) or {}).get("usage") or {}
        paths = answer_parts(scope, answer, choices)
        said = [line_part(lines, paths[0], names)]
        said += [line_part(lines, path, names, usage) for path in paths[1:]]
    else:
        said = [line_part(lines, item, names)]
    line = (f"{name_for(names, 'title.confirmed')}: "
            + " / ".join(words for words, _ in said))
    return line, [part for _, part in said]


def choice_lines(screen):
    """The question and the numbered choices, as they go on screen."""
    out = [screen["question"], ""]
    for number, choice in enumerate(screen["choices"], start=1):
        head = f"  {number}. "
        out.append(head + choice["lines"][0])
        out += [" " * len(head) + line for line in choice["lines"][1:]]
    return out


def patch_step(scope):
    """The first confirmed build step that applies a patch, or ``None``."""
    import yaml
    data = yaml.safe_load(scope.read_text(encoding="utf-8")) or {}
    for step in (data.get("build") or {}).get("steps") or []:
        if isinstance(step, str) and PATCH_STEP.search(step):
            return step.strip()
    return None


def render_screen(screen_key, choices, scope=None):
    """A choice screen, or the opening lines, as the gate pastes them."""
    if screen_key == "opening":
        return "\n".join(choices["opening"]) + "\n"
    try:
        screen = scope_usage.screen_of(choices, screen_key)
    except scope_usage.AnswerError as error:
        raise RenderError(str(error)) from error
    out = choice_lines(screen)
    candidate = screen.get("candidate")
    if candidate:
        if scope is None:
            raise RenderError(f"the screen {screen_key!r} names a candidate from "
                              f"the confirmed build steps, so it needs --scope")
        step = patch_step(scope)
        said = candidate["patch"] if step else candidate["no-patch"]
        out += [""] + [line.replace("{step}", step or "") for line in said]
    return "\n".join(out) + "\n"


def declared_value(names, item, value):
    """The declared value as it goes on screen: the value, then its name."""
    if value is None:
        return name_for(names, "state.undeclared")
    if isinstance(value, bool):
        value = "true" if value else "false"
    value = str(value)
    if value.startswith("unknown-"):
        return f"{value} ({name_for(names, 'state.unknown')})"
    key = f"value.usage.{item}.{value}"
    if key not in names:
        raise RenderError(f"the declaration says {item} is {value!r}, and the name "
                          f"table has no row for it ({key})")
    return f"{value} ({names[key]})"


def comparison_said(entry, names):
    """One comparison, as its name, how much it looked at, and how it came out.

    The report's own field for how it came out is `verdict`, and its
    four values have their names in the table.
    """
    said = name_for(names, f"compare.{entry.get('kind')}")
    outcome = name_for(names, f"outcome.{entry.get('verdict')}")
    if entry.get("checked") is None:
        return f"{said} ({outcome})"
    return (f"{said} ({entry['checked']} {name_for(names, 'label.count')}"
            f", {outcome})")


def coverage_state(compared, unchecked):
    """Which of the three states an item is in.

    Derived rather than listed: an item is checked when a comparison looked at
    it and the report does not call it unverifiable, partly checked when both are
    true (coupling: the provided form was compared, how the provided software
    links was not), and not checked when only the second is. A fourth combination --
    no comparison and not called unverifiable -- means the report and this
    renderer disagree about the six, and it fails rather than printing a row
    with an empty state.
    """
    if compared and not unchecked:
        return "checked"
    if compared and unchecked:
        return "partly-checked"
    if unchecked:
        return "not-checked"
    return None


SUB_INDENT = " " * 5


def render_coverage(scope, report, names, sources):
    """The block on stage 8's screen of the declared premise: the six declared values, and how far
    this run was able to check each one.

    **The state comes before the reason.** A column holding only the reason
    reads as "that much was checked" and as "so it cannot be known" equally
    well, and the reader needs the first thing to be whether there is any
    backing at all: an item with none is one the reader is vouching for.
    """
    usage = scope.get("usage") or {}
    unverifiable = {entry["value"].split(".", 1)[-1]
                    for entry in report.get("not_checkable", [])}
    by_item, other = {}, []
    for entry in report.get("comparisons", []):
        if entry.get("item"):
            by_item.setdefault(entry["item"], []).append(entry)
        else:
            other.append(entry)

    rows, tally = [], {"checked": 0, "partly-checked": 0, "not-checked": 0}
    for item in COVERAGE_ORDER:
        compared = by_item.get(item, [])
        state = coverage_state(compared, item in unverifiable)
        if state is None:
            raise RenderError(
                f"the comparison report neither compared {item!r} nor listed it "
                f"as unverifiable, so the screen cannot say how far it was "
                f"checked")
        tally[state] += 1
        said = [comparison_said(entry, names) for entry in compared]
        if item in unverifiable:
            said.append(name_for(names, f"why.{item}"))
        rows.append((name_for(names, f"item.usage.{item}"),
                     declared_value(names, item, scope_usage.value_of(usage, item)),
                     name_for(names, f"state.{state}"), said))

    head = (name_for(names, "column.item"), name_for(names, "column.declared"),
            name_for(names, "column.checked"))
    first = max([width(r[0]) for r in rows] + [width(head[0])])
    second = max([width(r[1]) for r in rows] + [width(head[1])])

    # No ruler under the heading row. A line of nothing but `-` and spaces is a
    # thematic break in markdown -- spaces between the characters are allowed --
    # so the screen check reports it as a line the display rewrites (M3)
    # and the exit hook sends the turn back. The other six blocks carry no
    # interior ruler either, and `.` is the block's own boundary character, so drawing the divider with that would stop the boundary being
    # one. The heading row is unnumbered and the rows are numbered, which is what
    # separates them.
    lines = [name_for(names, "title.coverage"),
             screen_block.opening_rule(BLOCK_COVERAGE),
             f"   {pad(head[0], first)}  {pad(head[1], second)}  {head[2]}"]
    # One comparison to a line, under the row it backs. Joined with
    # " / " into the third column, a part-checked row became a single sentence
    # of 51 words, and a reader could not tell where one comparison ended. The
    # row keeps the state alone, so the column still reads state first. The
    # lines under it are indented by SUB_INDENT, which is four or more spaces:
    # a `- ` at three or fewer is redrawn as a list (M5).
    for number, (item, value, state, said) in enumerate(rows, start=1):
        lines.append(f" {number} {pad(item, first)}  {pad(value, second)}  {state}")
        lines += [f"{SUB_INDENT}- {words}" for words in said]

    # The tally is a value too. Six rows can be counted by eye, but a number in
    # the block is what a sentence outside it can be held against: "everything
    # in the declaration was confirmed" contradicts "not checked: 4".
    lines += ["", " / ".join(
        f"{name_for(names, f'state.{state}')}: {count}"
        for state, count in tally.items())
        + f" / {name_for(names, 'state.total')}: {sum(tally.values())}"]

    if other:
        lines += ["", f"{name_for(names, 'label.other-comparisons')}:"]
        lines += [f"{SUB_INDENT}- {comparison_said(e, names)}" for e in other]

    lines.append("")
    label = name_for(names, "label.source")
    for index, path in enumerate(sources):
        head_label = f"{label}: " if index == 0 else " " * (width(label) + 2)
        lines.append(f"{head_label}{path}")
        lines.append(" " * (width(label) + 2) + content_hash(path))
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def render_unverified(scope, report, names, sources):
    """The block shown before the signature: what this run cannot compare."""
    reported = {entry["value"] for entry in report.get("not_checkable", [])}
    usage = scope.get("usage") or {}
    rows = []
    for item in UNVERIFIED_ORDER:
        if f"usage.{item}" not in reported:
            continue
        rows.append((name_for(names, f"item.usage.{item}"),
                     declared_value(names, item, scope_usage.value_of(usage, item)),
                     name_for(names, f"why.{item}")))
    if not rows:
        raise RenderError("the report names no value this run cannot check")

    head = (name_for(names, "column.item"), name_for(names, "column.declared"),
            name_for(names, "column.why"))
    first = max([width(r[0]) for r in rows] + [width(head[0])])
    second = max([width(r[1]) for r in rows] + [width(head[1])])
    third = max([width(r[2]) for r in rows] + [width(head[2])])

    # No ruler here either, for the reason render_coverage gives.
    lines = [name_for(names, "title.unverified"),
             screen_block.opening_rule(BLOCK_UNVERIFIED),
             f"   {pad(head[0], first)}  {pad(head[1], second)}  {head[2]}"]
    for number, (item, value, why) in enumerate(rows, start=1):
        lines.append(f" {number} {pad(item, first)}  {pad(value, second)}  {why}")
    lines.append("")
    label = name_for(names, "label.source")
    for index, path in enumerate(sources):
        head_label = f"{label}: " if index == 0 else " " * (width(label) + 2)
        lines.append(f"{head_label}{path}")
        lines.append(" " * (width(label) + 2) + content_hash(path))
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--block",
                      choices=[BLOCK_UNVERIFIED, BLOCK_COVERAGE, BLOCK_CONFIRMED])
    what.add_argument("--screen",
                      help="a choice screen's key, or 'opening' for the lines "
                           "the gate's opening screen carries")
    what.add_argument("--line", action="store_true",
                      help="the one line that tells a write, put at the head "
                           "of the next screen (with --item or --answer)")
    ap.add_argument("--scope", type=Path,
                    help="the run's distribution-scope.yaml")
    ap.add_argument("--choices", type=Path,
                    help="the scope skill's references/usage-choices.json")
    ap.add_argument("--answer",
                    help=f"with {BLOCK_CONFIRMED}: the choice screen whose "
                         "answer was just written")
    ap.add_argument("--report", type=Path,
                    help="the declaration-against-build report "
                         f"(required for {BLOCK_UNVERIFIED} and "
                         f"{BLOCK_COVERAGE})")
    ap.add_argument("--item",
                    help=f"the item just written (required for {BLOCK_CONFIRMED}), "
                         "e.g. usage.coupling")
    ap.add_argument("--names", type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write here instead of stdout")
    args = ap.parse_args(argv)

    if args.screen:
        if not args.choices:
            ap.error("--screen needs --choices")
        try:
            text = render_screen(args.screen,
                                 scope_usage.load_choices(args.choices),
                                 args.scope)
        except (OSError, ValueError) as error:
            return fail(f"cannot read an input: {error}")
        except RenderError as error:
            return fail(str(error))
        return emit(text, args.out)

    what_said = "--line" if args.line else args.block
    if not args.scope or not args.names:
        ap.error(f"{what_said} needs --scope and --names")
    if args.line or args.block == BLOCK_CONFIRMED:
        if bool(args.item) == bool(args.answer):
            ap.error(f"{what_said} needs one of --item and --answer")
        if args.answer and not args.choices:
            ap.error("--answer needs --choices")
    elif not args.report:
        ap.error(f"{args.block} needs --report")

    if args.line:
        try:
            names = read_names(args.names)
            choices = (scope_usage.load_choices(args.choices)
                       if args.answer else None)
            line, _ = render_line(args.scope, names, item=args.item,
                                  answer=args.answer, choices=choices)
        except (OSError, ValueError) as error:
            return fail(f"cannot read an input: {error}")
        except RenderError as error:
            return fail(str(error))
        return emit(line + "\n", args.out)

    try:
        names = read_names(args.names)
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")

    try:
        if args.block == BLOCK_CONFIRMED and args.answer:
            block, _ = render_answer(args.scope, args.answer, names,
                                     scope_usage.load_choices(args.choices))
        elif args.block == BLOCK_CONFIRMED:
            block, _ = render_confirmed(args.scope, args.item, names)
        else:
            try:
                import yaml
            except ImportError:
                return fail("PyYAML is needed to read the declaration")
            scope = yaml.safe_load(args.scope.read_text(encoding="utf-8")) or {}
            report = json.loads(args.report.read_text(encoding="utf-8"))
            build = (render_coverage if args.block == BLOCK_COVERAGE
                     else render_unverified)
            block = build(scope, report, names,
                          [args.scope.resolve(), args.report.resolve()])
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input: {error}")
    except RenderError as error:
        return fail(str(error))

    return emit(block, args.out)


def emit(text, out):
    if out:
        out.write_text(text, encoding="utf-8")
        print(f"render_scope: wrote {out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
