#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The usage declaration read one way: the values, and the reasons this run gave.

A usage item may be written in either of two forms:

    modified: false                     # the value alone
    modified:                           # the value with this run's reason
      value: false
      reason: >
        this run fetches the released tarball and builds it as it is

The second form keeps the reason a run chose a value apart from the general
explanation of what the item means. Written in the file's line comments, mixed
into the same block as that explanation, neither a reader nor a script could
tell which half is the shipped explanation and which half is this run's
judgement. Both forms are read.

**Every reader of a usage value goes through here.** Reading ``usage[item]``
or ``usage.get(item)`` directly is wrong, because the two forms differ in
*type*: against the second form a direct read
returns a dict where a value is expected, every comparison silently comes out
false, and nothing fails. ``usage.get("modified") is True`` would then read a
modified source as unmodified and the assessment would drop obligations --
the failure runs toward less duty, and no check downstream can catch it.

A mapping that carries no ``value`` key is refused rather than read as absent:
an absent value is taken as the heavier reading by the stages that consume it,
but a malformed one is a defect in the file, and reading it as absent would
hide the defect behind a plausible answer (fail closed).

Importable: ``value_of(usage, item)`` / ``reason_of(usage, item)`` /
``values(usage)`` / ``reasons(usage)`` / ``is_unknown(value)``, and for the stage 1 choice screens
``derive(answers, choices)`` (below).

Standard library only (runs with the container python3); reads only. The
command line, which prints what to write for one answer, needs PyYAML only
when it is given the declaration to read earlier answers from.
"""

#: Keys a usage item's mapping form may carry. Anything else is a defect in the
#: file -- the schema refuses it too, and this refusal is the same answer given
#: by a tool that runs before validation (the run-up's readers).
_ITEM_KEYS = {"value", "reason"}


#: Values an earlier version's stage 1 screen wrote and this one does not take.
#: They answered a different question, so no value of this version stands for
#: them: the declaration is refused and the screen is asked again.
_ASKED_AGAIN = {
    ("distribution", "internal"): "where-copies-go",
}


class UsageError(ValueError):
    """A usage item is in neither form, or holds a value to be asked again."""


def _is_item_mapping(raw):
    """Is this the value-with-reason form?

    A declared value is never a mapping: the schema's value types are booleans,
    the four enumerations, and the ``unknown-`` strings. So the type alone
    separates the two forms, with no marker key to keep in step.
    """
    return isinstance(raw, dict)


def value_of(usage, item):
    """The declared value of one item, whichever form it was written in.

    Returns ``None`` when the item is not declared at all -- the same answer as
    a missing key, because "not declared" is what the stages branch on.
    """
    raw = (usage or {}).get(item)
    if not _is_item_mapping(raw):
        return _taken(item, raw)
    unknown = set(raw) - _ITEM_KEYS
    if unknown:
        raise UsageError(
            f"usage item {item!r} carries {sorted(unknown)!r}, which is neither "
            f"'value' nor 'reason'")
    if "value" not in raw:
        raise UsageError(
            f"usage item {item!r} is written as a mapping but carries no "
            f"'value', so the declaration says nothing about it")
    return _taken(item, raw["value"])


def _taken(item, value):
    """The value, unless it is one whose screen has to be asked again."""
    screen = _ASKED_AGAIN.get((item, value)) if isinstance(value, str) else None
    if screen:
        raise UsageError(
            f"usage item {item!r} holds {value!r}, which this version does not "
            f"take -- go back to stage 1 scope, put the choice screen "
            f"{screen!r} up again, and write what its answer gives")
    return value


def is_unknown(value):
    """Whether a declared value is scope's ``unknown-...`` record.

    The person considered the item and recorded that they do not know, which
    is not a "no": every stage weighs it like an undeclared item, towards the
    reading under which more obligations apply.
    """
    return isinstance(value, str) and value.startswith("unknown-")


def reason_of(usage, item):
    """This run's reason for that value, or ``None`` when none was written.

    The reason is optional in both forms. ``None`` means the file does not say
    why -- it never means the item has no reason to give.
    """
    raw = (usage or {}).get(item)
    if not _is_item_mapping(raw):
        return None
    value_of(usage, item)  # same refusal, so a malformed item cannot slip in
    reason = raw.get("reason")
    return reason.strip() if isinstance(reason, str) else reason


def values(usage):
    """Every declared item as ``{item: value}``, both forms flattened."""
    return {item: value_of(usage, item) for item in (usage or {})}


def reasons(usage):
    """Only the items that carry a reason, as ``{item: reason}``."""
    out = {}
    for item in (usage or {}):
        reason = reason_of(usage, item)
        if reason is not None:
            out[item] = reason
    return out


# ---------------------------------------------------------------------------
# The values derived from the answers on the choice screens
#
# The stage 1 gate asks how the component is used on a few screens of numbered
# choices rather than one item at a time. What each answer leads to is a table,
# and the table is data: the scope skill's ``references/usage-choices.json``
# carries the words on each screen and the values each choice derives, so the
# screen and the value cannot be changed one without the other. Deriving here
# rather than in the orchestrator's prose is what keeps an LLM from being the
# thing that maps "choice 2" to ``static-link``: the orchestrator
# writes what this prints, and the exit hook re-derives it to check the file.
#
# The answers live in the declaration's top-level ``usage-answers`` as choice
# *keys*, one list per screen. The stages that read values read ``usage`` only
# and never ``usage-answers``, so the shape of what they read is unchanged.
# ---------------------------------------------------------------------------

#: The top-level key that holds the answers. Not inside ``usage``: everything
#: there is read as an item by ``values()``.
ANSWERS_KEY = "usage-answers"


class AnswerError(ValueError):
    """The answers are not ones the choice screens can give (fail closed)."""


def load_choices(path):
    """The choice screens, read from ``usage-choices.json``."""
    import json
    from pathlib import Path
    return json.loads(Path(path).read_text(encoding="utf-8"))


def screen_of(choices, key):
    """One screen by its key; a key no screen has is refused."""
    for screen in choices.get("screens", []):
        if screen.get("key") == key:
            return screen
    raise AnswerError(f"there is no choice screen {key!r}")


def choice_lines(screen):
    """The question and the numbered choices, as they go on screen.

    A screen may carry an ``explanation``, a paragraph printed between the
    question and the choices. render_scope.py prints these lines and the hooks
    look for them (gate_screen.py, check_screen_vs_scope.py), so they are put
    together here once.
    """
    out = [screen["question"], ""]
    if screen.get("explanation"):
        out += [*screen["explanation"], ""]
    for number, choice in enumerate(screen["choices"], start=1):
        head = f"  {number}. "
        out.append(head + choice["lines"][0])
        out += [" " * len(head) + line for line in choice["lines"][1:]]
    return out


def number_of(screen, key):
    """The number a choice carries on screen: its place in the list, from 1."""
    for index, choice in enumerate(screen["choices"], start=1):
        if choice["key"] == key:
            return index
    raise AnswerError(f"the screen {screen['key']!r} has no choice {key!r}")


def keys_for_numbers(choices, screen_key, numbers):
    """The choice keys for the numbers a person replied with.

    The person answers with numbers because that is what the screen shows; the
    declaration keeps keys because a number changes meaning when the list is
    reordered. This is the one place that turns one into the other.
    """
    screen = screen_of(choices, screen_key)
    out = []
    for number in numbers:
        if not 1 <= number <= len(screen["choices"]):
            raise AnswerError(
                f"the screen {screen_key!r} has choices 1 to "
                f"{len(screen['choices'])}, not {number}")
        key = screen["choices"][number - 1]["key"]
        if key not in out:
            out.append(key)
    return out


def _numbers_said(numbers):
    if len(numbers) == 1:
        return f"choice {numbers[0]}"
    head = ", ".join(str(n) for n in numbers[:-1])
    return f"choices {head} and {numbers[-1]}"


def _check_answer(screen, picked):
    if not isinstance(picked, list) or not picked:
        raise AnswerError(f"the answer to {screen['key']!r} is not a list of "
                          f"choice keys")
    by_key = {choice["key"]: choice for choice in screen["choices"]}
    for key in picked:
        if key not in by_key:
            raise AnswerError(f"the screen {screen['key']!r} has no choice "
                              f"{key!r}")
    if len(set(picked)) != len(picked):
        raise AnswerError(f"the answer to {screen['key']!r} names a choice twice")
    if screen.get("pick") == "one" and len(picked) != 1:
        raise AnswerError(f"the screen {screen['key']!r} takes one choice, and "
                          f"{len(picked)} were given")
    alone = [key for key in picked if by_key[key].get("alone")]
    if alone and len(picked) > 1:
        raise AnswerError(f"on the screen {screen['key']!r}, {alone[0]!r} is "
                          f"chosen alone")
    return by_key


def derive(answers, choices):
    """The usage values the answers lead to.

    ``answers`` is ``{screen key: [choice key, ...]}`` -- the declaration's
    ``usage-answers``, or the part of it answered so far. Returns a dict:

    ``values``        ``{item: value}`` for every item an answer decided
    ``reasons``       ``{item: reason}``, the line written beside each value
    ``screens``       ``{item: screen key}``, which answer decided it
    ``item-by-item``  the items an answer sent to the item-by-item form
    ``waiting``       the screen still to be answered before an item can be
                      derived (the follow-up screen), or ``None``

    An item neither decided nor sent item by item is not mentioned: its screen
    has not been answered yet. Answers the screens cannot give -- an unknown
    key, two choices where one is taken, a lone choice combined with others, a
    follow-up answered without the answer that leads to it -- are refused,
    because reading them as something would put a value nobody chose into the
    file.
    """
    answers = answers or {}
    if not isinstance(answers, dict):
        raise AnswerError(f"{ANSWERS_KEY} is not a mapping of screen to answers")
    out = {"values": {}, "reasons": {}, "screens": {}, "item-by-item": [],
           "waiting": None}
    unknown_value = choices["unknown-value"]
    template = choices["reason"]

    for screen_key in answers:
        screen_of(choices, screen_key)          # refuses a screen nobody has

    for screen in choices["screens"]:
        picked = answers.get(screen["key"])
        after = screen.get("after")
        if after:
            led_here = answers.get(after["screen"]) == [after["choice"]]
            if picked is not None and not led_here:
                raise AnswerError(
                    f"the screen {screen['key']!r} is answered, but it is shown "
                    f"only after choice {after['choice']!r} on "
                    f"{after['screen']!r}")
            if led_here and picked is None:
                out["waiting"] = screen["key"]
        if picked is None:
            continue
        by_key = _check_answer(screen, picked)
        numbers = sorted(number_of(screen, key) for key in picked)
        reason = template.format(choices=_numbers_said(numbers),
                                 title=screen["title"])

        def decide(item, value):
            out["values"][item] = value
            out["reasons"][item] = reason
            out["screens"][item] = screen["key"]

        lone = by_key[picked[0]] if len(picked) == 1 else {}
        if "item-by-item" in lone:
            for item in lone["item-by-item"]:
                out["values"].pop(item, None)
                out["reasons"].pop(item, None)
                out["screens"].pop(item, None)
                if item not in out["item-by-item"]:
                    out["item-by-item"].append(item)
            continue
        if "unknown" in lone:
            for item in lone["unknown"]:
                decide(item, unknown_value)
            continue
        if screen.get("pick") == "many":
            for item, rules in screen["rules"].items():
                for rule in rules:
                    if rule.get("otherwise") or set(rule["if-any"]) & set(picked):
                        decide(item, rule["value"])
                        break
            continue
        for item, value in lone.get("sets", {}).items():
            decide(item, value)
    return out


def written_lines(item, value, reason):
    """The lines a derived item is written as, comments aside.

    The value-with-reason form (the module docstring), at the two indentations
    the declaration uses for ``usage``. The exit hook holds the written lines
    against these, so they are spelled here once.
    """
    if isinstance(value, bool):
        value = "true" if value else "false"
    return [f"  {item}:", f"    value: {value}", f"    reason: {reason}"]


def answer_line(screen_key, picked):
    """The ``usage-answers`` line for one screen, comments aside."""
    return f"  {screen_key}: [{', '.join(picked)}]"


def _main(argv=None):
    """Print what to write for one answer: the answer line and the values.

    ``scope_usage.py --choices <usage-choices.json> --screen <key>
    --numbers 1,4 [--answers <distribution-scope.yaml>]`` prints the
    ``usage-answers`` line and, for each item the answer decides, the lines
    under ``usage``. ``--answers`` reads the answers already in the
    declaration, which the follow-up screen needs (its values depend on the
    answer before it). Exit 0 = printed; 1 = the answers are refused; 2 =
    usage error.
    """
    import argparse
    import sys
    ap = argparse.ArgumentParser(description=_main.__doc__.splitlines()[0])
    ap.add_argument("--choices", required=True)
    ap.add_argument("--screen", required=True)
    ap.add_argument("--numbers", required=True,
                    help="the numbers the person replied with, e.g. 1,4")
    ap.add_argument("--answers",
                    help="the declaration, for the answers already given")
    args = ap.parse_args(argv)
    try:
        numbers = [int(n) for n in args.numbers.replace(" ", "").split(",") if n]
    except ValueError:
        ap.error("--numbers takes numbers separated by commas")
    try:
        choices = load_choices(args.choices)
        earlier = {}
        if args.answers:
            try:
                import yaml
            except ImportError:
                sys.stderr.write("scope_usage: PyYAML is needed to read the "
                                 "answers already in the declaration\n")
                return 2
            from pathlib import Path
            scope = yaml.safe_load(Path(args.answers).read_text(
                encoding="utf-8")) or {}
            earlier = dict(scope.get(ANSWERS_KEY) or {})
        picked = keys_for_numbers(choices, args.screen, numbers)
        earlier[args.screen] = picked
        derived = derive(earlier, choices)
    except AnswerError as error:
        sys.stderr.write(f"scope_usage: {error} -- fail closed\n")
        return 1
    print(f"{ANSWERS_KEY}:")
    print(answer_line(args.screen, picked))
    decided = [item for item, screen in derived["screens"].items()
               if screen == args.screen]
    if decided:
        print("usage:")
        for item in decided:
            print("\n".join(written_lines(item, derived["values"][item],
                                          derived["reasons"][item])))
    asked = [item for item in derived["item-by-item"]
             if item in _items_of(choices, args.screen)]
    if asked:
        print(f"# asked item by item: {', '.join(asked)}")
    if derived["waiting"]:
        print(f"# next: the screen {derived['waiting']}")
    return 0


def _items_of(choices, screen_key):
    screen = screen_of(choices, screen_key)
    items = set(screen.get("rules", {}))
    for choice in screen["choices"]:
        items |= set(choice.get("sets", {}))
        items |= set(choice.get("item-by-item", []))
        items |= set(choice.get("unknown", []))
    return items


if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv[1:]))
