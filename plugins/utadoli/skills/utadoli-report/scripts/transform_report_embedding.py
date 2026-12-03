#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""report (stage 9) deterministic transform: embedding input (SPDX 2.3 tag-value).

Writes, per distribution unit, the self-describing-binary embedding input: an SPDX
2.3 tag-value document carrying that unit's per-file *resolved* conclusions
(conclusion's resolution_view = the elected side) plus the
scanner detections as LicenseInfoInFile, keyed by content checksum. `esstra
update <binary> -i <this file>` embeds it into the `.esstra` section. report
does not decide values. What the file holds is in this skill's SKILL.md. The
concluded and the detected licenses are keyed apart, and the expression is the
same SPDX 2.3 one as in the distribution SBOM, written with the official
spdx-tools library, not re-implemented.

  transform_report_embedding.py --conclusion conclusion-result.json \
      --run-dir RUN_DIR --package-name zlib --package-version 1.3 \
      --out-dir OUT_DIR

Writes OUT_DIR/embedding-input/<unit>.spdx (one document per distribution unit;
zlib: embedding-input/libz.so.1.spdx). OUT_DIR is the run's staging root
(`<run>/.staging`), not `report/`: the embedding input is a record of what was
embedded, kept directly under the run and not handed to recipients, so it
lands at `<run>/embedding-input/` (run-and-manifest.md, Run directory layout).
FileName is the name the recipient
reads, relative to the top of the source tree (SPDX 2.3 section 8.1; zlib:
./adler32.c, and ./zconf.h for the file the build generated): the root stage 4
trace's rules replace with `.` in what ESSTRA records, and the name the two
distribution SBOMs carry (`recipient_file_name`). Never the run's own storage
location (materials/, build/), which means nothing outside the run. ESSTRA matches on checksum first, filename only as tie-break, so both
spell the same file. The file *content* is read from the preserved copy: the
conclusion's files[] entry with the same content_hash (its materials/ path,
resolved against --run-dir), re-hashed to confirm it matches, then used to
compute the SPDX-2.3-mandatory SHA1 checksum (SHA-256 comes from the
content_hash itself). Carrying both lets ESSTRA match on the strongest hash
present on both sides (SHA-256 when the build recorded it, SHA-1 with a stock
recording). Detections are indexed by content_hash too, so the path-spelling
difference cannot drop them. Package name/version are passed as values by the
orchestrator (same discipline as transform_report.py: scope is not an input
file).

Determinism: every emitted field derives from the inputs. The SPDX-mandatory
creation date is the latest annotation_date in the conclusion's annotations
(the human sign-off instant -- absent annotations fail closed); the document
namespace is a URN composed of package name/version and unit (a stable URI
that asserts no web location); the creator is a fixed tool string with no
version. Same inputs, same bytes.

Files without a concluded license (or NOASSERTION) are *skipped*, not failed:
embedding is not a gate on providing it; absence of a record is the
honest state. A unit whose files all skip gets no document (noted on stderr).
Everything else fails closed: missing/empty resolution_view, a non-sha256
content_hash, a resolution_view file absent from files[], a preserved copy
that is unreadable or hashes differently, a unit name that will not do as a
filename, or any SPDX validation message.

Interpreter: needs spdx-tools (the container helper-venv python); not stdlib.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

from license_expression import get_spdx_licensing
from spdx_tools.spdx.model import (
    Actor, ActorType, Checksum, ChecksumAlgorithm, CreationInfo, Document,
    File, Relationship, RelationshipType, SpdxNoAssertion,
)
from spdx_tools.spdx.validation.document_validator import validate_full_spdx_document
from spdx_tools.spdx.writer.tagvalue.tagvalue_writer import write_document_to_file

TOOL_NAME = "utadoli"
NO_VALUE = ("NOASSERTION", "NONE")


def fail(message):
    sys.exit(f"transform_report_embedding: {message} -- fail closed")


def source_tree_name(run_dir):
    """The one source tree's directory name under ``materials/upstream/``.

    Stage 4 trace builds exactly this tree, copied to ``build/<tree>/``, and
    replaces that copy's path with ``.`` in what ESSTRA records. The recipient-facing file names take the same root, so the
    SBOMs, the embedding input and the self-describing binary name a file the
    same way.
    """
    upstream = Path(run_dir) / "materials" / "upstream"
    trees = sorted(p.name for p in upstream.iterdir() if p.is_dir()) \
        if upstream.is_dir() else []
    if len(trees) != 1:
        fail(f"{upstream} holds {len(trees)} source trees; the recipient-facing "
             f"file names are relative to the top of exactly one")
    return trees[0]


def recipient_file_name(entry, tree):
    """The name a recipient reads for a resolution_view file.

    Relative to the top of the source tree, as SPDX 2.3 section 8.1 asks:
    ``materials/upstream/<tree>/adler32.c`` -> ``./adler32.c``, and a file the
    build generated inside the tree (kept at
    ``materials/build-generated/<tree>/zconf.h``) -> ``./zconf.h``. A file the
    build generated elsewhere in its work area is ``../<dir>/...``, the
    spelling stage 4's second rule gives it. The run's own places
    (``materials/``, ``build/``) mean nothing outside the run, and stage 10's
    builder-paths check stops a deliverable that still carries them. Any other
    spelling has no rule here, so it fails closed rather than leak.
    """
    parts = PurePosixPath(entry["path"]).parts
    if parts[:2] == ("materials", "upstream") and len(parts) > 3 \
            and parts[2] == tree:
        return "./" + PurePosixPath(*parts[3:]).as_posix()
    # Where in the build's work area the file sat: the part after
    # ``materials/build-generated/`` (where the source re-run incorporated
    # it), or else the build spelling with the work area's own name dropped
    # (``build/zlib-1.3/zconf.h``, the only spelling a run has whose captured
    # files were not yet incorporated). Both name the same place, so both give the same name.
    within = None
    if parts[:2] == ("materials", "build-generated"):
        within = parts[2:]
    elif entry.get("origin") == "captured":
        spelled = PurePosixPath(entry.get("build_path") or entry["path"]).parts
        within = spelled[1:]
    if within:
        if within[0] == tree and len(within) > 1:
            return "./" + PurePosixPath(*within[1:]).as_posix()
        return "../" + PurePosixPath(*within).as_posix()
    fail(f"resolution_view file {entry['path']!r} is neither in the source tree "
         f"{tree!r} nor generated by the build, so it has no recipient-facing name")


def parse_annotation_instant(conclusion):
    """The latest annotation_date: the human sign-off instant, input-derived."""
    dates = []
    for ann in conclusion.get("annotations", []):
        raw = ann.get("annotation_date")
        if not raw:
            continue
        try:
            dates.append(datetime.fromisoformat(raw.replace("Z", "+00:00")))
        except ValueError:
            fail(f"annotations carry an unparsable annotation_date {raw!r}")
    if not dates:
        fail("conclusion has no annotation_date to derive the creation date from")
    return max(dates)


def files_index(conclusion):
    """content_hash -> {paths, detection expressions} (first-seen order, deduped).

    Keyed by content hash, not path: same content -> merged detections, and one
    stored file can sit at several paths. The resolution_view and files[] agree
    on the spelling (both the materials/ one), so the hash key papers over no
    disagreement -- content is the right key for merging detections, which is
    what this index is for.
    """
    index = {}
    for entry in conclusion.get("files", []):
        slot = index.setdefault(entry.get("content_hash"),
                                {"paths": [], "expressions": []})
        path = entry.get("path")
        if path and path not in slot["paths"]:
            slot["paths"].append(path)
        for ev in entry.get("evidence", []):
            expr = ev.get("expression")
            if ev.get("kind") != "detection" or not expr or expr in NO_VALUE:
                continue
            if expr not in slot["expressions"]:
                slot["expressions"].append(expr)
    return index


def sha1_of_preserved(run_dir, view_path, content_hash, slot):
    """SHA-1 of the file's preserved copy, existence- and hash-checked."""
    expected = content_hash.split(":", 1)[1]
    for rel_path in slot["paths"]:
        target = run_dir / rel_path
        if not target.is_file():
            continue
        data = target.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            fail(f"preserved copy {rel_path} hashes differently from the "
                 f"conclusion's content_hash for {view_path!r}")
        return hashlib.sha1(data, usedforsecurity=False).hexdigest()
    fail(f"no preserved copy readable under --run-dir for {view_path!r} "
         f"(candidates: {slot['paths']!r})")


def build_document(unit, entries, index, run_dir, package_name,
                   package_version, created, licensing, tree):
    files = []
    relationships = []
    for entry in entries:
        concluded = entry.get("concluded")
        if not concluded or concluded in NO_VALUE:
            continue  # embedding is not a gate on providing it; no record is the honest state
        content_hash = entry.get("content_hash", "")
        if not content_hash.startswith("sha256:"):
            fail(f"{entry.get('path')!r} carries a non-sha256 content_hash {content_hash!r}")
        path = entry["path"]
        # The name the recipient reads, the same one the SBOMs carry and the
        # one stage 4's rules gave the file in the binary's own record.
        shipped_name = recipient_file_name(entry, tree)
        slot = index.get(content_hash)
        if slot is None:
            fail(f"resolution_view file {path!r} has no files[] entry with "
                 f"the same content_hash")
        position = len(files)
        files.append(File(
            name=shipped_name,
            spdx_id=f"SPDXRef-File{position}",
            checksums=[
                Checksum(ChecksumAlgorithm.SHA256, content_hash.split(":", 1)[1]),
                Checksum(ChecksumAlgorithm.SHA1,
                         sha1_of_preserved(run_dir, path, content_hash, slot)),
            ],
            license_concluded=licensing.parse(concluded),
            license_info_in_file=[
                licensing.parse(expr) for expr in slot["expressions"]
            ],
            copyright_text=SpdxNoAssertion(),
        ))
        relationships.append(Relationship(
            "SPDXRef-DOCUMENT", RelationshipType.DESCRIBES, f"SPDXRef-File{position}"))
    if not files:
        return None
    creation_info = CreationInfo(
        spdx_version="SPDX-2.3",
        spdx_id="SPDXRef-DOCUMENT",
        name=f"{package_name}-{package_version}-{unit}-embedding-input",
        document_namespace=(
            f"urn:{TOOL_NAME}:embedding-input:"
            f"{package_name}:{package_version}:{unit}"
        ),
        creators=[Actor(ActorType.TOOL, TOOL_NAME)],
        created=created,
    )
    return Document(creation_info=creation_info, files=files,
                    relationships=relationships)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--run-dir", required=True, help="run directory (preserved-copy path base)")
    ap.add_argument("--package-name", required=True, help="package name (scope package.name)")
    ap.add_argument("--package-version", required=True, help="package version (scope package.version)")
    ap.add_argument("--out-dir", required=True, help="the run's staging root (gets embedding-input/<unit>.spdx; "
                         "not report/, since the embedding input is not handed to "
                         "recipients)")
    args = ap.parse_args()

    conclusion = json.loads(Path(args.conclusion).read_text(encoding="utf-8"))
    run_dir = Path(args.run_dir)
    out_dir = Path(args.out_dir)

    view = conclusion.get("resolution_view", [])
    if not view:
        fail("conclusion carries no resolution_view; nothing to embed")

    by_unit = {}
    for entry in view:
        by_unit.setdefault(entry["unit"], []).append(entry)

    created = parse_annotation_instant(conclusion)
    index = files_index(conclusion)
    licensing = get_spdx_licensing()
    tree = source_tree_name(run_dir)

    target_dir = out_dir / "embedding-input"
    for unit, entries in by_unit.items():
        if not unit or "/" in unit or unit in (".", ".."):
            fail(f"unit name {unit!r} will not do as a filename")
        document = build_document(unit, entries, index, run_dir,
                                  args.package_name, args.package_version,
                                  created, licensing, tree)
        if document is None:
            print(f"transform_report_embedding: unit {unit!r} has no concluded "
                  f"files; no document written", file=sys.stderr)
            continue
        messages = validate_full_spdx_document(document)
        if messages:
            for message in messages:
                print(f"transform_report_embedding: SPDX validation: "
                      f"{message.validation_message}", file=sys.stderr)
            fail(f"unit {unit!r} produced an invalid SPDX document")
        target_dir.mkdir(parents=True, exist_ok=True)
        write_document_to_file(document, str(target_dir / f"{unit}.spdx"),
                               validate=False)


if __name__ == "__main__":
    main()
