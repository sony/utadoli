#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the referential integrity of a run's artifacts (cross/intra-reference).

The pipeline validates each artifact's well-formedness (validate.py against the
schemas), but nothing checks that the *references* between and within artifacts
resolve. A reference is a claim that "the thing I point at exists and agrees";
when one is broken the run is internally inconsistent even though every file is
schema-valid. A run can reach report with a resolution_view entry (such as a
captured, `./configure`-generated `zconf.h`) that its own `files[]` does not
carry -- report is the first consumer that joins the two, so the gap surfaces
only there. This check adds the missing layer: a
registry of invariants, run at the acceptance step (SKILL.md 4) for the stages
that establish references (interpretation, aggregation, conclusion), as a
precondition of report, and once more when the run closes at the final gate --
where the report is kept as ``checks/run-consistency.json`` and the verdict
record points at it by path + content hash, so a later reader can tell a
checked run from an unchecked one without re-deriving anything. It is
fail-closed like validate.py: a violation stops the stage, and at the final gate
it stops the signature.

Same pass/fail family as check_atom_actions.py / validate.py.

Invariants (REGISTRY below is the complete list; the ones not described here
are described at their own functions):
  I1  every concluded resolution_view entry has a files[] cell with the same
      content_hash (intra-conclusion). ("every unit's constituent files have a
      cell" is realized by this, since resolution_view IS the per-unit file set.)
  I2  every captured build file is incorporated into materials, by content hash
      and by path: a materials/* entry in the manifest file index carries the
      content_hash of every involved_file with origin=captured, and every
      original_path in a captured entry's index exists under
      materials/build-generated/. The path half is what keeps one of several
      paths for the same stored file from going missing
      -- stage 2's completeness check, promoted to a standing invariant
      (cross-stage: trace -> source/materials).
  I3  every result file's based_on points at a file that exists under the run
      dir and hashes to the recorded content_hash.
  I4  every conclusion evidence entry under materials/ exists under the run dir
      and hashes to the recorded content_hash.
  I5  every ledger entry that records its freshness `inputs` folds back to its
      `inputs_hash`: combine({name: value}) == inputs_hash. This
      makes the freshness key a verifiable record, not an opaque scalar that
      could not be reproduced. An entry without `inputs` is a violation:
      finalize_and_record always records them.
  I6  the retained transport archive stays out of the scan tree: the archive
      recorded in source-result's downloads[].archive is not inside materials/
      (by content_hash against the manifest materials index, and by a
      hash-confirmed name match on disk), and no .git/.svn/.hg directory sits
      under materials/. scan walks all of materials/ with no excludes,
      so a transport artifact left there inflates the file census. A run
      with no recorded archive skips that half.
  I7  every ledger entry that carries exceptions counts exactly those:
      exception_count == len(gate.carried_exceptions). The count is the stage's
      own declaration and finalize_and_record copies it verbatim, so without this
      nothing derives it from the list that states the same thing -- a run can
      declare 0 at report while carrying an exception that goes on to block the
      final gate. Entries with no carried list (write-backs,
      which derive the unresolved set from the ledger) are out of scope and
      counted in the note. So is an
      entry I7 already stopped the run for, once a re-run of its stage has
      appended a later entry (the append-only ledger keeps the old one).
  I8  every gate.resolutions[].ref_id names an exception some entry at or before
      that one carried. A manual-approval gate disposes of what the upstream
      auto-advance stages carried to it as well as what its own stage raised, so
      ref_id is not tied one-to-one to the same entry's list (gates.md).
      Without such a tie a mistyped ref_id would go unseen, so this
      check makes it visible. Disposing later than the raise is the only possible
      order -- the ledger is append-only.
  I12 aggregation carries one exception per match, spelled with the canonical id
      ``<stage>:<location>:<kind>``. I7 compares the declared count against the
      carried list, but the stage states both, so folding the output to 9 entries
      and declaring 9 satisfies it while breaking the per-match rule its own Gate
      section sets. This compares the carried list against `declared_vs_detected`
      expanded per `sources[]` cell -- an artifact the stage cannot restate -- so
      the granularity and the id spelling are both checked. Without it, a stage
      that expands the entries and spells the ids by hand has nothing verifying
      either.
  I13 an accepted disposition names what was looked at: a unit whose
      human_decision.action is `accepted` carries grounds (a reference into the
      run, with a content hash) or references (a URL outside it). Accepting
      leaves the exception in place and provides the unit anyway, so what the person
      had in front of them is the one thing a later reader needs, and the
      free-text note is not a substitute -- prose cannot be resolved and carries
      no hash. `resolved` and `rejected` are out of scope: one removed
      the cause, the other provides nothing. Units with no human_decision are out of
      scope and counted in the note.
  I14 every ground the final gate's checks name resolves, by path and by bytes.
      A verification check carries `grounds` -- the provided artifact, the
      requirement it is held against, the upstream source it was compared with,
      the comparison itself -- and those are what the signature rests on. The
      gate has the signer open both sides of a check by hand, and that sampling
      is the gate's purpose, but nothing compared the whole set deterministically: the
      zlib run names 18 grounds across 7 checks. A ground may name a directory
      (`materials`, recorded as a tree hash), so the comparison goes through
      `hash_path`, which the manifest's index uses too -- the two can never
      disagree about what the hash of a tree is. Runs that never reached the final
      gate carry no verification result, are out of scope, and say so in the
      note.
  I16 a record inside the run names run-internal things run-relatively, by their
      post-finalize names. Two unopenable spellings otherwise creep
      in: the staged address of an artifact that has since been finalized, and
      the address as the caller typed it (absolute, or relative to wherever the
      caller stood). A hash check does not catch either: the content hashes
      match, so the bytes are right and only the address cannot be opened. Out
      of scope:
      `stages/trace-records.json` (the copy of what ESSTRA recorded, spelled by
      the build's own rules -- `./adler32.c` relative to the source tree, not to
      the run, since the build replaces the run's places before ESSTRA writes
      them) and absolute paths pointing outside the run (a build
      record naming `/usr/include/stdio.h` is stating where the compiler read
      it).
  I17 every file the index (`manifest.json` `files[]`) names is there and hashes
      to what the index says. The index is the run's own statement of what it
      holds, and without this nothing reads it back: a file replaced after it
      was registered keeps a true-looking entry, so a record written twice goes
      on being named by the first version's hash. `manifest.json` is left out
      of the re-hash at signing time, because placing this check's own report
      rewrites it, so this is where the index is received instead.
  I18 every resolution_view entry's path is a path the per-file findings carry.
      The distribution units' file list (`resolution_view`) and `file_findings`
      are joined by path twice downstream -- to decide which cells are in a
      distribution unit, and to gather the
      copyright notices the recipient gets. I1 pairs the same two sides by
      content hash, so a path spelled differently on the two sides passes every
      check while both consumers find nothing: a captured file carried under
      the build's spelling is classified as outside every distribution unit,
      and its copyright
      notice falls out of the attribution the recipient gets. A captured file
      is spelled by its place in the materials partition; this stops the
      build's spelling coming back.
  I20 every file in a kept place is in the index, and the ledger's chain
      (`prev_entry_hash`) holds. The set's writers register what they place,
      so a file there without an entry was put there by something else, and a
      broken chain means an earlier ledger entry was rewritten. Run at the close.
  I21 every license a shipping file's cell concluded is part of its unit's
      conclusion (intra-conclusion). Stage 8 assessment reads only the units'
      conclusions, and stage 7 builds a unit's value from the detections before
      the person answers, so an answer that names a license the detections did
      not would otherwise reach no obligation. A file's `A OR B` is held when
      the unit holds either side (the unit elects; files keep the choice).
      The other way round too: the unit keeps no license the scanner read in
      its files when none of them is answered with it, which would otherwise
      reach obligations no file carries.

Each invariant runs only when the artifacts it needs are present, so the check
is usable at several acceptance points with the same code.

**``--stage`` names the stage that has just ended, and for two stages it adds
checks** (and for stage 9's plan, below). At trace's end and at report's end it also runs stage 10's stopping
checks over what that stage made (``transform_verification.stage_end_checks``,
the very functions stage 10 runs), as the entry ``S`` with the checks in stage
10's shape under ``checks``. A blocked one is a violation, so the stage stops
there instead of at stage 10, after the person has made every judgment.
Stage 10 still runs them as the last net. Report's precondition, run before report is delegated,
therefore says ``--stage assessment``: a ``report/`` left by an earlier attempt
is about to be replaced, and checking it would stop the very re-run that
replaces it. At trace's end the invariants do not run, only these checks: the
captured build files are not incorporated into materials until just before
interpretation, so I2 would read every trace as a broken reference.
``--spdx-id-report`` and ``--self-describing-report`` pass the
two reports the report-end checks consume, as at stage 10; without the SPDX
report, or without a self-describing report for a unit whose binary is under
``supplied/``, the call is refused (exit 2), as stage 10 refuses it: a check the
tool decides never waits on a person.

``--stage report-plan`` is not a stage's end: it is stage 9's plan, once
finalized and before the person reads it, where the words of each notice the
recipient is given are first decided. It runs only stage 10's check that each
notice the plan offers is in the lines it was copied from
(``notices/as-in-source``), so a fault in the copying stops the run before
anyone reads the plan; the invariants do not run there, as at trace's end.

Every invariant that declines to look at an item counts it and says so in its
note: "0 violations" reads the same whether nothing was wrong or nothing was
looked at, and only the two numbers together settle which.

CLI: check_run_consistency.py --run-dir RUN_DIR [--stage STAGE] [--out REPORT.json]
       [--spdx-id-report REPORT.json] [--self-describing-report REPORT.json ...]
Exit: 0 consistent; 1 inconsistency (violations listed); 2 usage/load error.

Interpreter: the container's helper venv (`containers/run.sh`'s default): the
confirmed wording is YAML, read through ``wording.py`` with PyYAML.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling scripts (combine_inputs_hash)

from hash import hash_path  # noqa: E402  (file bytes or directory tree, one door)
import exception_id  # noqa: E402  (the one place an exception id is spelled)
from run_paths import foreign_spellings  # noqa: E402  (shared with stage 10)
import units_hold  # noqa: E402  (a unit holds its files' licenses: one rule, shared with stage 7's gate)

# The result files that may carry a top-level based_on (I3). Absent files are
# skipped, so listing one that a given run has not produced is harmless.
RESULT_FILES = [
    "conclusion-result.json",
    "assessment-result.json",
    "stages/aggregation-result.json",
    "stages/interpretation-result.json",
    "stages/conclusion-machine.json",
    "stages/report-plan.json",
]

# Where a run keeps its record of itself (I16). Not listed, deliberately:
# `.staging/` (not finalized yet), `.history/` (superseded versions),
# `materials/` and `downloads/` (upstream bytes, which the run stores rather
# than writes). Globs, not a file list, so a record added later is read without
# this table being remembered.
RECORD_GLOBS = ("*.json", "stages/*.json", "checks/*.json", "overrides/*.json")

# The one record whose paths are not run-relative by its own schema's
# definition: the copy of what ESSTRA wrote at build time. The build replaces
# the run's places before ESSTRA writes them, so the paths are relative to the
# source tree (`./adler32.c`). Rewriting them would change what ESSTRA recorded.
RECORD_SPELLING_EXEMPT = frozenset({"stages/trace-records.json"})

# The one staged address a record may name (I16): a stop on names points at the
# record check_names.py left under ``.staging/tmp/stopped-names/``. That record
# holds the names a model must not read, so it stays in the place the entry hook
# keeps every role out of and is never finalized; the stop names it by that
# address on purpose, and only in the manifest's ``stops``.
STOP_POINTER = re.compile(r"^/stops\[\d+\]/(found|report)/path$")
STOPPED_NAMES_PREFIX = ".staging/tmp/stopped-names/"


def fail_usage(message):
    print(f"check_run_consistency: {message}", file=sys.stderr)
    sys.exit(2)


# What this check actually opened, as {run-relative path: "sha256:..."}. The
# report carries it so build_verdict_record.py can re-hash the
# same files and refuse a signature when the run that was checked is not the run
# being signed -- the order of the closing steps is then held by content rather
# than by the instructions alone (otherwise a run whose human decisions are
# written after the check has read it can be signed, and nothing notices).
# Module state, not a parameter, because every read site would otherwise have to
# thread it through; `--run-dir` is one per process.
READ_FILES = {}
_RUN_ROOT = None


def set_run_root(run_dir):
    """Fix the directory the recorded paths are relative to (one per process)."""
    global _RUN_ROOT
    _RUN_ROOT = Path(run_dir).resolve()


def record_read(path, digest=None):
    """Note that this check read `path`, with its content hash.

    Reads from outside the run directory are not recorded: they are not part of
    the run's state, so re-hashing them at signing time would say nothing about
    whether the checked run and the signed run are the same. `digest` is the
    already-computed hex when the caller has it, so nothing is hashed twice.
    """
    if _RUN_ROOT is None:
        return
    try:
        rel = Path(path).resolve().relative_to(_RUN_ROOT).as_posix()
    except ValueError:
        return  # outside the run
    if rel in READ_FILES:
        return
    if digest is None:
        digest = sha256_hex(path, record=False)
    READ_FILES[rel] = "sha256:" + digest


def sha256_hex(path, record=True):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    if record:
        record_read(path, digest)
    return digest


def load_json(path):
    """Return the parsed JSON, or None if the file is absent. Fail closed on a
    present-but-unreadable file (a broken input is not a silent skip)."""
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail_usage(f"{path} is present but not readable JSON: {exc}")
    record_read(path, hashlib.sha256(raw).hexdigest())
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        fail_usage(f"{path} is present but not readable JSON: {exc}")


def hash_matches(run_dir, rel_path, content_hash):
    """(exists, matches): does run_dir/rel_path exist and hash to content_hash?"""
    if not content_hash.startswith("sha256:"):
        return None, None  # non-sha256: not this check's business
    target = run_dir / rel_path
    if not target.is_file():
        return False, False
    return True, sha256_hex(target) == content_hash.split(":", 1)[1]


# --- invariants: each returns a list of human-readable violation strings ---

def inv_i1_resolution_view_cells(run_dir, art):
    """Every concluded resolution_view entry has a files[] cell with its hash.

    Entries that concluded nothing (`NOASSERTION`, `NONE`, or an empty value) are
    skipped: there is no conclusion to back. They are counted in the note, so a
    clean result cannot be read as "every entry was checked".

    Returns `(violations, note)`.
    """
    conclusion = art.get("conclusion")
    if conclusion is None:
        return [], None
    cell_hashes = {f.get("content_hash") for f in conclusion.get("files", [])}
    violations = []
    compared = unconcluded = 0
    for e in conclusion.get("resolution_view", []):
        concluded = e.get("concluded")
        if not concluded or concluded in ("NOASSERTION", "NONE"):
            unconcluded += 1
            continue
        compared += 1
        if e.get("content_hash") not in cell_hashes:
            violations.append(
                f"I1 resolution_view entry has no files[] cell with the same "
                f"content_hash: unit={e.get('unit')!r} path={e.get('path')!r} "
                f"content_hash={e.get('content_hash')!r} concluded={concluded!r}"
            )
    note = (
        f"I1 note: compared {compared} resolution_view entry/entries against the "
        f"conclusion's cells; skipped {unconcluded} that concluded nothing "
        f"(NOASSERTION, NONE, or empty)"
    )
    return violations, note


def inv_i2_captured_in_materials(run_dir, art):
    """Captured build files reach materials -- checked by content hash and by path.

    Hash alone lets a path go missing. The store is content-addressed, so one
    stored file stands for a build file that sat at several paths, and its index
    records every one of them; a hash-only match then passes
    when one of those paths was incorporated and the rest were not. A path absent
    from materials/ is a path scan never walks, so no per-file cell is raised for
    it -- the same class of gap the module docstring opens with (a resolution_view
    entry with no per-file cell), and this invariant is what stops it.

    The path half expects every ``original_path`` under
    ``materials/build-generated/``, keeping its place relative to the build work
    area. Dropping the first element is how the work-area root is
    stripped: transform_source.py refuses a path that does not start with that
    root, so both sides take the root to be one element.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    materials_files = [
        f for f in manifest.get("files", [])
        if str(f.get("path", "")).startswith("materials/")
    ]
    materials_hashes = {f.get("content_hash") for f in materials_files}
    materials_paths = {str(f.get("path", "")) for f in materials_files}
    violations = []
    captured = unreadable = 0
    for b in (art.get("trace") or {}).get("binaries", []):
        unit = (b.get("preserved_binary") or {}).get("unit") or b.get("path")
        for f in b.get("involved_files", []):
            if f.get("origin") != "captured":
                continue
            captured += 1
            if f.get("content_hash") not in materials_hashes:
                violations.append(
                    f"I2 captured build file is not incorporated into materials "
                    f"(no materials/* file index entry carries its content_hash): "
                    f"unit={unit!r} path={f.get('path')!r} "
                    f"content_hash={f.get('content_hash')!r}"
                )
    indexes = 0
    for meta_path in sorted((run_dir / "captured").glob("*/metadata.json")):
        indexes += 1
        metadata = load_json(meta_path)
        if not isinstance(metadata, dict):
            unreadable += 1
            continue
        recorded = metadata.get("original_path")
        originals = ([recorded] if isinstance(recorded, str)
                     else [p for p in (recorded or []) if isinstance(p, str)])
        index = meta_path.relative_to(run_dir).as_posix()
        for original in originals:
            parts = Path(original).parts
            if len(parts) < 2:
                violations.append(
                    f"I2 a captured index records an original_path with nothing "
                    f"below the build work area root: index={index!r} "
                    f"original_path={original!r}"
                )
                continue
            expected = "materials/build-generated/" + Path(*parts[1:]).as_posix()
            if expected not in materials_paths:
                violations.append(
                    f"I2 a path this captured file sat at is not incorporated "
                    f"into materials (no file index entry at the incorporated "
                    f"path): index={index!r} original_path={original!r} "
                    f"expected={expected!r}"
                )
    note = (
        f"I2 note: compared {captured} captured involved file(s) by content hash "
        f"and read {indexes} captured index/indexes by path; skipped "
        f"{unreadable} index/indexes that are not readable as an object"
    )
    return violations, note


def inv_i10_captured_path_is_the_build_time_one(run_dir, art):
    """A captured involved file is named by where the build had it.

    The captured store is content-addressed, so its address
    (``captured/<sha256>/file``) ends in ``file`` and carries no name. Writing
    that address into ``involved_files[].path`` costs nothing until stage 9 uses
    the string as the embedding input's ``FileName``: ``esstra update`` matches on
    the content checksum *and* the trailing name, so the file's conclusion misses
    the binary -- with nothing on screen to say so. Left unchecked, the error
    surfaces only at the final gate, several stages after the value was written.

    Nothing else stops it. I1, I2 and I4 all key on content hashes, and the store
    address is a real path holding the right bytes, so a value that is the right
    *kind* of thing but means something else passes every existence-and-hash
    check. This invariant is the one that reads the spelling.

    The store index (``captured/<sha256>/metadata.json``) is the reference: the
    build wrote it from the work area as it stood. Paths are compared on the
    trailing name only, because the work-area root is a run's own choice
    (``.build/`` in one run, ``build/`` in another) and a
    disagreement there is not this invariant's business.

    Returns `(violations, note)`.
    """
    trace = art.get("trace")
    if not isinstance(trace, dict):
        return [], "I10 note: no stages/trace-result.json in this run, so no captured path was compared"
    violations = []
    compared = unindexed = 0
    for b in trace.get("binaries", []):
        unit = (b.get("preserved_binary") or {}).get("unit") or b.get("path")
        for f in b.get("involved_files", []):
            if f.get("origin") != "captured":
                continue
            path = str(f.get("path", ""))
            if PurePosixPath(path).parts[:1] == ("captured",):
                violations.append(
                    f"I10 a captured involved file is named by the store address "
                    f"rather than by where the build had it: unit={unit!r} "
                    f"path={path!r} (stage 9 writes this as the embedding input's "
                    f"FileName, and the store address ends in 'file')"
                )
                continue
            digest = str(f.get("content_hash", "")).split(":", 1)[-1]
            metadata = run_dir / "captured" / digest / "metadata.json"
            if not metadata.is_file():
                unindexed += 1
                continue
            recorded = (load_json(metadata) or {}).get("original_path")
            originals = ([recorded] if isinstance(recorded, str)
                         else [p for p in (recorded or []) if isinstance(p, str)])
            names = {PurePosixPath(p).name for p in originals}
            compared += 1
            if PurePosixPath(path).name not in names:
                violations.append(
                    f"I10 a captured involved file's name disagrees with its store "
                    f"index: unit={unit!r} path={path!r} "
                    f"original_path={recorded!r} (the index is what the build "
                    f"recorded; a name invented here is not matched downstream)"
                )
    note = None
    if unindexed:
        note = (
            f"I10 note: compared {compared} captured involved file(s) against their "
            f"store index; {unindexed} had no captured/<sha256>/metadata.json to "
            f"compare against and were skipped (the store index is what names the "
            f"build-time path; without it there is nothing to hold the value to)"
        )
    return violations, note


def inv_i3_based_on_resolves(run_dir, art):
    """Each `based_on` pointer resolves to a file that hashes as recorded.

    Only two stage outputs carry `based_on` at all -- conclusion and assessment,
    where one artifact is derived from a single named predecessor and the pointer
    is the derivation. The other stages take several inputs and record them as
    the freshness key's components in the ledger (`inputs`), which
    invariant I5 folds and checks; there is no single "based on" to name, so
    those outputs are silent here **by design, not by omission**. That makes I3's
    reach narrow on purpose: on a zlib run it compares two pointers. Reading a
    clean I3 as "every derivation in this run was verified" would be wrong -- the
    rest of the chain is I5's to check.

    Result documents that carry no usable `based_on` are counted in the note, so
    the narrowness is stated rather than left to be inferred.

    Returns `(violations, note)`.
    """
    violations = []
    compared = no_pointer = not_sha256 = 0
    for rel, doc in art.get("result_docs", {}).items():
        based_on = doc.get("based_on")
        if not isinstance(based_on, dict):
            no_pointer += 1
            continue
        bo_path = based_on.get("path")
        bo_hash = based_on.get("content_hash", "")
        if not bo_path or not bo_hash:
            no_pointer += 1
            continue
        exists, matches = hash_matches(run_dir, bo_path, bo_hash)
        if exists is None:
            not_sha256 += 1
            continue
        compared += 1
        if not exists:
            violations.append(
                f"I3 based_on target is missing: {rel} -> {bo_path!r} "
                f"({bo_hash})"
            )
        elif not matches:
            violations.append(
                f"I3 based_on target hashes differently: {rel} -> {bo_path!r} "
                f"(recorded {bo_hash})"
            )
    note = (
        f"I3 note: compared {compared} based_on pointer(s); skipped "
        f"{no_pointer} result document(s) that name no predecessor (by design: "
        f"the other stages record their inputs in the ledger, which I5 folds) "
        f"and {not_sha256} pointer(s) whose hash is not sha256"
    )
    return violations, note


def inv_i4_evidence_in_materials(run_dir, art):
    """Every conclusion evidence entry under materials/ resolves, by bytes.

    Evidence that points outside materials/, carries no hash, repeats a pair
    already compared, or is hashed with something other than sha256 is counted in
    the note rather than passed over in silence.

    Returns `(violations, note)`.
    """
    conclusion = art.get("conclusion")
    if conclusion is None:
        return [], None
    holders = list(conclusion.get("units", []))
    if isinstance(conclusion.get("package"), dict):
        holders.append(conclusion["package"])
    seen = set()
    violations = []
    compared = outside = repeated = not_sha256 = 0
    for holder in holders:
        for ev in holder.get("evidence", []):
            path = ev.get("path", "")
            content_hash = ev.get("content_hash", "")
            if not str(path).startswith("materials/") or not content_hash:
                outside += 1
                continue
            key = (path, content_hash)
            if key in seen:
                repeated += 1
                continue
            seen.add(key)
            exists, matches = hash_matches(run_dir, path, content_hash)
            if exists is None:
                not_sha256 += 1
                continue
            compared += 1
            if not exists:
                violations.append(
                    f"I4 evidence file is missing from materials: {path!r} "
                    f"({content_hash})"
                )
            elif not matches:
                violations.append(
                    f"I4 evidence file hashes differently: {path!r} "
                    f"(recorded {content_hash})"
                )
    note = (
        f"I4 note: compared {compared} distinct evidence file(s) under materials/; "
        f"skipped {outside} entry/entries that point outside materials/ or carry "
        f"no hash, {repeated} repeat(s) of a pair already compared, and "
        f"{not_sha256} whose hash is not sha256"
    )
    return violations, note


def inv_i5_inputs_hash_recompute(run_dir, art):
    """Every ledger entry's recorded `inputs` folds back to its `inputs_hash`.

    The freshness key is `sha256(json({name: value}))`, so recording the
    components lets us recompute and verify -- the key becomes a checkable
    record, not an opaque scalar that could not be reproduced. An entry
    without `inputs` is a violation: finalize_and_record always records them,
    and an entry I5 cannot fold would let a clean I5 that checked nothing read
    the same as one that checked everything. The fold is
    `combine_inputs_hash.py`'s `combine`, the same one the orchestrator uses,
    so the two never drift.

    Returns `(violations, None)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    from combine_inputs_hash import combine  # sibling; stdlib-only at import time
    violations = []
    for e in manifest.get("ledger", []):
        inputs = e.get("inputs")
        if not isinstance(inputs, dict) or not inputs:
            violations.append(
                f"I5 ledger entry seq={e.get('seq')} stage={e.get('stage')!r} "
                f"records no freshness `inputs`, so its inputs_hash cannot be "
                f"recomputed"
            )
            continue
        recorded = e.get("inputs_hash")
        try:
            values = {name: comp["value"] for name, comp in inputs.items()}
            recomputed = combine(values)
        except (KeyError, TypeError, AttributeError) as exc:
            violations.append(
                f"I5 ledger entry seq={e.get('seq')} stage={e.get('stage')!r} has "
                f"malformed inputs (each component needs a string value): {exc}"
            )
            continue
        if recomputed != recorded:
            violations.append(
                f"I5 ledger entry seq={e.get('seq')} stage={e.get('stage')!r}: recorded "
                f"inputs fold to {recomputed} but inputs_hash is {recorded!r} "
                f"(the freshness key does not match its components)"
            )
    return violations, None


def inv_i6_transport_out_of_scan_tree(run_dir, art):
    """The retained transport archive stays out of the scan tree, and no VCS
    metadata directory sits under materials/.

    source keeps the fetched archive under downloads/ (a run-root sibling), never
    under materials/ -- scan walks all of materials/ with no excludes,
    so anything left there inflates the file census. Two ways this can
    regress: (1) the archive recorded in source-result's downloads[].archive is
    found inside materials/ -- by content_hash against the manifest materials
    index (like I2) and by a hash-confirmed name match on disk; (2) a
    .git/.svn/.hg directory sits under materials/. A run with no recorded archive
    skips (1).
    """
    source = art.get("source")
    manifest = art.get("manifest")
    violations = []
    materials_root = run_dir / "materials"

    archives = []  # (path, content_hash) recorded as retained transport
    if source is not None:
        for d in source.get("downloads", []):
            archive = d.get("archive")
            if isinstance(archive, dict) and archive.get("path"):
                archives.append((archive["path"], archive.get("content_hash")))

    # (1a) the recorded archive hash must not appear in the materials index (I2-style).
    if archives and manifest is not None:
        materials_hashes = {
            f.get("content_hash")
            for f in manifest.get("files", [])
            if str(f.get("path", "")).startswith("materials/")
        }
        for a_path, a_hash in archives:
            if a_hash and a_hash in materials_hashes:
                violations.append(
                    f"I6 retained transport archive is inside the scan tree (a "
                    f"materials/* index entry carries its content_hash): "
                    f"archive={a_path!r} content_hash={a_hash!r}"
                )

    # (1b)/(2) one walk of materials/, pruning VCS dirs so a stray checkout does
    # not blow up the walk; an archive name match on disk is hash-confirmed.
    if materials_root.is_dir():
        want = {Path(p).name: h for p, h in archives}
        for dirpath, dirnames, filenames in os.walk(materials_root):
            for vcs in (".git", ".svn", ".hg"):
                if vcs in dirnames:
                    rel = (Path(dirpath) / vcs).relative_to(run_dir)
                    violations.append(
                        f"I6 VCS metadata directory is inside the scan tree: {rel}"
                    )
                    dirnames.remove(vcs)  # do not descend into it
            for fn in filenames:
                if fn not in want:
                    continue
                rel = (Path(dirpath) / fn).relative_to(run_dir)
                a_hash = want[fn]
                _, matches = hash_matches(run_dir, rel, a_hash) if a_hash else (None, None)
                if matches:
                    violations.append(
                        f"I6 retained transport archive is inside the scan tree "
                        f"(present on disk under materials/): {rel}"
                    )
    return violations


def inv_i7_exception_count_matches_carried(run_dir, art):
    """Every ledger entry that carries exceptions counts exactly those.

    `exception_count` is the stage's own declaration in its result-meta, and
    `finalize_and_record.py` copies it into the ledger verbatim -- nothing else
    derives it from the exceptions actually carried, so a miscount passes
    unnoticed: a stage can carry one exception -- even the one that goes on to
    block the final gate -- and declare a count of 0.

    The count and the carried list state the same thing twice, so they have to
    agree. Two kinds of entry make no such statement and are out of scope: a
    write-back carries no list of its own (the unresolved set is derived from
    the ledger, carried minus the resolved `ref.id`s -- gates.md). Those are
    counted in the note rather than flagged, so a clean verdict does not read as
    "everything compared".

    **An entry this check already stopped the run for, and that a re-run of the
    same stage has since replaced, is named in the note instead.** The ledger is
    append-only, so the entry that disagreed stays in it after a fixed version
    re-runs the stage; flagging it again would stop the run at every later check
    for good, and the re-run would repair nothing. Both conditions are needed:
    the run's `stops` hold a `stopped` entry for I7 naming that stage
    (`run_stop.py`), so the disagreement was put in front of a person rather
    than passed over; and a later ledger entry of the same stage exists, which
    I7 compares as usual. Nothing reads an earlier entry's count once a later
    one of its stage exists -- the unresolved set is derived from the carried
    ids, never from a count -- which is why the old entry may be left as it is.
    A disagreement nobody stopped for, or in the stage's latest entry, is still
    a violation. The ledger's write path refuses the disagreement before it is
    written (`manifest.check_exception_count`), so this is for entries written
    before that.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    ledger = manifest.get("ledger", [])
    stopped_for = {
        s.get("made_by") for s in manifest.get("stops") or []
        if s.get("event") == "stopped" and s.get("check") == "consistency/I7"
    }
    violations = []
    replaced = []
    compared = uncomparable = 0
    for i, e in enumerate(ledger):
        gate = e.get("gate") or {}
        carried = gate.get("carried_exceptions")
        if not isinstance(carried, list):
            if e.get("exception_count"):
                uncomparable += 1  # a non-zero count with nothing to compare it against
            continue
        compared += 1
        if e.get("exception_count") != len(carried):
            stage = e.get("stage")
            later = next((x for x in ledger[i + 1:] if x.get("stage") == stage), None)
            if stage in stopped_for and later is not None:
                replaced.append(
                    f"seq={e.get('seq')} stage={stage!r} (exception_count="
                    f"{e.get('exception_count')!r}, carries {len(carried)}; "
                    f"re-run as seq={later.get('seq')})"
                )
                continue
            violations.append(
                f"I7 ledger entry seq={e.get('seq')} stage={stage!r} declares "
                f"exception_count={e.get('exception_count')!r} but carries "
                f"{len(carried)} exception(s): the count and the carried list disagree"
            )
    notes = []
    if uncomparable:
        notes.append(
            f"I7 note: compared {compared} ledger entry/entries against their carried "
            f"list; {uncomparable} declared a non-zero exception_count with no carried "
            f"list and were not compared (write-backs derive the unresolved set from "
            f"the ledger)"
        )
    if replaced:
        notes.append(
            f"I7 note: {len(replaced)} entry/entries disagree with their carried list "
            f"but are not flagged: the run stopped for I7 at that stage and a re-run "
            f"of the stage replaced them (the ledger is append-only, so they stay): "
            + "; ".join(replaced)
        )
    return violations, (" ".join(notes) or None)


def inv_i8_resolutions_reference_carried(run_dir, art):
    """Every `resolutions[].ref_id` names an exception the ledger actually carried.

    A manual-approval gate disposes of what the upstream auto-advance stages
    carried to it as well as what its own stage raised, so `ref_id` is not
    tied one-to-one to the same entry's `carried_exceptions` (gates.md): a
    conclusion gate can dispose of exceptions carried from source,
    interpretation and aggregation, and a one-to-one tie would leave the ledger
    nowhere to record them.

    Without that tie nothing would make a mistyped id visible, so this check
    does: the id has to have been
    carried by some entry **at or before** this one. Later is impossible -- the
    ledger is append-only, and an exception cannot be disposed of before it is
    raised.

    Nothing here is said about disposition or count; I7 owns the count. A ledger
    with no dispositions at all says so in the note -- a clean verdict over
    nothing must not read like a clean verdict over many -- and a ledger that
    has some stays quiet, the same way I5 and I7 note only what they left
    unchecked.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    violations = []
    carried_so_far = set()
    compared = 0
    for e in manifest.get("ledger", []):
        gate = e.get("gate") or {}
        for c in gate.get("carried_exceptions") or []:
            ref_id = (c.get("ref") or {}).get("id")
            if isinstance(ref_id, str):
                carried_so_far.add(ref_id)
        for r in gate.get("resolutions") or []:
            compared += 1
            ref_id = r.get("ref_id")
            if ref_id not in carried_so_far:
                violations.append(
                    f"I8 ledger entry seq={e.get('seq')} stage={e.get('stage')!r} "
                    f"disposes of ref_id={ref_id!r}, which no entry up to and including "
                    f"this one carried: a disposition has to point at an exception the "
                    f"ledger raised"
                )
    note = None
    if not compared:
        note = (
            "I8 note: the ledger records no dispositions, so nothing was compared "
            "(a clean verdict here means the run has reached no manual-approval "
            "gate that disposed of an exception, not that every disposition resolves)"
        )
    return violations, note


def inv_i9_dispositions_were_displayed(run_dir, art):
    """Every disposition names an item the same gate put on screen.

    "A gate approved what that gate displayed, and nothing else" (gates.md,
    Showing the evidence) is a rule that needs a check. A ledger that holds the
    decision and the grounds references but not what the gate showed lets a
    value be treated as approved by association -- e.g. a later diagnosis that
    leans on "`resolution_view` holds this path, so that value was approved at
    the manual-approval gate", when stage 7's gate displays license expressions
    and nothing about the spelling of a path.

    `gate.displayed.items` is what makes the rule
    checkable, so this pairs the two: a `ref_id` disposed of at an entry has to
    appear in that same entry's displayed list. Only the same entry counts --
    displaying an item at one gate says nothing about a disposition recorded at
    another.

    A manual-approval gate with no `displayed` block is a violation: the
    ledger's write path requires it, so an entry without one did not come
    through that path, and what it showed is unknown.

    **What is in scope is the gate's kind, not whether it disposed of anything.**
    Reading only entries that carry dispositions would
    leave a gate that shows a person a screen without disposing of anything --
    stage 1 scope puts up its judgement and approval screens and records no
    disposition -- outside the invariant's sight. Whether a person was shown
    something is not decided by whether a disposition came out of it. Such gates
    are named in the note instead of silently not looked at: seeing them is
    what this buys, and the ledger's write path is what stops them (the schema
    requires `displayed` on a manual-approval gate).

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    violations = []
    gates = compared = 0
    for e in manifest.get("ledger", []):
        gate = e.get("gate") or {}
        if gate.get("kind") != "manual-approval":
            continue
        gates += 1
        displayed = gate.get("displayed")
        if not isinstance(displayed, dict):
            violations.append(
                f"I9 ledger entry seq={e.get('seq')} stage={e.get('stage')!r} is a "
                f"manual-approval gate that records no displayed list, so what it "
                f"showed is unknown"
            )
            continue
        shown = displayed.get("items") or []
        for r in gate.get("resolutions") or []:
            compared += 1
            ref_id = r.get("ref_id")
            if ref_id not in shown:
                violations.append(
                    f"I9 ledger entry seq={e.get('seq')} stage={e.get('stage')!r} "
                    f"disposes of ref_id={ref_id!r}, which this gate's displayed list "
                    f"does not name: a gate approves what it displayed, and nothing else"
                )
    note = None
    if not gates:
        note = "I9 note: this run's ledger records no manual-approval gate"
    else:
        note = (
            f"I9 note: read all {gates} manual-approval gate(s) and compared "
            f"{compared} disposition(s)"
        )
    return violations, note


def inv_i11_ledger_times_move_forward(run_dir, art):
    """The times recorded in the ledger move forward, entry by entry.

    Stage timing is what lets a run say how long each stage took and
    how much of the elapsed time went between stages instead of inside one. Half
    of it is declared -- `started_at` comes from the caller, who was there when
    the stage began -- so a mistyped or stale value would silently distort every
    figure derived from it, while looking perfectly well-formed. That is the
    shape I10 exists for: a field whose type is right and whose meaning is wrong.

    Three things are checked, within an entry and across entries: a time parses
    as an ISO 8601 date-time; `started_at` is not after `ended_at`; and
    `ended_at` does not go backwards from the last entry that had one. Equal
    times pass -- one approval can finalise two entries, which then share a
    gate timestamp to the second.

    An entry with no `ended_at` is a violation: the tool that appends an entry
    always takes it, so an entry without one did not come through it.
    `started_at` is the orchestrator's statement and may be absent.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None

    def parse(value):
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None

    def show(moment):
        return moment.isoformat().replace("+00:00", "Z")

    violations = []
    prev_end = prev_seq = None
    for e in manifest.get("ledger", []):
        seq = e.get("seq")
        started, ended = e.get("started_at"), e.get("ended_at")
        if ended is None:
            violations.append(
                f"I11 ledger entry seq={seq} records no ended_at: the tool that "
                f"appends an entry always takes it, so this entry did not come "
                f"through it"
            )
            continue
        end_at = parse(ended)
        if end_at is None:
            violations.append(
                f"I11 ledger entry seq={seq} has an ended_at that is not an "
                f"ISO 8601 date-time: {ended!r}"
            )
            continue
        if started is not None:
            start_at = parse(started)
            if start_at is None:
                violations.append(
                    f"I11 ledger entry seq={seq} has a started_at that is not an "
                    f"ISO 8601 date-time: {started!r}"
                )
            elif start_at > end_at:
                violations.append(
                    f"I11 ledger entry seq={seq} started_at {started} is after its "
                    f"ended_at {ended}: a stage cannot finish before it begins"
                )
        if prev_end is not None and end_at < prev_end:
            violations.append(
                f"I11 ledger entry seq={seq} ended_at {ended} is earlier than "
                f"seq={prev_seq}'s {show(prev_end)}: the ledger is append-only, "
                f"so the times it records move forward"
            )
        else:
            prev_end, prev_seq = end_at, seq
    return violations, None


def aggregation_expected_exceptions(aggregation):
    """The per-match exceptions `declared_vs_detected` implies: {id: (expr, path)}.

    aggregation folds its output one entry per (scope, direction, expression) and
    hangs every matching file off it as a `sources[]` cell, because that is what
    reads well. The **count** is per match, though -- one per detected-not-declared
    assertion, not one per folded expression (this stage's Gate section): a
    pre-`match_type` scan folds assertions together differently, so counting folded
    entries would make the number an artifact of the scan's folding rather than a
    property of the package.

    Both are wanted, so the expansion is derived here rather than written twice.
    Deriving it is what spares expanding the entries and building the ids by
    hand, and comparing the derivation against what the gate carried (I12) is
    what makes it checkable -- without that, declaring the folded count would
    satisfy I7 just as well as the correct per-match one.
    """
    expected = {}
    for entry in aggregation.get("declared_vs_detected", []) or []:
        expression = entry.get("expression") or ""
        direction = entry.get("direction") or ""
        for source in entry.get("sources", []) or []:
            path = source.get("path") or ""
            location = exception_id.aggregation_location(
                entry.get("scope_kind"), entry.get("scope_target"), expression, path)
            expected[exception_id.aggregation(location, direction)] = (expression, path)
    return expected


def inv_i12_aggregation_exceptions_are_per_match(run_dir, art):
    """aggregation carries one exception per match, with the canonical id.

    I7 already checks that a declared `exception_count` equals the length of the
    carried list, but both sides are the stage's own statement: fold the output to 9
    entries, carry 9, declare 9, and I7 is satisfied while the per-match rule is
    broken. This invariant compares the carried list against the **artifact** --
    `declared_vs_detected` expanded per source -- so the granularity and the id
    spelling are checked against something the stage did not get to choose.

    An aggregation entry that carries no list is a violation: aggregation's
    gate is auto-advance and states what it carried forward. An aggregation that
    produced no discrepancy at all is checked like any other: nothing expected,
    nothing carried.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    aggregation = (art.get("result_docs") or {}).get("stages/aggregation-result.json")
    if manifest is None or aggregation is None:
        return [], None

    expected = aggregation_expected_exceptions(aggregation)
    violations = []
    for entry in manifest.get("ledger", []):
        if entry.get("stage") != "aggregation":
            continue
        gate = entry.get("gate") or {}
        carried = gate.get("carried_exceptions")
        seq = entry.get("seq")
        if not isinstance(carried, list):
            violations.append(
                f"I12 ledger entry seq={seq} stage='aggregation' carries no "
                f"carried_exceptions list, so the per-match rule cannot be checked"
            )
            continue
        # Only the declared_vs_detected exceptions are derivable here; a degraded
        # unit or an adapter gap is carried by this stage too (its Gate section)
        # and is not in declared_vs_detected, so compare on the derivable subset.
        carried_ids = [
            (item.get("ref") or {}).get("id") for item in carried
        ]
        derivable = {
            cid for cid in carried_ids
            if exception_id.is_aggregation_declared_vs_detected(cid)
        }
        missing = sorted(expected.keys() - derivable)
        unexpected = sorted(derivable - expected.keys())
        for cid in missing:
            expression, path = expected[cid]
            violations.append(
                f"I12 ledger entry seq={seq} stage='aggregation' does not carry the "
                f"discrepancy declared_vs_detected states: {expression!r} detected at "
                f"{path!r} (expected id {cid!r}). The count is per match, one per "
                f"assertion, not one per folded expression"
            )
        for cid in unexpected:
            violations.append(
                f"I12 ledger entry seq={seq} stage='aggregation' carries "
                f"{cid!r}, which declared_vs_detected does not state: either the id "
                f"is spelled differently from <stage>:<location>:<kind> or it names a "
                f"match the artifact does not have"
            )
        duplicates = sorted({cid for cid in carried_ids if carried_ids.count(cid) > 1})
        for cid in duplicates:
            violations.append(
                f"I12 ledger entry seq={seq} stage='aggregation' carries {cid!r} more "
                f"than once: one entry states each match once, and the run-wide set is "
                f"derived from the ids"
            )
    return violations, None


def inv_i13_accepted_decisions_name_what_was_seen(run_dir, art):
    """An accepted disposition names what was looked at, inside the run or outside it.

    Accepting leaves the exception in place and the unit is provided anyway, so the one
    thing a later reader needs is what the person had in front of them. The record
    splits that in two: `grounds` points into the run with a content
    hash, `references` points outside it (an upstream report). The free-text `note`
    is not a substitute -- prose cannot be resolved and carries no hash. An
    annotation that names values as a sentence with line numbers is the shape:
    no check can follow it, and it stays true-looking after the file it
    describes has changed.

    Only `accepted` is in scope. `resolved` removed the cause, so the exception is
    gone; `rejected` sent it back, so nothing is provided on it.

    Units with no `human_decision` are out of scope and counted in the note --
    a clean verdict over nothing must not read as a clean verdict over every
    unit.

    Returns `(violations, note)`.
    """
    doc = art.get("result_docs", {}).get("assessment-result.json")
    if doc is None:
        return [], None
    violations = []
    compared = undeclared = 0
    for u in doc.get("units", []) or []:
        hd = u.get("human_decision")
        if not isinstance(hd, dict):
            undeclared += 1
            continue
        if hd.get("action") != "accepted":
            continue
        compared += 1
        if not (hd.get("grounds") or hd.get("references")):
            violations.append(
                f"I13 unit {u.get('unit')!r} accepts its exception but names nothing "
                f"that was looked at: an accepted disposition carries grounds (into the "
                f"run, with a content hash) or references (outside it), and the note's "
                f"prose is not a substitute"
            )
    note = None
    if not compared:
        note = (
            f"I13 note: no accepted disposition to compare "
            f"({undeclared} unit(s) record no human_decision)"
        )
    elif undeclared:
        note = (
            f"I13 note: compared {compared} accepted disposition(s); {undeclared} unit(s) "
            f"record no human_decision and were not compared"
        )
    return violations, note


def inv_i14_verification_grounds_resolve(run_dir, art):
    """Every ground the final gate's checks name resolves, by path and by bytes.

    What the signature rests on is the `grounds` list of each verification check:
    the provided artifact, the requirement, the upstream source, the comparison.
    Each is a typed reference (`{path, content_hash, location, role}`), and until
    this invariant nothing resolved them -- I3 reaches only the two `based_on`
    pointers and I4 only conclusion's evidence under `materials/`. The gate
    asks the signer to open both sides of a check by hand; that sampling is
    why the gate exists, and it is a fraction of the set (a run on zlib names 18
    grounds across 7 checks).

    A ground may name a directory: `materials` is recorded with the tree hash of
    the whole partition set. Both cases go through `hash_path`, the same door the
    manifest's index uses, so nothing here can hold a second opinion about how a
    tree hashes.

    Returns `(violations, note)`. A run that never reached the final gate has no
    verification result and nothing is compared -- the note says so, because a
    clean verdict on an absent input must not read as "the signature's grounds
    were verified".
    """
    verification = art.get("verification")
    if verification is None:
        return [], (
            "I14 note: this run has no verification-result.json, so the final "
            "gate's grounds were not compared (a run that has not reached stage 10 "
            "has none)"
        )
    violations = []
    seen = set()
    compared = 0
    unsupported = 0
    for check in verification.get("checks", []):
        for ground in check.get("grounds") or []:
            path = ground.get("path")
            content_hash = ground.get("content_hash") or ""
            if not path or not content_hash:
                continue
            key = (path, content_hash)
            if key in seen:
                continue
            seen.add(key)
            if not content_hash.startswith("sha256:"):
                unsupported += 1
                continue
            target = run_dir / path
            if not target.exists():
                violations.append(
                    f"I14 ground is missing from the run: {path!r} ({content_hash}), "
                    f"named by check {check.get('id')!r}"
                )
                continue
            try:
                actual = hash_path(target)
                if target.is_file():
                    record_read(target)
            except OSError as exc:
                violations.append(
                    f"I14 ground could not be read: {path!r}, named by check "
                    f"{check.get('id')!r} ({exc})"
                )
                continue
            compared += 1
            if actual != content_hash:
                violations.append(
                    f"I14 ground hashes differently: {path!r}, named by check "
                    f"{check.get('id')!r} (recorded {content_hash})"
                )
    note = None
    if not seen:
        note = (
            "I14 note: the verification result names no grounds, so nothing was "
            "compared"
        )
    elif unsupported:
        note = (
            f"I14 note: compared {compared} ground(s); {unsupported} carried a "
            f"content hash that is not sha256 and were not compared"
        )
    return violations, note


# Where a person's sentences are recorded. **They are listed by place** because the key
# name alone does not decide it (`item` appears both as a declared unit and as an
# obligation attribute). Every place that takes confirmed wording lines up here one
# to one.
SENTENCE_FIELDS = ("note", "comment", "item")


def human_wording_slots(run_dir, incoming):
    """Every object in the run that records a sentence as the person's.

    Returns ``[(artifact, where, obj)]`` -- the artifact's file name, a readable
    position, and the object itself. Five files hold them: conclusion's cells and
    annotations, assessment's units and annotations, verification's checks, the
    attestation's acknowledged points, and **the manifest's two off-spec reasons**
    (the start-up gate's reason for carrying the run away from the
    specified model or setting is the person's sentence too). ``incoming`` holds
    result files about to be finalized, by their final path: each is read
    instead of the one in the run.
    """
    slots = []

    def standing(name):
        return incoming[name] if name in incoming else load_json(run_dir / name)

    def add(artifact, where, obj):
        if isinstance(obj, dict):
            slots.append((artifact, where, obj))

    doc = standing("conclusion-result.json")
    if doc:
        for key in ("files", "units"):
            for index, cell in enumerate(doc.get(key) or []):
                add("conclusion-result.json", f"{key}[{index}].human_decision",
                    cell.get("human_decision"))
        add("conclusion-result.json", "package.human_decision",
            (doc.get("package") or {}).get("human_decision"))
        for index, note in enumerate(doc.get("annotations") or []):
            add("conclusion-result.json", f"annotations[{index}]", note)
    doc = standing("assessment-result.json")
    if doc:
        for index, unit in enumerate(doc.get("units") or []):
            add("assessment-result.json", f"units[{index}].human_decision",
                unit.get("human_decision"))
        for index, note in enumerate(doc.get("annotations") or []):
            add("assessment-result.json", f"annotations[{index}]", note)
    doc = standing("verification-result.json")
    if doc:
        for index, check in enumerate(doc.get("checks") or []):
            add("verification-result.json", f"checks[{index}].human_decision",
                check.get("human_decision"))
    doc = load_json(run_dir / "attestation-record.json")
    if doc:
        for index, ack in enumerate(doc.get("acknowledged") or []):
            add("attestation-record.json", f"acknowledged[{index}]", ack)
    doc = load_json(run_dir / "manifest.json")
    if doc:
        operator = ((doc.get("toolchain") or {}).get("operator") or {})
        for field in ("model_off_spec", "effort_off_spec"):
            add("manifest.json", f"toolchain.operator.{field}",
                operator.get(field))
    return slots


def kept_as_drafted_problems(run_dir, rel, wordings, name, sentences, ref,
                             artifact, where, wording_reader, drafted_cache):
    """Whether a reference says truly which of its sentences are the run's draft.

    The reference lists the fields whose sentence is still the run's draft
    (``kept_as_drafted``); the draft was placed beside the confirmed file before
    the person was asked. **A draft saved unchanged recorded as the person's
    sentence is the record saying something untrue**, and that record reaches the
    report, so the list is held against the two files here rather than trusted.
    The other list, ``given_by_person``, is held the same way: the sentences the
    run typed in that the person named on the confirmed file's ``my_own_words``
    line. Both come from ``wording.whose``, the one place the fill asks too.
    """
    kept = ref.get("kept_as_drafted")
    if not isinstance(kept, list):
        return [f"I15 wording_ref does not say whose sentence it is: {artifact} "
                f"{where} carries no kept_as_drafted, so a draft saved unchanged "
                f"cannot be told from a sentence the person wrote"]
    given = ref.get("given_by_person")
    if not isinstance(given, list):
        return [f"I15 wording_ref does not say whose sentence it is: {artifact} "
                f"{where} carries no given_by_person, so the person's own words "
                f"the run typed in cannot be told from the run's draft"]
    if rel not in drafted_cache:
        try:
            drafted_rel = wording_reader.drafted_path(rel)
            target = run_dir / drafted_rel
            drafted = wording_reader.load(target)
            if wording_reader.own_words(target):
                raise wording_reader.WordingError(
                    f"the draft carries {wording_reader.OWN_WORDS_KEY}, which only "
                    f"the person writes")
            drafted_cache[rel] = (drafted, None)
            record_read(target)
        except (wording_reader.WordingError, OSError) as exc:
            drafted_cache[rel] = (None, str(exc))
    drafted, problem = drafted_cache[rel]
    if problem:
        return [f"I15 the run's draft of {rel!r} could not be read, so whose "
                f"sentences {artifact} {where} carries cannot be checked ({problem})"]
    try:
        own = wording_reader.own_words(run_dir / rel)
    except (wording_reader.WordingError, OSError) as exc:
        return [f"I15 the my_own_words line of {rel!r} could not be read, so whose "
                f"sentences {artifact} {where} carries cannot be checked ({exc})"]
    expected = wording_reader.ref_fields(wordings, drafted, own, name, sentences)
    out = []
    if sorted(kept) != expected["kept_as_drafted"]:
        out.append(f"I15 wording_ref says the wrong sentences are the run's draft: "
                   f"{artifact} {where} records kept_as_drafted={sorted(kept)}, and "
                   f"comparing {rel!r} with the run's draft gives "
                   f"{expected['kept_as_drafted']}")
    if sorted(given) != expected["given_by_person"]:
        out.append(f"I15 wording_ref says the wrong sentences are the person's own "
                   f"words: {artifact} {where} records given_by_person="
                   f"{sorted(given)}, and the my_own_words line of {rel!r} with the "
                   f"run's draft gives {expected['given_by_person']}")
    return out


def signature_is_on_this_result(run_dir):
    """Whether the run's attestation record signs the verification result the
    run holds now.

    False before the signature: the closing check runs ahead of the records
    that say how the gate ended. False, too, for the record an earlier signature
    left while a fixed version made the result again. A record that names no
    result is read as this one's, the stricter reading.
    """
    record = load_json(run_dir / "attestation-record.json")
    if record is None:
        return False
    signed = (record.get("verification") or {}).get("result_hash")
    result = run_dir / "verification-result.json"
    return not signed or (result.is_file() and signed == hash_path(result))


def inv_i15_recorded_wording_is_the_confirmed_one(run_dir, art):
    """Every sentence recorded as the person's is the sentence they confirmed.

    A gate's recorded sentences come from one file the person edits and confirms,
    and a tool copies them in. The artifact keeps a `wording_ref`
    naming that file, its content hash, and the wording's name. This holds the
    three against each other: the file is still there and still hashes to what was
    recorded, it carries that name, and the sentence in the artifact is the
    sentence in the file -- so a sentence reworded *after* the tool put it there
    fails here. **It also holds whose sentence it is**: the reference lists the
    sentences still the run's draft (`kept_as_drafted`), and that list has to be
    what comparing the confirmed file with the run's draft beside it gives.

    **A fixed answer is the other provenance**: a
    question whose answers are fixed records the tool's sentence with an
    `answer` (its name and the file whose values were shown, by path and content
    hash) instead of a `wording_ref`. That file is held to its hash; the sentence
    is not re-derived here, because the table of answers lives with stage 10's
    transform.

    **Every recorded sentence has to carry one**, and every reference has to say
    whose sentence it is: a sentence with no reference would let a hand-written
    sentence sit beside confirmed ones with nothing to tell them apart.

    **The points the signer acknowledges reach their record only with the
    signature**, which comes after this check. Until then a point no record holds
    is said in the note and is no violation; `build_attestation.py` refuses to
    write the record without it. A record an earlier signature left is not held
    against the file, which the person has confirmed again since.

    Returns `(violations, note)`.
    """
    incoming = (art or {}).get("incoming") or {}
    slots = human_wording_slots(run_dir, incoming)
    # A verification result about to be put in place has no signature on it yet.
    signed = "verification-result.json" not in incoming and signature_is_on_this_result(run_dir)
    if not signed:
        slots = [slot for slot in slots if slot[0] != "attestation-record.json"]
    if not slots:
        return [], ("I15 note: this run records no sentence as the person's, so "
                    "nothing was compared")
    try:
        import wording as wording_reader
    except Exception as exc:                # PyYAML missing, or the module moved
        return [], (
            f"I15 note: the confirmed wording could not be read, so nothing was "
            f"compared ({exc})"
        )

    violations = []
    compared = 0
    cache = {}
    drafted_cache = {}      # confirmed file -> (the run's draft of it, problem)
    picked_up = {}          # confirmed file -> the (name, field) pairs artifacts asked for
    for artifact, where, obj in slots:
        ref = obj.get("wording_ref")
        sentences = {field: obj[field] for field in SENTENCE_FIELDS
                     if isinstance(obj.get(field), str)}
        answer = obj.get("answer")
        if not ref and isinstance(answer, dict):
            # A fixed answer: the sentence is the tool's,
            # built from what was shown, so its provenance is the answer and the
            # file it read. Hold that file to the hash recorded with the answer;
            # the sentence itself is not re-derived here (the table of answers
            # lives with stage 10's transform).
            shown = answer.get("shown") or {}
            rel = shown.get("path")
            recorded_hash = shown.get("content_hash") or ""
            target = run_dir / rel if rel else None
            if not answer.get("name") or not rel:
                violations.append(
                    f"I15 answer is incomplete: {artifact} {where} "
                    f"(name={answer.get('name')!r}, path={rel!r})"
                )
            elif not target.is_file():
                violations.append(
                    f"I15 the file a fixed answer was given over is missing: {rel!r}, "
                    f"named by {artifact} {where}"
                )
            elif recorded_hash != hash_path(target):
                violations.append(
                    f"I15 the file a fixed answer was given over has moved since the "
                    f"answer: {rel!r}, named by {artifact} {where}"
                )
            else:
                record_read(target)
                compared += 1
            continue
        if not ref:
            if sentences:
                violations.append(
                    f"I15 recorded sentence carries no wording_ref: "
                    f"{artifact} {where} ({', '.join(sorted(sentences))}), so it "
                    f"is one nobody confirmed"
                )
            continue
        rel = ref.get("path")
        name = ref.get("name")
        recorded_hash = ref.get("content_hash") or ""
        if not rel or not name:
            violations.append(
                f"I15 wording_ref is incomplete: {artifact} {where} "
                f"(path={rel!r}, name={name!r})"
            )
            continue
        target = run_dir / rel
        if rel not in cache:
            if not target.exists():
                cache[rel] = (None, f"the file is missing from the run")
            else:
                try:
                    cache[rel] = (wording_reader.load(target), None)
                except wording_reader.WordingError as exc:
                    cache[rel] = (None, str(exc))
        wordings, problem = cache[rel]
        if problem:
            violations.append(
                f"I15 confirmed wording could not be read: {rel!r}, named by "
                f"{artifact} {where} ({problem})"
            )
            continue
        if recorded_hash.startswith("sha256:"):
            try:
                actual = hash_path(target)
                if target.is_file():
                    record_read(target)
            except OSError as exc:
                actual = None
                violations.append(
                    f"I15 confirmed wording could not be hashed: {rel!r}, named by "
                    f"{artifact} {where} ({exc})"
                )
            if actual is not None and actual != recorded_hash:
                violations.append(
                    f"I15 the confirmed wording changed after it was recorded: "
                    f"{rel!r} hashes differently from what {artifact} {where} "
                    f"recorded ({recorded_hash})"
                )
        if not sentences:
            violations.append(
                f"I15 wording_ref with no sentence: {artifact} {where} points at "
                f"{name!r} but carries none of {', '.join(SENTENCE_FIELDS)}"
            )
            continue
        for field, text in sorted(sentences.items()):
            try:
                confirmed = wording_reader.text_of(wordings, name, field)
            except wording_reader.WordingError as exc:
                violations.append(
                    f"I15 recorded sentence has no confirmed source: {artifact} "
                    f"{where}.{field} ({exc})"
                )
                continue
            compared += 1
            value = wordings[name]
            picked_up.setdefault(rel, set()).add(
                (name, field if isinstance(value, dict) else None))
            if text != confirmed:
                violations.append(
                    f"I15 recorded sentence is not the confirmed one: {artifact} "
                    f"{where}.{field} differs from {name!r} in {rel!r}"
                )
        violations += kept_as_drafted_problems(
            run_dir, rel, wordings, name, sentences, ref, artifact, where,
            wording_reader, drafted_cache)

    # A sentence the person confirmed that no artifact asked for was thrown away,
    # and they have no way to see that it was. This is asked here rather than at
    # the fill, because one file serves two artifacts (stage 10's carries the
    # checks and the signature's acknowledged points) and only the closed run sees
    # every artifact at once.
    waiting = []            # points whose record is written with the signature
    for rel, asked in sorted(picked_up.items()):
        wordings, problem = cache.get(rel, (None, "not read"))
        if problem or wordings is None:
            continue
        left = wording_reader.unused(wordings, asked)
        if not signed and rel == wording_reader.POINTS_FILE:
            points = wording_reader.points(wordings)
            waiting = sorted({name for name, _ in left if name in points})
            left = [(name, field) for name, field in left if name not in points]
        if left:
            listed = ", ".join(f"{name}" + (f".{field}" if field else "")
                               for name, field in left)
            violations.append(
                f"I15 confirmed wording that reached no artifact: {rel!r} carries "
                f"{len(left)} sentence(s) nothing in the run asks for ({listed}). A "
                f"confirmation that reaches nothing was thrown away, and the person "
                f"cannot see that it was"
            )
    notes = []
    if waiting:
        notes.append(f"I15 note: {len(waiting)} point(s) the signer acknowledges are in "
                     f"no record yet ({', '.join(waiting)}); the signature record takes "
                     f"them, and build_attestation.py refuses to write it without them")
    if not compared:
        notes.append("I15 note: no recorded sentence could be held against the "
                     "confirmed wording")
    return violations, ("; ".join(notes) or None)


def walk_strings(value, pointer=""):
    """Every string in a decoded JSON document, with a JSON-pointer-ish path."""
    if isinstance(value, dict):
        for key, sub in value.items():
            yield from walk_strings(sub, f"{pointer}/{key}")
    elif isinstance(value, list):
        for index, sub in enumerate(value):
            yield from walk_strings(sub, f"{pointer}[{index}]")
    elif isinstance(value, str):
        yield pointer, value


def _shown_address(value):
    """The value as I16 may print it. I16 walks every string in a record,
    including the ones the scanner copied from upstream (a copyright statement),
    and whatever this script prints reaches the orchestrator. An address has no
    whitespace and is short, so one that looks like one is
    printed whole; anything else is named by its first characters and length,
    and the pointer says where to open it."""
    if len(value) <= 200 and not any(c.isspace() for c in value):
        return repr(value)
    return f"a {len(value)}-character string starting {value[:9]!r} (not printed)"


def unopenable_addresses(rel, document, foreign):
    """I16 over one record: the strings in it that name a run-internal thing by
    an address a later reader cannot open. ``rel`` is the record's final path."""
    violations = []
    for pointer, value in walk_strings(document):
        if "\n" in value:
            continue
        if rel == "manifest.json" and STOP_POINTER.match(pointer) \
                and value.startswith(STOPPED_NAMES_PREFIX):
            continue
        if value.startswith(".staging/") or "/.staging/" in value:
            violations.append(
                f"I16 {rel} names a staged address at {pointer}: {_shown_address(value)}. "
                f"finalize renames the artifact out of .staging/, so this "
                f"address cannot be opened once the run is closed"
            )
        elif any(value.startswith(spelling) for spelling in foreign):
            violations.append(
                f"I16 {rel} names a run-internal path from outside the run "
                f"at {pointer}: {_shown_address(value)}. The run's own index and the final "
                f"gate's grounds spell these relative to the run directory, "
                f"so a reader who moves the run cannot follow this one"
            )
    return violations


def inv_i16_addresses_are_run_relative_and_final(run_dir, art):
    """Records inside the run name run-internal things run-relatively, by their
    post-finalize names.

    Two spellings a later reader cannot open: the staged address of an artifact
    that has since been finalized, and the address as the caller happened to
    type it (absolute, or relative to wherever the caller stood) -- e.g. an
    acceptance report under ``checks/`` naming the binary as
    ``.work/runs/.../.staging/report/...``. The content
    hashes match, which is exactly why nobody sees it: the bytes are right and
    only the address is unopenable. Without a decided spelling, records agree
    only when the implementations happen to.

    Scope is the run's record of itself: the result files at the run root and
    under ``stages/``, the acceptance reports under ``checks/``, and the
    overrides. Out of scope: ``stages/trace-records.json``, the copy of what
    ESSTRA recorded, spelled by the build's rules rather than run-relatively;
    and
    everything under ``.staging/`` (not finalized), ``.history/`` (superseded),
    ``materials/`` and ``downloads/`` (upstream bytes, not this run's record).

    Values that carry a newline are skipped: a scanner's ``matched_text`` holds
    source text, not an address, and matching it against a spelling table would
    be a coincidence rather than a finding.

    Returns ``(violations, note)``. Absolute paths that point *outside* the run
    are none of this invariant's business -- ``/usr/include/stdio.h`` in a build
    record is where the compiler read the header, and saying so is the record's
    job (97 such entries in the same run).
    """
    del art  # this invariant reads the run's files, not the loaded artifacts
    foreign = foreign_spellings(run_dir)
    violations = []
    scanned = 0
    for glob in RECORD_GLOBS:
        for path in sorted(Path(run_dir).glob(glob)):
            rel = path.relative_to(run_dir).as_posix()
            if rel in RECORD_SPELLING_EXEMPT:
                continue
            try:
                raw = path.read_bytes()
                document = json.loads(raw.decode("utf-8"))
            except (OSError, UnicodeDecodeError, ValueError):
                continue  # a malformed record is I-something-else's finding
            record_read(path, hashlib.sha256(raw).hexdigest())
            scanned += 1
            violations += unopenable_addresses(rel, document, foreign)
    note = None
    if not scanned:
        note = ("I16 note: this run has no records to read, so no address was "
                "compared")
    else:
        note = (f"I16 note: read the addresses in {scanned} record(s); "
                f"{len(RECORD_SPELLING_EXEMPT)} exempt (spelled by the build's rules)")
    return violations, note


def inv_i17_index_hashes_match_reality(run_dir, art):
    """Every file the index names is there and hashes to what the index says.

    The index (``manifest.json`` ``files[]``) is the run's own statement of what
    it holds. Every other invariant that resolves a reference reads a *record*
    and checks the thing it points at; nothing else reads the index itself, so a
    file replaced after it was registered keeps a true-looking entry: a record
    written twice goes on being named by the first version's hash while the
    second sits on disk, and only comparing every entry by hand would find it.
    ``manifest.json`` is left out of the re-hash at signing time, because placing the check's own report rewrites it; this
    invariant is what receives it instead.

    Entries whose hash is not sha256 are out of this invariant's business and are
    counted in the note, so a clean result never reads as "all verified" when
    part of the index was not comparable.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    violations = []
    compared = missing_hash = 0
    for entry in manifest.get("files", []):
        rel = str(entry.get("path", ""))
        content_hash = entry.get("content_hash") or ""
        if not rel or not str(content_hash).startswith("sha256:"):
            missing_hash += 1
            continue
        exists, matches = hash_matches(run_dir, rel, content_hash)
        compared += 1
        if not exists:
            violations.append(
                f"I17 the index names a file that is not there: {rel!r} "
                f"(recorded {content_hash}, role={entry.get('role')!r})"
            )
        elif not matches:
            violations.append(
                f"I17 the index names a file whose bytes differ from the recorded "
                f"hash: {rel!r} (recorded {content_hash}, role={entry.get('role')!r}). "
                f"Something replaced the file after it was registered"
            )
    note = None
    if not compared:
        note = (
            f"I17 note: nothing was compared ({missing_hash} index entry/entries "
            f"carry no sha256 content hash)"
        )
    elif missing_hash:
        note = (
            f"I17 note: compared {compared} index entry/entries against the files "
            f"on disk; skipped {missing_hash} that carry no sha256 content hash"
        )
    else:
        note = (
            f"I17 note: compared all {compared} index entry/entries against the "
            f"files on disk; skipped 0"
        )
    return violations, note


def inv_i20_kept_places_hold_what_writers_recorded(run_dir, art):
    """Every file in a kept place is in the index, and the ledger's chain holds.

    Run at the close. I17 compares the files the index names; this adds the two things I17 cannot see. A file that sits in
    a kept place without an index entry was put there by something other than
    the set's writers, which all register what they place -- wording files
    written straight into ``overrides/`` are the shape. And a ledger entry whose
    predecessor no longer hashes to its ``prev_entry_hash`` means an earlier
    entry was rewritten -- entries renamed by hand are the shape. A run whose
    ledger is still empty has had nothing recorded by the writers yet (the
    references built when the run opened are placed before any entry), so
    files outside the index are looked for once the ledger has an entry.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    import manifest as manifest_tool  # sibling; stdlib only
    violations = [f"I20 {b}" for b in manifest_tool.chain_breaks(manifest)]
    if not manifest.get("ledger"):
        return violations, ("I20 note: the ledger is empty, so files outside the "
                            "index were not looked for")
    violations = [f"I20 {rel!r} is in a place the run keeps and not in the "
                  "index: none of the set's writers put it there"
                  for rel in manifest_tool.unindexed_kept(run_dir, manifest)
                  ] + violations
    return violations, None


def inv_i19_displayed_evidence_resolves(run_dir, art):
    """Every ground a manual-approval gate showed resolves inside the run.

    A gate records the materials it put in front of the person as path +
    content hash (`gate.displayed.evidence`). I9 reads the *items*
    side of that record; nothing else reads the evidence side, so a gate can
    name a file the run does not keep and every check still passes -- e.g. two
    files under the workspace's `.work/obligations/`, outside the run. Those
    bytes are in no part of the run, so the grounds a person approved on cannot
    be reopened.

    Resolving means one of two things: the index carries that path
    with that content hash, or an archived version under `.history/` carries
    those bytes. The second is the honest case rather than a loophole -- a gate
    records the bytes it *showed*, the index says what the run holds *now*, and a
    stage that runs twice moves the shown version to `.history/`, which is
    deliberately outside the index (`references/run-and-manifest.md`).

    The append path refuses this at the entrance, which is where it counts,
    since "the gate relied on this" cannot be written afterwards. This invariant
    is the second net, for a run whose files moved after the entry was
    appended.

    Entries whose hash is not sha256 are counted in the note rather than passed
    over in silence.

    Returns `(violations, note)`.
    """
    manifest = art.get("manifest")
    if manifest is None:
        return [], None
    indexed = {}
    for entry in manifest.get("files", []):
        if isinstance(entry, dict):
            indexed[entry.get("path")] = entry.get("content_hash")
    history = run_dir / ".history"
    violations = []
    compared = not_sha256 = no_record = 0
    gates_seen = gates_without = gates_naming = 0
    for entry in manifest.get("ledger", []):
        gate = entry.get("gate") or {}
        if gate.get("kind") != "manual-approval":
            continue
        gates_seen += 1
        displayed = gate.get("displayed")
        if not isinstance(displayed, dict):
            gates_without += 1
            continue
        shown_any = False
        for shown in displayed.get("evidence") or []:
            if not isinstance(shown, dict):
                continue
            shown_any = True
            rel = str(shown.get("path", ""))
            content_hash = str(shown.get("content_hash") or "")
            if not rel or not content_hash.startswith("sha256:"):
                not_sha256 += 1
                continue
            compared += 1
            if indexed.get(rel) == content_hash:
                continue
            base = PurePosixPath(rel).name
            archived = sorted(history.glob(f"seq*-{base}*")) if history.is_dir() else []
            if any(c.is_file() and sha256_hex(c) == content_hash.split(":", 1)[1]
                   for c in archived):
                continue
            where = ("the index carries it as " + str(indexed[rel])
                     if rel in indexed else "it is not in the index")
            violations.append(
                f"I19 ledger seq={entry.get('seq')} stage={entry.get('stage')!r} "
                f"showed grounds that do not resolve in the run: {rel!r} "
                f"(recorded {content_hash}); {where}, and no archived version "
                f"under .history/ has these bytes"
            )
        if shown_any:
            gates_naming += 1
        else:
            no_record += 1
    if not gates_seen:
        return [], None
    parts = [f"I19 note: compared {compared} ground(s), named by "
             f"{gates_naming} of {gates_seen} manual-approval gate(s)"]
    if gates_without:
        parts.append(f"skipped {gates_without} gate(s) with no displayed block "
                     f"(I9 reports them)")
    if no_record:
        parts.append(f"skipped {no_record} gate(s) whose displayed block names "
                     f"no evidence")
    if not_sha256:
        parts.append(f"skipped {not_sha256} ground(s) with no sha256 content hash")
    if len(parts) == 1:
        parts.append("skipped 0")
    return violations, "; ".join(parts)


def inv_i18_shipping_paths_are_findings_paths(run_dir, art):
    """Every resolution_view entry's path is a path the per-file findings carry.

    The distribution units' file list (``resolution_view``) and the per-file findings
    (``file_findings``) are joined by *path* twice downstream -- once to decide
    which cells are in a distribution unit (``order_gate_items.py``) and once to gather the copyright
    notices the recipient gets (``transform_report.py``). Invariant I1 already
    pairs the same two sides by content hash, so a path that is spelled
    differently on the two sides passes every check there is while both
    consumers silently find nothing.

    The harm reaches what a recipient receives: a captured ``zconf.h`` carried
    in resolution_view under the build's spelling, while the findings hold
    the incorporated one, is missed by both consumers -- the file is classified
    as outside every distribution unit, and its copyright notice falls out of the attribution.
    A captured file is spelled by its place in the materials partition; this is
    what stops the build's spelling coming back.

    Entries with no conclusion are out of scope, and are counted in the note
    along with runs that carry no findings to compare against.

    Returns `(violations, note)`.
    """
    conclusion = art.get("conclusion")
    if conclusion is None:
        return [], None
    findings_paths = set()
    for name in ("interpretation-result.json", "aggregation-result.json",
                 "conclusion-machine.json"):
        rel = f"stages/{name}"
        doc = art.get("result_docs", {}).get(rel)
        if doc is None:
            doc = load_json(run_dir / rel)
        for finding in (doc or {}).get("file_findings", []) or []:
            path = finding.get("path")
            if path:
                findings_paths.add(str(path))
    if not findings_paths:
        return [], ("I18 note: this run carries no file_findings to compare the "
                    "resolution_view against, so nothing was compared")
    violations = []
    compared = unconcluded = elsewhere = 0
    for e in conclusion.get("resolution_view", []):
        concluded = e.get("concluded")
        if not concluded or concluded in ("NOASSERTION", "NONE"):
            unconcluded += 1
            continue
        if e.get("origin") == "build-environment":
            elsewhere += 1  # another package's code; never in this run's findings
            continue
        compared += 1
        path = str(e.get("path", ""))
        if path not in findings_paths:
            violations.append(
                f"I18 the resolution_view names a path the per-file findings do not "
                f"carry: unit={e.get('unit')!r} path={path!r} "
                f"origin={e.get('origin')!r}. The two are joined by this spelling "
                f"downstream, so this entry is counted neither as a file you "
                f"provide nor in the attribution"
            )
    note = (
        f"I18 note: compared {compared} resolution_view entry/entries against "
        f"{len(findings_paths)} findings path(s); skipped {unconcluded} that "
        f"concluded nothing and {elsewhere} that are another package's code"
    )
    return violations, note


def inv_i21_units_hold_their_files_licenses(run_dir, art):
    """Every license a shipping file concluded is part of its unit's conclusion,
    and the unit keeps no detected license its files were all answered away from.

    Stage 8 assessment emits obligations from the units' conclusions only. The
    unit's value is composed before the person answers the file cells, so a
    file answered with a license its detections did not carry leaves that
    license out of every obligation unless the unit is answered again. The
    stage 7 gate asks that again as it assembles the final
    (``apply_conclusion_overrides.py`` exit 6), with the same rule
    (``units_hold.gaps``); this invariant is the net for a gap the gate let
    through, which is the tool's fault. A part with a top-level OR is held when
    the unit holds it whole or holds one of its sides.

    The other way round (``units_hold.extras``, the same gate's exit 6 too): a
    unit still carrying a license the scanner read in one of its files, when no
    file built into it is answered with that license, would have stage 8 emit
    obligations no file carries.

    Entries that concluded nothing, another package's code
    (``build-environment``), and entries whose unit has no cell are skipped and
    counted in the note.

    Returns `(violations, note)`.
    """
    conclusion = art.get("conclusion")
    if conclusion is None:
        return [], None
    found, counts = units_hold.gaps(conclusion)
    kept, kept_counts = units_hold.extras(conclusion)
    violations = [
        f"I21 stage='conclusion' unit={g['unit']!r} concluded="
        f"{g['unit_concluded']!r} does not hold {g['missing']!r}, which its file "
        f"path={g['path']!r} concluded ({g['file_concluded']!r}). Stage 8 reads only "
        f"the unit's conclusion, so this license's obligations would not be "
        f"assessed"
        for g in found
    ] + [
        f"I21 stage='conclusion' unit={g['unit']!r} concluded="
        f"{g['unit_concluded']!r} keeps {g['extra']!r}, which the scanner read in "
        f"path={g['path']!r} but its file concluded ({g['file_concluded']!r}) and no "
        f"file of the unit concluded. Stage 8 reads only the unit's conclusion, so "
        f"this license's obligations would be assessed for no file"
        for g in kept
    ]
    note = (
        f"I21 note: compared {counts['compared']} resolution_view entry/entries against "
        f"{counts['units']} unit cell(s); skipped {counts['unconcluded']} that concluded nothing, "
        f"{counts['elsewhere']} that are another package's code and {counts['no_unit']} whose unit "
        f"has no cell. The other way round, compared {kept_counts['compared']} unit(s) with "
        f"their files; skipped {kept_counts['no_files']} unit(s) with no file cell in the view "
        f"and {kept_counts['stand_ins']} entry/entries with no file cell (they stand in with "
        f"the unit's value)"
    )
    return violations, note


def would_stop_once_finalized(run_dir, incoming):
    """What I3, I15 and I16 would say of result files about to be finalized.

    ``incoming`` maps each file's final path to its decoded content.
    ``finalize.py`` asks before it moves anything: once a file is in place and
    the ledger names it, the same finding is a stop, and until then it is a file
    to correct. The rules are these invariants' own; only what the incoming
    files bring is returned, so a fault the run already holds keeps nothing out.
    """
    places = {Path(glob).parent for glob in RECORD_GLOBS}
    records = {rel: doc for rel, doc in incoming.items()
               if rel not in RECORD_SPELLING_EXEMPT and Path(rel).parent in places}
    pointing = {rel: records[rel] for rel in RESULT_FILES if rel in records}
    found = list(inv_i3_based_on_resolves(run_dir, {"result_docs": pointing})[0])
    foreign = foreign_spellings(run_dir)
    for rel, doc in sorted(records.items()):
        found += unopenable_addresses(rel, doc, foreign)
    already = set(inv_i15_recorded_wording_is_the_confirmed_one(run_dir, {})[0])
    found += [line for line in inv_i15_recorded_wording_is_the_confirmed_one(
                  run_dir, {"incoming": records})[0]
              if line not in already or any(rel in line for rel in records)]
    return found


# The stages that come after the captured build files are incorporated.
PAST_THE_INCORPORATION = frozenset({"interpretation", "aggregation", "conclusion", "assessment",
                                    "report", "verification"})


def i2_not_asked_yet(_run_dir, _art):
    """I2's line in the report while ``captured_files_are_due`` says no."""
    return [], ("I2 note: not asked, since no stage from interpretation on is "
                "recorded after the last trace")


def captured_files_are_due(art):
    """Whether I2 can hold yet: the captured build files are incorporated into
    materials between trace and interpretation, so not before the ledger holds
    an interpretation, or a stage past it, after the last trace. A ledger with
    no entry says nothing about it, and I2 is then asked."""
    ledger = (art.get("manifest") or {}).get("ledger") or []
    since = []
    for entry in ledger:
        since = [] if entry.get("stage") == "trace" else [*since, entry.get("stage")]
    return not ledger or any(stage in PAST_THE_INCORPORATION for stage in since)


REGISTRY = [
    ("I1", "resolution_view entries are backed by files[] cells", inv_i1_resolution_view_cells),
    ("I2", "captured build files are incorporated into materials, by hash and by path", inv_i2_captured_in_materials),
    ("I3", "based_on pointers resolve", inv_i3_based_on_resolves),
    ("I4", "conclusion evidence under materials/ resolves", inv_i4_evidence_in_materials),
    ("I5", "ledger inputs fold back to inputs_hash", inv_i5_inputs_hash_recompute),
    ("I6", "retained transport archive stays out of the scan tree; no VCS metadata under materials/", inv_i6_transport_out_of_scan_tree),
    ("I7", "exception_count matches the carried exception list", inv_i7_exception_count_matches_carried),
    ("I8", "every disposition points at an exception the ledger carried", inv_i8_resolutions_reference_carried),
    ("I9", "every disposition names an item the same gate displayed", inv_i9_dispositions_were_displayed),
    ("I10", "a captured involved file is named by where the build had it", inv_i10_captured_path_is_the_build_time_one),
    ("I11", "the times recorded in the ledger move forward", inv_i11_ledger_times_move_forward),
    ("I12", "aggregation carries one exception per match, with the canonical id",
     inv_i12_aggregation_exceptions_are_per_match),
    ("I13", "an accepted disposition names what was looked at",
     inv_i13_accepted_decisions_name_what_was_seen),
    ("I14", "the final gate's grounds resolve, by path and by bytes",
     inv_i14_verification_grounds_resolve),
    ("I15", "every sentence recorded as the person's is the sentence they confirmed",
     inv_i15_recorded_wording_is_the_confirmed_one),
    ("I16", "a record names run-internal things run-relatively, by their final names",
     inv_i16_addresses_are_run_relative_and_final),
    ("I17", "every file the index names is there and hashes to what the index says",
     inv_i17_index_hashes_match_reality),
    ("I18", "every resolution_view entry's path is a path the per-file findings carry",
     inv_i18_shipping_paths_are_findings_paths),
    ("I19", "every ground a manual-approval gate showed resolves inside the run",
     inv_i19_displayed_evidence_resolves),
    ("I20", "every file in a kept place is in the index, and the ledger's chain holds",
     inv_i20_kept_places_hold_what_writers_recorded),
    ("I21", "every license a shipping file concluded is part of its unit's conclusion, "
     "and the unit keeps no detected license its files were answered away from",
     inv_i21_units_hold_their_files_licenses),
]


# Stage 10's transform, whose checks run again at the end of the stage that made
# what they look at. Loaded by path: it is a stage skill's script, not a shared
# one, and it imports the shared ones itself.
VERIFICATION_TRANSFORM = (Path(__file__).resolve().parents[2]
                          / "utadoli-verification" / "scripts"
                          / "transform_verification.py")
STAGES_WITH_END_CHECKS = ("trace", "report-plan", "report")


def stage_end_entry(run_dir, stage, spdx_id_report, self_describing_reports):
    """The ``S`` entry: stage 10's stopping checks over what ``stage`` made.

    None for a stage that has none. A blocked check is a violation, spelled with
    its id so the line says which check stopped the stage; the checks themselves
    go into the report whole, for ``run_stop.py`` to read.
    """
    if stage not in STAGES_WITH_END_CHECKS:
        return None
    spec = importlib.util.spec_from_file_location(
        "transform_verification", VERIFICATION_TRANSFORM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        checks = module.stage_end_checks(stage, run_dir, spdx_id_report,
                                         self_describing_reports)
    except FileNotFoundError as error:
        fail_usage(str(error))
    # A blocked check whose every finding is a file outside the signed substance
    # does not stop the stage: report writes the file into the recipients' guide
    # as not deliverable yet, and the run goes on to its gate.
    violations = [f"S {c['id']}: {c.get('detail', '')}"
                  for c in checks
                  if c.get("status") == "blocked" and not c.get("not_yet_deliverable")]
    withheld = sorted({f["path"] for c in checks
                       for f in c.get("not_yet_deliverable") or []})
    entry = {"id": "S",
             "description": f"stage 10's stopping checks over what {stage} made",
             "violations": violations, "checks": checks}
    if not checks:
        entry["note"] = (f"S: {stage} left nothing these checks look at "
                         "(no instrumented-binaries/ at trace's end)")
    elif withheld:
        entry["note"] = (f"S: {len(withheld)} file(s) outside the signed substance "
                         f"cannot be handed over yet ({', '.join(withheld)}); not a "
                         "stop: write them into the recipients' guide "
                         "(transform_report_auxiliary.py --not-yet-deliverable)")
    return entry


def unrecorded_findings_at(run_dir, out):
    """Why ``out`` may not be written over, or None.

    A report that found something is what the stop is recorded from
    (``run_stop.py record --consistency <report>``), and the exit hook holds the
    call that wrote it until such a stop covers it. Written over by a later
    check, the findings are gone: ``record`` then says nothing in the report
    blocks, and the hold can never be lifted -- every later turn would say the
    run had stopped. So a report with findings is written over only
    once a stop names it, by its path and its content hash."""
    try:
        old = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(old, dict) or \
            (old.get("overall") or {}).get("verdict") != "inconsistent":
        return None
    try:
        rel = out.resolve().relative_to(run_dir.resolve()).as_posix()
        stops = json.loads((run_dir / "manifest.json").read_text(
            encoding="utf-8")).get("stops") or []
    except (OSError, ValueError):
        stops = []
        rel = None
    held = hash_path(out)
    if any((entry.get("report") or {}).get("path") == rel
           and (entry.get("report") or {}).get("content_hash") == held
           for entry in stops if isinstance(entry, dict)):
        return None
    return (f"{out} holds a report that found something, and no stop names it yet: "
            f"record the stop from it first (run_stop.py record --consistency {out}), "
            f"or write this check's report to a new path")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check_run_consistency.py")
    ap.add_argument("--run-dir", required=True, help="run directory")
    ap.add_argument("--stage", help="the stage that has just ended; trace and report "
                    "also run stage 10's stopping checks over what they made, and "
                    "report-plan runs the notices check over stage 9's plan")
    ap.add_argument("--out", help="write the JSON report here (default: none)")
    ap.add_argument("--spdx-id-report", help="check_spdx_ids.py's report, for the "
                    "spdx-ids check at report's end")
    ap.add_argument("--self-describing-report", action="append", default=[],
                    help="check_self_describing_binary.py's report, one per embedded "
                    "unit, for the self-describing check at report's end")
    args = ap.parse_args(argv)

    run_dir = Path(args.run_dir)
    if not run_dir.is_dir():
        fail_usage(f"run dir {run_dir} is not a directory")
    set_run_root(run_dir)
    if args.out:
        refusal = unrecorded_findings_at(run_dir, Path(args.out))
        if refusal:
            fail_usage(refusal)

    art = {
        "manifest": load_json(run_dir / "manifest.json"),
        "conclusion": load_json(run_dir / "conclusion-result.json"),
        "trace": load_json(run_dir / "stages" / "trace-result.json"),
        "source": load_json(run_dir / "stages" / "source-result.json"),
        # The final gate's own result, for I14. Absent until stage 10 runs, which
        # is why every invariant reading it treats absence as out of scope.
        "verification": load_json(run_dir / "verification-result.json"),
        "result_docs": {},
    }
    for rel in RESULT_FILES:
        doc = load_json(run_dir / rel)
        if doc is not None:
            art["result_docs"][rel] = doc

    results = []
    # At trace's end only the stage-end checks run. The invariants are references
    # the later stages establish, and one of them is not true yet by design: the
    # captured build files are incorporated into materials just before
    # interpretation, so I2 would read every trace as a broken
    # reference. They first run at interpretation's end, as before.
    # Stage 9's plan (``report-plan``) is not a stage's end: report's
    # precondition already ran them (``--stage assessment``), and a report/ left
    # by an earlier attempt is about to be replaced, so they do not run there.
    registry = [] if args.stage in ("trace", "report-plan") else REGISTRY
    # The same holds when the call names another stage by a slip: a finding that
    # is only early would stop the run. Interpretation's own precondition asks I2.
    if not captured_files_are_due(art):
        registry = [(inv_id, desc, i2_not_asked_yet if inv_id == "I2" else fn)
                    for inv_id, desc, fn in registry]
    for inv_id, desc, fn in registry:
        # An invariant may return `(violations, note)` instead of a bare list. The
        # note says what it could NOT check, so a clean result never reads as
        # "everything verified" when part of the input was out of scope (I14 on a
        # run that has not reached the final gate compares nothing at all).
        res = fn(run_dir, art)
        violations, note = res if isinstance(res, tuple) else (res, None)
        entry = {"id": inv_id, "description": desc, "violations": violations}
        if note:
            entry["note"] = note
        results.append(entry)

    end = stage_end_entry(run_dir, args.stage, args.spdx_id_report,
                          args.self_describing_report)
    if end is not None:
        results.append(end)

    all_violations = [v for r in results for v in r["violations"]]
    notes = [r["note"] for r in results if r.get("note")]
    verdict = "consistent" if not all_violations else "inconsistent"

    for v in all_violations:
        print(v)
    for n in notes:
        print(n, file=sys.stderr)
    print(
        f"check_run_consistency: {verdict} "
        f"({len(all_violations)} violation(s) across {len(registry)} invariants"
        + (f" and {len(end['checks'])} stage-end check(s)" if end is not None else "")
        + (f", {len(notes)} note(s)" if notes else "")
        + (f", stage {args.stage}" if args.stage else "") + ")",
        file=sys.stderr,
    )

    if args.out:
        report = {
            "schema_version": "1",
            "stage": args.stage,
            "overall": {"verdict": verdict, "violations": len(all_violations)},
            "invariants": results,
            # What this check read, so the signature can be tied to the state it
            # read rather than to the instructions being followed. Sorted, so two checks over the same state write the
            # same bytes. The report itself is not in the list: it is written
            # here, after the reading is done.
            "read_files": [
                {"path": rel, "content_hash": READ_FILES[rel]}
                for rel in sorted(READ_FILES)
            ],
        }
        Path(args.out).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    return 0 if verdict == "consistent" else 1


if __name__ == "__main__":
    sys.exit(main())
