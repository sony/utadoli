#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""scan (stage 3) deterministic transform: normalize raw scanner output.

Normalizes the ScanCode raw JSON (--json-pp) into scan-result.json with three
layers per file: (1) common scanner-independent fields, (2) a small
scanner-specific block with the values later stages key on -- including the
match-nature flags, the scanner's own per-match SPDX expression, and the
scanner's own facts about the matched key (its license category, its two flags
of uncertainty, and the page that explains it) -- and (3) the raw per-file
output attached whole. Detection only; no resolution. 1:1 with the rules in
this skill's SKILL.md.

Inputs are explicit file paths (the orchestrator owns run-directory layout,
staging, finalize, ledger, and gates -- this script only transforms):

  transform_scan.py --raw scan-result.raw.json --materials materials --out OUT.json

**Every file in materials/ is accounted for, or the stage stops.** The scanner
leaves some files out of its output without an error, and a file with no record
would drop out of every later stage without anyone seeing it: interpretation
marks it not-scanned, aggregation does not count it, and conclusion has no row
to ask about. So the transform walks ``--materials`` (names only, regular files
only -- a symbolic link, a FIFO or a device file is not a file the run counts
either) and compares the list with the output's ``type: file`` records. A
missing file whose path has a segment among the version-control names the
pinned scanner always skips (``SCANNER_SKIPS``) is recorded in
``skipped_files``, with its content hash and the name it was skipped for, and
the run goes on: those are not clearance material and no compiler opens them.
Any other missing file stops the stage and is named. The list is copied from
the pinned scanner; a version that skips a new name lands that name on the
stopping side, so a change there is never silent.

**Nothing else is read from disk but the raw output.** Both the nature flags and the
license facts come from blocks the scanner puts at the top of that output when
it is run with ``--license-references`` (stage 3's SKILL.md spells the
invocation): ``license_rule_references`` carries the flags per rule identifier,
``license_references`` the facts per license key. The flags are not read out of
the scanner's own rule database directory by parsing the front matter of each
.RULE file: that would mean depending on the layout and file format inside the
scanner, which a version bump can change without saying so.

The two blocks are treated differently when absent, and the difference is where
a missing value can fall back to. **No flags block stops the run**: the flags
are hand labels per rule, nothing else carries them, and going on without them
would quietly weaken stage 7's confidence ranking. No facts block does not
stop: stage 5 falls back to its known-key set.

**The rule's pointers ride with the flags.** A rule whose words send the
reader to another file (a notice saying the terms are in LICENSE and in zip.h)
lists those names in the same block, as ``referenced_filenames``; the
scanner uses them to bring the named file's text in, and that is why a match can
carry another file's lines (``from_file``). Without the names the gate can show
that the lines are another file's but not why that file came in, and that is
the question a person asks of it. Only a non-empty list is carried, on the match it
belongs to; the names are the scanner's rule data, not the scanned file's text.

A match whose identifier is not listed in the flags block gets no flags -- the
safe direction: later stages treat it as unclassifiable rather than trusting
invented values.
A match whose expression is compound (AND/OR/WITH) gets no facts either -- a
combination of identified licenses is not a key whose family is in doubt.

Standard library only (runs with the container python3).
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

# The names ScanCode always leaves out of its output, without an error and even
# when named with --include: commoncode's ``ignores_VCS`` in the pinned
# container (the ScanCode version containers/image-pin.txt pins;
# commoncode/ignore.py, applied by
# commoncode/resource.py ``skip_ignored``). The scanner lowercases both the path
# and the names and matches a name against any one segment of the path (the
# three it writes as ``*/name`` are the same match below the scan root), so a
# directory of that name takes every file under it along. Kept lowercase here
# for the same comparison.
SCANNER_SKIPS = frozenset(name.lower() for name in (
    ".bzr", ".bzrignore", ".git", ".gitignore", ".gitattributes", ".hg",
    ".hgignore", ".repo", ".svn", ".svnignore", ".tfignore", "vssver.scc",
    "CVS", ".cvsignore", "_MTN", "_darcs", "{arch}",
))

# How many missing names the stopping message spells before it counts the rest.
MAX_NAMED = 20

# The sha256 of zero bytes, for the empty files the scanner gives no checksum.
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()

# Layer-2 nature flags, in schema property order (schemas/v1/scan-result.json
# scancodeBlock); only flags spelled out in the rule's front matter are True.
FLAG_KEYS = [
    "is_license_text",
    "is_license_notice",
    "is_license_reference",
    "is_license_tag",
    "is_license_intro",
    "is_license_clue",
]

# The scanner's own facts about a license key, in schema property order
# (schemas/v1/scan-result.json scancodeBlock). Copied from the raw output's
# license_references block: stage 5 judges marker-or-detection from the first
# three, and the human gate reads out all four.
FACT_KEYS = ["category", "is_unknown", "is_generic", "licensedb_url"]


def rule_flags_index(raw):
    """rule identifier -> its six nature flags.

    Built from the raw output's top-level ``license_rule_references`` block,
    which the scanner writes when it is run with ``--license-references``. The
    block lists every rule the scan referenced, .LICENSE rules included -- those
    arrive with ``is_license_text`` already true, so nothing has to be baked
    here.

    A missing block returns None, which the caller treats as a stopping
    condition rather than as "no flags": see the module docstring for why the
    flags and the facts differ on that.
    """
    refs = raw.get("license_rule_references")
    if refs is None:
        return None
    index = {}
    for ref in refs:
        ident = ref.get("identifier")
        if ident:
            index[ident] = {key: bool(ref.get(key)) for key in FLAG_KEYS}
    return index


def rule_pointers_index(raw):
    """rule identifier -> the file names the rule points the reader to.

    Read from the same ``license_rule_references`` block as the flags. Rules
    that point nowhere are left out, so a match without the key means the rule
    names no file -- not that the names were lost.
    """
    index = {}
    for ref in raw.get("license_rule_references") or []:
        ident = ref.get("identifier")
        names = ref.get("referenced_filenames") or []
        if ident and names:
            index[ident] = [str(name) for name in names]
    return index


def license_facts_index(raw):
    """scanner key -> the scanner's own facts about that key.

    Built from the raw output's top-level ``license_references`` block, which
    is present only when the scanner ran with ``--license-references``. An
    empty index therefore means "this raw output does not carry the facts",
    which is what stage 5 keys its fallback on -- not "the facts are all
    false".
    """
    index = {}
    for ref in raw.get("license_references") or []:
        key = ref.get("key")
        if not key:
            continue
        facts = {name: ref[name] for name in FACT_KEYS
                 if ref.get(name) is not None}
        if facts:
            index[key] = facts
    return index


def derive_scan_status(raw_file):
    """Map the scanner's per-file scan_errors to the scan_status enum."""
    errors = raw_file.get("scan_errors") or []
    if not errors:
        return "scanned"
    if any("timeout" in str(e).lower() for e in errors):
        return "timeout"
    return "scanner-crashed"


def build_license_entry(match, flags_index, facts_index=None,
                        pointers_index=None):
    """One layer-1 + layer-2 license entry from one raw match (or clue)."""
    entry = {
        "license": match["license_expression"],
        "scanner": "scancode",
        "location": {
            "start_line": match["start_line"],
            "end_line": match["end_line"],
        },
    }
    block = {}
    if "score" in match:
        block["score"] = match["score"]
    if "match_coverage" in match:
        block["match_coverage"] = match["match_coverage"]
    if "rule_identifier" in match:
        block["rule"] = match["rule_identifier"]
    if "matcher" in match:
        block["matcher"] = match["matcher"]
    if match.get("license_expression_spdx"):
        block["license_expression_spdx"] = match["license_expression_spdx"]
    if match.get("from_file"):
        block["from_file"] = match["from_file"]
    if "rule_relevance" in match:
        block["rule_relevance"] = match["rule_relevance"]
    if "matched_length" in match:
        block["matched_length"] = match["matched_length"]
    flags = (flags_index or {}).get(match.get("rule_identifier", ""))
    if flags is not None:
        block.update(flags)
    pointers = (pointers_index or {}).get(match.get("rule_identifier", ""))
    if pointers:
        block["referenced_filenames"] = pointers
    # The scanner's own facts about the matched key, when the raw output
    # carries them and the expression is a single key.
    facts = (facts_index or {}).get(match["license_expression"])
    if facts:
        block.update(facts)
    if block:
        entry["scancode"] = block
    return entry


def build_copyrights(raw_file):
    """Copyright entries; holder joined only on an exact line-range match.

    The scanner reports copyrights and holders as parallel lists whose line
    ranges usually coincide but can differ; the holder is attached only when
    its range equals the copyright's (the pairing must stay recoverable, not
    asserted -- a non-matching range is left for later stages to pair by
    proximity).
    """
    holders = raw_file.get("holders") or []
    entries = []
    for item in raw_file.get("copyrights") or []:
        entry = {
            "statement": item["copyright"],
            "scanner": "scancode",
            "location": {
                "start_line": item["start_line"],
                "end_line": item["end_line"],
            },
        }
        for holder in holders:
            if (
                holder.get("start_line") == item["start_line"]
                and holder.get("end_line") == item["end_line"]
                and holder.get("holder")
            ):
                entry["holder"] = holder["holder"]
                break
        entries.append(entry)
    return entries


def build_scanned_file(raw_file, flags_index, facts_index=None,
                       pointers_index=None):
    entry = {
        "path": raw_file["path"],
        "content_hash": "sha256:" + raw_file["sha256"],
        "scan_status": derive_scan_status(raw_file),
    }
    licenses = []
    for detection in raw_file.get("license_detections") or []:
        for match in detection.get("matches") or []:
            licenses.append(build_license_entry(match, flags_index, facts_index,
                                                pointers_index))
    for clue in raw_file.get("license_clues") or []:
        licenses.append(build_license_entry(clue, flags_index, facts_index,
                                            pointers_index))
    copyrights = build_copyrights(raw_file)
    has_detection = bool(licenses or copyrights)
    if has_detection and "percentage_of_license_text" in raw_file:
        entry["percentage_of_license_text"] = raw_file["percentage_of_license_text"]
    entry["licenses"] = licenses
    entry["copyrights"] = copyrights
    # Kept for every file, not only where a licence or a copyright was found:
    # the scanner's author lines, its classification (--classify) and whether
    # the file is source or text are facts about a file with neither, and later
    # stages read them there (an AUTHORS of names alone, a PATENTS the scanner
    # finds nothing in). Readers narrow; this record does not.
    entry["raw_output"] = raw_file
    return entry


def materials_files(materials):
    """Every regular file under ``materials``, spelled as the scanner spells it.

    The scanner names a file from the directory it was given: scanning
    ``materials/`` gives ``materials/upstream/...``. Symbolic links (to a file
    or to a directory) and other special files are left out, as the scanner
    leaves them out and as the run's own hashing does.
    """
    root = Path(materials).resolve()
    found = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if full.is_symlink() or not full.is_file():
                continue
            rel = full.relative_to(root).as_posix()
            found[f"{root.name}/{rel}"] = full
    return found


def skipped_for(path):
    """The segment of ``path`` the scanner skips the file for, or None."""
    for segment in path.split("/")[1:]:
        if segment.lower() in SCANNER_SKIPS:
            return segment
    return None


def sha256_of(full):
    digest = hashlib.sha256()
    with open(full, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()


def account_for_materials(materials, recorded_paths):
    """Compare materials/ with the scanner's records.

    Returns the ``skipped_files`` entries for the files the scanner always
    skips, and the paths of any other file with no record (the caller stops on
    those).
    """
    skipped = []
    missing = []
    for path, full in materials_files(materials).items():
        if path in recorded_paths:
            continue
        name = skipped_for(path)
        if name is None:
            missing.append(path)
        else:
            skipped.append({
                "path": path,
                "content_hash": sha256_of(full),
                "skipped_for": name,
            })
    return skipped, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", required=True, help="ScanCode raw JSON (--json-pp output)")
    ap.add_argument("--materials", required=True,
                    help="the materials/ directory the scanner was run over")
    ap.add_argument("--out", required=True, help="output scan-result.json")
    args = ap.parse_args()
    if not Path(args.materials).is_dir():
        sys.exit(f"transform_scan: --materials is not a directory: {args.materials}")

    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    flags_index = rule_flags_index(raw)
    if flags_index is None:
        sys.exit(
            "transform_scan: the raw output carries no license_rule_references "
            "block, so the match-nature flags cannot be read -- run the scanner "
            "with --license-references (this skill's SKILL.md spells the "
            "invocation) and transform that output. Going on without the flags "
            "would leave every match unclassifiable and weaken stage 7's "
            "confidence ranking without saying so."
        )
    facts_index = license_facts_index(raw)
    pointers_index = rule_pointers_index(raw)
    scanned_files = []
    for raw_file in raw.get("files", []):
        if raw_file.get("type") != "file":
            continue
        if raw_file.get("sha256") is None:
            if "sha256" in raw_file and raw_file.get("size") == 0:
                # The scanner writes no checksum for an empty file (sha256,
                # sha1 and md5 all null); the file's bytes are known, so its
                # hash is too. Without this an empty file -- an __init__.py,
                # a placeholder -- would crash the stage.
                raw_file = dict(raw_file, sha256=EMPTY_SHA256)
            else:
                sys.exit(
                    "transform_scan: raw entry has no sha256 (run the scanner "
                    f"with --info): {raw_file.get('path')}"
                )
        scanned_files.append(
            build_scanned_file(raw_file, flags_index, facts_index,
                               pointers_index)
        )

    recorded = {entry["path"] for entry in scanned_files}
    skipped, missing = account_for_materials(args.materials, recorded)
    if missing:
        named = "\n".join(f"  {path}" for path in missing[:MAX_NAMED])
        more = len(missing) - MAX_NAMED
        if more > 0:
            named += f"\n  ... and {more} more"
        sys.exit(
            f"transform_scan: the scanner wrote no record for {len(missing)} "
            f"file(s) in {args.materials}:\n{named}\n"
            "No record is not the same as scanned with nothing found (that file "
            "has a record with no license). A file with no record drops out of "
            "the conclusion and the attribution documents without anyone seeing "
            "it, so this stage stops. Check that the scanner ran over this "
            "materials/ directory and finished; if it skips a name the list in "
            "this script does not know, the pinned scanner changed."
        )

    doc = {"schema_version": "1", "scanned_files": scanned_files}
    if skipped:
        doc["skipped_files"] = skipped
    Path(args.out).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    no_detection = sum(1 for entry in scanned_files
                       if not entry["licenses"] and not entry["copyrights"])
    print(
        f"wrote {args.out} (scanned={len(scanned_files)}, of which with nothing "
        f"found={no_detection}; skipped by the scanner={len(skipped)})"
    )


if __name__ == "__main__":
    main()
