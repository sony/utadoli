#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""verification (stage 10) deterministic transform: build the verdict record.

Assembles verdict-record.json -- what the final human gate decided, written
**whether or not a signature was produced**. Without it, the only mark of a
run that stopped at the final gate would be the *absence* of
attestation-record.json, and an absence cannot say whether the answer was no,
whether the run never got there, or whether the file was lost; nor who decided,
or when. So the gate always leaves one record:

  * ``--verdict signed``     -- the run reached a signature. The attestation is
    pointed at by path + content hash (never copied: that file is the canon for
    its own contents), and ``open_items`` comes out empty.
  * ``--verdict not-signed`` -- the gate was held and closed unsigned. The
    checks that held it are carried here with their grounds (path + content
    hash), because the point of the record is to be re-read later, when the
    cause is fixed and the same compliance run is made again. A one-line reason is not
    enough for that.

Either way the record points at the closing consistency check
(``checks/run-consistency.json``, from ``check_run_consistency.py``) by path +
content hash, and copies its verdict. That is what lets a later reader tell a
checked run from an unchecked one without re-deriving anything, and it is also
what makes ``inconsistent`` stop a signature: a run whose own records disagree
with each other cannot be signed.

It points at the screen report (``checks/screens.json``, from ``check_screens.py``)
the same way -- path, content hash, and the three counts copied from it -- and
**that one does not stop a signature**. A screen is a past event: in Claude
Code with the plugin installed, the exit hook has already held the turn when a
screen disagreed with the run, so what can still be in the report at the close
is a screen the hook did not hold, and no later action can change what was on
it. Stopping there would leave a run that can
never be signed and nothing to do about it. Recording the counts puts them in
front of the person deciding, which is what the decision is for.

It points at the instruction-like record stage 7 conclusion placed
(``checks/instruction-like-conclusion.json``, from ``find_instruction_like.py``)
the same way -- path, content hash, and how many files it searched and how many
places it found -- because that is the search the person was shown, at the
conclusion gate, and a later reader should be able to tell which search the
signature rests on. The final gate does not search again or show the places
again (what an earlier gate showed is not shown again before the signature:
the person has seen it already): the files it searches,
``materials/`` and ``captured/``, are complete before stage 7, and a run made
again from an earlier stage makes stage 7's record again. **It does not stop a signature
either**: what the search owes the signer is to know, and the
place a hit should change is the conclusion, which the person can send back at
the gate. **A record that does not cover the run's indexed files is refused**
(fail closed): a count over another set of files would be recorded as the one
the signer saw.

``open_items`` is **derived** from verification-result.json, not passed in: every
check still `blocked` or `needs-review` without a `human_decision` overlay, in
the order the result file lists them. The human parts (the verdict, who decided,
when) arrive as inputs and are never invented -- the same rule as
build_attestation.py.

Fails closed on a combination that cannot be true:

  * ``signed`` while the summary gate is neither ``approvable`` nor
    ``approvable-not-yet-deliverable`` (no attestation is buildable there either
    -- build_attestation.py refuses it).
  * ``signed`` without ``--attestation``, or ``not-signed`` with it.
  * ``signed`` while the closing consistency check reported ``inconsistent``.
  * ``not-signed`` with no open item, a clean consistency check **and** no
    answer of the person's that closes the run. That is
    not "decided against signing", it is a gate still being held: the signature
    is buildable, so the decision has not been made yet and no verdict record
    belongs in the run. An ``inconsistent`` check is the other way the
    signature is not buildable, so it makes ``not-signed`` stand on its own.
    So does the answer that closes the run on a buildable signature: the
    person answered "close without signing" (``--declined-by-person``). It is
    the person's decision, and the record says so.
  * ``--declined-by-person`` with ``--verdict signed``.
  * a held check with no grounds -- the record would say "this stopped providing it"
    with nothing to open.

CLI: ``build_verdict_record.py --manifest manifest.json
        --verification verification-result.json
        --run-consistency RUN/checks/run-consistency.json
        --screens RUN/checks/screens.json
        --instruction-like RUN/checks/instruction-like-conclusion.json
        --verdict signed|not-signed
        [--declined-by-person]
        --decided-by-name 'Name <email>' [--decided-by-org ORG]
        [--decided-by-role ROLE] --decided-at 2026-07-29T10:00:00Z
        [--attestation RUN/attestation-record.json] --out OUT.json``

``--decided-at`` is passed in, not sampled, so the transform stays
deterministic.

Standard library only (runs with the container python3).
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

# find_instruction_like.py lives in the orchestrator skill's scripts/; from this
# file, parents[2] is the plugin's skills/ directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                       / "utadoli" / "scripts"))
import find_instruction_like as finder  # noqa: E402  (what a record covers)
from check_reports import MissingReport, read_report  # noqa: E402  (a check's report, read one way)

# A check in either of these states holds the gate: `blocked` stops providing it and
# an unresolved `needs-review` needs a person. Both must be zero for the summary
# gate to reach `approvable`.
HELD_STATUSES = ("blocked", "needs-review")

# Copied verbatim from the held check. `detail` becomes `summary` (the field is
# one line by construction); `why` / `fix` are optional in the result file and
# stay optional here; `grounds` is the typed reference list, which is what makes
# the record openable later.
_OPTIONAL_TEXT = ("why", "fix")


def sha256_of(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


SIGNABLE_GATES = ("approvable", "approvable-not-yet-deliverable")
GATES = SIGNABLE_GATES + ("needs-review", "blocked")


def open_items_from(verification, withheld_hold=True):
    """The checks holding the gate, in the order the result file lists them.

    Derived rather than declared: a hand-written list is a second place to keep
    the same facts, and that costs: a stage can declare `exception_count` 0
    while carrying one.

    A blocked check that carries ``not_yet_deliverable`` found faults only in
    files outside the signed substance. It does not hold a signature,
    so a signed record leaves it out (``withheld_hold=False``; the attestation
    record lists its files instead); a run closed unsigned keeps it as a reason.
    """
    items = []
    for check in verification.get("checks", []):
        if check.get("status") not in HELD_STATUSES:
            continue
        if check.get("human_decision"):
            continue  # settled at the gate and overlaid; no longer open
        if check.get("not_yet_deliverable") and not withheld_hold:
            continue
        check_id = check.get("id")
        detail = check.get("detail")
        grounds = check.get("grounds") or []
        if not check_id or not detail:
            sys.exit(
                f"build_verdict_record: a {check.get('status')!r} check is missing "
                "id or detail -- cannot record what held the gate (fail closed)"
            )
        if not grounds:
            sys.exit(
                f"build_verdict_record: check {check_id!r} holds the gate but carries "
                "no grounds -- the record would name an obstruction with nothing to "
                "open (fail closed)"
            )
        item = {"check_id": check_id, "status": check["status"], "summary": detail}
        for key in _OPTIONAL_TEXT:
            if check.get(key):
                item[key] = check[key]
        item["grounds"] = grounds
        items.append(item)
    return items


# The files the closing steps place into the run *after* the consistency check
# has read it. They are left out of the re-hash below, because placing the
# check's own report into the run is itself a change to the run: comparing them
# would make a correctly ordered close fail every time.
#
# Adding a step that puts a file into the run means adding it here. Forgetting
# stops a correct run instead of passing a broken one -- the safe direction, but
# not one anything checks.
PLACED_AFTER_THE_CHECK = (
    "manifest.json",                 # the index and ledger: every placement rewrites it
    "checks/run-consistency.json",   # the check's own report
    "checks/screens.json",           # the screen report, placed by the same step
    "verdict-record.json",           # this file
    "attestation-record.json",       # the signature
)


def read_files_disagreeing(run_dir, consistency):
    """(compared, disagreements): re-hash what the check read, minus the five.

    Returns `(0, [])` for a report that carries no `read_files`: it names
    nothing to re-hash, and the count of 0 says so.
    """
    entries = consistency.get("read_files")
    if not isinstance(entries, list):
        return 0, []
    compared, bad = 0, []
    for entry in entries:
        rel = str((entry or {}).get("path", ""))
        recorded = str((entry or {}).get("content_hash", ""))
        if not rel or rel in PLACED_AFTER_THE_CHECK:
            continue
        if not recorded.startswith("sha256:"):
            continue
        target = run_dir / rel
        if not target.is_file():
            bad.append(f"{rel} (read by the check, now absent)")
            continue
        compared += 1
        actual = sha256_of(target)
        if actual != recorded:
            bad.append(f"{rel} (check read {recorded}, now {actual})")
    return compared, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", required=True, help="manifest.json (run coordinate + config_hash)")
    ap.add_argument("--verification", required=True, help="verification-result.json")
    ap.add_argument("--run-consistency", required=True,
                    help="the closing consistency check's report, as placed inside the "
                         "run (its verdict is copied, never restated)")
    ap.add_argument("--screens", required=True,
                    help="the screen report, as placed inside the run (its counts are "
                         "copied, never restated; it does not stop a signature)")
    ap.add_argument("--instruction-like", required=True,
                    help="the instruction-like record, as placed inside the run (its "
                         "counts are copied; it does not stop a signature)")
    ap.add_argument("--verdict", required=True, choices=["signed", "not-signed"],
                    help="what the gate decided (an input, never inferred)")
    ap.add_argument("--decided-by-name", required=True,
                    help="who decided, as 'Name <email>'")
    ap.add_argument("--decided-by-org", help="organization (optional)")
    ap.add_argument("--decided-by-role", help="role (optional)")
    ap.add_argument("--decided-at", required=True, help="RFC 3339 timestamp of the decision")
    ap.add_argument("--attestation",
                    help="the attestation-record.json just written (required with "
                         "--verdict signed, refused with --verdict not-signed)")
    ap.add_argument("--declined-by-person", action="store_true",
                    help="the person answered 'close without signing' on the signing "
                         "screen (only with --verdict not-signed)")
    ap.add_argument("--out", required=True, help="output verdict-record.json")
    args = ap.parse_args()

    verification_bytes = Path(args.verification).read_bytes()
    verification = json.loads(verification_bytes.decode("utf-8"))
    gate = verification.get("summary", {}).get("gate")
    if gate not in GATES:
        sys.exit(f"build_verdict_record: verification summary gate is {gate!r}, not one "
                 f"of {' / '.join(GATES)} (fail closed)")

    # The recorded path is relative to the run directory, so the report
    # has to be inside it: one that is not has not been placed yet, and a record
    # naming a path the run does not hold could not be opened later. Where inside
    # is not asserted here -- run-and-manifest.md's layout diagram is the one place
    # that says which directory a file belongs in, and place_in_run.py is the door
    # that puts it there.
    run_dir = Path(args.manifest).resolve().parent
    rc_path = Path(args.run_consistency).resolve()
    try:
        rc_rel = rc_path.relative_to(run_dir).as_posix()
    except ValueError:
        sys.exit(f"build_verdict_record: --run-consistency is outside the run "
                 f"({args.run_consistency}) -- place the report into the run first "
                 f"(place_in_run.py place), then point at the placed copy")
    try:
        rc_report = read_report(rc_path, "check_run_consistency.py", "invariants")
    except MissingReport as error:
        sys.exit(f"build_verdict_record: {error} (fail closed)")
    rc_bytes = rc_path.read_bytes()
    rc_verdict = rc_report["overall"].get("verdict")
    if rc_verdict not in ("consistent", "inconsistent"):
        sys.exit(f"build_verdict_record: the consistency report's overall verdict is "
                 f"{rc_verdict!r}, not consistent / inconsistent -- the record copies "
                 f"that value and cannot invent one (fail closed)")

    screens_path = Path(args.screens).resolve()
    try:
        screens_rel = screens_path.relative_to(run_dir).as_posix()
    except ValueError:
        sys.exit(f"build_verdict_record: --screens is outside the run "
                 f"({args.screens}) -- place the report into the run first "
                 f"(place_in_run.py place), then point at the placed copy")
    try:
        screens_overall = read_report(screens_path, "check_screens.py", "screens")["overall"]
    except MissingReport as error:
        sys.exit(f"build_verdict_record: {error} (fail closed)")
    screens_bytes = screens_path.read_bytes()
    screens_counts = {key: screens_overall.get(key)
                      for key in ("screens", "errors", "warnings")}
    if any(not isinstance(value, int) for value in screens_counts.values()):
        sys.exit(f"build_verdict_record: the screen report does not carry the three "
                 f"counts (screens / errors / warnings) -- the record copies them and "
                 f"cannot invent them (fail closed): {screens_counts}")

    il_path = Path(args.instruction_like).resolve()
    try:
        il_rel = il_path.relative_to(run_dir).as_posix()
    except ValueError:
        sys.exit(f"build_verdict_record: --instruction-like is outside the run "
                 f"({args.instruction_like}) -- place the record into the run first "
                 f"(place_in_run.py place), then point at the placed copy")
    il_bytes = il_path.read_bytes()
    il = json.loads(il_bytes.decode("utf-8"))
    if il.get("record") != finder.RECORD or il.get("version") != finder.VERSION:
        sys.exit(f"build_verdict_record: {il_rel} is not an instruction-like record "
                 f"this tool can read (fail closed)")
    il_searched = il.get("searched") or {}
    il_hits = il.get("hits")
    if not isinstance(il_searched.get("files"), int) or not isinstance(il_hits, list):
        sys.exit(f"build_verdict_record: {il_rel} does not carry the count of files "
                 f"searched and the list of hits -- the record copies them and cannot "
                 f"invent them (fail closed)")
    covered = finder.set_hash(finder.searched_entries(
        json.loads(Path(args.manifest).read_text(encoding="utf-8"))))
    if il_searched.get("set_hash") != covered:
        sys.exit(f"build_verdict_record: {il_rel} covers another set of files than the "
                 f"run's index registers now -- the search the person was shown at the "
                 f"conclusion gate does not cover what the run holds; make the run again "
                 f"from the conclusion stage, so the search is made and shown again "
                 f"(fail closed)")

    if args.verdict == "signed" and gate not in SIGNABLE_GATES:
        sys.exit(f"build_verdict_record: --verdict signed but the verification gate is "
                 f"{gate!r} -- open items remain, so no signature can exist (fail closed)")
    compared, disagreeing = read_files_disagreeing(run_dir, rc_report)
    if args.verdict == "signed" and disagreeing:
        listed = "\n  ".join(disagreeing[:20])
        more = ("" if len(disagreeing) <= 20
                else f"\n  ... and {len(disagreeing) - 20} more")
        sys.exit(
            f"build_verdict_record: --verdict signed but {len(disagreeing)} of the "
            f"{compared + len(disagreeing)} file(s) the consistency check read no "
            f"longer hold the bytes it read. The run that was checked is not the run "
            f"being signed, so the check says nothing about this state. "
            f"Run the check again against the run as it stands now, place the new "
            f"report, and decide the gate against that:\n  {listed}{more}"
        )
    if args.verdict == "signed" and rc_verdict != "consistent":
        sys.exit("build_verdict_record: --verdict signed but the closing consistency "
                 "check reported 'inconsistent' -- the run's own records disagree with "
                 "each other, so it cannot carry a sign-off. Fix the "
                 "violations it lists, run the check again, and decide the gate against "
                 "the new report")
    if args.verdict == "signed" and not args.attestation:
        sys.exit("build_verdict_record: --verdict signed needs --attestation (the record "
                 "points at the signature by path + content hash)")
    if args.verdict == "not-signed" and args.attestation:
        sys.exit("build_verdict_record: --verdict not-signed cannot take --attestation "
                 "(an unsigned run must not point at a signature)")

    if args.verdict == "signed" and args.declined_by_person:
        sys.exit("build_verdict_record: --declined-by-person is an answer that does not "
                 "sign, and --verdict is signed")
    closed_by_person = args.declined_by_person
    open_items = open_items_from(verification, withheld_hold=args.verdict != "signed")
    if (args.verdict == "not-signed" and not open_items and rc_verdict == "consistent"
            and not closed_by_person):
        sys.exit(
            "build_verdict_record: --verdict not-signed but no check holds the gate and "
            "the consistency check is clean -- a signature is buildable, so this is a "
            "gate still being held rather than a decision not to sign, and no verdict "
            "record belongs in the run yet"
        )
    if args.verdict == "signed" and open_items:
        sys.exit(
            f"build_verdict_record: --verdict signed but {len(open_items)} check(s) still "
            "hold the gate -- the summary gate and the checks disagree (fail closed)"
        )

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    run = manifest["run"]

    decided_by = {"name": args.decided_by_name, "source": "declared"}
    if args.decided_by_org:
        decided_by["org"] = args.decided_by_org
    if args.decided_by_role:
        decided_by["role"] = args.decided_by_role

    doc = {
        "schema_version": "1",
        "run": {
            "coordinate": run["coordinate"],
            "config_hash": run["config_hash"],
        },
        "verification": {
            "result_hash": "sha256:" + hashlib.sha256(verification_bytes).hexdigest(),
            "gate": gate,
        },
        "run_consistency": {
            "path": rc_rel,
            "content_hash": "sha256:" + hashlib.sha256(rc_bytes).hexdigest(),
            "verdict": rc_verdict,
        },
        "screens": {
            "path": screens_rel,
            "content_hash": "sha256:" + hashlib.sha256(screens_bytes).hexdigest(),
            "recorded": screens_counts["screens"],
            "errors": screens_counts["errors"],
            "warnings": screens_counts["warnings"],
        },
        "instruction_like": {
            "path": il_rel,
            "content_hash": "sha256:" + hashlib.sha256(il_bytes).hexdigest(),
            "searched_files": il_searched["files"],
            "hits": len(il_hits),
        },
        "verdict": args.verdict,
        "decided_by": decided_by,
        "decided_at": args.decided_at,
        "open_items": open_items,
    }
    if args.declined_by_person:
        doc["declined_by_person"] = True
    if args.attestation:
        # The attestation always sits at the run root, so its recorded path is the
        # file name (records are relative to the run directory).
        attestation = Path(args.attestation)
        doc["attestation"] = {
            "path": attestation.name,
            "content_hash": sha256_of(attestation),
        }

    Path(args.out).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
