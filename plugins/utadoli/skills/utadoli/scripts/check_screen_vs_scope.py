#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a stage 1 screen against the declaration it reports.

The stage 1 gate walks the declaration one item at a time. It proposes **outside
a block**, because a proposal is not yet anybody's decision; the person confirms
the wording; only then is it written; and the block reports what landed. So the
one moment in that gate where a screen makes a claim about the file is the report
after the write, and this checks that claim two ways:

1. **The block is the file.** Byte-for-byte against a fresh render from
   ``distribution-scope.yaml``. Catches the failure this was built for: the
   screen shows ``static-link`` while the file says ``dynamic-link``. **A person
   approves the screen, not the file**, so a screen that differs from the file
   means they approved something they never saw.
2. **The file is what was shown.** Every line the block carries has to have
   appeared, verbatim, in something already put in front of the person this
   session. Catches the other direction: a string nobody confirmed reaching the
   file. Confirming is the act that makes a wording the person's, and it can
   only cover wording they were shown.

Check 2 is against **everything shown so far**, not against the turn just before
this one. A question in the middle of a gate is normal -- the person asks what a
field means, gets an answer, then confirms -- and keying on the previous turn
would block that ordinary sequence. What it still catches is a line that was
never shown at all.

**A value an answer derived counts as shown once its choice screen was.** The
usage values are asked on screens of numbered choices, and the value written is
the one the scope skill's ``references/usage-choices.json`` derives from the
answer -- it was never itself on screen. So a line of a usage item, or of the
answer line in ``usage-answers``, that was not shown is still accepted when
three things hold: the choice screen that decided it was put in front of the
person (its question and every choice line are in what was shown), the value
and reason written are exactly what ``scope_usage.derive()`` gives for the
answers the file holds, and any comment on the line is one the shipped
declaration template carries (the explanation of what the item means, the same
for every run). The answer could be one the person did not give; the hook
cannot read the person's words, and the block that reports the write is what
lets them see it on the spot.

Which item a block reports is not taken from the block. Every item the
declaration holds is rendered and the block has to equal one of them, so a block
that names a range it did not come from fails rather than steering the check.

**The one line that tells a write** (``render_scope.py --line``) is checked
the same two ways: it has to equal a line rebuilt from the file, and the lines
of every item it names have to have been shown. It carries no content hash, so
check 1 is against the item, the range and the values it says.

**A write nobody was told of** is the third thing, and it needs the file as it
was before the turn (``--before``). Every line changed since -- inserted,
replaced, or either side of a deletion; blank lines aside -- has to fall in a
range a line (or a block) on the screen names. Without ``--before`` a screen
with neither a line nor a block has nothing to check, as before; with it, a
changed file and no line is sent back.

**What a passing write leaves behind** (``--record``): the record the exit hook
keeps in the run's ``scope-writes/``, one file per write -- the declaration's
path and content hash, the line(s) the screen told it with, and each item's
range and lines. The screen carries the line only, so
this is where the lines themselves are kept. It is written only when the screen
agrees with the file and told at least one write, and never over a file that is
already there: a record is a past event.

What it does not do: judge the wording, or decide whether the value is right.
That is the person's, at the gate. This compares text against a file.

CLI:
  check_screen_vs_scope.py --screen <path> --scope <path> --names <path>
                           [--shown <path>] [--before <path>]
                           [--record <path>] [--expect-item <item>]
                           [--choices <path>] [--template <path>]

``--choices`` and ``--template`` default to ``usage-choices.json`` and
``distribution-scope.example.yaml`` next to ``--names``, which is where the
scope skill keeps all three.

``--screen`` is the text that reached the person; a hook passes the assistant's
turn. ``--shown`` is everything shown earlier this session, one file. Without it,
check 2 is skipped and says so -- a caller that cannot produce the history must
not have the check silently pass. ``--expect-item`` is for the one case the
screen cannot answer: the block is missing entirely, and only the caller knows
whether it should have been there.

Exit 0 = the screen agrees with the declaration; 1 = it does not (findings are
printed); 2 = usage error, or an input that cannot be read (``--before`` naming
no file among them), or a record that cannot be written or is already there;
3 = no line or block of ours on this screen and no change to the file, so there
was nothing to check. Needs PyYAML to read the declaration; writes nothing but
the ``--record`` file.
"""
import argparse
import difflib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as renderer  # noqa: E402
import scope_usage  # noqa: E402
import screen_block  # noqa: E402


def rendered(scope, names, choices=None):
    """``{item: (block, [(item path, excerpt)])}`` for every item the
    declaration holds, and for every answer it holds when ``choices`` is
    given (keyed ``answer:<screen>``)."""
    lines = scope.read_text(encoding="utf-8").splitlines()
    out = {}
    for item in renderer.addressable(lines):
        try:
            block, excerpt = renderer.render_confirmed(scope, item, names)
        except renderer.RenderError:
            continue                    # not addressable after all; not ours
        out[item] = (block, [(item, excerpt)])
    if choices is not None:
        for screen_key in declared_answers(scope):
            try:
                out[f"answer:{screen_key}"] = renderer.render_answer(
                    scope, screen_key, names, choices)
            except renderer.RenderError:
                continue
    return out


def declared_answers(scope):
    """The declaration's ``usage-answers``, or an empty mapping."""
    import yaml
    data = yaml.safe_load(scope.read_text(encoding="utf-8")) or {}
    answers = data.get(scope_usage.ANSWERS_KEY) or {}
    return answers if isinstance(answers, dict) else {}


def rendered_lines(scope, names, choices=None):
    """``{line: [(item path, start, end)]}``: the one line ``render_scope.py
    --line`` gives for every item the declaration holds, and for every answer
    it holds when ``choices`` is given."""
    lines = scope.read_text(encoding="utf-8").splitlines()
    out = {}
    for item in renderer.addressable(lines):
        try:
            line, parts = renderer.render_line(scope, names, item=item)
        except renderer.RenderError:
            continue
        out[line] = parts
    if choices is not None:
        for screen_key in declared_answers(scope):
            try:
                line, parts = renderer.render_line(scope, names,
                                                   answer=screen_key,
                                                   choices=choices)
            except renderer.RenderError:
                continue
            out[line] = parts
    return out


def lines_on(screen, names):
    """The lines on the screen that tell a write: those that open with the
    name the table gives a write, followed by a colon. The block's title line
    is the same name alone, so it is not one of them."""
    prefix = f"{renderer.name_for(names, 'title.confirmed')}: "
    return [line.strip() for line in screen.splitlines()
            if line.strip().startswith(prefix)]


def changed(before, now):
    """Where the file changed: ``(touched, gaps)``.

    ``touched`` is the 1-indexed lines of ``now`` that were inserted or
    replaced. ``gaps`` is, for each run of lines deleted outright, the pair of
    lines of ``now`` either side of where they were -- the deletion belongs to
    whichever item one of them is in. Blank lines are left out on both sides:
    a blank line holds no value and separates rather than belongs (the
    renderer's ``extent`` says the same), so a write that adds one is not a
    write nobody was told of.
    """
    matcher = difflib.SequenceMatcher(a=before, b=now, autojunk=False)
    touched, gaps = set(), []
    for tag, b_lo, b_hi, n_lo, n_hi in matcher.get_opcodes():
        if tag == "equal":
            continue
        if n_hi > n_lo:
            touched.update(n for n in range(n_lo + 1, n_hi + 1)
                           if now[n - 1].strip())
        elif any(line.strip() for line in before[b_lo:b_hi]):
            gaps.append((n_lo, n_lo + 1))
    return touched, gaps


def owner(lines, number):
    """The deepest item path whose range holds line ``number``, or ``None``."""
    found = None
    for path in renderer.addressable(lines):
        try:
            start, end = renderer.find_item(lines, path)
        except renderer.RenderError:
            continue
        if start <= number <= end and (found is None
                                       or path.count(".") > found.count(".")):
            found = path
    return found


def untold(before, now, ranges):
    """The changes no range a line names covers, as ``[(line, item path)]``."""
    def told(number):
        return any(start <= number <= end for _, start, end in ranges)

    touched, gaps = changed(before, now)
    out = [(n, owner(now, n)) for n in sorted(touched) if not told(n)]
    for above, below in gaps:
        if not (told(above) or told(below)):
            near = above if above >= 1 else below
            out.append((near, owner(now, near) if 1 <= near <= len(now)
                        else None))
    return out


def split_comment(line):
    """``(code, comment)`` of a declaration line; either may be empty."""
    if line.strip().startswith("#"):
        return "", line.strip()[1:].strip()
    code, sep, comment = line.partition(" #")
    return code.rstrip(), comment.strip() if sep else ""


def template_comments(template):
    """Every comment text the shipped declaration template carries."""
    out = set()
    for line in template.read_text(encoding="utf-8").splitlines():
        comment = split_comment(line)[1]
        if comment:
            out.add(comment)
    return out


def screen_was_shown(screen, seen):
    """Whether the choice screen's question and every choice line were shown."""
    lines = scope_usage.choice_lines(screen)
    return all(line.rstrip() in seen for line in lines if line.strip())


def derived_lines(scope, choices):
    """``{item path: (screen key, allowed code lines, problem)}``.

    The lines each answer-derived part of the declaration may hold, comments
    aside. ``problem`` says why a part cannot be accepted however it is
    shown: the value or reason written is not what the answers derive.
    """
    answers = declared_answers(scope)
    if not answers:
        return {}
    try:
        derived = scope_usage.derive(answers, choices)
    except scope_usage.AnswerError as error:
        return {f"{scope_usage.ANSWERS_KEY}.{key}":
                (key, set(), f"the answers are not ones the screens can give: "
                             f"{error}") for key in answers}
    import yaml
    usage = (yaml.safe_load(scope.read_text(encoding="utf-8")) or {}).get(
        "usage") or {}
    out = {}
    for key, picked in answers.items():
        out[f"{scope_usage.ANSWERS_KEY}.{key}"] = (
            key, {scope_usage.answer_line(key, picked).rstrip()}, None)
    for item, screen_key in derived["screens"].items():
        value, reason = derived["values"][item], derived["reasons"][item]
        problem = None
        try:
            written = (scope_usage.value_of(usage, item),
                       scope_usage.reason_of(usage, item))
        except scope_usage.UsageError as error:
            written, problem = None, str(error)
        if problem is None and written != (value, reason):
            problem = (f"usage.{item} holds {written[0]!r} with the reason "
                       f"{written[1]!r}, and the answer derives {value!r} with "
                       f"the reason {reason!r}")
        allowed = {line.rstrip() for line in
                   scope_usage.written_lines(item, value, reason)}
        out[f"usage.{item}"] = (screen_key, allowed, problem)
    return out


def accept_derived(path, missing, derived, choices, comments, seen):
    """The lines of ``missing`` still unaccepted, and a problem or ``None``."""
    if path not in derived:
        return missing, None
    screen_key, allowed, problem = derived[path]
    if problem:
        return missing, problem
    if not screen_was_shown(scope_usage.screen_of(choices, screen_key), seen):
        return missing, None
    left = []
    for line in missing:
        code, comment = split_comment(line)
        code_ok = not code.strip() or code.rstrip() in allowed
        comment_ok = not comment or comment in comments
        if not (code_ok and comment_ok):
            left.append(line)
    return left, None


def not_shown(excerpt, shown):
    """Excerpt lines that never appeared in what the person was shown.

    Compared with trailing space removed. A line that lost a trailing space on
    its way to a screen is the same line to the reader, and check 1 above is
    where byte-level drift is caught; being strict here as well would turn an
    invisible difference into a block nobody can act on.
    """
    seen = {line.rstrip() for line in shown.splitlines()}
    return [line for line in excerpt if line.strip() and line.rstrip() not in seen]


def write_record(path, scope, told, reported, now):
    """Write what was told into ``path``, refusing one already there.

    ``reported`` is ``[(item path, start, end)]``; an item told twice (a line
    and a block for it) is kept once."""
    items, seen = [], set()
    for item, start, end in reported:
        if (item, start, end) in seen:
            continue
        seen.add((item, start, end))
        items.append({"item": item, "lines": [start, end],
                      "text": now[start - 1:end]})
    record = {
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "declaration": str(scope.resolve()),
        "content_hash": renderer.content_hash(scope),
        "told": told,
        "items": items,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    ap.add_argument("--scope", required=True, type=Path,
                    help="the run's distribution-scope.yaml")
    ap.add_argument("--names", required=True, type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--shown", type=Path,
                    help="everything shown to the person earlier this session")
    ap.add_argument("--before", type=Path,
                    help="the declaration as it was before this turn; every "
                         "line changed since has to fall in a range a line on "
                         "the screen names")
    ap.add_argument("--record", type=Path,
                    help="where to write what was told, when the screen agrees "
                         "with the file and told a write (scope-writes/)")
    ap.add_argument("--expect-item",
                    help="the item this screen had to report, when the caller "
                         "knows one was written")
    ap.add_argument("--choices", type=Path,
                    help="the scope skill's references/usage-choices.json")
    ap.add_argument("--template", type=Path,
                    help="the scope skill's distribution-scope.example.yaml")
    args = ap.parse_args(argv)
    references = args.names.parent
    choices_path = args.choices or references / "usage-choices.json"
    template_path = (args.template
                     or references / "distribution-scope.example.yaml")

    try:
        screen = args.screen.read_text(encoding="utf-8")
        names = renderer.read_names(args.names)
    except OSError as error:
        print(f"cannot read the input: {error}", file=sys.stderr)
        return 2

    before = None
    if args.before:
        try:
            before = args.before.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            print(f"cannot read the declaration's earlier version: {error}",
                  file=sys.stderr)
            return 2
    try:
        now = args.scope.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        print(f"cannot read the declaration file: {error}", file=sys.stderr)
        return 2

    found, _ = screen_block.parse(screen)
    mine = [block for block_id, block in found
            if block_id == renderer.BLOCK_CONFIRMED]
    said = lines_on(screen, names)
    moved = before is not None and before != now
    if not mine and not said and not moved:
        if not args.expect_item:
            print("this screen tells no write into the declaration, and the "
                  "file did not change (nothing to check)")
            return 3
        print(f"the line telling the write is not on the screen: a screen "
              f"after writing {args.expect_item} starts with the line "
              f"render_scope.py --line printed, unchanged")
        return 1

    try:
        choices = (scope_usage.load_choices(choices_path)
                   if choices_path.is_file() else None)
        comments = (template_comments(template_path)
                    if template_path.is_file() else set())
    except (OSError, ValueError) as error:
        print(f"cannot read the choice screens: {error}", file=sys.stderr)
        return 2
    try:
        known = rendered(args.scope, names, choices)
        known_lines = rendered_lines(args.scope, names, choices)
        derived = derived_lines(args.scope, choices) if choices else {}
    except (OSError, renderer.RenderError) as error:
        print(f"cannot read the declaration file: {error}", file=sys.stderr)
        return 2

    shown = None
    if args.shown:
        try:
            shown = args.shown.read_text(encoding="utf-8")
        except OSError:
            shown = None

    # What each line or block on the screen reports: the item paths and their
    # ranges. Check 1 is that it equals one rebuilt from the file.
    problems, checked, reported, told = [], [], [], []
    for line in said:
        parts = known_lines.get(line)
        if parts is None:
            problems.append(
                "the line telling the write matches no item rebuilt from the "
                "declaration file. Put the line render_scope.py --line "
                f"printed, unchanged (declaration file: {args.scope}):\n"
                f"    {line}")
            continue
        checked.append(", ".join(path for path, _, _ in parts))
        reported += parts
        told.append(line)
    for block in mine:
        item = next((i for i, (text, _) in known.items() if text == block), None)
        if item is None:
            problems.append(
                "the block matches no item rebuilt from the declaration file. "
                f"Paste the block unchanged (declaration file: {args.scope})")
            continue
        checked.append(item)
        told.append(block)
        for path, _ in known[item][1]:
            reported.append((path, *renderer.find_item(now, path)))

    # The file changed where no line says: a write nobody was told of.
    if moved:
        for number, path in untold(before, now, reported):
            where = f"{path}, line {number}" if path else f"line {number}"
            problems.append(
                f"the declaration file changed ({where}) and no line on this "
                "turn's screens tells that write. Put the line "
                "render_scope.py --line prints for the item written under the "
                "label of the next screen. If nothing in this run wrote it, the "
                "file was changed outside the run: say so, write it to the "
                "run's notes file, and put the item up as a proposal so the "
                "person sees what the file now says")

    if shown is not None:
        seen = {line.rstrip() for line in shown.splitlines()}
        for path, start, end in reported:
            excerpt = now[start - 1:end]
            missing = not_shown(excerpt, shown)
            if missing and choices:
                missing, problem = accept_derived(path, missing, derived,
                                                  choices, comments, seen)
                if problem:
                    problems.append(f"{path} is not what the answer on its "
                                    f"choice screen leads to: {problem}")
                    continue
            if missing:
                problems.append(
                    f"{len(missing)} line(s) written for {path} have not been "
                    "shown in this conversation yet. Write only the strings "
                    "that were shown and confirmed, or, for a usage value, "
                    "what scope_usage.py prints for the answer on its choice "
                    "screen:\n"
                    + "\n".join(f"    {line}" for line in missing))

    if problems:
        print("\n".join(f"- {p}" for p in problems))
        return 1
    if args.record and reported:
        try:
            write_record(args.record, args.scope, told, reported, now)
        except OSError as error:
            print(f"cannot write the record of the write: {error}",
                  file=sys.stderr)
            return 2
    notes = []
    if shown is None:
        notes.append("no record of what was shown was passed, so whether it "
                     "was shown was not checked")
    if before is None:
        notes.append("no earlier version was passed, so whether every change "
                     "was told was not checked")
    note = f" ({'; '.join(notes)})" if notes else ""
    print(f"the screen agrees with the declaration file "
          f"({' / '.join(checked)}){note}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
