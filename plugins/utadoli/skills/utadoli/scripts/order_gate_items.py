#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Order a human gate's decision points: most consequential first.

Left to the orchestrator's discretion, they come in the order that is cheapest
to process -- batchable cells first -- so the hardest items (licenses whose
identity was never settled) land last, when the reader is most tired. So this
script fixes the order instead of leaving it to discretion.

Serves both human gates that face a list: stage 7's conclusion cells
(--conclusion) and stage 8's distribution units (--assessment). Both read the same
burden from `license_tier.py`, so "heavier" means one thing across the run
rather than one thing per gate.

**Stage 7: four axes, in this order.**

  0. **Does its distribution unit hold a combination the script cannot settle?**
     Stage 7's list is one row per file, and a row has no co-resident, so the
     pairwise judgement cannot be made row by row. Without this axis a unit
     holding two licenses that do not go together reads exactly like any other
     row, the reader passes it, and stage 8 is the first stop -- so the row's own
     unit is looked up, its co-residents are read out of the resolution_view, and
     the pair is put to the OSADL matrix. Rows whose license
     is in a pair the matrix does not answer YES to lead the list, worst verdict
     first; then rows where the matrix answers no for some pair in the unit,
     yet answers yes for every other license when the whole is put under one
     of them.
     **This axis raises a row; it does not settle it.** Nothing about the
     combination is recorded here and no verdict is reached -- what a raised row
     asks of this gate is that the unit's own conclusions be looked at again,
     because a conclusion read wrongly is one of the two things that produce a
     combination like this and this is the last gate that can correct one. If
     the conclusions are right, the combination is taken up at the distribution
     gate. Each raised row carries both of those in `check_here` and
     `settled_at`, so the screen can say them rather than leaving the reader
     with facts and no next step.
  1. **Is it provided?** A cell whose file is in a distribution unit comes before one
     that is only in the tree. Read from the conclusion's resolution_view, which
     lists each distribution unit's constituent paths.
  2. **How much work would complying take?** The five burdens of
     `license_tier.py` -- disclose source plus install information or an offer
     to network users / disclose the organisation's
     own source / disclose the component's source / notices / nothing -- decided
     from the pinned OSADL obligation DB, the license categories the scanner
     ships, and this run's usage declaration. Never from a list of license names
     this tool maintains. Within one burden, the licenses carrying more (and
     heavier) firing marks come first: a mark is a separate exposure, such as a
     patent clause or a duty this run's usage turns on.
  3. **Did the scanner hint at a family worth a second look?** A held marker
     carries the scanner's own facts about the key it matched. When
     that key's category is Commercial, Proprietary Free or Copyleft, the row
     goes ahead of a plain unresolved marker in the same band -- the same rule
     as axis 2's marks, applied to a hint rather than to a read license. It
     raises the row and says so in `why_here`; it settles nothing, because what
     the license actually is stays unknown until the person resolves it. A run
     whose scan result carries no such facts has no hints, and then this axis
     separates nothing.

**Stage 8: the gate's own verdict first**, then the same burdens. A unit that is
blocked or needs a decision is what the reader is there for; a passing unit is
confirmation. Within one verdict, the heavier burden first.

Then, in both: what a person must settle, then what the script decided against
a disagreeing inheritance, then what it decided cleanly. Same weight -> what can
still change is seen first.

**Items that come out equal are one rank, not consecutive numbers**.
Numbering every row 1..n puts a difference on screen where there is none: GPL-2.0
would stand above GPL-3.0 on nothing but alphabetical order. Rows agreeing on
every axis share a `rank` and carry
`rank_size`; the ranks themselves run 1, 2, 3 with no gaps.

Grouping (stage 7) follows the conclusion gate's own rules (its SKILL.md,
Drill-down): a cell needing a decision stands alone, a cell where a confident
detection overrode a disagreeing inheritance stands alone, and the rest group by
reason code and concluded expression. A held marker whose family is worth a
second look is also never batched with a plain one: a group carries
one reason line, so a line naming a family that only some of its rows have would
be a reason for the wrong rows.

**Stage 7: which cells are asked one at a time, and which are approved once.**
The gate asks a person about each cell the script could not settle, and about
each cell where the way the script settled it can break; every other decided
cell is approved once, after the person has seen how it was settled, what was
checked that would have broken it, and a sample of it in the files themselves.
Approving one group after another, each read by its name and its count, puts
more approvals in front of the reader without putting the wrong cells in front
of them: a cell the person would change can sit in a large group nobody opens.

So every cell is put against one table (`ASK_ALONE`), and the reasons it meets
are written into the cell and into its group (`ask_alone`). Each row is read
from the record alone, never judged by the run: a person needs to give the
value; a confident detection overrode a disagreeing inheritance; its distribution
unit holds a combination the matrix does not settle (axis 0 raises the row so
that the unit's conclusions are looked at again, and approved once they would
not be); a held marker
the scanner classes in a family worth a second look; a file the scanner never
read, concluded from inheritance alone (`--scan`; without it that row is not
checked and the output says so); and **text nearby that disagrees with an
inherited conclusion** -- a cell concluded by inheritance from a declaration
further away, where some folder from the cell's own up to the declaration's
holds a cell whose own text says a different expression: a decided cell the
scanner concluded from its own text, or a cell still waiting for a person whose
own body carries a licence text or notice. Folders above the declaration's are
not looked at, since the inherited declaration already answers for what is
below it. A waiting cell's NOASSERTION is not counted -- only the expressions
its own text carries. That last row is the shape that once slipped through a
group approval: a `README` in a folder granted its own terms, and the code
beside it inherited the package's.

What is left is the `settled` section: per way of settling (the reason code,
with the run's sentence for it), how many cells and which expressions; how many
cells each row moved; and the sample. **The sample is this script's, not the
run's**: at least one cell per way of settling and at least three in all, taken
in content-hash order, so the same record always gives the same sample and the
run never chooses which files the person sees. When the person finds a sampled
cell wrong, the orchestrator runs this again with `--sample-found-error <the
reason code>`: that way of settling is asked one cell at a time for the rest of
the run, and the record says why.

**The section lists the distribution units too** (`settled.units`). Stage 8
derives every obligation from a unit's conclusion, so an approval that names
only files would leave out the value everything after it rests on. A unit the
script decided is in the one approval, with its conclusion; one it left open is
asked by itself, and so is one whose license the person gave after seeing the
approval (`--unit-answered <unit>`): neither is in the approval.

  order_gate_items.py --conclusion conclusion-machine.json \
      --obligation-db .work/obligations/osloc/<ver> \
      [--categories .work/license-categories/scancode/<ver>/categories.json] \
      [--compatibility-matrix .work/compatibility/osadl/<ver>] \
      [--scope distribution-scope.yaml] [--license-policy licenses.json] \
      [--scan <run>/stages/scan-result.json] \
      [--sample-found-error <reason code> ...] [--unit-answered <unit> ...] \
      [--ranking <run>/reference/license-ranking.json] [--out ordered.json]

  order_gate_items.py --assessment assessment-result.json \
      --obligation-db ... [--categories ...] [--scope ...] [--out ordered.json]

Every optional input is optional in the same sense: absent, the judgement is
made from less and says so, rather than failing.

  --categories            without it every judgement falls back to the obligation
                          DB alone, and the distinctions that DB cannot make
                          fall to this tool's cautious default, which is not a
                          reading of any license (a file-level copyleft is
                          weighed as a work-level one)
  --scope                 without a usage declaration no usage-driven mark fires,
                          and the licenses branching on one are reported as
                          undeclared rather than as "no"
  --compatibility-matrix  stage 7 only. Without it axis 0 is not run at all and
                          the output says so, so a reader is never left thinking
                          the combinations were checked and found clean
  --license-policy        the per-license overlay projected out of local-policy;
                          absent, the one shipped default holds for every license
  --ranking               the run's license-ranking.json. Recorded, and checked:
                          a table built from a different usage declaration than
                          this call's would make the record a lie, so a
                          disagreement is an error rather than a note

Standard library only (runs with the container python3); reads only.
"""
import argparse
import json
import posixpath
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import license_tier  # noqa: E402
import scope_usage  # noqa: E402

# Cells that are never merged into a batch (the conclusion gate's own rule).
ALWAYS_ALONE = {"confident-detection-over-inheritance"}

# The reasons a cell is asked one at a time, in the order they are said. Each is
# read from the record alone. `says` is the run's sentence and goes on screen as
# written; `checks_settled` marks the rows that can move a decided cell -- the
# conditions under which the way the script settled it would be wrong -- which
# the settled screen counts one by one.
ASK_ALONE = (
    {"handle": "needs-person", "checks_settled": False,
     "says": "the script could not settle the value, so a person gives it"},
    {"handle": "detection-over-inheritance", "checks_settled": False,
     "says": "the scanner's detection in the file was taken over the license "
             "the file would otherwise inherit, and the two disagree"},
    # Axis 0 raises such a row so that the unit's own conclusions are looked at
    # again; approved once, they would pass unopened.
    {"handle": "combination-not-settled", "checks_settled": True,
     "says": "the unit you provide that the file is in holds licenses whose combination "
             "the compatibility matrix does not settle, so the unit's own "
             "conclusions are looked at again"},
    {"handle": "caution-family", "checks_settled": True,
     "says": "the file holds a marker the scanner classes in a family this "
             "tool holds for a second look (Commercial, Proprietary Free, "
             "Copyleft)"},
    {"handle": "never-scanned", "checks_settled": True,
     "says": "the scanner did not read the file, and the conclusion rests on "
             "inheritance alone"},
    {"handle": "nearby-text-disagrees", "checks_settled": True,
     "says": "the file inherits a license declared further away, and a file "
             "in its folder, or in a folder between it and that declaration, "
             "says a different license in its own text"},
    {"handle": "sample-found-error", "checks_settled": False,
     "says": "a person found a sampled file settled the same way to be wrong, "
             "so every file settled that way is asked one at a time"},
)
ASK_ALONE_SAYS = {row["handle"]: row["says"] for row in ASK_ALONE}

# How the script settles a decided file cell, one sentence per reason code. The
# settled screen prints it beside the count, so the person approves a way of
# settling they have read rather than a name. A decided cell under a code this
# table does not hold stops the ordering: an unnamed way of settling must not be
# approved once.
METHOD_SAYS = {
    "detection-matches-declaration":
        "the scanner found this license in the file itself, and it is the "
        "license declared for the file's folder or for the package",
    "confident-detection":
        "the scanner found a full license text or notice in the file, and no "
        "declaration covers the file",
    "inherited-from-enclosing-license-file":
        "the scanner found no license in the file, so it takes the license of "
        "the license file in an enclosing folder",
    "inherited-from-package-declaration":
        "the scanner found no license in the file, so it takes the license the "
        "package as a whole declares",
    "confident-detection-over-inheritance":
        "the scanner's full license text or notice in the file was taken over "
        "the license the file would otherwise inherit",
}
# How the sample is taken, as the record says it.
SAMPLE_MIN_TOTAL = 3
SAMPLE_RULE = ("at least one file per way of settling and at least three in "
               "all, taken in content-hash order by this script")
# Stage 8's verdicts, worst first. A status the schema does not have sorts last
# rather than crashing, and shows up as itself in the output.
GATE_ORDER = {"blocked": 0, "needs-decision": 1, "pass": 2}

# The OSADL matrix, read the same way stage 8 reads it. This repeats
# transform_assessment.py deliberately, on the same grounds as read_usage below:
# a skill carries what it needs to run and skills do not import from each other.
# What must not drift is the meaning of a cell, so the value table and the
# severity order are copied verbatim rather than paraphrased.
COMPAT_VALUE = {
    "Yes": "YES", "Same": "YES", "No": "NO",
    "Unknown": "UNKNOWN", "Check dependency": "CHECKDEP",
}
SEVERITY = {"YES": 0, "CHECKDEP": 1, "UNKNOWN": 2, "UNDEF": 3, "NO": 4}
COST_TO_VERDICT = {1: "CHECKDEP", 2: "UNKNOWN", 3: "UNDEF"}
# Axis 0, worst first. "propagation" is a unit with a pair the matrix answers
# no to, where one of its licenses still takes every other in -- not a stop, but
# something the reader has to know at stage 7 rather than at stage 8.
# Everything else is 5.
COMBINATION_ORDER = {"NO": 0, "UNDEF": 1, "UNKNOWN": 2, "CHECKDEP": 3,
                     "propagation": 4}
NO_COMBINATION = 5
COMBINATION_SAYS = {
    "NO": "the unit you provide it is in holds a combination this tool does not settle: "
          "whichever of its licenses the whole is put under, the matrix answers "
          "no for another of them, so whether it may be provided is not a "
          "script decision",
    "UNDEF": "the unit you provide it is in holds a combination the matrix has no row or "
             "column for, so the pair is unanswered rather than answered no",
    "UNKNOWN": "the unit you provide it is in holds a combination the matrix records as "
               "unknown",
    "CHECKDEP": "the unit you provide it is in holds a combination the matrix answers only "
                "by way of what the component itself depends on",
    "propagation": "the matrix answers no for a pair in the unit you provide it is in, "
                   "and yes for every other license in it when the whole is "
                   "put under one of them",
}
# A raised row states the facts and stops, which leaves the reader asking what
# they are meant to do about it here. Two things produce a combination like
# this, and only one of them is this gate's to fix -- so every raised row says
# which part is, and where the other part is taken up. Named as the gate the
# reader will meet, never as a stage number: a stage number is internal
# vocabulary and does not belong on screen.
COMBINATION_CHECK_HERE = (
    "whether the conclusions of this unit you provide are right. A conclusion read "
    "wrongly is one of the two things that produce a combination like this, and "
    "this is the last gate that can correct one"
)
COMBINATION_SETTLED_AT = (
    "if the conclusions are right, what to do about the combination is taken up "
    "at the distribution gate, not here -- excluding the component from what "
    "you provide, changing how it is bound in, asking upstream, or accepting it and "
    "carrying on are all decided there"
)


def read_usage(scope_path):
    """The scope's usage declaration, as the file holds it.

    Stage 8 has its own copy of this reader (transform_assessment.py). The
    duplication is deliberate: a skill carries what it needs to run, and stages
    do not import from each other, so the alternative is a shared module that
    both would have to be able to see at run time. **What is shared is the
    reading of a value** -- scope_usage in the orchestrator's scripts/, which
    both sides go through, because an item may be written as the value alone or
    as a value with this run's reason. Getting the file's bytes into
    a mapping stays here; deciding what a mapping means does not.
    """
    if not scope_path:
        return {}
    text = Path(scope_path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return (yaml.safe_load(text) or {}).get("usage") or {}
    except ImportError:
        pass
    usage, section = {}, None
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].rstrip()
        if not stripped.strip():
            continue
        if not line[0].isspace():
            section = stripped.split(":", 1)[0].strip()
            continue
        if section == "usage" and ":" in stripped:
            key, value = stripped.strip().split(":", 1)
            value = value.strip()
            if not value:
                # The value-with-reason form nests `value:` and `reason:` under
                # the item, which this line-at-a-time reader cannot
                # follow: it would leave the item empty and add a bogus `value`
                # item, and an empty coupling reads as "not settled", which the
                # canon weighs as binding. Stopping says so instead.
                sys.exit(f"order_gate_items: usage item {key.strip()!r} is "
                         f"written as a mapping (the value-with-reason form), "
                         f"which the fallback reader cannot read -- run where "
                         f"PyYAML is installed -- fail closed")
            usage[key.strip()] = (True if value in ("true", "True")
                                  else False if value in ("false", "False")
                                  else value.strip("\"'"))
    return usage


def checked_usage(scope_path, tool):
    """``read_usage``, stopping where a value of the declaration is refused."""
    usage = read_usage(scope_path)
    try:
        scope_usage.values(usage)
    except scope_usage.UsageError as error:
        sys.exit(f"{tool}: {scope_path}: {error} -- fail closed")
    return usage


def shipping_paths(conclusion):
    """The paths in the distribution units, joined against the conclusion's cells.

    By path, not by content hash, because the question here is which *cells*
    are in a distribution unit and a cell is one file at one place. Both sides spell a captured file
    the way the run keeps it; if resolution_view used
    the build's spelling, this join would quietly miss it and put a file of a
    distribution unit on the tree-only side.
    Invariant I18 is what keeps the two sides spelling it alike.
    """
    return {row.get("path") for row in conclusion.get("resolution_view") or []}


def matrix_value(matrix, outbound, inbound):
    """"Can inbound be taken into an outbound-licensed whole?" -- UNDEF when
    either license is absent from the matrix, or the cell holds a string the
    five known values do not cover."""
    row = matrix.get(outbound)
    if not isinstance(row, dict):
        return "UNDEF"
    return COMPAT_VALUE.get(row.get(inbound), "UNDEF")


def judge_combination(licenses, matrix):
    """What the matrix says about one distribution unit's licenses together.

    Same aggregation as stage 8: cost(L) is the worst value of taking
    every other license into an L-licensed whole, and the best achievable
    outbound is the unit's verdict. Returns None for a unit with fewer than two
    licenses -- there is no pair to judge -- and otherwise
    {verdict, pairs, involved, effective}: `involved` names the licenses whose
    rows this raises, and it is deliberately narrower than "every license in the
    unit". A third license everything is compatible into is not part of what the
    reader is being stopped for.
    """
    if len(licenses) < 2:
        return None
    pairs = [{"from": a, "to": b, "value": matrix_value(matrix, b, a)}
             for a in licenses for b in licenses if a != b]
    costs = {lic: max(SEVERITY[matrix_value(matrix, lic, other)]
                      for other in licenses if other != lic)
             for lic in licenses}
    best = min(costs.values())
    if best == 0:
        if not any(pair["value"] == "NO" for pair in pairs):
            return None
        verdict, blocking = "propagation", ("NO",)
        effective = sorted(lic for lic, cost in costs.items() if cost == 0)
    else:
        verdict = "NO" if best == SEVERITY["NO"] else COST_TO_VERDICT[best]
        blocking = None
        effective = []
    involved = sorted({lic for pair in pairs for lic in (pair["from"], pair["to"])
                       if (pair["value"] in blocking if blocking
                           else pair["value"] != "YES")})
    return {"verdict": verdict, "pairs": pairs, "involved": involved,
            "effective": effective}


def unit_combinations(conclusion, matrix, db_dir):
    """Per distribution unit: the matrix's verdict, and the material to show with it.

    The unit's licenses are collected from the resolution_view's per-file rows,
    which is the co-residence stage 7's own list cannot see.
    """
    per_unit = {}
    for row in conclusion.get("resolution_view") or []:
        unit = row.get("unit")
        if unit is None:
            continue
        for lic in license_tier.decompose(row.get("concluded")):
            if lic not in per_unit.setdefault(unit, []):
                per_unit[unit].append(lic)

    out = {}
    for unit, licenses in per_unit.items():
        judged = judge_combination(sorted(licenses), matrix)
        if judged is None:
            continue
        # Two facts, from two sources, put side by side and left unjoined: what
        # the matrix answers, and what the obligation data of the licenses it
        # named happens to carry. Writing one as the cause of the other would
        # make the inference ours, and it does not hold in reverse anyway.
        material = [m for m in (license_tier.restriction_material(lic, db_dir)
                                for lic in judged["involved"]) if m]
        out[unit] = {**judged, "unit": unit,
                     "source": "OSADL license compatibility matrix",
                     "obligation_material": material,
                     "check_here": COMBINATION_CHECK_HERE,
                     "settled_at": COMBINATION_SETTLED_AT}
    return out


def units_by_path(conclusion):
    """path -> the distribution units it is part of (a file can be in more than one)."""
    out = {}
    for row in conclusion.get("resolution_view") or []:
        path, unit = row.get("path"), row.get("unit")
        if path is None or unit is None:
            continue
        if unit not in out.setdefault(path, []):
            out[path].append(unit)
    return out


def combination_of_cell(cell, path_units, combinations):
    """The worst combination among this cell's distribution units, or None.

    A unit only raises this cell if the cell's own licenses are among the ones
    the verdict turned on: a file that happens to sit next to an incompatible
    pair, but is compatible with both, is not what the reader is being stopped
    for. A file can be in more than one unit, and the reason to stop is the
    worst of them.
    """
    licenses = license_tier.decompose(cell.get("concluded"))
    found = [combinations[unit] for unit in path_units.get(cell.get("path"), ())
             if unit in combinations
             and any(lic in combinations[unit]["involved"] for lic in licenses)]
    if not found:
        return None
    return min(found, key=lambda c: COMBINATION_ORDER[c["verdict"]])


def caution_hint(cells):
    """The scanner categories worth a second look on these cells' markers.

    A held marker carries the scanner's own facts about the key it
    matched; when that key's category is one of CAUTION_FAMILY_CATEGORIES, the
    row is put ahead of a plain unresolved marker inside the same band -- the
    same rule firing marks already follow. Rows from a run whose
    scan result carries no facts have no hint, and so nothing separates them.
    """
    found = set()
    for cell in cells:
        for evidence in cell.get("evidence") or []:
            facts = evidence.get("scanner_license") or {}
            category = facts.get("category")
            if category in license_tier.CAUTION_FAMILY_CATEGORIES:
                found.add(category)
    return sorted(found)


def read_scan_status(scan_path):
    """path -> the scanner's scan_status, or None when no scan result was given."""
    if not scan_path:
        return None
    doc = json.loads(Path(scan_path).read_text(encoding="utf-8"))
    return {row.get("path"): row.get("scan_status")
            for row in doc.get("scanned_files") or []}


def is_inherited(code):
    return (code or "").startswith("inherited-")


OWN_TEXT_MATCH_TYPES = ("license-text", "license-notice")


def own_text_expressions(cell):
    """The expressions a cell's own body carries as a licence text or notice.

    Read from the cell's detection evidence: its `match_type` is a full text or
    a notice, and the scanner did not bring the text in from another file
    (`resolved_from`). A reference line is not counted, nor a marker.
    """
    out = set()
    for ev in cell.get("evidence") or []:
        if ev.get("kind") != "detection" or not ev.get("expression"):
            continue
        if ev.get("path") != cell.get("path"):
            continue
        fields = dict(part.split("=", 1) for part in (ev.get("detail") or "").split()
                      if "=" in part)
        if fields.get("match_type") in OWN_TEXT_MATCH_TYPES and "resolved_from" not in fields:
            out.add(ev["expression"])
    return out


def nearby_conclusions(cells):
    """folder -> the expressions cells directly there say from their own text.

    A decided cell counts with its conclusion when it was not reached by
    inheritance (any reason code but an inherited one). A cell still waiting
    for a person (`pending`, `proposed`) has no conclusion yet, so its
    NOASSERTION is not counted -- it counts with the expressions its own body
    carries as a licence text or notice (`own_text_expressions`), which is
    what a person answering it would be weighing.
    """
    out = {}
    for cell in cells:
        if cell.get("status") == "decided":
            if is_inherited(cell.get("machine_reason_code")):
                continue
            said = {cell.get("concluded")}
        else:
            said = own_text_expressions(cell)
        if said:
            out.setdefault(posixpath.dirname(cell.get("path") or ""), set()).update(said)
    return out


def inherited_from_folder(cell):
    """The folder of the declaration an inherited cell took its conclusion
    from, or None when the cell carries no inheritance evidence."""
    for ev in cell.get("evidence") or []:
        if ev.get("kind") == "inheritance" and ev.get("path"):
            return posixpath.dirname(ev["path"])
    return None


def folders_up_to(path, top):
    """The cell's folder and each folder above it, up to and including `top`.

    When `top` is not above the cell (no inheritance evidence, or a record
    whose paths do not nest), only the cell's own folder is looked at.
    """
    folder = posixpath.dirname(path or "")
    if top is None or not (folder == top or folder.startswith(top + "/")):
        return [folder]
    out = [folder]
    while folder != top:
        folder = posixpath.dirname(folder)
        out.append(folder)
    return out


def ask_alone_reasons(cell, nearby, scan_status, failed_methods, combination=None):
    """The ASK_ALONE rows this cell meets, as handles, in the table's order."""
    code = cell.get("machine_reason_code")
    found = set()
    if cell.get("status") != "decided":
        found.add("needs-person")
    if code in ALWAYS_ALONE:
        found.add("detection-over-inheritance")
    if combination is not None:
        found.add("combination-not-settled")
    if caution_hint([cell]):
        found.add("caution-family")
    if (scan_status is not None and is_inherited(code)
            and scan_status.get(cell.get("path")) != "scanned"):
        found.add("never-scanned")
    if is_inherited(code) and cell.get("status") == "decided" and any(
            other != cell.get("concluded")
            for folder in folders_up_to(cell.get("path"), inherited_from_folder(cell))
            for other in nearby.get(folder, ())):
        found.add("nearby-text-disagrees")
    if code in failed_methods and cell.get("status") == "decided":
        found.add("sample-found-error")
    return [row["handle"] for row in ASK_ALONE if row["handle"] in found]


def group_cells(cells, ships):
    """Decision points, per the conclusion gate's grouping rules.

    Cells carrying the same status, the same reason for being here, and the same
    concluded expression are one decision -- the gate's rule is that identical
    adopted wording may be settled once, provided every file's own path and hash
    is listed, which is what `cells` carries. What must not be merged is cells
    that differ in *why* they are in front of the reader: a pending cell, a cell
    where a confident detection overrode a disagreeing inheritance, and a cell
    the script decided cleanly are three different situations even at the same
    expression.

    Whether the file is in a distribution unit is part of the key too, and for the same reason as
    axis 1: merging an in-unit cell with a tree-only one of the same wording
    would carry the tree-only files up into the in-unit band, which is exactly
    the distinction the reader is being shown.
    """
    groups, order = {}, []
    for cell in cells:
        # The scanner's hint is part of the key, so a held marker whose family
        # is worth a second look is never batched with a plain one:
        # the group carries one reason line, and a reason that named a family
        # some of its rows do not have would be a reason for the wrong rows.
        # The reasons for asking one at a time are part of it too, and for the
        # same reason: a group asked one at a time and a group approved once
        # are different situations, and one reason line covers the group.
        key = (cell.get("path") in ships, cell.get("status"),
               cell.get("machine_reason_code"), cell.get("concluded"),
               tuple(caution_hint([cell])), tuple(cell.get("_ask_alone") or ()))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(cell)
    return [(key[:4], groups[key]) for key in order]


def judged_item(expr, db_dir, categories, usage, policy):
    """The classification fields every item carries, whichever gate it came from."""
    verdict = license_tier.classify(expr, db_dir, categories, usage, policy)
    return {
        "burden": verdict["burden"],
        "burden_from": verdict["burden_from"],
        "decided_by": verdict["decided_by"],
        # Kept apart from decided_by on purpose: one says what settled this, the
        # other says what was taken for granted to settle it. Merging them would
        # read as a finding rather than as the limit of what was looked at. The
        # third, `policy`, is what an organisation decided rather than what this
        # tool did -- separate again, so the reader can tell them apart.
        "assumptions": verdict["assumptions"],
        "policy": verdict["policy"],
        "reach": verdict["reach"],
        "reach_sources": verdict["sources"],
        "source_disagreements": verdict["disagreements"],
        "marks": verdict["marks"],
        "firing_marks": verdict["firing_marks"],
    }, (verdict["weight"], verdict["mark_weight"])


def in_gate_scope(files):
    """The file cells stage 7's gate asks about.

    A cell without `gate_scope` comes from a view built before the field, which
    asked about every file, so it is in scope.
    """
    return [cell for cell in files if cell.get("gate_scope") != "outside"]


NOT_ASKED_SAYS = ("not built into a unit you provide and not the file a licence's "
                  "full text is taken from; the record keeps the script's "
                  "conclusion, or NOASSERTION where it could not settle one")


def not_asked_section(conclusion):
    """The file cells the gate does not ask about, for the record and the screen.

    The ordering keeps them so that it still describes every cell of the view
    (the override tool checks that), and the screen says how many there are.
    """
    outside = [cell for cell in conclusion.get("files") or []
               if cell.get("gate_scope") == "outside"]
    return {
        "cell_count": len(outside),
        "undecided": sum(1 for cell in outside if cell.get("status") != "decided"),
        "says": NOT_ASKED_SAYS,
        "cells": [{"path": cell.get("path"), "id": cell.get("id"),
                   "content_hash": cell.get("content_hash")} for cell in outside],
    }


def conclusion_items(conclusion, db_dir, categories, usage, policy, matrix,
                     scan_status=None, failed_methods=()):
    ships = shipping_paths(conclusion)
    path_units = units_by_path(conclusion)
    combinations = (unit_combinations(conclusion, matrix, db_dir)
                    if matrix is not None else {})
    files = conclusion.get("files") or []
    # A file outside the gate's scope is not asked; it still counts
    # as a nearby text for the cells that are.
    nearby = nearby_conclusions(files)
    marked = []
    for cell in in_gate_scope(files):
        reasons = ask_alone_reasons(
            cell, nearby, scan_status, set(failed_methods),
            combination_of_cell(cell, path_units, combinations))
        if not reasons and cell.get("machine_reason_code") not in METHOD_SAYS:
            sys.exit(f"order_gate_items: {cell.get('path')} was settled under "
                     f"{cell.get('machine_reason_code')!r}, which this script has "
                     "no sentence for, so it cannot be approved once -- fail closed")
        marked.append({**cell, "_ask_alone": reasons})
    items = []
    for (in_unit, status, code, concluded), cells in group_cells(marked, ships):
        judged, weight = judged_item(concluded, db_dir, categories, usage, policy)
        needs_person = status != "decided"
        overrode = code in ALWAYS_ALONE
        # Every cell in a group shares its expression, so they share the axis-0
        # answer too unless they sit in different units; the worst of them
        # decides where the group goes.
        found = [combination_of_cell(cell, path_units, combinations) for cell in cells]
        combination = min([c for c in found if c],
                          key=lambda c: COMBINATION_ORDER[c["verdict"]], default=None)
        band = COMBINATION_ORDER[combination["verdict"]] if combination else NO_COMBINATION
        caution = caution_hint(cells)
        ask_alone = cells[0]["_ask_alone"]
        items.append({
            "status": status,
            "machine_reason_code": code,
            "concluded": concluded,
            "in_shipping_unit": in_unit,
            "unit_combination": combination,
            **judged,
            "needs_person": needs_person,
            "machine_overrode_inheritance": overrode,
            # How this gate takes the group: one cell at a time, or approved
            # once with every other cell the script settled.
            "asked": "one-at-a-time" if ask_alone else "approved-once",
            "ask_alone": [{"handle": h, "says": ASK_ALONE_SAYS[h]} for h in ask_alone],
            "cell_count": len(cells),
            "cells": [{"path": cell.get("path"), "id": cell.get("id"),
                       "content_hash": cell.get("content_hash")} for cell in cells],
            "marker_caution": caution,
            # What is asked one cell at a time comes before what is approved
            # once, which the gate shows last on a screen of its own; the axes
            # then order each side, so a rank never holds both.
            # Within one reach: more (and heavier) firing marks first, then a
            # held marker whose family is worth a second look, then
            # what a person must settle, then what the script decided against a
            # disagreeing inheritance, then what it decided cleanly.
            "_sort": (0 if ask_alone else 1,
                      band, 0 if in_unit else 1, weight, 0 if caution else 1,
                      0 if needs_person else (1 if overrode else 2)),
            "_where": ("it is in a unit you provide" if in_unit
                       else "it is in the tree but not in a unit you provide"),
        })
    return items


def assessment_items(assessment, db_dir, categories, usage, policy):
    items = []
    for unit in assessment.get("units") or []:
        gate = unit.get("gate") or {}
        status = gate.get("status")
        judged, weight = judged_item(unit.get("concluded"), db_dir, categories,
                                     usage, policy)
        items.append({
            "unit": unit.get("unit"),
            "id": unit.get("id"),
            "concluded": unit.get("concluded"),
            "gate_status": status,
            "gate_reasons": gate.get("reasons") or [],
            **judged,
            "obligation_count": len(unit.get("obligations_resolved") or []),
            "_sort": (GATE_ORDER.get(status, len(GATE_ORDER)), weight, 0),
            "_where": (f"the gate says {status}" if status
                       else "the gate recorded no status"),
        })
    return items


def finish(items, usage):
    """Sort, rank, and say why each item is where it is.

    Items agreeing on every axis take the same rank and say how many share it,
    so nothing on screen implies a difference the ordering did not find.
    """
    items.sort(key=lambda item: item["_sort"])
    rank, previous = 0, None
    for item in items:
        key = item.pop("_sort")
        if key != previous:
            rank, previous = rank + 1, key
        where = item.pop("_where")
        reason = f"{where}; {license_tier.says(item['burden'], usage)}"
        combination = item.get("unit_combination")
        if combination:
            # First, because it is the reason this row is where it is.
            reason = f"{COMBINATION_SAYS[combination['verdict']]}; {reason}"
        for category in item.get("marker_caution") or []:
            reason += (f"; the scanner marked a key it classes as {category}, "
                       "a family to look at twice")
        for mark in item["marks"]:
            if mark["state"] == "fires":
                reason += f"; {mark['says']}"
        for note in item["source_disagreements"]:
            reason += f"; sources disagree -- {note}"
        for note in item["policy"]:
            reason += f"; {note['effect']}"
        item["rank"] = rank
        item["why_here"] = reason
    sizes = {}
    for item in items:
        sizes[item["rank"]] = sizes.get(item["rank"], 0) + 1
    for item in items:
        item["rank_size"] = sizes[item["rank"]]
    return items


UNITS_SAY = ("the script put each unit's license together from what the scanner "
             "found in the files built into it, before any answer at this gate; "
             "a unit whose license no longer matches its files' answers is asked "
             "about by itself after this approval")


def settled_units(conclusion, answered_units):
    """Each distribution unit, and whether the one approval covers it."""
    return [{"id": cell.get("id"), "unit": cell.get("unit"),
             "concluded": cell.get("concluded"),
             "asked": ("approved-once" if cell.get("status") == "decided"
                       and cell.get("unit") not in answered_units
                       else "one-at-a-time")}
            for cell in conclusion.get("units") or []]


def settled_section(items, conclusion, scan_status, failed_methods,
                    answered_units=()):
    """What the gate approves once, and what was checked before it may be.

    Read off the finished items, so the ranks and the groups it names are the
    ones the ordering holds. The sample is taken here, never by the run.
    """
    decided = [cell for cell in in_gate_scope(conclusion.get("files") or [])
               if cell.get("status") == "decided"]
    settled_items = [item for item in items if item["asked"] == "approved-once"]
    alone_items = [item for item in items if item["asked"] == "one-at-a-time"]

    methods, order = {}, []
    for item in settled_items:
        code = item["machine_reason_code"]
        if code not in methods:
            methods[code] = {"machine_reason_code": code,
                             "says": METHOD_SAYS[code], "cell_count": 0,
                             "concluded": [], "ranks": [], "_cells": []}
            order.append(code)
        method = methods[code]
        method["cell_count"] += item["cell_count"]
        if item["rank"] not in method["ranks"]:
            method["ranks"].append(item["rank"])
        # The paths themselves, not only their count: the one approval covers
        # these files, and a count leaves the reader unable to say which.
        paths = [cell["path"] for cell in item["cells"]]
        for entry in method["concluded"]:
            if entry["expression"] == item["concluded"]:
                entry["cell_count"] += item["cell_count"]
                entry["paths"] += paths
                break
        else:
            method["concluded"].append({"expression": item["concluded"],
                                        "cell_count": item["cell_count"],
                                        "paths": paths})
        method["_cells"] += item["cells"]

    # At least one per way of settling, then the next in content-hash order
    # across all of them until there are SAMPLE_MIN_TOTAL.
    def hash_order(cell):
        return (cell.get("content_hash") or "", cell.get("id") or "")
    sample = []
    for code in order:
        first = min(methods[code]["_cells"], key=hash_order)
        sample.append({**first, "machine_reason_code": code})
    first_ids = {cell["id"] for cell in sample}
    rest = sorted(((cell, code) for code in order for cell in methods[code]["_cells"]
                   if cell["id"] not in first_ids),
                  key=lambda pair: hash_order(pair[0]))
    for cell, code in rest:
        if len(sample) >= SAMPLE_MIN_TOTAL:
            break
        sample.append({**cell, "machine_reason_code": code})
    sampled_ids = {cell["id"] for cell in sample}
    for code in order:
        methods[code]["sampled"] = sum(1 for cell in methods[code].pop("_cells")
                                       if cell["id"] in sampled_ids)
        for entry in methods[code]["concluded"]:
            entry["paths"].sort()

    moved = {row["handle"]: 0 for row in ASK_ALONE if row["checks_settled"]}
    for item in alone_items:
        if item["status"] != "decided":
            continue
        for reason in item["ask_alone"]:
            if reason["handle"] in moved:
                moved[reason["handle"]] += item["cell_count"]
    conditions = []
    for row in ASK_ALONE:
        if not row["checks_settled"]:
            continue
        checked = not (row["handle"] == "never-scanned" and scan_status is None)
        conditions.append({"handle": row["handle"], "says": row["says"],
                           "checked": checked,
                           "moved": moved[row["handle"]] if checked else None})

    return {
        "cell_count": sum(item["cell_count"] for item in settled_items),
        "decided_cells": len(decided),
        "asked_one_at_a_time": sum(item["cell_count"] for item in alone_items),
        "units_say": UNITS_SAY,
        "units": settled_units(conclusion, set(answered_units)),
        "methods": [methods[code] for code in order],
        "conditions": conditions,
        "returned_by_sample": [{"machine_reason_code": code, "says": METHOD_SAYS[code]}
                               for code in sorted(set(failed_methods))],
        "sample_rule": SAMPLE_RULE,
        "sample": sample,
    }


def check_against_ranking(items, ranking_path):
    """The run's ranking table and this call must have judged alike.

    The table is what the run keeps to answer "why was it shown in that order",
    so a table built from a different usage declaration than the call it is
    filed beside would leave a record that is not the reason. Cheap to check --
    both sides already hold the burden per license -- and an error rather than a
    note, because a wrong record is worse than none.
    """
    doc = json.loads(Path(ranking_path).read_text(encoding="utf-8"))
    table = doc.get("licenses") or {}
    for item in items:
        for lic in item["burden_from"]:
            listed = (table.get(lic) or {}).get("burden")
            if listed is not None and listed != item["burden"]:
                sys.exit(f"order_gate_items: the ranking table says {lic} is "
                         f"{listed}, this call makes it {item['burden']} -- the "
                         "two were built from different inputs; rebuild the "
                         "table for this run's scope -- fail closed")
    return {"path": str(ranking_path),
            "built_from": doc.get("based_on"),
            "licenses": len(table)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", help="conclusion-machine.json (or -result.json)")
    ap.add_argument("--assessment", help="assessment-result.json")
    ap.add_argument("--obligation-db", required=True, help="pinned OSLOC JSON dir")
    ap.add_argument("--categories", help="categories.json from "
                    "extract_license_categories.py (optional; see the module docstring)")
    ap.add_argument("--compatibility-matrix", help="pinned OSADL matrix dir "
                    "(matrix.json + pin.json); stage 7's axis 0")
    ap.add_argument("--scope", help="distribution-scope.yaml, for the usage declaration")
    ap.add_argument("--license-policy", help="the per-license overlay the "
                    "orchestrator projected out of local-policy")
    ap.add_argument("--ranking", help="the run's license-ranking.json, to record "
                    "and check this call against")
    ap.add_argument("--scan", help="stage 7 only: the run's scan-result.json, so a "
                    "file the scanner never read is asked one at a time; without "
                    "it that condition is recorded as not checked")
    ap.add_argument("--sample-found-error", action="append", default=[],
                    metavar="REASON_CODE",
                    help="stage 7 only: a way of settling whose sampled file the "
                         "person found wrong; every cell settled that way is "
                         "then asked one at a time (repeatable)")
    ap.add_argument("--unit-answered", action="append", default=[],
                    metavar="UNIT",
                    help="stage 7 only: a distribution unit whose license the "
                         "person gave by itself, so the one approval does not "
                         "cover it (repeatable)")
    ap.add_argument("--out", help="write JSON here instead of stdout")
    args = ap.parse_args(argv)

    if bool(args.conclusion) == bool(args.assessment):
        sys.exit("order_gate_items: pass exactly one of --conclusion / --assessment")
    if args.compatibility_matrix and not args.conclusion:
        sys.exit("order_gate_items: --compatibility-matrix is stage 7's axis 0; "
                 "stage 8 judges the combination itself")
    if (args.scan or args.sample_found_error or args.unit_answered) \
            and not args.conclusion:
        sys.exit("order_gate_items: --scan, --sample-found-error and "
                 "--unit-answered are stage 7's")
    unknown = [code for code in args.sample_found_error if code not in METHOD_SAYS]
    if unknown:
        sys.exit(f"order_gate_items: --sample-found-error {', '.join(unknown)} is not "
                 "a way the script settles a cell -- fail closed")
    db_dir = Path(args.obligation_db)
    if not db_dir.is_dir():
        sys.exit(f"order_gate_items: obligation DB dir not found: {db_dir} -- fail closed")
    categories = license_tier.load_categories(args.categories)
    usage = checked_usage(args.scope, "order_gate_items")
    policy = license_tier.load_policy(args.license_policy)

    matrix, matrix_pin = None, None
    if args.compatibility_matrix:
        matrix_dir = Path(args.compatibility_matrix)
        matrix = json.loads((matrix_dir / "matrix.json").read_text(encoding="utf-8"))
        matrix_pin = json.loads((matrix_dir / "pin.json").read_text(encoding="utf-8"))

    source = Path(args.conclusion or args.assessment)
    doc = json.loads(source.read_text(encoding="utf-8"))
    scan_status = read_scan_status(args.scan)
    if args.conclusion:
        absent = sorted(set(args.unit_answered)
                        - {cell.get("unit") for cell in doc.get("units") or []})
        if absent:
            sys.exit(f"order_gate_items: --unit-answered {', '.join(absent)} is not "
                     "a distribution unit of this conclusion -- fail closed")
        items = conclusion_items(doc, db_dir, categories, usage, policy, matrix,
                                 scan_status, args.sample_found_error)
        axes = ["combinations the matrix does not settle first",
                "in a unit you provide first", "heavier burdens first",
                "more (and heavier) marks first"]
        if matrix is None:
            axes[0] = ("no compatibility matrix was given, so co-residence in a "
                       "unit you provide was not judged at all")
    else:
        items = assessment_items(doc, db_dir, categories, usage, policy)
        axes = ["blocked and undecided units first",
                "heavier burdens first", "more (and heavier) marks first"]

    based_on = {"path": source.name,
                "categories": bool(categories),
                "usage_declared": sorted(usage) if usage else [],
                "license_policy": sorted(policy) if policy else [],
                # The site's timestamp, as stage 8 records it.
                "compatibility_matrix": (
                    matrix_pin.get("timestamp") if matrix_pin else None)}
    items = finish(items, usage)
    if args.ranking:
        based_on["ranking"] = check_against_ranking(items, Path(args.ranking))
    if args.conclusion:
        based_on["scan"] = Path(args.scan).name if args.scan else None

    out = {
        "based_on": based_on,
        "axes": axes,
        "burden_order": [b for b, _ in sorted(license_tier.BURDEN_ORDER.items(),
                                              key=lambda kv: kv[1])],
        "mark_order": license_tier.MARK_ORDER,
        "items": items,
    }
    if args.conclusion:
        out["ask_alone_table"] = [dict(row) for row in ASK_ALONE]
        out["settled"] = settled_section(items, doc, scan_status,
                                         args.sample_found_error,
                                         args.unit_answered)
        out["not_asked"] = not_asked_section(doc)
    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"{len(items)} decision point(s) ordered -> {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
