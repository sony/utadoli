#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Whether a quotation is in the place it says it is: the rules, held once.

The upstream reader -- the one subagent that reads upstream text, holding no
command and no write -- is given the passages whose place the run's record does
not hold, and what it returns counts only once it has been checked as a
quotation against its place. The exit hook of the reader
(`hooks/excerpt_check.py`) applies these rules, and `render_excerpt.py` quotes
only what passed them.

**The rules** (where the matching rules live; held here in full rather than
imported from another tool, because the set depends on nothing outside itself):

  normalize   NFKC, a no-break space read as a space, every run of white space
              folded to one, both ends trimmed. Nothing further: a looser rule
              lets a paraphrase pass as a quotation.
  shortest    8 characters after normalizing. A shorter quotation can occur by
              chance in almost any passage, so it is not judged (could-not-run),
              rather than passed.
  where       the quotation is looked for inside the passage the location
              names, normalized the same way -- the whole line range joined,
              since a quotation may run across a line break.
  location    the tool's own form for text lines (1-based, both ends included:
              `5-11`, or `7` for one line), the same as a copyright's
              `location`.

**The four states** are: passed, failed, not-applicable (nothing to
check against), could-not-run (no place, a place this check does not read
against, a file that cannot be read or has changed, a quotation too short).
Could-not-run is never counted as passed.

Stdlib only, no side effects.
"""
import hashlib
import re
import unicodedata

MIN_QUOTE_CHARS = 8

PASSED = "passed"
FAILED = "failed"
NOT_APPLICABLE = "not-applicable"
COULD_NOT_RUN = "could-not-run"
# Worst first: a record's state is the worst of its excerpts'.
STATES = (FAILED, COULD_NOT_RUN, PASSED, NOT_APPLICABLE)

LOCATION = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d+))?\s*$")


def normalize(text):
    """NFKC and folded white space; nothing further."""
    s = unicodedata.normalize("NFKC", text)
    s = s.replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


def quote_hash(text):
    """The hash of a quotation as normalized: what a record keeps instead of
    the quotation, which is upstream text."""
    return "sha256:" + hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def parse_location(value):
    """``(start, end)`` for `5-11` or `7`, or None for anything else."""
    if not isinstance(value, str):
        return None
    m = LOCATION.match(value)
    if not m:
        return None
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) else start
    if not 1 <= start <= end:
        return None
    return start, end


def judge(quote, lines, location):
    """``(state, reason)`` for one quotation against a file's lines.

    `lines` is the file's text split into lines, `location` the string the
    quotation names. The reason is the check's own words and never quotes the
    file or the quotation."""
    if not isinstance(quote, str) or not quote.strip():
        return COULD_NOT_RUN, "no quotation is given"
    span = parse_location(location)
    if span is None:
        return COULD_NOT_RUN, ("no line range in the tool's form (`5-11`, or `7` "
                               "for one line) is given")
    chars = len(normalize(quote))
    if chars < MIN_QUOTE_CHARS:
        return COULD_NOT_RUN, (f"the quotation is {chars} characters once "
                               f"normalized, under {MIN_QUOTE_CHARS}: it could "
                               f"occur by chance, so it is not judged")
    start, end = span
    if end > len(lines):
        return FAILED, (f"the file has {len(lines)} lines and the location is "
                        f"{start}-{end}")
    passage = normalize("\n".join(lines[start - 1:end]))
    if normalize(quote) in passage:
        return PASSED, f"the quotation is in lines {start}-{end}"
    return FAILED, (f"the quotation is not in lines {start}-{end} as written "
                    f"there (normalized: NFKC, white space folded)")


def worst(states):
    """The state a record takes from its excerpts' states."""
    for state in STATES:
        if state in states:
            return state
    return NOT_APPLICABLE
