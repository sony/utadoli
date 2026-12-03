#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""report (stage 9) deterministic transform: attribution deliverables.

Materializes the human-confirmed conclusion into the public attribution
artifacts, and writes the record the stage's human-approval gate shows.

The unit of work is the **attribution group**: one concluded license
identifier, together with the full license text published under it, the
copyright notices of the provided files that resolved to it, and the names that
appear in those files without being treated as right holders. Grouping by
identifier is what keeps license and authorship paired when a unit concludes
`A AND B` -- a flat list of texts followed by a flat list of copyrights loses
which authors published under which license, and a single-licensed subject
never exposes the loss.

The two sides are deliberately different:

  * the deliverable (`ATTRIBUTION_NOTICES.txt`, `LICENSES/<id>.txt`) carries
    the attribution substance only -- copyright notices and license texts,
    verbatim. No identifier, no provenance, no version, no generation date
    (those live in the SBOM and in `LICENSES/`'s file names).
  * the record (`report-result.json`, written outside `report/` because it is
    not distributed) carries the identifiers, the provenance, the tier each
    license text came from, and the tallies -- the evidence the gate shows.

Where a license's full text comes from is a ranked search, and the rank that
answered is recorded so the gate can show it. The search is
`license_text_source.choose` (the orchestrator's script), shared with stage 7
conclusion, which asks a person about the file the text comes from even when it
is not built into a distribution unit. A text that would come from a file
stage 7 did not ask about fails closed:

  1. a license document -- taken whole, because the whole document is the legal
     text. **Which files those are was decided by content during
     interpretation** (a non-source file that is predominantly license text),
     so a distribution keeping its license under `doc/`, or at the root under
     an unconventional name, is found here just the same. Neither the file
     name nor the directory selects the rank.
  2. prose that is not a license document -- a `README`, a page under `doc/` --
     carrying the full text: the matched span.
  3. a source file's header comment carrying the full text: the matched span,
     lifted out of the comment (the marker is the language's syntax, not the
     license).
  4. the lines upstream wrote declaring the licence, when no file
     carries its full text: an identifier line (`SPDX-License-Identifier:
     ISC`), a notice or a reference, each lifted out of its comment the way
     rank 3 is, the same wording put in once. The group then carries those
     lines where its text would be, and `LICENSES/` gets no file for that
     identifier: this version takes a licence's text only from the package,
     and the package carries none.
  5. nothing, when no file carries the full text and no line declares the
     licence either (a person concluded it at stage 7 from what the package
     does not hold): the group carries its copyright notices alone,
     `LICENSES/` gets no file, and the auxiliary documents say the text is
     the provider's to prepare. The report carries what the package holds;
     the run does not stop over it.

Several documents in one distribution can carry the same identifier, so ranks
1 and 2 choose by coverage rather than by name: the deepest document whose
directory contains the files that concluded to that identifier, and failing
that the one nearest the distribution root (`preference`).

Scattered copyright lines fold into the group's list of notices. The list is
made of the notices read in the files the group's provided files are, and of
nothing else: it is not held against the notices inside the bundled text, so
the text chosen never moves a notice in or out. Notices
that are the same apart from spelling are put in once, and the list is written
in the order of its characters. Whether each holder of the list is named by a
notice inside the text is counted for the screen (``holders_against_text``),
and changes nothing that is written. Nothing is skipped out of sight: every
spelling of a merged notice and an author line naming a holder are rows of
the plan. The record states how many findings were examined, so a group with
an empty list can be told apart from a list that was never made.

The attribution file puts the package's section first: its name, the text of
the main licence (the one whose text is the whole of a file at the top of the
package), the package's own documents, and that licence's notices. Each other
licence follows a rule line: its text, the documents that go with it, then its
notices.

Three calls, each with the same inputs (the orchestrator owns run-directory
layout, staging, finalize, ledger, and gates -- this script only transforms):

  transform_report.py plan   INPUTS --out .staging/stages/report-plan.json
  transform_report.py decide INPUTS --plan stages/report-plan.json \
      --by "Name <email>" --at ISO8601 [--choose ROW=OPTION \
      --reason-wording ROW=NAME ...] --out .side/report-decisions.json
  transform_report.py build  INPUTS --plan stages/report-plan.json \
      --decisions overrides/report.json --out-dir OUT_DIR --record RECORD.json

  INPUTS = --conclusion conclusion-result.json \
      --assessment assessment-result.json \
      --interpretation interpretation-result.json --scan scan-result.json \
      --scope distribution-scope.yaml --run-dir RUN_DIR

`plan` writes the plan the person approves before anything is built; `decide`
records that approval and `build` makes the deliverables, and both make the plan
again and refuse when it differs from the one they were handed. --run-dir is
the base the evidence paths (materials/...) resolve against; --scope gives the
heading's name and version, read from the declaration rather than retyped.
Output encoding: UTF-8, no BOM, LF, one trailing newline, byte-verbatim
content apart from those; sources are read as strict UTF-8 (BOM stripped) and never
guess-converted, CR LF and CR line breaks are written as LF and empty lines
after the last line are left out (`line_breaks.py`, shared with stage 10), and
the record names each change. Bytes handed over from a file not in UTF-8 are
read in UTF-8 when every encoding they can be read in gives the same
characters (`decode-to-utf8`, the record saying which); otherwise they wait on
the person: the plan carries an encoding row for that file (no default) whose
options are the different readings, `decide` and `build` refuse while it has
no answer, and `build` reads the bytes in the reading the person chose.

--assessment is read and validated as an input (freshness, future
source-or-offer artifacts) but adds nothing to the attribution slice:
bundling is unconditional. The self-describing-binary embedding
input, the distribution SBOMs and the auxiliary documents are their own
transforms.

Attribution is bundled unconditionally, and only the
selected side of a choice is bundled. report does not decide values.

Standard library only (runs with the container python3); the one import
outside it is the orchestrator's `license_text_source.py`, also standard library
only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

# The rule for where a licence text comes from is shared with stage 7
# conclusion, which asks a person about that file.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "utadoli" / "scripts"))
import license_text_source  # noqa: E402
from license_text_source import ENCODINGS, TIER_NAMES, decompose  # noqa: E402
# What "the same notice" means is shared with stage 10 verification, which
# looks for each notice of the attribution file again.
from notice_spelling import fold, holder_names, locate_as_written, norm_notice  # noqa: E402
# The line convention the deliverables are written in is shared with stage 10
# verification, which compares the package documents after the same change.
from line_breaks import to_convention  # noqa: E402
from encoding_waits import encoding_waits  # noqa: E402

TITLE = "Attribution Notices"
RULE_WIDTH = 80

# Rank 5: the package carries neither the full text nor a line declaring the
# licence. The plan's one option, and the record's account of it.
NOTHING_ID = "nothing-in-the-package"
NOTHING_WHY = (
    "no file in the package carries the full text or a line declaring the "
    "licence; nothing is carried in its place, LICENSES/ gets no file for it, "
    "and whoever provides the software prepares the text"
)
# One part of an `A WITH B` searched apart from the other: the other part's
# text is carried, this part's is not in the package.
PART_NOTHING_WHY = (
    "no file in the package carries the full text of {part}; the text of the "
    "other part of the expression is carried, nothing is carried in this "
    "part's place, LICENSES/ gets no file for it, and whoever provides the "
    "software prepares the text"
)


# Every change this stage makes to upstream bytes before they reach the
# recipient, by name. The record and the plan name the ones applied to each
# text and notice, in this order; a name not listed here is refused by the
# schema (`transformName` in schemas/v1/report-result.json, which must list the
# same names) and by `applied` below. The wording is what the gate says.
TRANSFORMS = {
    "strip-utf8-bom": (
        "the UTF-8 byte order mark at the start of the file is left out"),
    "decode-to-utf8": (
        "the file is not written in UTF-8: its bytes are read in the encoding "
        "the person chose, or in the one reading every encoding they can be "
        "read in gives, and written in UTF-8, every character as it was"),
    "line-endings-to-lf": (
        "each line break written as CR LF, or as CR alone, is written as LF"),
    "drop-comment-delimiters": (
        "the /* that opens a comment on the first line and the */ that closes "
        "it on the last line are taken off, with the lines they leave empty"),
    "lift-out-of-comment": (
        "the comment marker at the start of each line, and one space after it, "
        "is taken off, with the spaces at the end of each line and the empty "
        "lines at the end"),
    "drop-trailing-empty-lines": (
        "the empty lines after the last line are left out"),
    "add-final-newline": (
        "a line break is added after the last line, which the file ends without"),
    "scanner-reading": (
        "the scanner's reading is put in, because the characters it read could "
        "not be found in the file's lines (the scanner writes every character "
        "in ASCII and changes or drops some punctuation, so a name may be "
        "spelled differently from the file)"),
    "collapse-whitespace": (
        "each run of spaces and line breaks becomes one space, and none is left "
        "at either end"),
    "merge-same-notice": (
        "notices that state the same fact are put in once, in the spelling "
        "read first; every place they were read is kept as a source"),
    "merge-same-declaration": (
        "lines declaring the licence in the same words are put in once, where "
        "first read; every place they were read is kept as a source"),
}


def applied(*names):
    """The transforms that apply, in TRANSFORMS order; an unknown name fails closed."""
    unknown = [name for name in names if name and name not in TRANSFORMS]
    if unknown:
        sys.exit(f"transform_report: transform {unknown!r} is not in the list -- fail closed")
    return [name for name in TRANSFORMS if name in names]


def has_bom(run_dir, rel_path):
    return (run_dir / rel_path).read_bytes().startswith(b"\xef\xbb\xbf")


def span_adds_final_newline(run_dir, rel_path, end):
    """Whether a span ending at line ``end`` is the file's last line, unterminated."""
    data = raw_bytes(run_dir, rel_path)
    return not data.endswith(b"\n") and end >= len(data.split(b"\n"))


# The encodings a person may choose from are license_text_source.ENCODINGS:
# each a superset of ASCII, so the line breaks, the comment markers and the
# word "copyright" -- the shape of a text, which the plan reads before anyone
# has chosen -- are the same bytes whichever is chosen.
# The reading the plan uses for the shape alone, while the encoding is not yet
# chosen: every byte is one character, and ASCII stays ASCII. Nothing read this
# way is written anywhere.
SHAPE_ONLY = "iso-8859-1"


def raw_bytes(run_dir, rel_path):
    """A materials file's bytes as upstream wrote them, a UTF-8 BOM left out."""
    data = (run_dir / rel_path).read_bytes()
    return data[3:] if data.startswith(b"\xef\xbb\xbf") else data


def as_utf8(data, rel_path, encoding=None):
    """``data`` in UTF-8: as it is when it already is (strict), otherwise read
    in ``encoding``, which a person chose. With no encoding, bytes that are not
    UTF-8 fail closed: they are never guess-converted. Bytes that are UTF-8 are
    never read in the chosen encoding, so a choice changes only the bytes it was
    asked about."""
    try:
        data.decode("utf-8")
        return data
    except UnicodeDecodeError as exc:
        if encoding is None:
            sys.exit(f"transform_report: {rel_path} is not valid UTF-8 ({exc}) "
                     f"and no encoding was chosen for it -- fail closed")
    return data.decode(encoding).encode("utf-8")


def load_verbatim(run_dir, rel_path, encoding=None):
    """Read a materials file byte-verbatim; strict UTF-8 unless an encoding was
    chosen for it, BOM stripped."""
    return as_utf8(raw_bytes(run_dir, rel_path), rel_path, encoding)


def lines_not_in_utf8(data, start=1):
    """The numbers of the lines of ``data`` (the first being ``start``) whose
    bytes are not UTF-8."""
    return [start + n for n, line in enumerate(data.split(b"\n"))
            if not is_utf8(line)]


def is_utf8(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def content_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def raw_span(run_dir, rel_path, start, end):
    """Bytes of lines ``start``..``end`` (1-based, inclusive), as upstream wrote them."""
    lines = raw_bytes(run_dir, rel_path).split(b"\n")
    return b"\n".join(lines[start - 1:end]) + b"\n"


def span(run_dir, rel_path, start, end, encoding=None):
    """Lines ``start``..``end`` (1-based, inclusive), verbatim, in UTF-8.

    Only the lines taken have to be UTF-8 (or read in the encoding chosen for
    the file): a file whose other lines are not does not stop a span that is.
    """
    return as_utf8(raw_span(run_dir, rel_path, start, end), rel_path, encoding)


def drop_comment_delimiters(data):
    """``data`` without the ``/*`` that opens a block comment on its first line
    or the ``*/`` that closes one on its last line.

    Returns ``(bytes, dropped, opener_kept)``: the bytes, whether a delimiter
    was taken off, and whether the line that carried the opener still holds
    text (it then stands where the other lines carry their marker, so the
    marker is looked for on the lines after it). A header written without a
    marker on each line -- ``/* text`` on the first line, the text on the
    lines below, `` */`` after the last word, as GNU code writes it -- has
    nothing else to take the comment off, and the delimiters are the file's
    syntax as much as a marker is. Only the first and the last line that hold
    text are looked at; the lines a delimiter leaves empty go with it.
    """
    lines = data.decode("utf-8").split("\n")
    holding = [n for n, line in enumerate(lines) if line.strip()]
    if not holding:
        return data, False, False
    first, last = holding[0], holding[-1]
    dropped = opener_kept = False
    head = lines[first].lstrip()
    if head.startswith("/*"):
        rest = head[2:].lstrip("*")
        lines[first] = rest[1:] if rest.startswith(" ") else rest
        dropped, opener_kept = True, bool(lines[first].strip())
    tail = lines[last].rstrip()
    if tail.endswith("*/"):
        lines[last] = tail[:-2].rstrip()
        dropped = True
        if last == first:
            opener_kept = opener_kept and bool(lines[first].strip())
    if not dropped:
        return data, False, False
    ends_with_break = data.endswith(b"\n")
    body = lines[:-1] if ends_with_break else lines
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    return ("\n".join(body) + "\n").encode("utf-8"), True, opener_kept


def out_of_comment(raw):
    """Ranks 3 and 4: ``raw`` lifted out of the comment it was read in.

    Returns ``(bytes, marker, names)``: the bytes, the marker taken off each
    line (or None), and the names of the transforms that applied. The block
    comment's delimiters go first, then the marker on each line.
    """
    data, dropped, opener_kept = drop_comment_delimiters(raw)
    marker = comment_prefix(data, skip_first=opener_kept)
    if marker:
        data = lift_out_of_comment(data, marker)
    return data, marker, [
        "drop-comment-delimiters" if dropped else None,
        "lift-out-of-comment" if marker else None,
    ]


def comment_prefix(data, skip_first=False):
    """The comment marker every line of a span carries, or None.

    A licence text lifted out of a source header keeps that file's comment
    syntax (``*``, ``#``, ``//``). The marker is the language's way of writing
    a comment, not part of the licence, so rank 3 lifts the text out of it
    (below); the marker is reported so the gate can say it did. With
    ``skip_first``, the first line is the one a comment's opener stood on and
    is not asked to carry the marker.
    """
    lines = [l for l in data.decode("utf-8").splitlines() if l.strip()]
    if skip_first:
        lines = lines[1:]
    if not lines:
        return None
    for marker in ("*", "#", "//", ";;", "--", ";"):
        if all(l.lstrip().startswith(marker) for l in lines):
            return marker
    return None


def lift_out_of_comment(data, marker):
    """Drop the comment marker (and one following space) from every line.

    Only at rank 3: the text was taken from inside a source file's comment, so
    the marker belongs to the file's syntax. Leaving it in would put ``*`` down
    the left edge of the notice file and would make ``LICENSES/<id>.txt`` --
    which is meant to be that identifier's canonical text -- disagree with the
    SPDX template. Trailing whitespace goes with it: a comment block's padding
    is the same artefact. Indentation inside the licence text is kept.
    """
    out = []
    for line in data.decode("utf-8").split("\n"):
        stripped = line.lstrip()
        if stripped.startswith(marker):
            stripped = stripped[len(marker):]
            if stripped.startswith(" "):
                stripped = stripped[1:]
            out.append(stripped.rstrip())
        else:
            out.append(line.rstrip())
    while out and not out[-1]:
        out.pop()
    return ("\n".join(out) + "\n").encode("utf-8")


def line_count(data):
    body = data[:-1] if data.endswith(b"\n") else data
    return len(body.split(b"\n"))


OUTSIDE_WHY = (
    "stage 7 conclusion did not ask a person about this file (gate_scope outside: "
    "it is not built into a unit you provide and it is not the file the ranked search "
    "takes the text from), so nobody confirmed what it is licensed under"
)


def handed_not_in_utf8(run_dir, option):
    """The lines a text candidate hands over that are not UTF-8, by file.

    ``{path: [line numbers]}``, empty when every byte handed over is UTF-8. Only
    the lines the candidate takes count: the whole file at rank 1, the matched
    span at ranks 2 and 3, each declaring line at rank 4.
    """
    if option["tier"] == 5:
        return {}
    if option["tier"] == 4:
        places = [(p["path"], p["start_line"], p["end_line"])
                  for p in option["declarations"]]
    elif option["tier"] == 1:
        places = [(option["path"], None, None)]
    else:
        places = [(option["path"], option["start_line"], option["end_line"])]
    out = {}
    for path, start, end in places:
        if start is None:
            bad = lines_not_in_utf8(raw_bytes(run_dir, path))
        else:
            bad = lines_not_in_utf8(raw_span(run_dir, path, start, end)[:-1], start)
        if bad:
            out.setdefault(path, [])
            out[path] = sorted(set(out[path]) | set(bad))
    return out


def read_as_of(needs, read_as, agreed=None):
    """The record's account of how each file not in UTF-8 was read.

    ``agreed`` maps a path whose lines read the same in every encoding they can
    be read in to the one they were read in (chosen by the rule); ``read_as``
    maps a path to the encoding a person chose; a path in neither is still to
    be chosen (the plan's rows say which), recorded as null.
    """
    agreed = agreed or {}
    out = []
    for path in sorted(needs):
        entry = {"path": path, "encoding": agreed.get(path) or read_as.get(path),
                 "lines_not_in_utf8": needs[path]}
        if entry["encoding"]:
            entry["chosen_by"] = "rule" if path in agreed else "person"
        out.append(entry)
    return out


def declaration_from(run_dir, option, read_as):
    """Rank 4: the declaring lines as the group's text, and their provenance.

    Each line is taken the way rank 3 takes a span -- the matched lines only,
    lifted out of the comment -- and the same wording is put in once, in the
    order first read, with every place it was read kept as a source.
    """
    kept, order = {}, []
    for place in option["declarations"]:
        path, start, end = place["path"], place["start_line"], place["end_line"]
        raw = span(run_dir, path, start, end, read_as.get(path))
        lifted, _marker, uncommented = out_of_comment(raw)
        data, convention = to_convention(lifted)
        statement = data.decode("utf-8").rstrip("\n")
        if not statement.strip():
            continue
        changes = [
            "strip-utf8-bom" if start == 1 and has_bom(run_dir, path) else None,
            ("decode-to-utf8"
             if not is_utf8(raw_span(run_dir, path, start, end)) else None),
            *uncommented,
            *convention,
            "add-final-newline" if span_adds_final_newline(run_dir, path, end) else None,
        ]
        source = {"path": path,
                  "content_hash": content_hash(raw_bytes(run_dir, path)),
                  "location": f"{start}-{end}"}
        line = kept.get(statement)
        if line is None:
            line = kept[statement] = {"statement": statement, "sources": [],
                                      "changes": set()}
            order.append(line)
        line["sources"].append(source)
        line["changes"].update(c for c in changes if c)
    if not order:
        sys.exit(f"transform_report: the lines declaring a licence first read in "
                 f"{option['path']} are empty once lifted out of their comments "
                 f"-- fail closed")
    lines = []
    for line in order:
        lines.append({
            "statement": line["statement"],
            "sources": line["sources"],
            "transforms": applied(
                *line["changes"],
                "merge-same-declaration" if len(line["sources"]) > 1 else None),
        })
    data = "".join(line["statement"] + "\n" for line in lines).encode("utf-8")
    first = lines[0]["sources"][0]
    return data, {
        "tier": 4,
        "tier_name": TIER_NAMES[4],
        "path": first["path"],
        "content_hash": first["content_hash"],
        "location": first["location"],
        "extent": "declaration-lines",
        "transforms": applied(*{name for line in lines for name in line["transforms"]}),
        "why": ("no file in the package carries the full text; the package "
                "states the licence with these lines, which are carried in its "
                "place as upstream wrote them, and LICENSES/ gets no file for it"),
        "declaration_lines": lines,
    }


def text_from(run_dir, option, read_as=None):
    """The bytes a text candidate hands over, and its provenance for the record.

    ``read_as`` maps a file whose handed-over bytes are not UTF-8 to the
    encoding they are read in: the one a person chose, or, while the plan is
    being made and nobody has chosen, ``SHAPE_ONLY`` -- enough for the shape of
    the text (its lines, its comment marker), which is the same whichever
    encoding is chosen. Such a file adds ``decode-to-utf8`` to the transforms,
    and the provenance says how it was read (``read_as``).
    """
    read_as = read_as or {}
    needs = handed_not_in_utf8(run_dir, option)
    agreed = agreed_readings(run_dir, needs)
    reading = {path: agreed.get(path) or read_as.get(path, SHAPE_ONLY) for path in needs}
    data, provenance = shaped_text(run_dir, option, reading)
    if needs:
        provenance["transforms"] = applied(*provenance["transforms"], "decode-to-utf8")
        provenance["read_as"] = read_as_of(needs, read_as, agreed)
    return data, provenance


def shaped_text(run_dir, option, reading):
    """``text_from`` with every file not in UTF-8 read as ``reading`` says."""
    path, tier = option.get("path"), option["tier"]
    if tier == 5:
        return b"", {
            "tier": 5,
            "tier_name": TIER_NAMES[5],
            "path": None,
            "content_hash": None,
            "location": None,
            "extent": "nothing",
            "transforms": [],
            "why": NOTHING_WHY,
        }
    if tier == 4:
        return declaration_from(run_dir, option, reading)
    encoding = reading.get(path)
    bom = "strip-utf8-bom" if has_bom(run_dir, path) else None
    file_hash = content_hash(raw_bytes(run_dir, path))
    if tier == 1:
        data, convention = to_convention(load_verbatim(run_dir, path, encoding))
        # Both deliverables end the text with a line break (the LICENSES/ file
        # is written with one, and the notice file goes on to a new line).
        return data, {
            "tier": 1,
            "tier_name": TIER_NAMES[1],
            "path": path,
            "content_hash": file_hash,
            "location": f"1-{line_count(data)}",
            "extent": "whole-file",
            "transforms": applied(
                bom, *convention,
                None if data.endswith(b"\n") else "add-final-newline"),
            "why": "a licence document (decided by content, not by name or directory); the whole document is the text",
        }
    start, end = option["start_line"], option["end_line"]
    bom = bom if start == 1 else None
    newline = ("add-final-newline" if span_adds_final_newline(run_dir, path, end)
               else None)
    if tier == 2:
        data, convention = to_convention(span(run_dir, path, start, end, encoding))
        return data, {
            "tier": 2,
            "tier_name": TIER_NAMES[2],
            "path": path,
            "content_hash": file_hash,
            "location": f"{start}-{end}",
            "extent": "matched-span",
            "comment_prefix": None,
            "transforms": applied(bom, *convention, newline),
            "why": "prose in the distribution (a README or a document page) carries the full text",
        }
    raw = span(run_dir, path, start, end, encoding)
    lifted, marker, uncommented = out_of_comment(raw)
    data, convention = to_convention(lifted)
    return data, {
        "tier": 3,
        "tier_name": TIER_NAMES[3],
        "path": path,
        "content_hash": file_hash,
        "location": f"{start}-{end}",
        "extent": "matched-span",
        "comment_prefix_stripped": marker,
        "transforms": applied(bom, *uncommented, *convention, newline),
        "why": "a source file's header comment carries the full text; the comment marker is the file's syntax, not the licence",
    }


def text_options(lic, findings, sources, paths, scope_of, answered=None):
    """Every file carrying ``lic``'s full text, down all the ranks.

    The first is the default: the file the ranked search takes, which stage 7
    conclusion asked a person about. No text and no declaring line anywhere
    gives the one rank 5 option (nothing stands in); a default from a file
    stage 7 did not ask about fails closed. A candidate
    below it whose file stage 7 did not ask about is listed and cannot be chosen:
    choosing it would hand over a text from a file no person looked at.
    """
    found = license_text_source.choose(lic, findings, sources, paths, answered)
    if found["path"] is None:
        # Neither a full text nor a line declaring the licence anywhere in the
        # package (a person concluded it at stage 7 from what the package does
        # not hold). The report carries what the package holds -- the group's
        # copyright notices, and no text -- and the auxiliary documents hand the
        # text to whoever provides the software. Nothing is taken from outside
        # the package, and the run does not stop over it. The one option is
        # that nothing stands in.
        return [{
            "id": NOTHING_ID,
            "tier": 5,
            "tier_name": TIER_NAMES[5],
            "selectable": True,
        }], found["tried"]
    for path in found.get("paths") or [found["path"]]:
        if (scope_of or {}).get(path) == "outside":
            sys.exit(
                f"transform_report: the text of {lic!r} would come from "
                f"{path}, which stage 7 conclusion did not ask a person about "
                f"(gate_scope outside) -- a conclusion changed at stage 7 moved the text "
                f"to a file nobody looked at; assemble stage 7 conclusion's final again "
                f"with --interpretation and --scan, which asks about this file inside "
                f"that gate (exit 7) -- fail closed"
            )
    if found["tier"] == 4:
        # No file carries the full text, so there is nothing else to choose:
        # the one option is the declaring lines.
        return [{
            "id": "declaration-lines",
            "path": found["path"],
            "tier": 4,
            "tier_name": TIER_NAMES[4],
            "start_line": found["location"]["start_line"],
            "end_line": found["location"]["end_line"],
            "selectable": True,
            "declarations": [{"path": path, **location}
                             for path, location in found["declarations"]],
        }], found["tried"]
    options = []
    for found_one in license_text_source.candidates(lic, findings, sources, paths):
        option = {
            "id": found_one["path"],
            "path": found_one["path"],
            "tier": found_one["tier"],
            "tier_name": TIER_NAMES[found_one["tier"]],
            "start_line": found_one["location"]["start_line"],
            "end_line": found_one["location"]["end_line"],
            "selectable": True,
        }
        if (scope_of or {}).get(option["path"]) == "outside":
            option["selectable"] = False
            option["why_not_selectable"] = OUTSIDE_WHY
        options.append(option)
    if not options or options[0]["path"] != found["path"]:
        sys.exit(
            f"transform_report: the candidates for {lic!r} do not start with the file "
            f"the ranked search takes ({found['path']}) -- the two orders have come "
            f"apart; fail closed"
        )
    return options, found["tried"]


COMMENT_MARKERS = ("*", "#", "//", ";;", "--", ";")


def as_written(run_dir, path, start, end, read, encoding=None):
    """A notice or an author line as the file stage 2 fetched writes it.

    ``read`` is the scanner's reading of lines ``start``..``end`` of ``path``.
    The recipient is given the source's characters, not the scanner's: the
    scanner writes every character in ASCII before it reads a copyright line
    (``Gaëtan`` as ``Gaetan``, ``(C)`` as ``(c)``). The reading only finds
    them (notice_spelling.locate_as_written). A notice that runs over lines
    loses the comment marker its later lines start with, and its runs of
    spaces and line breaks become one space.

    Returns ``(text, transforms)``. When the characters cannot be found --
    lines not in UTF-8 that read differently in the encodings they can be read
    in and whose encoding nobody has chosen (``encoding``, a person's answer
    to the file's encoding row), a reading not found exactly once, a span holding
    a hidden character -- the scanner's reading is kept and says so
    (``scanner-reading``): the plan and the record show it, and nothing stops.
    """
    text, transforms, _encoding = as_written_with_encoding(run_dir, path, start, end,
                                                           read, encoding)
    return text, transforms


def as_written_with_encoding(run_dir, path, start, end, read, encoding=None):
    """``as_written``, and the encoding the lines not in UTF-8 were read in.

    Returns ``(text, transforms, encoding)``. The encoding is None when every
    line taken is UTF-8, or when the scanner's reading is kept. A notice's
    place keeps it in the record (``sources[].read_as``), so stage 10 reads
    the lines again in that encoding alone (``notice_in_source``) and a
    copying that made the characters in another encoding cannot pass.
    """
    def scanners():
        text = " ".join(read.split())
        return text, ["scanner-reading",
                      "collapse-whitespace" if text != read else None], None
    if not start or not end:
        return scanners()
    raw = raw_span(run_dir, path, start, end)[:-1]
    decoded = None
    if is_utf8(raw):
        text, encoding = raw.decode("utf-8"), None
    else:
        # Lines not in UTF-8 are read without asking when every encoding
        # they can be read in gives the same characters (ISO-8859-1's
        # "Gaëtan" reads the same in the three Latin encodings and in none of
        # the others), as a text's lines are; the lines that are UTF-8 stay
        # UTF-8. When the readings differ, the scanner's reading is kept.
        numbers = lines_not_in_utf8(raw, start)
        encoding = agreed_encoding(asked_lines(run_dir, path, numbers)) or encoding
        if encoding is None:
            return scanners()
        text = "\n".join(line.decode("utf-8") if is_utf8(line) else line.decode(encoding)
                         for line in raw.split(b"\n"))
        decoded = "decode-to-utf8"
    place = locate_as_written(text, read)
    if place is None:
        return scanners()
    lines = text[place[0]:place[1]].split("\n")
    lifted = False
    for n in range(1, len(lines)):
        line = lines[n].lstrip()
        marker = next((m for m in COMMENT_MARKERS if line.startswith(m)), None)
        if marker:
            line, lifted = line[len(marker):], True
        lines[n] = line
    joined = " ".join(lines)
    shown = " ".join(joined.split())
    return shown, [decoded, "lift-out-of-comment" if lifted else None,
                   "collapse-whitespace" if shown != joined or len(lines) > 1 else None], \
        encoding


def awaited_lines(run_dir, path, start, end):
    """The lines ``start``..``end`` of ``path`` whose encoding is the person's to say.

    The lines not in UTF-8 that read differently in the encodings they can be
    read in (`agreed_encoding` finds none); empty when every line is UTF-8 or
    reads the same in every encoding. A notice or an author line on such
    lines waits on the file's encoding row, as a text does.
    """
    if not start or not end:
        return []
    numbers = lines_not_in_utf8(raw_span(run_dir, path, start, end)[:-1], start)
    if not numbers or agreed_encoding(asked_lines(run_dir, path, numbers)):
        return []
    return numbers


def distinct_notices(lic, paths, findings, run_dir, read_as=None):
    """The group's distinct copyright notices, each with a stable id.

    The ids number the notices in the order the files are read
    (``notice:<id>:<n>``), so they stay the same whatever text the person
    picks; the attribution file lists them in character order.

    Notices that are the same apart from spelling are put in once, and every
    spelling read is kept (``spellings``, in the order read; each source names
    the one it carries when there is more than one), so the plan can show them
    and the person can choose another: nothing is merged out of sight. A
    finding whose text is empty is counted, not
    dropped silently.
    """
    seen, order, examined, empty = {}, [], 0, 0
    for path in paths:
        finding = findings.get(path)
        if not finding:
            continue
        for notice in finding.get("copyrights", []):
            examined += 1
            read = " ".join(notice.get("statement", "").split())
            if not read:
                empty += 1
                continue
            # Notices are told apart on the scanner's reading, the same for
            # every file whatever characters each one writes.
            key = norm_notice(read)
            loc = notice.get("location") or {}
            statement, changes, encoding = as_written_with_encoding(
                run_dir, path, loc.get("start_line"), loc.get("end_line"),
                notice.get("statement", ""), (read_as or {}).get(path))
            awaited = awaited_lines(run_dir, path, loc.get("start_line"), loc.get("end_line"))
            source = {
                "path": path,
                "content_hash": finding.get("content_hash"),
                "location": f"{loc.get('start_line')}-{loc.get('end_line')}",
            }
            if encoding:
                # How this place's lines not in UTF-8 were read: stage 10
                # reads them again in this encoding alone (notice_in_source).
                source["read_as"] = encoding
            record = seen.get(key)
            if record is None:
                record = seen[key] = {
                    "id": f"notice:{lic}:{len(order) + 1}",
                    "key": key,
                    "holder": notice.get("holder"),
                    "sources": [],
                    "spellings": [],
                    "awaits": {},
                }
                order.append(record)
            spelling = next((s for s in record["spellings"]
                             if s["statement"] == statement), None)
            if spelling is None:
                spelling = {"statement": statement, "changes": []}
                record["spellings"].append(spelling)
            # A spelling read in several places carries every change made to
            # any of them.
            spelling["changes"] = [name for name in TRANSFORMS
                                   if name in spelling["changes"] or name in changes]
            source["statement"] = statement
            record["sources"].append(source)
            if awaited:
                record["awaits"].setdefault(path, set()).update(awaited)
    for record in order:
        if len(record["spellings"]) == 1:
            for source in record["sources"]:
                del source["statement"]
        record["statement"] = record["spellings"][0]["statement"]
        record["transforms"] = notice_transforms(record, 0)
    return order, examined, empty


def notice_transforms(record, spelling_index):
    """The changes made to a notice put in with one of its spellings."""
    return applied(
        *record["spellings"][spelling_index]["changes"],
        "merge-same-notice" if len(record["sources"]) > 1 else None)


def holder_names_of(notices):
    names = set()
    for record in notices:
        for name in re.split(r",\s*|\s+and\s+", record.get("holder") or ""):
            if name.strip():
                names.add(name.strip().lower())
    return names


PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}


def cut_inside_a_phrase(text):
    """Whether the scanner's span starts or ends inside a bracket or a quotation.

    A name the scanner found stands on its own: a bracket it opens, it closes
    ("Gilles Vollant (info@winimage.com)"), and a double quotation mark comes
    in pairs. A span that opens a bracket without closing it, closes one it did
    not open, or holds one double quotation mark was cut from a sentence --
    zlib's ``zconf.h`` says "extract .gz files created by gzip. (Files created
    by minigzip can ...", and the scanner reads "created by" as naming an
    author, so it takes "gzip. (Files". The single quotation mark is not
    counted: it is the apostrophe of "O'Brien".
    """
    depth = {opening: 0 for opening in PAIRS}
    closing = {close: opening for opening, close in PAIRS.items()}
    for char in text:
        if char in depth:
            depth[char] += 1
        elif char in closing:
            if depth[closing[char]] == 0:
                return True
            depth[closing[char]] -= 1
    return any(depth.values()) or text.count('"') % 2 == 1


WHY_NOT_A_NAME = (
    "the scanner took this from inside a sentence: it opens a bracket or a "
    "quotation it does not close, or closes one it did not open, so it is not "
    "read as a name"
)


def author_lines(lic, paths, findings, authors_by_path, notices, run_dir, read_as=None):
    """Every author line in the group's files, with a stable id, and the
    detections that are not names.

    A line whose name a notice already names as a rights holder is kept as
    well, marked ``names_a_holder``: the plan shows it as a row left out by
    default rather than skipping it.

    A detection cut from inside a sentence (``cut_inside_a_phrase``, on the
    text as the file writes it) is not an author line: the plan does not show
    it as a name the person might treat as a rights holder. It is returned
    apart, with where it was found, so the record keeps it and counts it.
    """
    holder_names = holder_names_of(notices)
    out, fragments = [], []
    for path in paths:
        for author in authors_by_path.get(path, []):
            raw = author.get("author") or ""
            read = " ".join(raw.split())
            if not read:
                continue
            name, changes = as_written(run_dir, path, author.get("start_line"),
                                       author.get("end_line"), raw,
                                       (read_as or {}).get(path))
            if cut_inside_a_phrase(name):
                fragments.append({
                    "text": name,
                    "path": path,
                    "content_hash": (findings.get(path) or {}).get("content_hash"),
                    "location": f"{author.get('start_line')}-{author.get('end_line')}",
                    "why_not_a_name": WHY_NOT_A_NAME,
                })
                continue
            awaited = awaited_lines(run_dir, path, author.get("start_line"),
                                    author.get("end_line"))
            out.append({
                "id": f"author:{lic}:{len(out) + 1}",
                "name": name,
                "path": path,
                "content_hash": (findings.get(path) or {}).get("content_hash"),
                "location": f"{author.get('start_line')}-{author.get('end_line')}",
                "transforms": applied(*changes),
                # The holders are the scanner's reading, so the name is
                # compared on the scanner's reading too.
                "names_a_holder": read.lower() in holder_names,
                "awaits": {path: set(awaited)} if awaited else {},
            })
    return out, fragments


def notices_in_text(option, findings):
    """The copyright notices stage 5 found inside the span a text candidate takes.

    The notices interpretation found in the text's file, within the lines
    handed over -- the whole file for a licence document, the matched span
    otherwise. They decide nothing that is written: the group's list is made
    without them. They are what the holders of the list
    are held against for the screen (``holders_against_text``), so a person
    can see which holders the text itself names without reading the two side
    by side.
    """
    if option.get("tier") in (None, 4, 5):
        # Declaring lines are not a licence text, and at rank 5 nothing is
        # carried: neither carries a notice of its own.
        return []
    finding = findings.get(option["path"]) or {}
    whole = option["tier"] == 1
    out = []
    for notice in finding.get("copyrights", []):
        statement = " ".join((notice.get("statement") or "").split())
        loc = notice.get("location") or {}
        start, end = loc.get("start_line"), loc.get("end_line")
        if not statement or not start or not end:
            continue
        if not whole and (start < option["start_line"] or end > option["end_line"]):
            continue
        out.append({
            "path": option["path"],
            "content_hash": finding.get("content_hash"),
            "location": f"{start}-{end}",
            "statement": statement,
            "holder": notice.get("holder") or "",
        })
    return out


def holders_against_text(notices, in_text):
    """Whether the rights holders of each notice of the group's list are named
    by a notice inside the bundled text.

    ``notices`` are the list as built; ``in_text`` the notices inside the text
    (``notices_in_text``). A holder is split into names at "," and "and", and
    each name is compared apart from case, accents and spacing
    (``holder_names``), so "Jean-loup Gailly, Mark Adler" is named by the
    text's "Jean-loup Gailly and Mark Adler". Each notice gets
    ``holders_in_text``: true when every name of its holder is named, false
    otherwise, and false when no holder was read (a line the person added).
    It only tells the group's screen: nothing in the list depends on it, and a
    name such as "Foo, Inc." is split too, so it may be said not to be named.
    Returns the counts the screen prints.
    """
    named = set()
    for notice in in_text:
        named.update(holder_names(notice["holder"]))
    for notice in notices:
        names = holder_names(notice.get("holder") or "")
        notice["holders_in_text"] = bool(names) and names <= named
    count = sum(1 for notice in notices if notice["holders_in_text"])
    return {"text_notices": len(in_text), "named": count,
            "not_named": len(notices) - count}


def group_facts(lic, units, run_dir, findings, authors_by_path, sources, shipped,
                scope_of=None, read_as=None, answered=None):
    """Everything one attribution group can be built from, before any choice.

    ``read_as`` is the encoding a person chose for each file not in UTF-8; the
    plan is made without it (the shape alone), the build with it.
    """
    paths = [entry["path"] for entry in shipped if lic in decompose(entry["concluded"])]
    sides = text_sides(lic, findings, sources, paths, scope_of, answered)
    notices, examined, empty = distinct_notices(lic, paths, findings, run_dir, read_as)
    for side in sides:
        side["texts"] = describe_options(side, run_dir, findings, read_as)
    authors, fragments = author_lines(lic, paths, findings, authors_by_path, notices,
                                      run_dir, read_as)
    facts = {
        "license_id": lic,
        "units": units,
        "paths": paths,
        "options": sides[0]["options"],
        "tried": sides[0]["tried"],
        "texts": sides[0]["texts"],
        "in_text": sides[0]["in_text"],
        "notices": notices,
        "examined": examined,
        "empty": empty,
        "authors": authors,
        "not_names": fragments,
    }
    if len(sides) == 2:
        # `A WITH B` with its two texts searched apart: the licence's text is
        # the group's own options, the exception's text a second set.
        facts["part_id"] = sides[0]["part_id"]
        facts["exception"] = sides[1]
    return facts


def text_sides(lic, findings, sources, paths, scope_of, answered=None):
    """The group's texts: one set of options, or two for a split ``A WITH B``.

    ``[{"part_id", "options", "tried"}]``. ``part_id`` is None for a text that
    is the whole identifier's (the common case, and an ``A WITH B`` one file
    carries whole); for ``A WITH B`` searched as its parts
    (``license_text_source.choose_parts``) it is ``A`` and then ``B``. A part no
    file carries the text of has the one option that nothing stands in.
    """
    found_parts = license_text_source.choose_parts(lic, findings, sources, paths,
                                                   answered)
    if len(found_parts) == 1:
        options, tried = text_options(lic, findings, sources, paths, scope_of, answered)
        return [{"part_id": None, "options": options, "tried": tried}]
    sides = []
    for part, found in found_parts:
        if found["path"] is None:
            sides.append({"part_id": part, "tried": found["tried"], "options": [{
                "id": NOTHING_ID, "tier": 5, "tier_name": TIER_NAMES[5],
                "selectable": True}]})
            continue
        options, tried = text_options(part, findings, sources, paths, scope_of)
        sides.append({"part_id": part, "options": options, "tried": tried})
    return sides


def describe_options(side, run_dir, findings, read_as):
    """Each option's bytes and provenance (``{option id: (data, provenance)}``),
    and on each option what the plan shows of it: its changes and the encoding
    rows it waits on. The notices inside each option's text are kept on the
    side (``side["in_text"]``), for the holders the screen holds against it."""
    texts = {}
    side["in_text"] = {}
    for option in side["options"]:
        data, provenance = text_from(run_dir, option, read_as)
        if side["part_id"] and option["tier"] == 5:
            provenance["why"] = PART_NOTHING_WHY.format(part=side["part_id"])
        if side["part_id"]:
            provenance["part_id"] = side["part_id"]
        texts[option["id"]] = (data, provenance)
        option["transforms"] = provenance["transforms"]
        needs = handed_not_in_utf8(run_dir, option) if option.get("selectable") else {}
        for path in agreed_readings(run_dir, needs):
            del needs[path]
        if needs:
            # The file's encoding is the person's to say (an encoding row of
            # the plan); the option names the rows its text waits on.
            option["needs_encoding"] = [encoding_row_id(path) for path in sorted(needs)]
        side["in_text"][option["id"]] = notices_in_text(option, findings)
        option["copyright_lines_in_text"] = sum(
            1 for line in data.decode("utf-8").splitlines()
            if re.search(r"(?i)\bcopyright\b", line))
    return texts


def person_mark(choice):
    """What the record keeps of a person's choice: the reason, and where it is."""
    mark = {"reason": choice["reason"]}
    if choice.get("wording_ref"):
        mark["wording_ref"] = choice["wording_ref"]
    return mark


WHY_NOT_A_HOLDER = (
    "the scanner read the line as naming an author, not as a copyright notice, "
    "so there is no ground to treat it as a copyright claim"
)
WHY_ALREADY_A_HOLDER = (
    "a copyright notice of this group already names this person as a rights "
    "holder, so the name is not put in a second time"
)


def chosen_text(side, choice):
    """``(option, bytes, provenance)`` of the text a side's rule or person chose."""
    options = side["options"]
    chosen = options[0]
    if choice:
        chosen = next(o for o in options if o["id"] == choice["choice"])
    text, provenance = side["texts"][chosen["id"]]
    provenance = dict(provenance)
    provenance["other_candidates"] = [o["path"] for o in options if o is not chosen]
    provenance["tiers_passed_over"] = side["tried"]
    provenance["chosen_by"] = "person" if choice else "rule"
    if choice:
        provenance["decided_by_person"] = person_mark(choice)
    return chosen, text, provenance


def licence_file(name, provenance, data):
    """``[(LICENSES/ file name, bytes)]`` for one text: none when the text is
    the declaring lines (rank 4) or nothing (rank 5), since this version takes
    a licence's text only from the package."""
    if provenance["tier"] in (4, 5):
        return []
    return [(name, data if data.endswith(b"\n") else data + b"\n")]


def assemble_group(facts, text_choice=None, as_holders=None,
                   spelling=None, exception_choice=None, take_out=None, added=None,
                   approved=None):
    """One attribution group, built from its facts and the person's choices.

    ``text_choice``, ``exception_choice``, ``as_holders`` and
    ``spelling`` map an option or row id to the person's choice (with its
    reason). With none of them this is the group the rules make, which is what
    the plan shows as the default and what an approval of the default builds,
    byte for byte.

    Returns ``(text, group, files)``: the bytes that go under the group's
    notices, the record of the group, and the ``LICENSES/`` files the group
    puts there (``[(name, bytes)]``). A group whose ``A WITH B`` was searched
    as its two parts carries the licence's text and then the exception's
    (``exception_text``), and puts ``A.txt`` and ``B.txt`` under ``LICENSES/``
    -- one file per licence and per exception.
    """
    as_holders, spelling = as_holders or {}, spelling or {}
    take_out, approved = take_out or {}, approved or {}
    chosen, text, provenance = chosen_text(facts, text_choice)
    in_text = list(facts["in_text"].get(chosen["id"]) or [])
    exception = facts.get("exception")
    if exception:
        files = licence_file(facts["part_id"], provenance, text)
        e_chosen, e_text, e_provenance = chosen_text(exception, exception_choice)
        files += licence_file(exception["part_id"], e_provenance, e_text)
        in_text += exception["in_text"].get(e_chosen["id"]) or []
        text = text + (b"\n" if text and e_text else b"") + e_text
    else:
        files = licence_file(facts["license_id"], provenance, text)
    notices, left_out = [], []
    for notice in facts["notices"]:
        record = {key: value for key, value in notice.items()
                  if key in ("statement", "holder", "sources", "transforms")}
        if notice["id"] in take_out:
            # Out of the attribution file, and kept here: who took it out,
            # when, and why, with every place it was read (stage 10 reads it).
            mark = person_mark(take_out[notice["id"]])
            left_out.append({
                "statement": record["statement"],
                "holder": record.get("holder"),
                "sources": [{key: s[key] for key in ("path", "content_hash", "location")
                             if key in s} for s in record["sources"]],
                "why_left_out": WHY_TAKEN_OUT,
                "decided_by_person": {"by": approved.get("by"), "at": approved.get("at"),
                                      **mark},
            })
            continue
        choice = spelling.get(f"{notice['id']}:spelling")
        if choice:
            index = int(choice["choice"].split(":")[1]) - 1
            record["statement"] = notice["spellings"][index]["statement"]
            record["transforms"] = notice_transforms(notice, index)
            record["spelling_decided_by_person"] = person_mark(choice)
        notices.append(record)

    non_holders = []
    for author in facts["authors"]:
        if author["id"] in as_holders:
            notices.append({
                "statement": author["name"],
                "holder": author["name"],
                "sources": [{key: author[key]
                             for key in ("path", "content_hash", "location")}],
                "transforms": author["transforms"],
                "decided_by_person": person_mark(as_holders[author["id"]]),
            })
            continue
        record = {key: author[key]
                  for key in ("name", "path", "content_hash", "location")}
        record["why_not_a_rights_holder"] = (
            WHY_ALREADY_A_HOLDER if author["names_a_holder"] else WHY_NOT_A_HOLDER)
        non_holders.append(record)

    # The lines the person named, read from the files by this tool
    # (check_additions), after the notices the scanner read.
    if added:
        choice, made = added
        for statement, transforms, file_hash, path, location in made:
            notices.append({
                "statement": statement,
                "holder": None,
                "sources": [{"path": path, "content_hash": file_hash,
                             "location": location}],
                "transforms": transforms,
                "named_by_person": True,
                "decided_by_person": person_mark(choice),
            })

    # The list is written in the order of its characters, whatever order
    # the files were read in; the plan's rows keep the
    # order of reading, which their ids are numbered by.
    notices.sort(key=lambda n: (fold(n["statement"]), n["statement"]))

    group = {
        "license_id": facts["license_id"],
        "units": facts["units"],
        "license_text": provenance,
    }
    if exception:
        group["exception_text"] = e_provenance
    return text, {
        **group,
        # Whether the package's section of the attribution file holds this
        # group: set over all the groups (``mark_main``).
        "main": False,
        "copyright_notices": notices,
        "copyright_notices_left_out": left_out,
        "names_not_treated_as_rights_holders": non_holders,
        # Not shown on the plan (the person has nothing to choose about a cut
        # sentence), kept here so a reader of the record sees what was set aside.
        "detections_not_read_as_names": facts.get("not_names", []),
        # Whether each holder of the list is named by a notice inside the
        # bundled text: told on the group's screen, deciding nothing written.
        "holders_against_text": holders_against_text(notices, in_text),
        "tally": {
            "files_examined": len(facts["paths"]),
            "copyright_findings": facts["examined"],
            "empty_notice_findings": facts["empty"],
            "distinct_notices": len(facts["notices"]),
            "aggregated": len(notices),
            "author_lines_found": sum(
                1 for a in facts["authors"]
                if not a["names_a_holder"] and a["id"] not in as_holders),
            "author_lines_naming_a_holder": sum(
                1 for a in facts["authors"]
                if a["names_a_holder"] and a["id"] not in as_holders),
            "author_detections_not_read_as_names": len(facts.get("not_names", [])),
            "added_by_person": sum(1 for n in notices if n.get("decided_by_person")),
            "left_out_by_person": len(left_out),
        },
    }, files


def mark_main(groups):
    """Mark the group of the main licence: the first, in
    the conclusion's order, whose text is the whole of a file at the top of the
    package (a ``LICENSE``, a ``COPYING``). None is marked when no group's
    text is; the package's section then holds the name and the package's own
    documents alone. Two or more such groups is a shape this version does not
    take apart; the first is marked."""
    for group in groups:
        group["main"] = False
    for group in groups:
        if is_main_text(group["license_text"]):
            group["main"] = True
            return group
    return None


def is_main_text(provenance):
    """Whether a text is the whole of a file at the top of the package."""
    path = provenance.get("path") or ""
    return (provenance.get("tier") == 1 and provenance.get("extent") == "whole-file"
            and bool(PACKAGE_ROOT.match(path))
            and "/" not in PACKAGE_ROOT.sub("", path))


def default_main(facts):
    """The licence ``mark_main`` marks when every row keeps its default, or None."""
    for group in facts:
        # For a split `A WITH B`, the licence's text: the part's own options.
        provenance = group["texts"][group["options"][0]["id"]][1]
        if is_main_text(provenance):
            return group["license_id"]
    return None


def render(heading, groups, texts, documents=()):
    """ATTRIBUTION_NOTICES.txt: substance only -- no identifier, no provenance.

    The package's section comes first: the heading, the
    main licence's text (the group ``mark_main`` marked), the package's own
    documents at the top of the package, and the main licence's notices. Each
    other group follows a rule line: its text, the documents that go with it,
    then its notices. Within a section the parts are apart by a blank line.

    ``documents`` is the package's own documents put in whole, as
    ``(placed_after, bytes as read)``, in the order of the plan's rows (an
    ``AUTHORS`` after a ``NOTICE``). One at the top of the package
    (``placed_after`` is ``heading``) covers everything that is provided, so
    it is in the package's section. One below the top follows the text of
    the group it goes with (``placed_after`` is that group's text row), and
    one that goes with no group comes after all of them. No file name is
    written above a document: the groups carry no file name either, and the
    record keeps where each one came from (``legal_documents``: path and
    content hash).
    """
    rule = b"-" * RULE_WIDTH

    def ended(data):
        return data if not data or data.endswith(b"\n") else data + b"\n"

    def documents_after(row_id):
        return [data for placed_after, data in documents if placed_after == row_id]

    def notices_of(group):
        return b"".join(notice["statement"].encode("utf-8") + b"\n"
                        for notice in group["copyright_notices"])

    main = next((g for g in groups if g.get("main")), None)
    package = []
    if main:
        package.append(texts[main["license_id"]])
    package += documents_after("heading")
    if main:
        package += documents_after(f"license-text:{main['license_id']}")
        package.append(notices_of(main))
    sections = [[part for part in package if part]]
    # A rank 5 group carries no text; one with no notice and no document
    # either carries nothing at all, so it gets no section (the record still
    # lists it).
    for group in groups:
        if group is main:
            continue
        parts = [texts[group["license_id"]],
                 *documents_after(f"license-text:{group['license_id']}"),
                 notices_of(group)]
        sections.append([part for part in parts if part])
    sections += [[data] for data in documents_after(None)]

    out = [TITLE.encode("utf-8") + b"\n" + b"=" * len(TITLE) + b"\n\n",
           heading.encode("utf-8") + b"\n" + b"=" * RULE_WIDTH + b"\n"]
    # A rule line between two sections. With nothing in the package's section
    # (no main licence and no document at the top), the heading's own line
    # stands above the first group, and a rule right under it would part
    # nothing.
    for index, parts in enumerate(parts for parts in sections if parts):
        if index:
            out.append(b"\n" + rule + b"\n")
        out.append(b"\n".join(ended(part) for part in parts))
    blob = b"".join(out)
    return ended(blob)


# --- the plan the person approves before the build ---------------------------

PLAN_PATH = "stages/report-plan.json"
DECISIONS_PATH = "overrides/report.json"
NOTICES_PATH = "report/ATTRIBUTION_NOTICES.txt"

HEADING_RULE = (
    "the attribution file names the OSS and not its version (this stage's "
    "SKILL.md, Format): the SBOMs carry the version"
)
TEXT_RULE = (
    "the ranked search (licence document, then other prose, then a source "
    "header; coverage, then path order), shared with stage 7 conclusion"
)
DECLARATION_RULE = (
    "no file in the package carries the full text, so the lines the package "
    "wrote declaring the licence stand in its place, lifted out of their "
    "comments and the same wording put in once; LICENSES/ gets no file for it. "
    "In a file a person answered to the licence at stage 7 conclusion where "
    "the scanner read no line as that licence, the declaring lines are the "
    "lines the person answered on (person_answer names that answer)"
)
NOTHING_RULE = (
    "no file in the package carries the full text or a line declaring the "
    "licence, so nothing stands in its place: the group carries its copyright "
    "notices alone, LICENSES/ gets no file for it, and REPORT.md says the text "
    "is not prepared by this run and that whoever provides the software "
    "prepares it. This version takes a licence's text only from the package"
)
PART_TEXT_RULE = (
    "no file carries the whole expression's text as one match, so the "
    "licence's text and the exception's are searched apart, each by the ranked "
    "search shared with stage 7 conclusion; the licence's text comes first and "
    "the exception's after it, and each goes under LICENSES/ in a file of its own"
)
PART_NOTHING_RULE = (
    "no file in the package carries the full text of this part of the "
    "expression, while the other part's text is carried: nothing is written in "
    "this part's place, LICENSES/ gets no file for it, and REPORT.md says the "
    "text is not prepared by this run and that whoever provides the software "
    "prepares it"
)
NOTICE_RULE = (
    "every notice read in the files the group's provided files are is put in, "
    "whatever notices the licence's text carries: the list is made from those "
    "files alone and is not held against the text"
)
SPELLING_RULE = (
    "notices that are the same apart from spelling are put in once, in the "
    "spelling read first"
)
ENCODING_RULE = (
    "a file not written in UTF-8 is never guess-converted: "
    "its lines read differently in the encodings "
    "they can be read in, so the person says which reading is right, and "
    "nothing is built until they do"
)
AUTHOR_RULE = (
    "a line the scanner read as naming an author, not as a copyright notice, "
    "is not a copyright claim"
)
ADDED_RULE = (
    "the notices are the ones the scanner read in the group's files; a line "
    "the person names in one of those files (file and line) is put in with "
    "them, read from the file by this tool"
)
WHY_TAKEN_OUT = (
    "the person took it out of the attribution file, naming the file and the "
    "line it was read at, with the reason"
)
# The package's top directory, which the screens and the person name files
# from (`zlib.h` for `materials/upstream/zlib-1.3/zlib.h`).
PACKAGE_ROOT = re.compile(r"^materials/upstream/[^/]+/")
DOCUMENT_RULE = (
    "a document at the top of the package that is not source, that the "
    "scanner classified as a legal file or that interpretation found to be "
    "mainly licence text or mainly a list of authors (a NOTICE, a PATENTS, an "
    "AUTHORS), and that no licence's text row offers, is put in whole and "
    "verbatim, since it covers everything that is provided; a file a text row "
    "offers (as the text, a passage of it, or the lines declaring the "
    "licence) is where the authors put their licence and is settled on that "
    "row, not asked about again here"
)
DEEP_DOCUMENT_RULE = (
    "a document below the top of the package that is a document by the same "
    "marks as at the top (a NOTICE, a PATENTS, an AUTHORS or the licence file "
    "of a bundled part), with a file built into what is provided under its "
    "directory, is put in whole and verbatim, since the groups gather notices "
    "only from the files built into what is provided and a document is built "
    "into nothing; one with no such file under it is the document of a part "
    "this delivery does not carry, and is no candidate"
)


def read_scope_block(path, block):
    """One top-level block of the declaration, as a mapping of its keys.

    PyYAML when present; otherwise a reader for the block's own scalar keys
    only (a list under a key, such as build.steps, is not read).
    """
    text = Path(path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        found = (yaml.safe_load(text) or {}).get(block) or {}
        return found if isinstance(found, dict) else {}
    except ImportError:
        found = {}
        inside = False
        indent = None  # the block's own keys; a deeper line (build.env's) is not one
        for line in text.splitlines():
            body = line.split("#", 1)[0].rstrip()
            if not body.strip():
                continue
            if not line[0].isspace():
                inside = body.strip() == f"{block}:"
                indent = None
                continue
            depth = len(line) - len(line.lstrip())
            if inside and indent is None:
                indent = depth
            if (inside and depth == indent and ":" in body
                    and not body.strip().startswith("-")):
                key, value = body.strip().split(":", 1)
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                found[key.strip()] = value
        return found


def read_scope_platform(path):
    """The declaration's build.platform: the CPU what is provided was built for.

    The record keeps it so the recipients' guide and REPORT.md say which CPU
    they describe (the CPU screen of stage 1 scope says the run writes only the
    linux/amd64 part into the report and the SBOM). The SBOMs do not
    say it: neither SPDX 2.3 nor CycloneDX 1.6 has a field for a CPU.
    None when the declaration builds nothing (no steps, so no platform).
    """
    platform = read_scope_block(path, "build").get("platform")
    if platform is None or platform == "":
        return None
    if not isinstance(platform, str):
        sys.exit(f"transform_report: {path} declares build.platform that is not "
                 f"a string -- fail closed")
    return platform.strip()


def read_scope_package(path):
    """The declaration's package name and version, which the heading is made of.

    Read here rather than passed by the orchestrator, so the value the plan
    shows is the declared one and not a retyping of it. PyYAML when present;
    otherwise a reader for the top-level ``package:`` block only.
    """
    package = read_scope_block(path, "package")
    name, version = package.get("name"), package.get("version")
    if not isinstance(name, str) or not name.strip():
        sys.exit(f"transform_report: {path} declares no package.name -- fail closed")
    if version is None or not str(version).strip():
        sys.exit(f"transform_report: {path} declares no package.version -- fail closed")
    return {"name": name.strip(), "version": str(version).strip()}


def load_inputs(args, read_as=None):
    """The inputs both the plan and the build read, as the plan's facts.

    ``read_as`` (the build only) is the encoding the person chose for each file
    not in UTF-8; the plan reads those files for their shape alone.
    """
    conclusion_bytes = Path(args.conclusion).read_bytes()
    conclusion = json.loads(conclusion_bytes.decode("utf-8"))
    json.loads(Path(args.assessment).read_text(encoding="utf-8"))  # stop early if it is not JSON
    interpretation = json.loads(Path(args.interpretation).read_text(encoding="utf-8"))
    scan = json.loads(Path(args.scan).read_text(encoding="utf-8"))
    package = read_scope_package(args.scope)
    platform = read_scope_platform(args.scope)
    run_dir = Path(args.run_dir)

    findings = {f["path"]: f for f in interpretation.get("file_findings", [])}
    authors_by_path = {
        f["path"]: (f.get("raw_output") or {}).get("authors", [])
        for f in scan.get("scanned_files", [])
    }
    # Source or not is the scanner's own classification; the ranked search for
    # a licence text uses it to tell a document from a code file, never the
    # file's name or its directory.
    sources = license_text_source.scanner_sources(scan)
    shipped = conclusion.get("resolution_view", [])
    # Which files stage 7 asked a person about. A file without the field is
    # not read as "outside": the side that keeps a person's answer.
    scope_of = {f.get("path"): f.get("gate_scope")
                for f in conclusion.get("files", []) if f.get("gate_scope")}
    # The files whose value a person gave at stage 7, with the lines they
    # answered on. A licence the scanner never read in such a file is declared
    # there by those lines (rank 4), not missing from the package.
    answered = license_text_source.person_answers(conclusion.get("files", []))

    # Meaning order: the units in conclusion order, each expression decomposed
    # in its own order. Never alphabetical.
    ordered, units_of = [], {}
    for unit in conclusion.get("units", []):
        for lic in decompose(unit["concluded"]):
            if lic == "NOASSERTION":
                sys.exit("transform_report: NOASSERTION left in a concluded unit -- fail closed")
            if lic not in ordered:
                ordered.append(lic)
                units_of[lic] = []
            units_of[lic].append(unit["unit"])
    if not ordered:
        sys.exit("transform_report: no units you provide / licenses to attribute -- fail closed")

    facts = [group_facts(lic, units_of[lic], run_dir, findings, authors_by_path,
                         sources, shipped, scope_of, read_as, answered)
             for lic in ordered]
    return {"conclusion_bytes": conclusion_bytes, "package": package,
            "platform": platform, "facts": facts,
            "run_dir": run_dir,
            "documents": legal_documents(
                run_dir, findings, sources, authors_by_path,
                scanner_flagged(scan, "is_legal"),
                scanner_flagged(scan, "is_community"),
                [entry["path"] for entry in shipped],
                offered_as_text(facts))}


def scanner_flagged(scan, flag):
    """The files the scanner's --classify set ``flag`` true on (none without it)."""
    return {f["path"] for f in scan.get("scanned_files", [])
            if (f.get("raw_output") or {}).get(flag) is True}


def encoding_row_id(path):
    return f"encoding:{path}"


def asked_lines(run_dir, path, numbers):
    """``[(number, bytes)]``: the lines ``numbers`` of a file, as upstream wrote them."""
    raw_lines = raw_bytes(run_dir, path).split(b"\n")
    return [(n, raw_lines[n - 1]) for n in sorted(numbers)]


def readings(asked):
    """How ``asked`` (``[(number, bytes)]``) reads in each encoding in ENCODINGS.

    Returns ``(options, differ)``. ``options`` has one selectable option per
    distinct reading -- its id the first encoding (in ENCODINGS order) giving
    that reading, ``read_in`` every encoding that gives it -- and one option
    that cannot be chosen per encoding some line does not decode in. ``differ``
    is the numbers of the lines whose characters are not the same in every
    reading: the lines the person is asked about.
    """
    options, by_reading = [], {}
    for encoding in ENCODINGS:
        try:
            read = tuple(line.decode(encoding) for _n, line in asked)
        except UnicodeDecodeError:
            options.append({"id": encoding, "selectable": False,
                            "why_not_selectable": (
                                f"the lines not in UTF-8 hold bytes that {encoding} "
                                f"has no character for")})
            continue
        if read in by_reading:
            by_reading[read]["read_in"].append(encoding)
            continue
        by_reading[read] = {"id": encoding, "selectable": True, "read_in": [encoding]}
        options.append(by_reading[read])
    differ = [n for i, (n, _line) in enumerate(asked)
              if len({read[i] for read in by_reading}) > 1]
    return options, differ


def agreed_encoding(asked):
    """The encoding ``asked`` is read in without asking, or None.

    When every encoding the lines can be read in gives the same characters,
    there is nothing for a person to choose: the first of them reads them
    (the record says which). When none can read them, or two give different
    characters, it is the person's to say (an encoding row).
    """
    options, _differ = readings(asked)
    selectable = [o for o in options if o["selectable"]]
    return selectable[0]["id"] if len(selectable) == 1 else None


def agreed_readings(run_dir, needs):
    """``{path: encoding}`` for each file of ``needs`` (``{path: [line numbers]}``)
    whose lines read the same in every encoding they can be read in."""
    out = {}
    for path, numbers in needs.items():
        encoding = agreed_encoding(asked_lines(run_dir, path, numbers))
        if encoding:
            out[path] = encoding
    return out


def encoding_rows(run_dir, group, text_lands_in, emitted):
    """The encoding rows a group's text candidates wait on, not yet emitted.

    One row per file not in UTF-8 that a candidate the person can choose would
    hand bytes over from. Each encoding is an option the person can choose only
    when those lines decode in it; there is no default, since the tool does not
    guess. A candidate that cannot be chosen gets no row: its text is never built.
    """
    lines_of, lands_of = {}, {}
    for option in group["options"]:
        if not option.get("selectable"):
            continue
        needs = handed_not_in_utf8(run_dir, option)
        agreed = agreed_readings(run_dir, needs)
        for path, lines in needs.items():
            if path not in agreed:
                lines_of.setdefault(path, set()).update(lines)
                lands_of.setdefault(path, set()).update(text_lands_in)
    # A notice or an author line on lines whose encoding is the person's to
    # say waits on the same row: the attribution file is given its characters.
    for record in [*group["notices"], *group["authors"]]:
        for path, lines in record["awaits"].items():
            lines_of.setdefault(path, set()).update(lines)
            lands_of.setdefault(path, set()).add(NOTICES_PATH)
    rows = []
    for path in sorted(lines_of):
        row_id = encoding_row_id(path)
        if row_id in emitted:
            emitted[row_id]["lands_in"] = sorted(
                set(emitted[row_id]["lands_in"]) | lands_of[path])
            numbers = set(emitted[row_id]["lines_not_in_utf8"]) | lines_of[path]
            options, differ = readings(asked_lines(run_dir, path, numbers))
            emitted[row_id].update(lines_not_in_utf8=sorted(numbers),
                                   lines_read_differently=differ, options=options)
            continue
        numbers = sorted(lines_of[path])
        options, differ = readings(asked_lines(run_dir, path, numbers))
        row = {
            "id": row_id,
            "kind": "file-encoding",
            "path": path,
            "content_hash": content_hash(raw_bytes(run_dir, path)),
            "lines_not_in_utf8": numbers,
            "lines_read_differently": differ,
            "lands_in": sorted(lands_of[path]),
            "decided_by": "person",
            "rule": ENCODING_RULE,
            "default": None,
            "options": options,
        }
        emitted[row_id] = row
        rows.append(row)
    return rows


def legal_documents(run_dir, findings, sources, authors_by_path, legal_files,
                    community_files=frozenset(), shipped_paths=(),
                    taken_as_text=frozenset()):
    """The package's own legal and attribution documents, as plan candidates.

    A candidate is a file the scanner did not classify as source and that is
    an independent legal or attribution document, at any depth: the scanner
    classified it as a legal file (``is_legal``, written when the scan ran
    with ``--classify``; the scanner reads the name, as it does for source),
    or interpretation found it to be mainly licence text or mainly a list of
    authors (roles ``license`` and ``author``, read from the file's content).
    These marks decide; this tool keeps no list of names. A file that only
    carries a licence, a notice or an author line (a ``README``, a build file
    such as ``Makefile.in``, a manual page) is not such a document: its
    notices are scattered notices, which the groups gather from the files
    built into what is provided, and a file built into nothing is not shown
    to the person as something they might hand over. A community file the
    scanner names by its name alone (``CHANGELOG``, ``CONTRIBUTING``) is not
    one either; an ``AUTHORS`` is one by its lines (role ``author``).

    A file a licence's text row offers in any form (``taken_as_text``: the
    whole text, a passage, or the declaring lines) is no candidate: it is
    where the authors put their licence, the row settles how it goes in, and
    offering it here too would show the same file twice, once put in and once
    left out.

    A document below the top is not built into anything, and the groups
    gather notices only from the files built into what is provided, so what it
    says reaches the attribution file only as a document (a ``NOTICE`` is
    mostly neither licence text nor copyright notices). The files stage 8
    assessment counts for the condition File "NOTICE" (a name before its
    first dot of NOTICE, the whole tree searched) are all legal files to the
    scanner unless they are source. A document below the top with no file
    built into what is provided under its directory is the document of a part
    this delivery does not carry, so it is no candidate either: what is
    concluded is what is provided (``ships_under``, true on every row below
    the top, records that one is).
    """
    out = []
    for path in sorted(findings):
        m = re.match(r"^materials/upstream/[^/]+/(?P<rel>.+)$", path)
        if not m or path in sources or path in taken_as_text:
            continue
        deep = "/" in m["rel"]
        finding = findings[path]
        is_legal = path in legal_files
        roles = list(finding.get("roles") or [])
        if not (is_legal or "license" in roles or "author" in roles):
            continue
        carries = {
            "licenses": sum(1 for f in finding.get("licenses") or []
                            if f.get("kind") == "detection"),
            "copyrights": len(finding.get("copyrights") or []),
            "authors": len(authors_by_path.get(path) or []),
        }
        doc = {"path": path, "name": m["rel"],
               "content_hash": finding["content_hash"],
               "roles": roles,
               "scanner_legal": is_legal,
               "scanner_community": path in community_files,
               "carries": carries}
        if deep:
            # Only on a row below the top, so a plan whose documents are all at
            # the top keeps the bytes it had before deeper ones were offered.
            directory = path.rsplit("/", 1)[0] + "/"
            if not any(p.startswith(directory) for p in shipped_paths):
                continue
            doc["ships_under"] = True
        out.append(doc)
    return out


def document_place(doc, facts):
    """The plan row whose part of the attribution file a document follows.

    A document at the top of the package covers everything that is provided,
    as the licence document there does, so it comes right after the heading.
    One below the top goes with the group most of whose provided files are
    under its directory (the earlier group in the plan on a tie): that is the
    part it is the document of (a bundled part's ``COPYING`` goes with the
    group of the unit built from that part). None when no group has a
    provided file under it; such a document, if put in, comes after all the
    groups. Never "the whole package": what is concluded is what is provided.
    """
    if "ships_under" not in doc:
        return "heading"
    directory = doc["path"].rsplit("/", 1)[0] + "/"
    counts = [(sum(1 for p in group["paths"] if p.startswith(directory)), -index,
               group["license_id"]) for index, group in enumerate(facts)]
    best = max(counts, default=(0, 0, None))
    return f"license-text:{best[2]}" if best[0] else None


def offered_as_text(facts):
    """The files some licence's (or exception's) text row offers, in any form.

    A file the text row rests on is where the authors put their licence --
    the whole text, a passage of it, or the lines declaring it -- and the row
    decides how it goes into the attribution file. Every option counts, not
    the default alone, and there may be several such files at the top (a
    COPYING and a COPYING.LESSER, a LICENSE and a LICENSE.md): the plan never
    asks about one of them a second time as a document.
    """
    out = set()
    for group in facts:
        sides = [group["options"]]
        if group.get("exception"):
            sides.append(group["exception"]["options"])
        for options in sides:
            for option in options:
                if option.get("path"):
                    out.add(option["path"])
                out.update(d["path"] for d in option.get("declarations") or []
                           if d.get("path"))
    return out


def document_rows(run_dir, documents, facts, emitted):
    """One row per candidate document, and the encoding rows they wait on."""
    rows = []
    for doc in documents:
        path = doc["path"]
        include = {"id": "include", "selectable": True}
        data = raw_bytes(run_dir, path)
        lines = lines_not_in_utf8(data) if not is_utf8(data) else []
        if lines and not agreed_encoding(asked_lines(run_dir, path, lines)):
            # The whole file is handed over, so every line not in UTF-8 is
            # the person's to read, as for a text (no guess-conversion).
            row_id = encoding_row_id(path)
            if row_id in emitted:
                emitted[row_id]["lands_in"] = sorted(
                    set(emitted[row_id]["lands_in"]) | {NOTICES_PATH})
                numbers = set(emitted[row_id]["lines_not_in_utf8"]) | set(lines)
                options, differ = readings(asked_lines(run_dir, path, numbers))
                emitted[row_id].update(lines_not_in_utf8=sorted(numbers),
                                       lines_read_differently=differ, options=options)
            else:
                options, differ = readings(asked_lines(run_dir, path, lines))
                row = {
                    "id": row_id, "kind": "file-encoding", "path": path,
                    "content_hash": content_hash(data),
                    "lines_not_in_utf8": lines, "lines_read_differently": differ,
                    "lands_in": [NOTICES_PATH],
                    "decided_by": "person", "rule": ENCODING_RULE,
                    "default": None, "options": options,
                }
                emitted[row_id] = row
                rows.append(row)
            include["needs_encoding"] = [row_id]
        row = {
            "id": f"document:{path}",
            "kind": "legal-document",
            "path": path,
            "name": doc["name"],
            "content_hash": doc["content_hash"],
            "roles": doc["roles"],
            "scanner_legal": doc["scanner_legal"],
            "scanner_community": doc["scanner_community"],
            "carries": doc["carries"],
            "lands_in": [NOTICES_PATH],
            "rule": DEEP_DOCUMENT_RULE if "ships_under" in doc else DOCUMENT_RULE,
            "options": [include, {"id": "leave-out", "selectable": True}],
        }
        if "ships_under" in doc:
            row["ships_under"] = doc["ships_under"]
        placed_after = document_place(doc, facts)
        if placed_after:
            row["placed_after"] = placed_after
        row["decided_by"] = "rule"
        row["default"] = "include"
        rows.append(row)
    return rows


def plan_rows(package, facts, run_dir, documents=()):
    """The plan's rows: what goes where, the rule's default, and what may change."""
    emitted = {}
    rows = [{
        "id": "heading",
        "kind": "heading",
        "lands_in": [NOTICES_PATH],
        # The heading carries no duty to the recipient, and every option is
        # one the plan prepared: choosing another is the person's to decide,
        # not a departure that asks for a reason.
        "decided_by": "person",
        "rule": HEADING_RULE,
        "default": "name",
        "options": [
            {"id": "name", "value": package["name"], "selectable": True},
            {"id": "name-version", "value": f"{package['name']} {package['version']}",
             "selectable": True},
            # The person writes the heading: it reaches the decisions through
            # the wording file they confirm, never typed by the orchestrator.
            {"id": "written", "selectable": True},
        ],
    }]
    # Each document is a row where it lands in the attribution file: one at
    # the top in the package's section, after the main licence's text (right
    # after the heading when no licence's text is the whole of a file at the
    # top), one below it after its group's text.
    placed = {}
    for doc in documents:
        placed.setdefault(document_place(doc, facts), []).append(doc)
    for docs in placed.values():
        # An AUTHORS after a NOTICE, a PATENTS or a licence file: the licence's
        # own notice file sits next to its text. The
        # sort is stable, so the path order holds otherwise; the build and the
        # screens follow the rows' order.
        docs.sort(key=lambda doc: "author" in doc["roles"])
    main = default_main(facts)
    if main is None:
        rows += document_rows(run_dir, placed.get("heading", []), facts, emitted)
    for group in facts:
        lic = group["license_id"]
        row = {
            "id": f"license-text:{lic}",
            "kind": "license-text",
            "license_id": lic,
            "lands_in": [NOTICES_PATH, f"report/LICENSES/{lic}.txt"],
            "decided_by": "rule",
            "rule": TEXT_RULE,
            "default": group["options"][0]["id"],
            "options": [{key: option[key] for key in option}
                        for option in group["options"]],
        }
        exception = group.get("exception")
        if exception:
            # `A WITH B` searched as its two parts: this row is the licence's
            # text, the next the exception's, each with a file of its own.
            row["part_id"] = group["part_id"]
            row["lands_in"] = [NOTICES_PATH, f"report/LICENSES/{group['part_id']}.txt"]
            row["rule"] = PART_TEXT_RULE
            if carries_nothing(group):
                part_carries_nothing(row, group)
        elif declares_only(group):
            # The package carries no full text, so the declaring
            # lines go where the text would be and LICENSES/ gets no file.
            # The ranks that found nothing, and why, are on the row: the
            # person sees what was searched before the lines that stand in.
            row["lands_in"] = [NOTICES_PATH]
            row["rule"] = DECLARATION_RULE
            row["ranks_passed_over"] = [
                {"tier_name": t["tier_name"], "why": t["why"]} for t in group["tried"]]
        elif carries_nothing(group):
            # Neither a full text nor a declaring line: nothing is written in
            # the text's place and LICENSES/ gets no file. The ranks that found
            # nothing are on the row, as at rank 4, so the person sees what was
            # searched.
            row["lands_in"] = []
            row["rule"] = NOTHING_RULE
            row["ranks_passed_over"] = [
                {"tier_name": t["tier_name"], "why": t["why"]} for t in group["tried"]]
        # The file's encoding comes before the text that waits on it.
        rows += encoding_rows(run_dir, group, row["lands_in"], emitted)
        rows.append(row)
        if exception:
            e_row = {
                "id": f"exception-text:{lic}",
                "kind": "exception-text",
                "license_id": lic,
                "part_id": exception["part_id"],
                "lands_in": [NOTICES_PATH,
                             f"report/LICENSES/{exception['part_id']}.txt"],
                "decided_by": "rule",
                "rule": PART_TEXT_RULE,
                "default": exception["options"][0]["id"],
                "options": [{key: option[key] for key in option}
                            for option in exception["options"]],
            }
            if carries_nothing(exception):
                part_carries_nothing(e_row, exception)
            rows += encoding_rows(run_dir, {**exception, "notices": [], "authors": []},
                                  e_row["lands_in"], emitted)
            rows.append(e_row)
        if lic == main:
            rows += document_rows(run_dir, placed.get("heading", []), facts, emitted)
        rows += document_rows(run_dir, placed.get(f"license-text:{lic}", []),
                              facts, emitted)
        for notice in group["notices"]:
            row = {
                "id": notice["id"],
                "kind": "copyright-notice",
                "license_id": lic,
                "lands_in": [NOTICES_PATH],
                "decided_by": "rule",
                "rule": NOTICE_RULE,
                "statement": notice["statement"],
                "holder": notice["holder"],
                "sources": notice["sources"],
                "transforms": notice["transforms"],
            }
            if notice["awaits"]:
                # Shown as the scanner read it until the person says which
                # encoding the file is written in; built in that encoding.
                row["needs_encoding"] = [encoding_row_id(path)
                                         for path in sorted(notice["awaits"])]
            # Every notice is put in. The person may take
            # one out (the scanner read as a notice what is not one, or read
            # it short and the right lines are added instead), naming where it
            # was read, with the reason.
            row["default"] = "include"
            row["options"] = [{"id": "include", "selectable": True},
                              {"id": "leave-out", "selectable": True}]
            rows.append(row)
            if len(notice["spellings"]) > 1:
                # The notice is put in once; which of the spellings read is the
                # person's to choose.
                rows.append({
                    "id": f"{notice['id']}:spelling",
                    "kind": "notice-spelling",
                    "license_id": lic,
                    "notice": notice["id"],
                    "lands_in": [NOTICES_PATH],
                    "decided_by": "rule",
                    "rule": SPELLING_RULE,
                    "default": "spelling:1",
                    "options": [
                        {"id": f"spelling:{n}", "statement": s["statement"],
                         "selectable": True,
                         "transforms": notice_transforms(notice, n - 1)}
                        for n, s in enumerate(notice["spellings"], 1)],
                })
        for author in group["authors"]:
            row = {
                "id": author["id"],
                "kind": "author-line",
                "license_id": lic,
                "lands_in": [NOTICES_PATH],
                "decided_by": "rule",
                "rule": AUTHOR_RULE,
                "name": author["name"],
                "path": author["path"],
                "content_hash": author["content_hash"],
                "location": author["location"],
                "transforms": author["transforms"],
                "default": "not-a-rights-holder",
                "options": [{"id": "not-a-rights-holder", "selectable": True},
                            {"id": "rights-holder", "selectable": True}],
            }
            if author["names_a_holder"]:
                row["why_left_out"] = WHY_ALREADY_A_HOLDER
            if author["awaits"]:
                row["needs_encoding"] = [encoding_row_id(path)
                                         for path in sorted(author["awaits"])]
            rows.append(row)
        # Lines the person names, from the files concluded as this licence
        # (``files``): the tool reads them (``added_notice``), so no upstream
        # text passes through the orchestrator.
        rows.append({
            "id": f"add-line:{lic}",
            "kind": "added-line",
            "license_id": lic,
            "lands_in": [NOTICES_PATH],
            "decided_by": "rule",
            "rule": ADDED_RULE,
            "default": "none",
            "files": list(group["paths"]),
            "options": [{"id": "none", "selectable": True},
                        {"id": "lines", "selectable": True}],
        })
    rows += document_rows(run_dir, placed.get(None, []), facts, emitted)
    return rows


def part_carries_nothing(row, side):
    """A row for one part of a split ``A WITH B`` whose text no file carries:
    nothing lands, and the ranks that found nothing are on the row."""
    row["lands_in"] = []
    row["rule"] = PART_NOTHING_RULE
    row["ranks_passed_over"] = [
        {"tier_name": t["tier_name"], "why": t["why"]} for t in side["tried"]]


def declares_only(group):
    """Whether a group's text is the lines declaring its licence (rank 4)."""
    return group["options"][0]["tier"] == 4


def carries_nothing(group):
    """Whether the package carries neither a full text nor a declaring line
    for a group's licence (rank 5)."""
    return group["options"][0]["tier"] == 5


def add_licence_files(files, group_files):
    """Add one group's ``LICENSES/`` files to ``files`` (``{name: bytes}``).

    ``A`` alone and ``A WITH B`` searched as its parts both put ``A.txt``
    there. One name holds one text, so two different texts under one name stop
    the plan before a person approves it, and the build after a person's
    choice made them differ.
    """
    for name, data in group_files:
        if name in files and files[name] != data:
            sys.exit(f"transform_report: two groups put different texts under "
                     f"LICENSES/{name}.txt (one directory, one file per "
                     f"identifier) -- choose the same file for both texts -- fail closed")
        files[name] = data


def make_plan(inputs):
    """The plan as bytes: deterministic, so the build can make it again and compare."""
    plan = {
        "schema_version": "1",
        "based_on": {
            "path": "conclusion-result.json",
            "content_hash": content_hash(inputs["conclusion_bytes"]),
        },
        "package": inputs["package"],
        "rows": plan_rows(inputs["package"], inputs["facts"], inputs["run_dir"],
                          inputs["documents"]),
        # The groups as the rules build them: the same shape as the record's, so
        # the excerpt block quotes the plan's notices the way it quotes the
        # record's (`--group <id> --plan`).
        "attribution_groups": [],
    }
    files = {}
    for facts in inputs["facts"]:
        _text, group, group_files = assemble_group(facts)
        plan["attribution_groups"].append(group)
        add_licence_files(files, group_files)
    mark_main(plan["attribution_groups"])
    return (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def shape_of(rows):
    """The plan's rows without the characters an encoding answer changes.

    A notice or an author line that waits on a file's encoding is shown on the
    plan as the scanner read it and built in the encoding the person chose, so
    its characters and the changes made to them are not part of the shape the
    build compares; where it is, what it is and every choice offered are.
    """
    waiting = {row["id"] for row in rows if row.get("needs_encoding")
               and row["kind"] in ("copyright-notice", "author-line")}
    out = []
    for row in rows:
        if row["id"] in waiting:
            row = {k: v for k, v in row.items() if k not in ("statement", "name", "transforms")}
            if "sources" in row:
                row["sources"] = [{k: v for k, v in source.items()
                                   if k not in ("statement", "read_as")}
                                  for source in row["sources"]]
        elif row["kind"] == "notice-spelling" and row["notice"] in waiting:
            row = dict(row, options=[{k: v for k, v in option.items()
                                      if k not in ("statement", "transforms")}
                                     for option in row["options"]])
        out.append(row)
    return out


def in_package(path):
    """``path`` as the screens and the person name it: from the package's top
    directory (``zlib.h``), not the run's (``materials/upstream/zlib-1.3/zlib.h``)."""
    return PACKAGE_ROOT.sub("", path, count=1)


def parse_place(spec, paths):
    """``(path, start, end)`` for a place the person named, ``FILE:LINE`` or
    ``FILE:START-END``, the file being one of ``paths`` named from the package's
    top directory or from the run's. Raises ValueError with one sentence."""
    named, sep, lines = spec.rpartition(":")
    found = re.fullmatch(r"(\d+)(?:-(\d+))?", lines) if sep else None
    if not named or not found:
        raise ValueError(f"{spec!r} is not FILE:LINE or FILE:START-END")
    start, end = int(found.group(1)), int(found.group(2) or found.group(1))
    if start < 1 or end < start:
        raise ValueError(f"{spec!r} names no line")
    matches = [p for p in paths if p == named or in_package(p) == named]
    if not matches:
        raise NotNameable(f"{named!r} is not one of the files this can name")
    return matches[0], start, end


class NotNameable(ValueError):
    """A place whose file is not one of those the row lets the person name."""


def concluded_as(conclusion_bytes, named):
    """What stage 7 concluded for the file ``named`` (from the package's top
    directory or from the run's), or None when no file cell names it."""
    conclusion = json.loads(conclusion_bytes.decode("utf-8"))
    for cell in conclusion.get("files", []):
        path = cell.get("path")
        if path and (path == named or in_package(path) == named):
            return cell.get("concluded")
    return None


def not_in_group(spec, group, conclusion_bytes):
    """The sentence for a line to add that names a file outside the group: what
    stage 7 concluded for that file, and the way on when that is wrong."""
    named = spec.partition("=")[2].rpartition(":")[0]
    concluded = concluded_as(conclusion_bytes, named)
    said = (f"stage 7 concluded {named} as {concluded}" if concluded
            else f"stage 7 holds no conclusion for {named}")
    return (f"--choose {spec!r}: only a file concluded as {group} can be named "
            f"here, and {said}; when that conclusion is wrong, the group's screen "
            f"sends the run back to the license conclusions")


def lines_as_location(start, end):
    return f"{start}-{end}"


def added_notice(run_dir, path, start, end):
    """``(statement, transforms, content hash)`` of the lines ``start``..``end``
    of ``path``, as a notice put in from them: lifted out of the comment they
    are in, the spacing collapsed into one line. The tool reads the file
    itself, so what reaches the recipient is the file's characters, never
    text the orchestrator passed on. Raises ValueError with one sentence.
    """
    data = raw_bytes(run_dir, path)
    total = line_count(data)
    if end > total:
        raise ValueError(f"{in_package(path)} has {total} lines; line {end} is not one")
    raw = raw_span(run_dir, path, start, end)
    decoded = None
    if not is_utf8(raw):
        numbers = lines_not_in_utf8(raw[:-1], start)
        encoding = agreed_encoding(asked_lines(run_dir, path, numbers))
        if encoding is None:
            raise ValueError(
                f"{in_package(path)}, line {', '.join(map(str, numbers))} is not in "
                f"UTF-8 and reads differently in the encodings it can be read in; "
                f"nothing is guess-converted")
        raw = "\n".join(line.decode("utf-8") if is_utf8(line) else line.decode(encoding)
                        for line in raw[:-1].split(b"\n")).encode("utf-8") + b"\n"
        decoded = "decode-to-utf8"
    data, _marker, changes = out_of_comment(raw)
    lines = data.decode("utf-8").rstrip("\n").split("\n")
    lifted = "lift-out-of-comment" in changes
    for n, line in enumerate(lines):
        # A marker left on a line the span's own marker did not cover (the
        # first line of a block, a line of its own) is the file's syntax too.
        stripped = line.lstrip()
        marker = next((m for m in COMMENT_MARKERS if stripped.startswith(m)), None)
        if marker and not stripped.startswith("*/"):
            lines[n], lifted = stripped[len(marker):], True
    joined = " ".join(lines)
    statement = " ".join(joined.split())
    if not statement:
        raise ValueError(f"{in_package(path)}, {lines_phrase(start, end)} holds no "
                         f"text once the comment marks are taken off")
    return statement, applied(
        decoded, "drop-comment-delimiters" if "drop-comment-delimiters" in changes else None,
        "lift-out-of-comment" if lifted else None,
        "collapse-whitespace" if statement != joined or len(lines) > 1 else None,
    ), content_hash(raw_bytes(run_dir, path))


def lines_phrase(start, end):
    return f"line {start}" if start == end else f"lines {start}-{end}"


def taken_out_rows(plan_rows_of_group, path, line):
    """The notice rows of one group read at ``line`` of ``path``."""
    out = []
    for row in plan_rows_of_group:
        if row["kind"] != "copyright-notice":
            continue
        for source in row.get("sources") or []:
            first, _, last = source.get("location", "").partition("-")
            if (source.get("path") == path and first.isdigit()
                    and int(first) <= line <= int(last or first)):
                out.append(row)
                break
    return out


def check_additions(plan, chosen, run_dir):
    """The lines the person named to add, read from the files: each must hold
    text, and none may be a notice already put in (``problems``, and the
    notices they make, ``{row id: [(statement, transforms, hash, path,
    location)]}``)."""
    rows = {row["id"]: row for row in plan["rows"]}
    problems, made = [], {}
    for row_id, choice in chosen.items():
        row = rows[row_id]
        if row["kind"] != "added-line":
            continue
        lic = row["license_id"]
        put_in = set()
        for other in plan["rows"]:
            if other["kind"] == "copyright-notice" and other["license_id"] == lic \
                    and (chosen.get(other["id"]) or {}).get("choice") != "leave-out":
                put_in.add(norm_notice(other["statement"]))
        for place in choice.get("places") or []:
            first, _, last = place["location"].partition("-")
            try:
                notice = added_notice(run_dir, place["path"], int(first), int(last))
            except ValueError as error:
                problems.append(f"{row_id!r}: {error}")
                continue
            if norm_notice(notice[0]) in put_in:
                problems.append(f"{row_id!r}: {in_package(place['path'])}, "
                                f"{lines_phrase(int(first), int(last))} is a notice "
                                f"already put in for {lic}, so adding it changes "
                                f"nothing")
                continue
            made.setdefault(row_id, []).append((*notice, place["path"], place["location"]))
    return problems, made


def check_choices(plan, decisions, reference_ok=False):
    """The person's choices against the plan; every problem fails closed.

    A choice must name a row of this plan and one of that row's options, an
    option that can be chosen, and not the default (keeping the default is not
    a choice, and a no-op choice would carry a reason for nothing). Each
    departure carries the person's reason, confirmed through the wording file
    (the person edits and confirms it): a ``reason_wording`` still unfilled means apply_wording.py has
    not run.
    """
    rows = {row["id"]: row for row in plan["rows"]}
    chosen, problems = {}, []
    for choice in decisions.get("choices") or []:
        row = rows.get(choice.get("row"))
        if row is None:
            problems.append(f"{choice.get('row')!r} is not a row of the plan")
            continue
        if row["id"] in chosen:
            problems.append(f"{row['id']!r} is chosen twice")
            continue
        option = next((o for o in row["options"] if o["id"] == choice.get("choice")), None)
        if option is None:
            problems.append(f"{row['id']!r} has no option {choice.get('choice')!r} "
                            f"(the plan offers {[o['id'] for o in row['options']]})")
            continue
        if not option.get("selectable"):
            problems.append(f"{row['id']!r}: {option['id']!r} cannot be chosen -- "
                            f"{option.get('why_not_selectable')}")
            continue
        if option["id"] == row["default"]:
            problems.append(f"{row['id']!r}: {option['id']!r} is the default, so there "
                            f"is nothing to choose")
            continue
        if option["id"] == "written":
            if reference_ok:
                if not choice.get("value_wording"):
                    problems.append(f"{row['id']!r}: the heading the person writes "
                                    f"comes from the wording file; name it with "
                                    f"--value-wording {row['id']}=<name>")
                    continue
            else:
                value = choice.get("value")
                if not isinstance(value, str) or not value.strip() \
                        or value != value.strip() \
                        or any(ord(c) < 32 or ord(c) == 127 for c in value):
                    problems.append(f"{row['id']!r}: the heading written is not one "
                                    f"line of text ({value!r})")
                    continue
                if value == choice.get("reason"):
                    problems.append(f"{row['id']!r}: the heading and its reason are "
                                    f"one sentence; the wording names the two apart "
                                    f"(value: and reason:)")
                    continue
        if row["kind"] == "added-line":
            places = choice.get("places") or []
            named = [(p.get("path"), p.get("location")) for p in places]
            if not places:
                problems.append(f"{row['id']!r}: no file and line is named to add")
                continue
            if any(path not in row["files"] for path, _ in named):
                problems.append(f"{row['id']!r}: a line can be added only from a "
                                f"file concluded as {row['license_id']}")
                continue
            if len(set(named)) != len(named):
                problems.append(f"{row['id']!r}: one file and line is named twice")
                continue
        if "reason_wording" in choice and not reference_ok:
            problems.append(f"{row['id']!r}: the reason is still a reference "
                            f"({choice['reason_wording']!r}); run apply_wording.py "
                            f"with overrides/report-wording.yaml first")
            continue
        # A row the person decides has no default to depart from: the answer
        # is the choice itself, and a reason is the person's to add or not.
        if row["decided_by"] == "rule" \
                and not (reference_ok and choice.get("reason_wording")) \
                and not str(choice.get("reason") or "").strip():
            problems.append(f"{row['id']!r}: a departure from the default needs the "
                            f"person's reason")
            continue
        chosen[row["id"]] = choice
    # A text from a file not in UTF-8 is built only once the person has said
    # which encoding the file is written in; an encoding no chosen text waits on
    # changes nothing. Which rows are waited on is encoding_waits' rule, which
    # the plan's approval screen reads too (gate_values.py).
    waited_on = set()
    for kind, row, option_id, needed in encoding_waits(plan["rows"], chosen):
        waited_on.add(needed)
        if needed in chosen:
            continue
        lines = ", ".join(map(str, rows[needed]["lines_not_in_utf8"]))
        if kind == "text":
            problems.append(
                f"the text of {row['license_id']} ({option_id}) comes from "
                f"{rows[needed]['path']}, which is not in UTF-8 (line {lines}): "
                f"the person says which encoding it is written in "
                f"({needed}=<encoding>); nothing is guess-converted")
        elif kind == "document":
            problems.append(
                f"{row['path']} is put in whole and is not in UTF-8 (line "
                f"{lines}): the person says which encoding it is written in "
                f"({needed}=<encoding>); nothing is guess-converted")
        else:
            problems.append(
                f"{row['id']} is read from {rows[needed]['path']}, which is not "
                f"in UTF-8 (line {lines}) and reads differently in the encodings: "
                f"the person says which encoding it is written in "
                f"({needed}=<encoding>); nothing is guess-converted")
    for row_id, choice in chosen.items():
        row = rows[row_id]
        if row["kind"] == "file-encoding" and row_id not in waited_on:
            problems.append(f"{row_id!r}: no text chosen comes from that file, so "
                            f"its encoding changes nothing")
        # A notice's include is its default whatever text is chosen, so it is refused above as the default.
        if row["kind"] == "notice-spelling":
            notice_choice = (chosen.get(row["notice"]) or {}).get("choice")
            if notice_choice == "leave-out":
                problems.append(f"{row_id!r}: {row['notice']!r} is taken out with "
                                f"the choices made for {row['license_id']}, so its "
                                f"spelling changes nothing")
    return rows, chosen, problems


def cmd_plan(args):
    inputs = load_inputs(args)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_bytes(make_plan(inputs))
    return 0


def plan_these_inputs_make(args, step):
    """The plan's bytes, refused unless the inputs as they are now make them.

    Checked when the approval is recorded and again when the build starts, so a
    person never approves, and the build never builds from, a plan written from
    a conclusion (or any other input) that has since changed.
    """
    inputs = load_inputs(args)
    plan_bytes = make_plan(inputs)
    if Path(args.plan).read_bytes() != plan_bytes:
        sys.exit(f"transform_report: {args.plan} is not the plan these inputs make "
                 f"(an input changed after the plan was written), so {step} -- "
                 f"make the plan again and put it to the person -- fail closed")
    return inputs, plan_bytes


def cmd_build(args):
    inputs, plan_bytes = plan_these_inputs_make(args, "nothing was built")
    plan = json.loads(plan_bytes.decode("utf-8"))
    decisions_bytes = Path(args.decisions).read_bytes()
    decisions = json.loads(decisions_bytes.decode("utf-8"))
    approved_plan = decisions.get("plan") or {}
    if (approved_plan.get("path") != PLAN_PATH
            or approved_plan.get("content_hash") != content_hash(plan_bytes)):
        sys.exit(f"transform_report: {args.decisions} approves "
                 f"{approved_plan.get('path')!r} {approved_plan.get('content_hash')!r}, "
                 f"not this plan ({PLAN_PATH} {content_hash(plan_bytes)}) -- the "
                 f"person approved another plan -- fail closed")
    approved = decisions.get("approved") or {}
    if not approved.get("by") or not approved.get("at"):
        sys.exit(f"transform_report: {args.decisions} does not say who approved the "
                 f"plan and when -- fail closed")
    rows, chosen, problems = check_choices(plan, decisions)
    if not problems:
        more, made = check_additions(plan, chosen, inputs["run_dir"])
        problems += more
    if problems:
        sys.exit("transform_report: the choices in " + args.decisions
                 + " do not fit the plan -- fail closed:\n  - "
                 + "\n  - ".join(problems))
    read_as = {rows[row_id]["path"]: choice["choice"]
               for row_id, choice in chosen.items()
               if rows[row_id]["kind"] == "file-encoding"}
    if read_as:
        # Read the files not in UTF-8 in the encodings the person chose. Their
        # shape (lines, comment markers, the notices each text states) is what
        # the plan showed, or the person approved something else.
        inputs = load_inputs(args, read_as)
        if shape_of(plan_rows(inputs["package"], inputs["facts"], inputs["run_dir"],
                              inputs["documents"])) != shape_of(plan["rows"]):
            sys.exit(f"transform_report: read in the encodings chosen "
                     f"({read_as}), the texts are not shaped as the plan showed "
                     f"them -- fail closed")

    out_dir = Path(args.out_dir)
    texts, groups, files = {}, [], {}
    for facts in inputs["facts"]:
        lic = facts["license_id"]
        text_choice = chosen.get(f"license-text:{lic}")
        take_out = {n["id"]: chosen[n["id"]] for n in facts["notices"]
                    if (chosen.get(n["id"]) or {}).get("choice") == "leave-out"}
        add_row = f"add-line:{lic}"
        added = (chosen[add_row], made[add_row]) if add_row in made else None
        as_holders = {a["id"]: chosen[a["id"]] for a in facts["authors"]
                      if a["id"] in chosen}
        spelling = {f"{n['id']}:spelling": chosen[f"{n['id']}:spelling"]
                    for n in facts["notices"] if f"{n['id']}:spelling" in chosen}
        text, group, group_files = assemble_group(
            facts, text_choice, as_holders, spelling,
            chosen.get(f"exception-text:{lic}"), take_out, added, approved)
        texts[lic] = text
        groups.append(group)
        add_licence_files(files, group_files)
    mark_main(groups)

    heading_choice = chosen.get("heading")
    heading_option = (heading_choice or {}).get("choice") or rows["heading"]["default"]
    heading = (heading_choice["value"] if heading_option == "written" else
               next(o["value"] for o in rows["heading"]["options"]
                    if o["id"] == heading_option))

    licenses_dir = out_dir / "LICENSES"
    licenses_dir.mkdir(parents=True, exist_ok=True)
    # A group carrying the lines that declare its licence (rank 4), or nothing
    # in the text's place (rank 5), has no full text to put under LICENSES/:
    # this version takes a licence's text only from the package
    # (``licence_file``).
    for name, data in files.items():
        (licenses_dir / f"{name}.txt").write_bytes(data)

    # The package's own documents: each row the rule or the person settled.
    documents, documents_record = [], []
    for row in plan["rows"]:
        if row["kind"] != "legal-document":
            continue
        choice = chosen.get(row["id"])
        option_id = (choice or {}).get("choice") or row["default"]
        entry = {"path": row["path"], "content_hash": row["content_hash"],
                 "included": option_id == "include",
                 "chosen_by": "person" if choice else "rule"}
        if choice and str(choice.get("reason") or "").strip():
            # A reason is required only to depart from a rule's default; on a
            # row the person decides, it is kept when they gave one.
            entry["decided_by_person"] = person_mark(choice)
        if option_id == "include":
            data = raw_bytes(inputs["run_dir"], row["path"])
            if content_hash(data) != row["content_hash"]:
                sys.exit(f"transform_report: {row['path']} is not the file the plan "
                         f"showed (content hash) -- fail closed")
            lines = [] if is_utf8(data) else lines_not_in_utf8(data)
            agreed = (agreed_encoding(asked_lines(inputs["run_dir"], row["path"], lines))
                      if lines else None)
            encoding = agreed or read_as.get(row["path"])
            text = data.decode(encoding) if encoding else data.decode("utf-8")
            if encoding:
                entry["read_as"] = encoding
                entry["read_as_chosen_by"] = "rule" if agreed else "person"
            # Written in the deliverables' line convention, as the texts are; the
            # record names the change, and stage 10 compares after the same one.
            handed, convention = to_convention(text.encode("utf-8"))
            if convention:
                entry["transforms"] = applied(*convention)
            documents.append((row.get("placed_after"), handed))
        documents_record.append(entry)

    notices_blob = render(heading, groups, texts, documents)
    (out_dir / "ATTRIBUTION_NOTICES.txt").write_bytes(notices_blob)

    departures = []
    for row_id, choice in chosen.items():
        if rows[row_id]["decided_by"] == "person":
            # Not a departure: there was no default. The group's text says how
            # its file was read (license_text.read_as).
            continue
        departure = {"row": row_id, "default": rows[row_id]["default"],
                     "choice": choice["choice"], "reason": choice["reason"]}
        if choice.get("wording_ref"):
            departure["wording_ref"] = choice["wording_ref"]
        departures.append(departure)

    record = {
        "schema_version": "1",
        "based_on": {
            "path": "conclusion-result.json",
            "content_hash": content_hash(inputs["conclusion_bytes"]),
        },
        # The plan carries the name and version only (the heading's options);
        # the CPU is no choice of the person's, so only the record holds it.
        "package": ({**inputs["package"], "platform": inputs["platform"]}
                    if inputs["platform"] else inputs["package"]),
        "plan": {"path": PLAN_PATH, "content_hash": content_hash(plan_bytes)},
        "decisions": {"path": DECISIONS_PATH,
                      "content_hash": content_hash(decisions_bytes),
                      "approved_by": approved["by"], "approved_at": approved["at"]},
        "heading": {"option": heading_option, "value": heading,
                    "chosen_by": "person" if heading_choice else "rule"},
        "departures": departures,
        "attribution_groups": groups,
        "legal_documents": documents_record,
        "author_detection": {
            "detector": "scancode authors",
            "exhaustive": False,
            "note": (
                "author lines are what the scanner detected; a prose acknowledgement "
                "the scanner does not recognise is not in this list"
            ),
        },
        "written": [
            {
                "path": NOTICES_PATH,
                "content_hash": content_hash(notices_blob),
                "bytes": len(notices_blob),
            },
        ] + [
            {
                "path": f"report/LICENSES/{name}.txt",
                "content_hash": content_hash(
                    (licenses_dir / f"{name}.txt").read_bytes()),
                "bytes": (licenses_dir / f"{name}.txt").stat().st_size,
            }
            for name in files
        ],
    }
    Path(args.record).write_text(
        json.dumps(record, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    return 0


def cmd_decide(args):
    """Write the person's approval of a plan, in the one shape the build reads.

    The orchestrator does not type the JSON: it names the rows the person
    changed (``--choose ROW=OPTION``) and the name of each reason in the
    wording file (``--reason-wording ROW=NAME``), and this checks them against
    the plan before anything is placed. It reads the same inputs as the plan
    and refuses a plan they no longer make, so an approval is never recorded
    for a plan written from a conclusion that has since changed. The reasons are filled from the
    person's confirmed wording file by apply_wording.py afterwards.
    """
    inputs, plan_bytes = plan_these_inputs_make(args, "no approval was written")
    plan = json.loads(plan_bytes.decode("utf-8"))
    rows = {row["id"]: row for row in plan["rows"]}
    problems, choices = [], []

    def named(flag, specs):
        out = {}
        for spec in specs:
            row, sep, name = spec.partition("=")
            if not sep or not row or not name:
                problems.append(f"--{flag} {spec!r} is not ROW=NAME")
                continue
            out[row] = name
        return out
    reasons = named("reason-wording", args.reason_wording)
    values = named("value-wording", args.value_wording)
    used = set()
    added = {}
    for spec in args.choose:
        row, sep, option = spec.partition("=")
        if not sep or not row or not option:
            problems.append(f"--choose {spec!r} is not ROW=OPTION")
            continue
        kind, _, lic = row.partition(":")
        if kind in ("add-line", "take-out"):
            # The person named a file and a line: the place is resolved
            # against the plan here, and the tool reads the lines itself.
            group_rows = [r for r in plan["rows"] if r.get("license_id") == lic]
            if not group_rows:
                problems.append(f"--choose {spec!r}: the plan has no group {lic!r}")
                continue
            if kind == "add-line":
                files = (rows.get(row) or {}).get("files") or []
            else:
                files = sorted({s["path"] for r in group_rows
                                if r["kind"] == "copyright-notice"
                                for s in r.get("sources") or []})
            try:
                path, start, end = parse_place(option, files)
            except NotNameable:
                if kind == "add-line":
                    problems.append(not_in_group(spec, lic, inputs["conclusion_bytes"]))
                else:
                    problems.append(f"--choose {spec!r}: {option.rpartition(':')[0]!r} "
                                    f"is not one of the files this can name")
                continue
            except ValueError as error:
                problems.append(f"--choose {spec!r}: {error}")
                continue
            used.add(row)
            if kind == "add-line":
                entry = added.get(row)
                if entry is None:
                    entry = added[row] = {"row": row, "choice": "lines", "places": []}
                    if row in reasons:
                        entry["reason_wording"] = reasons[row]
                    choices.append(entry)
                entry["places"].append({"path": path,
                                        "location": lines_as_location(start, end)})
                continue
            found = taken_out_rows(group_rows, path, start)
            if not found or start != end:
                problems.append(f"--choose {spec!r}: no notice of {lic} was read at "
                                f"{in_package(path)}, line {start}"
                                if not found else
                                f"--choose {spec!r}: a notice is named by the one "
                                f"line it was read at")
                continue
            for notice in found:
                entry = {"row": notice["id"], "choice": "leave-out"}
                if row in reasons:
                    entry["reason_wording"] = reasons[row]
                choices.append(entry)
            continue
        entry = {"row": row, "choice": option}
        if row in reasons:
            entry["reason_wording"] = reasons[row]
            used.add(row)
        if row in values:
            entry["value_wording"] = values[row]
        choices.append(entry)
    for row in reasons:
        if row not in used:
            problems.append(f"--reason-wording names {row!r}, which no --choose changes")
    for row in values:
        if not any(c["row"] == row for c in choices):
            problems.append(f"--value-wording names {row!r}, which no --choose changes")
    decisions = {
        "schema_version": "1",
        "plan": {"path": PLAN_PATH, "content_hash": content_hash(plan_bytes)},
        "approved": {"by": args.by, "at": args.at},
        "choices": choices,
    }
    _rows, chosen, more = check_choices(plan, decisions, reference_ok=True)
    problems += more
    if not more:
        problems += check_additions(plan, chosen, inputs["run_dir"])[0]
    if problems:
        sys.exit("transform_report: these choices do not fit the plan -- nothing "
                 "written:\n  - " + "\n  - ".join(problems))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def input_options(ap):
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--assessment", required=True, help="assessment-result.json")
    ap.add_argument("--interpretation", required=True, help="interpretation-result.json")
    ap.add_argument("--scan", required=True, help="scan-result.json (the author lines)")
    ap.add_argument("--scope", required=True,
                    help="distribution-scope.yaml (package.name and .version, the heading)")
    ap.add_argument("--run-dir", required=True, help="run directory (evidence path base)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    plan = sub.add_parser("plan", help="write the plan the person approves before the build")
    input_options(plan)
    plan.add_argument("--out", required=True,
                      help="where to write the plan (.staging/stages/report-plan.json)")
    build = sub.add_parser("build", help="build the deliverables from the approved plan")
    input_options(build)
    build.add_argument("--plan", required=True, help="the finalized stages/report-plan.json")
    build.add_argument("--decisions", required=True,
                       help="overrides/report.json: the approval and the person's choices")
    build.add_argument("--out-dir", required=True,
                       help="output dir (gets ATTRIBUTION_NOTICES.txt, LICENSES/)")
    build.add_argument("--record", required=True,
                       help="where to write report-result.json (outside report/)")
    decide = sub.add_parser("decide", help="write the person's approval of the plan")
    input_options(decide)
    decide.add_argument("--plan", required=True, help="the finalized stages/report-plan.json")
    decide.add_argument("--by", required=True, help='the approver, "Name <email>"')
    decide.add_argument("--at", required=True, help="when the plan was approved (ISO 8601)")
    decide.add_argument("--choose", action="append", default=[], metavar="ROW=OPTION",
                        help="a row the person changed and the option they chose; "
                             "add-line:<id>=FILE:LINE and take-out:<id>=FILE:LINE "
                             "name a line to add to a group's notices and a notice "
                             "to take out (FILE from the package's top directory, "
                             "LINE or START-END), once for each place")
    decide.add_argument("--reason-wording", action="append", default=[],
                        metavar="ROW=NAME",
                        help="the name of that change's reason in "
                             "overrides/report-wording.yaml (add-line:<id> and "
                             "take-out:<id> name one reason for the places named)")
    decide.add_argument("--value-wording", action="append", default=[],
                        metavar="ROW=NAME",
                        help="heading=NAME: the heading the person wrote, as the "
                             "value of that name in overrides/report-wording.yaml")
    decide.add_argument("--out", required=True,
                        help="where to write the decisions (under .side/, then placed)")
    args = ap.parse_args(argv)
    return {"plan": cmd_plan, "build": cmd_build, "decide": cmd_decide}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
