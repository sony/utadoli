#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""conclusion (stage 7) deterministic transform -- the deterministic view.

Fills the concluded cells (file / unit / package) by the decision precedence
(self-declaration > confident detection > inheritance > NOASSERTION), keeps
choice expressions unresolved at file level, and emits the resolution view for
report's binary embedding. 1:1 with the rules in this skill's SKILL.md.
Match nature: category 2 = match_type in {license-text,
license-notice} AND match_coverage = 100 AND not a brought-in text; category 3
never decides a value and is never dropped. An OR choice is left for a person
to elect.

Inputs are explicit file paths (the orchestrator owns staging, finalize,
ledger, and the manual-approval gate -- this script only produces the deterministic view):

  transform_conclusion.py --aggregation aggregation-result.json \
      --interpretation interpretation-result.json --scan scan-result.json \
      --out OUT.json

Every file cell also says whether stage 7's gate asks a person about it
(`gate_scope`): a file built into a distribution unit, or the file stage 9
report takes a licence's full text from, is asked; any other file is not, and
neither is the package cell. When a distribution unit was not traced, which files
went into it is unknown and every file is asked. --scan is read only for the
scanner's source-or-not classification, which the full-text rule needs.

Standard library only (runs with the container python3).
"""
import argparse
import json
import sys
from pathlib import Path

# exception_id.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
import exception_id  # noqa: E402  (the one place an exception id is spelled)
import license_text_source  # noqa: E402  (the full-text rule, shared with stage 9)

TOOL = "transform_conclusion.py"
TOOL_VERSION = "1.1.0"

CATEGORY2_MATCH_TYPES = ("license-text", "license-notice")


def loc_str(location):
    return f"{location['start_line']}-{location['end_line']}"


def detection_detail(det, with_match_type=False):
    sc = det.get("scancode", {}) or {}
    detail = f"matcher={sc.get('matcher')} match_coverage={sc.get('match_coverage')}"
    if with_match_type and det.get("match_type"):
        detail += f" match_type={det['match_type']}"
    # A detection whose text the scanner brought in from a referenced file
    # (e.g. a line that sends the reader to the copyright in another header)
    # carries resolved_from; surface it so
    # the gate reads a cross-file reference as such, not as the file's own basis.
    # This is why such a match is
    # never confident (category 3; is_category2 excludes resolved_from) -- the
    # detail now says where the text actually lives.
    if det.get("resolved_from"):
        detail += f" resolved_from={det['resolved_from']}"
    return detail


def detection_evidence(finding, det, with_match_type=False):
    return {
        "kind": "detection",
        "path": finding["path"],
        "content_hash": finding["content_hash"],
        "location": loc_str(det["location"]),
        "expression": det["expression"],
        "detail": detection_detail(det, with_match_type),
    }


def scanner_license_facts(marker):
    """The scanner's own facts about the matched key, or None.

    Carried so the gate can say what the scanner was pointing at instead of
    leaving the person to look the key up. Absent for a run whose scan result
    does not carry the facts, and then the evidence keeps the shape it had.
    """
    block = marker.get("scancode") or {}
    if block.get("category") is None:
        return None
    facts = {"raw": marker["raw"], "category": block["category"]}
    for name in ("is_unknown", "is_generic"):
        if block.get(name) is not None:
            facts[name] = bool(block[name])
    if block.get("licensedb_url"):
        facts["licensedb_url"] = block["licensedb_url"]
    return facts


def marker_evidence(finding, marker):
    evidence = {
        "kind": "marker",
        "path": finding["path"],
        "content_hash": finding["content_hash"],
        "location": loc_str(marker["location"]),
        "detail": f"marker_category={marker['marker_category']}",
    }
    facts = scanner_license_facts(marker)
    if facts:
        evidence["scanner_license"] = facts
    return evidence


def declaration_evidence(decl, kind):
    scope = decl["scope"]
    detail = "scope=package" if scope["kind"] == "package" else f"scope={scope['kind']}:{scope['target']}"
    return {
        "kind": kind,
        "path": decl["location"]["path"],
        "content_hash": decl["content_sha256"],
        "location": f"{decl['location']['lines'][0]}-{decl['location']['lines'][1]}",
        "expression": decl["expression"],
        "source_kind": decl["source_kind"],
        "detail": detail,
    }


def is_category2(det):
    """Category 2: full text or notice, whole rule matched, own body."""
    sc = det.get("scancode", {}) or {}
    return (
        det.get("match_type") in CATEGORY2_MATCH_TYPES
        and sc.get("match_coverage") == 100
        and not det.get("resolved_from")
    )


def package_top(findings):
    import re

    for f in findings:
        m = re.match(r"^(materials/upstream/[^/]+/)", f["path"])
        if m:
            return m.group(1)
    raise SystemExit("cannot determine the materials/upstream/<topdir>/ prefix")


#: Declaration kinds stage 5 records for what a file says but that no file
#: inherits from (a licence text in a README, a manual page, a document).
#: Stage 7 drops them before inheriting; where one disagrees with what the
#: files beside it inherit, the gate's ordering asks about those files
#: (`order_gate_items.py`).
NOT_INHERITED_KINDS = ("other-file",)


def inherited_from(declarations):
    """The declarations a file can inherit from."""
    return [d for d in declarations if d.get("source_kind") not in NOT_INHERITED_KINDS]


BUILD_GENERATED = "materials/build-generated/"


def place_in_source_tree(path, prefix):
    """Where a file sits in the source tree, for finding what covers it.

    A build-generated file keeps its build-tree path under its own partition
    (``materials/build-generated/zlib-1.3/contrib/x/gen.h``), so a subtree
    declaration of the source tree (``contrib/x``) never matched it and the
    file fell through to the package declaration. When the build tree's top
    directory is the source tree's, read the path as the same place in the
    source tree. Any other top directory (an out-of-tree build) has no place
    there and keeps its own path, which only the package declaration covers.
    """
    if not path.startswith(BUILD_GENERATED):
        return path
    top = prefix.removeprefix("materials/upstream/")
    rest = path[len(BUILD_GENERATED):]
    if top and rest.startswith(top):
        return prefix + rest[len(top):]
    return path


def covering_declarations(path, prefix, declarations):
    """Every declaration of the nearest scope covering the path -- the nearest
    subtree, else the package -- and the reason inheriting from it is named
    by. More than one expression among them is a conflict stage 5 recorded,
    and the script does not pick one."""
    path = place_in_source_tree(path, prefix)
    best, best_len = None, -1
    for d in declarations:
        scope = d["scope"]
        if scope["kind"] == "subtree":
            target = scope["target"]
            if path.startswith(prefix + target + "/") and len(target) > best_len:
                best, best_len = target, len(target)
    if best is not None:
        return ([d for d in declarations
                 if d["scope"]["kind"] == "subtree" and d["scope"]["target"] == best],
                "inherited-from-enclosing-license-file")
    package = [d for d in declarations if d["scope"]["kind"] == "package"]
    if package:
        return package, "inherited-from-package-declaration"
    return [], None


def rolled_up_state(states):
    """One state for a cell composed of lower-grain cells.

    Unlike a file cell, this one is the heaviest taken plainly: a unit with one
    disagreeing constituent has a disagreement in it, and one with a constituent
    that rests on nothing has a hole in it. A unit made of no cells at all has
    nothing behind it either, so it is `missing` rather than `current`.
    """
    for heavy in ("conflicting", "missing"):
        if heavy in states:
            return heavy
    return "current" if states else "missing"


def mark_evidence_states(concluded, evidence):
    """Write each evidence's own state, and return the cell's.

    Derived from the evidence itself, not from the reason code: the reason code
    says how the value was decided, and this says what the evidence behind that
    value looks like. Deriving one from the other would make the pair say the
    same thing twice.

    A marker carries no expression -- the scanner matched something it could not
    name -- so it is `missing` whatever the cell concluded. An expression that
    disagrees with the concluded value is `conflicting`, and such a cell can
    still be `decided`.
    When the cell concluded nothing (NOASSERTION), nothing here is supporting a
    value, so no entry is `current` and the split is whether the evidence
    disagrees with itself.

    The entries are marked in place, which also marks the same objects where a
    `candidates[].ref` shares one. That is the state of that evidence either
    way, and the schema carries `state` on every evidenceRef.
    """
    named = {e.get("expression") for e in evidence
             if e.get("kind") != "marker" and e.get("expression")}
    states = []
    for entry in evidence:
        expression = entry.get("expression")
        if entry.get("kind") == "marker" or not expression:
            state = "missing"
        elif concluded in (None, "NOASSERTION"):
            # The cell concluded nothing, so nothing here is holding a value up:
            # an inherited expression sitting beside an unnamed marker is a
            # candidate, not support. What is left to tell apart is whether the
            # evidence disagrees with itself or simply falls short.
            state = "conflicting" if len(named) > 1 else "missing"
        elif expression != concluded:
            state = "conflicting"
        else:
            state = "current"
        entry["state"] = state
        states.append(state)
    # The cell's own state is not the heaviest of the three taken blindly.
    # `missing` means the cell has nothing to rest on, so it is read off the
    # absence of a supporting entry -- a cell that has one and also carries a
    # marker does rest on something. Reading it as "heaviest wins" would make a
    # cell `missing` while its detection agrees with the declaration, which is
    # the opposite of what the word says.
    if "conflicting" in states:
        return "conflicting"
    return "current" if "current" in states else "missing"


def declaration_conflict_cell(finding, covering, inherit_reason, detections,
                              markers, cell):
    """A file whose covering scope holds declarations that disagree.

    The file's own full text or notice, alone in it, still decides (rank 2
    over inheritance) -- and is asked one at a time as an override of a
    disagreeing inheritance. Anything else waits for a person, with every
    detected and every declared expression as a candidate and no proposal:
    which declaration the scope means is the person's call.
    """
    inherit_evs = [declaration_evidence(d, "inheritance") for d in covering]
    marker_evs = [marker_evidence(finding, m) for m in markers]
    exprs = []
    for d in detections:
        if d["expression"] not in exprs:
            exprs.append(d["expression"])
    first_of = {e: next(d for d in detections if d["expression"] == e) for e in exprs}
    cat2 = [d for d in detections if is_category2(d)]
    if len(exprs) == 1 and cat2:
        return cell(
            "confident-detection-over-inheritance",
            exprs[0],
            "decided",
            [detection_evidence(finding, cat2[0], with_match_type=True)]
            + inherit_evs + marker_evs,
        )
    candidates = [
        {"value": e, "from": "detection",
         "ref": detection_evidence(finding, first_of[e], with_match_type=True)}
        for e in exprs
    ]
    seen = set()
    for d, ev in zip(covering, inherit_evs):
        if d["expression"] in seen:
            continue
        seen.add(d["expression"])
        candidates.append({"value": d["expression"], "from": inherit_reason, "ref": ev})
    evidence = ([detection_evidence(finding, first_of[e], with_match_type=True)
                 for e in exprs] + inherit_evs + marker_evs)
    return cell("declaration-conflict", "NOASSERTION", "pending", evidence,
                candidates=candidates)


def conclude_file(finding, prefix, declarations):
    """One fileFinding -> one file x concluded cell."""
    # id label: upstream files relative to the upstream top dir; files from
    # other partitions (e.g. materials/build-generated/, incorporated captured
    # files) keep their partition-qualified path
    if finding["path"].startswith(prefix):
        rel = finding["path"][len(prefix):]
    else:
        rel = finding["path"].removeprefix("materials/")
    covering, inherit_reason = covering_declarations(finding["path"], prefix, declarations)
    split = len({d["expression"] for d in covering}) > 1
    decl = covering[0] if covering and not split else None
    inherit_ev = declaration_evidence(decl, "inheritance") if decl else None

    detections = [l for l in finding["licenses"] if l["kind"] == "detection"]
    markers = [
        l
        for l in finding["licenses"]
        if l["kind"] == "marker" and l["marker_category"] != "not-a-license"
    ]

    def cell(reason, concluded, status, evidence, candidates=None, proposal=None):
        c = {
            "id": exception_id.conclusion_file(rel, reason),
            "path": finding["path"],
            "content_hash": finding["content_hash"],
            "concluded": concluded,
            "status": status,
            "machine_reason_code": reason,
            "evidence": evidence,
            "evidence_state": mark_evidence_states(concluded, evidence),
        }
        if candidates:
            c["candidates"] = candidates
        if proposal:
            c["proposal"] = proposal
        return c

    if split:
        return declaration_conflict_cell(finding, covering, inherit_reason,
                                         detections, markers, cell)

    # No detection at all.
    if not detections:
        if markers:
            # Marker(s) only, no clean detection -> pending (unresolved-marker).
            evidence = ([inherit_ev] if inherit_ev else []) + [
                marker_evidence(finding, m) for m in markers
            ]
            proposal = None
            if decl:
                proposal = {
                    "value": decl["expression"],
                    "why": "no clean detection; only an unidentified/unresolved "
                    "license marker; inherit the covering declaration pending "
                    "human confirmation",
                    "basis": ["evidence kind=marker", "evidence kind=inheritance"],
                }
            return cell("unresolved-marker", "NOASSERTION", "pending", evidence, proposal=proposal)
        if decl:
            return cell(inherit_reason, decl["expression"], "decided", [inherit_ev])
        return cell(
            "no-evidence",
            "NOASSERTION",
            "pending",
            [],
            proposal=None,
        )

    # Distinct detected expressions, in first-seen order.
    exprs = []
    for d in detections:
        if d["expression"] not in exprs:
            exprs.append(d["expression"])
    first_of = {e: next(d for d in detections if d["expression"] == e) for e in exprs}
    # Markers coexisting with clean detections stay visible as evidence notes
    # (never dropped); alone they would have made the cell pending above.
    marker_evs = [marker_evidence(finding, m) for m in markers]

    def conflict_cell(proposal_value, why, basis):
        evidence = [detection_evidence(finding, first_of[e], with_match_type=True) for e in exprs]
        if inherit_ev:
            evidence.append(inherit_ev)
        evidence.extend(marker_evs)
        candidates = [
            {
                "value": e,
                "from": "detection",
                "ref": detection_evidence(finding, first_of[e], with_match_type=True),
            }
            for e in exprs
        ]
        if decl:
            candidates.append(
                {"value": decl["expression"], "from": inherit_reason, "ref": inherit_ev}
            )
        return cell(
            "conflict-cross-source",
            "NOASSERTION",
            "pending",
            evidence,
            candidates=candidates,
            proposal={"value": proposal_value, "why": why, "basis": basis},
        )

    if len(exprs) > 1:
        # Detections assert different expressions: the script does not decide
        # (dissenting category-3 findings are never dropped).
        cat2 = [e for e in exprs if any(is_category2(d) for d in detections if d["expression"] == e)]
        if cat2:
            why = (
                "multiple detections assert different expressions in one file; "
                f"the full-text/notice match ({cat2[0]}) is the most confident "
                "but the dissenting findings must be confirmed by a person"
            )
            return conflict_cell(cat2[0], why, ["candidate from=detection"])
        why = (
            "multiple detections assert different expressions in one file and "
            "none is a confident full-text/notice match; confirm which applies"
        )
        proposal_value = decl["expression"] if decl else exprs[0]
        basis = ["candidate from=" + inherit_reason] if decl else ["candidate from=detection"]
        return conflict_cell(proposal_value, why, basis)

    expr = exprs[0]
    rep = first_of[expr]

    if decl and expr == decl["expression"]:
        return cell(
            "detection-matches-declaration",
            expr,
            "decided",
            [detection_evidence(finding, rep), inherit_ev] + marker_evs,
        )

    cat2_dets = [d for d in detections if is_category2(d)]
    if decl:
        if cat2_dets:
            # Precedence 2 beats 3; keep the disagreeing
            # inheritance in evidence and present item by item at the gate.
            return cell(
                "confident-detection-over-inheritance",
                expr,
                "decided",
                [detection_evidence(finding, cat2_dets[0], with_match_type=True), inherit_ev]
                + marker_evs,
            )
        why = (
            "the only detection is a weak match (reference, clue, partial, or a "
            "text brought in from a referenced file), not confident enough to "
            "override the covering declaration; confirm, then resolve"
        )
        return conflict_cell(decl["expression"], why, ["candidate from=" + inherit_reason])

    if cat2_dets:
        return cell(
            "confident-detection",
            expr,
            "decided",
            [detection_evidence(finding, cat2_dets[0], with_match_type=True)] + marker_evs,
        )
    # Weak evidence only and nothing to inherit: cannot decide.
    return conflict_cell(expr, "only weak matches and no covering declaration", ["candidate from=detection"])


def conclude_units(agg, interp, file_cells, declarations):
    """unit x concluded: compose from the constituent files."""
    cells_by_hash = {}
    for c in file_cells:
        cells_by_hash.setdefault(c["content_hash"], c)
    package_decl = next((d for d in declarations if d["scope"]["kind"] == "package"), None)

    unit_cells = []
    for iu in interp["units"]:
        name = iu["unit"]
        agg_unit = next((u for u in agg.get("units", []) if u["unit"] == name), None)
        license_set = list(agg_unit.get("license_set", [])) if agg_unit else []

        evidence = []
        if package_decl:
            evidence.append(declaration_evidence(package_decl, "inheritance"))
        # Detection samples: the first three detected constituent files.
        samples = 0
        for b in iu["binaries"]:
            for i in b["involved_files"]:
                if samples >= 3:
                    break
                if i.get("origin") == "build-environment" or i["detection_status"] != "detected":
                    continue
                fc = cells_by_hash.get(i["content_hash"])
                if not fc:
                    continue
                det_ev = next((e for e in fc["evidence"] if e["kind"] == "detection"), None)
                if det_ev:
                    evidence.append(det_ev)
                    samples += 1

        # The unit's evidence state comes from the cells it is made of, not
        # from the three sampled detections above.
        unit_state = rolled_up_state([
            cells_by_hash[i["content_hash"]]["evidence_state"]
            for b in iu["binaries"] for i in b["involved_files"]
            if i.get("origin") != "build-environment"
            and i["content_hash"] in cells_by_hash
        ])

        if len(license_set) == 1 and " OR " not in license_set[0]:
            unit_cells.append(
                {
                    "id": exception_id.conclusion_unit(name, "composed-from-files"),
                    "unit": name,
                    "concluded": license_set[0],
                    "status": "decided",
                    "machine_reason_code": "composed-from-files",
                    "evidence": evidence,
                    "evidence_state": unit_state,
                }
            )
        else:
            # Residual OR (election proposal) or an empty set: this transform
            # does not compose it; keep it visible rather than guess.
            expr = " AND ".join(license_set) if license_set else None
            unit_cells.append(
                {
                    "id": exception_id.conclusion_unit(name, "or-needs-election"),
                    "unit": name,
                    "concluded": None,
                    "status": "proposed",
                    "machine_reason_code": "or-needs-election",
                    "evidence": evidence,
                    "evidence_state": unit_state,
                    "or_expression": expr,
                    "proposal": {
                        "value": expr or "NOASSERTION",
                        "why": "composition left a choice or an empty set; a person elects per unit",
                        "basis": ["evidence kind=detection"],
                    },
                }
            )
    return unit_cells


def _package_candidate(expr, package_decl, subtree_by_expr, discrepancies):
    """Provenance + grounds reference for one license in the package union."""
    if package_decl and expr == package_decl["expression"]:
        return {"value": expr, "from": "package-self-declared",
                "ref": declaration_evidence(package_decl, "declared")}
    if expr in subtree_by_expr:
        return {"value": expr, "from": "subtree-declared",
                "ref": declaration_evidence(subtree_by_expr[expr], "declared")}
    if expr in discrepancies:
        x = discrepancies[expr]
        src = x["sources"][0] if x.get("sources") else {}
        return {
            "value": expr,
            "from": "detection (outside every unit you provide)",
            "ref": {
                "kind": "detection",
                "path": src.get("path", ""),
                "content_hash": src.get("content_hash", ""),
                "expression": expr,
            },
        }
    # In the aggregated whole-package set but not tied to a declaration or a
    # recorded discrepancy: keep it visible rather than drop it (ref omitted).
    return {"value": expr, "from": "aggregated-license-set"}


def conclude_package(agg, declarations):
    """package x concluded. The package view is the neutral AND union
    of every license the whole package carries -- NOT the subset in the distribution units (that
    is the unit's job). The union's members come from aggregation's
    ``package.license_set`` (the single, deduped whole-package set: package and
    subtree self-declarations plus every detected license), so the package view
    never re-derives an incomplete set and never drops a subtree-declared license.
    A person confirms the union, its importance ordering,
    and prunes any file-level false positives at the gate."""
    package_decl = next((d for d in declarations if d["scope"]["kind"] == "package"), None)
    subtree_by_expr = {}
    for d in declarations:
        if d["scope"]["kind"] == "subtree":
            subtree_by_expr.setdefault(d["expression"], d)
    discrepancies = {
        x["expression"]: x
        for x in agg.get("declared_vs_detected", [])
        if x.get("direction") == "detected-not-declared"
    }
    license_set = list((agg.get("package") or {}).get("license_set") or [])
    if not license_set and package_decl:
        license_set = [package_decl["expression"]]

    # No package-scope self-declaration: compose the whole-package union from the
    # aggregated set (nothing to inherit; a person elects and orders).
    if not package_decl:
        if not license_set:
            return {
                "id": exception_id.conclusion_package("no-declaration"),
                "concluded": "NOASSERTION",
                "status": "pending",
                "machine_reason_code": "no-evidence",
                "evidence": [],
            }
        candidates = [_package_candidate(e, None, subtree_by_expr, discrepancies) for e in license_set]
        return {
            "id": exception_id.conclusion_package("composed"),
            "concluded": None,
            "status": "proposed",
            "machine_reason_code": "composed-from-units-or-files",
            "evidence": [c["ref"] for c in candidates if "ref" in c],
            "candidates": candidates,
            "proposal": {
                "value": " AND ".join(license_set),
                "why": "no package-scope self-declaration; the package as a whole carries these "
                "licenses (the aggregated whole-package set). This tool's default proposes "
                "all of them as an AND union; a person elects and orders the union",
                "basis": ["candidate from=aggregated-license-set"],
            },
        }

    decl_ev = declaration_evidence(package_decl, "declared")
    main = package_decl["expression"]
    rest = [e for e in license_set if e != main]

    # The self-declaration already covers the whole package.
    if not rest:
        return {
            "id": exception_id.conclusion_package("self-declared"),
            "concluded": main,
            "status": "decided",
            "machine_reason_code": "package-self-declared",
            "evidence": [decl_ev],
        }

    ordered = [main] + rest
    candidates = [_package_candidate(e, package_decl, subtree_by_expr, discrepancies) for e in ordered]
    return {
        "id": exception_id.conclusion_package("declared-with-discrepancies"),
        "concluded": None,
        "status": "proposed",
        "machine_reason_code": "package-declared-with-discrepancies",
        "evidence": [decl_ev],
        "candidates": candidates,
        "proposal": {
            "value": " AND ".join(ordered),
            "why": f"the package as a whole carries {len(ordered)} licenses (the aggregated "
            "whole-package set: package and subtree self-declarations plus every detected "
            "license). By this tool's default the package view is the neutral AND union of "
            "all of them; which subset is actually provided is the unit's "
            f"concern, not the package's. The self-declaration ({main}) leads; "
            "a person confirms the importance ordering and prunes any "
            "file-level false positives via the carried exceptions",
            "basis": ["candidate from=package-self-declared"],
        },
    }


def resolution_view(interp, file_cells, unit_cells):
    """(file, unit) resolved concluded for report's embedding."""
    cells_by_hash = {c["content_hash"]: c for c in file_cells}
    unit_by_name = {u["unit"]: u for u in unit_cells}
    view = []
    for iu in interp["units"]:
        ucell = unit_by_name.get(iu["unit"])
        unit_value = ucell.get("concluded") if ucell else None
        for b in iu["binaries"]:
            for i in b["involved_files"]:
                if i.get("origin") == "build-environment":
                    continue  # another package's code, not folded
                fc = cells_by_hash.get(i["content_hash"])
                if fc and fc["status"] == "decided":
                    value = fc["concluded"]
                elif fc:
                    value = "NOASSERTION"
                else:
                    # Never scanned (e.g. a captured build output): the unit's
                    # composed value stands in, since the file has no cell.
                    value = unit_value or "NOASSERTION"
                entry = {
                    "unit": iu["unit"],
                    "path": i["path"],
                    "content_hash": i["content_hash"],
                    "concluded": value,
                    "origin": i["origin"],
                }
                # Two spellings, on purpose: `path` is
                # where the run keeps the file, which is how everything inside
                # the run joins to it, and `build_path` is where the build had
                # it, which is the name the deliverables carry -- the run's own
                # storage means nothing to a recipient, while "generated during
                # the build" does.
                if i.get("build_path"):
                    entry["build_path"] = i["build_path"]
                view.append(entry)
    return view


# gate_scope values. The first three are asked at the
# gate; `outside` is not.
IN_UNIT, LICENSE_TEXT, UNTRACED, OUTSIDE = (
    "distribution-unit", "license-text", "untraced", "outside")
ASKED_SCOPES = (IN_UNIT, LICENSE_TEXT, UNTRACED)


def untraced_units(interp):
    """Distribution units whose constituent files are not known from the trace.

    A unit with no binary, or with a binary the trace did not follow, could
    hold any file of the tree (an untraced unit's conclusion is the
    conservative aggregation of all the materials). A line
    traced by content (a script or a header installed as it is, or a file the
    build wrote itself such as ``zlib.pc``, examined as it is) comes from
    stage 5 as ``traced``, so a unit made of such files narrows like a built
    one.
    """
    out = []
    for iu in interp.get("units") or []:
        binaries = iu.get("binaries") or []
        if not binaries or any(b.get("trace_status") != "traced" for b in binaries):
            out.append(iu["unit"])
    return out


def licenses_in_play(file_cells, unit_cells, shipped):
    """Every licence a distribution unit's conclusion can carry after the gate.

    Taken wide on purpose: a person may elect one side of a choice or pick a
    candidate at this gate, and stage 9 then takes the text of that licence.
    """
    out = []

    def add(expr):
        for part in license_text_source.decompose(expr or ""):
            for lic in license_text_source.split_top(part, "OR"):
                lic = lic.strip("()").strip()
                if lic and lic not in ("NOASSERTION", "NONE") and lic not in out:
                    out.append(lic)

    for u in unit_cells:
        add(u.get("concluded"))
        add((u.get("proposal") or {}).get("value"))
    for c in file_cells:
        if c["path"] not in shipped:
            continue
        add(c.get("concluded"))
        add((c.get("proposal") or {}).get("value"))
        for cand in c.get("candidates") or []:
            add(cand.get("value"))
    return out


def mark_gate_scope(file_cells, unit_cells, package_cell, interp, view, sources):
    """Write each file cell's `gate_scope`, and the package's.

    Returns the licence-text sources found, {licence: path}, for the record.
    """
    untraced = untraced_units(interp)
    # With no distribution unit at all there is nothing to narrow by, so every
    # file is asked, as when a unit is untraced.
    unknown = bool(untraced) or not (interp.get("units") or [])
    shipped = {row["path"] for row in view}
    findings = {f["path"]: f for f in interp.get("file_findings") or []}
    text_from, text_paths = {}, set()
    for lic in licenses_in_play(file_cells, unit_cells, shipped):
        # An `A WITH B` whose texts sit in two files (a licence and its
        # exception) is asked about at both, since stage 9 copies from both.
        for text_id, found in license_text_source.choose_parts(
                lic, findings, sources, sorted(shipped)):
            if found["path"]:
                text_from[text_id] = found["path"]
                # Rank 4 takes lines from every file that declares the licence
                # when no file carries its full text, and stage 9 hands each of
                # them over.
                text_paths.update(found.get("paths") or [found["path"]])
    for c in file_cells:
        if unknown:
            c["gate_scope"] = UNTRACED
        elif c["path"] in shipped:
            c["gate_scope"] = IN_UNIT
        elif c["path"] in text_paths:
            c["gate_scope"] = LICENSE_TEXT
        else:
            c["gate_scope"] = OUTSIDE
    # The whole-tree union is kept for the record; no deliverable reads its
    # value (the SBOM is built from the distribution units), so a person is not
    # asked for it.
    package_cell["gate_scope"] = OUTSIDE
    return {"shipping_units": len(interp.get("units") or []),
            "untraced_units": untraced, "license_text_sources": text_from}


def carried_exceptions(file_cells, unit_cells, package_cell):
    """Grounds references for everything the script leaves for a person to
    adjudicate at the manual-approval gate. Only non-decided cells are carried,
    so decided cells -- including confident-detection-over-inheritance -- are
    never carried. A
    conflict carries one entry per dissenting candidate expression (the proposal
    value is the script's recommended resolution, not an exception); a marker /
    no-evidence file cell, an OR-election unit, and a discrepancy package cell
    carry one entry each. The id is a stable stage+location+kind key so a
    person's disposition re-applies across re-runs. The shape matches the ledger
    gate's carried_exceptions (schemas/v1/manifest.json), so the orchestrator
    copies this list verbatim into the needs-review ledger entry and
    exception_count is its length."""
    carried = []
    # Only what the gate asks about is carried: a cell
    # outside the gate's scope keeps the script's value, NOASSERTION where it
    # had none, and nobody adjudicates it.

    def add(path, content_hash, cid):
        carried.append({"ref": {"path": path, "content_hash": content_hash, "id": cid}})

    for c in file_cells:
        if c["status"] == "decided" or c.get("gate_scope") == OUTSIDE:
            continue
        rel = exception_id.conclusion_file_rel(c["id"])
        if c["machine_reason_code"] == "conflict-cross-source":
            cands = c.get("candidates", [])
            # The inherited/declared value is the expected baseline, not an
            # exception; the detections that DIFFER from it are what a person
            # must adjudicate. Carry one per distinct dissenting detection (a
            # detection equal to the baseline agrees with it -- no conflict).
            baseline = next((x["value"] for x in cands if x.get("from") != "detection"), None)
            seen = set()
            for cand in cands:
                if cand.get("from") != "detection":
                    continue
                v = cand["value"]
                if v == baseline or v in seen:
                    continue
                seen.add(v)
                add(c["path"], c["content_hash"],
                    exception_id.conclusion_conflict(rel, v))
        else:
            # The cell and what it carries share one id (one key per thing).
            add(c["path"], c["content_hash"],
                exception_id.conclusion_file(rel, c["machine_reason_code"]))

    for u in unit_cells:
        if u["status"] == "decided":
            continue
        ref = next((e for e in u.get("evidence", []) if e.get("path")), None)
        if ref:
            add(ref["path"], ref["content_hash"], u["id"])

    if package_cell["status"] != "decided" and package_cell.get("gate_scope") != OUTSIDE:
        ev = next((e for e in package_cell.get("evidence", []) if e.get("path")), None)
        if ev:
            add(ev["path"], ev["content_hash"], package_cell["id"])

    return carried


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--aggregation", required=True, help="aggregation-result.json")
    ap.add_argument("--interpretation", required=True, help="interpretation-result.json")
    ap.add_argument("--scan", required=True,
                    help="scan-result.json (the scanner's source-or-not "
                         "classification, for the full-text rule)")
    ap.add_argument("--out", required=True, help="output conclusion-machine.json")
    args = ap.parse_args(argv)

    agg = json.loads(Path(args.aggregation).read_text(encoding="utf-8"))
    interp = json.loads(Path(args.interpretation).read_text(encoding="utf-8"))

    declarations = inherited_from(interp["declarations"])
    prefix = package_top(interp["file_findings"])
    file_cells = [conclude_file(f, prefix, declarations) for f in interp["file_findings"]]
    unit_cells = conclude_units(agg, interp, file_cells, declarations)
    package_cell = conclude_package(agg, declarations)
    # The package view is the whole tree, so its evidence state rolls up every
    # file cell -- not just the ones in a distribution unit.
    package_cell["evidence_state"] = rolled_up_state(
        [c["evidence_state"] for c in file_cells])
    view = resolution_view(interp, file_cells, unit_cells)
    scan = json.loads(Path(args.scan).read_text(encoding="utf-8"))
    scope = mark_gate_scope(file_cells, unit_cells, package_cell, interp, view,
                            license_text_source.scanner_sources(scan))

    carried = carried_exceptions(file_cells, unit_cells, package_cell)
    result = {
        "schema_version": "1",
        "generator": {"kind": "deterministic", "tool": TOOL, "tool_version": TOOL_VERSION},
        "files": file_cells,
        "units": unit_cells,
        "package": package_cell,
        "resolution_view": view,
        "carried_exceptions": carried,
        "gate_scope": scope,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    from collections import Counter

    statuses = Counter(c["status"] for c in file_cells)
    print(
        f"wrote {out} (files={len(file_cells)} {dict(statuses)}, "
        f"units={len(unit_cells)}, resolution_view={len(view)}, "
        f"carried_exceptions={len(carried)}, "
        f"gate_scope={dict(Counter(c['gate_scope'] for c in file_cells))})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
