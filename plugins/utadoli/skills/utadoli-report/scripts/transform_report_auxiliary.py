#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""report (stage 9) deterministic transform: the auxiliary deliverables.

Writes the two auxiliary (explanatory) deliverables:
README-for-recipients.md -- the short guide saying what each bundled file is
and which one is primary -- and REPORT.md -- the explanation of how the
licensing of this distribution was concluded, told in the order a recipient
can follow (what this covers -> the declared license -> what is provided and its
composition -> how the license was concluded -> the conclusion -> the
obligations -> where each is fulfilled -> how the bundle was produced).

  transform_report_auxiliary.py --conclusion conclusion-result.json \
      --assessment assessment-result.json --source source-result.json \
      --package-name zlib --package-version 1.3 \
      [--self-describing-unit UNIT]... \
      [--self-describing-report REPORT.json]... [--supplied-dir SUPPLIED_DIR] \
      [--not-yet-deliverable RUN-CONSISTENCY-REPORT.json] \
      --report-result REPORT-RESULT.json --out-dir OUT_DIR

--report-result is `transform_report.py build`'s record. When a group's
text is the lines declaring its licence (rank 4: no file in the
package carries the full text), both documents say so for that identifier --
that `ATTRIBUTION_NOTICES.txt` carries those lines in place of the text and
`LICENSES/` has no file for it -- rather than calling every text a full text.

OUT_DIR is the report directory (`<run>/.staging/report`). The self-describing
binaries are not in it: they are the provided bytes, written to the run's
`supplied/<unit>/<basename>` (run-and-manifest.md, Run directory layout), so
SUPPLIED_DIR names that directory -- `<run>/.staging/supplied` before finalize,
`<run>/supplied` after it. It is required when a unit is declared
self-describing.

**Files that cannot be handed over yet**. At report's end the
orchestrator runs stage 10's stopping checks over what report made
(`check_run_consistency.py --stage report`). A check that refused only files
outside the signed substance -- an SBOM, the self-describing binary, one of
these two documents -- does not stop the run; the orchestrator runs this
transform again with that report as `--not-yet-deliverable`, and the guide gets
a section naming those files, so a recipient is not handed one as if it were
sound. The files are read from the report the checks wrote, never from a list
the orchestrator typed. Stage 10 holds the guide to the same list. Each file is
named by its path from the guide's own directory: a file in `report/` by its
name there, and a self-describing binary, which is outside `report/`, as
`../supplied/<unit>/<basename>`.

A claim about the embedded records is made **only as far as the script has
checked it**. Stage 9 runs `check_self_describing_binary.py` over its
own embedded binary and passes the report in here: when every file matches, the
guide says the checksums let the recipient match them exactly; when some do not,
it gives the count and names them instead. Asserting the match unconditionally
is true only of a run whose embedding came out clean; otherwise the guide tells
its reader the records can be matched exactly when some cannot.

Whether the bundle was cleared for distribution is a different question and is
**not** answered here: this transform runs before the final gate is decided, so
the guide says that the decision is recorded by whoever produced the bundle, and
stops. Writing the verdict itself would mean rewriting a handed-over file after the
signature, which write-once forbids. The guide does not name the record's file:
the verdict record stays in the run and is not in this directory, so a name
would point the recipient at a file they do not have.

Traceability is the style rule: every claim in REPORT.md is
paired with the bundled artifact that lets the recipient verify it ("Verify:
..."), so the report is a chain of checkable statements, not a summary. The
bundle's artifacts are all written from the same one confirmed conclusion, and
the report says so.

The stance is neutral: the report explains how *this* distribution fulfilled
its obligations; it does not instruct the recipient what they must do. No
internal vocabulary (stage names, schema fields, decision-record numbers)
appears; the script action / origin / materialized_in vocabularies are opened
into plain words through fixed dictionaries below, and an unknown value fails
closed (extending the vocabulary must extend the wording here too). The
whole-tree license union stays in the internal record; the report only notes
that the parts of the source tree outside what is provided are out of scope.

Whether provided binaries carry their own embedded records (and therefore
whether the verification guidance appears) is the orchestrator's value,
passed as --self-describing-unit per embedded unit -- report does not judge.

Determinism: every emitted line derives from the inputs and these fixed
templates; the only date is the date the conclusion was confirmed (the
latest annotation_date). No generation timestamp, no tool versions, no reviewer
names (the named sign-off stays in the internal attestation). Same inputs,
same bytes. Output encoding: UTF-8, no BOM, LF, one trailing newline.

Standard library only (runs with the container python3).
"""
import argparse
import json
import posixpath
import sys
from pathlib import Path

# The ESSTRA release named to a recipient is the tool image's pin, read with the
# reader the start-up environment check uses, so the documents name the release
# the run's records were written with and do not go stale when the pin moves.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "utadoli" / "scripts"))
from check_reports import MissingReport, read_report  # noqa: E402  (a check's report, read one way)
import preflight  # noqa: E402

NO_VALUE = ("NOASSERTION", "NONE")

# Machine vocabulary -> recipient words. An unknown value fails closed so a
# vocabulary extension cannot silently reach a recipient as an internal token.
# The action vocabulary already carries the obligation's direction: the stage 8
# canon defines keep-notices-and-rights as "do not erase the notices" and
# do-not-misrepresent-origin as "state the origin truthfully, including the
# positive renaming duty". So each wording below says what the distribution has
# to do, and the atom's must / must-not is deliberately NOT re-applied on top of
# it -- re-applying it inverts the meaning. Keys are kept in the order
# of the canon table, one for each of its rows.
ACTION_TEXT = {
    "include-attribution": "include the copyright notices and license texts, or the references to them the license asks for, with the distribution",
    "provide-source": "provide the corresponding source code",
    "provide-installation-information": "provide the information needed to install and run a modified version on the device",
    "state-modifications": "state the modifications made to the software",
    "same-license": "distribute the derived work under the license this one requires: the same license, or one it names as compatible",
    "disclose-on-network-use": "offer the source to users interacting over a network",
    "keep-notices-and-rights": "keep the notices and rights statements intact",
    "preserve-relink-and-debug": "preserve the recipient's ability to relink and debug",
    "do-not-misrepresent-origin": "not misrepresent the origin of the software",
    "manual-review": "have a person review the item",
}
# What the licenses ask of whoever provides the software. Stage 10
# verification raises no check for these actions and hands them over instead;
# the same list is LEFT_TO_THE_PROVIDER in transform_verification.py, and the
# two lists must stay equal. The last four are here while this
# version prepares neither the source, the written offer nor a statement of
# the changes.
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
LEFT_HEADING_TEXT = "What the licenses ask of whoever provides it"
KIND_TEXT = {"must": "YOU MUST", "must-not": "YOU MUST NOT"}

NOT_PREPARED_TEXT = (f"not prepared by this run; whoever provides it prepares it "
                     f"(see {LEFT_HEADING_TEXT})")
MATERIALIZED_IN_TEXT = {
    "report-notice": "`ATTRIBUTION_NOTICES.txt` (full texts also in `LICENSES/`)",
    # This version bundles no source and writes no offer. The two source
    # actions name where the run kept the source instead (SOURCE_ACTIONS);
    # what is left here is the installation information.
    "source-or-offer": NOT_PREPARED_TEXT,
    "constraint": f"not checked by this run (see {LEFT_HEADING_TEXT})",
    "manual": f"not checked by this run (see {LEFT_HEADING_TEXT})",
}
# The handed-over actions whose place stage 8 names as a file this version does
# not write. state-modifications is placed in report-notice, but nothing in
# ATTRIBUTION_NOTICES.txt states a change, so naming that file would say the
# obligation was met there, which is false.
NOT_PREPARED = ("state-modifications",)
# The actions whose duty is the source itself. This version prepares no source
# deliverable for them (they are in LEFT_TO_THE_PROVIDER), but the run fetched
# the source it worked from and keeps it in the run directory, so their row
# names those places --
# the archive and its unpacked tree, from the source record -- instead of
# saying the source is or is not provided. Whether that serves as the
# corresponding source (what the build needs included) is not judged here.
SOURCE_ACTIONS = ("provide-source", "disclose-on-network-use")


def source_place_text(source_doc):
    """Where the run kept the source it worked from, as a fulfilment cell.

    Paths are from this document's own directory (`report/` is in the run
    directory), as the recipient guide names a supplied binary. A download
    without a kept archive (a route that keeps only the unpacked tree) names
    the tree alone. A source record naming no place fails closed: the row would
    otherwise point at nothing.
    """
    places = []
    for download in source_doc.get("downloads", []):
        tree = ((download.get("location") or {}).get("path") or "").rstrip("/")
        if not tree:
            continue
        archive = download.get("archive") or {}
        if archive.get("path"):
            places.append(f"the archive `../{archive['path']}` "
                          f"({archive.get('content_hash')}) and its unpacked "
                          f"tree `../{tree}/`")
        else:
            places.append(f"the unpacked tree `../{tree}/`")
    if not places:
        fail("the source record names no place the run kept the source; the "
             "row for the source obligations would point at nothing")
    return (f"the source this run fetched, kept in the run directory: "
            f"{'; '.join(places)}. This run does not judge whether it serves "
            f"as the corresponding source (see {LEFT_HEADING_TEXT})")
# A line the obligation data offers as one way among others (EITHER / OR): the
# run records the ways and chooses none, so the line is not a duty on its own.
CHOICE_TEXT = "one of the ways an EITHER / OR in the obligation data offers"
# Said of an obligation under a condition no declared value answers (status
# conditional in stage 8). The condition is the obligation data's own name.
NOT_JUDGED_TEXT = "this run did not judge whether it holds"
ORIGIN_TEXT = {
    "upstream": "from the upstream sources",
    "captured": "generated at build time",
}
# Where the license of a file with no detection came from, opened from the
# conclusion's own reason for the cell. The gate before the build tells the
# approver how the files were decided from the same reason, so the approver and
# the recipient read the same account of the same files (calling every such file
# "concluded at the review" would contradict an approver's "inherited from the
# package declaration"). A person's own action
# on the cell comes first: when a person chose, resolved or changed the value,
# the review is where it was concluded, whatever the script's reason was.
# Keys are the conventional values of `machine_reason_code` (the
# conclusion-machine schema) a cell without a detection can be decided with; a
# reason outside them fails closed.
NO_DETECTION_TEXT = {
    "inherited-from-package-declaration":
        "with no detection, taking the license the package declares",
    "inherited-from-enclosing-license-file":
        "with no detection, taking the license file of the directory they are in",
    "self-declared-file-tag":
        "with no detection, taking the license tag in the file itself",
}
REVIEWED_ACTIONS = ("select", "resolve", "override")
REVIEWED_TEXT = "with no detection, concluded at the review"


def fail(message):
    sys.exit(f"transform_report_auxiliary: {message} -- fail closed")


# How strongly the fetched source was checked, one sentence per value of the
# source record's `verification.method`. The line is written whatever the value
# is: the provenance line above it reads as a checked origin unless the report
# says how far it was checked, and a run that verified the bytes says so as
# plainly as one that could not. The sentence comes from the value alone, never
# from `verification.details` (free text that also holds the container's host
# name and the probed places), so the same record always yields the same line.
# A value outside these fails closed rather than going unsaid.
INTEGRITY_TEXT = {
    "signature-verified":
        "checked against the upstream signature, with a signing key a person "
        "established as trusted in this run.",
    "checksum-verified":
        "checked against a checksum published by upstream.",
    "best-effort":
        "not checked against anything published by upstream: no checksum or "
        "signature was found. This run recorded the hashes of what it received.",
}


def source_integrity_text(source_doc):
    """How strongly each fetched source was checked, for the Source integrity line.

    One sentence when every download was checked the same way; otherwise each
    fetch URL is named with its own sentence. No downloads gives no line (there
    is no provenance line either). A download without a known method fails
    closed: the report would otherwise be silent about a check it cannot name.
    """
    entries = []
    for download in source_doc.get("downloads", []):
        method = (download.get("verification") or {}).get("method")
        if method not in INTEGRITY_TEXT:
            fail(f"source record has a download with verification method "
                 f"{method!r}; the report cannot say how the source was checked")
        url = (download.get("fetched_from") or {}).get("url") or download.get("purl")
        entries.append((url, INTEGRITY_TEXT[method]))
    if not entries:
        return ""
    texts = {text for _, text in entries}
    if len(texts) == 1:
        sentence = entries[0][1]
        return sentence[0].upper() + sentence[1:]
    return " ".join(f"{url}: {text}" for url, text in entries)


def esstra_release():
    """The ESSTRA release the tool image is pinned to (`arg ESSTRA_REF`)."""
    pin = preflight.read_pin(preflight.PIN_FILE)
    release = (pin or {}).get("args", {}).get("ESSTRA_REF")
    if not release:
        fail(f"no ESSTRA_REF in {preflight.PIN_FILE}")
    return release


def opened(dictionary, value, what):
    text = dictionary.get(value)
    if text is None:
        fail(f"no recipient wording for {what} {value!r}; extend the "
             f"dictionary together with the vocabulary")
    return text


def signoff_date(conclusion):
    """The date the conclusion was confirmed (latest annotation_date), date part only."""
    dates = [ann.get("annotation_date")
             for ann in conclusion.get("annotations", [])
             if ann.get("annotation_date")]
    if not dates:
        fail("conclusion has no annotation_date to date the report by")
    return max(dates)[:10]


def counted(count, noun_phrase):
    return f"{count} {noun_phrase}"


def join_and(parts):
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def cells_by_hash(conclusion):
    """The conclusion's file cells, keyed by content hash."""
    return {entry.get("content_hash"): entry
            for entry in conclusion.get("files", [])}


def no_detection_text(cell):
    """How a file with no detection got its license, in recipient words."""
    cell = cell or {}
    action = (cell.get("human_decision") or {}).get("action")
    if action in REVIEWED_ACTIONS:
        return REVIEWED_TEXT
    return opened(NO_DETECTION_TEXT, cell.get("machine_reason_code"),
                  "reason a file without a detection was decided")


def detections_by_hash(conclusion):
    index = {}
    for entry in conclusion.get("files", []):
        slot = index.setdefault(entry.get("content_hash"), [])
        for ev in entry.get("evidence", []):
            expression = ev.get("expression")
            if ev.get("kind") != "detection" or not expression or expression in NO_VALUE:
                continue
            if expression not in slot:
                slot.append(expression)
    return index


def declared_lines(conclusion):
    """The top-level declaration(s): file basename + declared expression."""
    seen = []
    for ev in conclusion.get("package", {}).get("evidence", []):
        if ev.get("kind") != "declared":
            continue
        basename = Path(ev.get("path", "")).name or "its license file"
        expression = ev.get("expression", "")
        if expression and (basename, expression) not in seen:
            seen.append((basename, expression))
    return seen


def unit_composition(view_entries):
    """Counts by origin, opened into recipient words, stable order."""
    counts = {}
    for entry in view_entries:
        origin = entry.get("origin", "")
        counts[origin] = counts.get(origin, 0) + 1
    parts = [counted(counts[origin], opened(ORIGIN_TEXT, origin, "file origin"))
             for origin in counts]  # insertion order = view order, deterministic
    return parts


def unit_conclusion_breakdown(view_entries, det_index, cells):
    """Per concluded expression: total / with agreeing detections / with
    differing detections / with none, the last split by where the license came
    from. All deterministically countable."""
    breakdown = {}
    for entry in view_entries:
        concluded = entry.get("concluded")
        key = concluded if concluded and concluded not in NO_VALUE else None
        slot = breakdown.setdefault(
            key, {"total": 0, "agree": 0, "differ": 0, "none": {}})
        slot["total"] += 1
        detections = det_index.get(entry.get("content_hash"), [])
        if not detections:
            if key is not None:
                how = no_detection_text(cells.get(entry.get("content_hash")))
                slot["none"][how] = slot["none"].get(how, 0) + 1
        elif key is not None and key in detections:
            slot["agree"] += 1
        else:
            slot["differ"] += 1
    return breakdown


def concluded_sentence(unit, breakdown):
    sentences = []
    for concluded, slot in breakdown.items():
        if concluded is None:
            sentences.append(
                f"{slot['total']} file(s) in `{unit}` remain without a "
                f"concluded license; they are listed as such in the SBOMs.")
            continue
        details = []
        if slot["agree"]:
            details.append(f"{slot['agree']} with agreeing scanner detections")
        if slot["differ"]:
            details.append(f"{slot['differ']} where the detections differ "
                           f"from the conclusion (resolved at the review)")
        # Insertion order = view order, so the bytes are deterministic.
        for how, count in slot["none"].items():
            details.append(f"{count} {how}")
        sentences.append(
            f"All {slot['total']} files concluded as {concluded}: "
            f"{join_and(details)}." if len(breakdown) == 1 else
            f"{slot['total']} files concluded as {concluded} "
            f"({join_and(details)}).")
    return " ".join(sentences)


# Why a file the embedded records do not account for cannot be matched, said in
# the recipient's words: the report's own values (`not-embedded`, `mismatch`) are
# internal vocabulary and stay out of a handed-over document.
UNMATCHED_REASON = {
    "not-embedded": "no embedded record",
    "mismatch": "the embedded record disagrees with the concluded license",
}


def unmatched_entries(sd_reports):
    """Files the embedded records do not account for, across every unit.

    Reads the check_self_describing_binary.py reports: anything whose
    `result` is not `match`, plus the reverse direction -- values embedded that
    the conclusion does not carry, which also make the two sides differ. Returns
    `[(path, reason)]` sorted by unit and then by report order, so the documents
    are byte-deterministic.
    """
    rows = []
    for unit in sorted(sd_reports):
        report = sd_reports[unit]
        for f in report.get("files", []):
            if f.get("result") != "match":
                rows.append((
                    f.get("path") or "(unnamed)",
                    UNMATCHED_REASON.get(f.get("result"), "not accounted for"),
                ))
        for extra in report.get("extra_embedded", []):
            rows.append((
                extra.get("path") or "(unnamed)",
                "embedded although the conclusion does not cover this file",
            ))
    return rows


def build_machine_lines(package_name):
    """What else the embedded record lists, besides the package's own files.

    The record lists every file the compiler read, so a recipient running
    `esstra show` sees headers from the build machine (`/usr/include` and the
    like) next to the package's own files; these lines say why. The match is
    counted over the concluded files only, so those headers
    are in neither count. Said with "any", so the sentence stays true of a
    build that read no such file: the check does not count them."""
    return [
        f"Besides the files of {package_name}, the embedded record lists any",
        "other file the compiler read on the build machine, such as system",
        "headers under `/usr/include`, without license information. Those",
        f"files are not part of {package_name}, and neither the SBOMs nor the",
        "matching above count them.",
    ]


def declared_only_ids(report_result):
    """The identifiers whose group carries the lines declaring the licence
    instead of its text (rank 4), in the record's order."""
    return [group.get("license_id")
            for group in (report_result or {}).get("attribution_groups") or []
            if (group.get("license_text") or {}).get("tier") == 4]


def nothing_ids(report_result):
    """The identifiers for which the package carries neither the full text nor
    a line declaring the licence (rank 5), in the record's order."""
    return [group.get("license_id")
            for group in (report_result or {}).get("attribution_groups") or []
            if (group.get("license_text") or {}).get("tier") == 5]


def part_nothing_ids(report_result):
    """The licences and exceptions of an ``A WITH B`` searched as its two parts
    whose own text no file carries, while the other part's text is carried
    (stage 9: ``part_id`` at rank 5), in the record's order."""
    out = []
    for group in (report_result or {}).get("attribution_groups") or []:
        if not group.get("exception_text"):
            continue
        for key in ("license_text", "exception_text"):
            text = group.get(key) or {}
            if text.get("tier") == 5 and text.get("part_id"):
                out.append(text["part_id"])
    return out


def it_them(ids):
    return "it" if len(ids) == 1 else "them"


def ids_text(ids):
    return join_and([f"`{lid}`" for lid in ids])


def left_out_by_no_distribution(assessment_units):
    """How many obligations the declaration ``distribution: none`` left out.

    The assessment stage counted them (``selection.use_cases_not_fired``). None
    where copies are distributed. A unit that declares ``none`` with no count is
    refused: the report would otherwise say nothing was asked.
    """
    counted = None
    for unit in assessment_units:
        selection = unit.get("selection") or {}
        if (selection.get("from") or {}).get("distribution") != "none":
            continue
        rows = selection.get("use_cases_not_fired")
        if rows is None:
            fail(f"unit {unit.get('unit')!r} declares that no copies are "
                 "distributed, and the assessment holds no count of the "
                 "obligations that left out -- run stage 8 assessment again")
        counted = (counted or 0) + sum(row["obligations"] for row in rows)
    return counted


def declared_change(assessment):
    """How stage 1 declared the upstream source of what is provided.

    "unchanged" only when every unit's usage says modified is false;
    "changed" when one says true; "unknown" otherwise (a person recorded not
    knowing, or nothing was declared). Only "unchanged" lets a document name
    what is provided by the upstream release's version and package URL: those
    name the source as published, not a changed build of it. The SBOMs read
    the same function, so the four documents never disagree on it.
    """
    values = [((unit.get("selection") or {}).get("from") or {}).get("modified")
              for unit in assessment.get("units", [])]
    if values and all(value is False for value in values):
        return "unchanged"
    if any(value is True for value in values):
        return "changed"
    return "unknown"


def release_name(package_name, package_version, change):
    """What the two documents call what is provided, in their titles."""
    if change == "unchanged":
        return f"{package_name} {package_version}"
    if change == "changed":
        return f"{package_name}, changed from {package_version}"
    return f"{package_name}, built from {package_version}"


def unset_identity_line(package_name, package_version):
    """The one line both documents give when the SBOMs leave the version and
    package URL unset (the source was not declared unchanged)."""
    return (f"The SBOMs give no version or package URL for what is provided: "
            f"the upstream ones name {package_name} {package_version} as "
            f"published, and its source was not declared unchanged.")


# The CPUs a declaration can build for, each with the words the stage 1 CPU
# screen gives it (the scope skill's references/refusal-sentences.md). The
# schema takes linux/amd64 only (build.platform in distribution-scope.json).
PLATFORM_WORDS = {"linux/amd64": "64-bit x86 Linux"}


def record_platform(report_result):
    """The CPU what is provided was built for, as the stage 9 record holds it
    (package.platform, read from the declaration's build.platform), or None
    when the declaration builds nothing.

    A value with no words here fails closed: the documents would otherwise
    name a CPU this version cannot build for."""
    platform = ((report_result or {}).get("package") or {}).get("platform")
    if platform is None:
        return None
    if platform not in PLATFORM_WORDS:
        fail(f"the stage 9 record names build platform {platform!r}, which "
             f"this version does not build for")
    return platform


def platform_named(platform):
    """`linux/amd64` (64-bit x86 Linux)."""
    return f"`{platform}` ({PLATFORM_WORDS[platform]})"


def platform_sentence(platform, what):
    """The recipients' guide's sentence on the CPU: which CPU the
    files provided were built for, that ``what`` describes that build only, and
    why another CPU is not covered. REPORT.md says the same as one line of
    what it covers."""
    return (f"What is provided was built for {platform_named(platform)}, and "
            f"{what} describes that build only. For another CPU, a package can "
            f"build other source files, so {what} does not describe what is "
            f"provided for another CPU.")


def build_report(conclusion, assessment, source_doc, package_name,
                 package_version, self_describing, sd_reports, declared_only=(),
                 nothing=(), part_nothing=(), platform=None):
    view = conclusion.get("resolution_view", [])
    if not view:
        fail("conclusion carries no resolution_view; nothing to explain")
    units = conclusion.get("units", [])
    if not units:
        fail("conclusion carries no units you provide")
    by_unit = {}
    for entry in view:
        by_unit.setdefault(entry["unit"], []).append(entry)
    det_index = detections_by_hash(conclusion)
    cells = cells_by_hash(conclusion)
    date = signoff_date(conclusion)

    purls, urls = [], []
    for download in source_doc.get("downloads", []):
        if download.get("purl") and download["purl"] not in purls:
            purls.append(download["purl"])
        url = (download.get("fetched_from") or {}).get("url")
        if url and url not in urls:
            urls.append(url)
    integrity = source_integrity_text(source_doc)

    unit_names = [u["unit"] for u in units]
    lines = []
    out = lines.append

    change = declared_change(assessment)
    out(f"# License Compliance Report: "
        f"{release_name(package_name, package_version, change)}")
    out("")
    out("## What this covers")
    out("")
    if change == "unchanged":
        out(f"- OSS: {package_name}, version {package_version}.")
    elif change == "changed":
        out(f"- OSS: {package_name}, built from upstream version "
            f"{package_version} with changes made before the build.")
    else:
        out(f"- OSS: {package_name}, built from upstream version "
            f"{package_version}; its source was not declared unchanged.")
    if purls:
        provenance = "; ".join(purls)
        if urls:
            provenance += f" (fetched from {'; '.join(urls)})"
        label = ("Source provenance" if change == "unchanged"
                 else "Upstream source provenance")
        out(f"- {label}: {provenance}.")
    if change != "unchanged":
        out(f"- {unset_identity_line(package_name, package_version)}")
    if integrity:
        out(f"- Source integrity: {integrity}")
    out(f"- Provided unit(s) this bundle describes: "
        f"{', '.join(f'`{u}`' for u in unit_names)}.")
    if platform:
        out(f"- CPU: built for {platform_named(platform)}. This report "
            f"describes that build only: for another CPU, a package can build "
            f"other source files.")
    out("")
    out("This report explains how the license conclusion for what is provided was")
    out("reached and where each obligation is fulfilled. Every statement is")
    out("paired with the bundled artifact that lets you verify it; all the")
    out("artifacts are written from the same one conclusion, which a person")
    out("confirmed.")
    out("")
    out("## Declared license")
    out("")
    declared = declared_lines(conclusion)
    if declared:
        for basename, expression in declared:
            out(f"The source tree declares its license in `{basename}`: "
                f"{expression}.")
        out("")
        out("Verify: the declared text is bundled verbatim in")
        out("`ATTRIBUTION_NOTICES.txt` and under `LICENSES/`.")
    else:
        out("The source tree carries no top-level license declaration; the")
        out("conclusion rests on the per-file evidence recorded in the SBOMs.")
    out("")
    if declared_only or nothing or part_nothing:
        out("## Licenses whose text the package does not carry")
        out("")
    if declared_only:
        # The package states these licences only with lines naming
        # them, so that is what is carried. Said as a fact about the package,
        # not as a claim that any obligation is or is not met.
        out(f"No file in the package carries the full text of "
            f"{ids_text(declared_only)}; the package states "
            f"{'that license' if len(declared_only) == 1 else 'those licenses'} "
            f"only with lines declaring {'it' if len(declared_only) == 1 else 'them'}, "
            f"such as an `SPDX-License-Identifier:` line.")
        out("`ATTRIBUTION_NOTICES.txt` carries those lines as the package wrote")
        out("them, in place of the text, and `LICENSES/` has no file for")
        out(f"{'it' if len(declared_only) == 1 else 'them'}. This tool takes a "
            f"license's text only from the package.")
        out("")
    if nothing:
        # The package holds nothing for these licences: said as that fact,
        # and the text handed to whoever provides the software, not fetched
        # from elsewhere and not a reason to stop the run.
        out(f"No file in the package carries the full text of {ids_text(nothing)}, "
            f"nor a line declaring {it_them(nothing)}.")
        out("`ATTRIBUTION_NOTICES.txt` carries the copyright notices of the files")
        out(f"concluded to {it_them(nothing)}, with no license text, and "
            f"`LICENSES/` has no file for {it_them(nothing)}.")
        out(f"The text of {ids_text(nothing)} is not prepared by this run; "
            f"whoever provides it prepares it. This tool takes a license's text "
            f"only from the package.")
        out("")
    if part_nothing:
        # One part of a licence with an exception: the other part's text is
        # carried, this part's is not in the package.
        out(f"No file in the package carries the full text of "
            f"{ids_text(part_nothing)}, which the package names together with "
            f"another license or exception in one expression.")
        out("`ATTRIBUTION_NOTICES.txt` carries the text of the other part, and")
        out(f"`LICENSES/` has no file for {it_them(part_nothing)}. The text of "
            f"{ids_text(part_nothing)} is not prepared by this run; whoever "
            f"provides it prepares it.")
        out("")
    out("## What this does not cover")
    out("")
    # Only what bounds this report itself is said here: which files and which
    # build it describes. Topics the run does not examine (patents, trademarks,
    # export control and so on) are not listed -- the report records what the
    # licenses ask, and naming one unexamined topic reads as if the others had
    # been examined.
    out("- **Parts of the source tree that are not in what is provided.** They are")
    out("  outside this report; the internal compliance record keeps the")
    out("  whole-tree picture.")
    # The run hands over the binary it built whether or not the software provided
    # uses it, and asks nobody which bytes are provided (the report SKILL.md, Gate),
    # so the one thing a provider handing over other bytes needs to know is said
    # here.
    out("- **Bytes built outside this run.** The files listed under What is provided")
    out("  and the records embedded in the binary handed over with this bundle")
    out("  describe the build this run made. If a unit is provided as bytes")
    out("  built some other way, this run has not seen which source files went")
    out("  into them, and this bundle does not describe them.")
    out("")
    out("## What is provided")
    out("")
    for unit in unit_names:
        entries = by_unit.get(unit)
        if not entries:
            fail(f"unit {unit!r} has no resolution_view files to describe")
        out(f"`{unit}` is built from {len(entries)} source files, identified "
            f"by tracing the actual build: {join_and(unit_composition(entries))}.")
    out("")
    out("Verify: every file is listed with its SHA-256/SHA-1 checksums and its")
    out("per-file license in `sbom-spdx.json` and `sbom-cyclonedx.json`.")
    for unit in self_describing:
        out(f"The provided `{unit}` additionally carries per-file records")
        out("embedded in its own `.esstra` ELF section, written with"
            f" ESSTRA {esstra_release()} (`esstra show <binary>`).")
        # "the same records" is a claim about this build, so it is made only as
        # far as the script checked it.
        rows = unmatched_entries({unit: sd_reports[unit]})
        if rows:
            noun, pronoun = ("file", "it") if len(rows) == 1 else ("files", "them")
            out(f"For {counted(len(rows), noun)} the embedded records and the")
            out(f"SBOM entries do not line up; `README-for-recipients.md` names "
                f"{pronoun}.")
        else:
            out("They hold the same values as the SBOM entries, matched by")
            out("checksum, file by file.")
    if self_describing:
        out("")
        for line in build_machine_lines(package_name):
            out(line)
    out("")
    out("## How the license was concluded")
    out("")
    for unit in unit_names:
        breakdown = unit_conclusion_breakdown(by_unit[unit], det_index, cells)
        out(f"`{unit}`: {concluded_sentence(unit, breakdown)}")
    out("")
    out(f"The conclusion was confirmed by a named human review on {date}.")
    out("")
    out("Verify: detections and conclusions sit side by side per file in the")
    out("SBOMs (`licenseInfoInFiles` next to `licenseConcluded` in the SPDX")
    out("document; `evidence.licenses` next to `licenses` in the CycloneDX")
    out("document).")
    out("")
    out("## Conclusion")
    out("")
    for unit_entry in units:
        concluded = unit_entry.get("concluded", "")
        if not concluded or concluded in NO_VALUE:
            fail(f"unit {unit_entry.get('unit')!r} has no concluded license")
        out(f"- `{unit_entry['unit']}` -> {concluded}")
    out("")
    out("## Obligations")
    out("")
    assessment_units = assessment.get("units", [])
    left_out = left_out_by_no_distribution(assessment_units)
    if left_out is not None:
        # Before the list, so a short or empty one is not read as what the
        # license asks for.
        out("- This run's declaration says that no copies are distributed, so")
        out("  the obligations that come with distribution are not listed: "
            f"{left_out}")
    any_obligation = False
    for assessment_unit in assessment_units:
        # A line under an EITHER / OR is listed too, said to be one of the ways:
        # leaving it out would drop GPL-2.0's source obligation from this list.
        # So is a line under a condition the run could not judge, said with that
        # condition: leaving it out would drop GPLv3's installation information.
        applicable = [o for o in assessment_unit.get("obligations_resolved", [])
                      if o.get("status") in ("applicable", "choice-required",
                                             "conditional")]
        if not applicable:
            continue
        any_obligation = True
        said = set()
        for obligation in applicable:
            use_case = obligation.get("use_case", "")
            # No modal is chosen from the atom's kind: the action wording already
            # carries the direction, so "must" is the only modal here.
            action_text = opened(ACTION_TEXT, obligation.get("action"), "action")
            prefix = (f"For {use_case.lower()} under the "
                      f"{obligation.get('license', '')} license"
                      if use_case else
                      f"Under the {obligation.get('license', '')} license")
            if obligation.get("status") == "conditional":
                prefix += (f", if {obligation.get('condition', '')} "
                           f"({NOT_JUDGED_TEXT})")
            line = f"- {prefix}: this distribution must {action_text}"
            if obligation.get("status") == "conditional":
                # Several atoms under one condition can carry the same action:
                # say it once.
                if line in said:
                    continue
                said.add(line)
            if obligation.get("depends_on_choice"):
                # Two ways of one choice can carry the same action (GPL-2.0's
                # source and written offer are both provide-source): say it once.
                line += f" ({CHOICE_TEXT})"
                if line in said:
                    continue
                said.add(line)
            out(line + ".")
    if left_out is None and not any_obligation:
        out("- By this run's declaration, no obligation in the obligation data")
        out("  applies to this form of delivery.")
    out("")
    out("By this tool's default, attribution (the copyright notices and the")
    out("full license texts) is bundled whether or not an obligation asks for it.")
    out("")
    out("## Where each obligation is fulfilled")
    out("")
    out("| Obligation / action | Fulfilled in |")
    out("|---|---|")
    for assessment_unit in assessment_units:
        # The atom's must / must-not is not consulted here: the action wording is
        # already the thing to do, so prefixing a prohibition with "do not" would
        # invert it (keep-notices-and-rights is prohibitions only).
        for action in assessment_unit.get("actions", []):
            action_text = opened(ACTION_TEXT, action.get("action"), "action")
            where = opened(MATERIALIZED_IN_TEXT, action.get("materialized_in"),
                           "fulfilment place")
            if action.get("materialized_in") == "report-notice":
                where = notice_place(declared_only, nothing, part_nothing)
            if action.get("action") in NOT_PREPARED:
                where = NOT_PREPARED_TEXT
            if action.get("action") in SOURCE_ACTIONS:
                where = source_place_text(source_doc)
            out(f"| {action_text} | {where} |")
    out(f"| attribution (bundled by this tool's default) | "
        f"{notice_place(declared_only, nothing, part_nothing)} |")
    out("")
    # Said as what the obligation data says, never as an instruction: the tool
    # does not ask anyone to comply.
    out(f"## {LEFT_HEADING_TEXT}")
    out("")
    out("This run did not check the obligations below, which depend on how the")
    out("software is provided, and the signature does not cover them. Each line")
    out("is an obligation as the pinned obligation data words it.")
    out("")
    left_rows = []
    for assessment_unit in assessment_units:
        for ob in assessment_unit.get("obligations_resolved", []):
            if ob.get("action") not in LEFT_TO_THE_PROVIDER:
                continue
            when = ob.get("condition") or ""
            if ob.get("status") == "conditional":
                when = f"if {when} ({NOT_JUDGED_TEXT})"
            if ob.get("depends_on_choice"):
                when = f"{when}; {CHOICE_TEXT}" if when else CHOICE_TEXT
            row = (assessment_unit.get("unit"), ob.get("license"),
                   opened(KIND_TEXT, ob.get("kind"), "obligation kind"),
                   (ob.get("obligation_ref") or "").rsplit("/", 1)[-1],
                   when)
            if row not in left_rows:
                left_rows.append(row)
    if left_rows:
        out("| Unit | License | Kind | As the obligation data words it | When |")
        out("|---|---|---|---|---|")
        for unit, lic, kind, words, when in left_rows:
            out(f"| {unit} | {lic} | {kind} | {words} | {when} |")
    else:
        out("None of the evaluated obligations is of this kind.")
    out("")
    out("## How this bundle was produced")
    out("")
    out("Every artifact in this bundle is written mechanically from one")
    out("conclusion, which a person confirmed. Where a provided binary carries")
    out("embedded records, how far they match the SBOMs is stated above. The")
    out("SBOM identifiers derive from the content (name-based UUIDs), so")
    out("regenerating from the same conclusion yields byte-identical files.")
    # "Confirmed", as in "How the license was concluded": the guide uses
    # "signed off" for the final gate's verdict, so "sign-off" here would read as
    # the day the whole bundle was approved. The date is when a person last
    # decided the conclusion's content; approving the same, unchanged
    # conclusion again after a rebuild does not move it.
    out(f"Date the conclusion was confirmed: {date}.")
    return "\n".join(lines) + "\n"


# The heading the guide's section has, which stage 10 reads back
# (transform_verification.NOT_YET_HEADING; the two must stay equal).
NOT_YET_HEADING = "## Not yet deliverable"


# The run's places whose files reach a recipient: the documents beside what
# is provided, and the provided bytes. A withheld file anywhere else is not one
# a recipient would be handed, so naming it in the guide would be wrong.
RECIPIENT_PLACES = ("report/", "supplied/")


def guide_name(path):
    """How the guide, which sits in ``report/``, names a run-relative file: by
    its path from ``report/``. Stage 10 reads the name back the same way
    (transform_verification.guide_lists; the two must stay inverse)."""
    return posixpath.relpath(path, "report")


def not_yet_deliverable_files(report_path):
    """The files the stage-end checks withheld, named from the guide's own
    directory, from check_run_consistency.py's report at report's end."""
    try:
        doc = read_report(report_path, "check_run_consistency.py", "invariants")
    except MissingReport as error:
        fail(f"--not-yet-deliverable {error}")
    entry = next((e for e in doc["invariants"] if e.get("id") == "S"), None)
    if entry is None:
        fail(f"--not-yet-deliverable {report_path} has no stage-end checks (S); pass "
             "the report of check_run_consistency.py --stage report")
    if entry.get("violations"):
        fail(f"--not-yet-deliverable {report_path} still has a check that stops the "
             "run; a guide is not rewritten for a run that is stopped")
    files = set()
    for check in entry.get("checks") or []:
        for row in check.get("not_yet_deliverable") or []:
            path = row.get("path") or ""
            if (not path.startswith(RECIPIENT_PLACES)
                    or posixpath.normpath(path) != path):
                fail(f"a withheld file outside report/ and supplied/: {path!r}")
            files.add(guide_name(path))
    return sorted(files)


def notice_place(declared_only, nothing=(), part_nothing=()):
    """Where attribution lands, without saying LICENSES/ holds a text it does not."""
    if not declared_only and not nothing and not part_nothing:
        return MATERIALIZED_IN_TEXT["report-notice"]
    parts = ["full texts also in `LICENSES/`"]
    if declared_only:
        parts.append(f"for {ids_text(declared_only)}, the lines declaring "
                     f"{it_them(declared_only)}, since the package carries no "
                     f"full text")
    if nothing:
        parts.append(f"for {ids_text(nothing)}, no text, since the package "
                     f"carries neither the text nor a line declaring "
                     f"{it_them(nothing)}; whoever provides it prepares the text")
    if part_nothing:
        parts.append(f"for {ids_text(part_nothing)}, no text, since the package "
                     f"carries no full text of {it_them(part_nothing)}; whoever "
                     f"provides it prepares the text")
    return "`ATTRIBUTION_NOTICES.txt` (" + "; ".join(parts) + ")"


def build_readme(package_name, package_version, self_describing, sd_reports,
                 not_yet=(), declared_only=(), nothing=(), part_nothing=(),
                 change="unchanged", platform=None):
    lines = []
    out = lines.append
    name = release_name(package_name, package_version, change)
    out(f"# About This Compliance Bundle: {name}")
    out("")
    if change == "unchanged":
        out(f"This directory accompanies the distribution of {name} "
            f"and carries its license compliance artifacts.")
    else:
        out(f"This directory accompanies the distribution of {name}, "
            f"and carries its license compliance artifacts.")
        out(unset_identity_line(package_name, package_version))
    if platform:
        out(platform_sentence(platform, "this bundle"))
    out("")
    # The file names below are the same in every bundle, whichever OSS it
    # covers, so bundles gathered flat into one directory overwrite each
    # other's notices. Both people who may gather them read this: whoever
    # provides the software, and a recipient who builds it into software of
    # their own. "This directory", not report/: a bundle copied to a directory
    # named after its OSS has no report/ at the recipient's end.
    out("The file names in this directory are the same in every bundle produced")
    out("this way, whichever OSS it covers. To combine this bundle with the")
    out("bundles of other OSS, copy this directory whole into a separate")
    out("directory for each OSS.")
    out("")
    out("## What each file is")
    out("")
    out("- `ATTRIBUTION_NOTICES.txt` -- the attribution notices: the copyright")
    out("  notices and full license texts of the licenses concluded for what")
    out("  is provided. It is the file that carries the attribution; everything")
    out("  else is supporting material.")
    # Said as "concluded for what is provided", as LICENSES/ is filled, and not
    # as "used in the SBOMs": the SBOMs also carry identifiers that were merely
    # detected (licenseInfoInFiles, evidence.licenses), so on a package whose
    # conclusion differs from its detections that would name files that are
    # not there.
    out("- `LICENSES/` -- one file per license identifier concluded for what")
    out("  is provided, resolving each identifier to its full text.")
    if declared_only:
        out(f"  No file in the package carries the full text of "
            f"{ids_text(declared_only)}, so `LICENSES/` has no file for "
            f"{'it' if len(declared_only) == 1 else 'them'}, and")
        out("  `ATTRIBUTION_NOTICES.txt` carries the lines the package wrote")
        out(f"  declaring {'it' if len(declared_only) == 1 else 'them'}, such as an "
            f"`SPDX-License-Identifier:` line, in place")
        out("  of the text.")
    if nothing:
        out(f"  No file in the package carries the full text of "
            f"{ids_text(nothing)}, nor a line declaring {it_them(nothing)}, so")
        out(f"  `LICENSES/` has no file for {it_them(nothing)}, and "
            f"`ATTRIBUTION_NOTICES.txt` carries no text")
        out(f"  for {it_them(nothing)}.")
    if part_nothing:
        out(f"  No file in the package carries the full text of "
            f"{ids_text(part_nothing)}, so `LICENSES/` has no file for "
            f"{it_them(part_nothing)};")
        out("  `ATTRIBUTION_NOTICES.txt` carries the text of the license or")
        out("  exception named with it.")
    out("- `sbom-spdx.json` -- the software bill of materials in SPDX 2.3")
    out("  (JSON): what is provided, file by file, with checksums, detected license")
    out("  evidence and the concluded licenses.")
    out("- `sbom-cyclonedx.json` -- the same bill of materials in CycloneDX")
    out("  1.6 (JSON).")
    out("- `REPORT.md` -- how the licensing of this distribution was concluded")
    out("  and where each obligation is fulfilled.")
    out("")
    if not_yet:
        one = len(not_yet) == 1
        out(NOT_YET_HEADING)
        out("")
        if one:
            out("The tool that produced this bundle made the file below with a")
            out("fault, and its own check refused it. It must not be handed over")
            out("until a fixed version of the tool makes it again.")
        else:
            out("The tool that produced this bundle made the files below with a")
            out("fault, and its own checks refused them. They must not be handed")
            out("over until a fixed version of the tool makes them again.")
        out("The attribution notices and the license texts are not affected.")
        out("")
        for name in not_yet:
            out(f"- `{name}`")
        out("")
    out("## Whether this bundle was cleared")
    out("")
    out("Whether these artifacts are signed off is decided by a review held")
    out("after this guide is written. The decision is recorded by whoever")
    out("produced this bundle, in a record that")
    out("is not part of this directory: it names the decision, who made it and")
    out("when, and -- if it was not a sign-off -- which checks were still open.")
    out("Whoever handed you this bundle can be asked for it.")
    if self_describing:
        names = join_and(sorted(f"`{u}`" for u in self_describing))
        verb = "carries" if len(self_describing) == 1 else "carry"
        out("")
        out("## Verifying the self-describing binary")
        out("")
        out(f"The provided {names} {verb} its own per-source-file license")
        out(f"records in an `.esstra` ELF section, written with ESSTRA {esstra_release()}.")
        out("With the ESSTRA utility installed, run:")
        out("")
        out("    esstra show <binary>")
        out("")
        out("and compare the per-file conclusions against `sbom-spdx.json`:")
        out("both are written from the same concluded view.")
        # How far the two sides really line up was checked deterministically before this
        # document was written, so the claim is made only that far.
        rows = unmatched_entries(sd_reports)
        if not rows:
            out("The checksums let you match every file exactly.")
        else:
            noun = "file" if len(rows) == 1 else "files"
            out(f"The checksums match file by file, except for "
                f"{counted(len(rows), noun)}:")
            out("")
            for path, reason in rows:
                out(f"    {path} -- {reason}")
        out("")
        for line in build_machine_lines(package_name):
            out(line)
    return "\n".join(lines) + "\n"


def write_text(path, text):
    path.write_bytes(text.encode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--assessment", required=True, help="assessment-result.json")
    ap.add_argument("--source", required=True, help="source-result.json (purl / fetch-URL provenance, and where "
                         "the run kept the archive and its unpacked tree)")
    ap.add_argument("--package-name", required=True, help="package name (scope package.name)")
    ap.add_argument("--package-version", required=True, help="package version (scope package.version)")
    ap.add_argument("--self-describing-unit", action="append", default=[],
                    help="unit whose binary carries embedded records "
                         "(orchestrator's value; repeatable)")
    ap.add_argument("--self-describing-report", action="append", default=[],
                    help="check_self_describing_binary.py report for an embedded "
                         "unit (repeatable; the unit is read from the report). One "
                         "is required per --self-describing-unit: without it these "
                         "documents cannot say how far the embedded records and the "
                         "SBOMs line up")
    ap.add_argument("--supplied-dir",
                    help="the directory holding the self-describing binaries as "
                         "<unit>/<basename> (the run's supplied/, or .staging/supplied "
                         "before finalize); required with --self-describing-unit")
    ap.add_argument("--not-yet-deliverable",
                    help="check_run_consistency.py --stage report's report: the files "
                         "outside the signed substance its checks refused are named in "
                         "the guide as not deliverable yet")
    ap.add_argument("--report-result", required=True,
                    help="transform_report.py build's report-result.json: the "
                         "identifiers whose text is the lines declaring them "
                         "(rank 4) are named in both documents")
    ap.add_argument("--out-dir", required=True, help="output dir (gets README-for-recipients.md, REPORT.md)")
    args = ap.parse_args()

    conclusion = json.loads(Path(args.conclusion).read_text(encoding="utf-8"))
    assessment = json.loads(Path(args.assessment).read_text(encoding="utf-8"))
    source_doc = json.loads(Path(args.source).read_text(encoding="utf-8"))

    out_dir = Path(args.out_dir)

    # A unit is mentioned as self-describing only when its embedded binary
    # actually exists: the docs must not claim a self-describing binary that
    # was not produced (the rule is stated in this comment). The embedding writes
    # <supplied-dir>/<unit>/<basename> (outside report/: the binary is the
    # provided bytes), so this transform must run after
    # embed_self_describing_binary.py; a declared unit with no embedded artifact
    # fails closed rather than being described.
    # The reconciliation report per embedded unit, keyed by the unit it names
    # (the same idiom as verification's --self-describing-report).
    sd_reports = {}
    for path in args.self_describing_report:
        try:
            doc = read_report(path, "check_self_describing_binary.py", "files")
        except MissingReport as error:
            fail(f"--self-describing-report {error}")
        unit = doc.get("unit")
        if not unit:
            fail(f"--self-describing-report {path} names no unit")
        sd_reports[unit] = doc

    unit_names = {u["unit"] for u in conclusion.get("units", [])}
    if args.self_describing_unit and not args.supplied_dir:
        fail("--self-describing-unit needs --supplied-dir: the embedded binaries are "
             "in the run's supplied/, not in the report directory")
    for unit in args.self_describing_unit:
        if unit not in unit_names:
            fail(f"--self-describing-unit {unit!r} is not a unit you provide")
        embedded_dir = Path(args.supplied_dir) / unit
        if not (embedded_dir.is_dir() and any(p.is_file() for p in embedded_dir.iterdir())):
            fail(f"--self-describing-unit {unit!r} has no embedded binary at "
                 f"{embedded_dir} (embedding must run before the auxiliary docs; "
                 "a mention must be backed by the artifact)")
        # Fail closed rather than describe an embedding nothing checked: both
        # documents say how far the records line up, and unchecked is not a state
        # they can honestly report.
        if unit not in sd_reports:
            fail(f"--self-describing-unit {unit!r} has no --self-describing-report: "
                 "run check_self_describing_binary.py on the embedded binary and "
                 "pass its report, so what these documents claim about the match is "
                 "what the script found")

    report_result = json.loads(Path(args.report_result).read_text(encoding="utf-8"))
    declared_only = declared_only_ids(report_result)
    nothing = nothing_ids(report_result)
    part_nothing = part_nothing_ids(report_result)
    platform = record_platform(report_result)
    report = build_report(conclusion, assessment, source_doc,
                          args.package_name, args.package_version,
                          args.self_describing_unit, sd_reports, declared_only,
                          nothing, part_nothing, platform=platform)
    not_yet = (not_yet_deliverable_files(args.not_yet_deliverable)
               if args.not_yet_deliverable else [])
    readme = build_readme(args.package_name, args.package_version,
                          args.self_describing_unit, sd_reports, not_yet,
                          declared_only, nothing, part_nothing,
                          change=declared_change(assessment),
                          platform=platform)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_text(out_dir / "REPORT.md", report)
    write_text(out_dir / "README-for-recipients.md", readme)


if __name__ == "__main__":
    main()
