#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Whether each copyright notice reads as the lines it was copied from -- read again, another way.

Stage 9 report writes every copyright notice a recipient is given as the file
stage 2 source fetched writes it (``transform_report.as_written``): it finds the
scanner's reading on the lines the scanner names, takes the file's characters
there, lifts the comment marker off the lines after the first, and puts each
run of spaces and line breaks as one space. An error in that copying -- a year
lost, another line taken, a character changed (``(c)`` written where the file
has ``(C)``) -- reaches the recipient and no other check compares the notice
with the file's own words.

This module reads the same lines again without that code: it takes the lines
the record names, takes off every comment marker at the start of a line and
every word made only of comment marks, joins the lines and puts each run of
spaces as one space, and looks for the notice, put the same way, inside them.
Nothing here finds the notice from the scanner's reading, so a fault in the
finding does not repeat here. Every notice is read, not a few.

**What each source of a notice comes out as** (``read_source``):

  as-in-source     the notice is in the lines, and nothing but marks follows it
                   inside them.
  followed         the notice is in the lines, and a letter or a digit follows
                   it inside them. Counted, never a stop: a notice cut short
                   looks like this, and so does a line where code follows the
                   notice (``" deflate 1.3 Copyright ... ";`` has code before
                   it, which is not looked at). How often each happens is not
                   known yet.
  scanner-reading  the notice is the scanner's reading, kept because stage 9
                   could not find the file's characters (``scanner-reading``
                   among its transforms). Stage 9 lets it through and says so on
                   its plan and in its record, so it is counted and not compared.
  not-in-source    the notice is not in the lines, or the file is not the bytes
                   the record names, or the lines cannot be read -- a line not
                   in UTF-8 is read only in the encoding the record names for
                   the place (``sources[].read_as``), never in each encoding
                   until one fits. A stop: the tool's output is wrong, and
                   only a fixed version, run again from stage 9, mends it.

Used by stage 9 report's plan (``check_run_consistency.py --stage report-plan``,
before the person reads the plan), and by stage 10 verification's check
``notices/as-in-source`` at report's end and at the final gate, which adds that
each notice handed over is a line of the attribution file. Stdlib only.
"""
import hashlib
import re

from license_text_source import ENCODINGS

# A comment marker at the start of a line: the openers and the marks a comment
# goes on with on each line (C, shell, Lisp, SQL, Haskell and the like).
LINE_MARKER = re.compile(r"^\s*(?:/\*+|\*+(?!/)|#+|/{2,}|;+|-{2,})")
# A word made only of comment marks (``*``, ``*/``, ``#``, ``--``) says nothing a
# notice carries, on either side, so it is dropped from both.
MARKS_ONLY = re.compile(r"^[*#/;\-]+$")

OUTCOMES = ("as-in-source", "followed", "scanner-reading", "not-in-source")
STOPS = ("not-in-source",)


def words(text):
    """``text`` put the way both sides are compared: each line without the
    comment marker it starts with, the lines joined, words made only of comment
    marks dropped, and each run of spaces one space."""
    lines = [LINE_MARKER.sub("", line, count=1) for line in text.split("\n")]
    return " ".join(w for w in " ".join(lines).split() if not MARKS_ONLY.match(w))


def file_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def same_hash(recorded, data):
    """Whether ``recorded`` names ``data`` (``sha256:<hex>``, or the bare hex)."""
    recorded = str(recorded or "")
    digest = hashlib.sha256(data).hexdigest()
    return recorded in (digest, f"sha256:{digest}")


def reading(raw, read_as):
    """``(text, reason)``: the lines ``raw`` read the one way the record says
    stage 9 read them. Each line in UTF-8 stays so, as stage 9 reads it; each
    other line is read in ``read_as``, the encoding the record names for this
    place (``sources[].read_as``). Only that one: a copying that made the
    characters in another encoding gives another text, and is not found.

    ``text`` is None, with the reason, when a line is not in UTF-8 and the
    record names no encoding, names one a person may not choose
    (``ENCODINGS``), or names one the line does not read in."""
    lines = raw.split(b"\n")

    def utf8(line):
        try:
            return line.decode("utf-8")
        except UnicodeDecodeError:
            return None

    as_utf8 = [utf8(line) for line in lines]
    if all(line is not None for line in as_utf8):
        return "\n".join(as_utf8), None
    if not read_as:
        return None, ("the lines are not in UTF-8 and the record names no "
                      "encoding they were read in")
    if read_as not in ENCODINGS:
        return None, (f"the record names {read_as!r} as the lines' encoding, "
                      f"which is not one a person may choose")
    try:
        return "\n".join(text if text is not None else line.decode(read_as)
                         for text, line in zip(as_utf8, lines)), None
    except UnicodeDecodeError:
        return None, (f"the lines do not read in {read_as}, the encoding the "
                      f"record names")


def lines_of(data, location):
    """The bytes of the lines ``location`` (``"start-end"``, 1-based) names, or
    None when it names no lines of ``data``."""
    match = re.fullmatch(r"(\d+)-(\d+)", str(location or ""))
    if not match:
        return None
    start, end = int(match[1]), int(match[2])
    lines = data.split(b"\n")
    if start < 1 or end < start or end > len(lines):
        return None
    return b"\n".join(lines[start - 1:end])


def find(notice, text):
    """``as-in-source``, ``followed`` or None: whether ``notice`` (put as
    ``words`` puts it) is in ``text``, and whether a letter or digit follows it."""
    want, have = words(notice), words(text)
    if not want:
        return None
    outcome, at = None, have.find(want)
    while at >= 0:
        rest = have[at + len(want):]
        if not any(ch.isalnum() for ch in rest):
            return "as-in-source"
        outcome = "followed"
        at = have.find(want, at + 1)
    return outcome


def read_source(run_dir, statement, transforms, source):
    """``(outcome, reason)`` for one place a notice was read (``OUTCOMES``).

    ``statement`` is the notice as written for this place (the record's
    ``sources[].statement`` when the places spell it differently),
    ``transforms`` the changes stage 9 says it made to it, and ``source`` the
    place: ``path`` inside the run, ``content_hash``, ``location``, and
    ``read_as`` when stage 9 read lines of it that are not UTF-8.

    The file's leading UTF-8 byte order mark is left out before the lines are
    counted, as stage 9 leaves it out (``transform_report.raw_bytes``): a
    notice that carries it is not in the lines.
    """
    transforms = transforms or ()
    if "scanner-reading" in transforms:
        return "scanner-reading", "stage 9 kept the scanner's reading for it"
    path = run_dir / str(source.get("path") or "")
    if not source.get("path") or not path.is_file():
        return "not-in-source", "the file the record names is not in the run"
    data = path.read_bytes()
    if not same_hash(source.get("content_hash"), data):
        return "not-in-source", "the file does not hold the bytes the record names"
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    raw = lines_of(data, source.get("location"))
    if raw is None:
        return "not-in-source", "the record names lines the file does not have"
    text, why = reading(raw, source.get("read_as"))
    if text is None:
        return "not-in-source", why
    found = find(statement, text)
    if found == "as-in-source":
        return "as-in-source", None
    if found == "followed":
        return "followed", "a letter or digit follows the notice inside the lines"
    return "not-in-source", "the notice is not in the lines it was copied from"


def spellings_of(plan):
    """``{statement: transforms}`` for every spelling stage 9's plan offers.

    A notice read in places that spell it differently is put in with one
    spelling, and the record keeps the changes made to that one alone; each
    place still says how it spells the notice (``sources[].statement``). The
    plan's spelling rows keep the changes made to each spelling, so a place
    whose spelling is the scanner's reading is known as one.
    """
    out = {}
    for row in (plan or {}).get("rows") or []:
        if row.get("kind") == "notice-spelling":
            for option in row.get("options") or []:
                if option.get("statement") is not None:
                    out[option["statement"]] = option.get("transforms") or []
    return out


def read_notices(run_dir, notices, spellings=None):
    """Every place of every notice, read (``read_source``).

    ``notices`` is ``[(item, notice)]``: ``item`` names the notice for a
    reader (``"Zlib notice 2"``), and ``notice`` carries ``statement``,
    ``transforms`` and ``sources`` as stage 9's record and plan do.
    ``spellings`` is ``spellings_of(plan)``. Returns
    ``[{"item", "path", "location", "outcome", "reason"}]`` in that order.
    """
    out = []
    for item, notice in notices:
        for source in notice.get("sources") or []:
            # A place that spells the notice another way says how; the
            # notice's changes are that spelling's only when it is the
            # notice's own, and the plan keeps those of the others.
            own = source.get("statement")
            statement = own or notice.get("statement") or ""
            transforms = notice.get("transforms") or ()
            if own and own != notice.get("statement"):
                transforms = (spellings or {}).get(own, ())
            outcome, reason = read_source(run_dir, statement, transforms, source)
            out.append({"item": item, "path": source.get("path"),
                        "location": source.get("location"),
                        "outcome": outcome, "reason": reason})
    return out


def counts(read):
    """``{outcome: n}`` over ``read_notices``' places, every outcome named."""
    return {name: sum(1 for r in read if r["outcome"] == name) for name in OUTCOMES}
