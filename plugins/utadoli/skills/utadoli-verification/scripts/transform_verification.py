#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""verification (stage 10) deterministic transform -- the deterministic view.

Takes assessment's actions (what must be done) as a table and checks, deterministically,
that each is structurally fulfilled inside report's deliverables;
what a script cannot check goes to the final human gate as a manual
needs-review check. A check the script decides (check_kind auto) says whether
it holds -- satisfied, blocked or not-applicable -- and never needs-review: a
person settles only a manual check, so an automatic one left needs-review
would put up neither the signing screen nor a stop screen. A report such a
check needs and the call did not pass is refused (exit 2).
1:1 with the rules in this skill's SKILL.md (check kinds, statuses, grounds,
no pass rate; SHA-1 is allowed only on the binary-embedding path).

Inputs are explicit paths (the orchestrator owns staging, finalize, ledger,
and the final human gate -- this script only produces the deterministic view):

  transform_verification.py --conclusion conclusion-result.json \
      --assessment assessment-result.json \
      --interpretation interpretation-result.json \
      --report-dir report/ --materials-dir materials/ \
      [--spdx-id-report REPORT.json] [--manual-decisions DECISIONS.json] \
      --out OUT.json

With --manual-decisions, the gate-recorded human confirmations (check_id,
decision 'resolve', by, at, note -- written at the final gate, arriving here
as input, never invented) are overlaid onto their manual needs-review checks
as human_decision blocks (same idiom as conclusion's humanDecision);
the check becomes satisfied, why/fix drop (they belong to blocked/needs-review
only), and the summary gate can reach approvable. A decision that answers a
question whose answers are fixed (the declaration's five values) carries the
answer's name instead of a note, and this script writes the recorded sentence
from what was shown and the answer. The ledger keeps only the
disposition map; this file holds the substance.

Checks emitted:
  - verification:checks[<unit>]:attribution/full-text -- every concluded (selected-side) license's
    full text is embedded verbatim in ATTRIBUTION_NOTICES.txt and resolvable
    as LICENSES/<id>.txt (the unconditional bundle; the embedded
    verbatim text is the test, never an ID label). A license no file in the
    package carries the full text of is carried by the lines declaring it
    (stage 9's rank 4): for it, those lines, as report-result.json
    records them, are what must be embedded verbatim, and LICENSES/ has no file.
    A gap is blocked: it is report's output.
  - verification:checks[<unit>]:notices/keep-rights -- the source's right-holder names (from the
    correspondence table's copyrights, split into person/entity names) all
    appear in the output notices. The notices half of the same unconditional
    bundle, so it too runs regardless of the obligation table. No holder found
    at all = a manual needs-review for the human, never a green that claims
    notices were preserved. A name absent only because a person took out every
    line that carries it at stage 9 (report-result.json's per-group
    copyright_notices_left_out, with the reason) is their decision: named by
    place and reason, not blocked. When the scanner read no holder and the
    person named lines at stage 9 instead (copyright_notices entries
    named_by_person, with the reason), those notices must be in the output:
    satisfied, named by place and reason, or blocked when one is not.
  - verification:checks[package]:notices/as-in-source -- every notice report
    hands over is what the file it was copied from writes, read again apart
    from stage 9's copying (notice_in_source.py: comment markers off, lines
    joined, spaces put as one), and is a line of the output notices; blocked
    when any is not. A notice a letter or digit follows inside its lines, and
    one kept as the scanner's reading, are counted, not stopped. Every notice,
    not a sample: no person compares notices by hand before signing.
  - verification:checks[package]:attribution/package-documents -- every package
    document report put in whole is in the output notices as read, after the
    line convention (line_breaks.py); blocked when one is not.
  - verification:checks[package]:license-text/non-selected-side -- every LICENSES/<id>.txt carries
    an id some distribution unit concluded; a file outside that union = leak =
    blocked (an OR is resolved by electing one side, which is not an obligation
    either). One
    check for the whole deliverable set: report/LICENSES/ is not split by unit
    and the allowed set is the union of the units' concluded ids. An OR left
    in a unit's conclusion is blocked too (conclusion elects first).
  - per remaining assessment action -- the check_kind table; anything the
    the script cannot yet verify structurally fails toward the human
    (a manual needs-review), and an unrecognized action is never dropped.
    include-attribution and keep-notices-and-rights raise no check here: they
    fold into the two unconditional checks above, so one claim is stated once.
  - what the licenses ask of whoever provides the software raises no check
    either: an action whose place is `constraint` or `manual`
    (do-not-misrepresent-origin, preserve-relink-and-debug, manual-review,
    same-license) is fulfilled by how the software is provided, which no file
    in the run shows, and asking the signer to confirm it would have the tool
    ask them to vouch for compliance. Each one goes, with the obligation
    data's wording, into `left_to_the_provider` -- named in REPORT.md and on
    the signing screen as what the signature does not cover -- and does not
    move the gate.
  - verification:checks[<unit>]:self-describing-binary/consistency -- when report embedded the
    conclusion into an instrumented binary
    (supplied/<unit>/, beside report/), consume the orchestrator's
    check_self_describing_binary.py report (--self-describing-report; the
    same idiom as the spdx-ids check: that script needs `esstra` + PyYAML,
    this transform stays stdlib-only): the embedded values must be the
    conclusions -- not detections -- and must cover the unit's in-scope
    files; an embedded value the conclusions do not hold is blocked. An
    embedded unit without a report is refused, never a silent pass; no
    embedded artifact = not-applicable.
  - verification:checks[package]:encoding/deliverables -- deliverables are UTF-8 / no BOM / LF /
    one trailing newline / no U+FFFD (mojibake and a convention deviation are
    both blocked, since report writes the convention; the signal is U+FFFD,
    never a literal '?').
  - verification:checks[package]:builder-paths/deliverables -- no file a
    recipient is handed -- under report/, and the self-describing binary under
    supplied/ -- names the directory the run was made in, a place inside the
    run (materials/upstream/, build/<tree>/, .staging/ ...), or the user's home
    directory; a hit = blocked, since a path once handed over cannot be taken
    back.
  - verification:checks[package]:spdx-ids/expressions -- the final sweep of the id check: the produced
    SPDX expressions were checked against the pinned id registry. The check
    consumes the check_spdx_ids.py report (--spdx-id-report; that script needs
    the license_expression parser from the ScanCode venv, so this stdlib-only
    transform never parses expressions itself). An expression the report did
    not pass is blocked, unless every name it fails on is one a person
    confirmed at the conclusion gate as outside the SPDX list
    (human_decision.outside_list): those go to a second, manual check,
    verification:checks[package]:spdx-ids/outside-list, which puts the names in
    front of the signer. A missing report is refused, never a silent pass.
  - verification:checks[package]:declared-vs-built/declaration -- the stage 1
    declaration against the build record (check_declared_vs_built.py's report).
    Findings a person looks at were carried after trace and disposed of at the
    conclusion gate, so the check is then manual and confirms that
    disposition; a missing report is refused.
  - what stage 8 left for the signer, carried by reference into dimension-v
    needs-review: each unit's notices, and the reasons of any unit whose
    distribution gate did not pass (an incompatibility is not a notice, and
    the run only got past that gate on a disposition made at it).

The input hashes reuse the pipeline's canonical content-hash rules: SHA-256 of the bytes for a file, and the sorted
"<relpath>:<sha256hex>" line digest for a directory tree (same algorithm as
the orchestrator's scripts/hash.py).

Standard library only (runs with the container python3).
"""
import argparse
import hashlib
import json
import os
import posixpath
import re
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
import run_paths  # noqa: E402  (how a path into the run is spelled; shared with I16)
from notice_spelling import fold  # noqa: E402  (spelling folded as stage 9 folds it)
from line_breaks import to_convention  # noqa: E402  (the line convention; shared with stage 9)
import notice_in_source  # noqa: E402  (each notice against its lines, read again; shared with stage 9's plan)

DIMENSIONS = ("i", "ii", "iii", "iv", "v", "consistency-auto")

# Where report writes the self-describing binaries, as <unit>/<basename>:
# directly under the run, beside report/, because a binary is the provided
# bytes, not a document that accompanies them (run-and-manifest.md, Run
# directory layout).
SUPPLIED_DIR = "supplied"
STATUS_ORDER = ("satisfied", "blocked", "needs-review", "not-applicable")


class MissingReport(FileNotFoundError):
    """A check whose report is needed and was not passed.

    The call is refused rather than the check coming out needs-review: a check
    the tool decides (``check_kind: auto``) never waits on a person, and a
    report the orchestrator forgot is mended by running it and calling again,
    not by a fixed version. A FileNotFoundError, so
    ``check_run_consistency.py --stage`` refuses the same way (exit 2).
    """

# The schema-documented field order of one check.
CHECK_FIELD_ORDER = (
    "id",
    "dimension",
    "unit",
    "action",
    "kind",
    "check_kind",
    "status",
    "severity",
    "detail",
    "human_decision",
    "why",
    "fix",
    "rerun_from",
    "reason",
    "grounds",
    "coverage",
    "not_yet_deliverable",
    "topic",
)


# The stage a run goes again from when the person signing answers a manual
# check's [Confirm] screen with "It is not" (gate-screens.json's
# verification-check, whose {stage} is read from here: the screen's values are
# the record's, never the orchestrator's words). Keyed by the check
# id's ``family/kind``; a carried notice is numbered, so its kind is matched by
# its stem. The keep-rights check is put to the person only when the scanner
# read no right holder in the unit's sources; running the scan again reads the
# same files the same way, so "It is not" goes again from report, whose first
# stop lets the person name the lines the scanner did not read as a notice
# (the plan's added-line row), and this check reads them back.
#
# A right holder carried only by files stage 7 concluded NONE is no notice a
# group can carry (NONE means nothing applies even by inheritance), so the
# person confirms those answers, and "It is not" goes again from conclusion,
# where the files are answered again.
RERUN_FROM = {
    "notices/keep-rights": "report",
    "notices/holder-in-none": "conclusion",
    "review/unrecognized-action": "assessment",
    "spdx-ids/outside-list": "conclusion",
    "declared-vs-built/declaration": "scope",
    "risk/carried-notice": "assessment",
}


def rerun_from(check):
    """The stage a manual check's "It is not" goes again from, or None."""
    kind = check.get("id", "").rsplit(":", 1)[-1].split("/")
    if len(kind) != 2:
        return None
    family, name = kind
    if name.startswith("carried-notice-"):
        name = "carried-notice"
    return RERUN_FROM.get(f"{family}/{name}")


def ordered_check(check):
    if check.get("check_kind") == "manual" and rerun_from(check):
        check = {**check, "rerun_from": rerun_from(check)}
    return {k: check[k] for k in CHECK_FIELD_ORDER if k in check}


def hash_file_hex(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_tree(root):
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            fp = Path(dirpath) / name
            if fp.is_symlink() or not fp.is_file():
                continue
            entries.append((fp.relative_to(root).as_posix(), hash_file_hex(fp)))
    entries.sort(key=lambda e: e[0])
    blob = "".join(f"{rel}:{h}\n" for rel, h in entries)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def hash_file(path):
    return "sha256:" + hash_file_hex(path)


def ground(path, content_hash, location, role):
    return {"path": path, "content_hash": content_hash, "location": location, "role": role}


def split_ids(expression):
    """Top-level AND split of a concluded (selected-side) expression.

    WITH stays glued to its license id. A leftover OR is conclusion's domain -- the caller treats it as unresolved, never guesses a side.
    """
    if not expression:
        return []
    stripped = expression.strip()
    if stripped.startswith("(") and stripped.endswith(")"):
        stripped = stripped[1:-1].strip()
    return [t.strip() for t in re.split(r"\s+AND\s+", stripped) if t.strip()]


def person_names(holder):
    """Split one right-holder string into person/entity names ('A and B',
    'A, B' -> ['A', 'B']) so the comparison unit is the name, not the exact
    joining style of one source line."""
    return [p for p in re.split(r",\s*|\s+and\s+", holder) if p]


def unit_holder_sources(interp, unit_name):
    """Each distinct right-holder name over the unit's constituent sources
    (build-environment files belong to other packages), with the
    findings -- file and copyright line -- that carry it."""
    by_hash = {f["content_hash"]: f for f in interp["file_findings"]}
    sources = {}
    for iu in interp["units"]:
        if iu["unit"] != unit_name:
            continue
        for b in iu.get("binaries", []):
            for i in b.get("involved_files", []):
                if i.get("origin") == "build-environment":
                    continue
                f = by_hash.get(i["content_hash"])
                if not f:
                    continue
                for c in f.get("copyrights", []):
                    holder = c.get("holder")
                    if holder:
                        for name in person_names(holder):
                            places = sources.setdefault(name, [])
                            if (f, c) not in places:
                                places.append((f, c))
    return sources


def none_hashes(conclusion):
    """The content hashes of the files stage 7 concluded NONE."""
    return frozenset(c["content_hash"] for c in (conclusion or {}).get("files", [])
                     if c.get("concluded") == "NONE" and c.get("content_hash"))


def only_in_none(sources, none):
    """The names in ``sources`` (``unit_holder_sources``) whose every copyright
    line is in a file stage 7 concluded NONE, with those lines."""
    return {name: places for name, places in sources.items()
            if places and all(f["content_hash"] in none for f, _ in places)}


def build_holder_in_none_check(unit, interp, conclusion, conclusion_hash):
    """A right holder carried only by files stage 7 concluded NONE (iv,
    must-not, manual), or None when there is none.

    NONE is a person's answer that nothing applies to the file, even by
    inheritance, so no group of the attribution file carries its notices and
    the keep-rights check does not ask for them. What the signature then rests
    on is that answer, so the person confirms it at the final gate; when it is
    wrong, "It is not" goes again from conclusion (``RERUN_FROM``).
    """
    unit_name = unit["unit"]
    found = only_in_none(unit_holder_sources(interp, unit_name),
                         none_hashes(conclusion))
    if not found:
        return None
    places = []
    for name in sorted(found):
        for finding, copyright in found[name]:
            place = ground(finding["path"], finding["content_hash"],
                           copyright_place(copyright), "source")
            if place not in places:
                places.append(place)
    files = sorted({place["path"] for place in places})
    return {
        "id": exception_id.verification("notices", "holder-in-none", unit_name),
        "dimension": "iv",
        "unit": unit_name,
        "action": "keep-notices-and-rights",
        "kind": "must-not",
        "check_kind": "manual",
        "status": "needs-review",
        "severity": "high",
        "detail": (
            f"{len(found)} right-holder name(s) in {unit_name}'s sources are carried "
            f"only by copyright lines in {len(files)} file(s) stage 7 concluded "
            f"NONE, so no license group of the attribution file carries them: "
            f"{', '.join(files)}"
        ),
        "why": (
            "NONE says no license applies to the file even by inheritance; a file "
            "that carries someone's copyright and no license is not one a recipient "
            "may receive under any license, so a person confirms each NONE answer"
        ),
        "fix": (
            "confirm the NONE answers at the final gate; when one is wrong, the run "
            "goes again from conclusion, where the file is answered again"
        ),
        "grounds": [ground("conclusion-result.json", conclusion_hash, "files[].concluded",
                           "requirement")] + places,
    }


def notices_a_person_took_out(report_result):
    """The notices a person took out at stage 9 report: for each, where the
    record holds it (``attribution_groups[<id>].copyright_notices_left_out[<n>]``),
    the places it was read at and the reason.

    Only an entry the person decided counts (``decided_by_person`` with a
    reason): a notice that left the attribution file with no decision recorded
    is the tool's loss, and the keep-rights check stops on it as before.
    """
    out = []
    for group in (report_result or {}).get("attribution_groups") or []:
        for n, entry in enumerate(group.get("copyright_notices_left_out") or []):
            reason = (entry.get("decided_by_person") or {}).get("reason")
            if not reason:
                continue
            places = {(s.get("path"), s.get("location"), s.get("content_hash"))
                      for s in entry.get("sources") or []}
            where = (f"attribution_groups[{group.get('license_id')}]"
                     f".copyright_notices_left_out[{n}]")
            out.append((where, places, reason))
    return out


def notices_a_person_added(report_result, unit_name):
    """The notices a person added at stage 9 report from lines they named
    (the plan's added-line row), in the groups that cover ``unit_name``: for
    each, where the record holds it
    (``attribution_groups[<id>].copyright_notices[<n>]``), the notice as stage
    9 wrote it, the places it was read at and the reason.

    Only an entry the person decided counts (``named_by_person`` with a
    reason). The notice is upstream text: it is compared with the output and
    never copied into this record.
    """
    out = []
    for group in (report_result or {}).get("attribution_groups") or []:
        if unit_name not in (group.get("units") or []):
            continue
        for n, entry in enumerate(group.get("copyright_notices") or []):
            reason = (entry.get("decided_by_person") or {}).get("reason")
            if not entry.get("named_by_person") or not reason:
                continue
            places = [(s.get("path"), s.get("location"), s.get("content_hash"))
                      for s in entry.get("sources") or []]
            where = (f"attribution_groups[{group.get('license_id')}]"
                     f".copyright_notices[{n}]")
            out.append((where, entry.get("statement") or "", places, reason))
    return out


def report_place(location):
    """Stage 9's ``start-end`` written as this record writes a place."""
    first, _, last = (location or "").partition("-")
    if not first.isdigit():
        return "file"
    return f"L{first}" if last in ("", first) else f"L{first}-L{last}"


def taken_out_by(taken_out, finding, copyright):
    """The person's decision that took out the notice at this copyright line,
    or None. The place is the file and the lines, as stage 9 records them
    ("start-end"); a content hash recorded with it must be the file's, so a
    decision about another version of the file does not cover this one."""
    location = copyright.get("location") or {}
    where = f"{location.get('start_line')}-{location.get('end_line')}"
    for held_at, places, reason in taken_out:
        for path, place, content_hash in places:
            if (path == finding.get("path") and place == where
                    and content_hash in (None, finding.get("content_hash"))):
                return held_at, reason
    return None


def copyright_place(copyright):
    location = copyright.get("location") or {}
    start, end = location.get("start_line"), location.get("end_line")
    if start is None:
        return "file"
    return f"L{start}" if end in (None, start) else f"L{start}-L{end}"


def unit_trace_complete(interp, unit_names):
    for iu in interp["units"]:
        if iu["unit"] not in unit_names:
            continue
        for b in iu.get("binaries", []):
            if b.get("trace_status") not in ("traced", "no-build"):
                return False
    return True


def scope_confirmation_of(units, interp):
    """What the signer reads first: the scope the checks were made against.

    The usage values are written as stage 1 declared them. A value that starts
    with ``unknown-`` is a person recording that they do not know, and stage 8
    weighed it the heavier way; writing it as true or false here would show the
    signer an answer nobody gave. ``None`` (null) is an item not declared.
    """
    unit_names = [u["unit"] for u in units]
    sel = units[0].get("selection", {}).get("from", {}) if units else {}
    return {
        "units": unit_names,
        "distribution_form": sel.get("distribution-form", "binary"),
        "distribution": sel.get("distribution"),
        "modified": sel.get("modified"),
        "network_service": sel.get("network-service"),
        "coverage_note": f"{len(unit_names)} unit(s) you provide; "
        + ("scan/trace complete" if unit_trace_complete(interp, set(unit_names)) else "trace degraded"),
    }


def check_encoding(data):
    """Deliverable encoding faults: (blocked-faults, review-faults)."""
    blocked, review = [], []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["invalid UTF-8"], []
    if "�" in text:
        blocked.append("contains U+FFFD replacement character")
    if data.startswith(b"\xef\xbb\xbf"):
        review.append("has a UTF-8 BOM")
    if "\r" in text:
        review.append("has CR (CRLF) line endings")
    if not data.endswith(b"\n") or data.endswith(b"\n\n"):
        review.append("does not end with exactly one trailing newline")
    return blocked, review


def declared_only_texts(report_result):
    """{licence id: the text stage 9 carried} for each group whose text is the
    lines declaring its licence (rank 4): no file in the package
    carries its full text, so there is no LICENSES/ file to compare."""
    out = {}
    for group in (report_result or {}).get("attribution_groups") or []:
        text = group.get("license_text") or {}
        if text.get("tier") == 4:
            out[group.get("license_id")] = "".join(
                line["statement"] + "\n" for line in text.get("declaration_lines") or [])
    return out


def nothing_ids(report_result):
    """The licence ids for which stage 9 recorded that the package carries
    neither the full text nor a line declaring the licence (rank 5): nothing
    stands in, and LICENSES/ is to have no file for it."""
    return {group.get("license_id")
            for group in (report_result or {}).get("attribution_groups") or []
            if (group.get("license_text") or {}).get("tier") == 5}


def split_texts(report_result):
    """{licence id: [(part id, rank), ...]} for each ``A WITH B`` group stage 9
    searched as its two parts (``exception_text``): the licence's text and the
    exception's, each under ``LICENSES/<part id>.txt`` unless the package
    carries none for it (rank 5)."""
    out = {}
    for group in (report_result or {}).get("attribution_groups") or []:
        if not group.get("exception_text"):
            continue
        out[group.get("license_id")] = [
            ((group.get(key) or {}).get("part_id"), (group.get(key) or {}).get("tier"))
            for key in ("license_text", "exception_text")]
    return out


def nothing_detail(unit_name, concluded, ids, stand_in, none_held):
    """The check's sentence when some licence has nothing in the package:
    what is in ATTRIBUTION_NOTICES.txt for each identifier, and what is not."""
    parts = []
    with_text = [lid for lid in ids if lid not in stand_in and lid not in none_held]
    if with_text:
        parts.append(f"the full text of {', '.join(with_text)} is in "
                     "ATTRIBUTION_NOTICES.txt and resolvable under LICENSES/")
    if stand_in:
        parts.append(f"no file in the package carries the full text of "
                     f"{', '.join(stand_in)}, so the lines the package wrote declaring "
                     "it are there instead, and LICENSES/ has no file for it")
    parts.append(f"no file in the package carries the full text of "
                 f"{', '.join(none_held)} or a line declaring it, so "
                 "ATTRIBUTION_NOTICES.txt carries no text for it and LICENSES/ has no "
                 "file for it; REPORT.md says whoever provides it prepares that text")
    return f"{unit_name}'s concluded license ({concluded}): " + "; ".join(parts)


def build_full_text_check(unit, run_dir, notices_rel, notices_hash, conclusion_hash,
                          report_result=None, report_result_hash=None):
    """The unconditional bundle check (dimension iii, must, auto)."""
    unit_name = unit["unit"]
    declared_only = declared_only_texts(report_result)
    nothing = nothing_ids(report_result)
    split = split_texts(report_result)
    part_missing = []
    ids = split_ids(unit["concluded"])
    notices_path = run_dir / notices_rel
    notices_text = notices_path.read_text(encoding="utf-8") if notices_path.is_file() else ""

    grounds = [ground(notices_rel, notices_hash, "file", "artifact")]
    covered, uncovered = 0, []
    or_left = unit["concluded"] and " OR " in unit["concluded"]
    if or_left:
        uncovered.append(
            {"item": unit["concluded"], "reason": "an unresolved OR remains; conclusion must elect first"}
        )
    else:
        for lid in ids:
            if lid in split:
                # The licence and its exception, each in a file of its own.
                grounds.append(ground(REPORT_RESULT_REL, report_result_hash,
                                      f"attribution_groups[{lid}].exception_text",
                                      "requirement"))
                gaps = []
                for part, tier in split[lid]:
                    part_rel = f"report/LICENSES/{part}.txt"
                    part_path = run_dir / part_rel
                    if tier == 5:
                        part_missing.append(part)
                        continue
                    if not part_path.is_file():
                        gaps.append({"item": part, "reason": f"{part_rel} is missing"})
                        continue
                    part_text = part_path.read_text(encoding="utf-8")
                    grounds.append(ground(part_rel, hash_file(part_path), "file", "artifact"))
                    if not (part_text and part_text in notices_text):
                        gaps.append({"item": part, "reason": "full text not embedded "
                                                             "verbatim in ATTRIBUTION_NOTICES.txt"})
                if gaps:
                    uncovered.extend(gaps)
                else:
                    covered += 1
                continue
            if lid in declared_only:
                # The text is the declaring lines, as stage 9 recorded them.
                grounds.append(ground(REPORT_RESULT_REL, report_result_hash,
                                      f"attribution_groups[{lid}].license_text",
                                      "requirement"))
                if declared_only[lid] and declared_only[lid] in notices_text:
                    covered += 1
                else:
                    uncovered.append(
                        {"item": lid, "reason": "the lines declaring it are not embedded "
                                                "verbatim in ATTRIBUTION_NOTICES.txt"})
                continue
            if lid in nothing:
                # Stage 9 recorded that the package holds nothing for it, so
                # there is no text to find; what holds is that LICENSES/ does
                # not claim one.
                grounds.append(ground(REPORT_RESULT_REL, report_result_hash,
                                      f"attribution_groups[{lid}].license_text",
                                      "requirement"))
                if (run_dir / f"report/LICENSES/{lid}.txt").exists():
                    uncovered.append(
                        {"item": lid, "reason": f"report/LICENSES/{lid}.txt exists, "
                                                "though stage 9 recorded that the package "
                                                "carries no text for it"})
                else:
                    covered += 1
                continue
            lic_rel = f"report/LICENSES/{lid}.txt"
            lic_path = run_dir / lic_rel
            if not lic_path.is_file():
                uncovered.append({"item": lid, "reason": f"{lic_rel} is missing"})
                continue
            full_text = lic_path.read_text(encoding="utf-8")
            grounds.append(ground(lic_rel, hash_file(lic_path), "file", "artifact"))
            if full_text and full_text in notices_text:
                covered += 1
            else:
                uncovered.append(
                    {"item": lid, "reason": "full text not embedded verbatim in ATTRIBUTION_NOTICES.txt"}
                )
    grounds.append(ground("conclusion-result.json", conclusion_hash, f"unit:{unit_name}", "requirement"))

    total = len(ids) if not or_left else 1
    ok = covered == total and not uncovered
    stand_in = [lid for lid in ids if lid in declared_only] if not or_left else []
    none_held = [lid for lid in ids if lid in nothing] if not or_left else []
    if ok and part_missing:
        check_note = (f"; no file in the package carries the full text of "
                      f"{', '.join(part_missing)}, so ATTRIBUTION_NOTICES.txt carries "
                      "the text of the part named with it and LICENSES/ has no file "
                      "for it")
    else:
        check_note = ""
    check = {
        "id": exception_id.verification("attribution", "full-text", unit_name),
        "dimension": "iii",
        "unit": unit_name,
        "action": "include-attribution",
        "kind": "must",
        "check_kind": "auto",
        "status": "satisfied" if ok else "blocked",
        "severity": "info" if ok else "block",
        "detail": (
            f"the full text of {unit_name}'s concluded license ({unit['concluded']}) is in "
            "ATTRIBUTION_NOTICES.txt and resolvable under LICENSES/"
            if ok and not stand_in and not none_held
            else nothing_detail(unit_name, unit["concluded"], ids, stand_in, none_held)
            if ok and none_held
            else (
                f"{unit_name}'s concluded license ({unit['concluded']}) is in "
                f"ATTRIBUTION_NOTICES.txt; no file in the package carries the full "
                f"text of {', '.join(stand_in)}, so the lines the package wrote "
                f"declaring it are there instead, and LICENSES/ has no file for it"
            )
            if ok
            else f"the full text of {unit_name}'s concluded license is not confirmed as bundled"
        ) + check_note,
        "grounds": grounds,
        "coverage": {
            "total_known": total,
            "total": total,
            "covered": covered,
            "uncovered": uncovered,
        },
    }
    if not ok:
        check["why"] = (
            "bundling the concluded license's full text is an unconditional default "
            "(the substance of attribution); a gap would be a silent green"
        )
        check["fix"] = "re-run report forward and bundle the missing full text into the deliverables"
    return check


def build_keep_rights_check(
    unit, interp, run_dir, notices_rel, notices_hash, materials_hash,
    report_result=None, report_result_hash=None, conclusion=None
):
    """Source notices preserved (iv, must-not, auto): the source's right-holder
    names survive into the output. This is the notices half of the
    unconditional bundle, so it runs whether or not keep-notices-and-rights is
    in the obligation table; when that action is present it folds into this
    check instead of raising its own (SKILL.md item 3).

    A name missing from the output whose every copyright line is a notice a
    person took out at stage 9 report (``copyright_notices_left_out``, with
    the reason) is that person's decision, not a loss: it does not stop the
    check, which names each such place and the reason. A name that some other
    line also carries, with no decision taking that line out, still stops it.

    A name carried only by files stage 7 concluded NONE is not asked for here:
    no group carries those notices, and ``build_holder_in_none_check`` puts
    the NONE answers to the person instead.
    """
    unit_name = unit["unit"]
    notices_path = run_dir / notices_rel
    notices_lines = (
        notices_path.read_text(encoding="utf-8").splitlines() if notices_path.is_file() else []
    )

    sources = unit_holder_sources(interp, unit_name)
    in_none = only_in_none(sources, none_hashes(conclusion))
    for name in in_none:
        del sources[name]
    names = sorted(sources)
    missing = []
    first_line = None
    # The names are the scanner's reading, written in ASCII; the attribution
    # file carries each notice as the source writes it (stage 9 takes it from
    # the file), so a name is looked for with accents and case folded on both
    # sides (notice_spelling.fold): "Gaetan Dupre" is found in "Gaëtan Dupré".
    folded_lines = [fold(line) for line in notices_lines]
    taken_out = notices_a_person_took_out(report_result)
    decided = {}  # name -> [(finding, copyright, where the record holds it, reason)]
    for name in names:
        wanted = fold(name)
        line_no = next((n + 1 for n, line in enumerate(folded_lines) if wanted in line), None)
        if line_no is None:
            by_person = [(f, c, *taken_out_by(taken_out, f, c)) for f, c in sources[name]
                         if taken_out_by(taken_out, f, c)]
            if by_person and len(by_person) == len(sources[name]):
                decided[name] = by_person
            else:
                missing.append(name)
        elif first_line is None or line_no < first_line:
            first_line = line_no

    grounds = [
        ground("materials", materials_hash, "upstream copyright notices", "source"),
        ground(
            notices_rel,
            notices_hash,
            f"L{first_line}" if first_line else "file",
            "comparison",
        ),
    ]

    check = {
        "id": exception_id.verification("notices", "keep-rights", unit_name),
        "dimension": "iv",
        "unit": unit_name,
        "action": "keep-notices-and-rights",
        "kind": "must-not",
        "check_kind": "auto",
        "grounds": grounds,
    }
    # The person's decisions, one per notice taken out (a notice may carry more
    # than one of the names): where it was read and the reason. The reason is
    # the person's sentence, not upstream text, so the record may hold it.
    decisions = []
    for name in sorted(decided):
        for finding, copyright, held_at, reason in decided[name]:
            entry = (held_at, finding["path"], copyright_place(copyright), reason,
                     finding["content_hash"])
            if entry not in decisions:
                decisions.append(entry)
    decision_grounds = []
    for held_at in sorted({d[0] for d in decisions}):
        decision_grounds.append(ground(REPORT_RESULT_REL, report_result_hash,
                                       held_at, "requirement"))
    decided_sentence = ""
    if decided:
        decided_sentence = (
            f"; {len(decided)} right-holder name(s) are absent because a person took "
            f"out the notice(s) that carry them at stage 9 report: "
            + "; ".join(f'{path} {place} (reason: "{reason}")'
                        for _, path, place, reason, _ in decisions))

    added = notices_a_person_added(report_result, unit_name) if not names else []
    if not names and in_none and not added:
        # The scanner read right holders, but only in files stage 7 concluded
        # NONE: nothing here is for a group to carry, and the holder-in-none
        # check puts those answers to the person.
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"every right holder the scanner read in {unit_name}'s constituent "
            f"sources is carried only by files stage 7 concluded NONE, which no "
            f"license group carries; the holder-in-none check puts those answers "
            f"to the person"
        )
    elif added:
        # The scanner read no right holder, and the person named the lines at
        # stage 9 report instead (the way "It is not" on this check's screen
        # leads to): each notice they added must be in the output.
        folded_text = " ".join(fold(" ".join(notices_lines)).split())
        absent = [a for a in added
                  if " ".join(fold(a[1]).split()) not in folded_text]
        places = []
        for _, _, at, _ in added:
            for path, location, content_hash in at:
                g = ground(path, content_hash, report_place(location), "source")
                if g not in places:
                    places.append(g)
        held = [ground(REPORT_RESULT_REL, report_result_hash, where, "requirement")
                for where, _, _, _ in added]
        check["grounds"] = grounds + places + held
        named = "; ".join(
            f'{path} {report_place(location)} (reason: "{reason}")'
            for _, _, at, reason in added for path, location, _ in at)
        if absent:
            check["status"] = "blocked"
            check["severity"] = "block"
            check["detail"] = (
                f"the scanner read no right holder in {unit_name}'s constituent "
                f"sources, and {len(absent)} of the {len(added)} notice(s) a person "
                f"added at stage 9 report from the lines they named are missing "
                f"from the output: {named}"
            )
            check["why"] = (
                "the person's notice did not reach the deliverables; this suggests "
                "a breach of the duty to keep the source's notices (must-not: do "
                "not misrepresent origin)"
            )
            check["fix"] = "re-run report forward so that the notices the person added are written"
        else:
            check["status"] = "satisfied"
            check["severity"] = "info"
            check["detail"] = (
                f"the scanner read no right holder in {unit_name}'s constituent "
                f"sources; the {len(added)} notice(s) a person added at stage 9 "
                f"report from the lines they named are in the output: {named}"
            )
    elif not names:
        # Found-nothing is not there-is-nothing: with no right holder in the
        # unit's sources the script compared nothing, so this outcome is for the
        # human (check_kind manual, settled at the gate) instead of a green that
        # says notices were preserved.
        check["check_kind"] = "manual"
        check["status"] = "needs-review"
        check["severity"] = "high"
        check["detail"] = (
            f"no right holder was found in {unit_name}'s constituent sources, so there "
            "was nothing to compare against the output"
        )
        check["why"] = (
            "a unit whose sources carry no copyright line at all is unusual; found-nothing "
            "is not the same as there-is-nothing, so a person confirms it"
        )
        check["fix"] = (
            "check the scan and trace findings for the unit's sources, and record the "
            "confirmation at the final gate; when a source does carry a notice the "
            "scanner did not read, the run goes again from report, where the person "
            "names its lines"
        )
    elif missing:
        # The names are upstream text, so the record holds where they are and
        # not the names: a ground per copyright line that carries one, and the gate quotes those
        # lines on the person's screen with `--copyrights <path>`. A line a
        # person took out is not one of them: it is meant to be absent.
        places = []
        for name in missing:
            for finding, copyright in sources[name]:
                if taken_out_by(taken_out, finding, copyright):
                    continue
                place = ground(finding["path"], finding["content_hash"],
                               copyright_place(copyright), "source")
                if place not in places:
                    places.append(place)
        check["grounds"] = grounds + places + decision_grounds
        files = sorted({place["path"] for place in places})
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            f"{len(missing)} right-holder name(s) in {unit_name}'s source notices "
            f"are missing from the output; the copyright lines that carry them are "
            f"the source grounds after the first two, in {len(files)} file(s): "
            f"{', '.join(files)}" + decided_sentence
        )
        check["why"] = (
            "this suggests a breach of the duty to keep the source's notices "
            "(must-not: do not misrepresent origin)"
        )
        check["fix"] = (
            "re-run report forward and bundle the missing right-holder notices into the deliverables"
        )
    else:
        # Every name is in the output, or absent only because a person took
        # its notices out: the check holds, and names each place taken out.
        places = []
        for _, path, place, _, content_hash in decisions:
            g = ground(path, content_hash, place, "source")
            if g not in places:
                places.append(g)
        check["grounds"] = grounds + places + decision_grounds
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"the source's copyright notices for {unit_name} are preserved in the "
            f"output ({len(names)} right holder(s) compared)" + decided_sentence
        )
    return check


REPORT_RESULT_REL = "report-result.json"  # at the run root (run-and-manifest.md)


REPORT_PLAN_REL = "stages/report-plan.json"  # stage 9's plan (run-and-manifest.md)


def as_in_source_check(read, grounds, unhanded=(), total_handed=0):
    """The ``notices/as-in-source`` check from the places read (iv, must, auto).

    ``read`` is ``notice_in_source.read_notices``' list; ``unhanded`` the
    notices that are not a line of the attribution file (empty before it is
    made). A place not in the lines it was copied from, and a notice not
    handed over, are blocked; a place a letter or digit follows, and a notice
    kept as the scanner's reading, are counted in the detail and stop nothing
    (``notice_in_source``).
    """
    counted = notice_in_source.counts(read)
    stopped = [{"item": f"{r['item']} at {r['path']} lines {r['location']}",
                "reason": r["reason"]}
               for r in read if r["outcome"] in notice_in_source.STOPS]
    stopped += [{"item": item, "reason": "the notice is not a line of the "
                 "attribution file handed over"} for item in unhanded]
    total = len(read) + total_handed
    ok = not stopped
    detail = (
        f"each of the {len(read)} place(s) a notice was copied from holds the notice "
        "as written, read again apart from the copying"
        + (f", and each of the {total_handed} notice(s) is a line of the attribution "
           "file" if total_handed else "")
        if ok else
        f"{len(stopped)} of {total} notice place(s) and line(s) do not hold the notice "
        "as written"
    )
    detail += (f"; {counted['followed']} place(s) where a letter or digit follows "
               f"the notice inside its lines and {counted['scanner-reading']} kept as "
               "the scanner's reading are counted, not compared further")
    check = {
        "id": exception_id.verification("notices", "as-in-source", "package"),
        "dimension": "iv",
        "action": "keep-notices-and-rights",
        "kind": "must",
        "check_kind": "auto",
        "status": "satisfied" if ok else "blocked",
        "severity": "info" if ok else "block",
        "detail": detail,
        "grounds": grounds,
        "coverage": {
            "total_known": total,
            "total": total,
            "covered": total - len(stopped),
            "uncovered": stopped,
        },
    }
    if not ok:
        check["why"] = (
            "a copyright notice that is not what the file it was copied from writes, "
            "or is not in the attribution file, reaches the recipient wrong or not at all"
        )
        check["fix"] = (
            "install a fixed version and make stage 9 report again: the notices are "
            "its output, and nothing a person answers makes them right"
        )
    return check


def source_grounds(read, run_dir):
    """A ground for each file a notice was read from, once, in the order read."""
    out = []
    for r in read:
        path = run_dir / str(r["path"] or "")
        if not r["path"] or not path.is_file():
            continue
        place = ground(r["path"], hash_file(path), "file", "source")
        if place not in out:
            out.append(place)
    return out


def record_notices(report_result):
    """``[(item, notice)]``: every notice stage 9's record hands over."""
    return [(f"{group.get('license_id')} notice {n}", notice)
            for group in report_result.get("attribution_groups") or []
            for n, notice in enumerate(group.get("copyright_notices") or [], 1)]


def build_as_in_source_check(report_result_path, run_dir, notices_rel, notices_hash):
    """Each notice handed over is what its file writes, and is in the
    attribution file (iv, must, auto).

    Stage 9 report copies every notice from the file stage 2 fetched
    (``transform_report.as_written``). This check reads the lines each notice
    names again, without that code (``notice_in_source``), and looks for the
    notice there; then it looks for each notice as a line of the attribution
    file handed over. Every notice and every place it was read, not a few: a
    person comparing two lines the tool put side by side from the same record
    is not a second pair of eyes, and the tool reading the file again is.

    Once for the whole deliverable set, like the left-out check: the
    attribution file is one file whatever the units. A fault is blocked, since
    every record compared is stage 9's own output. Stage 9's plan runs the
    first half before the person reads the plan, and stage 9's end runs the
    whole of it (``stage_end_checks``), so here it is the last net.
    """
    report_result = json.loads(report_result_path.read_text(encoding="utf-8"))
    plan_path = run_dir / REPORT_PLAN_REL
    plan = (json.loads(plan_path.read_text(encoding="utf-8"))
            if plan_path.is_file() else None)
    notices = record_notices(report_result)
    read = notice_in_source.read_notices(run_dir, notices,
                                         notice_in_source.spellings_of(plan))
    notices_path = run_dir / notices_rel
    lines = (set(notices_path.read_text(encoding="utf-8").split("\n"))
             if notices_path.is_file() else set())
    unhanded = [item for item, notice in notices
                if (notice.get("statement") or "") not in lines]
    grounds = [ground(REPORT_RESULT_REL, hash_file(report_result_path),
                      "attribution_groups[].copyright_notices", "requirement"),
               ground(notices_rel, notices_hash, "file", "comparison")]
    grounds += source_grounds(read, run_dir)
    return as_in_source_check(read, grounds, unhanded, len(notices))


def build_plan_as_in_source_check(run_dir):
    """Each notice stage 9's plan offers is what its file writes (iv, must, auto).

    The first half of ``build_as_in_source_check``, at the point a notice's
    words are first decided: stage 9's plan writes each notice row (and each
    spelling a notice is read in) before the person reads it, so a notice not
    in its lines stops the run before anyone looks at the plan. The attribution
    file is not made yet, so the second half waits for stage 9's end.
    """
    plan_path = run_dir / REPORT_PLAN_REL
    if not plan_path.is_file():
        raise FileNotFoundError(f"the plan's check needs {plan_path}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    notices = [(row["id"], row) for row in plan.get("rows") or []
               if row.get("kind") == "copyright-notice"]
    read = notice_in_source.read_notices(run_dir, notices,
                                         notice_in_source.spellings_of(plan))
    grounds = [ground(REPORT_PLAN_REL, hash_file(plan_path), "rows[copyright-notice]",
                      "requirement")]
    grounds += source_grounds(read, run_dir)
    return as_in_source_check(read, grounds)


def build_package_documents_check(report_result_path, run_dir, notices_rel,
                                  notices_hash):
    """Each package document stage 9 put in whole is in the attribution file
    byte for byte (iii, must, auto).

    Stage 9 report's plan offers the package's own legal and attribution
    documents (a NOTICE, an AUTHORS, a second licence document) and records
    which the rule or the person put in (`legal_documents`). This check
    confirms, for every one put in, that the file in the run is the one the
    record names (content hash) and that its whole text, read in the encoding
    the record names, is in the attribution file handed over. Which documents
    to put in is the plan's decision and is not judged again here.

    Once for the whole deliverable set: the attribution file is one file
    whatever the units. A run whose plan offered no documents has nothing to
    check (0 of 0). The text is compared after the change stage 9
    makes to bring it to the deliverables' line convention (``line_breaks``),
    which is what stage 9 put in. A fault is blocked, as for the full text.
    """
    notices_path = run_dir / notices_rel
    handed = notices_path.read_bytes() if notices_path.is_file() else b""
    report_result = json.loads(report_result_path.read_text(encoding="utf-8"))
    report_hash = hash_file(report_result_path)
    put_in = [d for d in report_result.get("legal_documents") or [] if d.get("included")]
    uncovered = []
    grounds = [ground(REPORT_RESULT_REL, report_hash, "legal_documents", "requirement"),
               ground(notices_rel, notices_hash, "file", "comparison")]
    for doc in put_in:
        path = run_dir / doc["path"]
        if not path.is_file():
            uncovered.append({"item": doc["path"], "reason": "the file is not in the run"})
            continue
        if hash_file(path) != doc["content_hash"]:
            uncovered.append({"item": doc["path"], "reason": "the file is not the one "
                              "the record names (content hash)"})
            continue
        grounds.append(ground(doc["path"], doc["content_hash"], "file", "source"))
        try:
            text = path.read_bytes().decode(doc.get("read_as") or "utf-8")
        except (UnicodeDecodeError, LookupError):
            uncovered.append({"item": doc["path"], "reason": "the file does not read in "
                              "the encoding the record names"})
            continue
        if to_convention(text.encode("utf-8"))[0] not in handed:
            uncovered.append({"item": doc["path"], "reason": "its whole text is not in "
                              "the attribution file handed over"})
    ok = not uncovered
    check = {
        "id": exception_id.verification("attribution", "package-documents", "package"),
        "dimension": "iii",
        "action": "include-attribution",
        "kind": "must",
        "check_kind": "auto",
        "status": "satisfied" if ok else "blocked",
        "severity": "info" if ok else "block",
        "detail": (
            f"each of the {len(put_in)} package document(s) stage 9 put in whole is in "
            "the attribution file as read"
            if ok else
            f"{len(uncovered)} of the {len(put_in)} package document(s) stage 9 put in "
            "whole are not confirmed in the attribution file"
        ),
        "grounds": grounds,
        "coverage": {
            "total_known": len(put_in),
            "total": len(put_in),
            "covered": len(put_in) - len(uncovered),
            "uncovered": uncovered,
        },
    }
    if not ok:
        check["why"] = (
            "a document the plan put in whole that the attribution file does not "
            "carry would reach the recipient as if it were there"
        )
        check["fix"] = "rebuild stage 9 report from the approved plan"
    return check


def build_non_selected_side_check(units, run_dir, conclusion_hash, selected_ids):
    """No non-selected side bundled (iv, must-not, auto), once for the whole
    deliverable set: every LICENSES/<id>.txt carries an id some distribution unit
    concluded. Bundling a non-selected side's full text is evidence of having
    distributed under that side: an OR is resolved by electing one side, and a
    license that was not chosen landing in the deliverables is the costliest
    failure to avoid.

    One check, not one per unit: report/LICENSES/ is not split by unit and the
    allowed set is the union of the units' concluded ids, so a per-unit check
    would repeat one fact as many times as there are units. It carries no
    action -- it does not come from an obligation, and so runs regardless of the
    obligation table (SKILL.md item 4)."""
    licenses_dir = run_dir / "report" / "LICENSES"
    leaked = []
    if licenses_dir.is_dir():
        for p in sorted(licenses_dir.iterdir()):
            if p.is_file() and p.suffix == ".txt" and p.stem not in selected_ids:
                leaked.append(p.name)
    unelected = [
        u["unit"] for u in units if u.get("concluded") and " OR " in u["concluded"]
    ]

    grounds = [
        ground(f"report/LICENSES/{name}", hash_file(licenses_dir / name), "file", "artifact")
        for name in leaked
    ]
    grounds.append(
        ground("conclusion-result.json", conclusion_hash, "units[].concluded", "requirement")
    )

    check = {
        "id": exception_id.verification("license-text", "non-selected-side", "package"),
        "dimension": "iv",
        "kind": "must-not",
        "check_kind": "auto",
        "grounds": grounds,
    }
    if unelected:
        # Without an election the allowed set is unknown, so no pass would be
        # honest. conclusion elects before assessment passes, so this path is
        # defensive: an OR left here is a fault in the tool's output that no
        # answer at the final gate could settle, so it blocks.
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            "the bundled license texts cannot be judged: an unresolved OR remains in "
            + ", ".join(unelected)
        )
        check["why"] = (
            "without an election the selected id set is unknown, so a leak can be "
            "neither confirmed nor ruled out"
        )
        check["fix"] = "elect the side in conclusion and re-run report forward"
    elif leaked:
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            "LICENSES/ carries full text no unit you provide concluded: " + ", ".join(leaked)
        )
        check["why"] = (
            "bundling a non-selected side's full text is evidence of having distributed "
            "under that side"
        )
        check["fix"] = (
            "remove those LICENSES/ files from the deliverables and re-run report forward"
        )
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            "every full text bundled under LICENSES/ is a license that a unit you provide "
            f"concluded ({', '.join(sorted(selected_ids))})"
        )
    return check


# The actions whose place is a constraint on how the software is provided, or a
# person's judgement the table does not settle (stage 8's materialized_in
# `constraint` / `manual`). No file in the run shows whether they are met, so
# stage 10 raises no check for them and never asks the signer to confirm one:
# that would have the tool ask a person to vouch for compliance.
# keep-notices-and-rights is a constraint too, but what it asks is in the
# attribution file, and the unconditional notices check reads that.
#
# The last four go here too while this version prepares neither the
# corresponding source, the written offer nor a statement of the changes:
# passing the source on, offering it over a network, the
# installation information and stating the modifications. A check for one of
# them could be settled by nothing in the run, so it would hold the signature
# for good.
LEFT_TO_THE_PROVIDER = (
    "do-not-misrepresent-origin",
    "preserve-relink-and-debug",
    "manual-review",
    "same-license",
    "provide-source",
    "disclose-on-network-use",
    "provide-installation-information",
    "state-modifications",
)


def left_to_the_provider_entry(unit, action_entry):
    """One unit's action handed to whoever provides the software, with the
    obligations behind it as the obligation data words them (the reference's
    last element is that wording; MUST / MUST NOT is the obligation's kind).
    Copied from assessment, never composed here."""
    action = action_entry.get("action")
    obligations = []
    for ob in unit.get("obligations_resolved", []):
        if ob.get("action") != action:
            continue
        row = {
            "license": ob.get("license"),
            "kind": ob.get("kind"),
            "obligation_ref": ob.get("obligation_ref"),
        }
        if ob.get("condition"):
            row["condition"] = ob["condition"]
        if row not in obligations:
            obligations.append(row)
    entry = {
        "unit": unit["unit"],
        "action": action,
        "materialized_in": action_entry.get("materialized_in"),
        "from_licenses": list(action_entry.get("from_licenses", [])),
        "obligations": obligations,
    }
    if action_entry.get("depends_on_choice"):
        entry["depends_on_choice"] = action_entry["depends_on_choice"]
    return entry


# The answers a person may give to a question whose answers are fixed, and the
# sentence each one records. Only the declaration's five
# values are asked this way; the other answer to that question ("something
# differs") ends the gate in a re-run from scope, so it records nothing here.
ANSWERS = {
    "all-five-describe-the-product": {
        "check": ("declared-vs-built", "declaration", "unverifiable"),
        "sentence": (
            "At the final gate, the five values no file in this run records were "
            "shown: {shown}. The answer chosen was: all five match how you use and provide it."
        ),
    },
}


def answer_of(decision, check, report_path, run_dir):
    """The recorded sentence and its provenance for a fixed answer.

    The values shown are read from the declaration-against-build report the
    check rests on, so the sentence says what was on the screen and nothing the
    run composed. Fail closed on an unknown answer, an answer to another check,
    or a report that is absent or moved since the check was built."""
    name = decision.get("answer")
    spec = ANSWERS.get(name)
    if spec is None:
        sys.exit(f"transform_verification: unknown answer {name!r} for "
                 f"{decision.get('check_id')!r} (known: {sorted(ANSWERS)}) -- fail closed")
    if check["id"] != exception_id.verification(*spec["check"]):
        sys.exit(f"transform_verification: answer {name!r} does not answer "
                 f"{check['id']!r} -- fail closed")
    if decision.get("note") or decision.get("wording_ref"):
        sys.exit(f"transform_verification: answer {name!r} for {check['id']!r} also "
                 "carries a note or a wording reference; the sentence of a fixed "
                 "answer is the tool's -- fail closed")
    if report_path is None or not Path(report_path).is_file():
        sys.exit("transform_verification: answer "
                 f"{name!r} needs --declared-vs-built-report, the report whose "
                 "values were shown -- fail closed")
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    values = report.get("not_checkable", [])
    if not values:
        sys.exit("transform_verification: the declaration-against-build report lists "
                 "no value no file records, so there is nothing the answer could be "
                 "about -- fail closed")
    shown = "; ".join(f"{v.get('value')} = {json.dumps(v.get('declared'))}"
                      for v in values)
    try:
        where = Path(report_path).resolve().relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        where = str(report_path)
    return {
        "note": spec["sentence"].format(shown=shown),
        "answer": {
            "name": name,
            "shown": {"path": where, "content_hash": hash_file(report_path)},
        },
    }


def build_action_check(unit_name, action_entry, conclusion_hash):
    """An assessment action stage 10 neither folds into the unconditional
    checks nor hands over is one it does not know: a check for a person, never
    dropped (fail toward the human)."""
    action = action_entry.get("action", "")
    base = {
        "unit": unit_name,
        "action": action,
        "check_kind": "auto",
        "grounds": [
            ground("conclusion-result.json", conclusion_hash, f"unit:{unit_name}", "requirement")
        ],
    }
    # Unrecognized action: never dropped (fail toward the human).
    return {
        "id": exception_id.verification("review", "unrecognized-action", unit_name),
        "dimension": "v",
        **base,
        "check_kind": "manual",
        "kind": "must",
        "status": "needs-review",
        "severity": "high",
        "detail": f"an unrecognized action ({action}) for {unit_name} is routed to a human check",
        "why": "an obligation action the script does not know is never dropped silently",
        "fix": "confirm what the action means and add it to the check_kind table",
    }


def build_self_describing_check(unit, run_dir, conclusion_hash, sd_reports):
    """consistency-auto: a conclusion-baked instrumented binary, when present.

    Consumes the check_self_describing_binary.py report (the same idiom as
    the spdx-ids check): the embedded values must be the conclusions -- not
    detections -- and must cover the unit's in-scope files.
    No embedded artifact = not-applicable; an embedded
    artifact without a report is refused (``MissingReport``): the check did not
    run, which the orchestrator mends by running it and calling again, so it
    never passes silently and never waits on a person. An embedded value not in
    the conclusions is blocked: it is report's output, which no answer at the
    final gate could settle."""
    unit_name = unit["unit"]
    embedded_dir = run_dir / SUPPLIED_DIR / unit_name
    embedded = (
        sorted(p for p in embedded_dir.iterdir() if p.is_file())
        if embedded_dir.is_dir() else []
    )
    check = {
        "id": exception_id.verification("self-describing-binary", "consistency", unit_name),
        "dimension": "consistency-auto",
        "unit": unit_name,
        "check_kind": "auto",
        "grounds": [
            ground("conclusion-result.json", conclusion_hash, f"unit:{unit_name}", "requirement")
        ],
    }
    if not embedded:
        check["status"] = "not-applicable"
        check["severity"] = "info"
        check["reason"] = (
            "no applicable target: there is no conclusion-baked self-describing binary "
            "(either scope does not include binary distribution, policy stops it, or "
            "there is no instrumented binary)"
        )
        return check
    for p in embedded:
        check["grounds"].append(ground(
            f"{SUPPLIED_DIR}/{unit_name}/{p.name}",
            hash_file(p), "file", "artifact",
        ))
    entry = sd_reports.get(unit_name)
    if entry is None:
        raise MissingReport(
            f"{SUPPLIED_DIR}/{unit_name}/ holds a self-describing binary and no "
            "--self-describing-report names that unit: run "
            "check_self_describing_binary.py as the orchestrator's procedure says "
            "and call again with its report")
    report, shown = entry["data"], entry["shown"]
    check["grounds"].insert(
        0, ground(shown, entry["content_hash"], "file", "comparison")
    )
    totals = report.get("totals", {})
    uncovered = []
    for f in report.get("files", []):
        if f.get("result") != "match":
            uncovered.append({
                "item": f"{f.get('path', '?')} = {f.get('concluded', '')}",
                "reason": f.get("reason", f.get("result", "?")),
            })
    for x in report.get("extra_embedded", []):
        uncovered.append({
            "item": f"{x.get('path', '?')} = {x.get('concluded', '')}",
            "reason": "an embedded conclusion that is not in resolution_view",
        })
    check["coverage"] = {
        "total_known": totals.get("expected", 0),
        "total": totals.get("expected", 0),
        "covered": totals.get("match", 0),
        "uncovered": uncovered,
    }
    verdict = report.get("overall", {}).get("verdict", "needs-review")
    if verdict == "blocked":
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            "some embedded values disagree with the conclusions, or some in-scope files "
            "have nothing embedded"
        )
        check["why"] = (
            "a self-describing binary carrying wrong values or coverage gaps misleads "
            "the recipient's verification"
        )
        # Point at the cause, not at the consumer. Re-running stage 9 only helps
        # when the embedding itself failed; when the embedding input's FileName
        # disagrees with the `.esstra` record, the value comes from the
        # conclusion's resolution_view and stage 9 will reproduce it however many
        # times it runs (invariant I10).
        check["fix"] = (
            "a not-embedded entry has two causes: the embedding failed (re-run "
            "report and re-embed), or the embedding input's file name disagrees "
            "with the `.esstra` record -- `esstra update` matches on the checksum "
            "AND the trailing name, so re-running report cannot change it and the "
            "fix is upstream, where that path is written (trace's "
            "involved_files[].path). Check which before re-running anything; a "
            "mismatch entry is always the former"
        )
    elif verdict == "needs-review":
        # Values report embedded that the conclusions do not hold: report's
        # output, so a fixed version, not a person at the final gate, mends it.
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            "the conclusions reconcile, but the binary carries embedded values "
            "that are not in the conclusions"
        )
        check["why"] = (
            "a recipient reading the binary's record would read licenses the "
            "conclusion does not hold"
        )
        check["fix"] = (
            "re-run report and re-embed from the conclusions; an extra value that "
            "comes back is an error in the tool's output"
        )
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"the embedded values match the conclusions and cover the scope "
            f"({totals.get('match', 0)}/{totals.get('expected', 0)})"
        )
    return check


def build_encoding_check(run_dir, deliverables):
    """consistency-auto: deliverable encoding (UTF-8 / no BOM / LF / one
    trailing newline / no U+FFFD)."""
    grounds = []
    blocked_faults, review_faults = [], []
    covered = 0
    for rel in deliverables:
        p = run_dir / rel
        data = p.read_bytes()
        grounds.append(ground(rel, hash_file(p), "file", "artifact"))
        blocked, review = check_encoding(data)
        if blocked:
            blocked_faults.append({"item": rel, "reason": "; ".join(blocked)})
        elif review:
            review_faults.append({"item": rel, "reason": "; ".join(review)})
        else:
            covered += 1
    total = len(deliverables)
    check = {
        "id": exception_id.verification("encoding", "deliverables", "package"),
        "dimension": "consistency-auto",
        "check_kind": "auto",
        "grounds": grounds,
        "coverage": {
            "total_known": total,
            "total": total,
            "covered": covered,
            "uncovered": blocked_faults + review_faults,
        },
    }
    if blocked_faults:
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = "the deliverables carry mangled text (invalid UTF-8 or U+FFFD)"
        check["why"] = (
            "mangled text misrenders the authors' notices and breaks faithful reproduction"
        )
        check["fix"] = (
            "regenerate the report output, reading the originals as bytes and handling "
            "them strictly as UTF-8"
        )
    elif review_faults:
        # report writes every deliverable in the convention (it strips a BOM,
        # writes LF and ends with one line break, and records each change), so
        # a deviation is an error in the tool's output, which no answer at the
        # final gate could settle.
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            "the deliverables deviate from the encoding convention (BOM, CRLF, or trailing newline)"
        )
        check["why"] = (
            "report writes the deliverables in this convention, so a deviation is "
            "an error in its output, and it breaks easily in downstream ingestion"
        )
        check["fix"] = (
            "re-run report forward with a fixed version, which writes the convention "
            "(UTF-8, LF, exactly one trailing newline)"
        )
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            "the deliverables are UTF-8, with no BOM, LF-terminated, with a trailing newline "
            "and no replacement characters (U+FFFD)"
        )
    return check


#: The variable containers/run.sh passes the invoking user's home in (HOME
#: inside the container is /tmp). Named once here and once in run.sh.
USER_HOME_ENV = "UTADOLI_USER_HOME"

#: The run's own places, spelled as a deliverable would carry them: the three
#: materials partitions and the staging area. ``materials/`` alone is not
#: looked for, since an upstream text may say "materials/" for its own reasons.
RUN_INTERNAL_PLACES = ("materials/upstream/", "materials/build-generated/",
                       "materials/build-fetched/", ".staging/")
#: Stage 4 trace's work area; with the source tree's name it spells the
#: build's copy of the tree, which stage 4's rules replace with ``.``. A run
#: whose work area was ``.build/`` is caught by the same string.
WORK_AREA_NAMES = ("build",)


def run_internal_spellings(run_dir):
    """The run's own place names, as strings no deliverable may carry.

    The materials partitions, the staging area, and the build's copy of the
    source tree (``build/zlib-1.3/``) when the run holds exactly one tree under
    ``materials/upstream/`` -- the one stage 4 trace builds. With no such tree
    the build's copy has no name to look for; the rest are still looked for.
    """
    spellings = list(RUN_INTERNAL_PLACES)
    upstream = Path(run_dir) / "materials" / "upstream"
    trees = ([p.name for p in upstream.iterdir() if p.is_dir()]
             if upstream.is_dir() else [])
    if len(trees) == 1:
        spellings += [f"{area}/{trees[0]}/" for area in WORK_AREA_NAMES]
    return spellings


def builder_place_spellings(run_dir):
    """The byte strings that name where this run was made, as bytes to look for,
    and whether the user's home is among them.

    The run directory's absolute path and its suffixes of two or more components
    (``run_paths.foreign_spellings``, the one invariant I16 uses), and the home
    directory of whoever runs this. The home directory is in the list because it
    carries the user's name, which is personal data the recipient has no use for,
    and a run made somewhere other than under the home directory would otherwise
    slip past. The run's own place names are in it too (``run_internal_spellings``):
    they mean nothing outside the run, and a deliverable that carries one shows
    how the run was laid out instead of naming the file (the SBOMs name their
    files from the top of the source tree).

    The home is the one ``containers/run.sh`` hands in as ``UTADOLI_USER_HOME``
    whenever that variable is set, because inside the container HOME is /tmp:
    reading HOME there would look for /tmp/ and miss the user's name. Set but
    empty means run.sh could not resolve the host's home, so no home is looked
    for. Unset (this script run directly on the host) falls back to HOME.
    """
    spellings = set(run_paths.foreign_spellings(run_dir))
    spellings.update(run_internal_spellings(run_dir))
    handed = os.environ.get(USER_HOME_ENV)
    if handed is not None:
        home = Path(handed).resolve() if handed else None
    else:
        try:
            home = Path.home().resolve()
        except (KeyError, RuntimeError):
            home = None
    # A home of one component (`/root`) still names a user; only `/` names none.
    home_known = home is not None and len(home.parts) >= 2
    if home_known:
        spellings.add(str(home) + "/")
    return sorted(s.encode("utf-8") for s in spellings), home_known


def recipient_places(run_dir, report_dir):
    """The directories whose files a recipient is handed: ``report/``, and
    ``supplied/`` when report wrote a self-describing binary there."""
    supplied = run_dir / SUPPLIED_DIR
    return [report_dir] + ([supplied] if supplied.is_dir() else [])


def build_builder_paths_check(run_dir, places):
    """consistency-auto: no file a recipient is handed names where the run was made.

    Every file under the places is read as bytes, the self-describing binary
    included -- the path ESSTRA records is a string inside it like any other.
    Which file carries a hit is named; the spelling found is not, because it is
    the very path (with the user's name) the check exists to keep from going
    further. A hit blocks: once the files are handed over the path cannot be
    taken back.

    ``places`` are the directories looked at, and the sentences name them. At
    stage 10 and at report's end they are ``report/`` and, when there is a
    self-describing binary, ``supplied/`` (``recipient_places``); at trace's end
    it is ``instrumented-binaries/``, the binaries the self-describing ones are
    made from, so a path trace's wrappers failed to replace stops the run where
    it was made rather than after every judgment (``stage_end_checks``).
    """
    spellings, home_known = builder_place_spellings(run_dir)
    grounds, uncovered = [], []
    place = " and ".join(d.relative_to(run_dir).as_posix() + "/" for d in places)
    files = sorted(p for d in places for p in d.rglob("*") if p.is_file())
    for p in files:
        rel = p.relative_to(run_dir).as_posix()
        data = p.read_bytes()
        grounds.append(ground(rel, hash_file(p), "file", "artifact"))
        if any(s in data for s in spellings):
            uncovered.append({
                "item": rel,
                "reason": ("names the directory the run was made in, a place inside "
                           "the run, or the user's home"),
            })
    total = len(files)
    check = {
        "id": exception_id.verification("builder-paths", "deliverables", "package"),
        "dimension": "consistency-auto",
        "check_kind": "auto",
        "grounds": grounds,
        "coverage": {
            "total_known": total,
            "total": total,
            "covered": total - len(uncovered),
            "uncovered": uncovered,
        },
    }
    if uncovered:
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            f"{len(uncovered)} of the {total} files under {place} name the directory "
            "the run was made in, a place inside the run, or the user's home directory"
        )
        check["why"] = (
            "the recipient would receive the user's name and the layout of the machine "
            "the run was made on, and a file once handed over cannot be taken back"
        )
        check["fix"] = (
            "for a self-describing binary, rebuild at stage 4 trace, whose compiler "
            "wrappers replace the run's places before ESSTRA records them, and run "
            "report forward; for any other file, find which "
            "stage wrote the path and correct that stage"
        )
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"none of the {total} files under {place} names the directory the run was "
            "made in, a place inside the run, or the user's home directory"
        ) if home_known else (
            f"none of the {total} files under {place} names the directory the run was "
            "made in or a place inside the run; the user's home directory was not "
            "known, so it was not looked for"
        )
    return check


def confirmed_outside_list(conclusion):
    """The ``LicenseRef-`` names a person confirmed at the conclusion gate as
    licenses the SPDX list does not hold (``human_decision.outside_list`` on any
    cell of ``conclusion-result.json``)."""
    cells = list((conclusion or {}).get("files") or [])
    cells += list((conclusion or {}).get("units") or [])
    if (conclusion or {}).get("package"):
        cells.append(conclusion["package"])
    names = set()
    for cell in cells:
        names.update(((cell or {}).get("human_decision") or {}).get("outside_list") or [])
    return frozenset(names)


def _only_confirmed_outside(expression, confirmed):
    """Whether an expression the id report did not pass holds nothing but names
    outside the list that a person confirmed at the conclusion gate."""
    reasons = expression.get("reasons") or []
    return (expression.get("verdict") == "needs-review" and bool(reasons)
            and all(r.get("code") == "licenseref-custom"
                    and r.get("token") in confirmed for r in reasons))


def build_spdx_ids_check(report_path, conclusion_hash, run_dir, confirmed=frozenset()):
    """consistency-auto: the pinned-registry id check, consumed as a
    report from check_spdx_ids.py, as one or two checks.

    No report is refused (``MissingReport``), never silently green. A name
    outside the SPDX list that a person confirmed at the conclusion gate
    (``confirmed``) is not an error: it goes into a second check with
    ``check_kind: manual``, which puts those names in front of the signer.
    Every other expression the report did not pass --
    an id the list does not resolve, a deprecated id, a spelling the list does
    not use -- is the tool's output, since a person's answer was checked at the
    conclusion gate as it was given, so the automatic check blocks."""
    check = {
        "id": exception_id.verification("spdx-ids", "expressions", "package"),
        "dimension": "consistency-auto",
        "check_kind": "auto",
        "grounds": [
            ground("conclusion-result.json", conclusion_hash, "all expression fields", "requirement")
        ],
    }
    if report_path is None or not Path(report_path).is_file():
        raise MissingReport(
            "the SPDX expression id report is absent (check_spdx_ids.py was not "
            "run): run it as the orchestrator's procedure says and call again "
            "passing it with --spdx-id-report")

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    reg = report.get("license_ids", {})
    overall = report.get("overall", {})
    totals = overall.get("totals", {})
    registry_label = f"SPDX License List {reg.get('tag', '?')} ({str(reg.get('commit', '?'))[:12]})"

    uncovered, outside, outside_names = [], [], set()
    blocked_seen = review_seen = False
    for t in report.get("targets", []):
        for e in t.get("expressions", []):
            if e.get("verdict") == "satisfied":
                continue
            item = {
                "item": f"{t.get('kind', '?')}:{e.get('path', '?')} = {e.get('expression', '')}",
                "reason": "; ".join(r.get("code", "?") for r in e.get("reasons", [])),
            }
            if _only_confirmed_outside(e, confirmed):
                outside.append(item)
                outside_names.update(r.get("token") for r in e.get("reasons") or [])
                continue
            uncovered.append(item)
            if e.get("verdict") == "blocked":
                blocked_seen = True
            else:
                review_seen = True
    total = sum(totals.get(k, 0) for k in ("satisfied", "needs-review", "blocked"))
    try:  # ground paths are run-dir relative wherever possible
        shown = Path(report_path).resolve().relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        shown = str(report_path)
    check["grounds"].insert(
        0, ground(shown, hash_file(report_path), "file", "comparison")
    )
    check["coverage"] = {
        "total_known": total,
        "total": total,
        "covered": total - len(uncovered),
        "uncovered": uncovered,
    }
    # A report whose overall verdict is not satisfied but which lists no
    # expression is not one to pass: say blocked, as for an unresolvable id.
    unlisted = overall.get("verdict") in ("blocked", "needs-review") and not (
        uncovered or outside)
    if blocked_seen or unlisted:
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            f"the produced SPDX expressions carry ids unresolvable in {registry_label}, "
            "ids in the wrong position, or syntax violations"
        )
        check["why"] = (
            "a non-canonical id propagates to every downstream consumer "
            "(SBOMs, attribution deliverables)"
        )
        check["fix"] = (
            "fix the report's blocked expressions (an upstream mapping, or a human-settled "
            "input) and re-run forward"
        )
    elif review_seen:
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            f"the produced SPDX expressions carry ids {registry_label} does not spell "
            "that way (deprecated ids, non-canonical forms)"
        )
        check["why"] = (
            "a name a person gave was checked at the conclusion gate as it was given, "
            "so an id that is deprecated or not in the list's spelling here is one the "
            "tool wrote, and it propagates to every downstream consumer"
        )
        check["fix"] = (
            "re-run forward with a fixed version from the stage that wrote the "
            "expression; the report names each one"
        )
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"all {total} produced SPDX expressions use ids confirmed canonical "
            f"in {registry_label}"
            + (f", apart from {len(outside)} that carry names outside the list a "
               "person confirmed at the conclusion gate" if outside else "")
        )
    checks = [check]
    if outside:
        names = sorted(n for n in outside_names if n)
        checks.append({
            "id": exception_id.verification("spdx-ids", "outside-list", "package"),
            "dimension": "i",
            "check_kind": "manual",
            "status": "needs-review",
            "severity": "high",
            "detail": (
                f"{len(names)} license name(s) outside the SPDX list, confirmed at the "
                f"conclusion gate, are in {len(outside)} produced expression(s): "
                + ", ".join(names)
            ),
            "why": (
                "a recipient cannot look these names up in the SPDX list; the person "
                "signing sees which licenses the deliverables name that way"
            ),
            "fix": (
                "confirm that each name is the license the conclusion gate recorded, "
                "and record the confirmation at the final gate"
            ),
            "grounds": list(check["grounds"]),
            "coverage": {
                "total_known": len(outside),
                "total": len(outside),
                "covered": 0,
                "uncovered": outside,
            },
        })
    return checks


def build_declared_vs_built_checks(report_path, run_dir):
    """The stage 1 declaration against what the build produced, as two checks.

    Stage 1 scope is the one stage with no deterministic transform of its own: the
    LLM proposes the scope decisions and a person confirms them at the gate. The
    stage's own canon states the gap this closes -- a wrong value "produces a
    clean-looking run with the wrong obligation set, and no later stage can catch
    it". No report is refused (``MissingReport``), never silently green (the
    same shape as the id check above).

    **A comparison a person has to look at is theirs, and was theirs before.**
    The report's needs-review findings (the declared coupling against the form
    of the distribution units, or a distribution unit the build could not be traced
    through) are carried as exceptions after trace, and the conclusion gate
    disposed of them (the orchestrator's SKILL.md, before interpretation). So
    the automatic check does not come out needs-review: it becomes a manual
    one, which confirms against that disposition at the final gate rather than
    re-deciding it -- the shape of a distribution gate's reasons carried here
    from stage 8.

    **Two checks, because only part of the declaration is comparable.** Five
    declared values state facts about how the package is used and provided: who
    receives a copy, what it is combined with, whether the function is offered
    over a network, whether it is provided inside a consumer device, and which
    form the provided software links against. No file in the run holds any of
    them -- a run that builds both a shared and a static library says nothing
    about which one the provided software links against. Folding
    them into the automatic check would let one satisfied line stand for "the
    declaration was verified", which is more assurance than the run earned, so they
    are a second check with ``check_kind: manual``. That is what puts them in front
    of the signer as a decision of their own rather than a sentence in a detail
    line.
    """
    auto = {
        "id": exception_id.verification("declared-vs-built", "declaration", "package"),
        "dimension": "consistency-auto",
        "check_kind": "auto",
        "grounds": [],
    }
    if report_path is None or not Path(report_path).is_file():
        raise MissingReport(
            "the declaration-against-build report is absent "
            "(check_declared_vs_built.py was not run): stage 1 scope has no "
            "deterministic transform of its own, so without it nothing compares "
            "what was declared against what the build produced; pass it with "
            "--declared-vs-built-report and call again")

    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    verdict = report.get("overall", {}).get("verdict", "needs-review")
    comparisons = report.get("comparisons", [])
    findings = report.get("findings", [])
    unverifiable = report.get("not_checkable", [])
    skipped = [c for c in comparisons if c.get("verdict") == "skipped"]
    compared = sum(c.get("checked", 0) for c in comparisons)

    try:  # ground paths are run-dir relative wherever possible
        shown = Path(report_path).resolve().relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        shown = str(report_path)
    auto["grounds"].append(ground(shown, hash_file(report_path), "file", "comparison"))
    for source in report.get("sources", []):
        auto["grounds"].append(ground(source.get("path"), source.get("content_hash"),
                                      "file", "requirement"))

    auto["coverage"] = {
        "total_known": len(comparisons),
        "total": len(comparisons) - len(skipped),
        "covered": sum(1 for c in comparisons if c.get("verdict") == "satisfied"),
        "uncovered": [{"item": f.get("id"), "reason": f.get("detail")}
                      for f in findings]
        + [{"item": c.get("kind"), "reason": c.get("why", "not compared in this run")}
           for c in skipped],
    }

    if verdict == "blocked":
        auto["status"] = "blocked"
        auto["severity"] = "block"
        auto["detail"] = (
            "the declaration and the build disagree: a file was installed that no "
            "declaration accounts for, a declared file was never installed, or the "
            "recipe patches sources the declaration calls untouched"
        )
        auto["why"] = (
            "every obligation in this run was derived from the declaration, so a "
            "declaration that does not describe this build derives the wrong set"
        )
        auto["fix"] = (
            "settle each finding in the report -- correct the declaration or the "
            "build recipe -- and re-run forward from stage 1 scope"
        )
    elif verdict == "needs-review":
        auto["check_kind"] = "manual"
        auto["status"] = "needs-review"
        auto["severity"] = "high"
        auto["detail"] = (
            f"the declaration and the build sit together in a way a person looks at "
            f"({len(findings)} finding(s): the declared coupling against the form of "
            "the units you provide, or a unit you provide that the build could not be traced "
            "through); the run carried them as exceptions after trace, and the "
            "conclusion gate disposed of them"
        )
        auto["why"] = (
            "these have legitimate shapes as well as mistaken ones, and only a "
            "person can tell which this run is; the final signature confirms the "
            "disposition recorded at the conclusion gate rather than re-deciding it"
        )
        auto["fix"] = (
            "confirm each finding against the disposition recorded at the conclusion "
            "gate, or re-run forward from stage 1 scope if the declaration is wrong"
        )
    else:
        auto["status"] = "satisfied"
        auto["severity"] = "info"
        auto["detail"] = (
            f"the declaration and this run's own build record agree: "
            f"{compared} comparisons across "
            f"{len(comparisons) - len(skipped)} of {len(comparisons)} kinds"
            + (f", {len(skipped)} not comparable in this run" if skipped else "")
        )

    declared = "; ".join(f"{u.get('value')} = {u.get('declared')}"
                         for u in unverifiable)
    manual = {
        "id": exception_id.verification("declared-vs-built", "declaration", "unverifiable"),
        "dimension": "i",
        "check_kind": "manual",
        "status": "needs-review",
        "severity": "high",
        "grounds": list(auto["grounds"]),
        "detail": (
            f"{len(unverifiable)} declared values state facts about how the package is "
            f"used and provided that "
            f"no file in this run records, so nothing compared them: {declared}"
        ),
        "why": (
            "these values decide which obligations fire, and this run assessed the "
            "obligations as if each of them held; only the side that uses and provides "
            "the package holds the "
            "facts, so confirming them is the signer's"
        ),
        "fix": (
            "confirm each value against how the package is actually used and provided, "
            "and re-run "
            "forward from stage 1 scope if any of them is wrong"
        ),
        "coverage": {
            "total_known": len(unverifiable),
            "total": len(unverifiable),
            "covered": 0,
            "uncovered": [{"item": u.get("value"), "reason": u.get("why")}
                          for u in unverifiable],
        },
    }
    return [auto, manual]


NOTICES_REL = "report/ATTRIBUTION_NOTICES.txt"
LICENSES_PREFIX = "report/LICENSES/"
README_REL = "report/README-for-recipients.md"

# The places whose files reach a recipient (run-and-manifest.md, Run directory
# layout): the documents beside what is provided, and the provided bytes -- the
# self-describing binary report writes to supplied/<unit>/<basename>. A file
# anywhere else in the run is never handed over, so it is never withheld either.
RECIPIENT_PLACES = ("report/", "supplied/")

# The gate value for a run whose only blocked checks found faults in files
# outside the signed substance. Its own value, not `approvable` with a
# list beside it: a reader written before this value would ignore the list and
# read "everything can be handed over".
GATE_NOT_YET_DELIVERABLE = "approvable-not-yet-deliverable"

# The checks whose findings are files, so whether they hold the signature can be
# decided file by file. Every other blocking check is about the substance itself
# (who holds the rights, which license text, which license id) and stops the run.
FILE_SCOPED_KINDS = frozenset({
    ("encoding", "deliverables"),
    ("builder-paths", "deliverables"),
    ("self-describing-binary", "consistency"),
})
_CHECK_KIND = re.compile(r"^verification:checks\[[^\]]*\]:(?P<family>[^/]+)/(?P<kind>.+)$")

# The heading under which report writes the files that cannot be handed over yet
# into the recipients' guide (transform_report_auxiliary.py writes it; the check
# below reads it). One spelling, and the two places must stay equal.
NOT_YET_HEADING = "## Not yet deliverable"


def in_signed_substance(rel):
    """Whether a run-relative file carries the signed substance.

    What a signature vouches for is what the person judged: the concluded
    license of each distribution unit, the copyright notices, and the attribution
    file with the license texts that carry them. Those
    are ``ATTRIBUTION_NOTICES.txt`` and ``LICENSES/``. The SBOMs, the
    self-describing binary, and the two auxiliary documents are the tool's
    output, not something the person judged, and outside it. No check holds
    the licenses the SBOMs give against the approved conclusion.
    """
    return rel == NOTICES_REL or rel.startswith(LICENSES_PREFIX)


def check_files(check):
    """The run-relative files a file-scoped check found at fault, or None when
    its findings are not files."""
    match = _CHECK_KIND.match(check.get("id") or "")
    if not match or (match["family"], match["kind"]) not in FILE_SCOPED_KINDS:
        return None
    if match["family"] == "self-describing-binary":
        # The whole check is about the embedded binary: its grounds name it.
        return [g["path"] for g in check.get("grounds") or []
                if g.get("role") == "artifact"]
    return [u.get("item") for u in (check.get("coverage") or {}).get("uncovered") or []]


def mark_not_yet_deliverable(checks, run_dir):
    """Give each blocked check whose every finding is a file a recipient is
    handed (under ``report/`` or ``supplied/``) outside the signed substance its
    ``not_yet_deliverable`` list.

    Such a check still says ``blocked`` -- the file is wrong -- but it no
    longer holds the signature: the file is withheld from the recipient until a
    fixed version makes it again. A check with any finding in the substance,
    outside those places (trace's ``instrumented-binaries/``, which nothing
    hands over and which is better stopped where it was made), or not a file
    keeps holding the run.
    """
    for check in checks:
        if check.get("status") != "blocked":
            continue
        files = check_files(check)
        if not files or any(not f or not f.startswith(RECIPIENT_PLACES)
                            or in_signed_substance(f) for f in files):
            continue
        check["not_yet_deliverable"] = [
            {"path": f, "content_hash": hash_file(run_dir / f)} for f in sorted(set(files))]
    return checks


def holds_the_signature(check):
    return check.get("status") == "blocked" and not check.get("not_yet_deliverable")


def not_yet_deliverable_of(checks):
    """The run's files that cannot be handed over yet, one entry per file and
    check that refused it."""
    rows = [{"path": f["path"], "content_hash": f["content_hash"], "check_id": c["id"]}
            for c in checks for f in c.get("not_yet_deliverable") or []]
    return sorted(rows, key=lambda r: (r["path"], r["check_id"]))


def guide_lists(readme_path):
    """The files the recipients' guide says cannot be handed over yet, as
    run-relative paths, or None when it has no such section. The guide names
    each file from its own directory, ``report/`` (a self-describing binary as
    ``../supplied/<unit>/<basename>``; transform_report_auxiliary.guide_name),
    so each name is read back against that directory."""
    if not readme_path.is_file():
        return None
    lines = readme_path.read_text(encoding="utf-8", errors="replace").splitlines()
    if NOT_YET_HEADING not in lines:
        return None
    listed = []
    for line in lines[lines.index(NOT_YET_HEADING) + 1:]:
        if line.startswith("## "):
            break
        found = re.match(r"^- `([^`]+)`", line)
        if found:
            listed.append(posixpath.normpath("report/" + found.group(1)))
    return listed


def build_recipient_guide_check(run_dir, withheld):
    """consistency-auto: the recipients' guide names exactly the files that
    cannot be handed over yet. None when there is nothing to name and the guide
    names nothing, so a run with no such file raises no check.

    Report writes the section at its own end, from the same checks
    (``stage_end_checks``); this is the last net for a guide that missed it.
    It is about the substance's side, not a file to withhold: a recipient handed
    a broken SBOM by a guide that does not warn them is the harm the not-yet-
    deliverable list exists to prevent, so a wrong guide holds the signature.
    The guide itself is left out of the files it must name: a guide that cannot
    be read cannot say so.
    """
    readme = run_dir / README_REL
    listed = guide_lists(readme)
    expected = sorted({r["path"] for r in withheld} - {README_REL})
    if listed is None and not expected:
        return None
    listed = sorted(set(listed or []))
    check = {
        "id": exception_id.verification("recipient-guide", "not-yet-deliverable", "package"),
        "dimension": "consistency-auto",
        "check_kind": "auto",
        "grounds": ([ground(README_REL, hash_file(readme), NOT_YET_HEADING, "artifact")]
                    if readme.is_file() else []),
    }
    missing = [p for p in expected if p not in listed]
    extra = [p for p in listed if p not in expected]
    check["coverage"] = {
        "total_known": len(expected),
        "total": len(expected),
        "covered": len(expected) - len(missing),
        "uncovered": ([{"item": p, "reason": "not named in the guide"} for p in missing]
                      + [{"item": p, "reason": "named in the guide, but no check refused it"}
                         for p in extra]),
    }
    if missing or extra or not readme.is_file():
        check["status"] = "blocked"
        check["severity"] = "block"
        check["detail"] = (
            f"the recipients' guide does not name exactly the {len(expected)} file(s) "
            f"that cannot be handed over yet ({len(missing)} missing, {len(extra)} "
            "named in excess)")
        check["why"] = (
            "a recipient reads the guide to learn what they received; one that does not "
            "say a file is broken hands it over as if it were sound")
        check["fix"] = (
            "re-run report with the stage-end report passed as --not-yet-deliverable, so "
            "the guide is written from the checks that refused the files")
    else:
        check["status"] = "satisfied"
        check["severity"] = "info"
        check["detail"] = (
            f"the recipients' guide names the {len(expected)} file(s) that cannot be "
            "handed over yet, and no other")
    return check


def selected_ids_of(units):
    """The ids the distribution units concluded on their selected side."""
    selected = set()
    for u in units:
        if u.get("concluded") and " OR " not in u["concluded"]:
            for lid in split_ids(u["concluded"]):
                selected.add(lid)
                # Stage 9 puts a licence with an exception under LICENSES/ as
                # two files, one for each part.
                parts = re.split(r"\s+WITH\s+", lid.strip("()").strip())
                if len(parts) == 2:
                    selected.update(part.strip("()").strip() for part in parts)
    return selected


def deliverable_paths(run_dir, report_dir):
    """The run-relative deliverables whose encoding is checked."""
    deliverables = []
    if (run_dir / NOTICES_REL).is_file():
        deliverables.append(NOTICES_REL)
    licenses_dir = report_dir / "LICENSES"
    if licenses_dir.is_dir():
        for p in sorted(licenses_dir.iterdir()):
            if p.is_file():
                deliverables.append(f"report/LICENSES/{p.name}")
    # The deliverable names, verbatim: the two SBOMs and the two
    # auxiliary documents are distribution files too, so their encoding is
    # checked the same as the notices.
    for deliverable in ("sbom-spdx.json", "sbom-cyclonedx.json",
                        "README-for-recipients.md", "REPORT.md"):
        if (report_dir / deliverable).is_file():
            deliverables.append(f"report/{deliverable}")
    return deliverables


def load_sd_reports(paths, run_dir):
    """check_self_describing_binary.py reports, keyed by the unit they name."""
    sd_reports = {}
    for rp in paths or []:
        p = Path(rp)
        if not p.is_file():
            continue  # an embedded unit without a readable report is refused (MissingReport)
        data = json.loads(p.read_text(encoding="utf-8"))
        try:  # ground paths are run-dir relative wherever possible
            shown = p.resolve().relative_to(run_dir.resolve()).as_posix()
        except ValueError:
            shown = str(rp)
        sd_reports[data.get("unit")] = {
            "data": data, "shown": shown, "content_hash": hash_file(p),
        }
    return sd_reports


# Where each stage keeps the files these checks read, inside a finalized run.
STAGE_END_INPUTS = {
    "conclusion": "conclusion-result.json",
    "assessment": "assessment-result.json",
    "interpretation": "stages/interpretation-result.json",
    "report_result": REPORT_RESULT_REL,
}


def stage_end_checks(stage, run_dir, spdx_id_report=None, self_describing_reports=()):
    """This stage's stopping checks over what ``stage`` made, at that stage's end.

    A check here that blocks, if found only at stage 10 after the person has made
    every judgment, reads as their mistake. So the orchestrator runs the same checks at
    the end of the stage whose output they look at -- through
    ``check_run_consistency.py --stage``, the step that already stops a run at a
    stage's end -- and stage 10 still runs them as the last net. The checks are
    the very functions stage 10 runs, so the two can never disagree about what
    passes; only the set differs, by which stage made what each looks at
    (the orchestrator's ``stop_causes.CATALOG``, ``made_by``):

      trace   the builder-paths check over ``instrumented-binaries/``: the path
              a self-describing binary carries was put there by trace's compiler
              wrappers, and nothing after trace removes it.
      report-plan  stage 9's plan, once it is finalized and before the
              person reads it: each notice it offers is in the lines it was
              copied from (the first half of the as-in-source check). Not a
              stage's end: the point a notice's words are first decided.
      report  the full text of each concluded license, the right holders kept
              in the notices, each notice left out standing on the one it
              names, each notice handed over being what its file writes and in
              the attribution file, each package document put in being there as read, no
              license text from the side not selected, the self-describing
              binary's values, the deliverables' encoding, no builder path
              under ``report/`` or in the self-describing binary under
              ``supplied/``, and the SPDX ids. A report those checks need that
              was not passed is refused (``MissingReport``) as at stage 10.

    Any other stage has none, and gets an empty list. Returns check objects in
    stage 10's shape, so ``run_stop.py`` reads them with the same reader.
    """
    run_dir = Path(run_dir)
    if stage == "trace":
        binaries = run_dir / "instrumented-binaries"
        if not binaries.is_dir():
            return []
        # Outside the recipient places, so never withheld: the run stops where
        # it was made.
        return [ordered_check(c) for c in mark_not_yet_deliverable(
            [build_builder_paths_check(run_dir, [binaries])], run_dir)]
    if stage == "report-plan":
        # Stage 9's plan, before the person reads it: only the notices it
        # offers against their files. No deliverable is made yet.
        return [ordered_check(build_plan_as_in_source_check(run_dir))]
    if stage != "report":
        return []
    report_dir = run_dir / "report"
    paths = {name: run_dir / rel for name, rel in STAGE_END_INPUTS.items()}
    missing = [str(p) for p in [report_dir, *paths.values()] if not p.exists()]
    if missing:
        raise FileNotFoundError("report's end needs " + ", ".join(missing))
    assessment = json.loads(paths["assessment"].read_text(encoding="utf-8"))
    interp = json.loads(paths["interpretation"].read_text(encoding="utf-8"))
    conclusion = json.loads(paths["conclusion"].read_text(encoding="utf-8"))
    report_result = json.loads(paths["report_result"].read_text(encoding="utf-8"))
    conclusion_hash = hash_file(paths["conclusion"])
    report_result_hash = hash_file(paths["report_result"])
    materials_hash = hash_tree(run_dir / "materials")
    units = assessment.get("units", [])
    notices_path = run_dir / NOTICES_REL
    notices_hash = hash_file(notices_path) if notices_path.is_file() else None
    sd_reports = load_sd_reports(self_describing_reports, run_dir)
    checks = []
    for u in units:
        checks.append(build_full_text_check(u, run_dir, NOTICES_REL, notices_hash,
                                            conclusion_hash, report_result,
                                            report_result_hash))
        checks.append(build_keep_rights_check(
            u, interp, run_dir, NOTICES_REL, notices_hash, materials_hash,
            report_result, report_result_hash, conclusion))
        in_none = build_holder_in_none_check(u, interp, conclusion, conclusion_hash)
        if in_none:
            checks.append(in_none)
        checks.append(build_self_describing_check(u, run_dir, conclusion_hash, sd_reports))
    checks.append(build_as_in_source_check(
        paths["report_result"], run_dir, NOTICES_REL, notices_hash))
    checks.append(build_package_documents_check(
        paths["report_result"], run_dir, NOTICES_REL, notices_hash))
    checks.append(build_non_selected_side_check(
        units, run_dir, conclusion_hash, selected_ids_of(units)))
    checks.append(build_encoding_check(run_dir, deliverable_paths(run_dir, report_dir)))
    checks.append(build_builder_paths_check(
        run_dir, recipient_places(run_dir, report_dir)))
    checks.extend(build_spdx_ids_check(spdx_id_report, conclusion_hash, run_dir,
                                       confirmed_outside_list(conclusion)))
    return [ordered_check(c) for c in mark_not_yet_deliverable(checks, run_dir)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--assessment", required=True, help="assessment-result.json")
    ap.add_argument("--interpretation", required=True, help="interpretation-result.json")
    ap.add_argument("--report-dir", required=True, help="report/ deliverables directory")
    ap.add_argument("--materials-dir", required=True, help="materials/ directory")
    ap.add_argument("--report-result", required=True,
                    help="report-result.json: the notices stage 9 left out, and the "
                         "notice each one equals; the notices a person took out, "
                         "with the places and the reason")
    ap.add_argument(
        "--spdx-id-report",
        help="check_spdx_ids.py report JSON; required: omitted = the call is "
        "refused (exit 2), never silently green",
    )
    ap.add_argument(
        "--declared-vs-built-report",
        help="check_declared_vs_built.py report JSON (the stage 1 declaration "
        "against this run's build record); required: omitted = the call is "
        "refused (exit 2), never silently green",
    )
    ap.add_argument(
        "--self-describing-report",
        action="append",
        help="check_self_describing_binary.py report JSON (one per embedded "
        "unit; repeatable; the unit is read from the report). An embedded unit "
        "without a report = the call is refused (exit 2), never "
        "silently green",
    )
    ap.add_argument(
        "--manual-decisions",
        help="JSON array of gate-recorded manual confirmations "
        "({check_id, decision: 'resolve', by, at, note}); each resolves one "
        "manual needs-review check into satisfied with a human_decision "
        "overlay (the record arrives as input, never "
        "invented). A question whose answers are fixed takes {check_id, "
        "decision, by, at, answer} instead of a note: the tool writes the "
        "sentence. Omitted = manual checks stay needs-review.",
    )
    ap.add_argument("--out", required=True, help="output verification-result.json")
    args = ap.parse_args(argv)

    conclusion_path = Path(args.conclusion)
    assessment_path = Path(args.assessment)
    report_dir = Path(args.report_dir)
    materials_dir = Path(args.materials_dir)
    run_dir = report_dir.parent  # deliverable paths are run-dir relative

    assessment = json.loads(assessment_path.read_text(encoding="utf-8"))
    interp = json.loads(Path(args.interpretation).read_text(encoding="utf-8"))

    conclusion_hash = hash_file(conclusion_path)
    assessment_hash = hash_file(assessment_path)
    report_hash = hash_tree(report_dir)
    materials_hash = hash_tree(materials_dir)

    units = assessment.get("units", [])
    unit_names = [u["unit"] for u in units]
    selected_ids = selected_ids_of(units)

    scope_confirmation = scope_confirmation_of(units, interp)

    notices_path = run_dir / NOTICES_REL
    notices_rel = NOTICES_REL
    notices_hash = hash_file(notices_path) if notices_path.is_file() else None
    deliverables = deliverable_paths(run_dir, report_dir)
    sd_reports = load_sd_reports(args.self_describing_report, run_dir)

    report_result_path = Path(args.report_result)
    report_result = json.loads(report_result_path.read_text(encoding="utf-8"))
    report_result_hash = hash_file(report_result_path)
    conclusion = json.loads(conclusion_path.read_text(encoding="utf-8"))
    try:
        return build_result(args, assessment, interp, conclusion, conclusion_hash,
                            assessment_hash, report_hash, materials_hash, units,
                            selected_ids, scope_confirmation, notices_rel,
                            notices_hash, deliverables, sd_reports, run_dir,
                            report_dir, report_result, report_result_hash)
    except MissingReport as error:
        print(f"transform_verification: {error}", file=sys.stderr)
        return 2


def build_result(args, assessment, interp, conclusion, conclusion_hash,
                 assessment_hash, report_hash, materials_hash, units,
                 selected_ids, scope_confirmation, notices_rel, notices_hash,
                 deliverables, sd_reports, run_dir, report_dir, report_result,
                 report_result_hash):
    """The checks and the result file, once the inputs are read (``main``)."""

    checks = []
    left = []
    for u in units:
        # The two halves of the unconditional bundle: the full text and
        # the notices. Both run whatever the obligation table says, so the two
        # matching actions fold into them below instead of raising their own.
        checks.append(build_full_text_check(u, run_dir, notices_rel, notices_hash,
                                            conclusion_hash, report_result,
                                            report_result_hash))
        checks.append(
            build_keep_rights_check(
                u, interp, run_dir, notices_rel, notices_hash, materials_hash,
                report_result, report_result_hash, conclusion
            )
        )
        in_none = build_holder_in_none_check(u, interp, conclusion, conclusion_hash)
        if in_none:
            checks.append(in_none)
        for a in u.get("actions", []):
            if a.get("action") in ("include-attribution", "keep-notices-and-rights"):
                continue  # folded into the unconditional checks above
            if a.get("action") in LEFT_TO_THE_PROVIDER:
                left.append(left_to_the_provider_entry(u, a))
                continue  # handed over, never confirmed
            checks.append(build_action_check(u["unit"], a, conclusion_hash))
        checks.append(build_self_describing_check(u, run_dir, conclusion_hash, sd_reports))
    checks.append(build_as_in_source_check(
        Path(args.report_result), run_dir, notices_rel, notices_hash))
    checks.append(build_package_documents_check(
        Path(args.report_result), run_dir, notices_rel, notices_hash))
    checks.append(
        build_non_selected_side_check(units, run_dir, conclusion_hash, selected_ids)
    )
    checks.append(build_encoding_check(run_dir, deliverables))
    checks.append(build_builder_paths_check(
        run_dir, recipient_places(run_dir, report_dir)))
    checks.extend(build_spdx_ids_check(args.spdx_id_report, conclusion_hash, run_dir,
                                       confirmed_outside_list(conclusion)))
    checks.extend(build_declared_vs_built_checks(args.declared_vs_built_report,
                                                 run_dir))

    # What stage 8 leaves for the signer, from the two places it puts it.
    #
    # Notices live per unit (`units[].notices`), never at the top level.
    # Reading `assessment["notices"]`, a key the schema does not have, would
    # leave this list empty in every run so that no carried risk reaches the
    # final gate -- silently, because an empty list looks like "nothing to
    # carry".
    #
    # A gate that did not pass is the other place, and it is not a notice: an
    # incompatibility, an unresolved choice or an unknown usage declaration goes
    # into `units[].gate.reasons`. Whoever signs at stage 10 has to see it,
    # because the disposition that let the run continue past stage 8 was made on
    # the strength of it. Stage 10 reads only what stage 8 wrote down -- it does
    # not go to the ledger for the disposition -- so what it says is "stage 8
    # did not pass this unit, and here is why", and the signer confirms against
    # the disposition recorded there.
    carried = []

    def carry(entry, detail, why, location):
        carried.append(entry)
        checks.append({
            "id": exception_id.verification("risk", f"carried-notice-{len(carried)}", "package"),
            "dimension": "v",
            "check_kind": "manual",
            "status": "needs-review",
            "severity": "high",
            "detail": detail,
            "why": why,
            "fix": "review the content and record the confirmation at the final gate",
            "grounds": [ground("assessment-result.json", assessment_hash,
                               location, "source")],
        })

    for index, unit in enumerate(assessment.get("units", []) or []):
        name = unit.get("unit")
        for notice in unit.get("notices") or []:
            kind = notice.get("kind", "notice")
            carry({"kind": kind, "unit": name, "from": "assessment-result.json",
                   "note": notice.get("note", "")},
                  f"confirm the carried risk from assessment on {name}: {kind}",
                  "a carried risk is confirmed by a person before the final sign-off",
                  f"units[{index}].notices")
        gate = unit.get("gate") or {}
        if gate.get("status") in (None, "pass"):
            continue
        for reason in gate.get("reasons") or []:
            carry({"kind": f"gate-{gate['status']}", "unit": name,
                   "from": "assessment-result.json", "note": reason},
                  f"confirm how {name} was disposed of at the distribution gate, "
                  f"which did not pass it: {reason}",
                  "a unit the distribution gate did not pass was carried forward "
                  "on a disposition recorded at that gate; the final signature "
                  "confirms that disposition rather than re-deciding it",
                  f"units[{index}].gate.reasons")

    if args.manual_decisions:
        decisions = json.loads(Path(args.manual_decisions).read_text(encoding="utf-8"))
        by_id = {c["id"]: c for c in checks}
        for d in decisions:
            check = by_id.get(d.get("check_id"))
            if check is None:
                sys.exit(
                    f"transform_verification: manual decision references unknown "
                    f"check {d.get('check_id')!r} -- fail closed"
                )
            if check.get("check_kind") != "manual" or check.get("status") != "needs-review":
                sys.exit(
                    f"transform_verification: manual decision targets {d.get('check_id')!r} "
                    "which is not a manual needs-review check -- fail closed"
                )
            if d.get("decision") != "resolve":
                sys.exit(
                    f"transform_verification: unsupported decision {d.get('decision')!r} "
                    f"for {d.get('check_id')!r} (only 'resolve') -- fail closed"
                )
            answer = None
            if d.get("answer") is not None:
                answer = answer_of(d, check, args.declared_vs_built_report, run_dir)
            needed = ("by", "at") if answer else ("by", "at", "note")
            missing = [k for k in needed if not d.get(k)]
            if missing:
                sys.exit(
                    f"transform_verification: manual decision for {d.get('check_id')!r} "
                    f"lacks {missing} -- the human record is never invented (fail closed)"
                )
            check["human_decision"] = {
                "action": "resolve",
                "overlay_source": "human-gate",
                "by": d["by"],
                "at": d["at"],
                "note": answer["note"] if answer else d["note"],
                "machine_value": check["status"],
            }
            if answer:
                # The sentence is the tool's: what was shown and which answer was
                # chosen. Where it came from is the answer
                # and the report it read, not a wording file.
                check["human_decision"]["answer"] = answer["answer"]
            # The link back to the wording file the person confirmed: apply_wording.py
            # writes it into the decision, and I15 refuses a recorded sentence without it.
            if d.get("wording_ref"):
                check["human_decision"]["wording_ref"] = d["wording_ref"]
            check["status"] = "satisfied"
            check.pop("why", None)
            check.pop("fix", None)

    mark_not_yet_deliverable(checks, run_dir)
    withheld = not_yet_deliverable_of(checks)
    guide = build_recipient_guide_check(run_dir, withheld)
    if guide is not None:
        checks.append(guide)

    by_status = {}
    for s in STATUS_ORDER:
        n = sum(1 for c in checks if c["status"] == s)
        if n:
            by_status[s] = n
    by_dimension = {}
    for d in DIMENSIONS:
        n = sum(1 for c in checks if c["dimension"] == d)
        if n:
            by_dimension[d] = n
    if any(holds_the_signature(c) for c in checks):
        gate = "blocked"
    elif by_status.get("needs-review"):
        gate = "needs-review"
    elif withheld:
        gate = GATE_NOT_YET_DELIVERABLE
    else:
        gate = "approvable"

    inputs = {
        "conclusion": conclusion_hash,
        "assessment": assessment_hash,
        "report_artifacts": report_hash,
        "materials": materials_hash,
    }
    if args.spdx_id_report and Path(args.spdx_id_report).is_file():
        inputs["spdx_id_check"] = hash_file(args.spdx_id_report)
    if (args.declared_vs_built_report
            and Path(args.declared_vs_built_report).is_file()):
        inputs["declared_vs_built_check"] = hash_file(args.declared_vs_built_report)
    if sd_reports:
        inputs["self_describing_checks"] = {
            unit: entry["content_hash"] for unit, entry in sorted(sd_reports.items())
        }

    result = {
        "schema_version": "1",
        "inputs": inputs,
        "scope_confirmation": scope_confirmation,
        "checks": [ordered_check(c) for c in checks],
        "summary": {"by_status": by_status, "by_dimension": by_dimension, "gate": gate},
        "carried_notices": carried,
    }
    if withheld:
        result["not_yet_deliverable"] = withheld
    # Written even when empty: an absent field would not say whether no
    # obligation was left to the provider or the field was not looked at
    # (an empty answer is said, not left out).
    result["left_to_the_provider"] = left
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"wrote {out} (checks={len(checks)}, gate={gate}, "
        f"by_status={by_status})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
