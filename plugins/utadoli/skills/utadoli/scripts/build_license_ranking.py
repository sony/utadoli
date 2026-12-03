#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Build this run's license ranking table, once the scope is approved.

The order the human gates show their lists in is decided from three things and
nothing else: the pinned obligation database, the license categories
the scanner ships, and stage 1's usage declaration. **None of them depends on
what this run detected**, so the ranking is not any stage's output -- it is
reference data particular to this run. The orchestrator builds it right after
stage 1 is approved, which is the first moment the usage declaration exists, and
files it in the run at `reference/license-ranking.json`.

Keeping it is what makes "why was it shown in that order" answerable months
later: the table is the whole ranking, not just the part this run happened to
meet, and `order_gate_items.py --ranking` files it alongside its own output and
fails closed if the two disagree.

**Licenses that come out equal share a rank**. Numbering every pinned license
one after another would put a difference on screen where there is none -- GPL-2.0
would stand above GPL-3.0 on nothing but alphabetical order. So the table is a list of groups: each group is one burden
and one set of firing marks, the groups are numbered 1, 2, 3 with no gaps, and
inside a group the licenses are listed alphabetically with no order implied.

Its population is the obligation database's licenses -- the ones this run can
actually weigh. An id outside it cannot be ranked at all (its obligations are
unreadable), which is a band of its own at the gates rather than a rung here.

  build_license_ranking.py --obligation-db .work/obligations/osloc/<ver> \
      [--categories .work/license-categories/scancode/<ver>/categories.json] \
      [--scope <run>/distribution-scope.yaml] \
      [--license-policy licenses.json] \
      --out <run>/reference/license-ranking.json

Every optional input is optional in the same sense as in `order_gate_items.py`:
absent, the ranking is made from less and the output says so.

Standard library only (runs with the container python3); reads only, apart from
--out.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import license_tier  # noqa: E402
import order_gate_items  # noqa: E402  (its scope reader, so both read alike)

TOOL_VERSION = "1.0.0"


def licenses_in(db_dir):
    """The obligation database's license ids: one file each, minus the pin."""
    return sorted(path.stem for path in Path(db_dir).glob("*.json")
                  if path.name != "pin.json")


def db_version(db_dir):
    """The pinned database's own version: the OSADL site's timestamp."""
    pin_path = Path(db_dir) / "pin.json"
    if not pin_path.is_file():
        return None
    pin = json.loads(pin_path.read_text(encoding="utf-8"))
    return pin.get("timestamp")


DELIVERY_FORMS = ("source", "binary", "source-and-binary")


def use_cases_of(lic, db_dir, usage, policy):
    """Which USE CASE keys this run fires for one license, and how they read.

    The keys are read here and nowhere else. A second reader would bring its
    own idea of what a key looks like, and the ideas can differ: matching by
    equality fires nothing for many of the pinned licenses -- MIT, ISC and
    curl among them -- where reading the same keys through a splitter does.
    One reader, one answer.

    Everything the firing depends on is settled by the time this runs, except
    one thing: the delivery form belongs to a distribution unit, not to the run.
    There are exactly three of them and scope gives them no "unknown" (the
    schema says so), so all three are written out and stage 8 picks its unit's.
    """
    body = license_tier.checklist_of(lic, db_dir) or {}
    couplings, _ = license_tier.combining_couplings_for(lic, policy)
    raw_text, _ = license_tier.raw_checklist_of(lic, db_dir)
    read = license_tier.firing_scenes(body, usage, None, couplings, raw_text)
    fires = {}
    for form in DELIVERY_FORMS:
        fires[form] = license_tier.firing_scenes(
            body, usage, form, couplings)["fired"]
    return {"keys": sorted(body.get("USE CASE") or {}),
            "scenes": read["scenes"],
            "normalized": read["normalized"],
            "unread": read["unread"],
            "fires_when": fires}


def rank(db_dir, categories, usage, policy):
    """Every license the database holds, judged for this run, grouped by rank."""
    judged = {}
    for lic in licenses_in(db_dir):
        verdict = license_tier.classify(lic, db_dir, categories, usage, policy)
        judged[lic] = {
            "burden": verdict["burden"],
            "reach": verdict["reach"],
            "firing_marks": verdict["firing_marks"],
            "decided_by": verdict["decided_by"],
            "assumptions": verdict["assumptions"],
            "policy": verdict["policy"],
            "use_cases": use_cases_of(lic, db_dir, usage, policy),
            # The two top-level fields that speak about a consequence, kept with
            # the licenses' own sentences rather than as the flags the burden
            # and the marks read them as. Read here, once, for the same reason
            # the USE CASE keys are: stage 8's gate shows them, and a
            # second reader is a second answer. Verbatim, untranslated, with the
            # copy they came from.
            "clauses": license_tier.clause_material(lic, db_dir),
            # What each source said about the reach, where they disagreed, and
            # the wording that narrows it, so that how far a license goes can
            # be checked on screen and not only seen in the order of the
            # conclusion gate. Stored beside the reach rather
            # than recomputed at render time: a second reader is a second
            # answer, the same reason the clause material is read here.
            "sources": verdict["sources"],
            "disagreements": verdict["disagreements"],
            "scope_qualifiers": license_tier.scope_qualifiers_of(lic, db_dir),
            "_sort": (verdict["weight"], verdict["mark_weight"]),
        }

    groups, order = {}, []
    for lic, entry in judged.items():
        key = (entry["burden"], tuple(entry["firing_marks"]))
        if key not in groups:
            groups[key] = {"key": key, "sort": entry["_sort"],
                           "burden": entry["burden"],
                           "firing_marks": list(entry["firing_marks"]),
                           "says": license_tier.says(entry["burden"]),
                           "licenses": []}
            order.append(key)
        groups[key]["licenses"].append(lic)

    ranked = sorted((groups[key] for key in order), key=lambda g: g["sort"])
    out_groups = []
    for number, group in enumerate(ranked, start=1):
        group["licenses"].sort()
        for lic in group["licenses"]:
            judged[lic]["rank"] = number
            judged[lic].pop("_sort")
        out_groups.append({"rank": number, "burden": group["burden"],
                           "firing_marks": group["firing_marks"],
                           "says": group["says"],
                           "count": len(group["licenses"]),
                           "licenses": group["licenses"]})
    return out_groups, judged


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--obligation-db", required=True, help="pinned OSLOC JSON dir")
    ap.add_argument("--categories", help="categories.json from "
                    "extract_license_categories.py")
    ap.add_argument("--scope", help="distribution-scope.yaml, for the usage "
                    "declaration stage 1 settled")
    ap.add_argument("--license-policy", help="the per-license overlay the "
                    "orchestrator projected out of local-policy")
    ap.add_argument("--out", required=True, help="where to write the table")
    args = ap.parse_args(argv)

    db_dir = Path(args.obligation_db)
    if not db_dir.is_dir():
        sys.exit("build_license_ranking: obligation DB dir not found: "
                 f"{db_dir} -- fail closed")
    categories = license_tier.load_categories(args.categories)
    usage = order_gate_items.read_usage(args.scope)
    policy = license_tier.load_policy(args.license_policy)
    groups, judged = rank(db_dir, categories, usage, policy)
    # Fail closed on USE CASE wording this cannot place. Firing nothing looks
    # exactly like a license that asks nothing, which is the very failure this
    # table exists to rule out, so an unplaceable key stops the run instead.
    unread = {lic: entry["use_cases"]["unread"]
              for lic, entry in judged.items() if entry["use_cases"]["unread"]}
    if unread:
        detail = "; ".join(
            f"{lic}: " + ", ".join(repr(item["alternative"]) for item in items)
            for lic, items in sorted(unread.items()))
        sys.exit("build_license_ranking: the obligation database holds USE CASE "
                 f"wording this tool cannot place -- {detail}. Add it to "
                 "license_tier.SCENE_ALIASES, with the clause OSADL quotes on "
                 "the same line, or to SCENE_TRIGGERS -- fail closed rather "
                 "than fire nothing")

    out_path = Path(args.out)
    if out_path.exists():
        # Reference data is fixed for the life of a run, like the four sets
        # fetched when it opens: an identical rebuild is a no-op, a differing
        # one means the inputs moved mid-run and is refused.
        existing = out_path.read_text(encoding="utf-8")
    else:
        existing = None

    document = {
        "schema_version": "1",
        "built_by": {"kind": "deterministic", "tool": "build_license_ranking.py",
                     "tool_version": TOOL_VERSION},
        "based_on": {
            "obligation_db": {"version": db_version(db_dir),
                              "path": str(db_dir),
                              "licenses": len(judged)},
            "categories": bool(categories),
            "usage_declared": sorted(usage) if usage else [],
            "license_policy": sorted(policy) if policy else [],
        },
        "burden_order": [b for b, _ in sorted(license_tier.BURDEN_ORDER.items(),
                                              key=lambda kv: kv[1])],
        "mark_order": license_tier.MARK_ORDER,
        "groups": groups,
        "licenses": judged,
    }
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if existing is not None and existing != text:
        sys.exit(f"build_license_ranking: {out_path} already holds a different "
                 "table -- the inputs moved while this run was open; "
                 "fail closed")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print(f"{len(judged)} license(s) in {len(groups)} rank(s) -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
