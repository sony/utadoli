#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Fetch the whole obligation DB from the OSADL site (their JSON; quotes kept).

Obligations live in reference data this tool fetches, never bundles -- the OSADL
Open Source License Obligations Checklists. OSADL publishes those checklists in
several forms and asks that the current data be used rather than a stale local
copy, so this takes the version the site serves now and records the site's own
``timestamp`` as that version. A run freezes the version it opened with; nothing
here is a declared pin (tools versus reference data).

**Nothing is converted here.** OSADL's own JSON form (``jsonlicenses/``) is the
DB, so there is no conversion tool and no preprocessing to carry.

**The quoted checklists come along as a copy.** The JSON form carries obligation
names only, while the raw checklists (``licenses/``) carry the sentence of license
text each name came from, written ``<obligation> | <the license's sentence>``.
Those quotes are grounds a
human gate can show, and the site serves the current version only, so a version
not copied at fetch time cannot be recovered afterwards. They are stored exactly
as fetched under ``licenses/``; license_tier.py reads them to show a license's
own words (``clause_material``).

What it does:

1. Read the site's ``timestamp`` and ``timeformat`` -- the version of everything
   below. ``--expect-timestamp`` fails closed when the site has moved on.
2. Read the two index files (``all/jsonlicenses.txt``, ``all/unreflicenses.txt``)
   and fetch every JSON checklist and every quoted checklist they name.
3. Validate: each JSON parses and holds exactly its own license id as the top
   key; each quoted checklist carries at least one ``USE CASE`` line.
4. Write atomically to ``<dest>/`` with a ``pin.json`` (version, counts, per-file
   SHA-256, data license, and the attribution text OSADL asks for). Write-once:
   identical existing content is a no-op; differing content is an error (never
   silently overwrite).
5. Print a JSON block with two parts: ``versions`` (``osloc_timestamp``, recorded
   verbatim into the run manifest's ``toolchain.versions`` with ``manifest.py
   add-versions``) and ``info`` (the counts and the destination path -- neither is
   a version, so neither belongs in the manifest).

CLI: ``fetch_osloc_obligations.py [--expect-timestamp T] [--dest DIR]
        [--timeout SECONDS]``
Default dest (relative to the working tree):
``.work/obligations/osloc/<version>``, where
``<version>`` is the timestamp in ISO 8601 basic form (``20260727T150600Z``) --
the category / source / version layout, alongside
``.work/compatibility/osadl/<version>``. Each version keeps its own directory, so
a newer fetch never overwrites the data an earlier run used.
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
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.osadl.org/fileadmin/checklists/"
JSON_INDEX = BASE + "all/jsonlicenses.txt"
QUOTED_INDEX = BASE + "all/unreflicenses.txt"
# The index of quoted checklists is published under unreflicenses/ (the form
# with the quotes removed); the same file name under licenses/ is the form that
# keeps them, which is the one copied here.
QUOTED_FROM, QUOTED_TO = "/unreflicenses/", "/licenses/"
# The site's raw data is CC-BY-4.0 and names the attribution text to use
# (https://www.osadl.org/Access-to-raw-data.oss-compliance-raw-data-access.0.html,
# read 2026-08-02). Recorded in pin.json so it travels with the data.
DATA_LICENSE = "CC-BY-4.0"
COPYRIGHT = ("© 2017 - 2024 Open Source Automation Development Lab (OSADL) eG "
             "and contributors")
ATTRIBUTION = ("A project by the Open Source Automation Development Lab (OSADL) eG. "
               "For further information about the project see the description at "
               "www.osadl.org/checklists.")


def default_dest(version):
    # Relative to the working tree, which is where the caller stands -- not a
    # level count from this file. The shipped set sits at different depths in a
    # repository and in a prepared workspace, and an installed plugin sits
    # outside the tree entirely.
    return Path(".work") / "obligations" / "osloc" / version


def version_dirname(timestamp):
    """2026-07-27T15:06:00+0000 -> 20260727T150600Z (ISO 8601 basic, UTC as Z)."""
    s = timestamp.replace("-", "").replace(":", "")
    return s[:-5] + "Z" if s.endswith("+0000") else s


def fetch(url, timeout):
    # The checklist URLs come from the site's own index files, so an index that
    # named another host or a file: URL would be fetched as well; only BASE is read.
    if not url.startswith(BASE):
        raise ValueError(f"not under {BASE}: {url!r}")
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read()


def fetch_text(url, timeout):
    return fetch(url, timeout).decode("utf-8").strip()


def read_index(url, timeout):
    """Index files list one absolute, percent-encoded URL per line."""
    return [line.strip() for line in fetch_text(url, timeout).splitlines() if line.strip()]


def name_of(url):
    """Last URL segment, percent-decoded: the license id plus its extension."""
    return urllib.parse.unquote(url.rsplit("/", 1)[-1])


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch_osloc_obligations.py")
    ap.add_argument("--expect-timestamp",
                    help="fail closed unless the site serves this version")
    ap.add_argument("--dest", help="target directory (default: .work/obligations/"
                    "osloc/<version> under the repo root)")
    ap.add_argument("--timeout", type=int, default=30,
                    help="per-request timeout in seconds (default 30)")
    args = ap.parse_args(argv)

    try:
        timestamp = fetch_text(BASE + "timestamp", args.timeout)
        timeformat = fetch_text(BASE + "timeformat", args.timeout)
    except Exception as e:  # noqa: BLE001 - any fetch failure is fail-closed
        print(f"fetch_osloc_obligations: cannot read the site version: {e}",
              file=sys.stderr)
        return 2
    if args.expect_timestamp and timestamp != args.expect_timestamp:
        print(f"fetch_osloc_obligations: the site serves {timestamp!r}, not the "
              f"expected {args.expect_timestamp!r} (fail closed)", file=sys.stderr)
        return 2

    dest = Path(args.dest) if args.dest else default_dest(version_dirname(timestamp))

    try:
        json_urls = read_index(JSON_INDEX, args.timeout)
        quoted_urls = read_index(QUOTED_INDEX, args.timeout)
    except Exception as e:  # noqa: BLE001
        print(f"fetch_osloc_obligations: cannot read an index file: {e}",
              file=sys.stderr)
        return 2
    if not json_urls or not quoted_urls:
        print("fetch_osloc_obligations: an index file is empty (unexpected)",
              file=sys.stderr)
        return 2

    outputs = {}
    failures = []

    for url in json_urls:
        name = name_of(url)
        try:
            data = fetch(url, args.timeout)
        except Exception as e:  # noqa: BLE001
            failures.append(f"{name}: {e}")
            continue
        try:
            doc = json.loads(data)
        except json.JSONDecodeError as e:
            failures.append(f"{name}: invalid JSON: {e}")
            continue
        if list(doc.keys()) != [name[: -len(".json")]]:
            failures.append(f"{name}: top key {list(doc.keys())!r} is not the license id")
            continue
        outputs[name] = data

    for url in quoted_urls:
        name = name_of(url)
        try:
            data = fetch(url.replace(QUOTED_FROM, QUOTED_TO), args.timeout)
        except Exception as e:  # noqa: BLE001
            failures.append(f"licenses/{name}: {e}")
            continue
        if b"USE CASE" not in data:
            failures.append(f"licenses/{name}: no USE CASE line (unexpected form)")
            continue
        outputs["licenses/" + name] = data

    if failures:
        print(f"fetch_osloc_obligations: {len(failures)} checklist(s) failed:",
              file=sys.stderr)
        for f in failures:
            print("  " + f, file=sys.stderr)
        return 2

    checklists = sum(1 for name in outputs if not name.startswith("licenses/"))
    pin = {
        "source": BASE,
        "timestamp": timestamp,
        "timeformat": timeformat,
        "data_license": DATA_LICENSE,
        "copyright": COPYRIGHT,
        "attribution": ATTRIBUTION,
        "checklists": checklists,
        "quoted_copies": len(outputs) - checklists,
        "files": {name: f"sha256:{sha256_hex(data)}"
                  for name, data in sorted(outputs.items())},
    }
    pin_bytes = (json.dumps(pin, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    payload = dict(sorted(outputs.items())) | {"pin.json": pin_bytes}

    # Write-once: identical existing content is fine, different content stops.
    if dest.exists():
        for name, data in payload.items():
            p = dest / name
            if not p.is_file() or p.read_bytes() != data:
                print(f"fetch_osloc_obligations: {p} exists but differs "
                      f"(write-once; not overwriting)", file=sys.stderr)
                return 3
    else:
        for name, data in payload.items():
            p = dest / name
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp_p = p.with_name(p.name + ".tmp")
            tmp_p.write_bytes(data)
            tmp_p.rename(p)

    print(json.dumps({
        "versions": {
            "osloc_timestamp": timestamp,
        },
        "info": {
            "checklists": pin["checklists"],
            "quoted_copies": pin["quoted_copies"],
            "dest": str(dest),
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
