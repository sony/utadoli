#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""How upstream bytes are brought to the deliverables' line convention -- one rule, two stages.

Stage 9 report writes the deliverables in UTF-8, with LF line breaks and
exactly one line break at the end. Upstream
files are not always written that way: a licence document with CR LF line
breaks, or with empty lines after its last line, is common. Stage 9 brings
the bytes it hands over to the convention and records that it did, by the
names below; stage 10 verification compares each package document it put in
against the attribution file after the same change. Both call ``to_convention``
here, so the two stages cannot disagree on what was handed over.

Standard library only.
"""

#: The record's names for the two changes (report-result.json's transformName).
LINE_ENDINGS = "line-endings-to-lf"
TRAILING = "drop-trailing-empty-lines"


def to_convention(data):
    """``data`` with LF line breaks and no empty line after its last line.

    Returns ``(bytes, names)``: the bytes, and the names of the changes that
    applied, in this order. A CR LF pair, and a CR alone, become LF. Line breaks
    after the last one that ends a line are dropped, so the bytes end with at
    most one. Bytes that need neither come back as they are, with no name.
    Adding a line break where the bytes end without one is the caller's
    (``add-final-newline``), since the caller knows where its text ends.
    """
    names = []
    if b"\r" in data:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        names.append(LINE_ENDINGS)
    if data.endswith(b"\n\n"):
        data = data.rstrip(b"\n") + b"\n"
        names.append(TRAILING)
    return data, names
