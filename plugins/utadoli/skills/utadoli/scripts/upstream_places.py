#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Where upstream text sits in a run, and which fields of a record carry it.

Text that came from upstream is kept away from the orchestrator and the stage
subagents, which hold tools: they do not read it except through a script that
quotes it from a recorded place, or through the reader. The set's PreToolUse hook (`hooks/upstream_guard.py`)
holds that line, and `show_record.py` is how a record that mixes upstream text
with the run's own values is read. Both need the same three answers, so they are
here, once:

  **Places.** Where in a run a file holds upstream text as a whole -- the
  material tree, the retained archive, the captured build files, the
  deliverables, the preserved instrumented binaries, stage 4 trace's work area
  (a copy of the material, built in), the screens the person was
  shown (an excerpt is upstream text), and a stage's scratch under
  `.staging/tmp/` (a scanner's raw output, a build log). **What decides is where
  the text came from, not what the directory is called**, so the list is the
  run layout's own
  (`references/run-and-manifest.md`, Run directory layout), not a guess at
  names.

  **Mixed records.** Five records hold upstream text in some fields and the
  run's own values in the rest: scan's and the dispatcher's, interpretation's,
  and report's two (its plan and its record). Blocking them whole would leave the orchestrator unable to read
  a stage's result, so they are read through `show_record.py`, which prints a
  field only when it is listed below as **shown**. Every other string is
  hidden -- a field this table has not classified included. That direction is
  the hook's own (decide what is allowed and stop the rest), and it is what
  makes a field added to a schema later fail closed: it reads as hidden until
  someone decides it carries none of upstream's text.

  **The run's own files.** Every other file in a run is read whole only when
  it is listed as the run's own (`OWN_AT_ROOT`, `OWN_STAGE_RESULTS`,
  `OWN_DIRS`); a file in a run listed nowhere is held like an upstream place.
  The list holds only what the set's scripts
  write from the run's values, what the person decided, and what the
  orchestrator keeps for itself: files whose writer writes none of upstream's
  text.

**A file path is not upstream text here** (every stage uses paths as
identifiers, so they cannot be withheld; the names a run meets are checked for
a planted instruction instead). That is why `path`, `resolved_from` and the like
are shown.

Every string path a schema declares for the five records is classified as shown
or hidden, and the table has to cover every such path in the schemas. Stdlib
only, no side effects.
"""
import os
from pathlib import Path

RUNS = (".work", "runs")
# What the set writes into a working tree when a run opens there: the image
# record `preflight.py` keeps (section 1a, the run's first write) and the runs
# root `manifest.py init` makes. Either one present means a run lives in this
# tree, and that is what turns the hooks on (see `workspace_of`).
IMAGE_RECORD = (".work", "toolchain-image")
# Where `containers/run.sh --build` marks a build whose names nobody has checked
# yet: one file per build, named by run.sh's process number and holding the
# work area's path, from before the build starts until its names are checked
# (the same value is in run.sh). Outside every run, so the build cannot reach
# it, and outside the places a model may write, so no role can take it away.
# The entry hook stops listing the work area while one is there.
UNCHECKED_NAMES = (".work", "unchecked-names")

# Directly under a run (or under its `.staging/`, before finalize lands them).
# The run layout says what each one is.
UPSTREAM_DIRS = frozenset({
    "materials",              # the upstream author's source, and what the build made or fetched
    "downloads",              # the retained transport archive
    "captured",               # build files recovered after the build
    "report",                 # the deliverables: notices, licence texts, SBOMs
    "supplied",               # the self-describing binaries report provides
    "embedding-input",        # what report embedded in them, from the conclusion
    "instrumented-binaries",  # the binaries in a distribution unit, built from upstream
    "screens",                # what the person was shown, excerpts included
    "reader-readings",        # the upstream reader's reading of passages it read
    "build",                  # stage 4 trace's work area: a copy of the material
                              # and what the build made in it, between prepare
                              # and observe (`run_traced_build.py --work-area`)
})
# Under `.staging/` only: a stage's throwaway files (a scanner's raw output
# before normalization, the build's log).
STAGING_SCRATCH = "tmp"
# The directories in a run that hold none of upstream's text below them, so a
# search may start there. Every other directory in a run -- the run itself,
# `stages/`, `.staging/`, `.side/`, `.history/` -- holds a mixed record or a
# copy of one, and a search from it would read that record whole.
# `excerpt-checks/` is the reader's exit hook's verdicts: a quotation is kept
# there as a hash and a length, never as text (`hooks/excerpt_check.py`).
SEARCHABLE_DIRS = frozenset({"checks", "overrides", "reference", "gate-ordering",
                             "excerpt-checks"})

# **Every other file in a run is read only when it is listed here as the run's
# own**: what the set's scripts write from the
# run's values, what the person decided, and what the orchestrator wrote for
# itself. A file in a run that is neither an upstream place, nor a mixed record,
# nor listed below is held as if it carried upstream text -- the hook's own
# direction (decide what is allowed and stop the rest). Holding only the places
# and the mixed records would let everything else be read, including a record
# that carries upstream text in a field no table looks at (a right holder's
# name in a sentence such as stage 10's `checks[].detail`). A file not listed
# here is held, whatever writes it.
#
# By name directly under the run (and under `.staging/`, before finalize
# lands them):
OWN_AT_ROOT = frozenset({
    "README.md",                 # write_run_readme.py, from the manifest
    "manifest.json",             # the index and ledger (manifest.py, finalize.py)
    "distribution-scope.yaml",   # stage 1 scope, which the person edits
    "conclusion-result.json",    # the person's conclusion
    "assessment-result.json",    # obligations from the reference data
    "verification-result.json",  # stage 10: holders by place, not by name
    "verdict-record.json",       # what the final gate decided
    "attestation-record.json",   # the signature
    ".schema-validations.jsonl", # validate.py's log, under .staging/
})
# By name under `stages/` (the mixed records there are judged by name first).
OWN_STAGE_RESULTS = frozenset({
    "source-fetch.json", "source-result.json", "trace-result.json",
    "trace-diff.json", "trace-records.json", "aggregation-result.json",
    "conclusion-machine.json",
})
# Whole directories: the orchestrator's check reports, the person's decisions,
# the run's reference data, the gate's order, the reader's verdicts (hashes
# and lengths, never text), the stage 1 writes the exit hook kept (lines of the
# declaration, which is the run's own), the versions set aside when a newer one landed
# (`.history/`, copies of the files above), and `.side/`, what the orchestrator
# keeps for itself, which holds what it already had. A mixed record
# in any of them is still judged by its name first.
OWN_DIRS = frozenset({"checks", "overrides", "reference", "gate-ordering",
                      "excerpt-checks", "scope-writes", ".history", ".side"})

# A field is named by its path through the record, with `[]` for "every item
# of a list" -- `$.scanned_files[].copyrights[].holder`.
_SCAN_FILE = "$.scanned_files[]"
_SCAN_RAW = _SCAN_FILE + ".raw_output"
_INT_FILE = "$.file_findings[]"
_REPORT_GROUP = "$.attribution_groups[]"

# An attribution group has one shape in two records: report-result.json (what
# the build made) and report-plan.json (what the rules would make, put to the
# person before the build), so it is classified once.
_REPORT_GROUP_HIDDEN = frozenset({
    _REPORT_GROUP + ".copyright_notices[].holder",
    _REPORT_GROUP + ".copyright_notices[].statement",
    _REPORT_GROUP + ".names_not_treated_as_rights_holders[].name",
    # A detection the scanner cut from inside a sentence, as the file writes it.
    _REPORT_GROUP + ".detections_not_read_as_names[].text",
    # A notice read in more than one spelling: the spelling each place carries.
    _REPORT_GROUP + ".copyright_notices[].sources[].statement",
    # The characters a licence text's lines started with, as upstream
    # wrote them.
    _REPORT_GROUP + ".license_text.comment_prefix",
    # The lines declaring a licence that stand in for a text no file carries
    # (rank 4), as upstream wrote them.
    _REPORT_GROUP + ".license_text.declaration_lines[].statement",
    _REPORT_GROUP + ".license_text.declaration_lines[].sources[].statement",
    # A notice the person took out: the notice, as upstream wrote it.
    _REPORT_GROUP + ".copyright_notices_left_out[].holder",
    _REPORT_GROUP + ".copyright_notices_left_out[].statement",
    _REPORT_GROUP + ".copyright_notices_left_out[].sources[].statement",
})
_REPORT_GROUP_SHOWN = frozenset({
    _REPORT_GROUP + ".license_id",
    _REPORT_GROUP + ".units[]",
    _REPORT_GROUP + ".copyright_notices[].sources[].content_hash",
    _REPORT_GROUP + ".copyright_notices[].sources[].location",
    # How a place's lines not in UTF-8 were read (provenance.read_as): an
    # encoding name from the script's own fixed list, never upstream's text.
    _REPORT_GROUP + ".copyright_notices[].sources[].read_as",
    _REPORT_GROUP + ".copyright_notices[].sources[].path",
    _REPORT_GROUP + ".names_not_treated_as_rights_holders[].content_hash",
    _REPORT_GROUP + ".names_not_treated_as_rights_holders[].location",
    _REPORT_GROUP + ".names_not_treated_as_rights_holders[].path",
    _REPORT_GROUP + ".names_not_treated_as_rights_holders[].why_not_a_rights_holder",
    _REPORT_GROUP + ".detections_not_read_as_names[].content_hash",
    _REPORT_GROUP + ".detections_not_read_as_names[].location",
    _REPORT_GROUP + ".detections_not_read_as_names[].path",
    _REPORT_GROUP + ".detections_not_read_as_names[].why_not_a_name",
    _REPORT_GROUP + ".license_text.comment_prefix_stripped",
    _REPORT_GROUP + ".license_text.content_hash",
    _REPORT_GROUP + ".license_text.extent",
    _REPORT_GROUP + ".license_text.location",
    _REPORT_GROUP + ".license_text.other_candidates[]",
    _REPORT_GROUP + ".license_text.path",
    _REPORT_GROUP + ".license_text.tier_name",
    _REPORT_GROUP + ".license_text.tiers_passed_over[].tier_name",
    _REPORT_GROUP + ".license_text.tiers_passed_over[].why",
    _REPORT_GROUP + ".license_text.why",
    _REPORT_GROUP + ".license_text.chosen_by",
    # How a file not in UTF-8 was read: its path and an encoding name from the
    # script's own fixed list, never upstream's text.
    _REPORT_GROUP + ".license_text.read_as[].path",
    _REPORT_GROUP + ".license_text.read_as[].encoding",
    _REPORT_GROUP + ".license_text.read_as[].chosen_by",
    # The names of the changes the script made, from its own fixed list.
    _REPORT_GROUP + ".license_text.transforms[]",
    _REPORT_GROUP + ".license_text.declaration_lines[].transforms[]",
    _REPORT_GROUP + ".license_text.declaration_lines[].sources[].path",
    _REPORT_GROUP + ".license_text.declaration_lines[].sources[].content_hash",
    _REPORT_GROUP + ".license_text.declaration_lines[].sources[].location",
    _REPORT_GROUP + ".license_text.declaration_lines[].sources[].read_as",
    _REPORT_GROUP + ".copyright_notices[].transforms[]",
    # Where a notice the person took out was read, the script's sentence on
    # why it is out, and who approved it with their confirmed reason.
    _REPORT_GROUP + ".copyright_notices_left_out[].sources[].path",
    _REPORT_GROUP + ".copyright_notices_left_out[].sources[].content_hash",
    _REPORT_GROUP + ".copyright_notices_left_out[].sources[].location",
    _REPORT_GROUP + ".copyright_notices_left_out[].sources[].read_as",
    _REPORT_GROUP + ".copyright_notices_left_out[].why_left_out",
    _REPORT_GROUP + ".copyright_notices_left_out[].decided_by_person.by",
    _REPORT_GROUP + ".copyright_notices_left_out[].decided_by_person.at",
} | {
    _REPORT_GROUP + ".copyright_notices_left_out[].decided_by_person." + field
    for field in ("reason", "wording_ref.path", "wording_ref.content_hash",
                  "wording_ref.name", "wording_ref.kept_as_drafted[]",
                  "wording_ref.given_by_person[]")
})
# Where the person's choice put something in a group: their own confirmed
# reason and where it is kept, never upstream's text.
_PERSON_MARK_SHOWN = frozenset(
    _REPORT_GROUP + place + ".decided_by_person." + field
    for place in (".license_text", ".copyright_notices[]")
    for field in ("reason", "wording_ref.path", "wording_ref.content_hash",
                  "wording_ref.name", "wording_ref.kept_as_drafted[]",
                  "wording_ref.given_by_person[]")
) | frozenset(
    # The person's choice of a notice's spelling: their reason, not the spelling.
    _REPORT_GROUP + place + ".spelling_decided_by_person." + field
    for place in (".copyright_notices[]",)
    for field in ("reason", "wording_ref.path", "wording_ref.content_hash",
                  "wording_ref.name", "wording_ref.kept_as_drafted[]",
                  "wording_ref.given_by_person[]")
)

# An `A WITH B` whose two texts are taken apart carries the exception's text in
# the shape of the licence's (exception_text), and each text names its part
# (part_id, an SPDX identifier of the run's own conclusion): classified as the
# licence's text is, field for field.
def _with_exception_text(fields):
    return frozenset(fields) | frozenset(
        field.replace(".license_text.", ".exception_text.")
        for field in fields if ".license_text." in field)


_REPORT_GROUP_HIDDEN = _with_exception_text(_REPORT_GROUP_HIDDEN)
_REPORT_GROUP_SHOWN = _with_exception_text(_REPORT_GROUP_SHOWN | {
    _REPORT_GROUP + ".license_text.part_id"})
_PERSON_MARK_SHOWN = _with_exception_text(_PERSON_MARK_SHOWN)

MIXED_RECORDS = {
    "scan-result.json": {
        "hidden": {
            _SCAN_FILE + ".copyrights[].holder",
            _SCAN_FILE + ".copyrights[].statement",
            # The scanner's own output, whole. Only the keys listed under
            # "shown" come out of it; the text it copied (matched text,
            # copyright lines, holders, authors, URLs, e-mail addresses) and
            # the libmagic description, which can quote a file, do not.
            _SCAN_RAW + ".**",
        },
        "shown": {
            "$.schema_version",
            # A file the scanner leaves out by name: its path, its hash and
            # the version-control name it was left out for.
            "$.skipped_files[].path",
            "$.skipped_files[].content_hash",
            "$.skipped_files[].skipped_for",
            _SCAN_FILE + ".content_hash",
            _SCAN_FILE + ".path",
            _SCAN_FILE + ".scan_status",
            _SCAN_FILE + ".copyrights[].scanner",
            _SCAN_FILE + ".licenses[].license",
            _SCAN_FILE + ".licenses[].scanner",
            _SCAN_FILE + ".licenses[].scancode.category",
            _SCAN_FILE + ".licenses[].scancode.from_file",
            _SCAN_FILE + ".licenses[].scancode.license_expression_spdx",
            _SCAN_FILE + ".licenses[].scancode.licensedb_url",
            # File names out of the scanner's rule data (the rule's own
            # referenced_filenames), not words of the scanned file.
            _SCAN_FILE + ".licenses[].scancode.referenced_filenames[]",
            _SCAN_FILE + ".licenses[].scancode.matcher",
            _SCAN_FILE + ".licenses[].scancode.rule",
            # Out of the raw output: names, hashes, types and the scanner's
            # own vocabulary.
            _SCAN_RAW + ".path",
            _SCAN_RAW + ".name",
            _SCAN_RAW + ".base_name",
            _SCAN_RAW + ".extension",
            _SCAN_RAW + ".type",
            _SCAN_RAW + ".date",
            _SCAN_RAW + ".sha256",
            _SCAN_RAW + ".sha1",
            _SCAN_RAW + ".sha1_git",
            _SCAN_RAW + ".md5",
            _SCAN_RAW + ".mime_type",
            _SCAN_RAW + ".programming_language",
            _SCAN_RAW + ".detected_license_expression",
            _SCAN_RAW + ".detected_license_expression_spdx",
            _SCAN_RAW + ".license_detections[].identifier",
            _SCAN_RAW + ".license_detections[].license_expression",
            _SCAN_RAW + ".license_detections[].license_expression_spdx",
            _SCAN_RAW + ".license_detections[].detection_log[]",
            _SCAN_RAW + ".license_detections[].matches[].from_file",
            _SCAN_RAW + ".license_detections[].matches[].license_expression",
            _SCAN_RAW + ".license_detections[].matches[].license_expression_spdx",
            _SCAN_RAW + ".license_detections[].matches[].matcher",
            _SCAN_RAW + ".license_detections[].matches[].rule_identifier",
            _SCAN_RAW + ".license_detections[].matches[].rule_url",
            _SCAN_RAW + ".license_clues[].from_file",
            _SCAN_RAW + ".license_clues[].license_expression",
            _SCAN_RAW + ".license_clues[].license_expression_spdx",
            _SCAN_RAW + ".license_clues[].matcher",
            _SCAN_RAW + ".license_clues[].rule_identifier",
            _SCAN_RAW + ".license_clues[].rule_url",
        },
    },
    "dispatcher-result.json": {
        "hidden": {
            "$.statements[].raw",
        },
        "shown": {
            "$.schema_version",
            "$.manifest",
            "$.ecosystem",
            "$.extraction.status",
            "$.statements[].content_sha256",
            "$.statements[].location.path",
            "$.statements[].provenance",
            "$.statements[].scope.kind",
            "$.statements[].scope.target",
        },
    },
    "interpretation-result.json": {
        "hidden": {
            "$.declarations[].raw",
            _INT_FILE + ".copyrights[].holder",
            _INT_FILE + ".copyrights[].statement",
        },
        "shown": {
            "$.schema_version",
            "$.carried_exceptions[].ref.content_hash",
            "$.carried_exceptions[].ref.id",
            "$.carried_exceptions[].ref.path",
            "$.declarations[].content_sha256",
            # An SPDX expression the declaration normalized to: the run's
            # value, checked against the SPDX list (check_spdx_ids.py).
            "$.declarations[].expression",
            "$.declarations[].location.path",
            "$.declarations[].provenance",
            "$.declarations[].scope.kind",
            "$.declarations[].scope.target",
            "$.declarations[].source_kind",
            "$.declarations[].status",
            _INT_FILE + ".content_hash",
            _INT_FILE + ".path",
            _INT_FILE + ".roles[]",
            _INT_FILE + ".copyrights[].scanner",
            _INT_FILE + ".licenses[].expression",
            _INT_FILE + ".licenses[].kind",
            _INT_FILE + ".licenses[].marker_category",
            _INT_FILE + ".licenses[].match_type",
            # The scanner's licence key, not a line of the file.
            _INT_FILE + ".licenses[].raw",
            _INT_FILE + ".licenses[].resolved_from",
            _INT_FILE + ".licenses[].scanner",
            _INT_FILE + ".licenses[].scancode.category",
            _INT_FILE + ".licenses[].scancode.from_file",
            _INT_FILE + ".licenses[].scancode.license_expression_spdx",
            _INT_FILE + ".licenses[].scancode.licensedb_url",
            # File names out of the scanner's rule data (the rule's own
            # referenced_filenames), not words of the scanned file.
            _INT_FILE + ".licenses[].scancode.referenced_filenames[]",
            _INT_FILE + ".licenses[].scancode.matcher",
            _INT_FILE + ".licenses[].scancode.rule",
            "$.units[].unit",
            "$.units[].binaries[].binary",
            "$.units[].binaries[].trace_status",
            "$.units[].binaries[].traced_by",
            "$.units[].binaries[].involved_files[].build_path",
            "$.units[].binaries[].involved_files[].content_hash",
            "$.units[].binaries[].involved_files[].detection_status",
            "$.units[].binaries[].involved_files[].origin",
            "$.units[].binaries[].involved_files[].package",
            "$.units[].binaries[].involved_files[].path",
        },
    },
    "report-result.json": {
        "hidden": _REPORT_GROUP_HIDDEN,
        "shown": _REPORT_GROUP_SHOWN | _PERSON_MARK_SHOWN | {
            "$.schema_version",
            "$.package.name",
            "$.package.version",
            # The declaration's build.platform: the person's value.
            "$.package.platform",
            "$.author_detection.detector",
            "$.author_detection.note",
            "$.based_on.content_hash",
            "$.based_on.path",
            "$.plan.path",
            "$.plan.content_hash",
            # The person's approval and choices: what they decided, and their
            # own confirmed reasons. None of it is upstream's text.
            "$.decisions.path",
            "$.decisions.content_hash",
            "$.decisions.approved_by",
            "$.decisions.approved_at",
            # The heading is the declared name (and version), the person's value.
            "$.heading.option",
            "$.heading.value",
            "$.heading.chosen_by",
            "$.departures[].row",
            "$.departures[].default",
            "$.departures[].choice",
            "$.departures[].reason",
            "$.departures[].wording_ref.path",
            "$.departures[].wording_ref.content_hash",
            "$.departures[].wording_ref.name",
            "$.departures[].wording_ref.kept_as_drafted[]",
            "$.departures[].wording_ref.given_by_person[]",
            "$.written[].content_hash",
            "$.written[].path",
            # The package's own documents: where each is and who settled it.
            "$.legal_documents[].path",
            "$.legal_documents[].content_hash",
            "$.legal_documents[].chosen_by",
            "$.legal_documents[].read_as",
            "$.legal_documents[].read_as_chosen_by",
            "$.legal_documents[].transforms[]",
            "$.legal_documents[].decided_by_person.reason",
            "$.legal_documents[].decided_by_person.wording_ref.path",
            "$.legal_documents[].decided_by_person.wording_ref.content_hash",
            "$.legal_documents[].decided_by_person.wording_ref.name",
            "$.legal_documents[].decided_by_person.wording_ref.kept_as_drafted[]",
            "$.legal_documents[].decided_by_person.wording_ref.given_by_person[]",
        },
    },
    # The plan stage 9 report puts to the person before it builds: its rows
    # carry the notices and names (upstream text) beside the run's own ids,
    # rules and choices, and its groups are the record's own shape.
    "report-plan.json": {
        "hidden": _REPORT_GROUP_HIDDEN | {
            "$.rows[].statement",
            "$.rows[].holder",
            "$.rows[].name",
            "$.rows[].sources[].statement",
            "$.rows[].options[].statement",
        },
        "shown": _REPORT_GROUP_SHOWN | _PERSON_MARK_SHOWN | {
            "$.schema_version",
            "$.based_on.path",
            "$.based_on.content_hash",
            "$.package.name",
            "$.package.version",
            "$.rows[].id",
            "$.rows[].kind",
            "$.rows[].license_id",
            "$.rows[].part_id",
            "$.rows[].lands_in[]",
            "$.rows[].decided_by",
            # The script's own sentences.
            "$.rows[].rule",
            "$.rows[].why_left_out",
            "$.rows[].default",
            "$.rows[].path",
            "$.rows[].content_hash",
            "$.rows[].location",
            "$.rows[].sources[].path",
            "$.rows[].sources[].content_hash",
            "$.rows[].sources[].location",
            # How a place's lines not in UTF-8 were read: an encoding name
            # from the script's own fixed list.
            "$.rows[].sources[].read_as",
            "$.rows[].options[].id",
            "$.rows[].options[].why_not_selectable",
            "$.rows[].options[].value",
            "$.rows[].options[].path",
            "$.rows[].options[].tier_name",
            # Rank 4: where each declaring line is, and the tool's sentences
            # on what the ranks above it looked for.
            "$.rows[].options[].declarations[].path",
            # The stage 7 cell a person answered on: the run's own id.
            "$.rows[].options[].declarations[].person_answer",
            "$.rows[].ranks_passed_over[].tier_name",
            "$.rows[].ranks_passed_over[].why",
            "$.rows[].options[].transforms[]",
            "$.rows[].options[].needs_encoding[]",
            # An encoding option: the encodings giving that reading (names
            # from the script's fixed list, never upstream's text).
            "$.rows[].options[].read_in[]",
            # A package document's roles are the run's own words; its file
            # name is upstream text.
            "$.rows[].roles[]",
            # An added-line row: the files a line may be added from, by path.
            "$.rows[].files[]",
            # Where a package document goes: heading or a group's text row
            # id (license-text:<id>), the run's own ids.
            "$.rows[].placed_after",
            "$.rows[].transforms[]",
            # A spelling row names the notice row it belongs to.
            "$.rows[].notice",
        },
    },
}


def mixed_record_kind(path):
    """The mixed record a file is, by its name, or None.

    By the end of the name, so the staged copy, a copy set aside under
    `.history/` (`seq3-scan-result.json`) and one put in `.side/` all count.
    """
    name = Path(path).name
    for kind in MIXED_RECORDS:
        if name == kind or name.endswith("-" + kind):
            return kind
    return None


def is_own(parts):
    """Whether a file in a run, given by its parts below the run, is one of
    the run's own files (`OWN_AT_ROOT`, `OWN_STAGE_RESULTS`, `OWN_DIRS`)."""
    if parts[0] == ".staging" and len(parts) > 1:
        parts = parts[1:]
    if parts[0] in OWN_DIRS:
        return True
    if len(parts) == 1:
        return parts[0] in OWN_AT_ROOT
    return (len(parts) == 2 and parts[0] == "stages"
            and parts[1] in OWN_STAGE_RESULTS)


def is_shown(kind, field):
    return field in MIXED_RECORDS[kind]["shown"]


def holds_a_run(directory):
    """Whether the set has written a run's data into `directory`: the image
    record or the runs root under its `.work/`."""
    directory = Path(directory)
    return (directory.joinpath(*IMAGE_RECORD).is_file()
            or directory.joinpath(*RUNS).is_dir())


def workspace_of(start):
    """The working tree a run lives in that holds `start`, or None.

    **Decided by the run's own data, not by a marker.** The set writes `.work/toolchain-image` at its first step and
    `.work/runs/` when the run opens, however the set
    arrived -- installed, unpacked or a prepared workspace -- so the hooks
    hold wherever a run is, and nowhere a run is not (the same set
    however it arrives; outside a run's tree nothing is stopped).
    Removing either record stops the run as well: `containers/run.sh` runs
    nothing without the image record, and the runs root holds the upstream
    text itself.

    **The highest such directory, not the nearest.** A nearer one can be made
    by anyone who can `mkdir` (a run's own commands, an upstream tree that
    ships a `.work/`), and taking it would put the real runs outside the root
    the hooks judge against. One made above the real tree only widens what is
    held, which is the safe direction.
    """
    start = Path(start).absolute()
    found = None
    for directory in [start, *start.parents]:
        if holds_a_run(directory):
            found = directory
    return found


def session_workspace(data):
    """The working tree a hook judges a call against, or None.

    **The session's own directory, and nothing else, in Claude Code.** Claude
    Code gives a plugin's hooks `CLAUDE_PROJECT_DIR`, the directory the
    session was opened in, and it stays put while the session's `cd` moves the
    input's `cwd` (checked on Claude Code 2.1.318). That is the working tree
    -- where you stand. When it holds a run, it is the root
    whatever the shell's directory; when it holds none, nothing is a run's
    tree for this session, so a session opened below or beside a run is left
    alone. The entry hook keeps the two from parting: in a session whose
    directory holds no run, it lets the set's scripts start a run only from
    that directory (`upstream_guard.py`, "Where a run is opened").

    Without the variable (another runtime, the tests) the input's `cwd` is
    searched the way `workspace_of` searches.
    """
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if session:
        return Path(session).absolute() if holds_a_run(session) else None
    return workspace_of(data.get("cwd") or os.getcwd())


def _run_dir(path, runs_root):
    """The run a path under the runs root belongs to: the highest directory
    below the runs root that holds a manifest. None when there is none yet.

    Searched from the top down, not from the path up: upstream trees hold
    files called `manifest.json` (a browser extension's, a web app's), and the
    nearest one above a material file would make its own directory look like
    the run."""
    parts = path.relative_to(runs_root).parts
    directory = runs_root
    for part in parts:
        directory = directory / part
        if (directory / "manifest.json").is_file():
            return directory
    return None


def classify(path, workspace):
    """Why a path holds upstream text, or None if it does not.

    `path` is absolute. Symbolic links are resolved first, so a link put
    somewhere harmless that points into the material tree is judged by where
    it points. Returns ``"place:<dir>"`` for a file in one of the upstream
    places, ``"record:<name>"`` for a mixed record, ``"unlisted:<path>"`` for
    any other file in a run that is not listed as the run's own, ``"runs"`` for
    a directory with either of those below it (a search from there walks into
    them), else None.

    Judged against `workspace` and against every other tree above the path
    that holds runs, so a path is caught by where it is, whichever tree the
    caller took as its root: a runs root left higher up (one from an earlier
    run in a parent directory) cannot put the real runs out of reach.
    """
    resolved = Path(path).resolve()
    roots = [Path(workspace)]
    roots += [d for d in resolved.parents
              if d.joinpath(*RUNS).is_dir() and d != Path(workspace)]
    for root in roots:
        found = _classify_in(resolved, root)
        if found is not None:
            return found
    return None


def _classify_in(resolved, workspace):
    # Resolved too: a `.work` that is a link to another disk is the same runs.
    runs_root = Path(workspace).joinpath(*RUNS).resolve()
    if resolved == runs_root or runs_root in resolved.parents:
        pass
    elif runs_root.parent == resolved or resolved in runs_root.parents:
        return "runs"
    else:
        return None
    # The place is decided before the name: a file called scan-result.json
    # inside the material tree is upstream's, and must not pass as the record.
    run = _run_dir(resolved, runs_root)
    if run is None:
        # No manifest above it: a coordinate directory, or a run not opened
        # yet. Judged by its segments, so a material tree is never missed for
        # want of a manifest.
        parts = resolved.relative_to(runs_root).parts
        hit = next((p for p in parts if p in UPSTREAM_DIRS), None)
        if hit is not None:
            return f"place:{hit}"
    elif resolved != run:
        parts = resolved.relative_to(run).parts
        if parts[0] == ".staging" and len(parts) > 1:
            parts = parts[1:]
            if parts[0] == STAGING_SCRATCH:
                return f"place:.staging/{STAGING_SCRATCH}"
        if parts[0] in UPSTREAM_DIRS:
            return f"place:{parts[0]}"
        if resolved.is_dir():
            return None if parts[0] in SEARCHABLE_DIRS else "runs"
    if resolved.is_dir():
        return "runs"
    kind = mixed_record_kind(resolved)
    if kind is not None:
        return f"record:{kind}"
    if run is None or resolved == run:
        return None
    parts = resolved.relative_to(run).parts
    return None if is_own(parts) else f"unlisted:{'/'.join(parts)}"
