#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The shape of a script-rendered block on a screen: its rules, and its id.

A gate screen is composed by the orchestrator, but the parts of it that carry
values are not: a script renders them and the orchestrator pastes the result
unchanged. Each of those parts is a **block**, bounded above and below by a rule
of `.` -- the third frame character of the three display layers, one layer inside
the `#` rule of the screen itself.

Several blocks exist (one per kind of value a gate shows), so a hook that reads
a turn's text has to tell them apart before it can re-render one and compare.
**The opening rule carries the block's id for that reason**:

    ........ [obligations/list] ....................................................
    libz.so.1 (Concluded license: Zlib)
    ...
    ................................................................................

The id is in the rule rather than in a line of its own so that nothing internal
lands in a sentence the reader is reading; inside a rule it reads as part of the
boundary, and the brackets say it is one token rather than a word of
the text. It goes in the **opening** rule only -- one place, not two -- which is
also what lets a reader (and this module) tell the top of a block from its
bottom.

**Rules are 80 columns.** They do not enclose the content and are not meant to:
a block's lines are often wider than 80 columns, because obligation grounds and attributes are printed verbatim in English
and folding them would hide where one requirement ends. So a rule is a boundary
marker, and 80 is the width at which it reads as one: it is the
classic width of a text terminal, and in a much narrower rule an id of 18
characters takes a large share of the rule and the boundary stops looking like
one.

The screen's own two frames live here as well -- the `#` rule of a presentation
for the person and the `+` rule of narration (the three display layers). They sit
beside the block for the same reason the width does: the exit hook has to answer "is
this turn a screen at all?" before it records anything, and the checker has to
find the frames again afterwards. Two answers to one question drift apart.

Stdlib only, no I/O. Imported by the renderers, by the checks that compare a
screen against its data, and by the exit hook.
"""
import re
from collections import namedtuple

# The rule width, and where the id sits in the opening rule. 80 is the classic
# width of a text terminal and 8 is a terminal's tab stop, so neither is a
# number somebody picked here. The offset is fixed rather than
# centred because the eye lands at the start of a line, and a centred id moves
# every time its length changes.
WIDTH = 80
ID_OFFSET = 8

# Ids are lowercase ASCII with `/` and `-`. Kept narrow so that the pattern
# below cannot match a line of prose that happens to contain brackets.
ID = r"[a-z0-9][a-z0-9/-]*"
OPENING = re.compile(r"^\.{3,} \[(?P<id>" + ID + r")\] \.{3,}$")
# The closing rule takes a minimum length rather than exactly WIDTH. Below 20 it
# would also match a line of `...` standing for omitted content, which would cut
# a block short; and demanding exactly 80 would mean a rule that lost a character
# on the way to the screen reads as "no block here" and passes unchecked. A rule
# that is present but the wrong width fails the byte comparison instead, which
# says what is actually wrong.
CLOSING = re.compile(r"^\.{20,}$")


class BlockError(Exception):
    """An id that does not fit the vocabulary, or does not fit the rule."""


def opening_rule(block_id):
    """The rule that opens a block, carrying its id."""
    if not re.fullmatch(ID, block_id):
        raise BlockError(f"block id {block_id!r} is not lowercase ascii "
                         f"with / and -")
    label = f" [{block_id}] "
    right = WIDTH - ID_OFFSET - len(label)
    if right < 3:
        raise BlockError(f"block id {block_id!r} leaves no rule to the right "
                         f"of it at {WIDTH} columns")
    return "." * ID_OFFSET + label + "." * right


def closing_rule():
    """The rule that closes a block. No id -- the opening rule carries it."""
    return "." * WIDTH


def parse(text):
    """Split ``text`` into the blocks it holds and everything else.

    Returns ``(blocks, outside)``. ``blocks`` is a list of ``(block_id, block)``
    in the order they appear, where ``block`` is the block **as it appeared**,
    including the heading line above the opening rule -- that heading is part of
    what the renderer produced, so it is part of what a byte comparison covers.
    ``outside`` is every other line, joined by newlines: the prose the
    orchestrator wrote around the blocks, which is where a denial of an
    obligation would sit.

    A block ends at the **first** plain rule below its opening one, so two
    blocks in one turn are read as two rather than as one long one. A block whose
    closing rule never comes is dropped: half a block cannot be compared against
    anything, and treating the rest of the turn as its content would compare
    prose against a render and always fail.
    """
    lines = text.splitlines()
    found, inside, index = [], set(), 0
    while index < len(lines):
        match = OPENING.match(lines[index].strip())
        if not match:
            index += 1
            continue
        bottom = next((i for i in range(index + 1, len(lines))
                       if CLOSING.match(lines[i].strip())), None)
        if bottom is None:
            break
        head = max(index - 1, 0)
        found.append((match.group("id"),
                      "\n".join(lines[head:bottom + 1]) + "\n"))
        inside.update(range(head, bottom + 1))
        index = bottom + 1
    outside = [line for i, line in enumerate(lines) if i not in inside]
    return found, "\n".join(outside)


# ---------------------------------------------------------------------------
# The screen's own frames, one layer outside a block.
#
# A rule is a line of nothing but its character. `#` also opens a markdown
# heading, so requiring the whole line is what keeps a heading from reading as a
# frame. Four is the shortest run this accepts: the rules are written at 80
# columns, and taking a minimum instead of the exact width means a rule that
# lost characters on its way to the screen is still seen -- and then fails the
# width check, which says what is actually wrong, rather than passing unseen as
# "no frame here".
SCREEN_RULE = re.compile(r"^\s*#{4,}\s*$")
NARRATION_RULE = re.compile(r"^\s*\+{4,}\s*$")
# The label names the act, and it is bold and on its own line
# (references/explained-run.md, the three display layers). The vocabulary is a
# tuple rather than a hand-written alternation because it grows, and a copy that falls behind makes
# the exit hook send back a correctly framed screen (e.g. one framed
# [Reply needed]) for carrying no label at all. [Action needed] marks a run that has
# stopped on something an answer cannot settle.
# This tuple, the canon table and the list in explained-run.md have to stay the
# same, so a seventh label is added to all three at once.
SCREEN_LABELS = ("Confirm", "Approve", "Reply needed", "Action needed", "For information", "Review")
SCREEN_LABEL = re.compile(r"^\s*\*\*\[\s*(" + "|".join(SCREEN_LABELS)
                          + r")\s*[|\]]")
# A presentation label with its title written straight after the bracket
# (`**[Confirm]Who approves…**`), check S12 of check_screens.py. It is here, not
# there, because the exit hook judges it too before the run's data exists, when
# there is no record for check_screens.py to read. The bracket may close a
# longer label (`[Confirm | …]`); a `*` straight after it is the label line with
# no title, which is a form of its own.
TITLE_PRESSED = re.compile(r"^\s*\*\*\[\s*(?:" + "|".join(SCREEN_LABELS)
                           + r")(?:\s*\|[^\]]*)?\](?=[^\s*])")
NARRATION_LABELS = ("Explanation",)
NARRATION_LABEL = re.compile(r"^\s*\*\*\[\s*(" + "|".join(NARRATION_LABELS)
                             + r")\s*[|\]]")
FENCE = re.compile(r"^\s*(```|~~~)")

# ---------------------------------------------------------------------------
# Line starts that markdown re-renders.
#
# A screen goes on the person's display outside any code fence, so every screen
# is on the side markdown rewrites, and a line inside the frame that begins with
# a marker is redrawn as that construct instead of as part of the screen. A
# screen put inside a fence anyway is still read as a screen (`quoted()` below)
# and sent back for the fence, so the forms here tell it what would break once
# it is moved out.
#
# The forms are a table rather than a handful of conditions so that each can be
# added on its own. `---`/`***` turn into a horizontal rule and `=`/`-` turn the
# line above into a heading; `explained-run.md` bans a leading `>`; and `#` --
# the character that opens a heading, and the one this tool draws its screen
# frames with -- is the fourth: a frame drawn with `# ` down its left edge has
# every line inside it rendered as a heading.
#
# `severity` is the weight the checks report at. Errors are sent back by the
# exit hook; warnings are recorded and let through.
#
# Two line starts are deliberately absent. A row beginning with `|` is a table,
# which stage 8's three-column presentation means to use; and four or more
# leading spaces is a code block, which is drawn monospaced and leaves the
# frame looking the same.
Rewrite = namedtuple("Rewrite", "id pattern severity needs_text_above what")

REWRITES = (
    Rewrite("M1", re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)"), "error", False,
            "It becomes a heading (a `#` and a space at the start of a line mark a heading)"),
    Rewrite("M2", re.compile(r"^ {0,3}>"), "error", False,
            "It becomes a quotation (a vertical bar appears at the left edge)"),
    Rewrite("M3", re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$"), "error", False,
            "It becomes a horizontal rule (the characters disappear)"),
    Rewrite("M4", re.compile(r"^ {0,3}=+[ \t]*$"), "error", True,
            "The line above it becomes a heading"),
    Rewrite("M5", re.compile(r"^ {0,3}([-+*]|\d{1,9}[.)])(?:[ \t]|$)"), "warning", False,
            "It becomes a list item (the line start shifts and aligned columns break)"),
)

# A screen rule is a line of nothing but `#`, and `#` opens a heading up to six
# of them, so a rule shorter than this is itself redrawn as an empty heading.
# WIDTH (80) satisfies it; this is the floor below which a rule stops being a
# frame at all, which is why it is an error while the width itself is a warning.
MIN_RULE = 7

Frame = namedtuple("Frame", "kind opened closed label label_line body in_fence")


def fences(lines):
    """The code fences in ``lines``, as ``(opened, closed, inside)``.

    0-based indices: ``opened`` and ``closed`` are the fence lines themselves
    (``closed`` is None for a fence that never closes, which runs to the end),
    and ``inside`` is the range of lines between them.
    """
    found, top = [], None
    for index, line in enumerate(lines):
        if not FENCE.match(line):
            continue
        if top is None:
            top = index
        else:
            found.append((top, index, range(top + 1, index)))
            top = None
    if top is not None:
        found.append((top, None, range(top + 1, len(lines))))
    return found


def fenced(lines):
    """Line indices that sit inside a code fence, the fence lines included."""
    inside = set()
    for opened, closed, interior in fences(lines):
        inside.add(opened)
        inside.update(interior)
        if closed is not None:
            inside.add(closed)
    return inside


# A label written into the rule itself (`#### [Reply needed] … ####`) -- the
# other lapse the orchestrator has produced. Outside a fence the remaining plain
# rule is still found and reported as a frame without its label; inside one,
# this is what says the fence holds a screen rather than an example.
TITLED_RULES = tuple(
    re.compile(r"^\s*" + mark + r"{4,}\s*\*{0,2}\[\s*(" + "|".join(labels)
               + r")\s*[|\]]")
    for mark, labels in ((r"#", SCREEN_LABELS), (r"\+", NARRATION_LABELS)))


def _labelled_frame_in(lines, interior):
    """Whether ``interior`` holds a frame that carries its layer's label.

    Either a rule followed by the label on the next line with text, or a rule
    with the label written into it.
    """
    if any(titled.match(lines[index])
           for index in interior for titled in TITLED_RULES):
        return True
    pairs = ((SCREEN_RULE, SCREEN_LABEL), (NARRATION_RULE, NARRATION_LABEL))
    for position, index in enumerate(interior):
        for rule, label_re in pairs:
            if not rule.match(lines[index]):
                continue
            after = next((lines[i] for i in interior[position + 1:]
                          if lines[i].strip()), "")
            if label_re.match(after):
                return True
    return False


def screens_in_fences(lines):
    """Line indices of the fences that hold a screen rather than an example.

    **A fence holding a frame that opens with its label is a screen put in a
    fence**, not a quotation. The orchestrator can produce that shape by
    copying a sample out of ``references/gates.md`` -- where samples sit in
    fences so that they are not drawn -- fence and all. Read as a quotation,
    the screen would be neither recorded nor checked, and the hook would let it
    through without a word.

    The label is what tells the two apart, because it names an act asked of the
    person, which an example does not ask. The cost falls on an explanation of
    the convention given inside a run: a sample quoted there with its label is
    sent back too, and quoting it without the label lets it through.
    """
    inside = set()
    for opened, closed, interior in fences(lines):
        if _labelled_frame_in(lines, interior):
            inside.update(interior)
    return inside


def quoted(lines):
    """Line indices inside a code fence that quotes an example.

    A response may quote a frame as an example -- the orchestrator explaining
    the convention, a design discussion pasting a screen -- and a quoted frame
    is not a screen. Fences are the only marker that says so, **except around
    a frame that carries its label** (``screens_in_fences``): that one is a
    screen in the wrong place, and is read as one so that it is recorded and
    sent back for the fence.
    """
    return fenced(lines) - screens_in_fences(lines)


def frames(text):
    """The screen frames ``text`` holds, in the order they open.

    Returns ``Frame(kind, opened, closed, label, label_line, body, in_fence)``
    with 1-based line numbers; ``kind`` is ``screen`` (a presentation for the
    person) or ``narration``; ``closed`` is None for a frame whose closing rule
    never came, ``label`` is None for a frame that opened without one, and
    ``in_fence`` says the frame was put inside a code fence (``quoted``).

    **Rules of one kind pair up in order** -- first with second, third with
    fourth -- and the two kinds are paired independently of each other. An odd
    rule left over is an unclosed frame, which is the state a reader cannot see
    the end of. Pairing per kind rather than by nesting is what keeps a
    narration block quoted inside a presentation from swallowing it.
    """
    lines = text.splitlines()
    skip = quoted(lines)
    in_fence = screens_in_fences(lines)
    found = []
    for kind, rule, label_re in (("screen", SCREEN_RULE, SCREEN_LABEL),
                                 ("narration", NARRATION_RULE, NARRATION_LABEL)):
        at = [i for i, line in enumerate(lines)
              if i not in skip and rule.match(line)]
        for position in range(0, len(at), 2):
            top = at[position]
            bottom = at[position + 1] if position + 1 < len(at) else None
            body = [(i + 1, lines[i])
                    for i in range(top + 1, bottom if bottom is not None
                                   else len(lines))]
            label = label_line = None
            for number, line in body:
                if not line.strip():
                    continue
                # The label is the first thing inside the frame or it is not
                # there: a label further down would leave the opening rule
                # standing over unlabelled text, which is the lapse this reports.
                match = label_re.match(line)
                if match:
                    label, label_line = match.group(1), number
                break
            found.append(Frame(kind, top + 1,
                               bottom + 1 if bottom is not None else None,
                               label, label_line, body, top in in_fence))
    found.sort(key=lambda frame: frame.opened)
    return found


def rewrites_in(body):
    """The markdown rewrites ``body`` holds, as ``(number, line, Rewrite)``.

    ``body`` is a frame's ``(number, line)`` pairs -- the lines **inside** one
    screen. Only those are checked: outside a frame the orchestrator is writing
    ordinary prose, where a `##` heading is exactly what it should be.

    A form whose ``needs_text_above`` is set only fires when the line before it
    holds text, because that is when markdown reads the pair as a heading. The
    line before is taken from ``body`` itself, so the frame's opening rule --
    which is not part of ``body`` -- cannot stand in for it.
    """
    previous_has_text = False
    for number, line in body:
        for rewrite in REWRITES:
            if rewrite.needs_text_above and not previous_has_text:
                continue
            if rewrite.pattern.match(line):
                yield number, line, rewrite
        previous_has_text = bool(line.strip())
