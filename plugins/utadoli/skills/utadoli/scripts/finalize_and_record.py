#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Finalize a stage's staged output and record its ledger entry in one call.

This is the orchestrator's post-stage glue, made a tool. After a stage subagent
returns its result-meta, three steps follow -- ``finalize.py`` (re-hash + atomic
rename + index), build the ledger entry (the result-meta minus
``written``/``schema_version``, plus ``produced`` and ``gate``), then
``manifest.py append-ledger``. Copying values by hand between the steps invites
errors, so this tool does all three from the result-meta plus the gate
decision:

  1. finalize the staged files (``finalize.py``'s ``finalize_staged`` -- the
     same code path, so the finalize rule is defined once); a hash mismatch or a
     missing staged file fails closed and finalizes nothing.
  2. build the ledger entry: carry ``stage``, ``outcome``, ``completeness``,
     ``markers``, ``inputs_hash``, ``inputs`` (when present), and
     ``exception_count`` from the result-meta; set ``produced`` to the finalized
     final paths; attach the ``gate``. ``inputs`` is the freshness key's
     components, recorded so check_run_consistency's I5 can
     recompute-and-verify; ``tool_versions`` is not carried (versions live
     in ``inputs`` as kind=tool-version).
  3. append it (``manifest.py``'s ``append_ledger_entry`` -- the same
     append-only path; ``seq`` is assigned there).

It does NOT run the gate or decide anything a person decides: a manual-approval
gate's decision, who gave it, and how each item was disposed of are an input
(gate judgement is never mechanized). An auto-advance gate's kind and decision
are nobody's judgement -- they follow from the stage and its result -- so this
tool fills them in, and refuses a given value that says otherwise.

**At a manual-approval gate the three steps cannot run as one call**, because the
decision the entry has to carry does not exist until the gate has been held, and
the gate shows the *finalized* file (a staged path stops existing, so a person
who approved one could not open it again -- gates.md, Showing the evidence). The
order there is finalize -> gate -> append, and ``--already-finalized`` is the
second half of it: step 1 is skipped, the finalized list comes from
the ``finalize.py`` call that ran before the gate, and steps 2 and 3 run as
usual. Assembling that entry by hand instead -- an eleven-field entry at each
manual-approval gate -- is what this tool exists to stop. Being two calls also
opens a window the fused call does not have (the gate sits between them), so
this half **re-hashes every finalized file** and fails closed if the bytes
moved: the ledger then records what the person approved, not what happens to be
on disk afterwards.

The gate object comes from ``--gate FILE`` (a JSON object) and/or the inline
``--gate-kind`` / ``--gate-decision`` (inline wins on a clash). ``kind`` may be
left out everywhere, and an auto-advance stage needs no gate at all unless it
carries exceptions; its gate file then holds ``carried_exceptions`` alone. A
manual-approval entry needs the person's ``decision``, and has to carry what the gate
showed (``displayed``), which only a gate file or ``--gate-from-seq`` brings,
and without it the call is refused at the door. ``--gate-from-seq N`` records the
same gate as ledger entry N again after the stage was re-run (``gate_from_seq``):
the person's answer comes inline, everything else they were shown and decided
comes from entry N, so nothing is copied by hand. ``kind`` is the gate-kind
identifier (``manual-approval`` / ``auto-advance``; schemas/v1/manifest.json).
``--sent-back-to STAGE`` goes with ``--gate-decision sent-back``: the person
answered with a choice that sends the run back, and the entry names the stage
it goes again from (``manifest.check_send_back``; gates.md, send-back).

CLI: ``finalize_and_record.py --run DIR --meta META.json
        [--gate GATE.json | --gate-from-seq N --gate-decision D]
        [--gate-kind K] [--gate-decision D] [--sent-back-to STAGE] [--no-register]
        [--also-produced PATH ...] [--started-at ISO8601]
        [--already-finalized FINALIZED.json]``
Output: ``{"seq","produced","gate","finalized"}`` on stdout.
Exit: 0 ok; 2 usage / load / missing required field, an ``exception_count``
that disagrees with the gate's ``carried_exceptions``, a dispatcher's, scan's or
trace's result-meta that does not go with its record, or any refusal the ledger's
append would give -- a gate that is not one the stage can record, an entry the
run's consistency check would stop the run for, the whole manifest checked
against the schema with the entry in it (all checked before anything is finalized or written, so the run is
left as it was); 3 finalize hash mismatch or
missing staged file, or an ``--already-finalized`` file whose bytes moved
(fail-closed); 4 finalized but not recorded: the manifest is missing, or (fused
form) the append refused after the move -- the finalized list is then on stdout,
to record with ``--already-finalized`` once the cause is fixed.

Standard library only (runs with the system python3 in the container).
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from finalize import FinalizeError, final_relpath, finalize_staged  # noqa: E402
from hash import hash_path  # noqa: E402
from manifest import (  # noqa: E402
    append_ledger_entry, auto_decision, check_exception_count, check_gate_enums,
    check_ledger_entry, check_produced_places, check_send_back, gate_kind, now_iso,
)

# Ledger-entry fields carried straight from the result-meta (run-and-manifest.md).
# inputs is the freshness key's components, recorded so the ledger holds them
# and check_run_consistency's I5 can recompute combine({name: value}) and verify
# it equals inputs_hash; combine_inputs_hash.py emits {inputs_hash, inputs}
# together, and I5 refuses a ledger entry without them. Tool versions live in
# inputs (kind=tool-version), so the ledger has no separate field for them.
_CARRY_REQUIRED = ["stage", "outcome", "completeness", "markers", "inputs_hash", "exception_count"]
_CARRY_OPTIONAL = ["inputs"]


def build_ledger_entry(meta, finalized, gate, also_produced=()):
    """Assemble a ledger entry from the result-meta, finalized files, and gate.

    ``produced`` replaces the staged ``written`` with the finalized final paths;
    ``schema_version`` and ``written`` are dropped (they belong to the
    result-meta, not the ledger). ``seq`` is assigned by append_ledger_entry.

    ``also_produced`` names files the stage wrote straight to the run root, so
    they never staged and ``finalize.py`` never saw them. The one case is the
    incorporation re-run: material trees are written directly (delegation.md,
    "Two trees are the exception") because listing an extracted source file by
    file is what that rule exists to avoid -- but an incorporation is a handful
    of files, not a tree, and the ledger is the only place saying which ones it
    folded in. Without this the entry would produce nothing at all, and a reader
    could not tell what that pass did.
    """
    missing = [k for k in _CARRY_REQUIRED if k not in meta]
    if missing:
        raise ValueError(f"result-meta missing required field(s): {', '.join(missing)}")
    entry = {k: meta[k] for k in _CARRY_REQUIRED}
    for k in _CARRY_OPTIONAL:
        if k in meta:
            entry[k] = meta[k]
    produced = [f["final"] for f in finalized]
    for path in also_produced:
        if path not in produced:
            produced.append(path)
    entry["produced"] = produced
    entry["gate"] = gate
    return entry


class UsageError(Exception):
    """An argument this tool cannot work from: an unreadable file, or a file whose
    shape is not the one the flag names. Reported at the door and exits 2, the
    code this tool's contract gives usage and load errors -- raising ``SystemExit``
    with a message instead would exit 1, which is the code for "a check fired"."""


def load_already_finalized(run, path):
    """Return ``finalize.py``'s finalized list, re-hashed against the run.

    The second half of a manual-approval stage is handed the list the
    pre-gate ``finalize.py`` printed, instead of finalizing anything itself. That
    list is a claim about files that were moved into place before the gate, and
    the gate is a real interval -- long enough for an editor to be opened. So
    every entry is re-hashed here: a file that is gone, or whose bytes are not
    the ones the gate displayed, raises ``FinalizeError`` and nothing is
    appended. Accepts either the whole ``{"finalized": [...]}`` object or the
    bare list inside it.
    """
    try:
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise UsageError(f"--already-finalized load error: {e}")
    finalized = loaded.get("finalized") if isinstance(loaded, dict) else loaded
    if not isinstance(finalized, list) or not finalized:
        raise UsageError(
            "--already-finalized needs finalize.py's output "
            "-- {\"finalized\": [{\"final\", \"content_hash\", ...}, ...]} or that "
            "list on its own, and it must not be empty"
        )
    for f in finalized:
        if not isinstance(f, dict) or "final" not in f or "content_hash" not in f:
            raise UsageError(
                f"--already-finalized entry needs final and content_hash: {f!r}"
            )
        final = Path(run) / f["final"]
        if not final.is_file():
            raise FinalizeError(
                f"already-finalized file is not there: {f['final']} "
                f"(finalize.py ran before the gate; the run has moved since)"
            )
        actual = hash_path(final)
        if actual != f["content_hash"]:
            raise FinalizeError(
                f"already-finalized file changed after the gate: {f['final']} "
                f"is {actual}, the gate saw {f['content_hash']}"
            )
    return finalized


# The gate fields carried from an earlier entry by --gate-from-seq: what the
# person was shown, who they are, and how each carried item was disposed of.
# Not "decision" (the person answers again, inline) and not "at" (when this
# answer was recorded is now).
_GATE_FROM_SEQ_KEEP = ("kind", "by", "carried_exceptions", "resolutions", "displayed")


def gate_from_seq(run, seq, stage):
    """The gate of ledger entry ``seq``, for recording the same gate again.

    The case is a stage re-run after a stop (a fixed version re-made what an
    entry recorded wrong, I7's shape): the person is asked again and answers
    the same gate, and the entry has to carry what the earlier one carried.
    Copying those lines by hand into a gate file is where a transcription slip
    gets into the append-only ledger, and only I8 and I9 would see it later.
    What is copied is checked as any gate is: ``check_exception_count`` against
    this stage's list, and the displayed evidence against the files now
    (``append_ledger_entry``), so a re-run that changed what was shown is refused
    rather than recorded as approved.
    """
    try:
        doc = json.loads((Path(run) / "manifest.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise UsageError(f"--gate-from-seq needs the run's manifest: {e}")
    entry = next((e for e in doc.get("ledger") or [] if e.get("seq") == seq), None)
    if entry is None:
        raise UsageError(f"--gate-from-seq {seq}: the ledger has no entry {seq}")
    if entry.get("stage") != stage:
        raise UsageError(
            f"--gate-from-seq {seq}: entry {seq} records stage "
            f"{entry.get('stage')!r}, not {stage!r}; only the same stage's gate "
            f"can be recorded again")
    earlier = entry.get("gate") or {}
    if earlier.get("kind") != "manual-approval":
        raise UsageError(
            f"--gate-from-seq {seq}: entry {seq}'s gate is "
            f"{earlier.get('kind')!r}; only a manual-approval gate carries a "
            f"person's answer to record again")
    return {k: earlier[k] for k in _GATE_FROM_SEQ_KEEP if k in earlier}


# What the dispatcher's record can say with nothing left unread.
_DISPATCHER_COMPLETE = ("extracted", "no-declaration", "no-manifest")


def staged_record(run, stage):
    """The stage's own record as staged, or None when it is not there (finalize
    names a missing file itself) or cannot be read (its format check does)."""
    try:
        record = json.loads((Path(run) / ".staging" / "stages" / f"{stage}-result.json")
                            .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def check_scan_and_trace_meta(run, meta):
    """The scan's and the trace's ``completeness`` against their own records.

    The scan left something out exactly when a file's ``scan_status`` is not
    ``scanned``. A trace whose record traced every file it lists, with no
    involved file it could not secure, left nothing out but a unit that has no
    line in the record; a marker then names that unit. When the record itself
    shows something left, which of it matters is the stage's to say.
    """
    stage = meta.get("stage")
    if stage not in ("scan", "trace") or meta.get("outcome") != "success":
        return
    record = staged_record(run, stage)
    if record is None:
        return
    if stage == "scan":
        left = [f for f in record.get("scanned_files") or []
                if isinstance(f, dict) and f.get("scan_status", "scanned") != "scanned"]
        want = "partial" if left else "complete"
        why = (f"{len(left)} file(s) have a scan_status other than scanned"
               if left else "every file's scan_status is scanned")
    else:
        whole = record.get("trace_status") in ("traced", "no-build") and not any(
            not b.get("traced") or b.get("unsecured_involved_files")
            for b in record.get("binaries") or [] if isinstance(b, dict))
        listed = {b.get("path") for b in record.get("binaries") or []
                  if isinstance(b, dict)}
        unlisted = [m for m in meta.get("markers") or [] if isinstance(m, str)
                    and m.startswith("untraced:") and m.partition(":")[2] not in listed]
        if not whole or unlisted:
            return
        want, why = "complete", ("every file it lists is traced and secured; a unit "
                                 "with no line in it is named by a marker "
                                 "untraced:<the unit>")
    if meta.get("completeness") != want:
        raise ValueError(
            f"the {stage}'s record says completeness {want!r} ({why}), and the "
            f"result-meta says {meta.get('completeness')!r}. Correct completeness "
            f"and markers in the result-meta and call again. Nothing was moved")


def check_dispatcher_meta(run, meta):
    """The dispatcher's ``completeness`` and ``markers`` against its own record.

    Both follow from the record's ``extraction.status``, and a role copies them
    into the result-meta. A copy that says otherwise would stand in the ledger as
    a manifest left unread where there is none, or the other way round.
    """
    if meta.get("stage") != "dispatcher" or meta.get("outcome") != "success":
        return
    record = Path(run) / ".staging" / "stages" / "dispatcher-result.json"
    if not record.is_file():
        return  # finalize names a missing file itself
    try:
        status = json.loads(record.read_text(encoding="utf-8"))["extraction"]["status"]
    except (KeyError, TypeError):
        raise ValueError("the dispatcher's staged record has no extraction.status") from None
    whole = status in _DISPATCHER_COMPLETE
    want = {"completeness": "complete" if whole else "partial",
            "markers": [] if whole else [f"extraction.status:{status}"]}
    if any(meta.get(k) != v for k, v in want.items()):
        raise ValueError(
            f"the dispatcher's record says extraction.status {status}, and the "
            f"result-meta does not go with it. Put these two values in the "
            f"result-meta and call again: {json.dumps(want)}")


def resolve_gate(args, stage=None, outcome=None, exception_count=None):
    gate = {}
    if args.gate_from_seq is not None:
        if args.gate:
            raise UsageError("--gate-from-seq and --gate are two sources for one "
                             "gate; give one")
        if args.gate_decision is None:
            raise UsageError(
                "--gate-from-seq needs --gate-decision: the person answers the "
                "gate again, and that answer is not copied")
        gate = gate_from_seq(args.run, args.gate_from_seq, stage)
        gate["at"] = now_iso()
    if args.gate:
        try:
            gate = json.loads(Path(args.gate).read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            raise UsageError(f"--gate load error: {e}")
        if not isinstance(gate, dict):
            raise UsageError("--gate must be a JSON object")
        gate = dict(gate)
    if args.gate_kind is not None:
        gate["kind"] = args.gate_kind
    if args.gate_decision is not None:
        gate["decision"] = args.gate_decision
    if args.sent_back_to is not None:
        gate["sent_back_to"] = args.sent_back_to
    # What follows from the stage is not asked of the caller: every gate's kind,
    # and an auto-advance gate's decision. A value that is given is checked
    # against the same rule, not overwritten (manifest.check_gate_of_stage).
    gate.setdefault("kind", gate_kind(stage))
    if gate_kind(stage) == "auto-advance":
        if not exception_count:
            gate.setdefault("carried_exceptions", [])
        gate.setdefault("decision", auto_decision(outcome, gate.get("carried_exceptions")))
    if gate_kind(stage) != gate["kind"]:
        raise UsageError(f"stage {stage!r} has the gate kind {gate_kind(stage)!r}, "
                         f"not {gate.get('kind')!r}; leave the kind out")
    if gate["kind"] == "manual-approval" and outcome == "failure" \
            and "displayed" not in gate:
        raise UsageError(
            f"stage {stage!r} asks a person, and a result that failed before the "
            f"gate was held has no person's answer to record, so it gets no ledger "
            f"entry (delegation.md, Failure and degradation)")
    if "decision" not in gate:
        raise UsageError(
            f"stage {stage!r} asks a person, so its gate needs the decision the "
            f"person's answer gives (in --gate FILE, or --gate-decision)"
        )
    if gate.get("kind") == "manual-approval" and "displayed" not in gate:
        # The schema requires it of a manual-approval entry, and the inline
        # flags cannot carry it -- so --gate-kind manual-approval on its own can
        # never be recorded. Said here, by name, before anything is checked or
        # moved.
        raise UsageError(
            "a manual-approval gate's entry carries what the gate showed "
            "(displayed), which --gate-kind/--gate-decision cannot give. Write "
            "the gate -- kind, decision, by, at, displayed, and any "
            "carried_exceptions and resolutions -- to a file and pass --gate FILE, "
            "or pass --gate-from-seq N to record the same gate as entry N again. "
            "Nothing was finalized or written."
        )
    return gate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="finalize_and_record.py")
    ap.add_argument("--run", required=True)
    ap.add_argument("--meta", required=True, help="the stage's result-meta JSON")
    ap.add_argument("--gate", help="gate object as a JSON file (kind, decision, by, ...)")
    ap.add_argument("--gate-kind", help="gate kind (inline; wins over --gate)")
    ap.add_argument("--gate-decision", help="gate decision (inline; wins over --gate)")
    ap.add_argument("--sent-back-to", metavar="STAGE",
                    help="with --gate-decision sent-back: the stage the person sent "
                         "the run back to (this gate's own stage or one before it)")
    ap.add_argument("--gate-from-seq", type=int, metavar="N",
                    help="record the same gate as ledger entry N again, after the "
                         "stage was re-run: carries kind, by, carried_exceptions, "
                         "resolutions and displayed from entry N; needs "
                         "--gate-decision (the person's answer now); at is now")
    ap.add_argument("--no-register", action="store_true",
                    help="skip the file-index registration pass (standalone verification only)")
    ap.add_argument("--also-produced", action="append", default=[], metavar="PATH",
                    help="a run-relative path the stage wrote straight to the run "
                         "root, to record in produced alongside the finalized "
                         "files (the incorporation re-run's folded-in material; "
                         "repeatable)")
    ap.add_argument("--started-at", metavar="ISO8601",
                    help="when this stage began, taken at the stage's entrance "
                         "(date -u +%%Y-%%m-%%dT%%H:%%M:%%SZ). Only the caller was "
                         "there then; ended_at is taken here. Without it the time "
                         "inside a stage cannot be told from the time between "
                         "stages")
    ap.add_argument("--already-finalized", metavar="FILE",
                    help="finalize.py's output from before a manual-approval gate: "
                         "record only, finalizing nothing. Every listed "
                         "file is re-hashed first, so bytes that moved during the "
                         "gate fail closed")
    args = ap.parse_args(argv)

    if args.already_finalized and args.no_register:
        # Registration happened in the pre-gate finalize.py call, so the flag
        # could only be a no-op here -- and a no-op flag reads as if it did
        # something.
        print("finalize_and_record: --no-register has no meaning with "
              "--already-finalized (the pre-gate finalize.py already registered "
              "the files)", file=sys.stderr)
        return 2

    if args.started_at is not None:
        # The schema says format: date-time, but most validators treat format as
        # an annotation, so the value is checked at the door instead -- a stage's
        # field is contracted down to the kind of value it carries.
        try:
            if datetime.fromisoformat(
                    args.started_at.replace("Z", "+00:00")).tzinfo is None:
                raise ValueError("no offset")
        except ValueError:
            print(f"finalize_and_record: --started-at is not an ISO 8601 "
                  f"date-time with its offset (YYYY-MM-DDThh:mm:ssZ): "
                  f"{args.started_at!r}", file=sys.stderr)
            return 2

    also_produced = []
    for path in args.also_produced:
        if Path(path).is_absolute() or ".." in Path(path).parts:
            print(f"finalize_and_record: --also-produced must be run-relative and "
                  f"stay inside the run: {path!r}", file=sys.stderr)
            return 2
        if not (Path(args.run) / path).is_file():
            print(f"finalize_and_record: --also-produced names a file that is not "
                  f"there: {path!r}", file=sys.stderr)
            return 2
        also_produced.append(Path(path).as_posix())

    try:
        meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"finalize_and_record: --meta load error: {e}", file=sys.stderr)
        return 2

    try:
        if not isinstance(meta, dict):
            raise UsageError("--meta must be a JSON object")
        gate = resolve_gate(args, stage=meta.get("stage"),
                            outcome=meta.get("outcome"),
                            exception_count=meta.get("exception_count"))
    except UsageError as e:
        print(f"finalize_and_record: {e}", file=sys.stderr)
        return 2

    # Check the gate against the schema enums before finalize_staged moves the
    # staged files out of .staging/ (os.replace). append_ledger_entry checks the
    # same thing at the write boundary, but doing it here too means a bad gate
    # (e.g. the retired "advanced") fails closed before anything is
    # finalized -- so a re-run after fixing the gate finds its staged files intact.
    # The count is checked here for the same reason: the result-meta's
    # exception_count against the list the gate carries. Caught after the
    # append it is a stop, since the ledger cannot take it back.
    try:
        check_gate_enums(gate)
        check_send_back(gate, meta.get("stage"))
        check_exception_count(meta.get("exception_count"), gate)
        check_produced_places(also_produced)
        check_dispatcher_meta(args.run, meta)
        check_scan_and_trace_meta(args.run, meta)
    except ValueError as e:
        print(f"finalize_and_record: {e}", file=sys.stderr)
        return 2

    # The list the post-gate half is handed is only read and re-hashed, so it is
    # loaded before the entry is checked; the fused form's list exists only once
    # finalize_staged has moved the files, so its entry is checked with the final
    # names the move will give them.
    try:
        if args.already_finalized:
            finalized = load_already_finalized(args.run, args.already_finalized)
        else:
            finalized = None
    except UsageError as e:
        print(f"finalize_and_record: {e}", file=sys.stderr)
        return 2
    except FinalizeError as e:
        print(f"finalize_and_record: {e}", file=sys.stderr)
        return 3

    # Every check the append runs, run here before anything is moved or written:
    # the entry's fields, the places it names, and the whole manifest against the
    # schema. A refusal is the caller's to fix (exit 2) and leaves the run as it
    # was -- the staged files still staged, the ledger untouched. Refused only at
    # the append, it would arrive after the move, as an exception the tool did
    # not catch (exit 70), which the run reads as the tool falling over.
    try:
        planned = finalized if finalized is not None else planned_finalized(meta)
        # A pre-gate finalize.py refuses a misplaced record itself; the list
        # handed back after the gate is checked again, at the door that
        # reports it rather than inside the append.
        check_produced_places([f["final"] for f in planned])
        entry = stamp_times(build_ledger_entry(meta, planned, gate, also_produced),
                            args.started_at)
        # The grounds a gate showed are checked here only when they are already
        # in place; in the fused form the append checks them after the move.
        check_ledger_entry(args.run, entry,
                           displayed_evidence=finalized is not None)
    except FileNotFoundError as e:
        print(f"finalize_and_record: the run's manifest is missing: {e}",
              file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"finalize_and_record: {e}", file=sys.stderr)
        return 2

    if finalized is None:
        try:
            finalized = finalize_staged(args.run, meta, register=not args.no_register)
        except FinalizeError as e:
            print(f"finalize_and_record: {e}", file=sys.stderr)
            return 3
        except FileNotFoundError as e:
            print(f"finalize_and_record: finalized but not indexed: {e}", file=sys.stderr)
            return 4
        entry = stamp_times(build_ledger_entry(meta, finalized, gate, also_produced),
                            args.started_at)

    if not args.started_at:
        # Not an error -- a run without it is still valid. But saying nothing
        # would leave a half-measured stage looking measured.
        print("finalize_and_record: note -- no --started-at, so this entry says "
              "only when it ended. The time spent inside the stage cannot be "
              "separated from the time between stages.",
              file=sys.stderr)

    try:
        seq = append_ledger_entry(args.run, entry)
    except ValueError as e:
        # The checks above passed, so what refused here is what can change
        # between them and the append: the run's kept places, or (fused form)
        # the grounds the gate showed, now in place.
        if args.already_finalized:
            print(f"finalize_and_record: {e}", file=sys.stderr)
            return 2
        # The fused form has moved the files: say so, and hand back the list so
        # the entry can be recorded with --already-finalized once the cause is
        # fixed, instead of finalizing again.
        print(json.dumps({"finalized": finalized}, ensure_ascii=False))
        print(f"finalize_and_record: finalized but not recorded -- the files "
              f"are at their final names and no ledger entry names them. Fix "
              f"what is below, then record with --already-finalized, giving "
              f"it the JSON on stdout:\n{e}", file=sys.stderr)
        return 4
    print(json.dumps(
        {"seq": seq, "produced": entry["produced"], "gate": gate, "finalized": finalized},
        ensure_ascii=False,
    ))
    return 0


def planned_finalized(meta):
    """The finalized list the fused form's move will produce, before it moves.

    Only ``final`` is filled in -- the field the entry's ``produced`` is built
    from. Whether each staged file is there and holds the declared bytes is
    finalize_staged's to check, and it checks before moving anything.
    """
    planned = []
    for w in meta.get("written") or []:
        if not isinstance(w, dict) or "path" not in w:
            raise ValueError(f"result-meta written entry needs a path: {w!r}")
        planned.append({"final": final_relpath(w["path"])})
    return planned


def stamp_times(entry, started_at):
    """When the stage ran, on the entry.

    ended_at is taken here rather than declared, because this tool knows it for
    certain; started_at can only come from the caller, who was there when the
    stage began. Both stay out of build_ledger_entry so that assembling an entry
    remains a pure function.
    """
    if started_at:
        entry["started_at"] = started_at
    entry["ended_at"] = now_iso()
    return entry


if __name__ == "__main__":
    sys.exit(main())
