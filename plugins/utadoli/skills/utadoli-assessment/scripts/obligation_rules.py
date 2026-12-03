#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Read an OSLOC obligation atom with this tool's own rules, and say which action
it gets.

This module is the one place that knows how the two mapping tables are written
and how they are applied. The transform (``transform_assessment.py``, stage 8)
imports it to assign actions, and the orchestrator's run-up checks
(``check_atom_actions.py`` and ``check_attribute_actions.py``) import it to hold
the tables against the obligation database the run fetched. Both read the
tables from the same files, so there is no second copy of any rule to drift.

**The tables hold rules over OSLOC's vocabulary, never OSLOC's text.** An atom
such as a credit line can carry a quoted sentence or someone else's copyright
notice; a rule names only the verb, the object and an optional qualifier word,
and the atom is reduced to those words before any rule is tried (``normalize``).
A rule holding a double quotation mark is rejected, so a quoted string cannot
come back into the tables by accident.

The tables, both in the assessment skill's ``references/``:

  atom-actions.md       | verb | object | qualifier | action |
  attribute-actions.md  | attribute | action |

How an atom is read and how a rule matches is written out in
``atom-actions.md``; the functions below are that text in code, and the two
have to say the same thing.

Standard library only.
"""
import re
from dataclasses import dataclass
from pathlib import Path

# The actions a table row may give. disclose-on-network-use is not among them:
# it is what provide-source becomes under the network use case, decided by the
# transform from the context, never by a row.
ASSIGNABLE_ACTIONS = (
    "include-attribution",
    "provide-source",
    "provide-installation-information",
    "state-modifications",
    "same-license",
    "keep-notices-and-rights",
    "preserve-relink-and-debug",
    "do-not-misrepresent-origin",
    "manual-review",
)
# An attribute that says how an act is carried out rather than naming one.
MANNER = "manner"
# Where an atom no rule covers goes: to a person, with no action assigned.
FALLBACK_ACTION = "manual-review"

ANY = "*"
ATOM_HEADER = ("verb", "object", "qualifier", "action")
ATTRIBUTE_HEADER = ("attribute", "action")

_REFERENCES = Path(__file__).resolve().parents[1] / "references"
ATOM_TABLE = _REFERENCES / "atom-actions.md"
ATTRIBUTE_TABLE = _REFERENCES / "attribute-actions.md"

_CONNECTOR = r"(?:,|\bOR\b|\bAND\b|\bor\b|\band\b)"
# A run of quoted strings, with the commas and connectors between them, and one
# connector directly after the run: `"A" OR "B"`, `"A", "B", "C"`. What the run
# quoted is someone else's text; dropping the joiners with it keeps them from
# being left dangling in front of the next word.
_QUOTED_RUN = re.compile(
    r'"[^"]*"(?:\s*' + _CONNECTOR + r'?\s*"[^"]*")*(?:\s*' + _CONNECTOR + r')?')
_BRACKET = re.compile(r"\[[^\]]*\]")
_VERBATIM = re.compile(r"\bverbatim\b", re.IGNORECASE)
_TRAILING = {",", "OR", "AND", "or", "and"}
_VERB = re.compile(r"^[A-Za-z][A-Za-z-]*$")
# A word of an object or a qualifier: OSLOC's words, SPDX ids (GPL-3.0-only)
# and URLs.
_WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+'/:_-]*$")


class RuleError(ValueError):
    """A mapping table that cannot be used as it stands. Every problem found is
    listed, so one reading of the message is enough to fix the file."""

    def __init__(self, source, problems):
        self.source = str(source)
        self.problems = list(problems)
        super().__init__(
            f"{self.source}: {len(self.problems)} problem(s) in the mapping "
            "table -- " + "; ".join(self.problems))


@dataclass(frozen=True)
class Rule:
    verb: str
    object: str
    qualifier: str
    action: str
    line: int

    def label(self):
        """The rule as one line, the way the readable table and the reports
        name it: ``Provide | Source code | -``."""
        return " | ".join((self.verb, self.object or "(nothing)",
                           self.qualifier or "-"))


# -- reading an atom ------------------------------------------------------------

def normalize(atom):
    """The words of an atom with everything that is not OSLOC vocabulary removed.

    In order: every run of quoted strings (with its joiners, see _QUOTED_RUN),
    then anything from a quotation mark left unpaired to the end; every
    bracketed aside, and anything from an unclosed bracket to the end; the word
    Verbatim; and a comma or connector left at the end. Whitespace is collapsed.
    The result never holds a double quotation mark.
    """
    text = _QUOTED_RUN.sub(" ", atom)
    if '"' in text:
        text = text[:text.index('"')]
    text = _BRACKET.sub(" ", text)
    if "[" in text:
        text = text[:text.index("[")]
    text = _VERBATIM.sub(" ", text)
    words = [w for w in text.replace(",", " , ").split()]
    # Commas are kept as words only to be dropped where they dangle; inside the
    # atom they go back onto the word before them.
    while words and words[-1] in _TRAILING:
        words.pop()
    while len(words) > 1 and words[1] == ",":
        del words[1]
    out = []
    for word in words:
        if word == "," and out:
            out[-1] += ","
        elif word != ",":
            out.append(word)
    return " ".join(out)


def split_verb(normalized):
    """(verb, rest) of a normalized atom: the verb is the first word."""
    words = normalized.split(" ", 1)
    if not words or not words[0]:
        return "", ""
    return words[0], (words[1] if len(words) > 1 else "")


def _same_word(rule_word, atom_word, last):
    a, b = rule_word.lower(), atom_word.lower()
    if a == b:
        return True
    return last and (a + "s" == b or a == b + "s")


def _starts_with(words, prefix_words):
    if len(words) < len(prefix_words):
        return False
    last = len(prefix_words) - 1
    return all(_same_word(p, w, i == last)
               for i, (p, w) in enumerate(zip(prefix_words, words)))


def _contains(words, phrase_words):
    span = len(phrase_words)
    return any(all(p.lower() == w.lower()
                   for p, w in zip(phrase_words, words[i:i + span]))
               for i in range(len(words) - span + 1))


def rule_matches(rule, normalized):
    verb, rest = split_verb(normalized)
    if verb.lower() != rule.verb.lower():
        return False
    rest_words = rest.split()
    if rule.object == ANY:
        pass
    elif not rule.object:
        if rest_words:
            return False
    elif not _starts_with(rest_words, rule.object.split()):
        return False
    if rule.qualifier and not _contains(normalized.split(),
                                        rule.qualifier.split()):
        return False
    return True


def match(rules, atom):
    """The first rule that matches the atom, or None."""
    normalized = normalize(atom)
    for rule in rules:
        if rule_matches(rule, normalized):
            return rule
    return None


def action_for(rules, atom):
    """(action, rule) for one atom. With no matching rule the action is the
    fallback and the rule None -- the transform records that as no-row."""
    rule = match(rules, atom)
    return (rule.action if rule else FALLBACK_ACTION), rule


# -- reading the tables -----------------------------------------------------------

def _cells(line):
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip() for cell in body.split("|")]


def _table_rows(text, header):
    """(line number, cells) for every row of every table whose header row is
    ``header``, in file order. A table ends at the first line not starting with
    a pipe."""
    rows = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("|") and \
                tuple(c.lower() for c in _cells(line)) == header:
            i += 1
            if i < len(lines) and set(lines[i].replace("|", "").strip()) <= {"-", ":", " "}:
                i += 1
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append((i + 1, _cells(lines[i])))
                i += 1
            continue
        i += 1
    return rows


def _shadows(earlier, later):
    """Does ``earlier`` match every atom ``later`` could? Then ``later`` is
    never reached, which is a mistake in the table rather than a choice."""
    if earlier.verb.lower() != later.verb.lower():
        return False
    if earlier.qualifier and earlier.qualifier.lower() != later.qualifier.lower():
        return False
    if earlier.object == ANY:
        return True
    if later.object == ANY:
        return False
    if not earlier.object:
        return not later.object
    if not later.object:
        return False
    return _starts_with(later.object.split(), earlier.object.split())


def parse_rules_text(text, source="<text>"):
    """The atom rules, in order. Raises RuleError listing every problem."""
    rules, problems = [], []
    rows = _table_rows(text, ATOM_HEADER)
    if not rows:
        raise RuleError(source, ["no table with the header | verb | object | "
                                 "qualifier | action | -- nothing to apply"])
    for line, cells in rows:
        where = f"line {line}"
        if any('"' in cell for cell in cells):
            problems.append(f"{where}: holds a double quotation mark -- a rule "
                            "names OSLOC words, never quoted text")
            continue
        if len(cells) != len(ATOM_HEADER):
            problems.append(f"{where}: {len(cells)} cells, expected "
                            f"{len(ATOM_HEADER)}")
            continue
        verb, obj, qualifier, action = cells
        if not _VERB.match(verb):
            problems.append(f"{where}: the verb must be one word ({verb!r})")
        if obj != ANY and any(not _WORD.match(w) for w in obj.split()):
            problems.append(f"{where}: the object holds something other than "
                            f"words ({obj!r})")
        if ANY in obj.split() and obj != ANY:
            problems.append(f"{where}: {ANY} stands alone or not at all ({obj!r})")
        if any(not _WORD.match(w) for w in qualifier.split()):
            problems.append(f"{where}: the qualifier holds something other "
                            f"than words ({qualifier!r})")
        if action not in ASSIGNABLE_ACTIONS:
            problems.append(f"{where}: unknown action {action!r}")
        rules.append(Rule(verb, obj, qualifier, action, line))
    for i, later in enumerate(rules):
        for earlier in rules[:i]:
            if _shadows(earlier, later):
                problems.append(
                    f"line {later.line}: never reached -- the rule on line "
                    f"{earlier.line} ({earlier.label()}) takes every atom it "
                    "would")
                break
    if problems:
        raise RuleError(source, problems)
    return rules


def parse_rules(path=ATOM_TABLE):
    path = Path(path)
    return parse_rules_text(path.read_text(encoding="utf-8"), source=path)


def parse_attributes_text(text, source="<text>"):
    """attribute term -> action or ``manner``, exact terms. Raises RuleError."""
    table, problems = {}, []
    rows = _table_rows(text, ATTRIBUTE_HEADER)
    if not rows:
        raise RuleError(source, ["no table with the header | attribute | action "
                                 "| -- nothing to apply"])
    for line, cells in rows:
        where = f"line {line}"
        if any('"' in cell for cell in cells):
            problems.append(f"{where}: holds a double quotation mark -- a row "
                            "names an OSLOC term, never quoted text")
            continue
        if len(cells) != len(ATTRIBUTE_HEADER):
            problems.append(f"{where}: {len(cells)} cells, expected "
                            f"{len(ATTRIBUTE_HEADER)}")
            continue
        term, action = cells
        if not term:
            problems.append(f"{where}: empty attribute")
        if action != MANNER and action not in ASSIGNABLE_ACTIONS:
            problems.append(f"{where}: unknown action {action!r}")
        if term in table:
            problems.append(f"{where}: {term!r} listed twice")
        table[term] = action
    if problems:
        raise RuleError(source, problems)
    return table


def parse_attributes(path=ATTRIBUTE_TABLE):
    path = Path(path)
    return parse_attributes_text(path.read_text(encoding="utf-8"), source=path)


def attribute_action(table, term):
    """The action an attribute names, or None when it is a manner or has no
    row. Exact terms only: an attribute nobody reviewed must still show as one
    with no row, so nothing here guesses."""
    action = table.get(term)
    return None if action in (None, MANNER) else action
