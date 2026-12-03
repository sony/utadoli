#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Which of stage 9's encoding rows the texts put in wait on -- one rule, two readers.

Stage 9 report's plan has a row per file not written in UTF-8 whose lines read
differently in the encodings (`file-encoding`). Such a row is the person's to
answer only when something put in the attribution file is read from that file:
a text or a package document taken whole, a copyright notice the person keeps,
or an author line the person treats as a rights holder. Two places need that
rule. ``transform_report.py decide`` and ``build`` refuse an answer missing for
a row a text waits on, and an answer to a row nothing waits on. The plan's
approval screen (``gate_values.py``) offers to go back only to the reading
screens the person was shown, which are the rows the texts wait on. Both call
``encoding_waits`` here, so the screen cannot offer a way back to a screen the
check says is never asked.

Standard library only.
"""


def encoding_waits(rows, chosen):
    """Yield ``(kind, row, option_id, needed)`` for each wait, in the plan's order.

    ``rows`` is the plan's rows; ``chosen`` maps a row id to the person's choice
    (a dict with ``choice``), and a row not in it keeps its default -- so
    ``chosen={}`` gives what the plan waits on as it stands. ``kind`` is
    ``"text"`` (a licence or exception text), ``"document"`` (a package
    document) or ``"line"`` (a copyright notice or an author line);
    ``option_id`` is the option taken for the first two and None for the third;
    ``needed`` is the id of the encoding row waited on.
    """
    def taken(row):
        return (chosen.get(row["id"]) or {}).get("choice") or row["default"]

    for row in rows:
        if row["kind"] not in ("license-text", "exception-text"):
            continue
        text_id = taken(row)
        text = next(o for o in row["options"] if o["id"] == text_id)
        for needed in text.get("needs_encoding") or []:
            yield "text", row, text_id, needed
    for row in rows:
        if row["kind"] != "legal-document":
            continue
        option_id = taken(row)
        option = next(o for o in row["options"] if o["id"] == option_id)
        for needed in option.get("needs_encoding") or []:
            yield "document", row, option_id, needed
    # A notice is put in unless the person takes it out; an author line only
    # when the person treats the name as a rights holder.
    for row in rows:
        if row["kind"] == "copyright-notice":
            put_in = (chosen.get(row["id"]) or {}).get("choice") != "leave-out"
        elif row["kind"] == "author-line":
            put_in = (chosen.get(row["id"]) or {}).get("choice") == "rights-holder"
        else:
            continue
        if put_in:
            for needed in row.get("needs_encoding") or []:
                yield "line", row, None, needed
