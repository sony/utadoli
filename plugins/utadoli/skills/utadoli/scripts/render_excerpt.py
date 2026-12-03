#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that quotes the upstream lines a run's record points at.

Stage 7's gate opens the grounds of a decision: the root `LICENSE` behind the
author's declaration, the lines a detection matched. Stage 9's gate shows what
the recipient will be handed: the copyright notices under each license, the
names not treated as right holders, the attribution file itself. Stage 10's
gate puts a few notices side by side before the signature: the line handed over
and the line it was copied from. Without this, the orchestrator would open
those files itself at every manual-approval gate. **Upstream text is the one input a run
does not write and cannot vouch for**: an instruction planted in it
reaches whichever model reads it, so the orchestrator and the stage
subagents do not read it on their own, and a hook holds them to that.

What the gate still needs is the passage, and for these the run's record
already says where it is: a detection carries its line range, a declaration
carries its path, its lines and its content hash. So this builds the block from
those places (a passage whose place the record holds is assembled by a script,
not by a model).

**What reads like an instruction is quoted the same way.**
`find_instruction_like.py` records where the material reads like an instruction
-- path, hash, line, which patterns -- and no line; ``--instruction-like`` names
that record, and the block says what was searched and with which patterns, then
quotes each hit from the file, numbered as the record numbers it, so the person
can answer by number. The record is refused when it was made with another
pattern list or over another set of files than the run's index registers: a
zero over fewer files would be shown as covering all of them.

**So are the names that stopped a run before any model read them.**
`check_names.py` stops stage 2 source on a name in the fetched archive, and stage 4 trace on a name the build left, that reads like an
instruction or names an agent's instruction file (`CLAUDE.md`, `.claude/`);
``--stopped-names <stage>`` lists those names from the record it left where no
role reads, with what was searched and the patterns, control characters
written out like a quoted line's.

**So are the lines the person asks to see by file and line.**
``--lines <path>:<range>`` quotes lines of a file the run's index
registers under `materials/` or `captured/`, hashed against the index's
content hash, with the file's length beside them, so "show me the end of the
README" is assembled by this script and not returned by a model. The range is
``N``, ``N-M``, ``N-`` (from N to the end) or ``-K`` (the last K lines; the
whole file when it has fewer), so the orchestrator never needs to know how long
the file is. Sent to the upstream reader instead, such a request can come back
with lines left out and nothing to catch it: the reader's exit hook checks
that what it wrote is in the file at the place it names, not that the place is
the one the person asked for. The reader is left with what only a reader can
do -- find where a passage is, and say what it means.

**The block goes to the person's screen and nowhere else.** Pasted by the
orchestrator, the lines would sit in its context, and an instruction planted in them would reach the one model that holds
tools. So the orchestrator writes a one-line marker naming the places --
``{{upstream/excerpt --run <run> --group Zlib}}``, the same options as this
script's command line -- and the display hook (``hooks/excerpt_display.py``, on
Claude Code's ``MessageDisplay``) replaces that line with the block on screen
only; the transcript and the model keep the marker. ``expand()`` is that
replacement. No model reads the file or the block, so there is nothing to check
the quotation against afterwards; the exit hook checks that each marker is well
formed and that the block builds (``check_screen_vs_excerpt.py``). The entry
hook stops every role from running this script, since its output would be the
block in the caller's context.

**The place is read from the record, never from the caller.** The caller names
the cells (by path) or asks for the declarations; the line range, the file the
lines are in, and the hash come out of `interpretation-result.json`. The
orchestrator cannot pass them in because it does not read that file either: the
same record carries the copyright statements and the matched text the scanner
copied out of upstream. Stage 9's places are the same shape in
`report-result.json`: the caller names a license identifier (`--group`), and
every notice and every name carries its own path, hash and lines there. A
deliverable (`--written`) is any file the run's index registers under
`report/`, the directory the recipient is handed, with the hash the index holds:
the report record lists only the two attribution files its own transform wrote,
and the guide, the report and the two SBOMs, written by the other transforms,
are handed over just the same.

**A notice is quoted from the first file that carries it, and the others are
counted.** The record folds one notice found in several files into one entry
whose statement is the first file's (spacing collapsed), and that statement is
what the attribution file carries; quoting every file would repeat one line per
file without saying anything the count does not. A deliverable is quoted whole,
after its hash is checked against the one the index holds: what would be on
screen is the file the recipient is handed, not a description of it.

**The lines can belong to another file, and the block says which.** A detection
carrying `resolved_from` has the *referenced* file's line range in `location`
(the schema says so on both fields). The block quotes the file the lines are in
and names it, so the trap stage 7's Gate names -- `contrib/pascal/zlibpas.pas`'s
Zlib detection reads 61-75 of `contrib/pascal/readme.txt` -- cannot put unrelated
text in front of the person as grounds.

**A line goes on one screen once.** A screen asks about one file, and the
places it quotes overlap: a cell's detections (543-546 and 547), the lines a
person asked for around them (535-549), the passages a reader found (15-30
again). Each line of a file is quoted the first time a place reaches it; a
later place quotes only its lines not yet on the screen, and says in one line
which of its lines are above (`note.quoted-above`) -- the hash is the file's,
already printed above them. Quoted again, the same lines would come back two
and three times on one screen, and a person looking for the few lines a
decision needs would have to read past them. What is
"on the screen" is one reply: ``expand`` passes the same record of lines to
every marker in the text it is handed, and the display hook keeps that record
between the batches of one reply (``seen_path``), so two markers in one
reply share it. Another reply is another screen, and quotes the lines again.

**The file is hashed again before it is quoted** (grounds are opened
from the materials and re-hashed). The hash compared against is the one the
record holds for the file the lines are in -- the cell's own for its own text,
the referenced file's finding for a `resolved_from` detection, and the
declaration's `content_sha256` for a declaration. A mismatch fails closed: what
would be on screen is not the text the run concluded on.

**Every quoted line carries its line number in front.** Upstream lines begin with
`#` (a Makefile), `>` (a mail quote) or `-` (a list), and a screen goes on the
person's display outside any code fence, so such a line would be redrawn as a
heading or a quote (`screen_block.REWRITES`). With the number first, no quoted
line can begin with one of those. Control characters are written as `\\uXXXX`
for the same kind of reason: an escape sequence in a file would otherwise be
acted on by the person's terminal rather than read. Tabs are expanded at 8
columns, a terminal's tab stop and the offset `screen_block` already uses.

**Neither the scanner's copy of the text nor the declaration's `raw` is
printed.** The block quotes the file; a second copy of the same text taken from
the record would be one more upstream string on screen with nothing to say which
is the file's. What identifies the entry is the run's own value: the concluded
expression, or the scanner's key where the pipeline could not name one -- the
key is the scanner's vocabulary, printed as it stands, as
`render_file_evidence.py` prints it.

Marker: one line, alone, ``{{upstream/excerpt <options>}}``, where the options
are the command line's below without ``--names`` and ``--out``, and ``--run`` is
a run of the workspace the screen is in. A path holding a space is quoted as a
shell would quote it.

CLI (tests and development; inside a workspace the entry hook stops it):
  render_excerpt.py --run <run> \
      [--path <run-relative cell path> ...] [--declarations] \
      [--group <license id> ... [--plan]] [--written <run-relative path> ...] \
      [--reader <request id> ...] [--lines <run-relative path>:<range> ...] \
      [--instruction-like <run-relative record> [--number <N or N-M> ...]] \
      [--stopped-names source|trace [--number <N or N-M> ...]] \
      --names <scope skill>/references/screen-names.md [--out <path>]

`--path` quotes every license entry the cell carries, in the record's order;
`--declarations` quotes every declaration's grounds; `--group` quotes, for one
attribution group in `report-result.json`, each notice put in the aggregation,
each notice left out because the bundled text states it, and each name not
treated as a right holder (with `--plan`, the same for the group as the rules
would build it, from the plan `stages/report-plan.json` stage 9 report puts to
the person before it builds); `--written` quotes one deliverable whole, a file
the index registers under `report/`; `--reader` quotes the
passages the upstream reader returned for a request and its exit hook passed
(`excerpt-checks/<request>.json`), from the file at the checked place -- the
reader's own copy of the words is not used, and a passage that did not pass is
counted, not quoted; `--lines` quotes the lines named of a file the index
registers under `materials/` or `captured/`; `--instruction-like` quotes the hits of an instruction-like
record, the first twenty unless `--number` names others; `--stopped-names` lists
the names that stopped that stage, the first twenty unless `--number` names
others. At least one is needed.
Which cells go on one screen is the orchestrator's judgement (one decision per
screen, `references/gates.md`), so the paths are given rather than derived, and
are printed in the order given, after the declarations.

Exit 0 = block written; 1 = an input cannot be read, a path is not in the run,
a group is not in the report result, an entry has no line range, a range runs past the file, a file asked for by
`--lines` or `--written` is not one the index registers there, a place resolves outside
the run, a hash does not match, an instruction-like record is stale or lacks a
numbered hit, or a name is missing (fail closed); 2 = usage
error. Stdlib only, read-only apart from --out.
"""
import argparse
import hashlib
import json
import re
import shlex
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
from render_conclusion_ranking import RenderError, read_names, name_for  # noqa: E402
from upstream_places import RUNS  # noqa: E402
import find_instruction_like as finder  # noqa: E402
import instruction_patterns as patterns  # noqa: E402
import check_names  # noqa: E402
import license_text_source  # noqa: E402

BLOCK_ID = "upstream/excerpt"
INTERPRETATION = Path("stages") / "interpretation-result.json"
REPORT = Path("report-result.json")
# The plan stage 9 report puts to the person before it builds; its groups are
# the record's own shape, so `--group` quotes them the same way (`--plan`).
PLAN = Path("stages") / "report-plan.json"
# The directory the recipient is handed (run-and-manifest.md); `--written`
# quotes a file the index registers under it.
DELIVERED = "report"
TAB = 8

# The declaration scopes, and the name table key that says each one. The values
# are interpretation-result.json's `scope.kind` enum; a kind the enum grows and
# this tuple does not fails the render rather than printing a raw key at a person.
SCOPES = (
    ("package", "scope.package"),
    ("unit", "scope.unit"),
    ("subtree", "scope.subtree"),
    ("file", "scope.file"),
)

KEYS = (
    "title.excerpt", "note.not-utf8", "note.quoted-above",
    "label.declaration", "label.cell", "label.entry", "label.copyright",
    "label.in-file",
    "label.lines", "label.scope", "label.source", "state.unnamed",
    "label.reader", "label.reader-held", "label.reader-reading",
    "label.group", "label.notices", "label.non-holders",
    "label.more-sources", "label.other-spelling",
    "label.named-in-text", "label.not-named-in-text",
    "label.declaration-lines", "label.more-declaration-places",
    "label.carried-in-order", "label.full-text", "label.document-whole",
    "label.written", "state.unbuilt",
    "label.instruction-like", "label.searched-files", "label.not-text",
    "label.latin1", "label.patterns", "label.in-path", "label.instruction-more",
    "label.stopped-names", "label.searched-in", "label.names-searched",
    "label.asked-lines", "label.file-length", "label.read-as", "label.searched-for",
) + tuple(key for _, key in SCOPES) + tuple(
    f"group.{group['group']}" for group in patterns.name_groups()) + tuple(
    f"language.{language}" for language in sorted(
        {group["language"] for group in patterns.name_groups()} - {None})) + tuple(
    f"kind.{name}" for name in patterns.name_kinds()) + tuple(
    f"where.{what}" for what in ("archive", "work-area", "recorded-paths")) + tuple(
    f"from.{origin}" for origin in check_names.FROMS)
# How many hits of the instruction-like record one block quotes when the marker
# names no numbers; the rest are counted, and asked for by number.
INSTRUCTION_SHOWN = 20
# Where the upstream reader's exit hook records its verdicts
# (`hooks/excerpt_check.py`), one request per file.
EXCERPT_CHECKS = Path("excerpt-checks")
# What ``--lines`` takes after the last colon: N, N-M, N- or -K.
ASKED_RANGE = re.compile(r"^(?:(\d+)(?:-(\d*))?|-(\d+))$")
# The line the orchestrator writes in place of the block. A whole line, so the
# display hook, which on an interactive screen is handed the reply a few
# finished lines at a time, always sees a marker in one piece.
MARKER = re.compile(r"^\s*\{\{" + re.escape(BLOCK_ID) + r"(?:\s+(.*?))?\}\}\s*$")


def fail(message):
    sys.stderr.write(f"render_excerpt: {message} -- fail closed\n")
    return 1


def content_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def shown(text):
    """One upstream line as it may go on a screen: tabs expanded, control
    characters written out rather than sent to the terminal."""
    out = []
    for c in text.expandtabs(TAB):
        if unicodedata.category(c) in ("Cc", "Cf"):
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    return "".join(out)


class Materials:
    """The run's files, read once each and hashed once each.

    **It also keeps every upstream string the block puts on screen**
    (``upstream``): the quoted lines, the reader's reading, the names that
    stopped a stage, the paths an instruction-like hit is in. The prompt hook
    (``hooks/pasted_check.py``) holds a person's message against them, so a
    line shown on the screen only does not come back into the model's context
    by being pasted."""

    def __init__(self, run, seen=None):
        self.run = run.resolve()
        self.read = {}
        self.upstream = []
        # The lines already on this screen, by file: ``{key: set of numbers}``
        # (``seen_key``). Shared by every marker of one reply (``expand``).
        self.seen = {} if seen is None else seen

    def seen_key(self, relative, encoding=None):
        """One file as read one way, in this run: the key of ``seen``. A string,
        so the record can be kept as JSON between the batches of a reply."""
        return f"{self.run}\x00{relative}\x00{encoding or ''}"

    def show(self, text):
        """One upstream string as the block prints it, kept as shown."""
        out = shown(text)
        self.upstream.append(out)
        return out

    def lines(self, relative, expected, encoding=None):
        """The file's lines, after checking it is in the run and unchanged.

        The bytes are read as UTF-8 (a byte that is not shows as U+FFFD) or, with
        ``encoding``, in that encoding, so a person can see how a file not in
        UTF-8 reads in each before saying which it is written in.
        """
        key = (relative, encoding)
        if key not in self.read:
            place = (self.run / relative).resolve()
            if not place.is_relative_to(self.run) or place == self.run:
                raise RenderError(f"{relative!r} resolves outside the run")
            try:
                data = place.read_bytes()
            except OSError as error:
                raise RenderError(f"{relative!r} cannot be read ({error})")
            self.read[key] = (content_hash(data),
                              data.decode(encoding or "utf-8", errors="replace")
                              .splitlines(),
                              encoding is None and not is_utf8(data))
        actual, lines, _ = self.read[key]
        if actual != expected:
            raise RenderError(
                f"{relative!r} hashes to {actual}, and the record holds "
                f"{expected}; the text on disk is not the text the run "
                f"concluded on")
        return lines

    def not_utf8(self, relative, encoding=None):
        """Whether the file was read as UTF-8 and is not UTF-8."""
        return self.read[(relative, encoding)][2]


def is_utf8(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def line_range(location):
    """``(start, end)`` from a record's ``"<start>-<end>"``, None where absent."""
    start, end = (location or "").partition("-")[::2]
    start = int(start) if start.strip().isdigit() else None
    end = int(end) if end.strip().isdigit() else start
    return start, end


def quoted(materials, relative, expected, start, end, names, indent,
           encoding=None):
    """The block lines for one place: the file, its hash, and the passage."""
    if not relative:
        raise RenderError("an entry carries no path")
    if start is None or end is None:
        raise RenderError(f"an entry on {relative!r} carries no line range")
    if not 1 <= start <= end:
        raise RenderError(f"{relative!r} is given the range {start}-{end}")
    lines = materials.lines(relative, expected, encoding)
    if end > len(lines):
        raise RenderError(
            f"{relative!r} has {len(lines)} lines, and the record points at "
            f"{start}-{end}")
    pad = " " * indent
    place = f"{start}" if end == start else f"{start}-{end}"
    above_note = name_for(names, "note.quoted-above")
    # The lines another place already put on this screen are not quoted again
    # (the module's "A line goes on one screen once").
    above = materials.seen.setdefault(materials.seen_key(relative, encoding),
                                      set())
    fresh = [n for n in range(start, end + 1) if n not in above]
    if not fresh:
        return [f"{pad}{name_for(names, 'label.in-file')}: {relative}",
                f"{pad}{name_for(names, 'label.lines')} {place}: {above_note}"]
    out = [f"{pad}{name_for(names, 'label.in-file')}: {relative}",
           f"{pad}{expected}",
           f"{pad}{name_for(names, 'label.lines')} {place}"]
    digits = len(str(end))
    first_above = None
    for number in range(start, end + 1):
        if number in above:
            if first_above is None:
                first_above = number
            continue
        if first_above is not None:
            out.append(_above_line(pad, digits, first_above, number - 1,
                                   above_note))
            first_above = None
        out.append(f"{pad}  {number:>{digits}}  "
                   f"{materials.show(lines[number - 1])}".rstrip())
    if first_above is not None:
        out.append(_above_line(pad, digits, first_above, end, above_note))
    above.update(fresh)
    # A byte that is not UTF-8 shows as U+FFFD, and a passage that shows it
    # without saying so reads as the file's own character (a Latin-1 copyright
    # sign quoted that way can be read as part of the notice). Said only where it
    # happens in these lines.
    if (materials.not_utf8(relative, encoding)
            and any("\ufffd" in lines[n - 1] for n in fresh)):
        out.append(f"{pad}{name_for(names, 'note.not-utf8')}")
    return out


def _above_line(pad, digits, first, last, note):
    """The one line standing for lines ``first``-``last``, already quoted
    higher on the screen: their numbers where a quoted line's number goes, and
    the note in brackets where its text would be, so it cannot be read as one."""
    span = f"{first}" if first == last else f"{first}-{last}"
    return f"{pad}  {span:>{digits}}  ({note})"


def scope_name(scope, names):
    kind = (scope or {}).get("kind")
    for value, key in SCOPES:
        if kind == value:
            name = name_for(names, key)
            target = scope.get("target")
            return f"{name} ({target})" if target else name
    raise RenderError(f"the declaration scope {kind!r} is not one this block "
                      f"can name")


#: Declaration kinds stage 5 records but no file inherits from: a
#: licence text in a README or a document. The block labels each declaration
#: with the folders it applies to, which such a text does not; where it
#: disagrees with what the files beside it inherit, those files are asked one
#: at a time and their excerpts quote it.
NOT_INHERITED_KINDS = ("other-file",)


def declaration_lines(materials, declarations, names):
    declarations = [d for d in declarations
                    if d.get("source_kind") not in NOT_INHERITED_KINDS]
    if not declarations:
        raise RenderError("the interpretation result carries no declarations; "
                          "the screen would quote the grounds of nothing")
    out = []
    for declaration in declarations:
        location = declaration.get("location") or {}
        relative = location.get("path")
        if relative is None:
            raise RenderError("a declaration carries no path")
        start, end = (location.get("lines") or [None, None])
        said = declaration.get("expression") or name_for(names, "state.unnamed")
        out += [f"{name_for(names, 'label.declaration')}: {said}",
                f"   {name_for(names, 'label.scope')}: "
                f"{scope_name(declaration.get('scope'), names)}"]
        out += quoted(materials, relative, declaration.get("content_sha256"),
                      start, end, names, 3)
        out.append("")
    return out


def cell_lines(materials, findings, path, names):
    if path not in findings:
        raise RenderError(
            f"the interpretation result has no {path!r}; the screen would quote "
            f"a file this run did not read")
    entries = findings[path].get("licenses") or []
    if not entries:
        raise RenderError(
            f"{path!r} carries no license entry; there is no place to quote "
            f"(the per-file block says what the scanner found there)")
    out = [f"{name_for(names, 'label.cell')}: {path}"]
    for entry in entries:
        said = entry.get("expression") or entry.get("raw")
        if not said:
            raise RenderError(f"an entry on {path!r} carries neither an "
                              f"expression nor the scanner's key")
        # The file the lines are in. The cell's own unless the scanner brought
        # the text in from a referenced file, in which case both the lines and
        # the hash to check are that file's.
        source = entry.get("resolved_from") or path
        if source not in findings:
            raise RenderError(
                f"{path!r} has an entry whose lines are in {source!r}, which "
                f"the interpretation result does not carry; there is no hash "
                f"to check that file against")
        location = entry.get("location") or {}
        out.append(f"   {name_for(names, 'label.entry')}: {said}")
        out += quoted(materials, source, findings[source].get("content_hash"),
                      location.get("start_line"), location.get("end_line"),
                      names, 6)
    out.append("")
    return out


def copyright_lines(materials, findings, path, names):
    """Each copyright line the interpretation record holds for one cell, quoted
    from the file at the line range the record gives.

    Stage 10 verification names, by path, the sources whose right holders the
    output lost (`transform_verification.py`, the notices check): the names
    themselves are upstream text, so the record keeps the place and this
    quotes it."""
    if path not in findings:
        raise RenderError(
            f"the interpretation result has no {path!r}; the screen would quote "
            f"a file this run did not read")
    entries = findings[path].get("copyrights") or []
    if not entries:
        raise RenderError(f"{path!r} carries no copyright line; there is no "
                          f"place to quote")
    out = [f"{name_for(names, 'label.cell')}: {path}"]
    for entry in entries:
        location = entry.get("location") or {}
        out.append(f"   {name_for(names, 'label.copyright')}")
        out += quoted(materials, path, findings[path].get("content_hash"),
                      location.get("start_line"), location.get("end_line"),
                      names, 6)
    out.append("")
    return out


def reader_lines(run, materials, request, names):
    """The block lines for one request to the upstream reader: the passages
    its exit hook checked and passed, quoted from the file at the place the
    check recorded. The reader's own words are not used."""
    relative = EXCERPT_CHECKS / f"{request}.json"
    try:
        data = (run / relative).read_bytes()
    except OSError:
        raise RenderError(
            f"no check of the reader's answer is recorded for {request!r} "
            f"({relative}); the reader's exit hook writes it when the reader "
            f"stops, so a request that is not there was not answered by the "
            f"reader")
    record = json.loads(data.decode("utf-8"))
    if record.get("request") != request:
        raise RenderError(f"{relative} records another request")
    excerpts = record.get("excerpts") or []
    passed = [e for e in excerpts if e.get("state") == "passed"]
    if not passed:
        raise RenderError(
            f"none of the reader's excerpts for {request!r} passed the check "
            f"(state {record.get('state')!r}); there is nothing this block may "
            f"quote")
    out = [f"{name_for(names, 'label.reader')}: {request}",
           f"   {relative}",
           f"   {content_hash(data)}"]
    for excerpt in passed:
        start, end = line_range(excerpt.get("location"))
        out += quoted(materials, excerpt.get("path"), excerpt.get("content_hash"),
                      start, end, names, 3)
    held = len(excerpts) - len(passed)
    if held:
        out.append(f"   {name_for(names, 'label.reader-held')}: {held}")
    reading = record.get("reading")
    if reading:
        # The reader's own words, when the person asked what the passages
        # mean: kept apart by the reader's exit hook, hashed there, and shown
        # under a label saying a model wrote them -- numbered like a quoted
        # line, so none can be drawn as a heading or a quote.
        place = reading.get("path")
        text = "\n".join(materials.lines(place, reading.get("content_hash")))
        lines = text.splitlines() or [""]
        digits = len(str(len(lines)))
        out += [f"   {name_for(names, 'label.reader-reading')}: {place}",
                f"   {reading.get('content_hash')}"]
        for number, line in enumerate(lines, start=1):
            out.append(f"     {number:>{digits}}  {materials.show(line)}"
                       .rstrip())
    out.append("")
    return out


def chosen_hits(hits, numbers):
    """The hits a block quotes: those numbered, or the first INSTRUCTION_SHOWN."""
    if not numbers:
        return hits[:INSTRUCTION_SHOWN]
    by_number = {hit.get("number"): hit for hit in hits}
    wanted = []
    for spec in numbers:
        first, _, last = str(spec).partition("-")
        try:
            first = int(first)
            last = int(last) if last else first
        except ValueError:
            raise RenderError(f"{spec!r} is not a number or a range of numbers")
        for number in range(first, last + 1):
            if number not in by_number:
                raise RenderError(
                    f"the record has no hit numbered {number} (it has "
                    f"{len(hits)})")
            if by_number[number] not in wanted:
                wanted.append(by_number[number])
    return wanted


def searched_for(used, expected, label, names):
    """The one line that says what was searched for: each group of patterns,
    with the language it reads. The groups are the record's; they must be the
    pattern list's own (``expected``), or the line would name a search the
    record did not make."""
    groups = used.get("groups")
    if groups != expected:
        raise RenderError(f"{label} names other pattern groups than the "
                          f"pattern list's own; search again")
    shown = []
    for group in groups:
        text = name_for(names, f"group.{group['group']}")
        if group.get("language"):
            text += " " + name_for(names, f"language.{group['language']}")
        shown.append(text)
    return f"   {name_for(names, 'label.searched-for')}: {', '.join(shown)}"


def pattern_lines(used, names):
    """The patterns one by one, under their count and the list's hash: what
    ``--detail`` adds, for a person who asks what was searched with."""
    out = [f"   {name_for(names, 'label.patterns')}: "
           f"{len(used.get('names') or [])}",
           f"   {used.get('content_hash')}"]
    for name in used.get("names") or []:
        out.append(f"      {name_for(names, 'kind.' + name)}")
    return out


def instruction_lines(run, materials, relative, numbers, names, detail=False):
    """The block lines for the instruction-like record:
    what was searched and with which patterns, then each hit quoted from the
    file after hashing it again. Returns the lines and the record's place and
    bytes, for the source lines."""
    place = (run / relative).resolve()
    if not place.is_relative_to(run) or place == run:
        raise RenderError(f"{relative!r} resolves outside the run")
    try:
        data = place.read_bytes()
    except OSError:
        raise RenderError(
            f"no instruction-like record at {relative!r}; "
            f"find_instruction_like.py writes it")
    record = json.loads(data.decode("utf-8"))
    if (record.get("record") != finder.RECORD
            or record.get("version") != finder.VERSION):
        raise RenderError(f"{relative!r} is not an instruction-like record this "
                          f"block can read")
    used = record.get("patterns") or {}
    if used.get("content_hash") != patterns.fingerprint():
        raise RenderError(
            f"{relative!r} was made with another pattern list than the set's "
            f"own; search again (find_instruction_like.py)")
    searched = record.get("searched") or {}
    try:
        entries = finder.searched_entries(finder.read_index(run))
    except finder.SearchError as error:
        raise RenderError(str(error))
    if finder.set_hash(entries) != searched.get("set_hash"):
        raise RenderError(
            f"{relative!r} covers another set of files than the run's index "
            f"registers now; search again (find_instruction_like.py)")
    hits = record.get("hits") or []
    out = [f"{name_for(names, 'label.instruction-like')}: {len(hits)}",
           f"   {name_for(names, 'label.searched-files')}: {searched.get('files')}",
           searched_for(used, patterns.groups(), repr(relative), names)]
    if detail:
        out += [f"   {name_for(names, 'label.not-text')}: {searched.get('not_text')}",
                f"   {name_for(names, 'label.latin1')}: {searched.get('latin1')}"]
        out += pattern_lines(used, names)
    chosen = chosen_hits(hits, numbers)
    if chosen:
        out.append("")
    for hit in chosen:
        kinds = hit.get("kinds") or []
        if not kinds:
            raise RenderError(f"hit {hit.get('number')} names no pattern")
        lead = f"   {hit.get('number')}  "
        for index, kind in enumerate(kinds):
            out.append((lead if index == 0 else " " * len(lead))
                       + name_for(names, "kind." + str(kind)))
        if hit.get("where") == "path":
            # Hashed again like a quoted file, so a path is not shown for
            # bytes the record did not search.
            materials.lines(hit.get("path"), hit.get("content_hash"))
            materials.upstream.append(str(hit.get("path")))
            out += [f"      {name_for(names, 'label.in-path')}: {hit.get('path')}",
                    f"      {hit.get('content_hash')}"]
        else:
            line = hit.get("line")
            out += quoted(materials, hit.get("path"), hit.get("content_hash"),
                          line, line, names, 6)
    if len(chosen) < len(hits):
        out.append(f"   {name_for(names, 'label.instruction-more')}: "
                   f"{len(hits) - len(chosen)}")
    out.append("")
    return out, (place, data)


def stopped_lines(run, materials, stage, numbers, names, detail=False):
    """The block lines for the names that stopped the run at stage 2 source or
    stage 4 trace (``check_names.py``): what was
    searched and with which patterns, then each name, numbered as the record
    numbers it. The record sits where no role reads it, and the names are on
    this screen only. Returns the lines and the record's place and bytes."""
    place = check_names.record_path(run, stage)
    try:
        data = place.read_bytes()
    except OSError:
        raise RenderError(f"stage {stage} left no stopped-names record; it "
                          f"stopped on something else, or did not stop")
    record = json.loads(data.decode("utf-8"))
    if (record.get("record") != check_names.RECORD
            or record.get("version") != check_names.VERSION
            or record.get("stage") != stage):
        raise RenderError(f"the stopped-names record of stage {stage} is not "
                          f"one this block can read")
    used = record.get("patterns") or {}
    if used.get("content_hash") != patterns.fingerprint():
        raise RenderError(
            f"the stopped-names record of stage {stage} was made with another "
            f"pattern list than the set's own; run the stage again")
    searched = record.get("searched") or {}
    hits = record.get("hits") or []
    where = ", ".join(name_for(names, f"where.{what}")
                      for what in searched.get("what") or [])
    out = [f"{name_for(names, 'label.stopped-names')}: {len(hits)}",
           f"   {name_for(names, 'label.searched-in')}: {where}",
           f"   {name_for(names, 'label.names-searched')}: {searched.get('names')}",
           searched_for(used, patterns.name_groups(),
                        f"the stopped-names record of stage {stage}", names)]
    if detail:
        out += pattern_lines(used, names)
    chosen = chosen_hits(hits, numbers)
    if chosen:
        out.append("")
    for hit in chosen:
        kinds = hit.get("kinds") or []
        if not kinds:
            raise RenderError(f"hit {hit.get('number')} names no pattern")
        lead = f"   {hit.get('number')}  "
        for index, kind in enumerate(kinds):
            out.append((lead if index == 0 else " " * len(lead))
                       + name_for(names, "kind." + str(kind)))
        out.append(f"      {name_for(names, 'from.' + str(hit.get('from')))}: "
                   f"{materials.show(str(hit.get('name')))}")
    if len(chosen) < len(hits):
        out.append(f"   {name_for(names, 'label.instruction-more')}: "
                   f"{len(hits) - len(chosen)}")
    out.append("")
    return out, (place, data)


def asked_range(spec, length):
    """``(start, end)`` for one ``--lines`` range over a file of ``length``
    lines. ``-K`` takes the last K lines, the whole file when it has fewer;
    the other forms fail past the end, as a record's range does."""
    match = ASKED_RANGE.match(spec)
    if not match:
        raise RenderError(f"{spec!r} is not a range (N, N-M, N- or -K)")
    first, last, tail = match.groups()
    if tail is not None:
        count = int(tail)
        if count < 1:
            raise RenderError(f"{spec!r} asks for no line")
        if not length:
            raise RenderError("the file is empty; there is no line to quote")
        return max(1, length - count + 1), length
    start = int(first)
    if last is None:
        end = start
    elif last == "":
        end = length
    else:
        end = int(last)
    return start, end


def asked_lines(run, materials, spec, names, encoding=None):
    """The block lines for one ``--lines <path>:<range>``: the file must be one
    the run's index registers under `materials/` or `captured/`, and is hashed
    against the index's hash before its lines are quoted."""
    relative, colon, ranged = spec.rpartition(":")
    if not colon or not relative:
        raise RenderError(f"{spec!r} is not <run-relative path>:<range>")
    try:
        entries = dict(finder.searched_entries(finder.read_index(run)))
    except finder.SearchError as error:
        raise RenderError(str(error))
    if relative not in entries:
        raise RenderError(
            f"{relative!r} is not a file the run's index registers under "
            f"{' or '.join(d + '/' for d in finder.SEARCHED_DIRS)}; there is no "
            f"hash to check it against")
    expected = entries[relative]
    length = len(materials.lines(relative, expected, encoding))
    start, end = asked_range(ranged, length)
    # The asked-for file's own line replaces the "file the lines are in" line.
    head = [f"{name_for(names, 'label.asked-lines')}: {relative}",
            f"   {name_for(names, 'label.file-length')}: {length}"]
    if encoding:
        head.append(f"   {name_for(names, 'label.read-as')}: {encoding}")
    return (head
            + quoted(materials, relative, expected, start, end, names, 3,
                     encoding)[1:]
            + [""])


# The lines between two places of one file that hold nothing but blanks and
# comment markers: the second place follows the first in that file.
BETWEEN = re.compile(r"^[\s*/#;]*$")


def _first_source(item, what, license_id):
    sources = item.get("sources") or []
    if not sources:
        raise RenderError(f"a {what} under {license_id!r} names no file it came "
                          f"from")
    return sources[0]


def _span(names, location):
    start, end = line_range(location)
    place = f"{start}" if end == start else f"{start}-{end}"
    return f"{name_for(names, 'label.lines')} {place}"


def group_carries(group, license_id, rows, names):
    """The first lines of a group's block: what the attribution file carries
    for the group, part by part in the order it is written
    (``transform_report.render``: the full text or the
    lines standing in for it, then the package documents that go with it,
    then the notices), each part with the files and lines it is taken from.

    The documents come from the plan's ``legal-document`` rows whose default
    puts the file in: those whose ``placed_after`` is this group's text row,
    and, for the group of the main licence (``main``), those at the top of the
    package too (``placed_after`` is ``heading``), which the package's section
    carries after that licence's text. They are listed with ``--plan`` only:
    the report record lists the documents and not the place each one went."""
    parts = []
    text = group.get("license_text") or {}
    declared = text.get("declaration_lines") or []
    if declared:
        firsts = [_first_source(d, "declaring line", license_id)
                  for d in declared]
        parts.append((f"{name_for(names, 'label.declaration-lines')}: "
                      f"{len(declared)}",
                      [f"{f.get('path')}  {_span(names, f.get('location'))}"
                       for f in firsts]))
    elif text.get("path") and text.get("location"):
        parts.append((name_for(names, "label.full-text"),
                      [f"{text['path']}  {_span(names, text['location'])}"]))
    # An `A WITH B` whose two texts are taken apart: the exception's text is
    # written after the licence's (transform_report.assemble_group).
    exception = group.get("exception_text") or {}
    if exception.get("path") and exception.get("location"):
        parts.append((name_for(names, "label.full-text"),
                      [f"{exception['path']}  {_span(names, exception['location'])}"]))
    placed = ({"heading", f"license-text:{license_id}"} if group.get("main")
              else {f"license-text:{license_id}"})
    documents = [row for row in rows or ()
                 if row.get("kind") == "legal-document"
                 and row.get("placed_after") in placed
                 and row.get("default") == "include"]
    for row in documents:
        parts.append((name_for(names, "label.document-whole"),
                      [row.get("path")]))
    notices = group.get("copyright_notices") or []
    if notices:
        firsts = [_first_source(n, "notice", license_id) for n in notices]
        parts.append((f"{name_for(names, 'label.notices')}: {len(notices)}",
                      [f"{f.get('path')}  {_span(names, f.get('location'))}"
                       for f in firsts]))
    out = [f"   {name_for(names, 'label.carried-in-order')}:"]
    for number, (label, places) in enumerate(parts, 1):
        out.append(f"      {number}. {label}")
        out += [f"            {place}" for place in places]
    return out


def notice_extras(materials, notice, names):
    """The lines under one quoted notice: its other spellings, and how many
    other files carry it."""
    out = []
    sources = notice.get("sources") or []
    first = sources[0]
    # A notice read in another spelling elsewhere: each other spelling is
    # quoted once, from the first place carrying it, so the person sees what
    # was merged before choosing.
    seen = {first.get("statement")}
    for other in sources[1:]:
        if other.get("statement") in seen:
            continue
        seen.add(other.get("statement"))
        out.append(f"      {name_for(names, 'label.other-spelling')}:")
        out += quoted(materials, other.get("path"), other.get("content_hash"),
                      *line_range(other.get("location")), names, 9)
    if len(sources) > 1:
        out.append(f"      {name_for(names, 'label.more-sources')}: "
                   f"{len(sources) - 1}")
    return out


def follows(materials, before, after):
    """Whether place ``after`` comes right after place ``before`` in one file:
    the same file as read, and nothing but blanks and comment markers between."""
    if (before["path"], before["hash"]) != (after["path"], after["hash"]):
        return False
    if after["start"] is None or before["end"] is None:
        return False
    if after["start"] <= before["end"]:
        return False
    lines = materials.lines(before["path"], before["hash"])
    return all(BETWEEN.match(line)
               for line in lines[before["end"]:after["start"] - 1])


def in_written_order(materials, sections, names):
    """The quoted lines of the parts the attribution file carries, in its
    order. ``sections`` is ``[(label line, [(place, extra lines)])]``.

    Places that follow each other in one file (a header comment's notice, a
    blank line, then the lines declaring the licence) are quoted as one range,
    as the file has them, so the person can hold it against the file; each
    section's label is printed before the range its first place is in.
    ``extra lines`` is ``(whether there are any, a function building them)``."""
    spans = []  # [first place, last place, section indexes, extras]
    for index, (_, places) in enumerate(sections):
        for place, extras in places:
            last = spans[-1] if spans else None
            if last and not last[3][0] and follows(materials, last[1], place):
                last[1] = place
                last[2].add(index)
                last[3] = extras
            else:
                spans.append([place, place, {index}, extras])
    out, printed = [], 0
    for first, last, indexes, extras in spans:
        while printed <= max(indexes):
            out.append(sections[printed][0])
            printed += 1
        out += quoted(materials, first["path"], first["hash"], first["start"],
                      last["end"], names, 6)
        # Built only now, after the range above them: a line goes on one
        # screen once, in the order the screen shows it.
        out += extras[1]()
    while printed < len(sections):
        out.append(sections[printed][0])
        printed += 1
    return out


def _at(source):
    start, end = line_range(source.get("location"))
    return {"path": source.get("path"), "hash": source.get("content_hash"),
            "start": start, "end": end}


def group_lines(materials, groups, license_id, names, rows=None):
    """The block lines for one attribution group: what the attribution file
    carries for it, in its order (``group_carries``), then the notices and the
    names the report stage decided on, each quoted from the file the record
    places it in -- first what is written, in the order it is written (the
    notices, then the lines declaring the licence when no file carries its
    text), then what is not (the notices the person took out, the names not
    treated as right holders), and how many notices have their rights holders
    named in the licence's text (``holders_against_text``, the tool's
    comparison). ``rows`` are the plan's rows
    (``--plan``)."""
    matching = [g for g in groups if g.get("license_id") == license_id]
    if len(matching) != 1:
        raise RenderError(
            f"the report result carries {len(matching)} attribution groups for "
            f"{license_id!r}; the screen would quote the notices of "
            f"{'nothing' if not matching else 'two groups as one'}")
    group = matching[0]
    out = [f"{name_for(names, 'label.group')}: {license_id}"]
    out += group_carries(group, license_id, rows, names)
    notices = group.get("copyright_notices") or []
    sections = []
    # No file carries the full text (rank 4): the lines declaring the licence
    # stand in its place, before the notices as in the attribution file, each
    # quoted from the first place it was read.
    declared = (group.get("license_text") or {}).get("declaration_lines") or []
    if declared:
        places = []
        for line in declared:
            sources = line.get("sources") or []
            first = _first_source(line, "declaring line", license_id)
            more = ([f"      {name_for(names, 'label.more-declaration-places')}: "
                     f"{len(sources) - 1}"] if len(sources) > 1 else [])
            places.append((_at(first), (bool(more), lambda more=more: more)))
        sections.append((f"   {name_for(names, 'label.declaration-lines')}: "
                         f"{len(declared)}", places))
    sections.append((f"   {name_for(names, 'label.notices')}: {len(notices)}",
                     [(_at(_first_source(n, "notice", license_id)),
                       (len(n.get("sources") or []) > 1,
                        lambda n=n: notice_extras(materials, n, names)))
                      for n in notices]))
    out += in_written_order(materials, sections, names)
    out += holder_lines(materials, group, license_id, names)
    others = group.get("names_not_treated_as_rights_holders") or []
    out.append(f"   {name_for(names, 'label.non-holders')}: {len(others)}")
    for other in others:
        out += quoted(materials, other.get("path"), other.get("content_hash"),
                      *line_range(other.get("location")), names, 6)
    out.append("")
    return out


def holder_lines(materials, group, license_id, names):
    """Whether the licence's text names the rights holders of the group's
    notices: the comparison ``transform_report`` made and kept
    (``holders_against_text``), printed as counts, with
    each notice a holder of which the text does not name quoted from the first
    file carrying it. The names themselves are not printed from the record:
    what goes on screen is the file's lines, as for every notice. Nothing here
    changes what the attribution file carries."""
    against = group.get("holders_against_text") or {}
    notices = group.get("copyright_notices") or []
    out = [f"   {name_for(names, 'label.named-in-text')}: "
           f"{against.get('named', 0)}",
           f"   {name_for(names, 'label.not-named-in-text')}: "
           f"{against.get('not_named', 0)}"]
    for notice in notices:
        if notice.get("holders_in_text", True):
            continue
        first = _first_source(notice, "notice", license_id)
        out += quoted(materials, first.get("path"), first.get("content_hash"),
                      *line_range(first.get("location")), names, 6)
    return out


def written_lines(run, materials, relative, names):
    """The block lines for one deliverable, whole, against the hash the run's
    index holds for it."""
    try:
        index = finder.read_index(run)
    except finder.SearchError as error:
        raise RenderError(str(error))
    matching = [entry.get("content_hash") for entry in index.get("files") or []
                if entry.get("path") == relative]
    if relative.split("/", 1)[0] != DELIVERED or len(matching) != 1:
        raise RenderError(
            f"{relative!r} is not a file the run's index registers under "
            f"{DELIVERED}/, the directory the recipient is handed; there is no "
            f"hash to check it against")
    expected = matching[0]
    lines = materials.lines(relative, expected)
    if not lines:
        raise RenderError(f"{relative!r} is empty; there is nothing to quote")
    # The deliverable's own line replaces the "file the lines are in" line.
    return ([f"{name_for(names, 'label.written')}: {relative}"]
            + quoted(materials, relative, expected, 1, len(lines), names, 3)[1:]
            + [""])


def render(run, paths, declarations, names, requests=(), groups=(),
           written=(), instruction_like=None, numbers=(), stopped_names=None,
           copyrights=(), collect=None, asked=(), detail=False,
           plan=False, decode=None, seen=None):
    """The block, as a string ending in a newline. With ``collect`` (a list),
    the upstream strings the block shows are added to it as well. ``seen`` is
    the record of the lines already on this screen (``Materials.seen``), shared
    by the markers of one reply; without it the block stands alone."""
    # Resolved, so the source line reads the same whichever spelling of the run
    # the caller used -- the exit hook rebuilds from its own spelling.
    run = run.resolve()
    materials = Materials(run, seen)
    lines = [name_for(names, "title.excerpt"),
             screen_block.opening_rule(BLOCK_ID)]
    if paths or declarations or copyrights:
        interpretation_path = run / INTERPRETATION
        record = interpretation_path.read_bytes()
        interpretation = json.loads(record.decode("utf-8"))
        findings = {}
        for finding in interpretation.get("file_findings") or []:
            path = finding.get("path")
            if path in findings:
                raise RenderError(f"the interpretation result carries {path!r} "
                                  f"twice")
            findings[path] = finding
        if declarations:
            lines += declaration_lines(materials,
                                       interpretation.get("declarations") or [],
                                       names)
        for path in paths:
            lines += cell_lines(materials, findings, path, names)
        for path in copyrights:
            lines += copyright_lines(materials, findings, path, names)
    sources = []
    if paths or declarations or copyrights:
        sources.append((interpretation_path, record))
    if groups:
        report_path = run / (PLAN if plan else REPORT)
        report_record = report_path.read_bytes()
        report = json.loads(report_record.decode("utf-8"))
        for license_id in groups:
            lines += group_lines(materials, report.get("attribution_groups") or [],
                                 license_id, names,
                                 report.get("rows") if plan else None)
        sources.append((report_path, report_record))
    for relative in written:
        lines += written_lines(run, materials, relative, names)
    for request in requests:
        lines += reader_lines(run, materials, request, names)
    for spec in asked:
        lines += asked_lines(run, materials, spec, names, decode)
    if asked or written:
        manifest_path = run / "manifest.json"
        sources.append((manifest_path, manifest_path.read_bytes()))
    if instruction_like:
        block, source = instruction_lines(run, materials, instruction_like,
                                          numbers, names, detail)
        lines += block
        sources.append(source)
    if stopped_names:
        block, source = stopped_lines(run, materials, stopped_names, numbers,
                                      names, detail)
        lines += block
        sources.append(source)

    label = name_for(names, "label.source")
    pad = " " * (width(label) + 2)
    for source_path, source_record in sources:
        lines += [f"{label}: {source_path}", pad + content_hash(source_record)]
    lines += [screen_block.closing_rule(), ""]
    if collect is not None:
        collect.extend(materials.upstream)
    return "\n".join(lines)


class MarkerParser(argparse.ArgumentParser):
    """The command line's parser, raising instead of exiting: a marker that does
    not parse is a finding about one line of a reply, not the end of a hook."""

    def error(self, message):
        raise RenderError(f"the marker's options do not parse ({message})")

    def exit(self, status=0, message=None):
        raise RenderError("the marker asks for help or exits; give the places")


def selection_options(ap):
    """The options that say which places a block quotes: the command line's and
    a marker's alike, so the two cannot come to mean different things."""
    ap.add_argument("--run", required=True, type=Path,
                    help="the run directory (the one holding stages/ and "
                         "materials/)")
    ap.add_argument("--path", action="append", dest="paths", default=[],
                    help="a run-relative cell path whose license entries this "
                         "screen quotes; repeatable, printed in the order given")
    ap.add_argument("--copyrights", action="append", default=[],
                    help="a run-relative cell path whose copyright lines this "
                         "screen quotes; repeatable")
    ap.add_argument("--declarations", action="store_true",
                    help="quote the grounds of every author declaration")
    ap.add_argument("--group", action="append", dest="groups", default=[],
                    help="a license identifier whose attribution group in "
                         "report-result.json this screen quotes; repeatable")
    ap.add_argument("--plan", action="store_true",
                    help="with --group, quote the group from the plan stage 9 "
                         "report puts to the person before it builds "
                         "(stages/report-plan.json) instead of report-result.json")
    ap.add_argument("--written", action="append", default=[],
                    help="a run-relative deliverable, a file the run's index "
                         "registers under report/, quoted whole; repeatable")
    ap.add_argument("--reader", action="append", dest="requests", default=[],
                    help="a request id the upstream reader answered: quote the "
                         "passages its exit hook checked and passed; repeatable")
    ap.add_argument("--lines", action="append", dest="asked", default=[],
                    help="<run-relative path>:<N | N-M | N- | -K>, lines of a "
                         "file the run's index registers under materials/ or "
                         "captured/; -K is the last K lines; repeatable")
    ap.add_argument("--decode", choices=license_text_source.ENCODINGS,
                    help="with --lines, read the lines in this encoding instead "
                         "of UTF-8: the screen of stage 9 report's encoding row "
                         "shows a file not in UTF-8 read in each encoding the "
                         "person may choose")
    ap.add_argument("--instruction-like", dest="instruction_like",
                    help="a run-relative instruction-like record "
                         "(find_instruction_like.py): quote each hit")
    ap.add_argument("--stopped-names", dest="stopped_names",
                    choices=check_names.STAGES,
                    help="the stage whose stop on names to show "
                         "(check_names.py): list each name that stopped it")
    ap.add_argument("--number", action="append", dest="numbers", default=[],
                    help="with --instruction-like or --stopped-names, the hit "
                         "numbers to quote "
                         "(N or N-M; repeatable); without it, the first "
                         f"{INSTRUCTION_SHOWN}")
    ap.add_argument("--detail", action="store_true",
                    help="with --instruction-like or --stopped-names, also the "
                         "counts and the patterns the screen leaves out "
                         "(files not read as text, files read as Latin-1, each "
                         "pattern and the list's hash), for a person who asks")


def chose_nothing(args):
    return not (args.paths or args.copyrights or args.declarations
                or args.groups or args.written
                or args.requests or args.asked or args.instruction_like
                or args.stopped_names)


def numbers_problem(args):
    """Why ``--number``, ``--detail`` or ``--plan`` cannot go with these
    options, or None."""
    if args.plan and not args.groups:
        return "--plan goes with --group"
    if args.plan and args.written:
        return ("--plan quotes the plan's groups; --written quotes "
                "what the build wrote, so they cannot go with it")
    if args.decode and not args.asked:
        return "--decode goes with --lines"
    if args.detail and not (args.instruction_like or args.stopped_names):
        return "--detail goes with --instruction-like or --stopped-names"
    if not args.numbers:
        return None
    if args.instruction_like and args.stopped_names:
        return ("--number goes with one of --instruction-like and "
                "--stopped-names, not both")
    if not (args.instruction_like or args.stopped_names):
        return "--number goes with --instruction-like or --stopped-names"
    return None


def markers(text):
    """``[(line index, options text)]`` for every marker line in a reply.

    Fenced lines are not skipped: on an interactive screen the display hook is
    handed a few lines at a time and cannot tell whether a fence opened in an
    earlier batch, and the exit hook has to count what the display hook
    replaced. A run's reply has no reason to put a marker in a fence."""
    found = []
    for index, line in enumerate(text.splitlines()):
        match = MARKER.match(line)
        if match:
            found.append((index, match.group(1) or ""))
    return found


def run_in(workspace, value):
    """The run a marker names, if it is one of this workspace's runs."""
    run = Path(value).resolve()
    runs_root = Path(workspace).joinpath(*RUNS).resolve()
    if runs_root not in run.parents or not (run / "manifest.json").is_file():
        raise RenderError(f"{value} is not a run of this workspace (a directory "
                          f"under {runs_root} holding manifest.json)")
    return run


def from_marker(options, names, workspace, collect=None, seen=None):
    """The block one marker asks for, or RenderError saying why it cannot be
    built. ``collect`` and ``seen`` as in ``render``."""
    try:
        argv = shlex.split(options)
    except ValueError as error:
        raise RenderError(f"the marker's options do not split ({error})")
    ap = MarkerParser(prog=BLOCK_ID, add_help=False)
    selection_options(ap)
    args = ap.parse_args(argv)
    if chose_nothing(args):
        raise RenderError("the marker names no place: give --path, "
                          "--copyrights, --declarations, --group, --written, "
                          "--reader, --lines, "
                          "--instruction-like or --stopped-names")
    problem = numbers_problem(args)
    if problem:
        raise RenderError(problem)
    run = run_in(workspace, args.run)
    try:
        return render(run, args.paths, args.declarations, names, args.requests,
                      args.groups, args.written, args.instruction_like,
                      args.numbers, args.stopped_names, args.copyrights,
                      collect, args.asked, args.detail, args.plan,
                      args.decode, seen)
    except (OSError, ValueError) as error:
        raise RenderError(f"an input cannot be read ({type(error).__name__})")


def shown_upstream(texts, names, workspace):
    """Every upstream string the markers in ``texts`` put on the person's
    screen, built the way the display hook builds them. A marker whose block
    cannot be built showed no upstream line (``expand``), so it adds nothing.
    Each distinct marker is built once."""
    strings, seen = [], set()
    for text in texts:
        for _, options in markers(text):
            if options in seen:
                continue
            seen.add(options)
            try:
                from_marker(options, names, workspace, strings)
            except RenderError:
                continue
    return strings


def expand(text, names, workspace, seen=None):
    """The reply as the person's screen shows it: every marker line replaced by
    its block, or, where the block cannot be built, kept with a line saying so.
    What this returns reaches no model (the display hook's contract), so the
    reason may name what it likes; it still holds no upstream line.

    The markers share one record of the lines on the screen (``seen``, as in
    ``render``; a fresh one when not given), so a line one block quoted is not
    quoted again by the next. A block that cannot be built put no line on the
    screen, so it adds nothing to the record."""
    found = dict(markers(text))
    if not found:
        return text
    if seen is None:
        seen = {}
    out = []
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if index not in found:
            out.append(line)
            continue
        trial = {key: set(numbers) for key, numbers in seen.items()}
        try:
            block = from_marker(found[index], names, workspace, seen=trial)
        except RenderError as error:
            out += [line, f"({name_for(names, 'state.unbuilt')}: {error})"]
            continue
        seen.clear()
        seen.update(trial)
        out.append(block.rstrip("\n"))
    return "\n".join(out)


#: Where the display hook keeps the lines one reply has put on the screen,
#: between the batches it is handed (one file per reply, removed with its last
#: batch), beside ``held_frames``'s state.
SEEN_PLACE = (".work", "tmp", "excerpt-seen")


def seen_path(workspace, message):
    """The file holding the record of one reply's quoted lines."""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(message))[:120]
    return Path(workspace).joinpath(*SEEN_PLACE) / f"{safe}.json"


def load_seen(path):
    """The record kept at ``path``; an empty one when there is none or it does
    not read (a line is then quoted again, never left out)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: {n for n in numbers if isinstance(n, int)}
            for key, numbers in data.items()
            if isinstance(key, str) and isinstance(numbers, list)}


def save_seen(path, seen):
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(
            json.dumps({key: sorted(numbers) for key, numbers in seen.items()}),
            encoding="utf-8")
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    selection_options(ap)
    ap.add_argument("--names", required=True, type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    if chose_nothing(args):
        ap.error("give --path, --copyrights, --declarations, --group, "
                 "--written, --reader, --lines, "
                 "--instruction-like, --stopped-names, or a mix")
    if numbers_problem(args):
        ap.error(numbers_problem(args))

    try:
        names = read_names(args.names)
        block = render(args.run, args.paths, args.declarations, names,
                       args.requests, args.groups, args.written,
                       args.instruction_like, args.numbers, args.stopped_names,
                       args.copyrights, asked=args.asked, detail=args.detail,
                       plan=args.plan, decode=args.decode)
    except RenderError as error:
        return fail(str(error))
    except (OSError, ValueError) as error:
        return fail(f"cannot read an input ({error})")

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
