#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Build the ledger gate for stage 7 conclusion's first approval, from the run's
records rather than by hand.

The object holds the carried exceptions, a disposition for each, the items
shown and the files shown -- many lines for one entry, and every one of them is
already in a record the gate wrote: the exceptions in the deterministic view,
the person's decisions in
the decision spec, what was asked one at a time and what was sampled in the gate
ordering. So this reads them and writes the gate; ``finalize_and_record.py
--gate`` then records it on the path every other gate takes. Recording the same
approval again after the stage was re-run stays with ``--gate-from-seq``.

**What it writes**

- ``carried_exceptions`` -- the deterministic view's list, verbatim (the list
  the result-meta's ``exception_count`` was read from).
- ``resolutions`` -- one per exception still open in the ledger, this stage's
  and those the auto-advance stages carried since the last manual-approval
  gate. An exception that names a cell (by id) is settled by that cell's
  decision; one that names a file (by path) is settled by that file's
  conclusion. **A file that was approved once says so in the note**, and says
  whether its file was among the sampled ones, so a marker settled by an
  approval that never opened the file does not read as only "you approved it".
  **An exception that names a cell this gate does not ask about**
  (``gate_scope`` ``outside``: a file not built into a distribution unit and
  not a source of a licence text stage 9 copies, or the whole-tree package
  cell) is closed ``out-of-scope``: nobody looked at its content, and it is not
  a toleration. The person is not asked to dispose of it; the gate tells them
  how many there are and which files, and if they choose to look, their answer
  in ``--dispositions`` takes its place. An exception that names
  no cell and no file -- the archive's best-effort verification -- is the
  person's to dispose of, given in ``--dispositions``; one with neither a cell
  nor a disposition stops this tool.
- ``displayed`` -- the items in the order the gate took them (the cells asked
  one at a time, in the ordering's order, then the distribution units, then the
  sampled cells, then any
  disposed exception not yet listed, so invariant I9 finds each), and the
  evidence: the run's own records the gate is built from, the files of the cells
  asked one at a time and of the sampled cells, and any file given in
  ``--evidence`` (a file the lines of an excerpt came from). Each by its path and
  the content hash the run's index holds; a file the index does not hold with
  those bytes stops this tool, because the entry would name grounds nobody can
  reopen.

``by`` is the run's approver as the manifest records it, ``at`` now, unless
given.

CLI:
  build_conclusion_gate.py --run <run> [--dispositions FILE] [--evidence PATH ...]
      [--by NAME] [--at ISO8601] --out <gate.json>

``--dispositions`` is ``{"<ref_id>": {"disposition": "accepted", "note": ".."}}``
for the exceptions no cell settles. Exit 0 = written; 2 = an input cannot be
read; 3 = a record disagrees, an exception is left with no disposition, or a
shown file does not resolve in the run (fail closed). Standard library only.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_ORCH_SCRIPTS = Path(__file__).resolve().parents[2] / "utadoli" / "scripts"
sys.path.insert(0, str(_ORCH_SCRIPTS))
import exception_id  # noqa: E402

ORDERING = "gate-ordering/conclusion.json"
MACHINE = "stages/conclusion-machine.json"
DECISIONS = "overrides/conclusion.json"
# The run's records this gate is built from, shown when the run holds them.
RECORDS = ("distribution-scope.yaml", ORDERING, MACHINE,
           "stages/interpretation-result.json", "stages/scan-result.json",
           "checks/instruction-like-conclusion.json", DECISIONS)
# What a person may give. `out-of-scope` is written by this tool only, for an
# exception on a cell the gate does not ask about.
DISPOSITIONS = ("resolved", "accepted", "rejected")
OUT_OF_SCOPE = "out-of-scope"
OUTSIDE = "outside"
PACKAGE_AS_A_WHOLE = "the package as a whole (no deliverable reads it)"


def outside_note(cell):
    """The note for an exception closed out-of-scope."""
    if cell.get("path"):
        return ("outside what this gate asks about (gate_scope outside: the file "
                "is not built into a distribution unit and no licence text is "
                "copied from it); its content was not looked at, and this is not "
                "a toleration")
    return ("outside what this gate asks about (the whole-tree package cell, "
            "which no deliverable reads); its content was not looked at, and "
            "this is not a toleration")


def is_outside(cell, decided):
    """Whether an exception's cell is one this gate does not ask about."""
    return (cell is not None and cell["id"] not in decided
            and cell.get("gate_scope") == OUTSIDE)


def gate_open_refs(manifest, carried):
    """ref.id -> ref, for what this gate disposes of: the ledger's open ones and
    the stage's own carried list."""
    open_refs = open_exceptions(manifest.get("ledger") or [])
    for item in carried:
        ref = item.get("ref") or {}
        open_refs.setdefault(ref["id"], ref)
    return open_refs


def outside_lines(run):
    """The block the person reads on the [For information] screen: how many
    carried exceptions name a cell this gate does not ask about, and on which
    files. Printed by the tool so that the run does not restate the list.

    The screen comes up before the decision spec is placed in the run. A person
    decides a cell outside the gate's scope only when the final is assembled from
    that spec (``apply_conclusion_overrides.py``, exit 7), so with no spec yet
    none of them is decided."""
    manifest = load(run / "manifest.json")
    machine, ordering = load(run / MACHINE), load(run / ORDERING)
    try:
        spec = load(run / DECISIONS)
    except FileNotFoundError:
        spec = {"decisions": []}
    cells, by_path, decided, _how = cell_tables(machine, spec, ordering)
    counts = {}
    for rid, ref in gate_open_refs(manifest, machine.get("carried_exceptions") or []).items():
        cell = cells.get(rid) or by_path.get(ref.get("path"))
        if is_outside(cell, decided):
            where = cell.get("path") or PACKAGE_AS_A_WHOLE
            counts[where] = counts.get(where, 0) + 1
    total = sum(counts.values())
    if not total:
        return ["Carried exceptions on files this gate does not ask about: none"]
    lines = [f"Carried exceptions on files this gate does not ask about: {total}, "
             f"on {len(counts)} {'place' if len(counts) == 1 else 'places'}"]
    files = sorted(k for k in counts if k != PACKAGE_AS_A_WHOLE)
    for where in files + ([PACKAGE_AS_A_WHOLE] if PACKAGE_AS_A_WHOLE in counts else []):
        lines.append(f"  {where}: {counts[where]}")
    lines.append("Each is closed out-of-scope: nobody looked at its content, and it "
                 "is not a toleration.")
    return lines


class GateError(Exception):
    """A record disagrees, or the gate cannot be built from them."""


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def open_exceptions(ledger):
    """ref.id -> ref, for every exception carried in the ledger and not yet disposed."""
    carried, disposed = {}, set()
    for entry in ledger:
        gate = entry.get("gate") or {}
        for item in gate.get("carried_exceptions") or []:
            ref = item.get("ref") or {}
            if ref.get("id"):
                carried.setdefault(ref["id"], ref)
        for row in gate.get("resolutions") or []:
            if row.get("ref_id"):
                disposed.add(row["ref_id"])
    return {rid: ref for rid, ref in carried.items() if rid not in disposed}


def cell_tables(machine, spec, ordering):
    """id -> cell, path -> file cell, id -> (concluded, how), from the records."""
    cells = {c["id"]: c
             for c in machine.get("files", []) + machine.get("units", [])
             + [machine["package"]] if c.get("id")}
    by_path = {c.get("path"): c for c in machine.get("files", [])}
    decided = {d["id"]: d for d in spec.get("decisions", [])}
    sampled = {c["id"]
               for c in (ordering.get("settled") or {}).get("sample") or []}
    how = {}
    for item in ordering.get("items") or []:
        for c in item.get("cells") or []:
            cid = c["id"]
            if item.get("asked") == "one-at-a-time":
                how[cid] = "individual"
            elif item.get("asked") == "approved-once":
                how[cid] = "sampled" if cid in sampled else "batch"
    return cells, by_path, decided, how


def settled_by(cell, decided, how):
    """The note for an exception a cell's decision settles, or None if none does."""
    cid = cell["id"]
    concluded = (decided.get(cid) or {}).get("concluded", cell.get("concluded"))
    mode = how.get(cid)
    if cid in decided:
        what = ("this file's" if cell.get("path") else
                "this unit's" if cell.get("unit") else "the package's")
        return f"settled by {what} own decision at this gate ({concluded})"
    if mode == "sampled":
        return (f"settled by this file's conclusion ({concluded}), approved once "
                "with the cells the script settled; the file was among those "
                "sampled and shown")
    if mode == "batch":
        return (f"settled by this file's conclusion ({concluded}), approved once "
                "with the cells the script settled; the file itself was not "
                "opened at this gate")
    return None


def build(run, dispositions, extra_evidence, by, at):
    manifest = load(run / "manifest.json")
    machine, ordering, spec = load(run / MACHINE), load(run / ORDERING), load(run / DECISIONS)
    cells, by_path, decided, how = cell_tables(machine, spec, ordering)

    carried = machine.get("carried_exceptions") or []
    open_refs = gate_open_refs(manifest, carried)

    given = {k: v for k, v in (dispositions or {}).items()}
    stale = sorted(set(given) - set(open_refs))
    if stale:
        raise GateError(f"a disposition names an exception nothing left open: {stale}")

    resolutions, left = [], []
    for rid, ref in open_refs.items():
        if rid in given:
            row = given[rid]
            if row.get("disposition") not in DISPOSITIONS:
                raise GateError(f"{rid}: disposition must be one of {DISPOSITIONS} "
                                f"({OUT_OF_SCOPE} is written by this tool, not given)")
            resolutions.append({"ref_id": rid, "disposition": row["disposition"],
                                **({"note": row["note"]} if row.get("note") else {})})
            continue
        cell = cells.get(rid) or by_path.get(ref.get("path"))
        if is_outside(cell, decided):
            resolutions.append({"ref_id": rid, "disposition": OUT_OF_SCOPE,
                                "note": outside_note(cell)})
            continue
        note = settled_by(cell, decided, how) if cell else None
        if cell is not None and rid in cells and rid not in decided:
            raise GateError(f"{rid}: the cell was carried to this gate but the spec "
                            "has no decision for it")
        if note is None:
            left.append(rid)
            continue
        resolutions.append({"ref_id": rid, "disposition": "resolved", "note": note})
    if left:
        outside = sum(1 for r in resolutions if r["disposition"] == OUT_OF_SCOPE)
        raise GateError(
            "these carried exceptions are settled by no cell and have no "
            "disposition; ask the person and give the answer in --dispositions: "
            + ", ".join(left)
            + (f" ({outside} more on cells this gate does not ask about are closed "
               f"{OUT_OF_SCOPE}; do not ask the person to dispose of them)"
               if outside else ""))

    alone = [c["id"] for item in ordering.get("items") or []
             if item.get("asked") == "one-at-a-time" for c in item.get("cells") or []]
    sample = [c["id"]
              for c in (ordering.get("settled") or {}).get("sample") or []]
    units = [u["id"] for u in (ordering.get("settled") or {}).get("units") or []]
    items = []
    for rid in alone + units + sample + [row["ref_id"] for row in resolutions]:
        if rid not in items:
            items.append(rid)

    indexed = {e.get("path"): e.get("content_hash") for e in manifest.get("files") or []}
    evidence, unresolved = [], []

    def show(path, want=None):
        if any(e["path"] == path for e in evidence):
            return
        held = indexed.get(path)
        if held is None or (want is not None and held != want):
            unresolved.append(f"{path} ({want or 'any'}; the index holds {held})")
            return
        evidence.append({"path": path, "content_hash": held})

    for path in RECORDS:
        if path in indexed:
            show(path)
    for cid in alone + sample:
        cell = cells.get(cid)
        if cell and cell.get("path"):
            show(cell["path"], cell.get("content_hash"))
    for path in extra_evidence:
        show(path)
    if unresolved:
        raise GateError("these shown files do not resolve in the run's index: "
                        + "; ".join(unresolved))

    return {
        "kind": "manual-approval",
        "decision": "approved",
        "by": by or (manifest.get("run") or {}).get("approver"),
        "at": at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "carried_exceptions": carried,
        "resolutions": resolutions,
        "displayed": {"items": items, "evidence": evidence},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--dispositions", type=Path,
                    help="the person's dispositions for exceptions no cell settles")
    ap.add_argument("--evidence", action="append", default=[],
                    help="a further file the gate showed, run-relative (repeatable)")
    ap.add_argument("--by")
    ap.add_argument("--at")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--list-outside", action="store_true",
                    help="print the block for the screen that names the exceptions "
                         "closed out-of-scope, and write nothing")
    args = ap.parse_args(argv)
    if args.list_outside:
        try:
            print("\n".join(outside_lines(args.run)))
        except (OSError, ValueError, KeyError) as error:
            print(f"build_conclusion_gate: cannot read an input ({error})", file=sys.stderr)
            return 2
        return 0
    if args.out is None:
        ap.error("--out is required unless --list-outside is given")
    try:
        dispositions = load(args.dispositions) if args.dispositions else {}
        gate = build(args.run, dispositions, args.evidence, args.by, args.at)
    except GateError as error:
        print(f"build_conclusion_gate: {error} -- fail closed", file=sys.stderr)
        return 3
    except (OSError, ValueError, KeyError) as error:
        print(f"build_conclusion_gate: cannot read an input ({error})", file=sys.stderr)
        return 2
    if not gate["by"]:
        print("build_conclusion_gate: the manifest records no approver; give --by",
              file=sys.stderr)
        return 3
    args.out.write_text(json.dumps(gate, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    print(f"gate written -> {args.out} (carried={len(gate['carried_exceptions'])}, "
          f"resolutions={len(gate['resolutions'])}, "
          f"{OUT_OF_SCOPE}={sum(1 for r in gate['resolutions'] if r['disposition'] == OUT_OF_SCOPE)}, "
          f"items={len(gate['displayed']['items'])}, "
          f"evidence={len(gate['displayed']['evidence'])})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
