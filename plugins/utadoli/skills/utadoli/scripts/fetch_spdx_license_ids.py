#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Fetch the pinned SPDX license/exception id registry (license-list-data).

Produced SPDX expressions are checked against the *official* SPDX
license/exception ids, taken from a release tag of spdx/license-list-data. Like
the obligation DB, the registry is reference data, not a tool: this tool
fetches it, and does not bundle or redistribute it. Unlike the OSADL data, it
is published as releases, so it is pinned like a tool: with no ``--tag`` this
fetches the release named in ``references/reference-data-pin.txt`` and stops
when that tag no longer names the pinned commit. The run manifest records the
tag and the commit. Pass ``--tag`` to fetch another version: reproducing an
older run, or a partial check that needs two known versions.

What it does:

1. Take the tag -- the pinned one unless ``--tag`` says otherwise -- and
   resolve it to a commit via ``git ls-remote`` (annotated tags resolve through
   the ``^{}`` peeled line). For the pinned tag, the commit has to be the
   pinned one (fail closed: exit 2).
2. Download ``json/licenses.json`` and ``json/exceptions.json`` for that exact
   commit from raw.githubusercontent.com.
3. Write them atomically under ``<dest>/`` with a ``meta.json`` recording tag,
   commit and per-file SHA-256. The registry is write-once: if the destination
   already holds identical content the fetch is a no-op; differing content is
   an error (stop and let a human sort it out; never silently overwrite).
4. Print a JSON block with two parts: ``versions`` (``spdx_license_list`` =
   tag, ``spdx_license_list_commit`` = commit), recorded verbatim into the run
   manifest's ``toolchain.versions`` with ``manifest.py add-versions`` the same
   way the obligation DB's version is, and ``info`` (the destination path --
   not a version, so it does not belong in the manifest).

CLI: ``fetch_spdx_license_ids.py [--tag vX.Y.Z] [--dest DIR]``
Default dest (relative to the working tree):
``.work/license-ids/spdx/<tag>`` (category/source/
version layout, next to ``.work/obligations/osloc/<version>``).
Exit: 0 ok (fetched or already present and identical); 2 network/environment
failure (fail-closed); 3 destination exists with different content.

Standard library only (runs with the host or container system python3; needs
``git`` on PATH and network access for the actual fetch).
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference_pin  # noqa: E402

# The pinned release (references/reference-data-pin.txt).
PIN_TAG, PIN_COMMIT = reference_pin.pinned("spdx_license_list")

REPO_URL = "https://github.com/spdx/license-list-data"
RAW_BASE = "https://raw.githubusercontent.com/spdx/license-list-data"
FILES = ("licenses.json", "exceptions.json")


def default_dest(tag):
    # Relative to the working tree, which is where the caller stands -- not a
    # level count from this file. The shipped set sits at different depths in a
    # repository and in a prepared workspace, and an installed plugin sits
    # outside the tree entirely.
    return Path(".work") / "license-ids" / "spdx" / tag


def resolve_tag_commit(tag):
    """Return the commit SHA the tag points at (peeled for annotated tags)."""
    r = subprocess.run(
        ["git", "ls-remote", REPO_URL + ".git",
         f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"git ls-remote failed: {r.stderr.strip()}")
    plain = peeled = None
    for line in r.stdout.splitlines():
        sha, _, ref = line.partition("\t")
        if ref == f"refs/tags/{tag}^{{}}":
            peeled = sha
        elif ref == f"refs/tags/{tag}":
            plain = sha
    commit = peeled or plain
    if not commit:
        raise RuntimeError(f"tag not found upstream: {tag}")
    return commit


def fetch(url):
    with urllib.request.urlopen(url) as resp:
        return resp.read()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch_spdx_license_ids.py")
    ap.add_argument("--tag", help="fetch this version instead of the pinned one "
                    "(reproducing an older run, or a partial check)")
    ap.add_argument("--dest", help="target directory (default: "
                    ".work/license-ids/spdx/<tag> under the repo root)")
    args = ap.parse_args(argv)

    try:
        tag = args.tag or PIN_TAG
        commit = resolve_tag_commit(tag)
        if not args.tag and commit != PIN_COMMIT:
            raise RuntimeError(
                f"the pinned tag {tag} now names {commit}, not the pinned "
                f"{PIN_COMMIT} ({reference_pin.PIN_FILE}): the tag moved upstream")
        blobs = {name: fetch(f"{RAW_BASE}/{commit}/json/{name}") for name in FILES}
    except Exception as e:  # noqa: BLE001 - any fetch failure is fail-closed
        print(f"fetch_spdx_license_ids: {e}", file=sys.stderr)
        return 2

    dest = Path(args.dest) if args.dest else default_dest(tag)

    hashes = {name: sha256_hex(data) for name, data in blobs.items()}
    meta = {
        "source": REPO_URL,
        "tag": tag,
        "commit": commit,
        "files": {name: f"sha256:{h}" for name, h in hashes.items()},
    }
    meta_bytes = (json.dumps(meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    # Write-once: identical existing content is fine, different content stops.
    if dest.exists():
        for name, data in list(blobs.items()) + [("meta.json", meta_bytes)]:
            p = dest / name
            if not p.is_file() or p.read_bytes() != data:
                print(
                    f"fetch_spdx_license_ids: {p} exists but differs from "
                    f"{tag}@{commit} (write-once; not overwriting)",
                    file=sys.stderr,
                )
                return 3
    else:
        dest.mkdir(parents=True)
        for name, data in list(blobs.items()) + [("meta.json", meta_bytes)]:
            tmp = dest / (name + ".tmp")
            tmp.write_bytes(data)
            tmp.rename(dest / name)

    print(json.dumps({
        "versions": {
            "spdx_license_list": tag,
            "spdx_license_list_commit": commit,
        },
        "info": {
            "dest": str(dest),
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
