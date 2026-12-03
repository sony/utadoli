#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check an embedded self-describing binary against the conclusion.

What this checks is spelled out below. When report embedded the
conclusion into an ESSTRA-instrumented binary, verify deterministically that (1) the
embedded values are the *conclusions* (the elected side, exactly as the
conclusion's resolution_view says -- not detections), and (2) they cover the
unit's in-scope files (every resolution_view file with a concluded license is
present and embedded). Files the `.esstra` metadata lists without license
information (system headers, files with no conclusion) are free to stay that
way and are not counted (embedding is not a gate on providing the unit).

Same acceptance-report idiom as check_spdx_ids.py: the orchestrator runs this
right before delegating verification and passes the report to
transform_verification.py as --self-describing-report (that transform stays
stdlib-only and only consumes the report; a missing report = needs-review,
never a silent pass).

Matching is by content hash, strongest first: the conclusion's
content_hash is SHA-256; a `.esstra` recorded with `checksum=sha256` matches
on it directly. When the recording carries only SHA-1 (an ESSTRA build that
records no SHA-256), the expected SHA-1 is computed from the preserved copy named in the
conclusion's files[] (re-hashed against content_hash first) -- the one path
where SHA-1 is allowed. Extra embedded conclusions (a
LicenseConcluded on a file outside the unit's resolution_view) are flagged
needs-review: nothing should embed values the conclusion does not carry.

CLI: check_self_describing_binary.py --conclusion conclusion-result.json \
         --binary supplied/<unit>/<name> \
         --unit <unit> --run-dir RUN_DIR --out REPORT.json
Exit: 0 satisfied; 1 needs-review present; 2 usage/environment error;
3 blocked present.

Interpreter: needs PyYAML to read `esstra show` output (the container
helper-venv python) and the `esstra` utility on PATH; not stdlib.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling scripts (run_paths)

from run_paths import final_relpath_in_run  # noqa: E402  (one spelling for a run-internal address)

NO_VALUE = ("NOASSERTION", "NONE")
SCHEMA_VERSION = "1"


def fail_usage(message):
    print(f"check_self_describing_binary: {message}", file=sys.stderr)
    sys.exit(2)


def sha256_hex(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def esstra_metadata(binary):
    esstra = shutil.which("esstra")
    if esstra is None:
        fail_usage("no `esstra` on PATH (run inside the pinned toolchain container)")
    proc = subprocess.run(
        [esstra, "show", str(binary)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if proc.returncode != 0:
        fail_usage(f"esstra show exited {proc.returncode}: {proc.stderr.strip()}")
    try:
        return yaml.safe_load(proc.stdout)
    except yaml.YAMLError as exc:
        fail_usage(f"esstra show output is not parseable YAML: {exc}")


def embedded_index(metadata):
    """(sha256 -> fileinfo, sha1 -> fileinfo) from `esstra show` output.

    fileinfo: {path, concluded, detected} -- concluded None when the field is
    absent (nothing embedded for that file).
    """
    by_sha256, by_sha1 = {}, {}
    for directory in metadata.get("SourceFiles", []) or []:
        base = directory.get("Directory", "")
        for entry in directory.get("Files", []) or []:
            info = {
                # Core writes the source tree's top as `./`, so the trailing
                # slash is dropped before joining.
                "path": f"{base.rstrip('/')}/{entry.get('File', '')}",
                "concluded": entry.get("LicenseConcluded"),
                "detected": entry.get("LicenseDetected", []),
            }
            if entry.get("SHA256"):
                by_sha256[entry["SHA256"].lower()] = info
            if entry.get("SHA1"):
                by_sha1[entry["SHA1"].lower()] = info
    return by_sha256, by_sha1


def preserved_sha1(conclusion, run_dir, content_hash, view_path):
    """SHA-1 of the preserved copy carrying this content_hash (the SHA-1
    fallback), existence- and hash-checked. None when no copy reads."""
    expected = content_hash.split(":", 1)[1]
    for entry in conclusion.get("files", []):
        if entry.get("content_hash") != content_hash:
            continue
        target = run_dir / entry.get("path", "")
        if not target.is_file():
            continue
        data = target.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            fail_usage(f"preserved copy {entry.get('path')} hashes differently "
                       f"from the conclusion's content_hash for {view_path!r}")
        return hashlib.sha1(data, usedforsecurity=False).hexdigest()
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--binary", required=True,
                    help="the embedded self-describing binary (report deliverable)")
    ap.add_argument("--unit", required=True, help="shipped-unit name")
    ap.add_argument("--run-dir", required=True,
                    help="run directory (preserved-copy path base for the SHA-1 fallback)")
    ap.add_argument("--out", help="write the report JSON here (default: stdout)")
    args = ap.parse_args()

    conclusion_path = Path(args.conclusion)
    binary = Path(args.binary)
    run_dir = Path(args.run_dir)
    if not conclusion_path.is_file():
        fail_usage(f"conclusion {conclusion_path} is not a file")
    if not binary.is_file():
        fail_usage(f"binary {binary} is not a file")

    conclusion = json.loads(conclusion_path.read_text(encoding="utf-8"))
    expected = [
        entry for entry in conclusion.get("resolution_view", [])
        if entry.get("unit") == args.unit
        and entry.get("concluded") and entry["concluded"] not in NO_VALUE
    ]
    if not expected:
        fail_usage(f"conclusion carries no concluded resolution_view entries "
                   f"for unit {args.unit!r}; nothing should have been embedded")

    by_sha256, by_sha1 = embedded_index(esstra_metadata(binary))

    files = []
    matched_ids = set()  # id() of every fileinfo an expected entry resolved to
    for entry in expected:
        content_hash = entry.get("content_hash", "")
        if not content_hash.startswith("sha256:"):
            fail_usage(f"{entry.get('path')!r} carries a non-sha256 "
                       f"content_hash {content_hash!r}")
        hex256 = content_hash.split(":", 1)[1].lower()
        record = {"path": entry.get("path"), "concluded": entry["concluded"]}
        info = by_sha256.get(hex256)
        algorithm = "SHA256"
        if info is None:
            sha1 = preserved_sha1(conclusion, run_dir, content_hash, entry.get("path"))
            info = by_sha1.get(sha1) if sha1 else None
            algorithm = "SHA1"
        if info is None:
            record["result"] = "not-embedded"
            record["reason"] = ("no `.esstra` file matches this content hash "
                                "(coverage gap)")
        else:
            matched_ids.add(id(info))
            record["hash_algorithm"] = algorithm
            embedded = info["concluded"]
            if embedded == entry["concluded"]:
                record["result"] = "match"
            elif embedded is None:
                record["result"] = "not-embedded"
                record["reason"] = ("the `.esstra` file entry carries no "
                                    "LicenseConcluded (coverage gap)")
            else:
                record["result"] = "mismatch"
                record["reason"] = f"embedded {embedded!r} != concluded {entry['concluded']!r}"
        files.append(record)

    # The reverse direction: embedded conclusions the resolution_view does not
    # carry. Judged by fileinfo identity, not by hash spelling, so a file the
    # expected side resolved via the SHA-1 fallback is never miscounted here.
    extras = []
    seen = set()
    for info in list(by_sha256.values()) + list(by_sha1.values()):
        if id(info) in seen:  # same fileinfo reachable via both hashes
            continue
        seen.add(id(info))
        if info["concluded"] and id(info) not in matched_ids:
            extras.append({"path": info["path"], "concluded": info["concluded"]})

    totals = {
        "expected": len(files),
        "match": sum(1 for f in files if f["result"] == "match"),
        "not_embedded": sum(1 for f in files if f["result"] == "not-embedded"),
        "mismatch": sum(1 for f in files if f["result"] == "mismatch"),
        "extra_embedded": len(extras),
    }
    if totals["mismatch"] or totals["not_embedded"]:
        verdict = "blocked"
    elif totals["extra_embedded"]:
        verdict = "needs-review"
    else:
        verdict = "satisfied"

    # The address a later reader opens, not the one this run was handed: this
    # check is meant to run before the gate that finalizes the binary, so
    # ``--binary`` normally points into ``.staging/`` and is spelled from
    # wherever the caller stood.
    report = {
        "schema_version": SCHEMA_VERSION,
        "unit": args.unit,
        "binary": {
            "path": final_relpath_in_run(binary, run_dir) or str(binary),
            "content_hash": f"sha256:{sha256_hex(binary)}",
        },
        "totals": totals,
        "overall": {"verdict": verdict},
        "files": files,
        "extra_embedded": extras,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)

    sys.exit({"satisfied": 0, "needs-review": 1, "blocked": 3}[verdict])


if __name__ == "__main__":
    main()
