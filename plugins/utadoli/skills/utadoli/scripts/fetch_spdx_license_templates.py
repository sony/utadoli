#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Fetch the pinned SPDX per-license details (the standardLicenseTemplate corpus).

references/spdx-template-matching.md: to build the grounds for
concluding a ``LicenseRef-*`` as a standard SPDX id, a candidate notice is
matched against the SPDX License List's ``standardLicenseTemplate`` -- the
canonical, variable-aware form of each license, not the flat ``licenseText``.
Those templates live in ``json/details/<id>.json`` of spdx/license-list-data.
This companion pins and fetches that corpus next to the id registry, at the
same tag / commit: fetch_spdx_license_ids.py owns the id index
(licenses.json / exceptions.json), this owns the per-license details.

Like the id registry and the obligation DB, the details are
reference data this tool fetches, not bundles or redistributes, and it is
pinned: with no ``--tag`` this fetches the release named in
``references/reference-data-pin.txt``, the same pin fetch_spdx_license_ids.py
reads, so the two give one version for both. Step 2 is what makes that certain
rather than likely.

What it does:

1. Take the tag -- the pinned one unless ``--tag`` says otherwise -- and
   resolve it to a commit via ``git ls-remote`` (peeled for annotated tags), the
   same way fetch_spdx_license_ids.py does. For the pinned tag, the commit has to
   be the pinned one (fail closed: exit 2).
2. If the id registry is already present next to the destination, verify its
   recorded commit matches -- the id index and the details must be one and the
   same pin (fail closed on mismatch).
3. Download the license-list-data tarball for that exact commit (urllib;
   honors https_proxy) and extract every ``json/details/*.json``. One tarball,
   like fetch_osloc_obligations.py -- not 800+ individual raw requests.
4. Validate: every file parses and carries its own ``licenseId``.
5. Write atomically to ``<dest>/`` with ``templates-meta.json`` (tag, commit,
   per-file SHA-256). Write-once: identical existing content is a no-op;
   differing content is an error (never silently overwrite).
6. Print a JSON block with two parts: ``versions`` (``spdx_license_details``
   = tag, ``spdx_license_details_commit`` = commit; recorded verbatim into the
   run manifest's ``toolchain.versions`` with ``manifest.py add-versions``) and
   ``info`` (the template count and the destination path -- neither is a
   version, so neither belongs in the manifest).

CLI: ``fetch_spdx_license_templates.py [--tag vX.Y.Z] [--dest DIR]``
Default dest (relative to the working tree):
``.work/license-ids/spdx/<tag>/details`` (under the
id registry's pin dir).
Exit: 0 ok (fetched or already present and identical); 2 network/tool/validate
failure (fail-closed); 3 destination exists with different content.

Standard library only (runs with the host or container system python3; needs
``git`` on PATH and network access for the actual fetch).
"""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference_pin  # noqa: E402

# The pinned release (references/reference-data-pin.txt).
PIN_TAG, PIN_COMMIT = reference_pin.pinned("spdx_license_list")

REPO_URL = "https://github.com/spdx/license-list-data"


def default_dest(tag):
    # Relative to the working tree, which is where the caller stands -- not a
    # level count from this file. The shipped set sits at different depths in a
    # repository and in a prepared workspace, and an installed plugin sits
    # outside the tree entirely.
    return Path(".work") / "license-ids" / "spdx" / tag / "details"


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


def fetch_tarball(repo_url, commit, into_dir):
    """Download <repo>/archive/<commit>.tar.gz and extract; return the tree root."""
    import urllib.request

    url = f"{repo_url}/archive/{commit}.tar.gz"
    with urllib.request.urlopen(url) as resp:
        blob = resp.read()
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        tar.extractall(into_dir, filter="data")
    roots = [p for p in Path(into_dir).iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise RuntimeError(f"unexpected tarball layout from {url}")
    return roots[0]


def collect(files, id_field):
    """{filename: bytes} for files that parse and carry their own id.

    The id field differs between the two corpora (``licenseId`` /
    ``licenseExceptionId``) but the check is the same one: a file that does not
    name itself cannot be trusted as the pinned copy of that id.
    """
    outputs, failures = {}, []
    for f in files:
        data = f.read_bytes()
        try:
            doc = json.loads(data)
        except json.JSONDecodeError as e:
            failures.append(f"{f.name}: invalid JSON: {e}")
            continue
        if not doc.get(id_field):
            failures.append(f"{f.name}: no {id_field}")
            continue
        outputs[f.name] = data
    return outputs, failures


def write_once(dest, payload):
    """Write payload into dest; identical existing content is a no-op.

    Returns None on success or the path that exists with different content.
    """
    if dest.exists():
        for name, data in payload.items():
            p = dest / name
            if not p.is_file() or p.read_bytes() != data:
                return p
        return None
    dest.mkdir(parents=True)
    for name, data in payload.items():
        tmp_p = dest / (name + ".tmp")
        tmp_p.write_bytes(data)
        tmp_p.rename(dest / name)
    return None


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch_spdx_license_templates.py")
    ap.add_argument("--tag", help="fetch this version instead of the pinned one "
                    "(reproducing an older run, or a partial check)")
    ap.add_argument("--dest", help="target directory (default: "
                    ".work/license-ids/spdx/<tag>/details under the repo root)")
    args = ap.parse_args(argv)

    try:
        tag = args.tag or PIN_TAG
        commit = resolve_tag_commit(tag)
        if not args.tag and commit != PIN_COMMIT:
            raise RuntimeError(
                f"the pinned tag {tag} now names {commit}, not the pinned "
                f"{PIN_COMMIT} ({reference_pin.PIN_FILE}): the tag moved upstream")
    except Exception as e:  # noqa: BLE001 - any resolve failure is fail-closed
        print(f"fetch_spdx_license_templates: {e}", file=sys.stderr)
        return 2

    dest = Path(args.dest) if args.dest else default_dest(tag)
    registry_dir = dest.parent  # .work/license-ids/spdx/<tag>
    exceptions_dest = registry_dir / "exceptions"

    # The id index and the details must be the same pin.
    meta_path = registry_dir / "meta.json"
    if meta_path.is_file():
        id_commit = json.loads(meta_path.read_text(encoding="utf-8")).get("commit")
        if id_commit and id_commit != commit:
            print(
                f"fetch_spdx_license_templates: commit mismatch with the id "
                f"registry ({meta_path}): id {id_commit} != resolved {commit} "
                f"for {tag} (fail-closed; the id index and the details "
                f"must be one pin)", file=sys.stderr)
            return 2

    with tempfile.TemporaryDirectory(prefix="spdx-lld-") as tmp:
        tmp = Path(tmp)
        try:
            root = fetch_tarball(REPO_URL, commit, tmp)
        except Exception as e:  # noqa: BLE001 - any fetch failure is fail-closed
            print(f"fetch_spdx_license_templates: fetch failed: {e}", file=sys.stderr)
            return 2

        details_dir = root / "json" / "details"
        files = sorted(details_dir.glob("*.json")) if details_dir.is_dir() else []
        if not files:
            print("fetch_spdx_license_templates: no json/details/*.json in the "
                  "tarball (unexpected layout)", file=sys.stderr)
            return 2

        outputs, failures = collect(files, "licenseId")
        if failures:
            print("fetch_spdx_license_templates: validation failed:", file=sys.stderr)
            for x in failures:
                print("  " + x, file=sys.stderr)
            return 2

        # The same tarball carries the exceptions' own texts and templates. They
        # are fetched here rather than in a second pass because an exception's
        # grounds have to come from the same pin as a license's: what a run
        # concludes as `<license> WITH <exception>` is one statement, and the two
        # halves cannot be evidenced against different versions of the list.
        exceptions_dir = root / "json" / "exceptions"
        ex_files = (sorted(exceptions_dir.glob("*.json"))
                    if exceptions_dir.is_dir() else [])
        if not ex_files:
            print("fetch_spdx_license_templates: no json/exceptions/*.json in "
                  "the tarball (unexpected layout)", file=sys.stderr)
            return 2
        ex_outputs, ex_failures = collect(ex_files, "licenseExceptionId")
        if ex_failures:
            print("fetch_spdx_license_templates: exception validation failed:",
                  file=sys.stderr)
            for x in ex_failures:
                print("  " + x, file=sys.stderr)
            return 2

        def meta_for(items, meta_name):
            meta = {
                "source": REPO_URL,
                "tag": tag,
                "commit": commit,
                "count": len(items),
                "files": {name: f"sha256:{sha256_hex(data)}"
                          for name, data in sorted(items.items())},
            }
            body = (json.dumps(meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
            return meta, dict(sorted(items.items())) | {meta_name: body}

        meta, payload = meta_for(outputs, "templates-meta.json")
        # The exceptions land beside the details with their own index, not merged
        # into it: a pin written by a version that did not fetch exceptions has
        # an index without them, and rewriting that index to mention them would
        # trip the write-once rule on that run's pin for no gain.
        ex_meta, ex_payload = meta_for(ex_outputs, "exceptions-meta.json")

        for target, body in ((dest, payload), (exceptions_dest, ex_payload)):
            clash = write_once(target, body)
            if clash is not None:
                print(f"fetch_spdx_license_templates: {clash} exists but differs "
                      f"(write-once; not overwriting)", file=sys.stderr)
                return 3

    print(json.dumps({
        "versions": {
            "spdx_license_details": tag,
            "spdx_license_details_commit": commit,
        },
        "info": {
            "count": meta["count"],
            "dest": str(dest),
            "exception_count": ex_meta["count"],
            "exceptions_dest": str(exceptions_dest),
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
