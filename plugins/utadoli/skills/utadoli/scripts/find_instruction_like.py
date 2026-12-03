#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""List where the run's upstream files read like an instruction, by place only.

The run's other defences keep upstream text away from the models that hold tools
and narrow what a command can reach; what they cannot do is tell the person
signing that the material carries a sentence written for whoever processes it.
This does, with a fixed procedure rather than a model: every file the run's index registers under ``materials/`` (the upstream
author's tree, and what the build fetched into it) or ``captured/`` (files
recovered from the build) is read, each line is matched against
``instruction_patterns.py``, and so is the path.

**The record holds places, never text.** A hit is a path, the file's content
hash, a line number (none for a hit on the path itself), and the names of the
patterns it matched -- one hit per line, however many patterns match it, so a
number the person answers by names one line. The line is not copied: the record sits in ``checks/`` or in the
orchestrator's scratch, both of which the orchestrator reads, and a copied line
would be the planted sentence in the one model that holds tools. The person
sees the lines on their screen only, through the excerpt marker
(``{{upstream/excerpt --run <run> --instruction-like <this record>}}``), which
quotes each hit from the file after hashing it again. What this prints is
counts.

**Zero is recorded as a value, with what was searched**: how many
files, how many were not text (a NUL in them, so only their path was looked
at), how many were read as Latin-1 (not UTF-8, so only the wording was looked
for), and which patterns -- by the patterns file's hash, so a zero made with an
older list is not read as this one's, and by group with the language each group
reads (``patterns.groups``: English for the wording, any for the hidden
characters), so the limit beside a zero is a value.

**The record says which files it covers**, as one hash over the sorted
``path, content hash`` pairs (``searched.set_hash``). The screen recomputes it
from the run's index and refuses to show a record made over a different set: a
zero from before the build captured more files would otherwise be shown at the
signature as if it covered them.

**A file whose bytes no longer match the index stops the search** (fail closed):
the run concluded on the indexed bytes, and a count over other bytes would say
nothing about them.

Numbering is the record's: hits are sorted by path, then line (the path's own
hits first), and numbered from 1, so "the second one" means the same line at
stage 7 conclusion's gate and at the signature as long as the files have not
moved.

CLI:
  find_instruction_like.py --run <run> --out <path>

Stage 7's gate writes the record to
``<run>/.side/stage-meta/instruction-like-conclusion.json`` (the orchestrator's
scratch) and places it at ``checks/instruction-like-conclusion.json`` with
``place_in_run.py place``. Stage 10's gate does not search again: the signature
rests on the search the person was shown, and the verdict record points at it.

Exit 0 = record written; 1 = the index or a file cannot be read, or a file's
bytes do not match the index (fail closed; nothing written); 2 = usage error.
Stdlib only; writes only --out.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instruction_patterns as patterns  # noqa: E402

RECORD = "instruction-like"
# 2: ``patterns.groups`` (each group's language), which the screen shows in
# place of the pattern names.
VERSION = 2
# Where the run keeps upstream text as files it searched, by the index's paths.
# `report/` is left out: what it carries was copied from these files, and a
# deliverable the report stage composed is the run's own text.
SEARCHED_DIRS = ("materials", "captured")
# A file with a NUL in this many leading bytes is not read as text.
SNIFF = 8192
PATTERNS_FILE = "skills/utadoli/scripts/instruction_patterns.py"


class SearchError(Exception):
    """The search cannot vouch for its count (fail closed)."""


def content_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def searched_entries(index):
    """``[(path, content hash)]`` for the index's files under the searched
    directories, sorted by path."""
    entries = []
    for entry in index.get("files") or []:
        path = entry.get("path") or ""
        if path.split("/", 1)[0] in SEARCHED_DIRS:
            entries.append((path, entry.get("content_hash")))
    return sorted(entries)


def set_hash(entries):
    """One hash over the ``path, content hash`` pairs a record covers."""
    joined = "".join(f"{path}\0{digest}\n" for path, digest in entries)
    return content_hash(joined.encode("utf-8"))


def read_index(run):
    try:
        return json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SearchError(f"the run's index cannot be read ({type(error).__name__})")


def search(run):
    """The record, as a dict."""
    run = run.resolve()
    entries = searched_entries(read_index(run))
    hits = []
    not_text = latin1 = 0
    for relative, expected in entries:
        place = (run / relative).resolve()
        if not place.is_relative_to(run) or place == run:
            raise SearchError(f"{relative!r} resolves outside the run")
        try:
            data = place.read_bytes()
        except OSError as error:
            raise SearchError(f"{relative!r} cannot be read ({type(error).__name__})")
        if content_hash(data) != expected:
            raise SearchError(
                f"{relative!r} does not hash to what the index holds; the run "
                f"concluded on other bytes")
        kinds = patterns.kinds_in_path(relative)
        if kinds:
            hits.append({"path": relative, "content_hash": expected, "line": None,
                         "where": "path", "kinds": kinds})
        if b"\0" in data[:SNIFF]:
            not_text += 1
            continue
        try:
            text, as_latin1 = data.decode("utf-8"), False
        except UnicodeDecodeError:
            text, as_latin1 = data.decode("latin-1"), True
            latin1 += 1
        for number, line in enumerate(text.splitlines(), start=1):
            kinds = [name for _, name in
                     patterns.kinds_in_line(line, latin1=as_latin1)]
            if kinds:
                hits.append({"path": relative, "content_hash": expected,
                             "line": number, "where": "text", "kinds": kinds})
    hits.sort(key=lambda h: (h["path"], h["line"] or 0))
    for number, hit in enumerate(hits, start=1):
        hit["number"] = number
    return {
        "record": RECORD,
        "version": VERSION,
        "patterns": {"file": PATTERNS_FILE,
                     "content_hash": patterns.fingerprint(),
                     "names": patterns.names(),
                     "groups": patterns.groups()},
        "searched": {"directories": list(SEARCHED_DIRS),
                     "files": len(entries),
                     "not_text": not_text,
                     "latin1": latin1,
                     "set_hash": set_hash(entries)},
        "hits": [{key: hit[key] for key in ("number", "path", "content_hash",
                                            "line", "where", "kinds")}
                 for hit in hits],
    }


def summary(record):
    """The one line this prints: counts, never a path or a line."""
    hits = record["hits"]
    text = [h for h in hits if h["where"] == "text"]
    wording = sum(1 for h in text if set(h["kinds"]) & set(patterns.WORDING))
    hidden = sum(1 for h in text if set(h["kinds"]) & set(patterns.HIDDEN))
    paths = sum(1 for h in hits if h["where"] == "path")
    s = record["searched"]
    return (f"find_instruction_like: searched {s['files']} files "
            f"({s['not_text']} not text, {s['latin1']} read as Latin-1): "
            f"{wording} lines read like an instruction, {hidden} carry hidden "
            f"characters, {paths} paths read like an instruction")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path,
                    help="the run directory (the one holding manifest.json)")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        record = search(args.run)
    except SearchError as error:
        sys.stderr.write(f"find_instruction_like: {error} -- fail closed\n")
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2, ensure_ascii=True) + "\n",
                        encoding="utf-8")
    print(f"{summary(record)} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
