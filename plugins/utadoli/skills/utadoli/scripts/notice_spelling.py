#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""When two copyright notices are the same apart from spelling -- one rule, two stages.

Stage 9 report merges the notices of a group's list that are the same as each
other, and stage 10 verification looks for each notice of the attribution
file again. Both call `norm_notice` here, so the two stages cannot disagree on
what "the same" is.

The scanner's reading of a notice is not the notice: ScanCode writes every
character in ASCII before it reads a copyright line (``Gaëtan`` becomes
``Gaetan``, ``(C)`` and ``©`` become ``(c)``) and drops or replaces some
punctuation. Stage 9 therefore takes the characters a recipient is given from
the file stage 2 source fetched, and uses the scanner's reading only to find
them there (`locate_as_written`) and to compare notices.

Standard library only.
"""
import re
import unicodedata

# Letters the scanner writes in ASCII that Unicode does not decompose into a
# base letter and marks (NFKD leaves them as they are). Lower case: folding
# lowers first.
NOT_DECOMPOSED = {
    "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d",
    "ł": "l", "þ": "th", "ı": "i", "ħ": "h",
}


def fold(text):
    """``text`` in lower case with accents taken off (``Gaëtan`` -> ``gaetan``).

    Characters with no ASCII base letter (a CJK name, ``©``) are kept as they
    are: folding never invents a letter.
    """
    out = []
    for ch in unicodedata.normalize("NFKD", text.lower()):
        if unicodedata.combining(ch):
            continue
        out.append(NOT_DECOMPOSED.get(ch, ch))
    return "".join(out)


def norm_notice(text):
    """Normalize a copyright notice for the same-fact comparison.

    Case, accents, the word ``copyright``, the ``(c)`` / ``©`` marks and the
    choice between ``A, B`` and ``A and B`` are spelling, not fact. Both sides
    of the comparison go through this, so the deliverable still carries the
    original spelling -- only the decision to drop a duplicate is made on the
    normal form. Accents are spelling because the scanner's reading has none:
    without folding them, a notice read by the scanner would never equal the
    same notice in a full text handed over byte for byte. A missing year, part
    of a year range or part of a holder's name is not spelling: such a notice
    does not normalize to the same form.
    """
    text = fold(text).replace("©", " ")
    text = re.sub(r"\(\s*c\s*\)", " ", text)
    text = re.sub(r"\bcopyright\b", " ", text)
    text = re.sub(r"\ball rights reserved\b", " ", text)
    text = re.sub(r",\s*", " and ", text)
    return re.sub(r"\s+", " ", text).strip()


def holder_names(holder):
    """The names a copyright holder is made of, split at "," and "and", each
    folded (case, accents and spacing; the punctuation around it dropped).

    Used by stage 9 report to tell whether the holders of a notice of the
    group's list are named in the bundled text, which
    only informs: a name such as "Foo, Inc." is split too.
    """
    out = set()
    for part in re.split(r"\s*,\s*|\s+and\s+", holder or "", flags=re.IGNORECASE):
        key = re.sub(r"\s+", " ", fold(part)).strip(" .;:")
        if key:
            out.add(key)
    return out


# A character a notice must not carry to a screen or a recipient: control and
# format characters (a line's direction, a zero-width joiner, a tag) other than
# the tab and the line breaks the lines are made of. A span holding one is not
# taken from the file: upstream text must not move the run or hide from a
# person what they are shown.
def _hidden(ch):
    return ch not in "\t\n\r" and unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs")


def _key_of(ch):
    """The letters and digits ``ch`` stands for in the scanner's reading, or None.

    None: a letter or digit with no ASCII spelling here (a CJK character). It
    can stand for nothing the scanner wrote that this tool can check, so a
    span holding one is not taken.
    """
    if ch == "©":
        return "c"
    folded = fold(ch)
    key = "".join(c for c in folded if c.isascii() and c.isalnum())
    if key or not any(c.isalnum() for c in folded):
        return key
    return None


def spelling_key(text):
    """The letters and digits ``text`` stands for in the scanner's reading.

    The same key `locate_as_written` matches on, so a notice stage 9 took from
    the file has the key of the scanner's reading it was found by; a changed
    year or name does not. A character with no ASCII spelling stands as NUL.
    """
    return "".join("\0" if key is None else key
                   for key in (_key_of(ch) for ch in text))


def locate_as_written(text, read):
    """Where in ``text`` (a file's lines, as read) the notice ``read`` stands.

    ``read`` is the scanner's reading of a notice found on these lines. The
    match is made on the letters and digits alone -- lower case, accents
    folded, ``©`` as ``c`` -- since the scanner changes or drops everything
    else. Returns ``(start, end)``, the span of ``text`` to take, or None when
    the notice cannot be found exactly once, starts or ends inside a word, or
    holds a character a notice must not carry; the caller then keeps the
    scanner's reading and says so. The punctuation the reading starts or ends
    with (``(c)``, ``Inc.``, ``)``) is taken too when the file has it there,
    spaces apart.
    """
    want = "".join(c for c in fold(read) if c.isascii() and c.isalnum())
    if not want:
        return None
    keys, places = [], []
    for index, ch in enumerate(text):
        key = _key_of(ch)
        for c in ("\0" if key is None else key):
            keys.append(c)
            places.append(index)
    joined = "".join(keys)
    first = joined.find(want)
    if first < 0 or joined.find(want, first + 1) >= 0:
        return None
    start, end = places[first], places[first + len(want) - 1] + 1
    if (start > 0 and text[start - 1].isalnum()) or (end < len(text) and text[end].isalnum()):
        return None
    head = re.match(r"[^A-Za-z0-9]*", read).group().strip()
    if head:
        before = text[:start].rstrip(" \t")
        if before.endswith(head):
            start = len(before) - len(head)
    tail = re.search(r"[^A-Za-z0-9]*$", read).group().strip()
    if tail:
        after = text[end:]
        gap = len(after) - len(after.lstrip(" \t"))
        if after[gap:].startswith(tail):
            end += gap + len(tail)
    if any(_hidden(ch) for ch in text[start:end]):
        return None
    return start, end
