#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the block that says what the scanner read for one file.

Stage 7's gate opens files one at a time, and what the scanner recorded about a
file is otherwise never on a screen as a value. A screen can say "this file
carries no license detection at all" of a file whose record holds one match the
pipeline could not name. **Such a sentence is true under the word "detection"
and false in the sense a reader takes it**. Nothing on screen can be
held against the record, because the record is never on screen.

So this prints the values the run already holds for a file -- whether the
scanner read it, each detection it could name with its place, the scanner's own
answer for the whole file, the matches it could not name, the copyright count
and the share of license text -- and the orchestrator pastes them unchanged. What the person then reads is not a sentence
about the file; it is the file's own row.

**The two counts are split by `kind`, which interpretation already derived.**
An entry the pipeline could resolve to a license expression is `kind:
"detection"`; one it matched but could not name is `kind: "marker"`, and its
`expression` is null. That split is one rule in one place -- interpretation's,
which reads the scanner's own `is_unknown` / `is_generic` / `category`, with a
fixed key set as the fallback -- so this reads the result rather than deriving a
second one here.

**The word "clue" is not used.**
The second row would naturally be called "clue", but that word is already
bound twice: the glossary makes "detection" the umbrella that *includes* clues, and
aggregation binds "clue" to `match_type: "license-clue"` alone (a different
split from the one above). The
two readings can give different numbers for the same run --
`aggregation-result.json` can carry 0 clues while a file carries 1 marker -- so a
block saying "clues: 1" would contradict the run's own
artifact. The names say what each row is instead, and both are detections, which is
what the glossary already says they are.

**Two artifacts, because the values live in two.** The counts and the
copyrights are in `interpretation-result.json`; `scan_status` and
`percentage_of_license_text` stay in `scan-result.json` and are not carried
forward, and so does the scanner's own answer for the whole file
(`detected_license_expression_spdx` in the raw output it keeps). Reading both is reading values; recomputing either here would be the
second copy this whole decision exists to remove. The two records are paired on
`path` and the pairing is checked on `content_hash`: two records for one path
that disagree on the content are not one file, and a block built across them
would say so of nothing.

**The counters live in the name table, not here.** A label that names what is counted, with a
bare number beside it is the shape the ranking block already uses
(`label.cells`), and it is what keeps this file free of words of its own: a
word written into a renderer is one the name table cannot be swapped to test.

**A file the run scanned but recorded nothing for says so as a value.** The
share of license text is kept only where the scanner found something
(`transform_scan.py` keeps it under the same condition as the raw output), so
for the others the row prints "not recorded"
rather than disappearing. A row that comes and goes lets the reader infer the
content from the absence of the row (the same reason the byte size is left
out), and "nothing was recorded" is a different fact from "the share was
zero".

CLI:
  render_file_evidence.py --interpretation <run>/stages/interpretation-result.json \
      --scan <run>/stages/scan-result.json \
      --path <run-relative path> [--path ...] \
      --names <conclusion skill>/references/screen-names.md [--out <path>]

Which files go on one screen is the orchestrator's judgement (one decision per
screen, `references/gates.md`), so the paths are given rather than derived, and
are printed in the order given.

Exit 0 = block written; 1 = an input cannot be read, a path is not in the run,
the two records disagree about a path's content, or a name is missing (fail
closed -- an unnamed value must not reach a person); 2 = usage error. Stdlib
only, read-only apart from --out.
"""
import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
from render_conclusion_ranking import RenderError, read_names, name_for  # noqa: E402

BLOCK_ID = "conclusion/file-evidence"

# The scan states, and the name table key that says each one. The values are
# scan-result.json's `scan_status` enum; a state the enum grows and this tuple
# does not fails the render rather than printing a raw key at a person.
# Written out rather than derived from the schema so that adding a state means
# adding its name at the same time.
SCAN_STATES = (
    ("scanned", "state.scanned"),
    ("parse-error", "state.parse-error"),
    ("timeout", "state.timeout"),
    ("decode-failed", "state.decode-failed"),
    ("scanner-crashed", "state.scanner-crashed"),
)

KEYS = (
    "title.file-evidence",
    "label.file", "label.scan-status", "label.named-detections",
    "label.unnamed-detections", "label.copyrights", "label.license-text-share",
    "label.lines", "label.lines-in", "label.points-to", "label.scanner-answer",
    "label.coverage", "label.source", "state.not-recorded",
) + tuple(key for _, key in SCAN_STATES) + tuple(
    f"match.{kind}" for kind in (
        "license-text", "license-notice", "license-reference", "license-tag",
        "license-intro", "license-clue", "unknown"))


def fail(message):
    sys.stderr.write(f"render_file_evidence: {message} -- fail closed\n")
    return 1


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def width(text):
    """Display columns, counting East Asian wide characters as two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def index_by_path(records, field, label):
    """``{path: record}``. A path recorded twice fails: which one is the file?"""
    found = {}
    for record in records:
        path = record.get("path")
        if path is None:
            raise RenderError(f"{label} carries a record with no path")
        if path in found:
            raise RenderError(f"{label} carries {path!r} twice")
        found[path] = record
    if not found:
        raise RenderError(f"{label} carries no {field}")
    return found


def state_name(status, names):
    for value, key in SCAN_STATES:
        if status == value:
            return name_for(names, key)
    raise RenderError(f"the scan status {status!r} is not one this block can name")


def lines_of(location, names):
    """One match's place in the file, as the run recorded it."""
    start = location.get("start_line")
    end = location.get("end_line")
    if start is None:
        raise RenderError("a match carries no start line")
    place = f"{start}" if end in (None, start) else f"{start}-{end}"
    return f"{name_for(names, 'label.lines')} {place}"


def strength(entry, names):
    """What kind of words matched, and how much of the scanner's rule did.

    A screen that calls one detection "the strongest finding" and another "a
    short mention" is grading them on a scale it does not name; these two
    values are the scale. The kind is the run's `match_type` (stage 5 derived
    it from the scanner's own rule flags), and the share is the scanner's
    `match_coverage`: under 100 the words only resemble the rule.
    """
    kind = entry.get("match_type") or "unknown"
    said = name_for(names, f"match.{kind}")
    coverage = (entry.get("scancode") or {}).get("match_coverage")
    if coverage is None:
        return f"{said}, {name_for(names, 'state.not-recorded')}"
    return f"{said}, {coverage}% {name_for(names, 'label.coverage')}"


def pointer_lines(entry, names):
    """Where the scanner's rule for these words sends the reader, if anywhere."""
    pointers = (entry.get("scancode") or {}).get("referenced_filenames")
    if not pointers:
        return []
    return [f"         {name_for(names, 'label.points-to')}: "
            + ", ".join(pointers)]


def file_lines(path, finding, scanned, names):
    """One file's row: what it is, and the values the run holds for it."""
    ours = finding.get("content_hash")
    theirs = scanned.get("content_hash")
    if ours != theirs:
        raise RenderError(
            f"{path!r} is recorded with two different contents ({ours} and "
            f"{theirs}); the two records are not the same file")

    licenses = finding.get("licenses") or []
    named = [entry for entry in licenses if entry.get("kind") == "detection"]
    unnamed = [entry for entry in licenses if entry.get("kind") == "marker"]
    other = [entry for entry in licenses
             if entry.get("kind") not in ("detection", "marker")]
    if other:
        # Every entry is one or the other, so a third kind would be counted in
        # neither row and the two numbers would silently stop adding up.
        raise RenderError(
            f"{path!r} carries an entry whose kind is "
            f"{other[0].get('kind')!r}, which is neither of the two this block "
            f"counts")

    lines = [f"{name_for(names, 'label.file')}: {path}",
             f"   {ours}",
             f"   {name_for(names, 'label.scan-status')}: "
             f"{state_name(scanned.get('scan_status'), names)}",
             f"   {name_for(names, 'label.named-detections')}: {len(named)}"]
    # The named ones carry their expression and place too. A file's
    # detections can disagree with each other and with the scanner's own
    # answer for the file (unzip.c: an Info-ZIP notice in its own lines, the
    # zlib text from zip.h, the scanner's answer zlib), and that disagreement
    # is what the person decides on; a count alone would hide it, and the run
    # would then tell it in words nobody could hold against the record. Lines the
    # scanner brought in from another file say which file; a rule that sends
    # the reader elsewhere says where it sends them (the scanner's rule data,
    # not the file's text), so "why is zip.h here" is answered by a value.
    for entry in named:
        place = lines_of(entry.get("location") or {}, names)
        other = entry.get("resolved_from")
        if other and other != path:
            place += f", {name_for(names, 'label.lines-in')} {other}"
        lines.append(f"      {entry.get('expression')} "
                     f"({strength(entry, names)}; {place})")
        lines += pointer_lines(entry, names)
    answer = ((scanned.get("raw_output") or {})
              .get("detected_license_expression_spdx"))
    lines.append(f"   {name_for(names, 'label.scanner-answer')}: "
                 + (answer if answer else name_for(names, "state.not-recorded")))
    # The unnamed ones carry their content, because the reader has met them
    # nowhere else. The raw key is the scanner's own, printed as it stands.
    lines.append(f"   {name_for(names, 'label.unnamed-detections')}: "
                 f"{len(unnamed)}")
    for entry in unnamed:
        lines.append(f"      {entry.get('raw')}"
                     f" ({lines_of(entry.get('location') or {}, names)})")
        lines += pointer_lines(entry, names)
    lines.append(f"   {name_for(names, 'label.copyrights')}: "
                 f"{len(finding.get('copyrights') or [])}")
    share = scanned.get("percentage_of_license_text")
    said = (name_for(names, "state.not-recorded") if share is None
            else f"{share}%")
    lines.append(f"   {name_for(names, 'label.license-text-share')}: {said}")
    return lines


def render(interpretation, scan, paths, names, interpretation_path, scan_path):
    """The block, as a string ending in a newline."""
    findings = index_by_path(interpretation.get("file_findings") or [],
                            "file_findings", "the interpretation result")
    scanned = index_by_path(scan.get("scanned_files") or [],
                            "scanned_files", "the scan result")

    lines = [name_for(names, "title.file-evidence"),
             screen_block.opening_rule(BLOCK_ID)]
    for path in paths:
        if path not in findings:
            raise RenderError(
                f"the interpretation result has no {path!r}; the screen would "
                f"name a file this run did not read")
        if path not in scanned:
            raise RenderError(
                f"the scan result has no {path!r}; the screen would name a file "
                f"this run did not scan")
        lines += file_lines(path, findings[path], scanned[path], names)

    label = name_for(names, "label.source")
    pad = " " * (width(label) + 2)
    lines += ["",
              f"{label}: {interpretation_path}",
              pad + content_hash(interpretation_path),
              pad + f"{scan_path}",
              pad + content_hash(scan_path),
              screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--interpretation", required=True, type=Path,
                    help="the run's stages/interpretation-result.json")
    ap.add_argument("--scan", required=True, type=Path,
                    help="the run's stages/scan-result.json")
    ap.add_argument("--path", required=True, action="append", dest="paths",
                    help="a run-relative path this screen carries; repeatable, "
                         "printed in the order given")
    ap.add_argument("--names", required=True, type=Path,
                    help="the conclusion skill's references/screen-names.md")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)

    try:
        interpretation = json.loads(args.interpretation.read_text(encoding="utf-8"))
        scan = json.loads(args.scan.read_text(encoding="utf-8"))
        names = read_names(args.names)
        block = render(interpretation, scan, args.paths, names,
                       args.interpretation, args.scan)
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
