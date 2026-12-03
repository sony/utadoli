#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Bring a file to its final name in the run: nothing is overwritten, and the
index stays true.

The run is write-once. A re-run keeps final names stable and moves the version
that was there aside to ``.history/seq<N>-<final-name>`` instead of deleting it
(run-and-manifest.md, Freshness), so the whole succession replays from the ledger
alone. Two writers bring files to final names: ``finalize.py``'s pass 2, and the
orchestrator's own placements (``checks/``, ``overrides/``), which never pass
through finalize. This module is the single door both use, so each moves the file
already at the final name aside before it puts the new one there.

  plan_archive / apply_archive   move the version now at a final name aside,
                        named with the ledger entry it belongs to. ``finalize.py``
                        plans in its pass 1 (so a name it cannot derive is
                        refused before anything moves) and applies in its pass 2.
  place()               the orchestrator's door for ``checks/`` and
                        ``overrides/``: archive what is there, copy the new file
                        in, and register it in the manifest's file index. One
                        call for all three is what keeps ``checks/`` written once
                        per verification run and keeps the index from missing an
                        orchestrator-output (a registration that is a separate
                        command is one someone has to remember, and can be
                        forgotten for every placement).

**This file does not retire a whole run.** Runs open in a directory of their
own, named for the moment they opened, so there is nothing to set aside before
the next one starts and nothing left beside the runs to carry with it. The
``.history/`` below is the one *inside* a run, holding superseded versions of
its files.

**Which ledger entry a superseded version belongs to.** A **stage output** takes
the seq of the last ledger entry whose ``produced`` names that final path -- the
entry that put those bytes there. An **orchestrator-output** has no producing
entry, so it takes the seq of the entry that **consumed** it: the last entry
whose recorded freshness ``inputs`` folded this file's content hash
(``checks/spdx-id-report.json`` is verification's ``spdx-id-report`` component).
When no entry folded it -- ``overrides/<stage>.json`` is not a freshness
component at all -- the path names the stage that consumes it, so the last ledger
entry for that stage is the answer. When neither answers (an optional component
this run never folded, a report placed before its consumer ever ran) the call is
refused; ``--seq`` states the number instead.

**Two things this tool will not do.** It will not lose a version: when two
versions land on one archive name (the same entry finalized a name twice, or two
files share a basename) it appends ``.2``, ``.3`` and reports the name it used,
rather than overwriting. And it will not stop a run over that. The archive name
is the final name's basename, as ``.history/`` sits at the run root.

An identical file is not a supersession: when the incoming bytes hash the same as
the file already there, nothing is archived, because the ``.history/`` copy would
carry no information. The run's ``README.md`` stays outside all of this -- it is
regenerated from the manifest by ``write_run_readme.py`` and says nothing the
manifest does not, so it is neither indexed nor archived.

CLI (the orchestrator's door; ``finalize.py`` imports the functions instead):
  ``place_in_run.py place --run DIR --dest checks/<name>.json --source PATH [--seq N]``
Output: a JSON object on stdout. Exit: 0 ok; 2 usage / load; 3 refused
(fail-closed: a seq that cannot be derived, a destination finalize owns, a source
that is the destination).

Importable: ``plan_archive(run, final_rel, incoming_hash=None, seq=None,
reserved=None) -> plan|None``, ``apply_archive(run, plan)``, ``place(...)``;
all raise ``PlaceError`` when they refuse.

Standard library only (runs with the system python3 in the container).
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_path  # noqa: E402
from manifest import load as load_manifest, register_files, role_for_path  # noqa: E402

HISTORY = ".history"
# An orchestrator-output that no freshness key folds and whose path names no
# stage: the value is the run-root artifact that points at it, whose producing
# entry is therefore the entry a superseded version belongs to. The first two
# rows are reports the final gate's record points at. The last is shown before
# it is pointed at: stage 7 conclusion's gate puts the record on screen, and the
# entry that records that gate is the one that produced the human-confirmed
# conclusion; the final gate's record points at it too, without searching again.
# The layout itself is stated once, in
# run-and-manifest.md.
POINTED_AT_BY = {"checks/run-consistency.json": "verdict-record.json",
                 "checks/screens.json": "verdict-record.json",
                 "checks/instruction-like-conclusion.json": "conclusion-result.json"}


class PlaceError(Exception):
    """A placement was refused (fail-closed; nothing has been moved)."""


def _ledger(run):
    """The run's ledger, or None when the run has no manifest at all."""
    try:
        return load_manifest(run).get("ledger", [])
    except FileNotFoundError:
        return None


def _seq_that_produced(ledger, final_rel):
    """The last ledger entry that finalized ``final_rel``, or None."""
    for e in reversed(ledger):
        if final_rel in (e.get("produced") or []):
            return e.get("seq")
    return None


def _seq_that_consumed(ledger, final_rel, content_hash):
    """The last ledger entry that used the file now at ``final_rel``, or None.

    First by content: a freshness component's value is the file's content hash,
    so the entry that folded this hash is the entry that read these bytes. That
    covers ``checks/`` (a check report is a component of the stage it is handed
    to) and needs no path-to-component-name table, which would be a second
    vocabulary able to drift from the combiner's.

    Then by path: ``overrides/<stage>.json`` is not a freshness component, but
    which stage consumes an orchestrator-output is exactly what its path says
    (run-and-manifest.md), so the stage's last entry is the one that applied it.

    Last, by what points at it: the closing consistency report is written after
    verification has already been recorded, so no freshness key can fold it
    (folding it would mean verification consumed a report about verification), and
    its path names no stage. What names it is the verdict record, so the entry that
    produced *that* is the entry this version belongs to.
    """
    for e in reversed(ledger):
        for comp in (e.get("inputs") or {}).values():
            value = comp.get("value") if isinstance(comp, dict) else comp
            if value == content_hash:
                return e.get("seq")
    if final_rel.startswith("overrides/"):
        stage = Path(final_rel).stem
        for e in reversed(ledger):
            if e.get("stage") == stage:
                return e.get("seq")
    pointer = POINTED_AT_BY.get(final_rel)
    if pointer:
        return _seq_that_produced(ledger, pointer)
    return None


def _history_target(run, seq, name, reserved):
    """Where ``name`` goes in ``.history/``, avoiding a name already taken.

    Taken means on disk or reserved by an earlier plan in the same call. The
    suffix keeps the archive lossless: overwriting here would drop exactly the
    version this tool exists to keep.
    """
    base = Path(run) / HISTORY / f"seq{seq}-{name}"
    candidate, k = base, 2
    while candidate.exists() or candidate.relative_to(run).as_posix() in (reserved or ()):
        candidate = base.with_name(f"{base.name}.{k}")
        k += 1
    return candidate


def plan_archive(run, final_rel, incoming_hash=None, seq=None, reserved=None):
    """What archiving the version now at ``final_rel`` would do; None if nothing is.

    Returns ``{"from", "to", "seq", "content_hash"}`` with both paths relative to
    the run, and moves nothing. Returns None when the final name is free or the
    incoming bytes are identical (``incoming_hash``). Raises ``PlaceError`` when a
    version is there but the ledger entry it belongs to cannot be derived --
    ``finalize.py`` calls this in its pass 1 so that refusal lands before any
    rename. ``reserved`` is the set of archive paths earlier plans in the same
    call already claimed.
    """
    run = Path(run)
    final = run / final_rel
    if not final.exists():
        return None
    if not final.is_file():
        raise PlaceError(f"{final_rel} is not a regular file, so it cannot be archived")
    existing_hash = hash_path(final)
    if incoming_hash is not None and incoming_hash == existing_hash:
        return None  # identical bytes supersede nothing

    if seq is None:
        try:
            role = role_for_path(final_rel)
        except ValueError as e:
            raise PlaceError(str(e)) from None
        ledger = _ledger(run)
        if ledger is None:
            raise PlaceError(
                f"{final_rel} already holds a version but the run has no manifest: "
                "the archive name comes from the ledger, so there is nothing to "
                "derive it from (init the manifest, or state --seq)")
        if role == "orchestrator-output":
            seq = _seq_that_consumed(ledger, final_rel, existing_hash)
            missing = "no ledger entry folded its content hash into a freshness key"
            if final_rel.startswith("overrides/"):
                missing += (f", and no entry ran the stage its path names "
                            f"({Path(final_rel).stem})")
            if final_rel in POINTED_AT_BY:
                missing += (f", and no entry produced {POINTED_AT_BY[final_rel]}, which is "
                            f"what points at this file")
            missing += ", so nothing recorded using this version"
        else:
            seq = _seq_that_produced(ledger, final_rel)
            missing = f"no ledger entry records {final_rel} in its produced list"
        if seq is None:
            raise PlaceError(
                f"cannot derive the archive seq for {final_rel}: {missing}. "
                "State it with --seq if the version being set aside does belong "
                "to an entry; otherwise the file is not part of this run's record "
                "and does not belong at this path.")

    target = _history_target(run, seq, Path(final_rel).name, reserved)
    return {
        "from": final_rel,
        "to": target.relative_to(run).as_posix(),
        "seq": seq,
        "content_hash": existing_hash,
    }


def apply_archive(run, plan):
    """Carry out a plan from ``plan_archive`` (a no-op for None). Returns the plan."""
    if plan is None:
        return None
    run = Path(run)
    target = run / plan["to"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise PlaceError(
            f"{plan['to']} appeared after it was planned: refusing to overwrite an "
            "archived version")
    os.replace(run / plan["from"], target)
    return plan


def place(run, dest_rel, source, seq=None):
    """Put one of the orchestrator's own files into the run.

    Archives whatever is at ``dest_rel``, copies ``source`` there, and registers
    it in the manifest's file index. Restricted to ``orchestrator-output``
    locations on purpose: a stage output reaches its final name through
    ``finalize.py``, which verifies the hash the stage declared and records the
    ledger entry, and a door that skipped both would be a way around the run's
    contract rather than a convenience.
    """
    run = Path(run).resolve()
    src = Path(source).resolve()
    dest = (run / dest_rel).resolve()
    try:
        dest.relative_to(run)
    except ValueError:
        raise PlaceError(f"destination {dest_rel!r} is outside the run") from None
    try:
        role = role_for_path(dest_rel)
    except ValueError as e:
        raise PlaceError(str(e)) from None
    if role != "orchestrator-output":
        raise PlaceError(
            f"{dest_rel} is not one of the orchestrator's own locations (its role "
            f"is {role!r}): a stage output reaches its final name through "
            "finalize.py, which re-hashes it against the hash the stage declared "
            "and records the ledger entry. Place checks/ and overrides/ only.")
    if not src.is_file():
        raise PlaceError(f"source is not a file: {source}")
    if src == dest:
        raise PlaceError(
            f"the source is the destination ({dest_rel}): write the report to "
            "<run>/.side/stage-meta/ first and place it from there -- "
            "placing a file over itself would archive the very version being placed.")

    incoming = hash_path(src)
    plan = plan_archive(run, dest_rel, incoming_hash=incoming, seq=seq)
    # Copy first, to a temporary name beside the destination, and only then
    # archive and swap it in (the same order manifest.json is rewritten in). The
    # other order leaves the run with nothing at the final name if the copy fails
    # after the version that was there has already been moved away.
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.copyfile(src, tmp)
    try:
        apply_archive(run, plan)
    except PlaceError:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, dest)
    indexed = register_files(run, [dest_rel])
    return {
        "placed": dest_rel,
        "content_hash": incoming,
        "role": role,
        "archived": plan,
        "files_indexed": indexed,
    }


def cmd_place(args):
    result = place(args.run, args.dest, args.source, seq=args.seq)
    print(json.dumps(result, ensure_ascii=False))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="place_in_run.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("place", help="put a checks/ or overrides/ file into the run")
    p.add_argument("--run", required=True)
    p.add_argument("--dest", required=True,
                   help="the final path inside the run (checks/<name>.json, overrides/<stage>.json)")
    p.add_argument("--source", required=True,
                   help="the file to place, normally from <run>/.side/stage-meta/")
    p.add_argument("--seq", type=int,
                   help="the ledger entry the superseded version belongs to, when "
                        "the ledger cannot say")
    p.set_defaults(func=cmd_place)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except PlaceError as e:
        print(f"place_in_run: {e}", file=sys.stderr)
        return 3
    except (FileNotFoundError, ValueError) as e:
        print(f"place_in_run: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
