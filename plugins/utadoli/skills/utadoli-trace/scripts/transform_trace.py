#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""trace (stage 4) deterministic transform: assemble the as-built record.

The stage's deterministic half: assemble ``trace-result.json`` out of
inputs that all live in the run -- the instrumentation record
(``trace-records.json``), the before/after diff (``trace-diff.json``),
``materials/``, and the two trees the outward-facing half wrote (``captured/`` and
``instrumented-binaries/``). Nothing here reaches outside the run, so the record
can be rebuilt later from the run alone. 1:1 with the rules in this skill's
SKILL.md ("The records, field by field").

Two roots, the same two ``run_traced_build.py`` takes: ``--run`` is where
``materials/`` is read, and ``--staging-dir`` (default ``<run>/.staging``) is where
that script wrote ``captured/`` and ``instrumented-binaries/``. In a run this
transform runs before ``finalize.py`` moves those trees out of ``.staging/``, so
reading them from the run alone finds nothing. After finalize they sit in the
run itself, so both roots are read, staging first; the same file found in both
must agree, or this stops.

Why a captured file that is missing stops rather than reading as absent: a
captured file this transform cannot see is not dropped, it is attributed to the
build environment -- a right-looking value no later check catches. So the
outward-facing half lists the hash of every file it stored
(``trace-records.json``'s ``captured``), and each listed hash has to be found
here. A directory that is not there is not read as an empty store.

Origin is decided by content, not by path: an involved file whose hash is in
``materials/upstream/`` is upstream material, one whose hash is in ``captured/``
is a recovered build-generated file, and anything else came from the build
environment and is attributed to its dpkg package. Hashes beat paths here because
the build ran on a *copy* of the material tree, so the recorded path is a
work-area path that no longer exists, while the bytes are the ones the run holds.
Only the upstream partition counts as material for this decision -- see
``upstream_index`` for why the source re-run must not change the answer.

The *origin* is decided by content; the *path* written alongside it is a separate
question, and a captured file has two spellings to choose between. The one this
transform writes is where the build had the file, never the content-addressed
store address that ends in ``file`` -- see ``captured_index`` for what breaks
downstream when the store address is written instead.

Why a record without SHA-256 stops: the origin match needs the canonical hash
on both sides, and a build-environment file's hash cannot be recomputed
here -- its bytes live in the container, outside the run, and reading them would
break the property that makes this half re-runnable. The build asks for SHA-256
with ``checksum=sha256``, so a record carrying only ESSTRA's
default SHA-1 means the build did not ask, and the fix is to rebuild rather than
to fill the gap by reaching outside.

An installed file with no instrumentation record is traced by content
(``content_matched``): when its bytes are a file of ``materials/upstream/`` as
it is -- a script or a header the recipe installs unchanged -- that file is
the one source it came from, so it gets a line of its own with that one
involved file and ``traced_by: content-match``. When its bytes are a captured
file instead -- one the build wrote, such as ``zlib.pc`` from ``zlib.pc.in``,
which the outward-facing half stores when it is a unit's file -- the line holds
that captured file: the file the recipient gets is then the one file examined.
This is the same exact-hash decision the origin above makes, applied to the
provided file itself; a file whose bytes match neither gets no line, and its
unit stays untraced. A name is never used to guess the match.

``dpkg -S`` is the one external command here. It is a query, not a change, and it
answers the same way for the same pinned container, so it does not cost this half
its determinism -- unlike a fetch or a build. Every path is asked in one call
rather than one call per file.

CLI: transform_trace.py --run RUN_DIR [--staging-dir <run>/.staging] \\
         --records trace-records.json --diff trace-diff.json \\
         [--trace-status traced|off|unable|no-build] --out OUT.json
Exit: 0 ok; 2 usage or input failure (fail closed).

Interpreter: standard library only (the container system python3), plus `dpkg` on
PATH for build-environment attribution.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath

# hash.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
from hash import hash_file_hex  # noqa: E402

SCHEMA_VERSION = "1"
# trace-records.json's build_outcome maps one-to-one onto trace_status; the two
# names differ only for "built", which reads as "traced" in the stage's output.
STATUS_BY_OUTCOME = {
    "built": "traced",
    "off": "off",
    "no-build": "no-build",
    "unable": "unable",
}


def fail(message, code=2):
    print(f"transform_trace: {message}", file=sys.stderr)
    sys.exit(code)


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"cannot read {path} ({e})")


def upstream_index(run_dir):
    """{sha256 hex: run-relative path} for every file under materials/upstream/.

    Only the upstream partition is indexed, and that is deliberate. The source
    re-run incorporates captured files into materials/build-generated/, so an
    index over all of materials/ would start matching them there and label them
    ``upstream`` -- which the origin enum reserves for the package author's own
    distributed source. Worse, this transform would then answer differently before
    and after that re-run, from the same instrumentation record, and the whole
    point of the deterministic half is that it does not. A captured
    file stays matchable through captured/, whose store keeps it regardless.
    """
    materials = run_dir / "materials" / "upstream"
    index = {}
    if not materials.is_dir():
        return index
    for dirpath, dirnames, filenames in os.walk(materials):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            index.setdefault(hash_file_hex(path),
                             path.relative_to(run_dir).as_posix())
    return index


def captured_index(roots):
    """{sha256 hex: [build-time paths]} for captured/ under each root, read from
    each store index.

    The value is where the build had the file, *not* where the store keeps it. The
    store is content-addressed, so its address (``captured/<sha256>/file``) ends in
    ``file`` and carries no name at all, and stage 9 writes this path as the
    embedding input's ``FileName``, which ``esstra update`` matches on the trailing
    name as well as on the checksum: the store spelling loses that file's
    conclusion, silently, while every hash-based check still passes (SKILL.md).
    The index is the canonical spelling because run_traced_build.py wrote it
    from the work area as the build left it; invariant I10 holds the two sides
    together. Whether the stored bytes still hash to the directory name is
    invariant I2's business, not this transform's.

    ``roots`` is the staging root then the run (module docstring). An entry
    found under both is the same store before and after finalize, so its index
    has to say the same paths; when it does not, which one the build wrote is
    undecidable here and this stops.
    """
    index = {}
    for root in roots:
        captured = root / "captured"
        if not captured.is_dir():
            continue
        for stored in sorted(captured.glob("*/file")):
            digest = stored.parent.name
            metadata = stored.parent / "metadata.json"
            if not metadata.is_file():
                fail(f"the captured store {digest} has no metadata.json, so where "
                     "the build had that file is unknown; this transform does not "
                     "guess it")
            recorded = load_json(metadata).get("original_path")
            # One string while a single path is recorded, a list once the same
            # bytes sat at several.
            paths = ([recorded] if isinstance(recorded, str)
                     else [p for p in (recorded or []) if isinstance(p, str)])
            if not paths:
                fail(f"the captured index for {digest} records no original_path")
            if digest in index and sorted(index[digest]) != sorted(paths):
                fail(f"the captured store {digest} is under more than one root with "
                     f"different build-time paths ({index[digest]!r} and {paths!r} "
                     f"under {root})")
            index.setdefault(digest, paths)
    return index


def listed_captured(records_doc, captured, roots):
    """Stop unless every hash the outward-facing half stored is in ``captured``.

    The list is written whenever recovery ran, so for a ``built`` record a
    missing list is a record made before it was written -- re-run observe
    rather than read such a record as having stored nothing. Another outcome
    writes it only when it stored a unit file the build wrote itself, so there
    it is checked when present.
    """
    listed = records_doc.get("captured")
    if records_doc.get("build_outcome") != "built" and listed is None:
        return
    if not isinstance(listed, list):
        fail("the record does not list the captured files the build stored "
             "(`captured`), so a missing one would read as a build-environment "
             "file: run `run_traced_build.py observe` again")
    missing = sorted(d for d in listed if d not in captured)
    if missing:
        fail(f"{len(missing)} captured file(s) the record lists are not under "
             f"captured/ in {' or '.join(str(r) for r in roots)}: {missing!r}. "
             "Without them each would be attributed to the build environment; "
             "pass --staging-dir where observe wrote them")


def preserved_file(roots, relative):
    """The preserved binary named by ``relative``, under the staging root or the
    run; the same name under both has to hold the same bytes."""
    found = [root / relative for root in roots if (root / relative).is_file()]
    if not found:
        fail("the record names a preserved binary that is not there: "
             f"{relative} under {' or '.join(str(r) for r in roots)}")
    hashes = {hash_file_hex(path) for path in found}
    if len(hashes) > 1:
        fail(f"the preserved binary {relative} differs between "
             f"{' and '.join(str(p) for p in found)}")
    return found[0], hashes.pop()


def dpkg_owners(paths):
    """{absolute path: package} from one `dpkg -S` call over every path.

    A path dpkg does not own is simply absent from the result; the call's exit
    status is non-zero in that case and is deliberately ignored, because the other
    lines are still answers.
    """
    if not paths:
        return {}
    proc = subprocess.run(["dpkg", "-S", *sorted(paths)],
                          capture_output=True, text=True)
    owners = {}
    for line in proc.stdout.splitlines():
        package, sep, owned = line.partition(": ")
        if not sep:
            continue
        # "libc6-dev:amd64: /usr/include/alloca.h" -- drop the architecture, and
        # take the first package when several ship the same path.
        owners.setdefault(owned.strip(), package.split(":")[0])
    return owners


def captured_path(recorded_path, originals):
    """The build-time path this record read, chosen among the store's originals.

    One stored file can stand for the same bytes at several paths, and each of
    those is its own read in the instrumentation record, so the
    entry has to name the one this record is about. The recorded path is spelled
    through the build's file_prefix_map (``./zconf.h``) -- or,
    in a record made by an earlier version, is the work area's absolute path -- while the
    index is run-relative, so the two are matched on the trailing name, which both
    spellings keep. When that does not single one out, the transform stops
    instead of picking: this half decides nothing a person would otherwise have to
    decide, and a wrong pick here is exactly the kind of right-looking
    value no downstream hash check catches.
    """
    if len(originals) == 1:
        return originals[0]
    name = PurePosixPath(recorded_path).name
    matches = [p for p in originals if PurePosixPath(p).name == name]
    if len(matches) == 1:
        return matches[0]
    fail(f"the captured store holds {len(originals)} build-time paths for the file "
         f"read as {recorded_path!r} and the trailing name matches {len(matches)} "
         f"of them, so which one this record read is undecidable here: {originals!r}")


def involved_file(item, materials, captured, owners):
    """One involved_files[] entry, with its origin decided by content."""
    digest = item.get("sha256")
    if not digest:
        fail(f"the record for {item['path']} carries no SHA-256: rebuild with the "
             "plugin argument checksum=sha256; this transform "
             "does not reach outside the run to compute it")
    if digest in materials:
        return {"path": materials[digest],
                "content_hash": f"sha256:{digest}",
                "origin": "upstream"}
    if digest in captured:
        return {"path": captured_path(item["path"], captured[digest]),
                "content_hash": f"sha256:{digest}",
                "origin": "captured"}
    entry = {"path": item["path"],
             "content_hash": f"sha256:{digest}",
             "origin": "build-environment"}
    package = owners.get(item["path"])
    if package:
        # Naming the package is what records that those bytes are that package's
        # own clearance responsibility, and no later stage can reconstruct it
        # (SKILL.md), so it is written whenever dpkg answers.
        entry["package"] = package
    return entry


def content_matched(records_doc, records, materials, captured):
    """binaries[] lines for installed files traced by content, sorted by path.

    The one involved file is the upstream file with the same bytes, or else the
    captured file with them (spelled where the build had it, ``captured_path``).
    An installed file whose basename is a recorded build output is that
    output's installed copy, and the instrumentation record is what traces
    it, so it gets no second line. A record made before the installed files
    were hashed (no ``installed_hashes``) yields nothing: the run reads as it
    did then.
    """
    recorded = {PurePosixPath(record["binary"]).name for record in records}
    lines = []
    for item in records_doc.get("installed_hashes") or []:
        path, digest = item.get("path"), item.get("sha256")
        if not path or not digest:
            fail(f"an installed_hashes entry lacks its path or sha256: {item!r}")
        if PurePosixPath(path).name in recorded:
            continue
        if digest in materials:
            involved = {"path": materials[digest],
                        "content_hash": f"sha256:{digest}",
                        "origin": "upstream"}
        elif digest in captured:
            involved = {"path": captured_path(path, captured[digest]),
                        "content_hash": f"sha256:{digest}",
                        "origin": "captured"}
        else:
            continue
        lines.append({
            "path": path,
            "traced": True,
            "traced_by": "content-match",
            "involved_files": [involved],
            "unsecured_involved_files": [],
        })
    return sorted(lines, key=lambda line: line["path"])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="transform_trace.py",
                                 description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True,
                    help="the run directory: where materials/ is read from")
    ap.add_argument("--staging-dir",
                    help="where run_traced_build.py wrote captured/ and "
                         "instrumented-binaries/ (default: <run>/.staging); the "
                         "run itself is read too, for a run already finalized")
    ap.add_argument("--records", required=True,
                    help="the instrumentation record (trace-records.json)")
    ap.add_argument("--diff", required=True,
                    help="the before/after diff (trace-diff.json)")
    ap.add_argument("--trace-status", choices=sorted(set(STATUS_BY_OUTCOME.values())),
                    help="override the status when a person judges the build did "
                         "not produce what this subject provides")
    ap.add_argument("--out", required=True, help="output trace-result.json")
    args = ap.parse_args(argv)

    run_dir = Path(args.run)
    if not run_dir.is_dir():
        fail(f"not a run directory: {run_dir}")
    staging = Path(args.staging_dir) if args.staging_dir else run_dir / ".staging"
    # Staging first: that is where the trees are while the stage runs. The run
    # is the place after finalize. Passing the run as --staging-dir reads it once.
    roots = [staging] if staging.resolve() == run_dir.resolve() else [staging, run_dir]
    records_doc = load_json(args.records)
    load_json(args.diff)  # read to fail closed on a missing or broken diff
    outcome = records_doc.get("build_outcome")
    if outcome not in STATUS_BY_OUTCOME:
        fail(f"unknown build_outcome in {args.records}: {outcome!r}")
    trace_status = args.trace_status or STATUS_BY_OUTCOME[outcome]

    records = records_doc.get("records") or []
    materials = upstream_index(run_dir)
    captured = captured_index(roots)
    listed_captured(records_doc, captured, roots)
    # One dpkg call for every recorded path that is neither material nor captured.
    unknown = {item["path"] for record in records
               for item in record.get("source_files") or []
               if item.get("sha256")
               and item["sha256"] not in materials
               and item["sha256"] not in captured}
    owners = dpkg_owners(unknown) if unknown else {}

    binaries = []
    for record in records:
        entry = {
            "path": record["binary"],
            "traced": True,
            "involved_files": [
                involved_file(item, materials, captured, owners)
                for item in record.get("source_files") or []
            ],
            # An empty array means recovery ran and secured everything, which is a
            # different statement from the field being absent (SKILL.md), so it is
            # always written once the outward-facing half has run.
            "unsecured_involved_files": list(record.get("unsecured") or []),
        }
        if record.get("preserved_as") and record.get("unit"):
            _, digest = preserved_file(roots, record["preserved_as"])
            entry["preserved_binary"] = {
                "path": record["preserved_as"],
                "content_hash": f"sha256:{digest}",
                "unit": record["unit"],
            }
        binaries.append(entry)
    matched = content_matched(records_doc, records, materials, captured)
    binaries.extend(matched)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "schema_version": SCHEMA_VERSION,
        "trace_status": trace_status,
        "binaries": binaries,
    }
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")

    origins = {}
    for binary in binaries:
        for item in binary["involved_files"]:
            origins[item["origin"]] = origins.get(item["origin"], 0) + 1
    print(json.dumps({
        "out": str(out),
        "trace_status": trace_status,
        "binaries": len(binaries),
        "traced_by_content": len(matched),
        "involved_by_origin": origins,
        "unsecured": sum(len(b["unsecured_involved_files"]) for b in binaries),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
