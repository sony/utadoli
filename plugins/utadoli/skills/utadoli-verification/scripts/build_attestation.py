#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""verification (stage 10) deterministic transform: build the attestation record.

Assembles attestation-record.json -- the named, dated sign-off record (v1 is a
record, not a cryptographic signature): the run coordinate + config hash, the
verification result hash + gate, the files that carry the signed substance with
their content hashes, the files that cannot be handed over yet, the acknowledged
points, the signer, and the timestamp. Refuses to build while the verification
gate is neither `approvable` nor `approvable-not-yet-deliverable` (no
attestation while any open item remains -- fail closed). 1:1 with the rules in
this skill's SKILL.md.

**What is signed is the substance the person judged**: the
concluded license of each distribution unit, the copyright notices, and the
attribution file with the license texts that carry them. So ``deliverables``
lists ``ATTRIBUTION_NOTICES.txt`` and ``LICENSES/*`` only. The SBOMs, the
self-describing binary and the auxiliary documents are the tool's output,
not something the person judged (no check holds the licenses the SBOMs give
against the approved conclusion); when a check refused one of them, it is
copied from the verification result into ``not_yet_deliverable`` (path, content hash, check),
after confirming the file still holds the bytes the check read.

**What the signature does not cover is said too**: the obligations
the licenses place on how the software is provided, which stage 10 hands over
rather than checks, are copied from the verification result's
``left_to_the_provider`` into ``not_covered``. The run never asked the signer to
confirm them, so the record does not carry them as confirmed.

Inputs are explicit file paths and declared values (the orchestrator owns
run-directory layout, staging, finalize, ledger, and gates -- this script only
transforms; the human decisions it records, acknowledged points and signer,
arrive as inputs and are never invented):

  build_attestation.py --manifest manifest.json \
      --verification verification-result.json --report-dir RUN/report \
      --acknowledged ACK.json --signer-name 'Name <email>' \
      --signer-org ORG --signed-at 2026-07-02T01:06:05Z --out OUT.json

--acknowledged is a JSON array of {item, note?, grounds_ref?} written at the
gate in the signer's words. Every point in the run's confirmed file
(``overrides/verification-wording.yaml``) has to be in it, as confirmed: the
closing consistency check runs before this record exists and leaves that
question to this script, and a point left out would be a confirmation thrown
away with nobody told. The other way round, a point that file does not hold is
refused, for nobody confirmed it. --signed-at is passed in, not sampled, so the
transform stays deterministic. Deliverable roles derive from the canonical
layout: ATTRIBUTION_NOTICES.txt -> attribution-notices, LICENSES/* ->
license-texts. The assurance
block (schema-optional) is not written: this version has no rule to derive it
from.

Standard library only, except that reading the confirmed file needs PyYAML
(through ``wording``).
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

# wording.py lives in the orchestrator skill's scripts/; from this file,
# parents[2] is the plugin's skills/ directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "utadoli" / "scripts"))
import wording  # noqa: E402  (the confirmed file, read one way)


def sha256_of(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


SIGNABLE_GATES = ("approvable", "approvable-not-yet-deliverable")


def deliverable_role(rel_path):
    """The role of a file that carries the signed substance, or None for a file
    outside it (which this record does not list as signed)."""
    if rel_path == "ATTRIBUTION_NOTICES.txt":
        return "attribution-notices"
    if rel_path.startswith("LICENSES/"):
        return "license-texts"
    return None


def points_apart(run_dir, acknowledged):
    """``(left out, not confirmed)``: the points of the confirmed file that
    ``acknowledged`` does not hold as confirmed (by name, with every sentence, and
    taken from the file as it is now), and the entries of ``acknowledged`` that
    are no point of that file."""
    path = run_dir / wording.POINTS_FILE
    confirmed, digest = {}, None
    if path.is_file():
        try:
            wordings = wording.load(path)
        except wording.WordingError as error:
            sys.exit(f"build_attestation: {error} (fail closed)")
        confirmed = {name: wordings[name] for name in wording.points(wordings)}
        digest = sha256_of(path)
    held, unconfirmed = {}, []
    for point in acknowledged:
        ref = point.get("wording_ref") or {}
        if ref.get("path") == wording.POINTS_FILE and ref.get("name") in confirmed:
            held[ref["name"]] = point
        else:
            unconfirmed.append(str(ref.get("name") or point.get("item")))
    left_out = [name for name, sentences in confirmed.items()
                if name not in held
                or held[name]["wording_ref"].get("content_hash") != digest
                or any(held[name].get(field) != text for field, text in sentences.items())]
    return left_out, unconfirmed


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", required=True, help="manifest.json (run coordinate + config_hash)")
    ap.add_argument("--verification", required=True, help="verification-result.json")
    ap.add_argument("--report-dir", required=True, help="report/ tree (deliverables)")
    ap.add_argument("--acknowledged", required=True,
                    help="JSON array of acknowledged points ({item, note?, grounds_ref?})")
    ap.add_argument("--signer-name", required=True, help="signer as 'Name <email>'")
    ap.add_argument("--signer-org", help="signer organization")
    ap.add_argument("--signer-role", help="signer role (optional)")
    ap.add_argument("--signed-at", required=True, help="RFC 3339 timestamp of the sign-off")
    ap.add_argument("--out", required=True, help="output attestation-record.json")
    args = ap.parse_args()

    verification_bytes = Path(args.verification).read_bytes()
    verification = json.loads(verification_bytes.decode("utf-8"))
    gate = verification.get("summary", {}).get("gate")
    if gate not in SIGNABLE_GATES:
        sys.exit(
            f"build_attestation: verification gate is {gate!r}, not 'approvable' "
            "or 'approvable-not-yet-deliverable' -- open items remain, no "
            "attestation (fail closed)"
        )
    withheld = verification.get("not_yet_deliverable") or []
    if (gate == "approvable-not-yet-deliverable") != bool(withheld):
        sys.exit(
            f"build_attestation: verification gate is {gate!r} but it lists "
            f"{len(withheld)} file(s) that cannot be handed over yet -- the two "
            "disagree, so the record could not say what was signed (fail closed)"
        )

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    run = manifest["run"]

    report_dir = Path(args.report_dir)
    deliverables = []
    for path in sorted(p for p in report_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(report_dir).as_posix()
        role = deliverable_role(rel)
        if role is None:
            continue  # outside the signed substance
        deliverables.append({
            "path": f"report/{rel}",
            "content_hash": sha256_of(path),
            "role": role,
        })
    if not deliverables:
        sys.exit("build_attestation: no attribution file or license text under "
                 "report/ -- nothing carries the signed substance (fail closed)")

    run_dir = report_dir.parent
    not_yet = []
    for row in withheld:
        path = run_dir / row["path"]
        if not path.is_file() or sha256_of(path) != row["content_hash"]:
            sys.exit(
                f"build_attestation: {row['path']} no longer holds the bytes the "
                "check refused -- verify again before signing (fail closed)"
            )
        not_yet.append({"path": row["path"], "content_hash": row["content_hash"],
                        "check_id": row["check_id"]})

    acknowledged = json.loads(Path(args.acknowledged).read_text(encoding="utf-8"))
    if not isinstance(acknowledged, list):
        sys.exit("build_attestation: --acknowledged must be a JSON array")
    if not all(isinstance(point, dict) for point in acknowledged):
        sys.exit("build_attestation: every entry of --acknowledged must be an object "
                 "({item, note?, grounds_ref?})")
    left_out, unconfirmed = points_apart(run_dir, acknowledged)
    if unconfirmed:
        sys.exit(
            f"build_attestation: --acknowledged holds {len(unconfirmed)} point(s) that "
            f"are not in {wording.POINTS_FILE} ({', '.join(unconfirmed)}) -- nobody "
            "confirmed them, so take them out, or have the person confirm them in "
            "that file, and call again (fail closed)"
        )
    if left_out:
        sys.exit(
            f"build_attestation: --acknowledged does not hold {len(left_out)} point(s) "
            f"as the person confirmed them in {wording.POINTS_FILE} "
            f"as it is now ({', '.join(left_out)}) -- name each that is missing, fill "
            "the whole list from that file with apply_wording.py (it fills again what "
            "was filled earlier) and call again (fail closed)"
        )

    signer = {"name": args.signer_name, "source": "declared"}
    if args.signer_org:
        signer["org"] = args.signer_org
    if args.signer_role:
        signer["role"] = args.signer_role

    doc = {
        "schema_version": "1",
        "run": {
            "coordinate": run["coordinate"],
            "config_hash": run["config_hash"],
        },
        "verification": {
            "result_hash": "sha256:" + hashlib.sha256(verification_bytes).hexdigest(),
            "gate": gate,
        },
        "deliverables": deliverables,
    }
    if not_yet:
        doc["not_yet_deliverable"] = not_yet
    # What the signature does not cover: what the licenses ask of
    # whoever provides the software, which the run did not check. Copied from the
    # verification result unchanged, and only when it has the field (a result
    # from before it says nothing either way).
    if "left_to_the_provider" in verification:
        doc["not_covered"] = [
            {key: row[key] for key in ("unit", "action", "from_licenses", "obligations")}
            for row in verification["left_to_the_provider"]
        ]
    doc.update({
        "acknowledged": acknowledged,
        "signer": signer,
        "signed_at": args.signed_at,
    })
    Path(args.out).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
