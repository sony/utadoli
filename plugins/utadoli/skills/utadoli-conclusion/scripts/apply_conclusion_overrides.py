#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Assemble the conclusion final (conclusion-result.json) from the deterministic view
plus a human-decision spec -- the override step, made a tool.

``transform_conclusion.py`` produces only the deterministic view. After the heavy
gate, the final file needs every deterministic cell copied, the
deterministic-only fields (candidates / proposal / or_expression) stripped, every
cell set ``decided``, the person's ``human_decision`` overlaid on the cells they
touched, ``resolution_view`` and ``based_on`` refreshed, and the review
annotation added -- over every cell of the package, which done by hand is where
transcription errors creep in.
This tool does that assembly deterministically from a
decision spec, then runs the pinned SPDX id check on the result. The **decisions
themselves stay the person's** (this only applies them); grounds, reasons, and
the gate are not mechanized.

Overlay rules (schemas/v1/conclusion-result.json):
- Every final cell keeps the deterministic cell's identity and grounds verbatim
  (``id``, ``path``, ``content_hash``, ``unit``, ``machine_reason_code``,
  ``evidence``) and drops the deterministic-only fields; ``status`` becomes
  ``decided`` for all cells (the final has no pending/proposed).
- A cell named in the spec takes its ``human_decision`` verbatim and, for
  select/resolve/override, its ``concluded`` from the spec; approve keeps the
  deterministic ``concluded``. A spec ``content_hash`` is checked against the script
  cell's grounds hash -- a mismatch fails closed (the grounds moved; re-review).
- A cell **not** in the spec must already be ``decided`` in the deterministic view
  (implicit approve, no ``human_decision``); an undecided cell with no decision
  fails closed -- the final must resolve every open cell.
- No final cell the gate asks about may stay ``null`` / ``NOASSERTION`` (fail
  closed; assessment requires it).
- **A cell outside the gate's scope is not asked** (``gate_scope: outside``:
  a file neither built into a distribution unit nor the source of a licence's full
  text, and the package cell). It keeps the script's value and
  status, takes NOASSERTION where the script had no value, and carries no
  ``human_decision``; a spec decision for it fails closed (the gate never
  showed it).
- ``resolution_view`` is refreshed from the final cell values (by content hash),
  ``based_on`` points at the script file with its actual content hash, and the
  spec's ``annotations`` (the decision events) are carried in.

**With ``--ordering``, every file cell says how the person decided it**
(``human_decision.mode``). The gate asks some cells one at a time and approves
the rest once (the ordering's ``asked``), and without this the second kind would
leave no trace in the cell: a run that approved files in groups would leave a
file record that could not say who approved any of them, or when. So:
- a cell the ordering asks one at a time must have its own decision in the
  spec, and that decision is marked ``mode: individual``;
- a cell the ordering puts in the one approval must not have one, and takes the
  spec's ``batch_approval.human_decision`` (an ``approve``), marked
  ``mode: batch`` with ``sampled`` saying whether it was among the files the
  ordering sampled for the person to check. A person who changed a sampled file
  found the sample wrong: the orchestrator orders the gate again with
  ``--sample-found-error`` and that way of settling is then asked one at a time;
- the ordering must cover exactly the deterministic view's file cells, with the
  same content hashes -- an ordering built from another pass would put the
  approval on cells nobody was shown.
**Every distribution unit says it too**, since stage 8 assessment reads only the
units' conclusions. The ordering lists them (``settled.units``) and must list
exactly the view's units with the same conclusions. A unit the spec decides is
marked ``mode: individual``. Any other unit the ordering puts in the one
approval takes it, marked ``mode: batch`` (no ``sampled``: a unit is not a file
to open). A unit in the one approval may still have its own decision, because
exit 6 below asks about a unit after that approval; a unit the ordering asks by
itself must have one. The package cell and
the files outside the gate's scope are not asked; the ordering lists
those files under ``not_asked`` and each must be outside in the view too.

Then, when ``--license-ids`` is given, ``check_concluded_names.py --final`` checks
every final cell's ``concluded`` against the pinned list. A
name that does not hold -- a spelling the list writes differently, an id it no
longer uses, one it does not have -- exits 4 **before the gate is recorded**: the
gate is still open, and the name is asked again inside it, one at a time, never
recorded as a stop. A ``LicenseRef-`` name passes when that cell's
``human_decision.outside_list`` holds it (the person confirmed it as a license
outside the list). The names are normally checked as they are given, so this is
the last net rather than the place they are found. Exit 5 when the check itself
could not run: the environment, never the answer.

**Then every distribution unit has to hold the licenses its files concluded**
(``units_hold.gaps``, the rule check_run_consistency.py's I21 uses). Stage 8
assessment reads only the units' conclusions, and a unit's value is composed
before the person answers its files, so a file answered with a license the
detections did not carry (the scanner read Zlib, the person read BSD-3-Clause)
would leave that license out of every obligation. A gap exits 6 **before the
gate is recorded**, like a name: the gate is still open, and the report names
each file, its answer, the unit and what the unit leaves out, with the answers
the person may give (``options``): answer the file again, answer the unit's
license again (a decision on the unit's cell, which this tool takes for a
decided unit as for any other cell), or close the run without signing. It is
never recorded as a stop: it is the person's answer, asked again in the gate
that took it. **The other way round exits 6 too** (``units_hold.extras``): a
unit still carrying a license the scanner read in one of its files, when the
person answered that file away from it and no file built into the unit is
answered with it (the scanner read GPL-2.0-only, the person read Zlib), would
have stage 8 emit obligations no file carries. The report names each such file,
its answer, the unit and the license the unit keeps (``unit_extras``), with the
same three answers. This check needs nothing outside the standard
library, so it runs whether or not ``--license-ids`` is given.

With ``--emit-meta`` it prints a stage-result-meta for
``finalize_and_record.py`` so the same finalize/ledger path records it (the
final's ``inputs_hash`` equals the deterministic pass's). Its ``exception_count``
is the length of the machine view's ``carried_exceptions``, the list the gate
copies verbatim (gates.md, Carrying exceptions), so the count and the list come
from one place. An approved gate still carries that list -- its
``resolutions`` dispose of each id, and I8 refuses a disposition of an id
nothing carried -- so a count of 0 beside it would contradict it, and the
append-only ledger could not take the count back once written. The count is
read from the list, never typed.

Decision spec (JSON):

    {
      "based_on_path": "stages/conclusion-machine.json",   // not read: --based-on-path, or the default below
      "decisions": [
        { "id": "conclusion:files[FAQ]:conflict-cross-source",
          "content_hash": "sha256:..",              // optional; file-cell re-apply key
          "concluded": "Zlib",                       // required for select/resolve/override
          "human_decision": { "action": "resolve", "overlay_source": "human-gate",
                              "by": "..", "at": "..", "note": ".." } },
        ...
      ],
      "batch_approval": {                            // with --ordering, when any
        "human_decision": { "action": "approve",     // cell is approved once
                            "overlay_source": "human-gate",
                            "by": "..", "at": ".." } },
      "annotations": [ { "annotator": "..", "annotation_date": "..",
                         "annotation_type": "REVIEW", "comment": ".." } ]
    }

**Then every licence's text has to come from a file the gate asked about**
(``text_sources``, with ``--interpretation`` and ``--scan``; required with
``--emit-meta``). The script chose which files to ask about from its own
conclusions and candidates, before any answer existed; a person who answers a
licence no candidate carried can move the text stage 9 report copies to a file
the gate never showed -- a ``doc/LICENSE.bsd`` built into nothing. Stage 9
refuses such a text, and rebuilding stage 7 would not help: the script still
does not read the answer. So the assembled final is searched here with stage 9's
own rule and inputs (``license_text_source.report_text_places``), and a text
from a file outside the gate's scope exits 7 **before the gate is recorded**,
like a name: the report names the file, the licence, and the answers that
brought it in, and the gate asks about that file there and then. The spec may
then decide that file's cell: it is taken as asked one at a time
(``human_decision.mode: individual`` with ``--ordering``) and its
``gate_scope`` becomes ``license-text``. A decision for an outside cell that no
licence's text comes from is still refused (exit 3): the gate never showed it.
Checked after the units hold, since the licences searched are the units'.

CLI: ``apply_conclusion_overrides.py --machine M.json --decisions D.json --out OUT.json
        [--ordering <run>/gate-ordering/conclusion.json]
        [--interpretation interpretation-result.json --scan scan-result.json]
        [--license-ids DIR] [--based-on-path P] [--emit-meta [--inputs-hash H] [--inputs FILE]]``
``based_on.path`` is ``--based-on-path`` when given, and otherwise the place of
``--machine`` inside its run, spelled as it lands (``stages/conclusion-machine.json``
for ``<run>/.staging/stages/`` or ``<run>/stages/``), because invariant I3 looks
for it from the run's root. A ``--machine`` that is not a run's
``stages/conclusion-machine.json`` gives no default: exit 2, give
``--based-on-path``. (The default used to be the file's bare name, which I3
looks for at the run's root and does not find.)
With ``--emit-meta``, ``--out`` must be ``<run>/.staging/conclusion-result.json``:
the final lands at the run root (run-and-manifest.md), and any other path is
refused with exit 3 before anything is written. Without it, ``--out`` is a
rebuild to byte-compare and may be anywhere.
Exit: 0 ok; 2 usage / load; 3 overlay invariant failed, or the final's place
refused (fail-closed);
4 a concluded name to ask again inside the gate (fail-closed; the report names
each cell); 5 the name check could not run (the environment);
6 a file's answer its unit does not hold, or a detected license the unit keeps
that no file is answered with, to ask again inside the gate (fail-closed; the
report names each file and the answers it may take);
7 a licence whose text stage 9 report would copy from a file the gate has not
asked about, to ask about that file inside the gate (fail-closed; the report
names each file, the licence, and the answers that brought it in).

Standard library only (runs with the container python3).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

# hash.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
from hash import hash_path  # noqa: E402
import exception_id  # noqa: E402  (the one place an exception id is spelled)
import units_hold  # noqa: E402  (a unit holds its files' licenses; I21 uses the same rule)
import license_text_source  # noqa: E402  (where stage 9 copies each text from)

# resolvedCell fields carried verbatim from the deterministic cell (the rest --
# candidates / proposal / or_expression -- are deterministic-only and dropped).
# evidence_state is carried even where a person settled the value: that the
# evidence was split stays a fact of the cell, and stage 8 assessment reads this
# file, not the deterministic view (schemas/v1/conclusion-result.json).
KEEP = ("id", "path", "content_hash", "unit", "concluded", "status", "machine_reason_code",
        "evidence", "evidence_state", "gate_scope")

# A cell the gate does not ask about. The value is spelled once, in
# the stage 7 transform.
OUTSIDE = "outside"
# An outside file the gate asked about because an answer moved a licence's
# text to it (exit 7) is recorded as the file a text comes from.
LICENSE_TEXT = "license-text"


class OverlayError(Exception):
    """An overlay invariant failed (fail-closed)."""


# Where the human-confirmed final lands: the run root, beside the other gated
# finals (run-and-manifest.md, the run layout). Stage 8's `based_on` names it
# there, and invariant I3 looks for it there.
FINAL_NAME = "conclusion-result.json"
STAGED_FINAL = f".staging/{FINAL_NAME}"


def staged_path(out):
    """The `.staging/`-rooted path for --out, however --out was spelled.

    finalize.py takes the final name by stripping a leading `.staging/`, so the
    result-meta has to name the file that way whether --out came in absolute,
    run-relative or repo-relative. The final name is fixed, not chosen: the
    only staged path accepted is `.staging/conclusion-result.json`, which lands
    at the run root. Anything else is refused before anything is written -- a
    path elsewhere under `.staging/` (`.staging/stages/`, where the
    deterministic view goes) would land the final where no later stage looks
    for it, and the mismatch would surface only when a later stage's
    `based_on` is checked, after the person's later gates.
    """
    parts = Path(out).parts
    if ".staging" not in parts:
        raise OverlayError(
            f"--out is not under a .staging/ directory, so no final name can be "
            f"derived from it: {out}; write it to <run>/{STAGED_FINAL}"
        )
    staged = Path(*parts[parts.index(".staging"):]).as_posix()
    if staged != STAGED_FINAL:
        raise OverlayError(
            f"--out would land the final at {staged[len('.staging/'):]}, not at the "
            f"run root where the run layout puts it and the next stage reads it: "
            f"{out}; write it to <run>/{STAGED_FINAL}"
        )
    return staged


def read_asked(ordering, machine, spec):
    """id -> ("individual", None) or ("batch", sampled), from the ordering.

    Fails closed when the ordering does not describe this deterministic view,
    and when the spec and the ordering disagree on how a cell was taken.
    """
    asked, hashes = {}, {}
    for item in ordering.get("items") or []:
        mode = {"one-at-a-time": "individual", "approved-once": "batch"}.get(
            item.get("asked"))
        if mode is None:
            raise OverlayError(
                "the ordering does not say how the gate takes its cells (no "
                "'asked' on an item); it was built by an earlier version -- "
                "order the gate again")
        for c in item.get("cells") or []:
            asked[c.get("id")] = mode
            hashes[c.get("id")] = c.get("content_hash")
    sampled = {c.get("id")
               for c in (ordering.get("settled") or {}).get("sample") or []}
    # The cells the gate does not ask about: listed so the ordering
    # still covers the whole view, never shown.
    for c in (ordering.get("not_asked") or {}).get("cells") or []:
        asked[c.get("id")] = "not-asked"
        hashes[c.get("id")] = c.get("content_hash")

    files = {m.get("id"): m for m in machine.get("files", [])}
    if set(files) != set(asked):
        missing = sorted(set(files) - set(asked))[:3]
        extra = sorted(set(asked) - set(files))[:3]
        raise OverlayError(
            "the ordering does not cover this deterministic view's file cells "
            f"(not ordered: {missing}; not in the view: {extra}); order the gate "
            "again from this view")
    for cid, m in files.items():
        if hashes.get(cid) not in (None, m.get("content_hash")):
            raise OverlayError(
                f"cell {cid}: the ordering names another content hash than the "
                "deterministic view; order the gate again from this view")
        if (asked[cid] == "not-asked") != (m.get("gate_scope") == OUTSIDE):
            raise OverlayError(
                f"cell {cid}: the ordering and the deterministic view disagree on "
                "whether the gate asks about it (gate_scope); order the gate "
                "again from this view")

    decided_ids = {d["id"] for d in spec.get("decisions", [])}
    for cid, mode in asked.items():
        if mode == "individual" and cid not in decided_ids:
            raise OverlayError(
                f"cell {cid}: the gate asks it one at a time but the spec has no "
                "decision for it")
        if mode == "batch" and cid in decided_ids:
            raise OverlayError(
                f"cell {cid}: the gate approves it once with the cells the script "
                "settled, yet the spec decides it by itself; if the person found a "
                "sampled file wrong, order the gate again with "
                "--sample-found-error so that way of settling is asked one at a time")
    units = read_asked_units(ordering, machine, decided_ids)
    if "batch" in asked.values() or "batch" in units.values():
        batch = (spec.get("batch_approval") or {}).get("human_decision")
        if not isinstance(batch, dict) or batch.get("action") != "approve":
            raise OverlayError(
                "the gate approves cells once, but the spec carries no "
                "batch_approval.human_decision with action approve")
    how = {cid: (mode, cid in sampled if mode == "batch" else None)
           for cid, mode in asked.items() if mode != "not-asked"}
    how.update({cid: (mode, None) for cid, mode in units.items()})
    return how


def read_asked_units(ordering, machine, decided_ids):
    """unit cell id -> "individual" or "batch": how the person took each unit."""
    listed = (ordering.get("settled") or {}).get("units")
    if not isinstance(listed, list):
        raise OverlayError(
            "the ordering lists no distribution units, so the approval was given "
            "without their conclusions on screen; it was built by an earlier "
            "version -- order the gate again")
    shown = {u.get("id"): u.get("concluded") for u in listed}
    if shown != {m.get("id"): m.get("concluded") for m in machine.get("units", [])}:
        raise OverlayError(
            "the ordering's distribution units and their conclusions are not this "
            "deterministic view's; order the gate again from this view")
    how = {}
    for unit in listed:
        cid = unit.get("id")
        if cid in decided_ids:
            how[cid] = "individual"
        elif unit.get("asked") == "approved-once":
            how[cid] = "batch"
        else:
            raise OverlayError(
                f"cell {cid}: the gate asks about this unit by itself but the spec "
                "has no decision for it")
    return how


def _outside_cell(mcell, decisions):
    """A cell the gate does not ask about: the script's value, as it stands.

    Where the script left the value open, NOASSERTION says so; the status stays
    the script's, so the final never claims a person decided it.
    """
    cid = mcell.get("id")
    if cid in decisions:
        raise OverlayError(
            f"cell {cid}: the spec decides it, but the gate does not ask about "
            "it (gate_scope outside: not built into a unit you provide and not "
            "where a licence's full text comes from), so no person was shown it")
    cell = {k: mcell[k] for k in KEEP if k in mcell}
    if mcell.get("status") != "decided" or cell.get("concluded") is None:
        cell["concluded"] = "NOASSERTION"
    return cell


def _final_cell(mcell, decisions, asked=None, batch=None, text_asked=False):
    """``text_asked``: an outside cell with a decision is taken as asked
    because a licence's text comes from it (exit 7); whether one does is
    checked once the final is assembled (``apply_overrides``)."""
    individual = False
    if mcell.get("gate_scope") == OUTSIDE:
        if not (text_asked and mcell.get("id") in decisions):
            return _outside_cell(mcell, decisions)
        mcell = {**mcell, "gate_scope": LICENSE_TEXT}
        individual = asked is not None
    cell = {k: mcell[k] for k in KEEP if k in mcell}
    cell["status"] = "decided"
    cid = mcell.get("id")
    how = (asked or {}).get(cid) if cid else None
    if how and how[0] == "batch":
        cell["human_decision"] = {**batch, "mode": "batch"}
        if how[1] is not None:
            cell["human_decision"]["sampled"] = how[1]
    elif cid in decisions:
        d = decisions[cid]
        want = d.get("content_hash")
        if want is not None and mcell.get("content_hash") not in (None, want):
            raise OverlayError(
                f"cell {cid}: grounds hash moved (spec {want} != deterministic "
                f"{mcell.get('content_hash')}); re-review"
            )
        if "human_decision" not in d:
            raise OverlayError(f"cell {cid}: decision has no human_decision")
        if "concluded" in d:
            cell["concluded"] = d["concluded"]
        cell["human_decision"] = d["human_decision"]
        if how or individual:
            cell["human_decision"] = {**d["human_decision"], "mode": "individual"}
    else:
        if mcell.get("status") != "decided":
            raise OverlayError(
                f"cell {cid}: deterministic status is {mcell.get('status')!r} but no "
                "decision was given; the final must resolve every open cell"
            )
    if cell.get("concluded") in (None, "NOASSERTION"):
        raise OverlayError(
            f"cell {cid}: concluded is {cell.get('concluded')!r}; the final "
            "must not keep null/NOASSERTION"
        )
    return cell


def apply_overrides(machine, spec, machine_hash, based_on_path, ordering=None,
                    text_rule=None):
    """The final. ``text_rule`` is ``(findings, sources)`` for the search stage 9
    report makes (``--interpretation`` and ``--scan``); with it, a decision for
    an outside file cell is taken when a licence's text comes from that file,
    and refused when none does."""
    decisions = {d["id"]: d for d in spec.get("decisions", [])}
    seen = set()
    asked = read_asked(ordering, machine, spec) if ordering is not None else None
    batch = (spec.get("batch_approval") or {}).get("human_decision")

    files = []
    for m in machine.get("files", []):
        files.append(_final_cell(m, decisions, asked, batch,
                                 text_asked=text_rule is not None))
        seen.add(m.get("id"))
    units = []
    for m in machine.get("units", []):
        units.append(_final_cell(m, decisions, asked, batch))
        seen.add(m.get("id"))
    package = _final_cell(machine["package"], decisions)
    seen.add(machine["package"].get("id"))

    unknown = [i for i in decisions if i not in seen]
    if unknown:
        raise OverlayError(f"decision(s) for unknown cell id(s): {', '.join(sorted(unknown))}")

    # refresh resolution_view from the final values (entries/origins preserved,
    # concluded taken from the decided file cell, else the unit's value).
    file_by_hash = {c["content_hash"]: c for c in files if "content_hash" in c}
    unit_by_name = {c["unit"]: c for c in units if "unit" in c}
    view = []
    for e in machine.get("resolution_view", []):
        fc = file_by_hash.get(e.get("content_hash"))
        if fc is not None:
            value = fc["concluded"]
        else:
            uc = unit_by_name.get(e.get("unit"))
            value = uc["concluded"] if uc else "NOASSERTION"
        view.append({**e, "concluded": value})

    final = {
        "schema_version": machine.get("schema_version", "1"),
        "based_on": {"path": based_on_path, "content_hash": machine_hash},
        "files": files,
        "units": units,
        "package": package,
        "annotations": spec.get("annotations", []),
    }
    if view:
        final["resolution_view"] = view
    if text_rule is not None:
        places = {p["path"] for p in license_text_source.report_text_places(
            final, *text_rule)}
        moved = {m.get("id") for m in machine.get("files", [])
                 if m.get("gate_scope") == OUTSIDE}
        for cell in files:
            if cell.get("id") in moved and cell.get("gate_scope") == LICENSE_TEXT \
                    and cell.get("path") not in places:
                raise OverlayError(
                    f"cell {cell['id']}: the spec decides it, but the gate does not "
                    "ask about it (gate_scope outside: not built into a unit you "
                    "provide, and no licence's text comes from it with these "
                    "answers), so no person was shown it")
    return final


TEXT_SOURCE_OPTIONS = ("answer-text-file", "answer-again", "close")


def text_sources_report(final, findings, sources):
    """The files stage 9 report would copy a licence's text from that the gate
    has not asked about, as the gate asks about them (screen
    conclusion-text-source): one entry per file and licence, with the answers
    that brought the licence in -- the cells a person answered with it, or,
    when no person did, the units that conclude to it."""
    by_path = {c.get("path"): c for c in final.get("files", [])}
    out, listed = [], set()
    for place in license_text_source.report_text_places(final, findings, sources):
        cell = by_path.get(place["path"])
        if cell is None or cell.get("gate_scope") != OUTSIDE:
            continue
        key = (place["path"], place["license"])
        if key in listed:
            continue
        listed.add(key)
        lic = place["license"]

        def answered_with(c):
            decision = c.get("human_decision") or {}
            return (decision.get("action") not in (None, "approve")
                    and lic in license_text_source.decompose(c.get("concluded") or ""))
        brought = ([{"cell": c.get("id"), "path": c.get("path"),
                     "answered": c.get("concluded")}
                    for c in final.get("files", []) if answered_with(c)]
                   + [{"cell": u.get("id"), "unit": u.get("unit"),
                       "answered": u.get("concluded")}
                      for u in final.get("units", []) if answered_with(u)])
        if not brought:
            brought = [{"cell": u.get("id"), "unit": u.get("unit"),
                        "answered": u.get("concluded")}
                       for u in final.get("units", [])
                       if lic in license_text_source.decompose(u.get("concluded") or "")]
        out.append({"file": place["path"], "file_cell": cell.get("id"),
                    "license": lic, "text_id": place["text_id"],
                    "brought_by": brought, "options": list(TEXT_SOURCE_OPTIONS)})
    return out


# The answers a person may give when a file's answer is not held by its unit, in
# the order the screen numbers them (gate-screens.json, conclusion-unit-holds).
UNIT_HOLDS_OPTIONS = ("answer-file-again", "answer-unit-again", "close")


def unit_holds_report(final):
    """The files whose answer their unit's conclusion leaves out, as the gate asks
    them again: one entry per file and unit, every missing license named."""
    file_ids = {c.get("content_hash"): c.get("id") for c in final.get("files", [])}
    unit_ids = {c.get("unit"): c.get("id") for c in final.get("units", [])}
    found, _ = units_hold.gaps(final)
    asked = {}
    for g in found:
        key = (g["unit"], g["path"])
        if key not in asked:
            asked[key] = {
                "file": g["path"],
                "file_cell": file_ids.get(g["content_hash"]),
                "answered": g["file_concluded"],
                "unit": g["unit"],
                "unit_cell": unit_ids.get(g["unit"]),
                "unit_concluded": g["unit_concluded"],
                "missing": [],
                "options": list(UNIT_HOLDS_OPTIONS),
            }
        asked[key]["missing"].append(g["missing"])
    return list(asked.values())


def unit_extras_report(final):
    """The files the scanner read a license in that their unit still carries and
    no file of the unit is answered with, as the gate asks them again (screen
    conclusion-unit-extras): one entry per file and unit, every such license
    named."""
    file_ids = {c.get("content_hash"): c.get("id") for c in final.get("files", [])}
    unit_ids = {c.get("unit"): c.get("id") for c in final.get("units", [])}
    found, _ = units_hold.extras(final)
    asked = {}
    for g in found:
        key = (g["unit"], g["path"])
        if key not in asked:
            asked[key] = {
                "file": g["path"],
                "file_cell": file_ids.get(g["content_hash"]),
                "answered": g["file_concluded"],
                "unit": g["unit"],
                "unit_cell": unit_ids.get(g["unit"]),
                "unit_concluded": g["unit_concluded"],
                "extra": [],
                "options": list(UNIT_HOLDS_OPTIONS),
            }
        asked[key]["extra"].append(g["extra"])
    return list(asked.values())


NAMES_CHECK = Path(__file__).resolve().parent / "check_concluded_names.py"


UNITS_RECORD = Path(".side") / "asked" / "conclusion-units.json"
TEXT_RECORD = Path(".side") / "asked" / "conclusion-text-sources.json"


MACHINE_NAME = "conclusion-machine.json"
MACHINE_IN_RUN = f"stages/{MACHINE_NAME}"


def machine_in_run(machine):
    """``stages/conclusion-machine.json`` when ``machine`` is a run's
    deterministic view (``<run>/stages/`` or ``<run>/.staging/stages/``), else
    None: the address ``based_on`` names it by, from the run's root."""
    path = Path(machine).resolve()
    if path.name != MACHINE_NAME or path.parent.name != "stages":
        return None
    return MACHINE_IN_RUN


def run_of(out):
    """The run directory when ``out`` is the run's staged final, else None."""
    out = Path(out).resolve()
    if out.name == FINAL_NAME and out.parent.name == ".staging":
        return out.parent.parent
    return None


def record_units(run, report):
    """Keep the report of files their unit does not hold in the run, at
    ``<run>/.side/asked/conclusion-units.json``: the screens that ask them
    again read the file, its answer, the unit and the licenses from there
    (``render_gate_screen.py --run <run> --path <file>``), not from text
    passed to the screen."""
    path = Path(run) / UNITS_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def record_text_sources(run, report):
    """Keep the report of files a licence's text would come from that the gate
    has not asked about in the run, at
    ``<run>/.side/asked/conclusion-text-sources.json``: the screen that asks
    about each reads the file, the licence and the answers from there."""
    path = Path(run) / TEXT_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"text_sources": report}, indent=1,
                               ensure_ascii=False) + "\n", encoding="utf-8")


def run_names_check(license_ids, target, run=None):
    """check_concluded_names.py --final over the assembled file: its exit code and
    its report (which names to ask again, or why the check could not run). With
    ``run``, the check also records the names it asks again in the run."""
    command = [sys.executable, str(NAMES_CHECK), "--license-ids", str(license_ids),
               "--final", str(target)]
    if run is not None:
        command += ["--run", str(run)]
    proc = subprocess.run(command, capture_output=True, text=True)
    sys.stderr.write(proc.stderr)
    return proc.returncode, proc.stdout


def main(argv=None):
    ap = argparse.ArgumentParser(prog="apply_conclusion_overrides.py")
    ap.add_argument("--machine", required=True, help="conclusion-machine.json")
    ap.add_argument("--decisions", required=True, help="the human-decision spec JSON")
    ap.add_argument("--out", required=True,
                    help="output conclusion-result.json; with --emit-meta it must be "
                         f"<run>/{STAGED_FINAL} (anything else exits 3, nothing written)")
    ap.add_argument("--ordering", help="the run's gate-ordering/conclusion.json; "
                    "records in every file and unit cell whether it was decided one "
                    "at a time or approved once")
    ap.add_argument("--interpretation", help="interpretation-result.json; with "
                    "--scan, checks that every licence's text comes from a file "
                    "the gate asked about (required with --emit-meta)")
    ap.add_argument("--scan", help="scan-result.json (the scanner's source-or-not "
                    "classification, for the same check)")
    ap.add_argument("--based-on-path", help="based_on.path value (default: --machine's "
                    f"place in its run, {MACHINE_IN_RUN}; exit 2 when it is not there)")
    ap.add_argument("--license-ids", help="pinned SPDX id registry dir; runs the id check when given")
    ap.add_argument("--emit-meta", action="store_true", help="print a stage-result-meta for finalize_and_record.py")
    ap.add_argument("--inputs-hash", help="inputs_hash for the emitted result-meta (= the deterministic pass's)")
    ap.add_argument("--inputs", metavar="FILE",
                    help="the freshness key's components as JSON (= the script "
                         "pass's), carried into the emitted result-meta so the "
                         "ledger entry holds the key and its components together "
                         "(invariant I5 re-folds them)")
    args = ap.parse_args(argv)

    # The final's place is checked before anything is read or written: a
    # result-meta naming any other place would have finalize land it where the
    # next stage does not look (see staged_path). Without --emit-meta the file is
    # a rebuild to compare against ("How to re-check it") and may go anywhere.
    staged = None
    if args.emit_meta:
        try:
            staged = staged_path(args.out)
        except OverlayError as e:
            print(f"apply_conclusion_overrides: {e}", file=sys.stderr)
            return 3

    if bool(args.interpretation) != bool(args.scan) or (
            args.emit_meta and not args.interpretation):
        print("apply_conclusion_overrides: give --interpretation and --scan "
              "together; a gate is recorded (--emit-meta) only after the check "
              "they make (every licence's text from a file the gate asked about)",
              file=sys.stderr)
        return 2
    try:
        machine = json.loads(Path(args.machine).read_text(encoding="utf-8"))
        spec = json.loads(Path(args.decisions).read_text(encoding="utf-8"))
        ordering = (json.loads(Path(args.ordering).read_text(encoding="utf-8"))
                    if args.ordering else None)
        text_rule = None
        if args.interpretation:
            interp = json.loads(Path(args.interpretation).read_text(encoding="utf-8"))
            scan = json.loads(Path(args.scan).read_text(encoding="utf-8"))
            text_rule = ({f["path"]: f for f in interp.get("file_findings") or []},
                         license_text_source.scanner_sources(scan))
    except Exception as e:  # noqa: BLE001
        print(f"apply_conclusion_overrides: load error: {e}", file=sys.stderr)
        return 2

    machine_hash = hash_path(args.machine)
    based_on_path = args.based_on_path or machine_in_run(args.machine)
    if based_on_path is None:
        print(f"apply_conclusion_overrides: --machine {args.machine} is not a run's "
              f"{MACHINE_IN_RUN}, so based_on has no address to default to: give "
              f"--based-on-path", file=sys.stderr)
        return 2

    try:
        final = apply_overrides(machine, spec, machine_hash, based_on_path, ordering,
                                text_rule)
    except OverlayError as e:
        print(f"apply_conclusion_overrides: {e}", file=sys.stderr)
        return 3
    except (KeyError, TypeError) as e:
        print(f"apply_conclusion_overrides: malformed input: {e}", file=sys.stderr)
        return 2

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(final, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    # Counted per kind of cell, never added up: one sum over files, units and the
    # package can be read on an approval screen as a count of files.
    def decided_by_person(cells, mode=None):
        return sum(1 for c in cells if "human_decision" in c
                   and (mode is None or c["human_decision"].get("mode") == mode))
    counts = (f"files={len(final['files'])}, "
              f"files_decided_one_at_a_time={decided_by_person(final['files'], 'individual')}, "
              f"files_approved_once={decided_by_person(final['files'], 'batch')}"
              if ordering is not None else
              f"files={len(final['files'])}, "
              f"files_with_a_decision={decided_by_person(final['files'])}")
    unit_counts = (f"units_decided_one_at_a_time={decided_by_person(final['units'], 'individual')}, "
                   f"units_approved_once={decided_by_person(final['units'], 'batch')}"
                   if ordering is not None else
                   f"units_with_a_decision={decided_by_person(final['units'])}")
    print(
        f"wrote {out} ({counts}, units={len(final['units'])}, "
        f"{unit_counts}, "
        f"package_decision={decided_by_person([final['package']])}, "
        f"resolution_view={len(final.get('resolution_view', []))})",
        file=sys.stderr,
    )

    if args.license_ids:
        rc, report = run_names_check(args.license_ids, out, run_of(out))
        if rc == 1:
            # Printed, not only logged: the orchestrator reads which cells to ask
            # again from it. The gate is not closed -- do not record it.
            sys.stdout.write(report)
            print("apply_conclusion_overrides: a concluded name has to be asked again "
                  "inside this gate; the gate is not closed (fail closed)", file=sys.stderr)
            return 4
        if rc != 0:
            sys.stdout.write(report)
            print("apply_conclusion_overrides: the name check could not run -- the "
                  "environment, not an answer (fail closed)", file=sys.stderr)
            return 5

    ask_again = unit_holds_report(final)
    keeps = unit_extras_report(final)
    if ask_again or keeps:
        # Printed, not only logged: the orchestrator puts each up on the
        # conclusion-unit-holds or conclusion-unit-extras screen, whose values
        # are read from the copy kept in the run. The gate is not closed -- do
        # not record it.
        gaps = {"unit_holds": ask_again, "unit_extras": keeps}
        if run_of(out) is not None:
            record_units(run_of(out), gaps)
        sys.stdout.write(json.dumps(gaps, indent=1, ensure_ascii=False) + "\n")
        print("apply_conclusion_overrides: a distribution unit's conclusion and "
              "its files' answers do not hold the same licenses (a file's answer "
              "the unit leaves out, or a detected license the unit keeps that no "
              "file is answered with) and have to be asked again inside this "
              "gate; the gate is not closed (fail closed)", file=sys.stderr)
        return 6

    unasked = text_sources_report(final, *text_rule) if text_rule else []
    if unasked:
        # Printed, not only logged: the orchestrator puts each up on the
        # conclusion-text-source screen, whose values are read from the copy
        # kept in the run. The gate is not closed -- do not record it.
        if run_of(out) is not None:
            record_text_sources(run_of(out), unasked)
        sys.stdout.write(json.dumps({"text_sources": unasked}, indent=1,
                                    ensure_ascii=False) + "\n")
        print("apply_conclusion_overrides: stage 9 report would copy a licence's "
              "text from a file this gate has not asked about (an answer moved "
              "the text there); ask about that file inside this gate; the gate "
              "is not closed (fail closed)", file=sys.stderr)
        return 7

    if args.emit_meta:
        content_hash = hash_path(out)
        # `written[].path` is the *staged* path: finalize.py strips a leading
        # `.staging/` to get the final name, so a path that does not start there
        # gives it nothing to strip and no final name to land on (delegation.md,
        # stage-result-meta). --out may be absolute or repo-relative, so the
        # staged path was derived (and its place checked) before anything was
        # written, at the top of main.
        meta = {
            "schema_version": "1",
            "stage": "conclusion",
            "outcome": "success",
            "completeness": "complete",
            "markers": [],
            "inputs_hash": args.inputs_hash or "sha256:UNSET",
            "written": [{"path": staged, "content_hash": content_hash, "role": "primary"}],
            # The length of the list the gate copies (see the module docstring).
            "exception_count": len(machine.get("carried_exceptions") or []),
        }
        # The key and its components travel together: I5 re-folds
        # the components to check the key, and a ledger entry carrying only the
        # key gives it nothing to fold. This pass reuses the deterministic pass's key,
        # so it reuses its components too -- they are handed in rather than
        # recomputed here.
        if args.inputs:
            try:
                meta["inputs"] = json.loads(Path(args.inputs).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                print(f"apply_conclusion_overrides: --inputs load error: {e}",
                      file=sys.stderr)
                return 2
        print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
