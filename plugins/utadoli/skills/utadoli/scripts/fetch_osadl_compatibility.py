#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Fetch the OSADL license compatibility matrix from the OSADL site (one JSON).

License compatibility is the OSADL matrix's 5-value, directional, pairwise
judgement. Like the obligation DB, the matrix is external
reference data this tool fetches, never bundles or maintains, and it comes
from the same site under the same terms -- so a run takes the version the site
serves when it opens and freezes that for the run (it is reference data, not a
pinned tool). This takes the compact dictionary form, ``matrix.json``: one file
carrying every ordered license pair, which is all the deterministic judgement in
transform_assessment.py needs. The explanatory variant (matrixseqexpl.json) is
not fetched.

What it does:

1. Download ``matrix.json`` (urllib; honors https_proxy). No git, no tarball --
   it is a single file, and it carries its own ``timestamp``, which is the
   version. ``--expect-timestamp`` fails closed when the site has moved on.
2. Validate: parses as JSON, carries the timeformat/timestamp meta and at least
   one license row, and every cell holds one of the five known values (Same /
   Yes / No / Unknown / Check dependency). Anything else fails closed.
3. Write atomically to ``<dest>/`` with a ``pin.json`` (version, data license and
   the attribution text OSADL asks for, matrix.json SHA-256). Write-once:
   identical existing content is a no-op; differing content is an error (never
   silently overwrite).
4. Print a JSON block with two parts: ``versions``
   (``osadl_compatibility_timestamp``, recorded verbatim into the run manifest's
   ``toolchain.versions`` with ``manifest.py add-versions``) and ``info`` (the
   license-row count and the destination path -- neither is a version, so neither
   belongs in the manifest).

CLI: ``fetch_osadl_compatibility.py [--expect-timestamp T] [--dest DIR]``
Default dest (relative to the working tree):
``.work/compatibility/osadl/<version>``, where
``<version>`` is the timestamp in ISO 8601 basic form (``20260727T150600Z``) --
the category / source / version layout, alongside the obligation DB's
``.work/obligations/osloc/<version>``.
Exit: 0 ok (fetched, or already present and identical); 2 network / validation
failure, or the site does not serve ``--expect-timestamp`` (fail closed);
3 destination exists with different content.

Standard library only (runs with the host or container system python3; needs
network access for the actual fetch).
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

MATRIX_URL = "https://www.osadl.org/fileadmin/checklists/matrix.json"
# Same site, same terms as the obligation DB (fetch_osloc_obligations.py); the
# attribution text is the one OSADL names for its raw data, recorded here so it
# travels with the data.
DATA_LICENSE = "CC-BY-4.0"
COPYRIGHT = ("© 2017 - 2024 Open Source Automation Development Lab (OSADL) eG "
             "and contributors")
ATTRIBUTION = ("A project by the Open Source Automation Development Lab (OSADL) eG. "
               "For further information about the project see the description at "
               "www.osadl.org/checklists.")
META_KEYS = ("timeformat", "timestamp")
# The five directional values the matrix uses (the run maps these to
# YES/NO/UNKNOWN/CHECKDEP, plus Same=diagonal; a license absent from the
# matrix is UNDEF and is decided by the reader, not here).
VALID_VALUES = {"Same", "Yes", "No", "Unknown", "Check dependency"}


def default_dest(version):
    # Relative to the working tree, which is where the caller stands -- not a
    # level count from this file. The shipped set sits at different depths in a
    # repository and in a prepared workspace, and an installed plugin sits
    # outside the tree entirely.
    return Path(".work") / "compatibility" / "osadl" / version


def version_dirname(timestamp):
    """2026-07-27T15:06:00+0000 -> 20260727T150600Z (ISO 8601 basic, UTC as Z)."""
    s = timestamp.replace("-", "").replace(":", "")
    return s[:-5] + "Z" if s.endswith("+0000") else s


def fetch_raw(timeout=30):
    """Download matrix.json; return bytes."""
    with urllib.request.urlopen(MATRIX_URL, timeout=timeout) as resp:
        return resp.read()


def validate(data):
    """Parse and structurally check the matrix; return (doc, license_rows).

    Raises ValueError on anything unexpected (fail closed): not an object,
    missing meta, no rows, a row that is not an object, or a cell value
    outside the five known values.
    """
    doc = json.loads(data)
    if not isinstance(doc, dict):
        raise ValueError("top level is not a JSON object")
    for key in META_KEYS:
        if key not in doc:
            raise ValueError(f"missing meta key {key!r}")
    rows = {k: v for k, v in doc.items() if k not in META_KEYS}
    if not rows:
        raise ValueError("no license rows")
    for row, cols in rows.items():
        if not isinstance(cols, dict):
            raise ValueError(f"row {row!r} is not an object")
        for col, value in cols.items():
            if value not in VALID_VALUES:
                raise ValueError(
                    f"unexpected cell value {value!r} at [{row}][{col}]")
    return doc, rows


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch_osadl_compatibility.py")
    ap.add_argument("--expect-timestamp",
                    help="fail closed unless the matrix carries this version")
    ap.add_argument("--dest", help="target directory (default: .work/compatibility/"
                    "osadl/<version> under the repo root)")
    args = ap.parse_args(argv)

    try:
        blob = fetch_raw()
    except Exception as e:  # noqa: BLE001 - any fetch failure is fail-closed
        print(f"fetch_osadl_compatibility: fetch failed: {e}", file=sys.stderr)
        return 2
    try:
        doc, rows = validate(blob)
    except ValueError as e:
        print(f"fetch_osadl_compatibility: validation failed: {e}", file=sys.stderr)
        return 2

    timestamp = doc["timestamp"]
    if args.expect_timestamp and timestamp != args.expect_timestamp:
        print(f"fetch_osadl_compatibility: the site serves {timestamp!r}, not the "
              f"expected {args.expect_timestamp!r} (fail closed)", file=sys.stderr)
        return 2

    dest = Path(args.dest) if args.dest else default_dest(version_dirname(timestamp))

    pin = {
        "source": MATRIX_URL,
        "timestamp": timestamp,
        "timeformat": doc["timeformat"],
        "data_license": DATA_LICENSE,
        "copyright": COPYRIGHT,
        "attribution": ATTRIBUTION,
        "licenses": len(rows),
        "files": {"matrix.json": f"sha256:{sha256_hex(blob)}"},
    }
    pin_bytes = (json.dumps(pin, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    # Store matrix.json verbatim (raw bytes) so write-once byte-identity holds
    # across re-fetches of the same version; the reader parses it as JSON.
    payload = {"matrix.json": blob, "pin.json": pin_bytes}

    # Write-once: identical existing content is fine, different content stops.
    if dest.exists():
        for name, data in payload.items():
            p = dest / name
            if not p.is_file() or p.read_bytes() != data:
                print(f"fetch_osadl_compatibility: {p} exists but differs "
                      f"(write-once; not overwriting)", file=sys.stderr)
                return 3
    else:
        dest.mkdir(parents=True)
        for name, data in payload.items():
            tmp_p = dest / (name + ".tmp")
            tmp_p.write_bytes(data)
            tmp_p.rename(dest / name)

    print(json.dumps({
        "versions": {
            "osadl_compatibility_timestamp": timestamp,
        },
        "info": {
            "licenses": pin["licenses"],
            "dest": str(dest),
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
