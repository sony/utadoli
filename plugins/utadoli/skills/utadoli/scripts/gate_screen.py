#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The screens that ask a person to decide, and how a hook tells a tool's from
one the orchestrator composed.

**Why this exists.** A screen framed [Confirm], [Approve] or [Reply needed]
asks the person to decide, and the person reads its numbered choices as the
ways the tool was built to go on. When the orchestrator composes such a screen
itself, it can offer a way the set has no path for, and it does so where the
guide has no way forward. So the question and the choices of every such screen are kept in
one table, ``references/gate-screens.json``, a tool prints them
(``render_gate_screen.py``), and both the display hook and the exit hook
judge a framed screen with the one function here, ``judge``.

**What the table holds**, per screen: its label, the lines it opens on
before the question when the screen has something to say that is the same on
every run (``lead``: printed at the top of the block, so the orchestrator does
not compose it, and so does not add this tool's design reasons to it), the
question, and either
numbered choices -- each with the way the run goes on after it (``then``, a
word of the table's ``then`` vocabulary) -- or, for a screen answered by a
value rather than a number, the shape of the answer. A screen may also hold
``candidates``: its first choices are then licenses the caller reads from the
run (stage 7's question about one file), one each, and their AND and their OR
when there are two or more (``choices_of``); the judge reads them back off the
block and holds it to exactly what they print. A screen may instead hold
``offers``: its choices are then the ways the run's plan lets that screen
change -- one per option the plan offers, worded by the option's kind
(``offers.kinds``) -- placed after the screen's first ``offers.after`` choices,
and closed by the notes of the kinds shown. Such a screen may take several
numbers (``pick: any``), except a choice that must be chosen alone and two
offers that change one row. Values that change per run are
placeholders (``{approver}``), and their values are read from the run's records
by ``gate_values.py`` -- never passed in as text, because what sits between the
dotted rules is not a model's writing. The printed part is a block whose
opening rule carries ``gate/<key>`` (``screen_block``), so the screen names
which screen it is without a word of the person's text, and the orchestrator
writes the rest of the frame -- the explanation, the evidence -- in the
person's language around it.

**How a framed screen is judged** (``judge``). A frame whose label is not a
deciding one is not judged: telling and stopping are not asking. A deciding
frame passes when one of these holds:

1. It holds exactly one ``gate/`` block, the table has that key, the label is
   the table's, and the block's lines are the table's lines, a placeholder
   matching any non-empty text.
2. It is one of the two other kinds of screen a tool already prints whole: a
   stage 1 usage screen (its question and choices are a screen of the scope
   skill's ``usage-choices.json``, line for line) or a signing screen (every
   numbered answer is a row of ``signing-sentences.md``).

Anything else framed with a deciding label is a screen the orchestrator
composed. Nothing here reads the run's records: the display hook has none in
hand and must decide in the time a batch is held, and the two hooks judge with
the same function so they cannot disagree about one frame. The exit hook adds
the check that needs the run: it builds each block's values again from the
run's records (``gate_values.check_shown``) and sends the turn back when one
differs from what the block shows.

Stdlib only, no I/O beyond reading the set's own tables.
"""
import json
import re
from collections import namedtuple
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "references" / "gate-screens.json"
USAGE = HERE.parent.parent / "utadoli-scope" / "references" / "usage-choices.json"
SIGNING = HERE.parent / "references" / "signing-sentences.md"

DECIDING = ("Confirm", "Approve", "Reply needed")
BLOCK_PREFIX = "gate/"
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_-]*)\}")
NUMBERED = re.compile(r"^\s*(\d+)\.\s+(.*\S)\s*$")

Verdict = namedtuple("Verdict", "passes key why")


class GateError(Exception):
    """A screen key the table does not hold, a value it needs and was not
    given, or an answer the screen does not take."""


def load(path=TABLE):
    table = json.loads(Path(path).read_text(encoding="utf-8"))
    table["by-key"] = {screen["key"]: screen for screen in table["screens"]}
    return table


def screen_of(table, key):
    try:
        return table["by-key"][key]
    except KeyError:
        raise GateError(f"the table of gate screens has no screen {key!r}") from None


_OPERATOR = re.compile(r"\s(AND|OR)\s", re.IGNORECASE)


def _grouped(expression):
    """``expression`` as one operand of a longer AND or OR: in parentheses
    when it joins licenses itself and is not already one group, so ``A OR B``
    joined with ``C`` reads ``(A OR B) AND C``, never ``A OR B AND C``."""
    if not _OPERATOR.search(expression):
        return expression
    if expression.startswith("(") and expression.endswith(")"):
        depth = 0
        for at, char in enumerate(expression):
            depth += {"(": 1, ")": -1}.get(char, 0)
            if depth == 0 and at < len(expression) - 1:
                break
        else:
            return expression
    return f"({expression})"


def joined(candidates, operator):
    """Every candidate joined by ``operator`` (``AND`` or ``OR``)."""
    return f" {operator} ".join(_grouped(c) for c in candidates)


def _offer_choices(screen, offers):
    """The choices ``offers`` make on a screen with ``offers``: each offer is a
    dict with ``kind`` (a key of ``offers.kinds``), ``values`` (its
    placeholders, read from the run) and ``row`` (what it changes: two offers
    of one row cannot be chosen together), and may carry ``choose`` (the
    ``ROW=OPTION`` the stage's tool takes) or ``back_to`` (the screen it goes
    back to)."""
    kinds = screen["offers"]["kinds"]
    out = []
    for at, offer in enumerate(offers or [], start=1):
        kind = kinds.get(offer.get("kind"))
        if kind is None:
            raise GateError(f"the screen {screen['key']!r} has no kind of offer "
                            f"{offer.get('kind')!r}")
        values = offer.get("values") or {}
        lines = [fill(line, values, screen["key"]) for line in kind["lines"]]
        choice = {"key": offer["kind"], "then": kind["then"],
                  "lines": lines, "row": offer.get("row"),
                  "kind": offer["kind"], "values": dict(values)}
        for extra in ("choose", "back_to"):
            if offer.get(extra):
                choice[extra] = offer[extra]
        if kind.get("stage"):
            choice["stage"] = kind["stage"]
        if kind.get("alone"):
            choice["alone"] = True
        out.append(choice)
    return out


def notes_of(screen, offers):
    """The lines that close a screen with ``offers``: the notes of the kinds
    shown, in the table's order of kinds, each once."""
    if not screen.get("offers") or not offers:
        return []
    shown = {offer.get("kind") for offer in offers}
    out = []
    for name, kind in screen["offers"]["kinds"].items():
        for line in (kind.get("note") or []) if name in shown else []:
            if line not in out:
                out.append(line)
    return out


def choices_of(screen, candidates=None, offers=None):
    """The numbered choices of ``screen``, in order, each a dict with ``key``,
    ``then`` and ``lines`` -- and, for a choice that names an expression,
    ``expression``.

    Most screens list their choices in the table. A screen with
    ``candidates`` (stage 7's question about one file) puts the licenses the
    run recorded for the file first, one choice each, and, when there are two
    or more, one choice that joins them all with AND and one that joins them
    all with OR; the table's own choices follow. A screen with ``offers``
    puts the ways the run's plan offers after its first ``offers.after``
    choices (``_offer_choices``). The candidates and the offers are given by
    the caller, so this module stays free of the run's records."""
    if screen.get("offers"):
        fixed = list(screen.get("choices") or [])
        cut = screen["offers"].get("after", 0)
        return fixed[:cut] + _offer_choices(screen, offers) + fixed[cut:]
    spec = screen.get("candidates")
    if not spec:
        return list(screen.get("choices") or [])
    candidates = list(candidates or [])
    if len(set(candidates)) != len(candidates):
        raise GateError(f"the screen {screen['key']!r} was given a candidate twice")
    for candidate in candidates:
        if (not candidate.strip() or "\n" in candidate or "{" in candidate
                or "}" in candidate):
            raise GateError(f"the candidate {candidate!r} is not one line of a "
                            f"license expression")
    made = [("license-" + str(at), spec["each"], candidate, "candidate")
            for at, candidate in enumerate(candidates, start=1)]
    if len(candidates) >= 2:
        made += [("all-and", spec["all-and"], joined(candidates, "AND"), "expression"),
                 ("all-or", spec["all-or"], joined(candidates, "OR"), "expression")]
    out = []
    for key, part, expression, slot in made:
        out.append({"key": key, "then": part["then"], "expression": expression,
                    "lines": [line.replace("{" + slot + "}", expression)
                              for line in part["lines"]]})
    return out + list(screen.get("choices") or [])


def head_of(screen):
    """The lines a screen opens on before its question (``lead``), with the
    blank line below them, or nothing for a screen without them."""
    lead = list(screen.get("lead") or [])
    return lead + [""] if lead else []


def first_choice_at(screen):
    """The index of the block's first numbered line."""
    return len(head_of(screen)) + len(screen["question"]) + 1


def lines_of(screen, candidates=None, offers=None):
    """The lines inside the block, before any placeholder of the question is
    filled: the lead and a blank line (a screen with ``lead``), the question, a
    blank line, then the numbered choices or the answer's shape -- and, on a
    screen with ``offers``, a blank line and the notes of the kinds shown."""
    out = head_of(screen) + list(screen["question"]) + [""]
    choices = choices_of(screen, candidates, offers)
    if choices:
        for number, choice in enumerate(choices, start=1):
            head = f"  {number}. "
            out.append(head + choice["lines"][0])
            out += [" " * len(head) + line for line in choice["lines"][1:]]
    elif not screen.get("offers"):
        out += list(screen["answer"]["lines"])
    notes = notes_of(screen, offers)
    if notes:
        out += [""] + ["  " + line for line in notes]
    return out


def fill(line, values, key):
    def value(match):
        name = match.group(1)
        got = values.get(name)
        if got is None or str(got).strip() == "":
            raise GateError(f"the screen {key!r} needs a value for {{{name}}}, "
                            f"read from the run (gate_values.py)")
        if "\n" in str(got):
            raise GateError(f"the value for {{{name}}} has to be one line")
        return str(got)
    return PLACEHOLDER.sub(value, line)


def render(table, key, values=None, candidates=None, offers=None):
    """The block as it goes on screen: the opening rule with ``gate/<key>``,
    the filled lines, the closing rule. ``candidates`` are the licenses a
    screen with ``candidates`` offers one by one, and ``offers`` the ways the
    plan offers on a screen with ``offers`` (``choices_of``)."""
    import screen_block
    screen = screen_of(table, key)
    values = values or {}
    if screen.get("offers"):
        # The offers' lines are filled from their own values already, and may
        # carry upstream text (a notice): fill the screen's own lines first,
        # so nothing in an offer is read as a placeholder.
        own = dict(screen,
                   lead=[fill(line, values, key) for line in screen.get("lead") or []],
                   question=[fill(line, values, key) for line in screen["question"]],
                   choices=[dict(c, lines=[fill(line, values, key) for line in c["lines"]])
                            for c in screen.get("choices") or []])
        body = lines_of(own, None, offers)
    else:
        body = [fill(line, values, key)
                for line in lines_of(screen, candidates, offers)]
    return "\n".join([screen_block.opening_rule(BLOCK_PREFIX + key), *body,
                      screen_block.closing_rule()]) + "\n"


def after(table, key, number, candidates=None):
    """What follows answer ``number`` on screen ``key``: the choice's key, its
    ``then`` word, what that word tells the orchestrator to do, and the
    expression the choice names (``None`` for a choice that names none).
    A screen with ``candidates`` numbers its choices by them, so it needs the
    same candidates it was printed with."""
    screen = screen_of(table, key)
    if screen.get("offers"):
        raise GateError(f"the screen {key!r} numbers the plan's offers; "
                        f"look its answer up with after_many")
    choices = choices_of(screen, candidates)
    if not choices:
        raise GateError(f"the screen {key!r} is answered with a value, not a "
                        f"number; what follows is: "
                        f"{table['then'][screen['answer']['then']]['says']}")
    if not 1 <= number <= len(choices):
        raise GateError(f"the screen {key!r} has choices 1 to {len(choices)}; "
                        f"{number} is not one of them")
    choice = choices[number - 1]
    word = choice["then"]
    return choice["key"], word, table["then"][word], choice.get("expression")


def after_many(table, key, numbers, offers):
    """What follows the answer ``numbers`` on a screen with ``offers``, given
    the offers it was printed with: one ``(choice, then word, then)`` per
    number, in the order given. Refuses a number the screen does not have,
    one given twice, two numbers on a screen that takes one, a choice that
    must be chosen alone beside another, and two offers that change one
    row -- each in one sentence the orchestrator can say to the person."""
    screen = screen_of(table, key)
    choices = choices_of(screen, None, offers)
    numbers = list(numbers)
    if not numbers:
        raise GateError(f"the screen {key!r} needs the number the person gave")
    for number in numbers:
        if not 1 <= number <= len(choices):
            raise GateError(f"the screen {key!r} has choices 1 to "
                            f"{len(choices)}; {number} is not one of them")
    if len(set(numbers)) != len(numbers):
        raise GateError(f"a number was given twice: {numbers}")
    if len(numbers) > 1:
        if screen["offers"].get("pick") != "any":
            raise GateError(f"the screen {key!r} takes one number; "
                            f"{len(numbers)} were given")
        alone = [n for n in numbers if choices[n - 1].get("alone")
                 or "row" not in choices[n - 1]]
        if alone:
            raise GateError(f"{alone[0]} is chosen alone, not together with "
                            f"another number")
        rows = {}
        for number in numbers:
            row = choices[number - 1].get("row")
            if row in rows:
                raise GateError(f"{rows[row]} and {number} change the same "
                                f"thing; only one of them can be chosen")
            rows[row] = number
    out = []
    for number in numbers:
        choice = choices[number - 1]
        out.append((choice, choice["then"], table["then"][choice["then"]]))
    return out


def _line_pattern(line):
    parts, at = [], 0
    for match in PLACEHOLDER.finditer(line):
        parts.append(re.escape(line[at:match.start()]))
        parts.append(r"(?P<" + match.group(1).replace("-", "_") + r">\S.*?)")
        at = match.end()
    parts.append(re.escape(line[at:]))
    return re.compile("^" + "".join(parts) + "$")


def match_block(table, key, block_lines):
    """The placeholder values the block's lines carry, or ``None`` when the
    lines are not the table's for ``key``. ``block_lines`` are the lines
    between the two rules."""
    screen = table["by-key"].get(key)
    if screen is None:
        return None
    shown = [line.rstrip() for line in block_lines]
    while shown and not shown[-1]:
        shown.pop()
    if screen.get("offers"):
        return _match_offers(screen, shown)
    if not screen.get("candidates"):
        return _match_lines(lines_of(screen), shown)
    # The candidates are read back off the numbered lines, and the block must
    # then be exactly what those candidates print: an AND or an OR choice that
    # leaves one of them out, or a candidate edited after printing, does not
    # match.
    first = first_choice_at(screen)
    each = len(screen["candidates"]["each"]["lines"])
    candidates = []
    while True:
        try:
            wanted = lines_of(screen, candidates)
        except GateError:
            return None
        values = _match_lines(wanted, shown)
        if values is not None:
            values["candidates"] = list(candidates)
            return values
        at = first + len(candidates) * each
        found = (re.match(r"^  " + str(len(candidates) + 1) + r"\. (\S.*)$", shown[at])
                 if at < len(shown) else None)
        if not found:
            return None
        candidates.append(found.group(1))


def _match_offers(screen, shown):
    """The values a block of a screen with ``offers`` carries, with the
    offers read back off its numbered lines (``values["offers"]``: each
    ``{"kind", "values"}``), or ``None`` when the block is not what those
    offers print. Each numbered choice between the fixed ones is matched
    against the table's kinds; the whole block is then printed again from
    what was read and must be the same, so a choice edited, added by hand,
    renumbered, or a note left out does not match."""
    first = first_choice_at(screen)
    fixed = list(screen.get("choices") or [])
    cut = screen["offers"].get("after", 0)
    # Split the numbered part into choices: a choice is its numbered line and
    # the lines indented under it.
    choices, at = [], first
    while at < len(shown):
        found = re.match(r"^  (\d+)\. (.*)$", shown[at])
        if not found or int(found.group(1)) != len(choices) + 1:
            break
        indent = " " * (len(found.group(1)) + 4)
        lines = [found.group(2)]
        at += 1
        while at < len(shown) and shown[at].startswith(indent) \
                and not re.match(r"^  \d+\. ", shown[at]):
            lines.append(shown[at][len(indent):])
            at += 1
        choices.append(lines)
    middle = choices[cut:len(choices) - (len(fixed) - cut)]
    if len(choices) < len(fixed):
        return None
    offers = []
    for lines in middle:
        found = None
        for name, kind in screen["offers"]["kinds"].items():
            values = _match_lines(kind["lines"], lines)
            if values is not None:
                found = {"kind": name, "values": values}
                break
        if found is None:
            return None
        offers.append(found)
    try:
        wanted = lines_of(screen, None, offers)
    except GateError:
        return None
    values = _match_lines(wanted, shown)
    if values is None:
        return None
    values["offers"] = offers
    return values


def _match_lines(wanted, shown):
    if len(shown) != len(wanted):
        return None
    values = {}
    for want, got in zip(wanted, shown):
        if PLACEHOLDER.search(want):
            found = _line_pattern(want.rstrip()).match(got)
            if not found:
                return None
            values.update({k.replace("_", "-"): v for k, v in found.groupdict().items()})
        elif want.rstrip() != got:
            return None
    return values


def gate_blocks(text):
    """The ``gate/`` blocks in ``text``, as ``(key, lines between the rules)``."""
    import screen_block
    found = []
    for block_id, block in screen_block.parse(text)[0]:
        if not block_id.startswith(BLOCK_PREFIX):
            continue
        lines = block.splitlines()
        top = next(i for i, line in enumerate(lines)
                   if screen_block.OPENING.match(line.strip()))
        found.append((block_id[len(BLOCK_PREFIX):], lines[top + 1:-1]))
    return found


# --- the screens other tools print whole ------------------------------------

_usage_cache = {}
_signing_cache = {}


def usage_screens(path=USAGE):
    """Each usage screen's question and choices, as the lines
    ``render_scope.py --screen`` prints them (rstripped)."""
    if path not in _usage_cache:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {"screens": []}
        screens = []
        for screen in data.get("screens") or []:
            out = [screen["question"], ""]
            for number, choice in enumerate(screen["choices"], start=1):
                head = f"  {number}. "
                out.append(head + choice["lines"][0])
                out += [" " * len(head) + line for line in choice["lines"][1:]]
            screens.append([line.rstrip() for line in out])
        _usage_cache[path] = screens
    return _usage_cache[path]


def signing_rows(path=SIGNING):
    """The numbered rows of the signing sentences, as ``(is_answer, pattern)``
    over the text after a line's number, a placeholder matching any text.

    Two kinds of row are numbered on the signing screen: the answers
    (``answer.*``: ``1. **Sign now** = ...``) and the three things a signature
    vouches for (``substance.*``, whose sentence carries its own ``1.``). Both
    are the tool's sentences. Reading only the answers would turn the signing
    screen down as a whole, so the display hook would draw one line in its
    place and the person would never see what to sign."""
    if path not in _signing_cache:
        rows = []
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError:
            text = ""
        for line in text.splitlines():
            match = re.match(r"^\|\s*`([a-z][a-z.-]*)`\s*\|\s*(.*?)\s*\|", line)
            if not match:
                continue
            sentence = NUMBERED.match(match.group(2))
            if match.group(1).startswith("answer."):
                rows.append((True, _line_pattern(match.group(2))))
            elif sentence:
                rows.append((False, _line_pattern(sentence.group(2))))
        _signing_cache[path] = rows
    return _signing_cache[path]


def _holds_in_order(lines, wanted):
    """Whether ``wanted`` appears in ``lines`` as consecutive lines."""
    size = len(wanted)
    return any(lines[i:i + size] == wanted for i in range(len(lines) - size + 1))


def _is_usage_screen(lines):
    return any(_holds_in_order(lines, screen) for screen in usage_screens())


def _is_signing_screen(lines):
    """Whether every numbered line is a row of the signing sentences and at
    least one is an answer (a screen of numbered sentences alone asks
    nothing, and an answer of the orchestrator's own is not the tool's)."""
    numbered = [m.group(2) for m in map(NUMBERED.match, lines) if m]
    if not numbered:
        return False
    rows = signing_rows()
    kinds = []
    for text in numbered:
        kind = next((is_answer for is_answer, p in rows if p.match(text)), None)
        if kind is None:
            return False
        kinds.append(kind)
    return any(kinds)


# --- the judgement both hooks make ------------------------------------------

def judge(label, body_lines, table=None):
    """Whether one framed screen may be shown as it is.

    ``label`` is the frame's label (``screen_block.Frame.label``), and
    ``body_lines`` the lines between its two rules. Returns ``Verdict(passes,
    key, why)``: ``key`` names the table's screen (or ``usage``/``signing``)
    when one is recognised, and ``why`` says in one sentence what is wrong
    when it does not pass."""
    if label not in DECIDING:
        return Verdict(True, None, "")
    table = table or load()
    text = "\n".join(body_lines)
    blocks = gate_blocks(text)
    lines = [line.rstrip() for line in body_lines]
    if not blocks:
        if _is_usage_screen(lines):
            return Verdict(True, "usage", "")
        if _is_signing_screen(lines):
            return Verdict(True, "signing", "")
        return Verdict(False, None,
                       f"a [{label}] screen holds no gate/ block: its question "
                       f"and choices were not printed by render_gate_screen.py")
    if len(blocks) > 1:
        return Verdict(False, None,
                       f"a [{label}] screen holds {len(blocks)} gate/ blocks; "
                       f"a screen asks one thing")
    key, block_lines = blocks[0]
    screen = table["by-key"].get(key)
    if screen is None:
        return Verdict(False, key, f"the table of gate screens has no screen {key!r}")
    if screen["label"] != label:
        return Verdict(False, key,
                       f"the screen {key!r} is framed [{screen['label']}], "
                       f"not [{label}]")
    if match_block(table, key, block_lines) is None:
        return Verdict(False, key,
                       f"the gate/{key} block is not what render_gate_screen.py "
                       f"prints for it")
    return Verdict(True, key, "")


def values_on(body_lines, table=None):
    """The placeholder values the one ``gate/`` block in a frame carries, as
    ``(key, values)``, or ``(None, {})``. For the exit hook's check of a value
    against the run."""
    table = table or load()
    blocks = gate_blocks("\n".join(body_lines))
    if len(blocks) != 1:
        return None, {}
    key, lines = blocks[0]
    return key, (match_block(table, key, lines) or {})
