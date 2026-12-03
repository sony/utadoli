#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""aggregation (stage 6) deterministic transform.

Rolls the file-level detections (scan, via interpretation) into the
higher-granularity summary views -- per distribution-unit and per package --
without selecting values, composing expressions, or judging confidence (that
is conclusion). 1:1 with the rules in this skill's SKILL.md.
The rules it carries: binaries fold into their unit, only sources
whose detection_status is detected count, the untraced part goes to an upper
bound, unions work by reference (the license<->copyright pairing stays in the
file findings), declared scope resolves by inheritance, adapter gaps are
signalled, the package view covers all scanned files, a file of the package
itself (origin upstream or captured) with no scan record stops the stage, and
the stage stays inside its own responsibility.

Inputs are explicit file paths (the orchestrator owns run-directory layout,
staging, finalize, ledger, and gates -- this script only transforms):

  transform_aggregation.py --interpretation interpretation-result.json \
      --dispatcher dispatcher-result.json --out OUT.json

Markers (kind: marker) never enter any license_set. A detection the prior
stage classified as a clue (match_type: license-clue) is carried in
the separate ``clues`` vessel, not in the union. The ``gnu_ambiguity`` vessel is filled only from
interpretation's bare-GNU ambiguity flag, which interpretation does not emit
in this version, so it stays empty.

Standard library only (runs with the container python3).
"""
import argparse
import json
import sys
from pathlib import Path

LIVE_TRACE = ("traced", "no-build")
DEAD_TRACE = ("off", "unable")


def source_ref(path, content_hash):
    return {"path": path, "content_hash": content_hash}


def detections_of(finding):
    """The detection entries of one fileFinding (markers never counted)."""
    return [l for l in finding.get("licenses", []) if l.get("kind") == "detection"]


def is_clue(detection):
    """Prior-stage clue classification; absent field = not a clue."""
    return detection.get("match_type") == "license-clue"


def union_of(findings):
    """(license_set, sources) over the given findings' non-clue detections."""
    exprs = set()
    sources = {}
    for f in findings:
        counted = [d for d in detections_of(f) if not is_clue(d)]
        if not counted:
            continue
        for d in counted:
            exprs.add(d["expression"])
        sources.setdefault(f["path"], source_ref(f["path"], f["content_hash"]))
    return sorted(exprs), [sources[k] for k in sorted(sources)]


#: Declaration kinds stage 5 records but no file inherits from.
NOT_INHERITED_KINDS = ("other-file",)


BUILD_GENERATED = "materials/build-generated/"


def place_in_source_tree(path, prefix):
    """Where a file sits in the source tree, for finding what covers it.

    A build-generated file keeps its build-tree path under its own partition,
    so read it as the same place in the source tree when the build tree's top
    directory is the source tree's (same rule as conclusion's).
    """
    if not path.startswith(BUILD_GENERATED):
        return path
    top = prefix.removeprefix("materials/upstream/")
    rest = path[len(BUILD_GENERATED):]
    if top and rest.startswith(top):
        return prefix + rest[len(top):]
    return path


def covering_declaration(path, prefix, declarations):
    """Nearest subtree declaration covering the path, else the package one
    (the inheritance rule; same resolution as conclusion's)."""
    path = place_in_source_tree(path, prefix)
    best, best_len = None, -1
    for d in declarations:
        scope = d["scope"]
        if scope["kind"] == "subtree":
            target = scope["target"]
            if path.startswith(prefix + target + "/") and len(target) > best_len:
                best, best_len = d, len(target)
    if best:
        return best
    for d in declarations:
        if d["scope"]["kind"] == "package":
            return d
    return None


def package_top(findings):
    import re

    for f in findings:
        m = re.match(r"^(materials/upstream/[^/]+/)", f["path"])
        if m:
            return m.group(1)
    raise SystemExit("cannot determine the materials/upstream/<topdir>/ prefix")


def build_units(interp, findings_by_hash):
    """Outputs 1 and 2: unit x detected views, and the untraced upper bound.

    Fold each unit's traced/no-build binaries into one union; only
    constituent sources with detection_status: detected are counted. A unit
    whose binaries are all off/unable goes only to the upper bound; a unit with both gets the aggregate status ``mixed`` and its
    untraced part goes to the upper bound too.
    """
    units = []
    untraced = []
    all_findings = list(findings_by_hash.values())
    for iu in interp["units"]:
        binaries = iu.get("binaries", [])
        live = [b for b in binaries if b.get("trace_status") in LIVE_TRACE]
        dead = [b for b in binaries if b.get("trace_status") in DEAD_TRACE]

        if live:
            exprs = set()
            sources = {}
            for b in live:
                for i in b.get("involved_files", []):
                    if i.get("detection_status") != "detected":
                        continue
                    f = findings_by_hash.get(i["content_hash"])
                    if f is None:
                        continue
                    for d in detections_of(f):
                        if not is_clue(d):
                            exprs.add(d["expression"])
                    sources.setdefault(i["path"], source_ref(i["path"], i["content_hash"]))
            statuses = {b.get("trace_status") for b in binaries}
            status = statuses.pop() if len(statuses) == 1 else "mixed"
            units.append(
                {
                    "unit": iu["unit"],
                    "trace_status": status,
                    "license_set": sorted(exprs),
                    "sources": [sources[k] for k in sorted(sources)],
                }
            )
        if dead or not binaries:
            # Conservative upper bound: the union over all materials; never
            # narrowed by guessing, never minus traced units' sources.
            license_set, sources = union_of(all_findings)
            status = "unable" if any(b.get("trace_status") == "unable" for b in dead) else "off"
            untraced.append(
                {
                    "unit": iu["unit"],
                    "trace_status": status,
                    "upper_bound": {"license_set": license_set, "sources": sources},
                    "note": "no source<->binary correspondence for this unit; "
                    "the union over all materials is a conservative upper bound "
                    "(wider than reality; refined only by non-guess evidence)",
                }
            )
    return units, untraced


def build_clues(findings):
    """The separate vessel for prior-stage clue tags (kept out of the union)."""
    grouped = {}
    for f in findings:
        for d in detections_of(f):
            if not is_clue(d):
                continue
            key = (d.get("expression"), d["raw"])
            g = grouped.setdefault(
                key,
                {
                    "expression": d.get("expression"),
                    "raw": d["raw"],
                    "match_type": "license-clue",
                    "sources": {},
                },
            )
            g["sources"].setdefault(f["path"], source_ref(f["path"], f["content_hash"]))
    out = []
    for key in sorted(grouped, key=lambda k: (k[0] or "", k[1])):
        g = grouped[key]
        g["sources"] = [g["sources"][k] for k in sorted(g["sources"])]
        out.append(g)
    return out


def build_discrepancies(interp, findings, prefix, unit_views):
    """Output 3: declared vs detected, both directions, never resolved.

    The comparison baseline is the declared resolved by inheritance: a source
    with no notice inheriting an enclosing license file is not a discrepancy. Where no declaration covers a place there is no
    baseline, hence no record (the absence of declarations is conclusion's
    concern, not a discrepancy).
    """
    # A licence text in a file that is not a licence document is recorded by
    # stage 5 but inherited by no file, so it is no baseline here.
    declarations = [d for d in interp["declarations"]
                    if d.get("source_kind") not in NOT_INHERITED_KINDS]
    entries = {}

    def add(scope_kind, direction, expression, covering, srcs, scope_target=None):
        key = (scope_kind, scope_target or "", direction, expression)
        e = entries.setdefault(
            key,
            {
                "scope_kind": scope_kind,
                **({"scope_target": scope_target} if scope_target else {}),
                "direction": direction,
                "expression": expression,
                "declared_covering": set(),
                "sources": {},
            },
        )
        e["declared_covering"].update(covering)
        for s in srcs:
            e["sources"].setdefault(s["path"], s)

    # detected-not-declared, package granularity: per file, per detected
    # expression, against the declaration covering that file.
    for f in findings:
        decl = covering_declaration(f["path"], prefix, declarations)
        if decl is None:
            continue
        for d in detections_of(f):
            if is_clue(d):
                continue
            if d["expression"] != decl["expression"]:
                add(
                    "package",
                    "detected-not-declared",
                    d["expression"],
                    [decl["expression"]],
                    [source_ref(f["path"], f["content_hash"])],
                )

    # detected-not-declared, unit granularity: the unit's detected set against
    # the package-scope declaration (no per-unit declarations in v1 inputs).
    package_decl = next((d for d in declarations if d["scope"]["kind"] == "package"), None)
    if package_decl:
        sources_by_hash = {}
        for f in findings:
            sources_by_hash[f["content_hash"]] = f
        for uv in unit_views:
            for expr in uv["license_set"]:
                if expr == package_decl["expression"]:
                    continue
                srcs = [
                    s
                    for s in uv["sources"]
                    if any(
                        d["expression"] == expr and not is_clue(d)
                        for d in detections_of(sources_by_hash.get(s["content_hash"], {}))
                    )
                ]
                add(
                    "unit",
                    "detected-not-declared",
                    expr,
                    [package_decl["expression"]],
                    srcs,
                    scope_target=uv["unit"],
                )

    # declared-not-detected: a declared expression its own scope's detections
    # do not contain (an over-declaration or an author-specific circumstance;
    # never arises from inheritance).
    for decl in declarations:
        scope = decl["scope"]
        if scope["kind"] == "subtree":
            in_scope = [
                f for f in findings if f["path"].startswith(prefix + scope["target"] + "/")
            ]
        else:
            in_scope = findings
        detected = set()
        for f in in_scope:
            for d in detections_of(f):
                if not is_clue(d):
                    detected.add(d["expression"])
        if decl["expression"] not in detected:
            # scope_kind knows package|unit only; a subtree declaration's
            # mismatch is still a package-granularity record.
            add(
                "package",
                "declared-not-detected",
                decl["expression"],
                [decl["expression"]],
                [source_ref(decl["location"]["path"], decl["content_sha256"])],
            )

    out = []
    for key in sorted(entries):
        e = entries[key]
        e["declared_covering"] = sorted(e["declared_covering"])
        e["sources"] = [e["sources"][k] for k in sorted(e["sources"])]
        out.append(e)
    return out


def build_adapter_gaps(dispatcher, findings):
    """Output: the adapter-gap signal, by deterministic predicate:
    a detection located inside the known manifest file while that ecosystem's
    extraction returned no-declaration. A developer hint, never a block."""
    if dispatcher.get("extraction", {}).get("status") != "no-declaration":
        return []
    manifest_rel = dispatcher.get("manifest")
    if not manifest_rel:
        return []
    gaps = {}
    for f in findings:
        if not f["path"].endswith(manifest_rel):
            continue
        for d in detections_of(f):
            if is_clue(d):
                continue
            g = gaps.setdefault(
                d["expression"],
                {
                    "manifest_path": f["path"],
                    **(
                        {"ecosystem": dispatcher["ecosystem"]}
                        if dispatcher.get("ecosystem")
                        else {}
                    ),
                    "expression": d["expression"],
                    "sources": {},
                    "note": "a license detected inside a known manifest while the "
                    "ecosystem adapter extracted no declaration; a maintainer "
                    "signal, not a clearance block",
                },
            )
            g["sources"].setdefault(f["path"], source_ref(f["path"], f["content_hash"]))
    out = []
    for expr in sorted(gaps):
        g = gaps[expr]
        g["sources"] = [g["sources"][k] for k in sorted(g["sources"])]
        out.append(g)
    return out


def build_gnu_ambiguity(findings):
    """Output 4: the only/or-later/+ distribution of bare GNU ids the prior
    stage flagged ambiguous. Interpretation does not emit that flag in this
    version, so this stays empty (the vessel is defined by the schema)."""
    grouped = {}
    for f in findings:
        for d in detections_of(f):
            amb = d.get("gnu_ambiguity")
            if not amb:
                continue
            g = grouped.setdefault(
                amb["stem"],
                {
                    "stem": amb["stem"],
                    "distribution": {"only": 0, "or-later": 0, "plus": 0},
                    "sources": {},
                },
            )
            reading = amb.get("reading")
            if reading in g["distribution"]:
                g["distribution"][reading] += 1
            g["sources"].setdefault(f["path"], source_ref(f["path"], f["content_hash"]))
    out = []
    for stem in sorted(grouped):
        g = grouped[stem]
        g["sources"] = [g["sources"][k] for k in sorted(g["sources"])]
        out.append(g)
    return out


def unscanned_own_files(interp):
    """Involved files of the package itself that carry no scan record.

    ``not-scanned`` is the expected state for a file from another package (a
    system header, origin ``build-environment``): it is not this package's
    material and is not folded. For a file of the package itself -- origin
    ``upstream``, or ``captured`` once the source re-run has incorporated it --
    it means stage 3 has no record of a file that went into a provided binary,
    and counting on would leave its license out of the unit without anyone
    seeing it. Returns the (unit, path, origin) triples, sorted and unique.
    """
    found = set()
    for iu in interp.get("units", []):
        for b in iu.get("binaries", []):
            for i in b.get("involved_files", []):
                if (i.get("detection_status") == "not-scanned"
                        and i.get("origin") in ("upstream", "captured")):
                    found.add((iu["unit"], i["path"], i["origin"]))
    return sorted(found)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--interpretation", required=True, help="interpretation-result.json")
    ap.add_argument("--dispatcher", required=True, help="dispatcher-result.json")
    ap.add_argument("--out", required=True, help="output aggregation-result.json")
    args = ap.parse_args(argv)

    interp = json.loads(Path(args.interpretation).read_text(encoding="utf-8"))
    dispatcher = json.loads(Path(args.dispatcher).read_text(encoding="utf-8"))

    unscanned = unscanned_own_files(interp)
    if unscanned:
        named = "\n".join(f"  {unit}: {path} (origin {origin})"
                          for unit, path, origin in unscanned)
        print(
            "transform_aggregation: these files of the package itself went into "
            "a provided binary but have no scan record (detection_status "
            f"not-scanned):\n{named}\n"
            "Their licenses would be left out of the unit, the conclusion and "
            "the attribution documents without anyone seeing it, so this stage "
            "stops. A captured file is scanned after the source re-run "
            "incorporates it into materials/build-generated/ and stage 3 runs "
            "again; an upstream file is in materials/ and stage 3 accounts for "
            "every file there, so look at what stage 3 recorded for it "
            "(scan-result.json, skipped_files included).",
            file=sys.stderr,
        )
        return 1

    findings = interp["file_findings"]
    findings_by_hash = {f["content_hash"]: f for f in findings}
    prefix = package_top(findings)

    units, untraced = build_units(interp, findings_by_hash)
    package_set, package_sources = union_of(findings)
    discrepancies = build_discrepancies(interp, findings, prefix, units)

    result = {
        "schema_version": "1",
        "units": units,
        "package": {"license_set": package_set, "sources": package_sources},
        "clues": build_clues(findings),
        "declared_vs_detected": discrepancies,
        "untraced_upper_bound": untraced,
        "adapter_gaps": build_adapter_gaps(dispatcher, findings),
        "gnu_ambiguity": build_gnu_ambiguity(findings),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"wrote {out} (units={len(units)}, package_set={len(package_set)}, "
        f"clues={len(result['clues'])}, discrepancies={len(discrepancies)}, "
        f"untraced={len(untraced)})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
