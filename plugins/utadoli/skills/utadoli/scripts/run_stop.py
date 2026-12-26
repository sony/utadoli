#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Record that a run stopped, say whether it may go on, and record that it went on.

**Why the run keeps this at all.** Without it a check that stopped the run would
leave nothing in the run: the screen says it, the session ends, and the next
session opens on a manifest whose last ledger entry looks like any stage half-way
through. Nothing would tell that session that the run had stopped, for what, or
whether the version installed is the one that stopped it -- so it would either
re-run the stage on the same version and stop again, or carry on past a check
that had never passed. So the stop is recorded, and the same screen is shown again when
the run is resumed on a version that has not been fixed.

**Where: ``manifest.json``'s ``stops``, append-only.** Two kinds of entry, in the
order they happened: ``stopped`` (one per check that failed) and ``resolved``
(naming the stop it settles). Nothing is rewritten -- a stop that was settled is
still a stop that happened, and a reader asking "did this run ever stop?" must get
the same answer after it went on as before. The ledger is the wrong place: a
ledger entry is one stage execution and needs a gate decision, and a check that
stopped a stage before any person saw it has no honest decision value
(SKILL.md, step 5).

Subcommands:

  record   --run R --after STAGE (--verification RESULT | --declared-vs-built REPORT
                                   | --consistency REPORT | --spdx-ids REPORT
                                   | --names)
           Append one ``stopped`` entry per blocking check in the report (and
           per check the tool decides that came out needs-review, which no
           person can settle: an error in the tool's output, said on stderr). The
           report is read, not retyped: the check, how many things it found and
           the first of them, and the file they were found in, all come from it.
           A check already open with the same finding is not recorded twice
           (a resumed session that re-ran it on the same version found the same
           thing). Prints the entries' numbers. Exit 0 recorded (or already
           open), 1 nothing in the report blocks, 3 a check this tool does not
           know the cause of (``stop_causes.CATALOG``) -- nothing written.
           ``--consistency`` reads ``check_run_consistency.py``'s report: the
           stage-end checks under its ``S`` entry, which are stage 10's checks
           run at trace's or report's end, and one stop per invariant (I1...)
           that has violations. An invariant's stop names the stage
           that wrote what it found wrong only when every violation says it
           (``stop_causes.invariant_made_by``); otherwise the entry holds no
           ``made_by`` and records instead the skill hash of every stage up to
           ``--after`` (``skills``), so that a fixed version can say where to
           re-run from when it arrives.
           ``--spdx-ids`` reads ``check_spdx_ids.py``'s report over the output
           of the stage named by ``--after`` (interpretation, aggregation,
           conclusion, assessment); a blocked expression in
           ``conclusion-result.json`` is a name a person answered and is refused
           with exit 3: it is asked again inside the conclusion gate, which
           checks each name as it is given (``check_concluded_names.py``),
           never recorded as a stop.
           ``--names`` reads the record ``check_names.py`` left for the stage
           named by ``--after`` (source or trace). The names themselves never
           enter the manifest (they reach the person's screen and no
           model); the entry holds the count, where the first came from and
           which kinds it matched, and points at the record by path and hash.

  record   --run R --after STAGE --failed-call --tool T --exit N [--target F]
           Append one ``stopped`` entry for a call that ended a way the run
           cannot go past (``stop_causes.failed_call_key``): a script that fell
           over (70), run.sh refusing on the machine's account (69), the
           preflight.py refusing the image (2, 3), the signing screen's tool not
           building it (1), validate.py refusing a record a stage's tool wrote
           (1, with ``--target`` the record checked). ``T`` is the script, or
           run.sh, by its path inside the plugin or an absolute one. There is
           no report to read, so the entry holds ``call`` instead of ``found``
           and ``report``: the tool by its path inside the plugin, the ending,
           the content hash of each plugin file a fixed version would change
           (the tool, and for a format refusal the record's schema), and the
           record checked. Exit 1 = the ending is not a stop (a mistyped call,
           a misplaced record, a record the model writes), or the run has no
           manifest yet (preflight.py before the run opened) -- nothing written.

  status   --run R
           The stops still open, and the files a signature left not yet
           deliverable (``event``: ``stopped`` or ``withheld``), and for each
           whether the run may go on now. Prints JSON. Exit 0 = nothing open;
           4 = at least one still holds (put the same screen up again -- the
           stop screen, or for withheld files the signed-open one -- and do not
           run anything); 5 = every one can now go on (each names the stage to
           re-run from, or says ``kept_as_made``: a failed call's stage that
           was made after the call failed, so nothing is re-made for it).

  resolve  --run R --stop N --how (re-run|closed)
           Append a ``resolved`` entry. ``re-run`` after the stage named by
           ``status`` re-ran and the check passed; ``closed`` when the person
           decided not to go on (for withheld files: to close the run with them
           still not deliverable). Exit 0, or 1 when N is not open.

  withhold --run R
           After every verdict of stage 10. Settles each withheld
           file still open with ``re-decided`` -- the verdict just given is over
           a new result -- and, when the verdict is ``signed``, appends one
           ``withheld`` entry per file in the attestation record's
           ``not_yet_deliverable``, copied from it. Exit 0 = nothing withheld,
           so the run closes; 6 = the run stays open for a fixed version.

**What "may go on" means, by cause** (``stop_causes``):

  tool-output   the content hash of the skill that made what the check saw
                (``combine_inputs_hash.skill_hash``), now, differs from the one
                recorded at the stop: a different version is installed, so
                re-running from that stage can come out differently. The same
                hash = the same version = the same stop. When the stop does not
                name that stage, any stage up to ``after`` whose skill hash
                differs will do, and the run re-runs from the earliest of them.
                A failed call's stop also goes on when any file its ``call``
                hashed differs now: the orchestrator's scripts, run.sh and the
                schemas are in no stage's skill hash, so a version that fixed
                only them would otherwise read as the one that stopped.
  declaration   ``distribution-scope.yaml``'s content hash differs from the one
                recorded: the person changed the declaration, so the run goes
                back to the scope gate to have it confirmed.
  environment   nothing in the run can say the machine was fixed, so it may
                always be tried again.

**Where a run that goes on starts.** From the stage the stop names
(``made_by``), with one exception: a failed call's stop whose stage was made
after the call failed is kept as made, and the run goes on from where it
stopped (``keeps_as_made``). Which of the two is read by the same measure
the freshness check reads (``manifest.made_after_failed_call``), so the stop's
screens and the stages the run then re-makes agree. When the call failed is
read from the line the tool wrote for it in the working tree; where that is
not known, the stage is made again.

**Exactly what this cannot tell.** A version whose only change is outside the
stage's skill (the schemas, ``glossary.md``, the orchestrator's ``references/``)
reads as "the same version" here, because the freshness key does not fold those
either (it folds each stage's skill into that stage's key, nothing more). That
is the same answer the freshness key gives, which is what matters: a version this tool calls fixed is one the freshness key will
re-run.

Validated against ``schemas/v1/manifest.json`` before the write, through
``manifest.py``'s own door, so a refused entry leaves the run untouched.
Stdlib only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_names  # noqa: E402
import manifest  # noqa: E402
import stop_causes  # noqa: E402
from check_reports import read_report  # noqa: E402  (a check's report, read one way)
from combine_inputs_hash import skill_hash  # noqa: E402
from hash import hash_file_hex  # noqa: E402

SCOPE_FILE = "distribution-scope.yaml"
ATTESTATION = "attestation-record.json"
VERDICT = "verdict-record.json"

# A check id is ``<stage>:<location>:<family>/<kind>`` (exception_id.py); the
# catalog key keeps the stage and the family/kind, which stay the same across
# the units one check is run over.
_CHECK_ID = re.compile(r"^(?P<stage>[a-z]+):(?P<location>.+):(?P<kind>[a-z0-9.-]+/[^:]+)$")
# The last bracketed part of a location, which is the file it names
# (``installations[<entry>][<path>]``, ``<field>[<name>].files[<path>]``).
_LAST_BRACKET = re.compile(r"\[([^\[\]]+)\]$")


class StopError(Exception):
    pass


def content_hash(path):
    return "sha256:" + hash_file_hex(path)


def tool():
    """``{name, version}`` of the plugin that is installed now (``manifest.py``
    reads it, for the ledger too)."""
    installed = manifest.installed_tool()
    if installed is None:
        raise StopError(f"cannot read the plugin's name and version from "
                        f"{manifest.PLUGIN_JSON}")
    return installed


def run_relative(run, path):
    path = Path(path).resolve()
    try:
        return path.relative_to(Path(run).resolve()).as_posix()
    except ValueError:
        raise StopError(f"{path} is not inside the run {run}")


def found_place(run, item, report_path):
    """Where a finding sits: the file it names when that file is in the run,
    else the report it was read from. Either way a path and a content hash."""
    candidate = Path(run) / item if item else None
    if candidate is not None and candidate.is_file():
        return item, content_hash(candidate)
    return run_relative(run, report_path), content_hash(report_path)


def from_verification(run, report_path):
    """Blocking checks in a verification result (``checks[]``)."""
    data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    return _blocking_checks(data.get("checks") or [])


def _blocking_checks(checks):
    """The checks that stop the run, as ``(key, id, count, first, evidence)``.

    A blocked check, and -- as a net -- a check the tool decides
    (``check_kind: auto``) that came out needs-review. needs-review waits on a
    person, and a person settles only a manual check, so such a result would
    put up neither the signing screen nor a stop screen and leave the person
    with no way on and no way to close. The transforms never write one
    (the result's schema refuses it), so one that arrives is an
    error in the tool's output: it is recorded as a stop under the check's own
    key, and this tool says so, rather than recording nothing.
    """
    found = []
    for check in checks:
        status = check.get("status")
        undecided = check.get("check_kind") == "auto" and status == "needs-review"
        if status != "blocked" and not undecided:
            continue
        if check.get("not_yet_deliverable"):
            # Its files are withheld from the recipient, and the run is not
            # stopped for them.
            continue
        match = _CHECK_ID.match(check.get("id") or "")
        if not match:
            raise StopError(f"a blocking check has an id this tool cannot read: "
                            f"{check.get('id')!r}")
        key = f"{match['stage']}/{match['kind']}"
        if undecided:
            if stop_causes.cause_of(key) != "tool-output":
                raise StopError(
                    f"{check['id']} is a check the tool decides and came out "
                    "needs-review, which no person can settle; its cause is not "
                    "the tool's output, so it is not recorded as one")
            print(f"run_stop: {check['id']} is a check the tool decides and came "
                  "out needs-review, which no person can settle (only a manual "
                  "check takes a decision at the final gate); recorded as a stop "
                  "in the tool's output", file=sys.stderr)
        uncovered = (check.get("coverage") or {}).get("uncovered") or []
        first = (uncovered[0].get("item") if uncovered else None) or ""
        count = len(uncovered) or 1
        # The first item is the file itself when it names one in the run.
        found.append((key, check["id"], count, first, first or None))
    return found


def from_consistency(run, report_path, after):
    """Blocking checks and broken invariants in check_run_consistency.py's report.

    Its ``S`` entry holds stage 10's checks in stage 10's shape, so they are read
    as a verification result is. Each invariant with violations is one stop that
    counts them. ``first`` is left empty and the screen points at the report:
    a violation is a sentence, and the block holds no sentence that is not in
    the name table. The sixth value is the stage that wrote what the invariant
    found wrong, None when its violations do not say.
    """
    data = read_report(report_path, "check_run_consistency.py", "invariants")
    entries = data["invariants"]
    found = []
    for e in entries:
        if e.get("id") == "S" or not e.get("violations"):
            continue
        key = f"consistency/{e['id']}"
        stop_causes.entry(key)
        violations = e["violations"]
        found.append((key, f"{key}[{after}]", len(violations), "", None,
                      stop_causes.invariant_made_by(e["id"], violations)))
    checks = [c for e in entries if e.get("id") == "S" for c in e.get("checks") or []]
    return _blocking_checks(checks) + found


NAMES_KEY = "names/instruction-like"


def from_names(run, stage):
    """The names check's stop for ``stage``, read from its record without the names.

    ``first`` is where the first flagged name came from and which kinds of
    pattern it matched -- the tool's own words. The name is the very string the
    check keeps from every model, so writing it here would put it in the
    manifest every stage reads.
    """
    place = check_names.record_path(run, stage)
    if not place.is_file():
        return []
    record = json.loads(place.read_text(encoding="utf-8"))
    if record.get("record") != check_names.RECORD:
        raise StopError(f"{place} is not a stopped-names record")
    hits = record.get("hits") or []
    if not hits:
        return []
    first = f"{hits[0].get('from')}: {', '.join(hits[0].get('kinds') or [])}"
    check_id = f"{NAMES_KEY}[{stage}]"
    return [(NAMES_KEY, check_id, len(hits), first, None)]


SPDX_KEY = "spdx-ids/stage-output"
# The one target whose values a person typed: refused, not recorded (stop_causes).
SPDX_HUMAN_TARGET = "conclusion-result.json"


def from_spdx_ids(run, report_path, after):
    """Blocked expressions in check_spdx_ids.py's report over a stage's output.

    One stop for the report, counting every blocked expression; ``first`` is the
    first one's file kind and its place in that file, not the expression -- a
    blocked expression can be any text a scanner matched upstream, and the
    report itself is what the screen points at.
    """
    data = read_report(report_path, "check_spdx_ids.py", "targets")
    blocked = [(t.get("kind"), e) for t in data["targets"]
               for e in t.get("expressions") or [] if e.get("verdict") == "blocked"]
    if not blocked:
        return []
    typed = [e for kind, e in blocked if kind == SPDX_HUMAN_TARGET]
    if typed:
        raise stop_causes.UnknownCheck(
            f"{len(typed)} blocked expression(s) are in {SPDX_HUMAN_TARGET}, which "
            f"holds the names a person answered; go back into the conclusion gate "
            f"and ask them again there (check_concluded_names.py) -- "
            f"they are not recorded as a stop")
    kind, first = blocked[0]
    return [(SPDX_KEY, f"{SPDX_KEY}[{after}]", len(blocked),
             f"{kind} {first.get('path')}", None)]


# Where each kind of declaration finding is seen, so the screen points at the
# file the person opens to see it: the installation record trace wrote for the
# two installation kinds, the declaration itself for the patch kind (both of
# whose sides are in it).
DECLARATION_EVIDENCE = {
    "undeclared-installation": "stages/trace-diff.json",
    "declared-not-installed": "stages/trace-diff.json",
    "patch-step-with-unmodified": SCOPE_FILE,
}


def from_declared_vs_built(run, report_path):
    """Blocking findings in check_declared_vs_built.py's report, one per kind."""
    data = read_report(report_path, "check_declared_vs_built.py", "comparisons")
    by_kind = {}
    for f in data.get("findings") or []:
        if f.get("verdict") != "blocked":
            continue
        by_kind.setdefault(f["kind"], []).append(f)
    found = []
    for kind, items in sorted(by_kind.items()):
        location = items[0].get("location") or ""
        match = _LAST_BRACKET.search(location)
        first = match.group(1) if match else location
        found.append((f"scope/{kind}", items[0]["id"], len(items), first,
                      DECLARATION_EVIDENCE.get(kind)))
    return found


PLUGIN_ROOT = manifest.PLUGIN_JSON.parents[1]
SCHEMA_DIR = "schemas/v1"


def plugin_relative(tool):
    """A tool's path inside the plugin, from that path or an absolute one."""
    path = Path(tool)
    if not path.is_absolute():
        path = PLUGIN_ROOT / path
    try:
        rel = path.resolve().relative_to(PLUGIN_ROOT.resolve()).as_posix()
    except ValueError:
        raise StopError(f"{tool} is not a file of this plugin ({PLUGIN_ROOT})")
    if not (PLUGIN_ROOT / rel).is_file():
        raise StopError(f"{tool} is not a file of this plugin ({PLUGIN_ROOT})")
    return rel


def plugin_file(rel):
    return {"path": rel, "content_hash": content_hash(PLUGIN_ROOT / rel)}


def call_entry(run, after, key, tool_rel, code, target_rel):
    """One ``stopped`` entry for a failed call. Its ``call`` names the tool,
    the ending, the plugin files a fixed version would change, and the record
    checked; there is no report, so no ``found`` and no ``report``."""
    cause = stop_causes.cause_of(key)
    made_by = stop_causes.call_made_by(key, tool_rel, target_rel, after)
    files = [plugin_file(tool_rel)]
    call = {"tool": tool_rel, "exit": code, "files": files}
    if target_rel is not None:
        target = Path(run) / target_rel
        if not target.is_file():
            raise StopError(f"{target_rel} is not in the run")
        call["target"] = {"path": target_rel, "content_hash": content_hash(target)}
        if key == "call/output-fails-its-format":
            from validate import SCHEMA_BY_FINAL_PATH  # noqa: E402
            schema = SCHEMA_BY_FINAL_PATH[stop_causes.final_path(target_rel)]
            files.append(plugin_file(f"{SCHEMA_DIR}/{schema}.json"))
    entry = {
        "event": "stopped",
        "at": manifest.now_iso(),
        "after": after,
        "check": key,
        "check_id": f"{key}[{after}]:{tool_rel}",
        "cause": cause,
        "made_by": made_by,
        "tool": tool(),
        "call": call,
    }
    if cause == "tool-output":
        entry["skill"] = skill_hash(made_by)
    return entry


def identity(entry):
    """What makes two stopped entries the same stop: the check, and the bytes it
    was found in -- the found file, or the call's files and the record checked."""
    if "found" in entry:
        return entry["check_id"], entry["found"]["content_hash"]
    call = entry["call"]
    return (entry["check_id"], tuple(f["content_hash"] for f in call["files"]),
            (call.get("target") or {}).get("content_hash"))


def _stops(doc):
    return doc.setdefault("stops", [])


open_stops = manifest.open_stops
open_withheld = manifest.open_withheld


def _next_n(doc):
    return max((e.get("n", 0) for e in doc.get("stops") or []), default=0) + 1


def stopped_entry(run, after, key, check_id, count, first, evidence, report_path,
                  decided=()):
    """One ``stopped`` entry. ``decided`` holds the stage that made the fault
    when the reader already settled it (an invariant: a stage, or None for one
    its violations do not decide); empty asks the catalog."""
    cause = stop_causes.cause_of(key)
    made_by = decided[0] if decided else stop_causes.made_by_for(key, first, after)
    path, digest = found_place(run, evidence, report_path)
    entry = {
        "event": "stopped",
        "at": manifest.now_iso(),
        "after": after,
        "check": key,
        "check_id": check_id,
        "cause": cause,
        "tool": tool(),
        "found": {"path": path, "content_hash": digest, "count": count,
                  "first": first},
        "report": {"path": run_relative(run, report_path),
                   "content_hash": content_hash(report_path)},
    }
    if made_by is not None:
        entry["made_by"] = made_by
        if cause == "tool-output":
            entry["skill"] = skill_hash(made_by)
    elif cause == "tool-output":
        entry["skills"] = {s: skill_hash(s) for s in stop_causes.stages_through(after)}
    else:
        raise stop_causes.UnknownCheck(
            f"{key!r} names no stage that made what it found, and only a "
            f"tool-output stop can wait for a fixed version without one")
    if cause == "declaration":
        scope = Path(run) / SCOPE_FILE
        if not scope.is_file():
            raise StopError(f"a declaration stop needs {SCOPE_FILE} in the run")
        entry["declaration"] = content_hash(scope)
    return entry


def record_failed_call(run, args):
    """``record --failed-call``: one entry for a call that stopped the run."""
    if args.tool is None or args.exit is None:
        print("run_stop: --failed-call needs --tool and --exit", file=sys.stderr)
        return 2
    tool_rel = plugin_relative(args.tool)
    target_rel = run_relative(run, args.target) if args.target else None
    key = stop_causes.failed_call_key(tool_rel, args.exit, target_rel)
    if key is None:
        print(f"run_stop: {tool_rel} ending with exit {args.exit} is not a stop, so "
              f"nothing was recorded")
        return 1
    if not (run / "manifest.json").is_file():
        print("run_stop: the run has no manifest.json yet, so there is no run to "
              "record the stop in; nothing was recorded")
        return 1
    doc = manifest.load(run)
    entry = call_entry(run, args.after, key, tool_rel, args.exit, target_rel)
    known = {identity(e): e["n"] for e in open_stops(doc)}.get(identity(entry))
    if known is not None:
        print(json.dumps({"recorded": [{"n": known, "check": key, "new": False}]}))
        return 0
    entry["n"] = _next_n(doc)
    _stops(doc).append(entry)
    manifest.validate_document(doc, "the stop")
    manifest.atomic_write(run, doc)
    print(json.dumps({"recorded": [{"n": entry["n"], "check": key, "new": True}]}))
    return 0


# The steps inside a stage that run check_run_consistency.py before the stage
# ends (its --stage values that name no stage): report-plan is stage 9's plan,
# checked before the person reads it. A stop found there is recorded --after
# the stage before (assessment), which is where a run that goes on re-runs
# from, so the entry says the step too (``during``), or the screen says the
# fault was found at the end of that earlier stage.
STEPS = ("report-plan",)


def step_of(report_path):
    """The step inside a stage that check_run_consistency.py's report was made
    in (``STEPS``), or None for a stage's end."""
    data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    stage = data.get("stage")
    return stage if stage in STEPS else None


def cmd_record(args):
    run = Path(args.run)
    if args.failed_call:
        return record_failed_call(run, args)
    if args.names:
        if args.after not in check_names.STAGES:
            print(f"run_stop: the names check runs in {' or '.join(check_names.STAGES)}, "
                  f"not {args.after}", file=sys.stderr)
            return 2
        report = check_names.record_path(run, args.after)
        reader = lambda run_, _path: from_names(run_, args.after)  # noqa: E731
    elif args.verification:
        report, reader = Path(args.verification), from_verification
    elif args.consistency:
        report = Path(args.consistency)
        reader = lambda run_, path: from_consistency(run_, path, args.after)  # noqa: E731
    elif args.spdx_ids:
        report = Path(args.spdx_ids)
        reader = lambda run_, path: from_spdx_ids(run_, path, args.after)  # noqa: E731
    else:
        report, reader = Path(args.declared_vs_built), from_declared_vs_built
    try:
        found = reader(run, report)
    except stop_causes.UnknownCheck as error:
        print(f"run_stop: {error}; nothing was recorded", file=sys.stderr)
        return 3
    if not found:
        print("run_stop: nothing in the report blocks, so nothing was recorded")
        return 1
    doc = manifest.load(run)
    already = {identity(e): e["n"] for e in open_stops(doc)}
    recorded = []
    during = step_of(report) if args.consistency else None
    for key, check_id, count, first, evidence, *decided in found:
        try:
            entry = stopped_entry(run, args.after, key, check_id, count, first,
                                  evidence, report, decided)
        except stop_causes.UnknownCheck as error:
            print(f"run_stop: {error}; nothing was recorded", file=sys.stderr)
            return 3
        if during:
            entry["during"] = during
        known = already.get(identity(entry))
        if known is not None:
            recorded.append({"n": known, "check": key, "new": False})
            continue
        entry["n"] = _next_n(doc)
        _stops(doc).append(entry)
        recorded.append({"n": entry["n"], "check": key, "new": True})
    manifest.validate_document(doc, "the stop")
    manifest.atomic_write(run, doc)
    print(json.dumps({"recorded": recorded}, ensure_ascii=False))
    return 0


def may_go_on(run, stop):
    """``(bool, why)`` for one open stop, by its cause."""
    if stop["check"] in stop_causes.ENDS_THE_RUN:
        return False, "this version cannot run this subject; close the run"
    cause = stop["cause"]
    if cause == "tool-output":
        if "made_by" not in stop:
            if rerun_from(run, stop) is None:
                return False, ("the installed version is the one that stopped, in "
                               "every stage up to the one the run stopped after")
            return True, "a different version is installed"
        now = skill_hash(stop["made_by"])
        if now == stop.get("skill") and not call_files_changed(stop):
            return False, "the installed version is the one that stopped"
        return True, "a different version is installed"
    if cause == "declaration":
        scope = Path(run) / SCOPE_FILE
        now = content_hash(scope) if scope.is_file() else None
        if now == stop.get("declaration"):
            return False, "the declaration has not been changed"
        return True, "the declaration was changed"
    return True, "the machine or the source may have been fixed; try again"


def call_files_changed(stop):
    """Whether a plugin file a failed call's stop hashed differs now (or is
    gone): a version that fixed the orchestrator's script, run.sh or a schema."""
    for f in (stop.get("call") or {}).get("files") or []:
        path = PLUGIN_ROOT / f["path"]
        if not path.is_file() or content_hash(path) != f["content_hash"]:
            return True
    return False


def keeps_as_made(run, stop, doc=None):
    """Whether going on from a failed call's stop makes nothing again.

    So when the stage the stop names was made after the call failed
    (``manifest.made_after_failed_call``, the one measure the freshness check
    reads too) and its skill is still the one that entry was made with: the
    freshness key folds the skill, so a version that changed it makes the
    stage again whatever the entry. A stop of a check, which holds no call, is
    never kept as made: the check found something wrong in what the stage
    made."""
    if not stop.get("call") or "made_by" not in stop:
        return False
    doc = manifest.load(run) if doc is None else doc
    if not manifest.made_after_failed_call(Path(run), doc, stop):
        return False
    latest = manifest.latest_for_stage(doc, stop["made_by"]) or {}
    folded = ((latest.get("inputs") or {}).get("skill") or {}).get("value")
    return folded is None or folded == skill_hash(stop["made_by"])


def rerun_from(run, stop, doc=None):
    """The stage a run that may go on re-runs from, or None.

    None for a failed call's stop whose stage was made after the call failed
    (``keeps_as_made``): the run goes on from where it stopped and makes
    nothing again. A stop that names no stage (an invariant whose violations
    did not decide it) re-runs from the earliest stage whose skill differs
    from the one recorded, or from nowhere -- None -- while none does; the two
    Nones are told apart by ``keeps_as_made``."""
    if "made_by" in stop:
        if keeps_as_made(run, stop, doc):
            return None
        return stop["made_by"]
    for stage in stop_causes.STAGE_ORDER:
        recorded = (stop.get("skills") or {}).get(stage)
        if recorded is not None and skill_hash(stage) != recorded:
            return stage
    return None


def cmd_status(args):
    run = Path(args.run)
    doc = manifest.load(run)
    stops = []
    for stop in open_stops(doc) + open_withheld(doc):
        go, why = may_go_on(run, stop)
        kept = go and keeps_as_made(run, stop, doc)
        stops.append({"n": stop["n"], "event": stop["event"], "check": stop["check"],
                      "cause": stop["cause"], "after": stop.get("after", "verification"),
                      "may_go_on": go, "why": why,
                      "rerun_from": rerun_from(run, stop, doc) if go else None,
                      "kept_as_made": kept})
    stops.sort(key=lambda s: s["n"])
    print(json.dumps({"open": stops}, ensure_ascii=False, indent=2))
    if not stops:
        return 0
    return 5 if all(s["may_go_on"] for s in stops) else 4


def cmd_resolve(args):
    run = Path(args.run)
    doc = manifest.load(run)
    if args.stop not in {s["n"] for s in open_stops(doc) + open_withheld(doc)}:
        print(f"run_stop: {args.stop} is not an open stop or withheld file in this run",
              file=sys.stderr)
        return 1
    _stops(doc).append({"event": "resolved", "n": _next_n(doc),
                        "at": manifest.now_iso(), "stop": args.stop, "how": args.how})
    manifest.validate_document(doc, "the resolution")
    manifest.atomic_write(run, doc)
    print(f"run_stop: stop {args.stop} resolved ({args.how})")
    return 0


def withheld_entries(run, first_n):
    """One ``withheld`` entry per file the run's attestation record leaves not
    yet deliverable, numbered from ``first_n``.

    Copied from the attestation record, never retyped. Each file must still
    hold the bytes the record names: a file that moved since the signature is
    not the one the signature left out, and recording it would say so anyway.
    """
    path = Path(run) / ATTESTATION
    attestation = json.loads(path.read_text(encoding="utf-8"))
    digest = content_hash(path)
    installed = tool()
    entries = []
    for row in attestation.get("not_yet_deliverable") or []:
        match = _CHECK_ID.match(row.get("check_id") or "")
        if not match:
            raise StopError(f"a withheld file names a check this tool cannot read: "
                            f"{row.get('check_id')!r}")
        key = f"{match['stage']}/{match['kind']}"
        if stop_causes.cause_of(key) != "tool-output":
            raise StopError(f"{key!r} withheld {row['path']}, but a file outside the "
                            "signed substance is the tool's output")
        made_by = stop_causes.made_by_for(key, row["path"], "verification")
        file = Path(run) / row["path"]
        if not file.is_file() or content_hash(file) != row["content_hash"]:
            raise StopError(f"{row['path']} no longer holds the bytes the attestation "
                            "record names: it is not the file the signature left out")
        entries.append({
            "event": "withheld", "n": first_n + len(entries), "at": manifest.now_iso(),
            "check": key, "check_id": row["check_id"], "cause": "tool-output",
            "made_by": made_by, "skill": skill_hash(made_by), "tool": installed,
            "file": {"path": row["path"], "content_hash": row["content_hash"]},
            "attestation": {"path": ATTESTATION, "content_hash": digest},
        })
    return entries


def cmd_withhold(args):
    """Settle the run's open withheld files by its verdict, then record the files
    a signature leaves not yet deliverable.

    Run after every verdict of stage 10 (Recording, step 6). The verdict that
    was just given is over a new verification result, so every file an earlier
    signature left open is settled by it (``re-decided``): either the new result
    no longer withholds it, or it is recorded again below as this signature's
    own. Exit 0 = the run is closed (nothing withheld); 6 = the run stays open,
    waiting for a fixed version (the entries' numbers are printed)."""
    run = Path(args.run)
    doc = manifest.load(run)
    verdict_path = run / VERDICT
    if not verdict_path.is_file():
        raise StopError(f"this run has no {VERDICT}: there is no verdict to settle by")
    verdict = json.loads(verdict_path.read_text(encoding="utf-8")).get("verdict")
    for entry in open_withheld(doc):
        _stops(doc).append({"event": "resolved", "n": _next_n(doc),
                            "at": manifest.now_iso(), "stop": entry["n"],
                            "how": "re-decided"})
    added = withheld_entries(run, _next_n(doc)) if verdict == "signed" else []
    _stops(doc).extend(added)
    if doc.get("stops"):
        manifest.validate_document(doc, "the withheld files")
        manifest.atomic_write(run, doc)
    if not added:
        print("run_stop: nothing withheld; the run closes")
        return 0
    print("run_stop: withheld " + ", ".join(str(e["n"]) for e in added)
          + "; the run stays open for a fixed version")
    return 6


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record")
    p.add_argument("--run", required=True)
    p.add_argument("--after", required=True, choices=stop_causes.STAGE_ORDER,
                   help="the stage whose step ran the check")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--verification", help="a verification result (checks[])")
    source.add_argument("--declared-vs-built",
                        help="check_declared_vs_built.py's report")
    source.add_argument("--spdx-ids",
                        help="check_spdx_ids.py's report over the --after stage's output")
    source.add_argument("--names", action="store_true",
                        help="the record check_names.py left for the --after stage")
    source.add_argument("--consistency",
                        help="check_run_consistency.py's report, for the stage-end "
                        "checks it ran at trace's or report's end")
    source.add_argument("--failed-call", action="store_true",
                        help="a call that ended a way the run cannot go past "
                        "(with --tool and --exit)")
    p.add_argument("--tool", help="with --failed-call: the script, or run.sh, that "
                   "was called, by its path inside the plugin or an absolute one")
    p.add_argument("--exit", type=int, help="with --failed-call: the call's exit code")
    p.add_argument("--target", help="with --failed-call: the run's file the call "
                   "checked (validate.py's)")
    p = sub.add_parser("status")
    p.add_argument("--run", required=True)
    p = sub.add_parser("resolve")
    p.add_argument("--run", required=True)
    p.add_argument("--stop", required=True, type=int)
    p.add_argument("--how", required=True, choices=("re-run", "closed"))
    p = sub.add_parser("withhold")
    p.add_argument("--run", required=True)
    args = ap.parse_args(argv)
    try:
        return {"record": cmd_record, "status": cmd_status,
                "resolve": cmd_resolve, "withhold": cmd_withhold}[args.cmd](args)
    except (StopError, FileNotFoundError, ValueError,
            stop_causes.UnknownCheck) as error:
        print(f"run_stop: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
