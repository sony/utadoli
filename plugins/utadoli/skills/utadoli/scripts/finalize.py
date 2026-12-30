#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Finalize staged stage outputs: verify hashes, then atomically rename.

write-once / atomic completion: a stage
subagent writes its outputs under ``<run>/.staging/`` and returns a result-meta
listing each written file with its declared ``content_hash``. The orchestrator
calls this tool, which:

  pass 1 -- re-hashes every written file, compares it to the declared hash,
            resolves each final path to an index role, requires a passing schema
            validation on record for every artifact that has a schema, and
            plans the archiving of any version already at that final name; a
            mismatch, a missing file, a path that is not a known run location,
            a contracted record staged at another place (``validate.py``,
            where a contracted record belongs), an unvalidated artifact, a
            record ``check_run_consistency.py`` would stop the run for once it
            is in place (I3, I15, I16), or an
            archive name that cannot be derived fails closed and finalizes
            NOTHING.
  pass 2 -- moves the superseded version aside (``place_in_run.apply_archive``),
            then atomically moves each file out of ``.staging/`` to its final
            name -- the leading ``.staging/`` is all that is dropped, so the rest
            of the staged path is the final path
            (``.staging/stages/scan-result.json`` -> ``stages/scan-result.json``;
            ``.staging/conclusion-result.json`` -> ``conclusion-result.json``).
  pass 3 -- registers every finalized file in the manifest's per-file index
            (``manifest.py register_files``, stage = the result-meta's
            ``stage``). Finalize is the single enforcement point for the
            "stage outputs are registered too" rule (run-and-manifest.md), so
            the index cannot drift stage by stage. ``--no-register`` skips
            this pass (standalone verification outside a real run only).

The run is write-once, so pass 2 never overwrites: a re-run keeps final names
stable and the version that was there moves to ``.history/seq<N>-<final-name>``
(``place_in_run.py``, the one door for that). Identical bytes supersede nothing
and are not archived.

CLI: ``finalize.py --run <run-dir> --meta <result-meta.json> [--no-register]
        [--seq N]``
Output: ``{"finalized": [{"final","content_hash","role","archived"?}, ...]}`` on
stdout (``archived`` names the ``.history/`` path when a version was set aside).
Exit: 0 ok; 2 usage / load; 3 any refusal of pass 1: a hash mismatch, a missing
staged file, a record the run's own check would stop the run for, an archive
name that cannot be derived and no ``--seq`` states it (fail-closed, before any
rename); 4 finalized but not indexed (no manifest.json -- the renames have
already happened; init the manifest and re-register before proceeding).

Importable: ``finalize_staged(run, meta, register=True, seq=None) ->
[{"final","content_hash","role","archived"?}, ...]`` raises ``FinalizeError``
(hash mismatch / missing staged file / underivable archive name, fail-closed) and
``FileNotFoundError`` (finalized but not indexed). Shared with
``finalize_and_record.py`` so the finalize path is defined once.

Standard library only.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_path  # noqa: E402
from manifest import register_files, role_for_path  # noqa: E402
from place_in_run import PlaceError, apply_archive, plan_archive  # noqa: E402
# The one place that spells a run-internal address; re-exported here
# because this module has always been where callers reached for it.
from run_paths import final_relpath  # noqa: E402,F401
# validate.py needs jsonschema to *perform* a validation, but not to import:
# its table and its record reader are standard library only, so this import
# keeps the standard-library-only contract above.
from validate import (  # noqa: E402
    misplaced_message, misplaced_record, passing_record, schema_for_final_path,
)


class FinalizeError(Exception):
    """A staged file is missing, its hash does not match, or the version it would
    supersede cannot be archived (fail-closed)."""


def finalize_staged(run, meta, register=True, seq=None):
    """Verify, atomically rename, and (optionally) index the staged outputs.

    ``run`` is the run directory; ``meta`` is the parsed result-meta dict.
    Returns the finalized list ``[{"final","content_hash","role","archived"?}, ...]``.

    ``seq`` states the archive number for a version already at a final name, for
    the one case where it cannot be derived: an **un-recorded attempt**. A
    manual-approval stage finalizes before its gate and records after it, so
    between the two there is a finalized file that no ledger entry names yet.
    Resuming an interrupted stage there means holding the gate and recording --
    not re-running. But when the attempt has to be discarded and the stage
    re-run (its reference check failed, say), the version being set aside
    belongs to no entry, so pass ``seq=0`` -- the number's "reached no ledger
    entry" sense.

      pass 1 -- re-hash every staged file, compare to the declared hash, check
                that its final path has a known index role, require a passing
                schema validation on record for the artifacts that have a schema,
                and plan the archiving of any version already at that final name;
                a mismatch, a missing file, an unrecognised location, an
                unvalidated artifact, or an archive name that cannot be derived
                raises ``FinalizeError`` and finalizes NOTHING.
      pass 2 -- archive the superseded version, then atomically rename each
                file out of ``.staging/``.
      pass 3 -- register the finalized files in the manifest's file index
                (skipped when ``register`` is false); missing manifest raises
                ``FileNotFoundError`` (renames have already happened).
    """
    run = Path(run).resolve()
    written = meta.get("written", [])
    if not written:
        return []

    # pass 1: verify every staged file before moving any of them.
    plan = []
    reserved = set()  # .history/ names this call has already claimed
    for w in written:
        staged_rel = w["path"]
        declared = w["content_hash"]
        staged = run / staged_rel
        if not staged.is_file():
            raise FinalizeError(f"staged file missing: {staged}")
        actual = hash_path(staged)
        if actual != declared:
            raise FinalizeError(
                f"hash mismatch for {staged_rel}: declared {declared} actual {actual}"
            )
        final_rel = final_relpath(staged_rel)
        # A contracted record staged at another record's place (the
        # human-confirmed conclusion under .staging/stages/) is refused here,
        # with or without registration, so nothing reaches a gate or the ledger
        # from the wrong place (validate.misplaced_record).
        belongs = misplaced_record(final_rel)
        if belongs is not None:
            raise FinalizeError(misplaced_message(final_rel, belongs))
        # The index role is decided in pass 3, after the renames -- too late to
        # stop. Resolve it here so an unrecognised location fails before
        # anything moves (role_for_path refuses rather than defaulting).
        if register:
            try:
                role_for_path(final_rel)
            except ValueError as e:
                raise FinalizeError(str(e)) from None
        # The type check cannot be skipped. An artifact that has a
        # schema is finalized only when a *passing* validation of these exact
        # bytes is on record. The record is written by validate.py, so what this
        # asks is whether the check ran -- not whether someone said it did, which
        # is the difference between a rule and a gate. Skipping the check costs
        # the stage.
        schema = schema_for_final_path(final_rel)
        if schema is not None and passing_record(run, actual, schema) is None:
            raise FinalizeError(
                f"no passing schema validation on record for {final_rel} "
                f"(schema {schema!r}, content {actual}). Run "
                f"'validate.py --schema {schema} --run <run-dir> {staged_rel}' "
                f"first; nothing has been moved."
            )
        # The run is write-once: plan the archiving here, where a name that
        # cannot be derived still stops the whole call with nothing moved.
        try:
            archive = plan_archive(run, final_rel, incoming_hash=declared,
                                   seq=seq, reserved=reserved)
        except PlaceError as e:
            raise FinalizeError(str(e)) from None
        if archive:
            reserved.add(archive["to"])
        plan.append((staged, run / final_rel, final_rel, declared, w.get("role"), archive))

    # The run's own check reads these files once they are in place, and what it
    # finds then is a stop. Asked here, the same finding is a file to correct.
    incoming = {}
    for staged, _, final_rel, *_ in plan:
        if final_rel.endswith(".json"):
            try:
                incoming[final_rel] = json.loads(staged.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # not a record this check reads
    from check_run_consistency import would_stop_once_finalized  # it imports manifest
    found = would_stop_once_finalized(run, incoming)
    if found:
        raise FinalizeError(
            "the run's own check would stop the run for a staged file. Nothing "
            "has been moved; correct the file, validate it and call again:\n  "
            + "\n  ".join(found))

    # pass 2: archive the superseded version, then atomic rename (os.replace is
    # atomic within a filesystem).
    finalized = []
    for staged, final, final_rel, declared, role, archive in plan:
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            apply_archive(run, archive)
        except PlaceError as e:
            raise FinalizeError(str(e)) from None
        entry = {"final": final_rel, "content_hash": declared, "role": role}
        if archive:
            entry["archived"] = archive["to"]
        os.replace(staged, final)
        finalized.append(entry)

    # pass 3: register the finalized files in the manifest's per-file index --
    # the single enforcement point keeping the index consistent across stages.
    if finalized and register:
        register_files(run, [f["final"] for f in finalized], stage=meta.get("stage"))
    return finalized


def main(argv=None):
    ap = argparse.ArgumentParser(prog="finalize.py")
    ap.add_argument("--run", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument(
        "--no-register",
        action="store_true",
        help="skip the file-index registration pass (standalone verification only)",
    )
    ap.add_argument(
        "--seq",
        type=int,
        help="archive number for a version already at a final name that no ledger "
             "entry records -- an attempt finalized before a manual-approval gate "
             "and never recorded. Use 0: no ledger entry carries it "
             "(the ledger counts from 1), so it reads 'reached no ledger entry'. "
             "Without this the call fails closed, "
             "because an archive name that cannot be derived is normally a sign "
             "the file does not belong at that path",
    )
    args = ap.parse_args(argv)

    try:
        meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"finalize: load error: {e}", file=sys.stderr)
        return 2

    try:
        finalized = finalize_staged(args.run, meta, register=not args.no_register,
                                    seq=args.seq)
    except FinalizeError as e:
        print(f"finalize: {e}", file=sys.stderr)
        return 3
    except FileNotFoundError as e:
        print(f"finalize: finalized but not indexed: {e}", file=sys.stderr)
        return 4

    print(json.dumps({"finalized": finalized}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
