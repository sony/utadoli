#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""report (stage 9) deterministic transform: distribution SBOMs.

Writes the two distribution SBOMs -- sbom-spdx.json (SPDX 2.3 JSON) and
sbom-cyclonedx.json (CycloneDX 1.6 JSON) -- from the same one conclusion view
the other deliverables use. Package level =
the distribution units (units[]) with their concluded (selected-side) license;
file level = the resolution_view (per-file resolved conclusions), with the
scanner detections carried next to the conclusions (SPDX licenseInfoInFiles /
CycloneDX evidence.licenses) and a file without a conclusion listed honestly
(SPDX licenseConcluded NOASSERTION; CycloneDX has no such literal, so its
licenses list is omitted). The source-package whole-tree union stays in the
internal record (conclusion-result.json); no internal SBOM is emitted. report
does not decide values.

  transform_report_sbom.py --conclusion conclusion-result.json \
      --assessment assessment-result.json \
      --source source-result.json --run-dir RUN_DIR \
      --package-name zlib --package-version 1.3 --out-dir OUT_DIR \
      [--report-result .staging/report-result.json \
       --licenses-dir .staging/report/LICENSES]

The last two are needed when a LicenseRef-* id is in what is provided (they
are the build's record and the LICENSES/ directory it wrote); without them
such a run fails closed, saying which flags are missing.

Whether the upstream source was changed comes from the declaration as stage 8
carried it (assessment-result.json, units[].selection.from.modified). Only when
every unit is declared unchanged do the SBOMs name what is provided by the
upstream release: its version (SPDX versionInfo, CycloneDX version) and its
purl (SPDX sourceInfo, the CycloneDX root purl). Otherwise -- changed, or not
known -- both are left unset: they name the source as published, and a changed
build of it is other bytes. The document names drop the version too, and the
identifiers are seeded apart from the unchanged release's. Writing the changed
build's own version and the release it came from is not done by this version.

Identity and provenance come from the inputs only. The distribution unit's
download_location is NOASSERTION (where a recipient obtains this binary is not
this pipeline's fact to assert); the *source* provenance -- the purl(s) and
fetch URL(s) the source stage recorded in source-result.json -- lands in the
SPDX package source_info and the CycloneDX root component purl. Nothing absent
from the inputs is guessed (supplier and originator stay unset). File paths
are the name the recipient reads, relative to the top of the source tree as
SPDX 2.3 section 8.1 asks (`./adler32.c`; `./zconf.h` for a file the build
generated) -- never the run's own storage location
(materials/, build/), which means nothing outside the run (the same name as
the embedding input and the self-describing binary's own record). Identity for matching is the checksum pair -- SHA-256 from the
conclusion's content_hash, SHA-1 computed from the preserved copy,
hash-checked -- not the path.

Determinism: every emitted field derives from the inputs. Creation time = the
latest annotation_date in the conclusion (the human sign-off instant). The
SPDX document namespace follows the de-facto shared-namespace convention
https://spdx.org/spdxdocs/<name>-<uuid> (what ScanCode and the SPDX spec
examples use) with a *name-based* UUIDv5 in place of the conventional random
UUID, so that the namespace is reproducible. The
CycloneDX serial number is urn:uuid:<UUIDv5> likewise (the specification's
advice that each generated BOM get a fresh serial number yields to
reproducibility here).
Every bom-ref is explicit -- the library would
otherwise mint random ones and break byte-determinism. Creators/tools carry a
fixed tool name with no version. Same inputs, same bytes.

A LicenseRef-* id (not on the SPDX License List) carries the text the package
gives for it, the same bottom line as the attribution file and LICENSES/ (this
version takes a license's text only from the package). SPDX puts it in hasExtractedLicensingInfos'
extractedText, which SPDX 2.3 section 10.2 makes mandatory for such an id;
CycloneDX puts the id in the license's name (its id is SPDX-list only) and the
text in the optional license.text. By the rank the build recorded for the id's
group (report-result.json, attribution_groups[].license_text.tier):
  1-3  the full text, the bytes of LICENSES/<id>.txt
  4    the lines declaring the license, one per line, as the attribution
       file carries them in the text's place (declaration_lines)
  5    nothing in the package: SPDX gets the sentence REPORT.md writes for
       the same case (the field cannot be empty); CycloneDX gets no text
An id only a scanner detection carries (no group, since no file concludes it)
gets the lines the scanner matched, taken from the first such detection's
preserved copy (hash-checked; UTF-8, else Latin-1, which reads every byte).
A CycloneDX expression (AND / OR / WITH) has no text field, so an id inside
one is carried with its text in SPDX only. A unit with no
concluded license fails closed (a distribution SBOM cannot be written without
a conclusion for what is provided). Both documents are validated fail-closed before
writing (spdx-tools validate_full_spdx_document; cyclonedx JsonStrictValidator
against the official 1.6 schema).

Interpreter: needs spdx-tools and cyclonedx-python-lib (the container
helper-venv python); not stdlib.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import uuid
from pathlib import Path

from license_expression import get_spdx_licensing
from packageurl import PackageURL
from spdx_tools.spdx.model import (
    Actor, ActorType, Checksum, ChecksumAlgorithm, CreationInfo, Document,
    ExtractedLicensingInfo, File, Package, PackageVerificationCode,
    Relationship, RelationshipType, SpdxNoAssertion,
)
from spdx_tools.spdx.validation.document_validator import validate_full_spdx_document
from spdx_tools.spdx.writer.json.json_writer import write_document_to_stream

from cyclonedx.model import AttachedText, HashAlgorithm, HashType
from cyclonedx.model.bom import Bom, BomMetaData
from cyclonedx.model.component import Component, ComponentEvidence, ComponentType
from cyclonedx.model.license import DisjunctiveLicense, LicenseExpression
from cyclonedx.model.tool import Tool
from cyclonedx.output import OutputFormat, make_outputter
from cyclonedx.schema import SchemaVersion
from cyclonedx.validation.json import JsonStrictValidator

# Shared with the embedding input (same skill, same directory, same inputs):
# the sign-off instant, the content_hash index over files[], and the preserved
# -copy SHA-1. One reading of the conclusion, not two implementations.
from transform_report_embedding import (
    NO_VALUE, files_index, parse_annotation_instant, recipient_file_name,
    sha1_of_preserved, source_tree_name,
)
# The same reading of the declaration as README-for-recipients.md and
# REPORT.md, so the four documents agree on whether the source was changed.
from transform_report_auxiliary import declared_change

TOOL_NAME = "utadoli"
# Fixed namespace for the name-based (UUIDv5) document identifiers: a constant
# seed, then the document name under it.
TOOL_NAMESPACE_UUID = uuid.uuid5(uuid.NAMESPACE_DNS, TOOL_NAME)


def fail(message):
    sys.exit(f"transform_report_sbom: {message} -- fail closed")


def spdx_safe_ref(name):
    """An SPDXRef idstring allows letters, numbers, '.' and '-' only."""
    return "".join(ch if ch.isalnum() or ch in ".-" else "-" for ch in name)


def source_provenance(source_doc):
    """The purls and fetch URLs the source stage recorded, in input order."""
    purls, urls = [], []
    for download in source_doc.get("downloads", []):
        purl = download.get("purl")
        if purl and purl not in purls:
            purls.append(purl)
        url = (download.get("fetched_from") or {}).get("url")
        if url and url not in urls:
            urls.append(url)
    return purls, urls


# SPDX 2.3 idstring after the prefix: letters, numbers, '.' and '-'.
LICENSEREF = re.compile(r"LicenseRef-[A-Za-z0-9.\-]+")

# The sentence REPORT.md writes when the package carries neither a full text
# nor a line declaring the licence (transform_report_auxiliary.py, rank 5):
# SPDX's extractedText cannot be empty, and this says the same thing there.
NOT_PREPARED_SENTENCE = (
    "The text of {id} is not prepared by this run; whoever provides it "
    "prepares it. This tool takes a license's text only from the package.")


def licenseref_ids(units, view, index):
    """Every LicenseRef-* id in what is provided (unit conclusions, file
    conclusions, detections), sorted."""
    found = set()
    for unit_entry in units:
        found.update(LICENSEREF.findall(unit_entry.get("concluded") or ""))
    for entry in view:
        found.update(LICENSEREF.findall(entry.get("concluded") or ""))
        slot = index.get(entry.get("content_hash"))
        for expression in (slot["expressions"] if slot else []):
            found.update(LICENSEREF.findall(expression))
    return sorted(found)


def group_text(license_id, record, licenses_dir):
    """The text the build put for an id that has an attribution group, by its
    rank: ``(text, rank)``, text None at rank 5. None when no group has it."""
    for group in record.get("attribution_groups", []):
        provenance = group.get("license_text") or {}
        name = provenance.get("part_id") or group.get("license_id")
        if name != license_id:
            continue
        tier = provenance.get("tier")
        if tier in (1, 2, 3):
            target = licenses_dir / f"{license_id}.txt"
            if not target.is_file():
                fail(f"{license_id} is rank {tier} in --report-result but "
                     f"{target} is not there")
            return target.read_bytes().decode("utf-8"), tier
        if tier == 4:
            lines = [line["statement"]
                     for line in provenance.get("declaration_lines", [])]
            if not lines:
                fail(f"{license_id} is rank 4 in --report-result with no "
                     f"declaration_lines")
            return "\n".join(lines) + "\n", tier
        if tier == 5:
            return None, tier
        fail(f"{license_id} has rank {tier!r} in --report-result")
    return None


def detected_text(license_id, conclusion, run_dir):
    """For an id only a detection carries: the lines the scanner matched, from
    the first such detection in files[] order, read from the preserved copy
    and hash-checked."""
    for entry in conclusion.get("files", []):
        for ev in entry.get("evidence", []):
            if (ev.get("kind") != "detection"
                    or license_id not in LICENSEREF.findall(ev.get("expression") or "")):
                continue
            target = run_dir / ev["path"]
            if not target.is_file():
                continue
            data = target.read_bytes()
            expected = (ev.get("content_hash") or "").split(":", 1)[-1]
            if hashlib.sha256(data).hexdigest() != expected:
                fail(f"preserved copy {ev['path']} hashes differently from the "
                     f"detection of {license_id}")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("latin-1")
            start, _, end = (ev.get("location") or "").partition("-")
            if not (start.isdigit() and end.isdigit()):
                fail(f"the detection of {license_id} in {ev['path']} has no "
                     f"line range ({ev.get('location')!r})")
            lines = text.splitlines()[int(start) - 1:int(end)]
            if not lines:
                fail(f"the detection of {license_id} in {ev['path']} names "
                     f"lines {ev['location']} the file does not have")
            return "\n".join(lines) + "\n"
    fail(f"no preserved copy readable under --run-dir for the detection of "
         f"{license_id}")


def licenseref_texts(ids, conclusion, run_dir, record, licenses_dir):
    """``{id: {"spdx": text, "cyclonedx": text or None}}`` for each
    LicenseRef-* id: the package's text by the build's rank, or the matched
    lines of a detection."""
    if ids and (record is None or licenses_dir is None):
        fail(f"{', '.join(ids)} not on the SPDX License List: pass "
             f"--report-result and --licenses-dir so the SBOMs carry the "
             f"text the package gives for it")
    texts = {}
    for license_id in ids:
        found = group_text(license_id, record, licenses_dir)
        if found is None:
            if any(license_id in LICENSEREF.findall(u.get("concluded") or "")
                   for u in conclusion.get("units", [])) or any(
                    license_id in LICENSEREF.findall(e.get("concluded") or "")
                    for e in conclusion.get("resolution_view", [])):
                fail(f"{license_id} is concluded but --report-result has no "
                     f"attribution group for it")
            text = detected_text(license_id, conclusion, run_dir)
            texts[license_id] = {"spdx": text, "cyclonedx": text}
            continue
        text, _tier = found
        if text is None:
            texts[license_id] = {
                "spdx": NOT_PREPARED_SENTENCE.format(id=license_id),
                "cyclonedx": None}
        else:
            texts[license_id] = {"spdx": text, "cyclonedx": text}
    return texts


def unit_file_rows(units, view, run_dir, index, tree):
    """Per unit, the per-file rows both SBOMs share: path, checksums,
    concluded (or None), detections. Fails closed on any identity gap."""
    by_unit = {}
    for entry in view:
        by_unit.setdefault(entry["unit"], []).append(entry)
    unit_names = [u["unit"] for u in units]
    for name in by_unit:
        if name not in unit_names:
            fail(f"resolution_view carries unit {name!r} absent from units[]")
    rows = {}
    for name in unit_names:
        entries = by_unit.get(name)
        if not entries:
            fail(f"unit {name!r} has no resolution_view files to list")
        rows[name] = []
        for entry in entries:
            content_hash = entry.get("content_hash", "")
            if not content_hash.startswith("sha256:"):
                fail(f"{entry.get('path')!r} carries a non-sha256 "
                     f"content_hash {content_hash!r}")
            path = entry["path"]
            # Relative to the top of the source tree (SPDX 2.3 section 8.1):
            # the run's own places mean nothing outside the run.
            shipped_name = recipient_file_name(entry, tree)
            slot = index.get(content_hash)
            if slot is None:
                fail(f"resolution_view file {path!r} has no files[] entry "
                     f"with the same content_hash")
            concluded = entry.get("concluded")
            rows[name].append({
                "path": shipped_name,
                "sha256": content_hash.split(":", 1)[1],
                "sha1": sha1_of_preserved(run_dir, path, content_hash, slot),
                "concluded": None if (not concluded or concluded in NO_VALUE)
                             else concluded,
                "detections": list(slot["expressions"]),
            })
    return rows


def document_identity(package_name, package_version, change):
    """``(name stem, identifier seed, version written)`` for both SBOMs. The
    upstream version is written only for an unchanged source; otherwise the
    name carries no version and the seed is kept apart from the unchanged
    release's, so the two never share an identifier."""
    if change == "unchanged":
        return (f"{package_name}-{package_version}",
                f"{package_name}:{package_version}", package_version)
    return (package_name, f"{package_name}:{change}-from:{package_version}",
            None)


def build_spdx(units, rows, package_name, package_version, created, purls,
               texts, change):
    """The SPDX 2.3 document: DOCUMENT DESCRIBES Package (per unit), Package
    CONTAINS File (per resolution_view row), and one extracted licensing info
    per LicenseRef-* id."""
    licensing = get_spdx_licensing()
    stem, seed, version = document_identity(package_name, package_version,
                                            change)
    source_info = (("built from " + "; ".join(purls))
                   if purls and change == "unchanged" else None)
    files, packages, relationships = [], [], []
    file_no = 0
    for unit_entry in units:
        unit = unit_entry["unit"]
        package_id = f"SPDXRef-Package-{spdx_safe_ref(unit)}"
        relationships.append(Relationship(
            "SPDXRef-DOCUMENT", RelationshipType.DESCRIBES, package_id))
        sha1s = []
        for row in rows[unit]:
            spdx_id = f"SPDXRef-File{file_no}"
            file_no += 1
            files.append(File(
                name=row["path"],
                spdx_id=spdx_id,
                checksums=[
                    Checksum(ChecksumAlgorithm.SHA256, row["sha256"]),
                    Checksum(ChecksumAlgorithm.SHA1, row["sha1"]),
                ],
                license_concluded=(licensing.parse(row["concluded"])
                                   if row["concluded"] else SpdxNoAssertion()),
                license_info_in_file=[
                    licensing.parse(expression)
                    for expression in row["detections"]
                ],
                copyright_text=SpdxNoAssertion(),
            ))
            sha1s.append(row["sha1"])
            relationships.append(Relationship(
                package_id, RelationshipType.CONTAINS, spdx_id))
        # SPDX 2.3 package verification code: SHA-1 over the concatenation of
        # the files' SHA-1 hex digests, sorted (the spec's algorithm; required
        # with files_analyzed=True).
        verification_code = PackageVerificationCode(
            value=hashlib.sha1("".join(sorted(sha1s)).encode("ascii"),
                         usedforsecurity=False).hexdigest())
        packages.append(Package(
            spdx_id=package_id,
            name=unit,
            download_location=SpdxNoAssertion(),
            version=version,
            files_analyzed=True,
            verification_code=verification_code,
            license_concluded=licensing.parse(unit_entry["concluded"]),
            license_declared=SpdxNoAssertion(),
            copyright_text=SpdxNoAssertion(),
            source_info=source_info,
        ))
    document_uuid = uuid.uuid5(TOOL_NAMESPACE_UUID, f"spdx-sbom:{seed}")
    creation_info = CreationInfo(
        spdx_version="SPDX-2.3",
        spdx_id="SPDXRef-DOCUMENT",
        name=f"{stem}-sbom",
        document_namespace=(
            f"https://spdx.org/spdxdocs/{TOOL_NAME}-{stem}-sbom-"
            f"{document_uuid}"),
        creators=[Actor(ActorType.TOOL, TOOL_NAME)],
        created=created,
    )
    extracted = [
        ExtractedLicensingInfo(license_id=license_id,
                               extracted_text=texts[license_id]["spdx"])
        for license_id in sorted(texts)
    ]
    return Document(creation_info=creation_info, packages=packages,
                    files=files, relationships=relationships,
                    extracted_licensing_info=extracted)


def cdx_license(expression, texts):
    """A single SPDX id maps to a license object; anything with an operator
    (space) is an SPDX expression. A LicenseRef-* id goes in the license's
    name (CycloneDX's id is SPDX-list only), with the package's text when
    there is one."""
    if " " in expression:
        return LicenseExpression(value=expression)
    if expression in texts:
        text = texts[expression]["cyclonedx"]
        return DisjunctiveLicense(
            name=expression,
            text=AttachedText(content=text) if text is not None else None)
    return DisjunctiveLicense(id=expression)


def build_cyclonedx(units, rows, package_name, package_version, created, purls,
                    texts, change):
    """The CycloneDX 1.6 BOM: root metadata.component = the package, one
    library component per unit, file components nested under it."""
    _stem, seed, version = document_identity(package_name, package_version,
                                             change)
    root = Component(
        name=package_name,
        type=ComponentType.LIBRARY,
        version=version,
        bom_ref=(f"package:{package_name}@{version}" if version
                 else f"package:{package_name}"),
        purl=(PackageURL.from_string(purls[0])
              if purls and change == "unchanged" else None),
    )
    bom = Bom(
        serial_number=uuid.uuid5(TOOL_NAMESPACE_UUID, f"cyclonedx-sbom:{seed}"),
        version=1,
        metadata=BomMetaData(component=root, timestamp=created,
                             tools=[Tool(name=TOOL_NAME)]),
    )
    unit_components = []
    for unit_entry in units:
        unit = unit_entry["unit"]
        unit_component = Component(
            name=unit,
            type=ComponentType.LIBRARY,
            version=version,
            bom_ref=f"unit:{unit}",
            licenses=[cdx_license(unit_entry["concluded"], texts)],
        )
        for row in rows[unit]:
            file_component = Component(
                name=row["path"],
                type=ComponentType.FILE,
                bom_ref=f"file:{unit}:{row['path']}",
                hashes=[
                    HashType(alg=HashAlgorithm.SHA_256, content=row["sha256"]),
                    HashType(alg=HashAlgorithm.SHA_1, content=row["sha1"]),
                ],
                # No NOASSERTION literal in CycloneDX: a file without a
                # conclusion carries no licenses list (no assertion made).
                licenses=([cdx_license(row["concluded"], texts)]
                          if row["concluded"] else None),
                evidence=(ComponentEvidence(licenses=[
                    cdx_license(expression, texts)
                    for expression in row["detections"]
                ]) if row["detections"] else None),
            )
            unit_component.components.add(file_component)
        bom.components.add(unit_component)
        unit_components.append(unit_component)
    # The dependency graph (root depends on what it provides) records that each
    # unit is included in the package.
    bom.register_dependency(root, unit_components)
    return bom


def write_text(path, text):
    """UTF-8, LF, one trailing newline (the deliverable encoding rules)."""
    if not text.endswith("\n"):
        text += "\n"
    path.write_bytes(text.encode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--assessment", required=True, help="assessment-result.json (whether the upstream source was declared changed)")
    ap.add_argument("--source", required=True, help="source-result.json (purl / fetch-URL provenance)")
    ap.add_argument("--run-dir", required=True, help="run directory (preserved-copy path base)")
    ap.add_argument("--package-name", required=True, help="package name (scope package.name)")
    ap.add_argument("--package-version", required=True, help="package version (scope package.version)")
    ap.add_argument("--out-dir", required=True, help="output dir (gets sbom-spdx.json, sbom-cyclonedx.json)")
    ap.add_argument("--report-result", help="the build's record (.staging/report-result.json); needed when a LicenseRef-* id is provided")
    ap.add_argument("--licenses-dir", help="the LICENSES/ directory the build wrote (.staging/report/LICENSES); needed with --report-result")
    args = ap.parse_args()

    conclusion = json.loads(Path(args.conclusion).read_text(encoding="utf-8"))
    source_doc = json.loads(Path(args.source).read_text(encoding="utf-8"))
    change = declared_change(
        json.loads(Path(args.assessment).read_text(encoding="utf-8")))
    run_dir = Path(args.run_dir)
    out_dir = Path(args.out_dir)

    units = conclusion.get("units", [])
    if not units:
        fail("conclusion carries no units you provide")
    for unit_entry in units:
        concluded = unit_entry.get("concluded")
        if not concluded or concluded in NO_VALUE:
            fail(f"unit {unit_entry.get('unit')!r} has no concluded license; "
                 f"a distribution SBOM cannot be written")
    view = conclusion.get("resolution_view", [])
    if not view:
        fail("conclusion carries no resolution_view; nothing to list")

    index = files_index(conclusion)
    record = (json.loads(Path(args.report_result).read_text(encoding="utf-8"))
              if args.report_result else None)
    licenses_dir = Path(args.licenses_dir) if args.licenses_dir else None
    texts = licenseref_texts(licenseref_ids(units, view, index), conclusion,
                             run_dir, record, licenses_dir)

    created = parse_annotation_instant(conclusion)
    purls, _urls = source_provenance(source_doc)
    rows = unit_file_rows(units, view, run_dir, index, source_tree_name(run_dir))

    spdx_document = build_spdx(units, rows, args.package_name,
                               args.package_version, created, purls, texts,
                               change)
    messages = validate_full_spdx_document(spdx_document)
    if messages:
        for message in messages:
            print(f"transform_report_sbom: SPDX validation: "
                  f"{message.validation_message}", file=sys.stderr)
        fail("the SPDX SBOM did not validate")
    spdx_buffer = io.StringIO()
    write_document_to_stream(spdx_document, spdx_buffer, validate=False)

    bom = build_cyclonedx(units, rows, args.package_name,
                          args.package_version, created, purls, texts,
                          change)
    cyclonedx_text = make_outputter(
        bom, OutputFormat.JSON, SchemaVersion.V1_6).output_as_string(indent=2)
    errors = JsonStrictValidator(SchemaVersion.V1_6).validate_str(cyclonedx_text)
    if errors:
        print(f"transform_report_sbom: CycloneDX validation: {errors}",
              file=sys.stderr)
        fail("the CycloneDX SBOM did not validate")

    out_dir.mkdir(parents=True, exist_ok=True)
    write_text(out_dir / "sbom-spdx.json", spdx_buffer.getvalue())
    write_text(out_dir / "sbom-cyclonedx.json", cyclonedx_text)


if __name__ == "__main__":
    main()
