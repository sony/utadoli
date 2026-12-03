#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Extract the license categories the scanner already ships (ScanCode LicenseDB).

How far a copyleft reaches is read from two sources, not from a list of license
names this tool maintains -- the OSADL obligation DB (what must be done, and
under which condition) and ScanCode's own license metadata (the category it
gives each license: "Copyleft", "Copyleft Limited", "Permissive" and so on).
Both are put on screen side by side, each with its source. In ScanCode's data,
MPL-2.0, LGPL, EPL and CDDL are "Copyleft Limited" and GPL and AGPL are plain
"Copyleft".

**Nothing is fetched.** The data is already inside the pinned container, beside
the scanner that stage 3 runs (``licensedcode/data/licenses/*.LICENSE``, one file
per license, a YAML front matter followed by the license text). Its version is
therefore the container's, not a run-time fetch: reference data this tool takes
from a site is fetched per run, while this rides on the tool.

What it does:

1. Find the scanner's license data (``--data-dir``, or the venv in the image).
2. Read every front matter and keep the four fields that matter: the ScanCode
   key, the SPDX id, the category, and whether the entry is deprecated. SPDX
   exceptions (``is_exception``) are counted but not carried: this tool weighs a
   WITH group by its base license, so an exception has no tier of its own. That
   is this tool's own default, not a reading of any exception.
3. Fail closed on the two shapes that would silently corrupt a tier: an entry
   with no category, and two entries claiming the same SPDX id with different
   categories. The check is there so a data set that has either cannot
   introduce it unnoticed.
4. Write ``categories.json`` and ``pin.json`` atomically. Write-once: identical
   existing content is a no-op, differing content is an error.
5. Print ``versions`` (the same two strings stage 3 folds into its freshness key,
   verbatim) and ``info`` (counts and destination).

CLI: ``extract_license_categories.py [--data-dir DIR] [--dest DIR]``
Default dest (relative to the working tree):
``.work/license-categories/scancode/<version>`` --
the category / source / version layout used by ``.work/obligations/osloc/<v>``
and ``.work/license-ids/spdx/<tag>``.
Exit: 0 ok (extracted, or already present and identical); 2 data not found or a
validation failure; 3 destination exists with different content.

Standard library only (runs with the container's system python3; no network).
"""
import argparse
import glob
import hashlib
import json
import subprocess
import sys
from pathlib import Path

# The image installs ScanCode in its own venv (containers/Dockerfile).
DATA_GLOB = "/opt/scancode-venv/lib/python3*/site-packages/licensedcode/data/licenses"
TRUE_WORDS = ("yes", "true")


def default_dest(version):
    # Relative to the working tree, which is where the caller stands -- not a
    # level count from this file. The shipped set sits at different depths in a
    # repository and in a prepared workspace, and an installed plugin sits
    # outside the tree entirely.
    return Path(".work") / "license-categories" / "scancode" / version


def find_data_dir():
    hits = sorted(glob.glob(DATA_GLOB))
    if not hits:
        raise RuntimeError(
            f"scanner license data not found under {DATA_GLOB} -- "
            "run this inside the pipeline container, or pass --data-dir"
        )
    return Path(hits[-1])


def scanner_versions():
    """The scanner's own version lines, verbatim.

    Line 1 is the scanner, line 3 the license list it was built against -- the
    two strings stage 3 already folds as `scancode` and `license-db`. Reading
    them here keeps one spelling of the version across the run.
    """
    r = subprocess.run(["scancode", "--version"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"scancode --version failed: {r.stderr.strip()[:200]}")
    lines = [line.strip() for line in r.stdout.splitlines() if line.strip()]
    if len(lines) < 3 or not lines[0].startswith("ScanCode version:"):
        raise RuntimeError(f"unexpected scancode --version output: {lines[:3]}")
    return lines[0], lines[2]


def front_matter(path):
    """The top-level scalars of one .LICENSE file's YAML front matter.

    Deliberately not a YAML parser: the fields wanted are top-level scalars, and
    the container's system python has no YAML module (standard library only).
    Indented lines belong to a block scalar (`notes: |`) or a list, and are
    skipped for that reason.
    """
    out = {}
    with path.open(encoding="utf-8", errors="replace") as handle:
        if not handle.readline().startswith("---"):
            return out
        for line in handle:
            if line.startswith("---"):
                break
            if line[:1] in (" ", "\t", "-"):
                continue
            key, sep, value = line.partition(":")
            if not sep:
                continue
            out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def collect(data_dir):
    """(licenses by SPDX id, counts). Fails closed on the two corrupting shapes."""
    licenses, counts = {}, {"entries": 0, "with_spdx_id": 0,
                            "exceptions": 0, "deprecated": 0}
    missing_category, clashes = [], []
    for path in sorted(data_dir.glob("*.LICENSE")):
        meta = front_matter(path)
        key = meta.get("key")
        if not key:
            continue
        counts["entries"] += 1
        category = meta.get("category")
        if not category:
            missing_category.append(key)
            continue
        if meta.get("is_exception", "").lower() in TRUE_WORDS:
            counts["exceptions"] += 1
            continue
        spdx = meta.get("spdx_license_key")
        if not spdx:
            continue
        counts["with_spdx_id"] += 1
        deprecated = meta.get("is_deprecated", "").lower() in TRUE_WORDS
        if deprecated:
            counts["deprecated"] += 1
        prior = licenses.get(spdx)
        if prior and prior["category"] != category:
            clashes.append(f"{spdx}: {prior['scancode_key']}={prior['category']} "
                           f"vs {key}={category}")
            continue
        licenses[spdx] = {"category": category, "scancode_key": key,
                          "deprecated": deprecated}
    if missing_category:
        raise RuntimeError(
            f"{len(missing_category)} entr(ies) carry no category, so their reach "
            f"cannot be read: {', '.join(missing_category[:5])}"
        )
    if clashes:
        raise RuntimeError(
            "two entries claim the same SPDX id with different categories: "
            + "; ".join(clashes[:5])
        )
    if not licenses:
        raise RuntimeError(f"no license entries found under {data_dir}")
    return licenses, counts


def main(argv=None):
    ap = argparse.ArgumentParser(prog="extract_license_categories.py")
    ap.add_argument("--data-dir", help="the scanner's licenses/ directory "
                    "(default: the venv inside the pipeline image)")
    ap.add_argument("--dest", help="target directory (default: "
                    ".work/license-categories/scancode/<version> under the repo root)")
    args = ap.parse_args(argv)

    try:
        data_dir = Path(args.data_dir) if args.data_dir else find_data_dir()
        scanner_line, license_list_line = scanner_versions()
        licenses, counts = collect(data_dir)
    except Exception as e:  # noqa: BLE001 - any failure here is fail-closed
        print(f"extract_license_categories: {e}", file=sys.stderr)
        return 2

    version = scanner_line.split(":", 1)[1].strip()
    dest = Path(args.dest) if args.dest else default_dest(version)

    table = {
        "schema_version": "1",
        "source": {
            "name": "ScanCode LicenseDB (the license data the scanner ships)",
            "scancode": scanner_line,
            "license_db": license_list_line,
            "data_dir": str(data_dir),
            "homepage": "https://scancode-licensedb.aboutcode.org/",
        },
        "licenses": dict(sorted(licenses.items())),
    }
    table_bytes = (json.dumps(table, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    pin = {
        "versions": {"scancode": scanner_line, "license-db": license_list_line},
        "counts": counts,
        "files": {"categories.json": "sha256:" + hashlib.sha256(table_bytes).hexdigest()},
    }
    pin_bytes = (json.dumps(pin, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    written = {"categories.json": table_bytes, "pin.json": pin_bytes}

    # Write-once: identical existing content is fine, different content stops.
    if dest.exists():
        for name, data in written.items():
            path = dest / name
            if not path.is_file() or path.read_bytes() != data:
                print(f"extract_license_categories: {path} exists but differs from "
                      f"{scanner_line} (write-once; not overwriting)", file=sys.stderr)
                return 3
    else:
        dest.mkdir(parents=True)
        for name, data in written.items():
            tmp = dest / (name + ".tmp")
            tmp.write_bytes(data)
            tmp.rename(dest / name)

    print(json.dumps({
        "versions": {"scancode": scanner_line, "license-db": license_list_line},
        "info": {"dest": str(dest), **counts,
                 "carried": len(licenses)},
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
