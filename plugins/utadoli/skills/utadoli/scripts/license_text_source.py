#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Which file a license's full text is taken from -- the one rule, for two stages.

Stage 9 report copies, for every license in a distribution unit's conclusion, the
full text the recipient receives. Stage 7 conclusion asks a person about that
same file even when it is not built into any distribution unit: a `LICENSE` that
never enters `libz.so.1` is still where the text handed to
the recipient comes from. Both stages call `choose` here, so the file stage 7
asks about and the file stage 9 copies cannot drift apart.

The search is ranked, and the rank that answered is returned:

  1. a license document -- the whole file. **Which files those are was decided
     by content during interpretation** (a non-source file that is
     predominantly license text: the `license` role), so a distribution keeping
     its license under `doc/`, or at the root under an unconventional name, is
     found here just the same. Neither the file name nor the directory selects
     the rank.
  2. prose that is not a license document -- a `README`, a page under `doc/` --
     carrying the full text: the matched span.
  3. a source file's header comment carrying the full text: the matched span.
     Files in a distribution unit first.
  4. the lines upstream wrote declaring the licence, when ranks 1 to 3 find no
     full text: an identifier line (`SPDX-License-Identifier: ISC`),
     a notice ("This file is licensed under ...") or a reference ("see
     COPYING"), as interpretation classified the match (`license-tag`,
     `license-notice`, `license-reference`). The files that concluded to the
     identifier first; only when none of them carries one, the rest of the
     distribution. A file a person answered to the identifier at stage 7
     conclusion, where the scanner read no line of it as that licence, declares
     it with the lines the person was shown and answered on (`person_answers`):
     the scanner's label does not decide what the header says. The package's
     own way of stating its licence is what is carried: no text from outside
     the package is added. None of these either, and `choose` returns None and
     the caller fails closed.

Several documents can carry the same identifier, so ranks 1 and 2 choose by
coverage rather than by name (`preference`).

A text read as ``X-only`` is the text of ``X-or-later`` too (``same_text_ids``):
the two have one text, and "or later" is said in the notice. An ``A WITH B``
that no file carries whole is searched as its licence and its exception, each
by ranks 1 to 3 (``choose_parts``), because a scanner reads the two texts as
two matches and upstream often keeps them in two files.

Inputs are plain values, read by the caller: ``findings`` is interpretation's
`file_findings` keyed by path; ``sources`` is the set of paths the scanner
classified as source (`raw_output.is_source` in `scan-result.json`);
``shipped_paths`` is the paths built into a distribution unit that concluded to
this identifier (stage 9), or every path built into a distribution unit (stage 7,
which asks before the conclusions are confirmed).

Standard library only.
"""


def split_top(expr, operator):
    """Split a license expression on a top-level operator (parens respected)."""
    parts = []
    depth = 0
    token = []
    words = expr.replace("(", " ( ").replace(")", " ) ").split()
    for word in words:
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
        if word == operator and depth == 0:
            parts.append(" ".join(token))
            token = []
        else:
            token.append(word)
    parts.append(" ".join(token))
    return [p.replace("( ", "(").replace(" )", ")").strip() for p in parts if p.strip()]


def decompose(expr):
    """Individual licenses: split top-level AND, keep WITH, dedupe in order."""
    out = []
    for part in split_top(expr or "", "AND"):
        while part.startswith("(") and part.endswith(")"):
            part = part[1:-1].strip()
        if part and part not in out:
            out.append(part)
    return out


def same_text_ids(lic):
    """The identifiers a full-text match may carry and still be ``lic``'s text.

    An ``X-or-later`` identifier has the same text as ``X-only`` on the SPDX
    licence list: the two differ only in the notice ("or any later version"),
    never in the licence text itself. A scanner reading the text alone cannot
    see that clause, so it reads the GNU texts (``COPYING``, ``COPYING3``) as
    ``X-only``. Taking that match as the text of ``X-or-later`` is what lets a
    package licensed "or later" hand its own copy of the licence over. Every
    ``-or-later`` identifier on the list has an ``-only`` twin (GPL, LGPL, AGPL
    and GFDL in each version), so the rule is the suffix, not a table. The
    other way round is not taken: a text read as ``-or-later`` carries the
    notice, and that is a statement about the licence, not only its text.
    Only where a text is taken from changes; the concluded identifier does not.
    """
    if lic.endswith("-or-later"):
        return (lic, lic[: -len("-or-later")] + "-only")
    return (lic,)


def text_matches(finding, lic):
    """Detections in this file that carry ``lic`` as full license text.

    ``resolved_from`` marks a match whose text lives in another file (a
    reference resolved during interpretation), so it is not a place the text
    can be taken from. A match read as ``X-only`` carries the text of
    ``X-or-later`` too (``same_text_ids``).
    """
    out = []
    ids = same_text_ids(lic)
    for entry in finding.get("licenses", []):
        if entry.get("resolved_from"):
            continue
        if not any(one in ids for one in decompose(entry.get("expression", ""))):
            continue
        scancode = entry.get("scancode") or {}
        if entry.get("match_type") == "license-text" or scancode.get("is_license_text"):
            out.append(entry)
    return out


def preference(path, targets):
    """Sort key for candidate documents holding one identifier's text.

    A distribution may hold several documents carrying the same identifier --
    one at the root and one under a vendored subtree, say -- so the choice
    needs a rule, not a coin toss. The rule is coverage: a document whose
    directory contains the files that concluded to this identifier is that
    subtree's own licence, and the deepest such document is the most specific
    one. When no document covers them, the one nearest the distribution root is
    the distribution-wide statement. Path order breaks the remaining ties, so
    the same input always picks the same document.
    """
    directory = path.rsplit("/", 1)[0] + "/"
    covers = any(target.startswith(directory) for target in targets)
    depth = path.count("/")
    return (0, -depth, path) if covers else (1, depth, path)


# The encodings a person may say a file not in UTF-8 is written in (stage 9
# report's encoding row; the excerpt block reads lines in one with --decode).
# Each is a superset of ASCII, so line breaks and comment markers are the same
# bytes whichever is chosen. Nothing picks one without a person: a guessed
# encoding writes wrong characters no later check can see.
ENCODINGS = ("windows-1252", "iso-8859-1", "iso-8859-15", "shift_jis", "euc-jp",
             "gb18030", "big5")


TIER_NAMES = {
    1: "license-document",
    2: "prose-carrying-the-full-text",
    3: "source-header-comment",
    4: "licence-declaration-lines",
    # Not a place a text is taken from: the package carries neither the full
    # text nor a line declaring the licence (``choose`` returns no path). Stage
    # 9 report carries nothing in the text's place and hands the text to whoever
    # provides the product, rather than stopping.
    5: "nothing-in-the-package",
}

# The kinds of match that state which licence a file is under without
# carrying its text (rank 4). A preamble (`license-intro`) and a hint
# (`license-clue`) name no licence for the file, so they are not declarations.
DECLARATION_MATCH_TYPES = ("license-tag", "license-notice", "license-reference")


def _with_text(paths, findings, lic):
    """(path, location of the first full-text match) for each that has one."""
    for path in paths:
        finding = findings.get(path)
        if not finding:
            continue
        for entry in text_matches(finding, lic):
            loc = entry.get("location") or {}
            if loc.get("start_line") and loc.get("end_line"):
                yield path, loc
                break


def with_parts(lic):
    """``(licence, exception)`` of an ``A WITH B`` identifier, or None.

    The SPDX expression grammar gives a WITH exactly one licence and one
    exception, so the pair is the whole of it.
    """
    parts = split_top(lic or "", "WITH")
    if len(parts) != 2:
        return None
    licence = parts[0]
    while licence.startswith("(") and licence.endswith(")"):
        licence = licence[1:-1].strip()
    return licence, parts[1]


def choose_parts(lic, findings, sources, shipped_paths, answered=None):
    """The places ``lic``'s text comes from: ``[(id, choose result), ...]``.

    For most identifiers this is ``[(lic, choose(lic, ...))]``. An ``A WITH B``
    whose whole text no file carries as one match (ranks 1 to 3) is searched as
    its two parts instead, because a scanner reads a licence text and the
    exception text after it as two matches (``GPL-2.0-only`` and
    ``Classpath-exception-2.0`` in one ``COPYING``), and upstream often keeps
    them in two files (GCC's ``COPYING3`` and ``COPYING.RUNTIME``). Each part is
    searched by ranks 1 to 3 only, and the result is ``[(A, ...), (B, ...)]``
    in that order, the licence before its exception; a part no file carries
    the text of comes back with no path. When neither part has a text, the
    whole identifier falls to its declaring lines (rank 4) or to nothing
    (rank 5), as any identifier does: those lines name the whole expression.

    Stage 7 conclusion asks about the files this returns and stage 9 report
    copies from them, so the two cannot drift apart.
    """
    whole = choose(lic, findings, sources, shipped_paths, answered)
    pair = with_parts(lic)
    if pair is None or whole["tier"] in (1, 2, 3):
        return [(lic, whole)]
    parts = [(part, choose(part, findings, sources, shipped_paths,
                           full_text_only=True))
             for part in pair]
    if any(found["path"] for _part, found in parts):
        return parts
    return [(lic, whole)]


def choose(lic, findings, sources, shipped_paths, answered=None, full_text_only=False):
    """The file ``lic``'s full text comes from, by rank, or None.

    ``answered`` is ``person_answers`` of the confirmed conclusion (stage 9);
    stage 7 asks before any answer exists and passes none. ``full_text_only``
    stops after rank 3: one part of an ``A WITH B`` (``choose_parts``) is not
    declared on a line of its own, so its declaring lines are not looked for.

    Returns ``{"tier", "path", "location", "other_candidates", "tried"}``:
    ``location`` is the first full-text match (``start_line`` / ``end_line``),
    ``tried`` the ranks passed over with why. At rank 4 it also carries
    ``declarations`` (every declaring line, as ``(path, location)``) and
    ``paths`` (the files they are in); ``path`` and ``location`` are the first.
    ``path`` is None when no rank finds anything; ``tried`` then says what each
    rank looked for.
    """
    tried = []
    shipped_paths = list(shipped_paths)

    candidates = sorted(
        (path for path, _ in _with_text(
            (p for p, f in findings.items() if "license" in f.get("roles", [])),
            findings, lic)),
        key=lambda p: preference(p, shipped_paths),
    )
    if candidates:
        chosen = candidates[0]
        return {"tier": 1, "path": chosen,
                "location": next(_with_text([chosen], findings, lic))[1],
                "other_candidates": candidates[1:], "tried": tried}
    tried.append({
        "tier": 1, "tier_name": TIER_NAMES[1],
        "why": f"no file in the distribution is a licence document carrying the full text of {lic}",
    })

    prose = sorted(
        (p for p, _ in _with_text((p for p in findings if p not in sources),
                                  findings, lic)),
        key=lambda p: preference(p, shipped_paths),
    )
    if prose:
        return {"tier": 2, "path": prose[0],
                "location": next(_with_text([prose[0]], findings, lic))[1],
                "other_candidates": prose[1:], "tried": tried}
    tried.append({
        "tier": 2, "tier_name": TIER_NAMES[2],
        "why": f"no README or document page in the distribution carries the full text of {lic}",
    })

    rest = sorted(
        (p for p in sources if p not in shipped_paths),
        key=lambda p: preference(p, shipped_paths),
    )
    for path, loc in _with_text(shipped_paths + rest, findings, lic):
        return {"tier": 3, "path": path, "location": loc,
                "other_candidates": [], "tried": tried}
    tried.append({
        "tier": 3, "tier_name": TIER_NAMES[3],
        "why": f"no source file carries the full text of {lic} in its own header",
    })
    if full_text_only:
        return {"tier": None, "path": None, "location": None,
                "other_candidates": [], "tried": tried}
    places = declaration_lines(lic, findings, shipped_paths, answered)
    if places:
        return {"tier": 4, "path": places[0][0], "location": places[0][1],
                "paths": list(dict.fromkeys(path for path, _ in places)),
                "declarations": places, "other_candidates": [], "tried": tried}
    tried.append({
        "tier": 4, "tier_name": TIER_NAMES[4],
        "why": f"no file in the distribution has a line declaring {lic} either",
    })
    return {"tier": None, "path": None, "location": None,
            "other_candidates": [], "tried": tried}


def names_licence(expression, lic):
    """Whether a declared expression names ``lic`` on either side of AND or OR."""
    for part in decompose(expression or ""):
        for side in split_top(part, "OR"):
            if side.strip("()").strip() == lic:
                return True
    return False


def person_answers(file_cells):
    """{path: answer} for the files a person answered at stage 7 conclusion.

    ``file_cells`` is the confirmed conclusion's ``files``. A cell counts when
    the person gave its value (``human_decision`` other than ``approve``: a
    selection, a resolution or an override), so the value can be one the
    scanner never read in the file. The answer keeps the cell's id, its
    concluded expression, and the lines of that file the cell's grounds point
    at -- the lines the gate quoted when the person answered. Grounds in
    another file, or brought in from one (``resolved_from``), are not lines of
    this file and are not kept.
    """
    out = {}
    for cell in file_cells or []:
        decision = cell.get("human_decision") or {}
        if decision.get("action") in (None, "approve") or not cell.get("path"):
            continue
        lines = set()
        for ground in cell.get("evidence") or []:
            if ground.get("path") != cell["path"]:
                continue
            if "resolved_from=" in (ground.get("detail") or ""):
                continue
            start, _, end = (ground.get("location") or "").partition("-")
            if start.isdigit() and end.isdigit() and 0 < int(start) <= int(end):
                lines.add((int(start), int(end)))
        if lines:
            out[cell["path"]] = {
                "cell": cell.get("id"),
                "concluded": cell.get("concluded"),
                "lines": [{"start_line": s, "end_line": e} for s, e in sorted(lines)],
            }
    return out


def declaration_lines(lic, findings, shipped_paths, answered=None):
    """Rank 4: [(path, location)] of every line upstream wrote declaring ``lic``.

    The files that concluded to ``lic`` first, in their order, each file's
    matches in line order; when none of them has one, every other file in the
    distribution in path order. A match resolved from another file
    (``resolved_from``) is that file's lines, not a line of this one, so it is
    not taken.

    ``answered`` (``person_answers``): a file a person answered to ``lic``
    whose detections declare no line of ``lic`` declares it with the lines the
    person answered on. Their location carries ``person_answer`` (the cell's
    id), so the plan can say where they came from. A file whose own detections
    declare ``lic`` keeps those lines, as before.
    """
    answered = answered or {}

    def lines_in(paths):
        out = []
        for path in paths:
            finding = findings.get(path)
            answer = answered.get(path)
            if not finding and not answer:
                continue
            found = []
            for entry in (finding or {}).get("licenses", []):
                if entry.get("resolved_from"):
                    continue
                if entry.get("match_type") not in DECLARATION_MATCH_TYPES:
                    continue
                if not names_licence(entry.get("expression"), lic):
                    continue
                loc = entry.get("location") or {}
                if loc.get("start_line") and loc.get("end_line"):
                    found.append((path, {"start_line": loc["start_line"],
                                         "end_line": loc["end_line"]}))
            if not found and answer and names_licence(answer["concluded"], lic):
                found = [(path, {**loc, "person_answer": answer["cell"]})
                         for loc in answer["lines"]]
            out.extend(sorted(found, key=lambda item: (item[1]["start_line"],
                                                        item[1]["end_line"])))
        return out

    shipped_paths = list(shipped_paths)
    return (lines_in(shipped_paths)
            or lines_in(sorted(p for p in findings if p not in shipped_paths)))


def candidates(lic, findings, sources, shipped_paths):
    """Every file carrying ``lic``'s full text, in the order ``choose`` ranks them.

    ``choose`` stops at the first rank that answers; stage 9 report's plan shows
    the person the ranks below as well, because the file a text comes from
    changes what the deliverable says (the text's own lines and notices).
    The first entry is always the file ``choose`` returns, so the default the
    plan shows and the file stage 7 conclusion asked about are the same file.

    Returns ``[{"tier", "path", "location"}, ...]``: rank 1 (licence documents),
    then rank 2 (other non-source files), then rank 3 (source files, those in a
    distribution unit first), each rank in the order ``choose`` uses, and a path only once.
    """
    shipped_paths = list(shipped_paths)
    out, listed = [], set()

    def add(path, location, tier):
        if path not in listed:
            listed.add(path)
            out.append({"tier": tier, "path": path, "location": location})

    documents = sorted(
        (path for path, _ in _with_text(
            (p for p, f in findings.items() if "license" in f.get("roles", [])),
            findings, lic)),
        key=lambda p: preference(p, shipped_paths),
    )
    for path in documents:
        add(path, next(_with_text([path], findings, lic))[1], 1)
    prose = sorted(
        (p for p, _ in _with_text((p for p in findings if p not in sources),
                                  findings, lic)),
        key=lambda p: preference(p, shipped_paths),
    )
    for path in prose:
        add(path, next(_with_text([path], findings, lic))[1], 2)
    rest = sorted(
        (p for p in sources if p not in shipped_paths),
        key=lambda p: preference(p, shipped_paths),
    )
    for path, location in _with_text(shipped_paths + rest, findings, lic):
        add(path, location, 3)
    return out


def scanner_sources(scan):
    """The paths the scanner classified as source, from a scan-result document.

    Source or not is the scanner's own classification; the ranked search uses
    it to tell a document from a code file, never the file's name or its
    directory.
    """
    return {
        f["path"] for f in scan.get("scanned_files", [])
        if (f.get("raw_output") or {}).get("is_source")
    }


def report_text_places(conclusion, findings, sources):
    """The files stage 9 report copies a text from, for a confirmed conclusion.

    ``[{"license", "text_id", "path"}, ...]``: for every licence in a
    distribution unit's conclusion (in conclusion order), the file or files
    its text comes from -- the one file of ranks 1 to 3, every declaring file
    at rank 4, the licence's and the exception's file for an ``A WITH B``
    searched as its parts, and nothing at rank 5. ``text_id`` is the licence,
    or the part, whose text the file carries.

    This is stage 9 report's own search, with its own inputs: the licences of
    the units' conclusions, the files built in that concluded to each
    (``resolution_view``), and what a person answered at stage 7
    (``person_answers``). Stage 7 conclusion calls it as it assembles the
    final, so an answer that moves a licence's text to a file the gate did
    not ask about is asked about in that gate (exit 7 of
    ``apply_conclusion_overrides.py``), and stage 9's refusal of such a file
    is left as the last net.
    """
    shipped = conclusion.get("resolution_view") or []
    answered = person_answers(conclusion.get("files") or [])
    ordered = []
    for unit in conclusion.get("units") or []:
        for lic in decompose(unit.get("concluded") or ""):
            if lic != "NOASSERTION" and lic not in ordered:
                ordered.append(lic)
    out = []
    for lic in ordered:
        paths = [entry["path"] for entry in shipped
                 if lic in decompose(entry.get("concluded") or "")]
        for text_id, found in choose_parts(lic, findings, sources, paths, answered):
            if not found.get("path"):
                continue
            for path in found.get("paths") or [found["path"]]:
                out.append({"license": lic, "text_id": text_id, "path": path})
    return out
