#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""source (stage 2) outward-facing fetch: acquire the archive, record what happened.

The stage's outward-facing half: resolve the fetch route from the
PURL, fetch inside the pinned container, verify what can be verified, retain the
transport archive under ``downloads/``, and write the observation to
``source-fetch.json``. The deterministic half (``transform_source.py``) then
extracts that archive and assembles ``source-result.json`` from this record
alone, so everything observed about the outside world has to land here -- the run
is the only input the transform gets.

Route resolution (most specific wins; stage 2 SKILL.md): ``download_url`` ->
``vcs_url`` -> ``repository_url`` -> the type default. Only the archive route is
implemented; the others stop with a named error rather than guessing, because an
apt-source or VCS acquisition records different evidence, which this script
does not record. ``checksum`` is not a route: it is verification
material used on every route.

Verification material is taken from the first of three sources that exists: the
run's ``--expected-digest`` (the verification-spec), the PURL's own ``checksum``
qualifier, then the distribution's own files next to the archive (PROBE_* below).
Two run-supplied values that disagree are a broken run, not a weak one (exit 2).
Every place looked at is recorded in ``probes[]`` with the status that came back,
so "nothing was found" is a record rather than an assertion.

Only SHA-256 material becomes an expected digest, because the canonical content
hash is SHA-256: comparing against ``.md5`` would claim
checksum-verified on a comparison this pipeline does not trust. Those places are
still probed so the record shows they were looked for. A *signature* that is
found is recorded as a probe but not verified: this container carries no OpenPGP
tool, and a key whose trust nobody established cannot raise the strength anyway
(key trust is left to the person, via the transform's ``--key-trust``).

What this script prints, and what it writes to the record, holds nothing the
origin server said in its own words: a digest is taken
from a distribution's file only when it is 64 hex digits, and a failed fetch is
told by its status code or the kind of failure, never by the reason phrase or
message the server sent. The role that runs this script reads what it prints.

Write-once: an existing archive with identical
bytes is a no-op; differing bytes stop instead of overwriting. A mismatch against
an expected digest is a failed fetch rather than a weak one.

The evidence of *where* this ran (hostname, /etc/os-release, the fetch tool and
its version) is taken in this same invocation, alongside the download -- reading
the container wrapper afterwards would be an inference, not evidence (stage 2
SKILL.md). The container digest itself comes from the orchestrator, which
verified the whole digest with preflight.py.

CLI: fetch_source.py --run RUN_DIR --purl PURL --container-digest sha256:HEX \\
         [--expected-digest ALGO:HEX] [--allow-origin HOST]... \\
         [--timeout SECONDS] --out OUT.json
Exit: 0 ok; 2 fetch, verification, or environment failure (fail closed);
3 the archive already exists with different content.

Interpreter: needs requests and packageurl-python (in the container:
/opt/helper-venv/bin/python); not stdlib.
"""
import argparse
import hashlib
import json
import re
import socket
import sys
import urllib.parse
from pathlib import Path

import requests
from packageurl import PackageURL

SCHEMA_VERSION = "1"
CHUNK = 1024 * 1024
SHA256_HEX = re.compile(r"[0-9a-fA-F]{64}")
DEFAULT_TIMEOUT = 30

# Where a distribution keeps its digests and signatures, relative to the archive.
# This table is the canon for what a run probes: the observation records what came
# back, and the table is what makes two runs look in the same places.
# The third element says whether the file can serve as an expected SHA-256 digest.

# Suffixes appended to the archive's own URL.
PROBE_SUFFIXES = (
    (".asc", "signature", False),
    (".sig", "signature", False),
    (".sha256", "digest", True),
    (".md5", "digest", False),
    (".sum", "digest", False),
)
# Aggregate files in the archive's own directory.
PROBE_INDEX_NAMES = (
    ("SHA256SUMS", "index", True),
    ("CHECKSUMS", "index", False),
)
# Some distributions keep older releases in a subdirectory but sign only from the
# release root (zlib.net keeps them in fossils/), so the
# parent directory is probed for the same basename.
PROBE_PARENT_SUFFIXES = (
    (".asc", "signature", False),
)


def fail(message, code=2):
    print(f"fetch_source: {message}", file=sys.stderr)
    sys.exit(code)


def pretty_name(path="/etc/os-release"):
    """PRETTY_NAME from os-release; stop when it cannot be read.

    This is half of the evidence of *where* the fetch ran, and the record has no
    way to express "the evidence was not obtainable" -- so a run that cannot take
    it stops rather than recording a blank (what the outward-facing half
    observes has to land in the record).
    """
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                value = line.split("=", 1)[1].strip().strip('"')
                if value:
                    return value
    except OSError as e:
        fail(f"cannot read {path} for the evidence of where the fetch ran ({e})")
    fail(f"{path} carries no PRETTY_NAME: no evidence of where the fetch ran")


def canonical_url(url):
    """The URL without query or fragment, for building probe URLs from it.

    A digest or signature sits next to the archive *path*; appending ``.asc`` to
    a URL that ends in a query would name something that does not exist.
    """
    parsed = urllib.parse.urlparse(url)
    return urllib.parse.urlunparse(parsed._replace(query="", fragment=""))


def resolve_route(purl_string):
    """Return (url, route) for the fetch, or stop when no route resolves.

    Precedence is the outcome, not the first qualifier looked at: the most
    specific qualifier present wins (stage 2 SKILL.md).
    """
    try:
        purl = PackageURL.from_string(purl_string)
    except ValueError as e:
        fail(f"not a PURL: {purl_string} ({e})")
    qualifiers = purl.qualifiers or {}
    if qualifiers.get("download_url"):
        return qualifiers["download_url"], "download_url"
    for name in ("vcs_url", "repository_url"):
        if qualifiers.get(name):
            fail(
                f"the {name} route is not implemented (only the archive route is); "
                "a VCS or repository acquisition records different evidence, which "
                "this script does not record"
            )
    fail(
        f"no fetch route resolves from {purl_string}: the type default for "
        f"pkg:{purl.type} is not implemented, so there is nothing to fetch"
    )


def sha256_from_purl(purl_string):
    """The PURL's own checksum qualifier as a hex SHA-256, or None.

    The qualifier may carry several algorithms, comma-separated, each written
    ``algo:hex`` (purl-spec). Anything that is not SHA-256 is ignored here; it
    stays visible in the PURL itself.
    """
    purl = PackageURL.from_string(purl_string)
    raw = (purl.qualifiers or {}).get("checksum")
    if not raw:
        return None
    for item in raw.split(","):
        algo, _, value = item.strip().partition(":")
        if algo.lower() == "sha256" and value:
            return value.lower()
    return None


def normalize_digest(value, what):
    """Accept ``sha256:hex`` or a bare hex SHA-256; return the hex."""
    algo, sep, rest = value.partition(":")
    if sep:
        if algo.lower() != "sha256":
            fail(f"{what} is not SHA-256: {value} (the canonical hash is SHA-256)")
        value = rest
    value = value.strip().lower()
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        fail(f"{what} is not a SHA-256 hex digest: {value}")
    return value


def probe_targets(archive_url):
    """The places to look for a digest or a signature, in a fixed order."""
    base, _, name = archive_url.rpartition("/")
    after_scheme = base.partition("://")[2]
    parent = base.rpartition("/")[0] if "/" in after_scheme else base
    targets = []
    for suffix, kind, usable in PROBE_SUFFIXES:
        targets.append((archive_url + suffix, kind, usable))
    for index_name, kind, usable in PROBE_INDEX_NAMES:
        targets.append((f"{base}/{index_name}", kind, usable))
    for suffix, kind, usable in PROBE_PARENT_SUFFIXES:
        targets.append((f"{parent}/{name}{suffix}", kind, usable))
    # An archive that sits at the release root makes the parent row identical to
    # a row above; keep the first occurrence so the record has no duplicates.
    seen = set()
    unique = []
    for url, kind, usable in targets:
        if url not in seen:
            seen.add(url)
            unique.append((url, kind, usable))
    return unique


def digest_from_listing(text, archive_name):
    """A SHA-256 hex for archive_name out of a .sha256 or SHA256SUMS body.

    Both forms are ``<hex>  <name>`` lines; a single-line file may carry the hex
    alone. Only an exact basename match counts -- guessing which line belongs to
    the archive would put an unchecked value in the record. Only 64 hex digits
    count as the hex: anything else in that place is the server's own text,
    which must not reach the record or the message that quotes it.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        parts = line.split()
        if (len(parts) >= 2 and Path(parts[-1].lstrip("*")).name == archive_name
                and SHA256_HEX.fullmatch(parts[0])):
            return parts[0].lower()
    if len(lines) == 1:
        only = lines[0].split()
        if len(only) == 1 and SHA256_HEX.fullmatch(only[0]):
            return only[0].lower()
    return None


def failure_kind(error):
    """A failed request in words that are not the server's: the status code
    when it answered, else the kind of failure. requests puts the server's
    reason phrase in an HTTPError's message, and a few other errors quote what
    the server sent."""
    response = getattr(error, "response", None)
    if response is not None:
        return f"HTTP {response.status_code}"
    return type(error).__name__


def gather_probes(session, archive_url, timeout):
    """Probe every place in the table; return (probes, found_hex_digest)."""
    archive_url = canonical_url(archive_url)
    archive_name = archive_url.rpartition("/")[2]
    probes = []
    found = None
    for url, kind, usable in probe_targets(archive_url):
        entry = {"url": url, "kind": kind}
        try:
            resp = session.get(url, timeout=timeout)
            entry["status"] = resp.status_code
            body = resp.text if resp.status_code == 200 else ""
        except requests.RequestException:
            # A probe that could not be made is recorded as 0 (the schema's value
            # for "no reply"); it is not a fetch failure, since a distribution
            # that publishes nothing here is the normal case.
            entry["status"] = 0
            body = ""
        probes.append(entry)
        if found is None and usable and body:
            found = digest_from_listing(body, archive_name)
    return probes, found


def download(session, url, dest, timeout):
    """Fetch url into dest; return (hex_sha256, size_bytes). Write-once.

    The hash is computed on the bytes as they arrive, so the recorded digest is
    of what was received rather than of a file re-read afterwards.
    """
    existing = None
    if dest.exists():
        h = hashlib.sha256()
        with open(dest, "rb") as fh:
            for chunk in iter(lambda: fh.read(CHUNK), b""):
                h.update(chunk)
        existing = h.hexdigest()

    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    size = 0
    try:
        with session.get(url, stream=True, timeout=timeout) as resp:
            resp.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=CHUNK):
                    fh.write(chunk)
                    h.update(chunk)
                    size += len(chunk)
    except requests.RequestException as e:
        tmp.unlink(missing_ok=True)
        fail(f"fetch failed: {url} ({failure_kind(e)})")
    digest = h.hexdigest()

    if existing is not None:
        tmp.unlink(missing_ok=True)
        if existing != digest:
            fail(
                f"{dest} exists but differs from {url} (write-once; not "
                f"overwriting): recorded sha256:{existing}, fetched sha256:{digest}",
                code=3,
            )
        return existing, dest.stat().st_size
    tmp.replace(dest)
    return digest, size


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fetch_source.py",
                                 description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, help="the run directory")
    ap.add_argument("--purl", required=True, help="what to fetch")
    ap.add_argument("--container-digest", required=True,
                    help="the ID of the toolchain image the orchestrator checked with preflight.py")
    ap.add_argument("--expected-digest",
                    help="expected SHA-256 from the run's verification-spec "
                         "(ALGO:HEX or bare hex)")
    ap.add_argument("--allow-origin", action="append", default=[], metavar="HOST",
                    help="an approved fetch origin, from local-policy (repeatable; "
                         "the orchestrator reads local-policy, this script never does)")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                    help=f"per-request timeout in seconds (default {DEFAULT_TIMEOUT})")
    ap.add_argument("--out", required=True, help="output source-fetch.json")
    args = ap.parse_args(argv)

    run_dir = Path(args.run)
    if not run_dir.is_dir():
        fail(f"not a run directory: {run_dir}")

    url, route = resolve_route(args.purl)
    origin = urllib.parse.urlparse(url).hostname or ""
    if args.allow_origin and origin not in args.allow_origin:
        fail(
            f"{origin} is not in the approved fetch origins "
            f"({', '.join(args.allow_origin)}): refusing to fetch {url}"
        )

    # Run-supplied expectations first; they are the most explicit statement of
    # what this run is meant to receive. Two of them that disagree mean the run
    # itself is inconsistent, so stop rather than picking one.
    spec_digest = (normalize_digest(args.expected_digest, "--expected-digest")
                   if args.expected_digest else None)
    purl_digest = sha256_from_purl(args.purl)
    if spec_digest and purl_digest and spec_digest != purl_digest:
        fail(
            "the verification-spec and the PURL checksum disagree "
            f"(spec sha256:{spec_digest}, purl sha256:{purl_digest})"
        )
    expected = None
    if spec_digest:
        expected = (spec_digest, "verification-spec")
    elif purl_digest:
        expected = (purl_digest, "purl-checksum")

    with requests.Session() as session:
        session.headers["User-Agent"] = "utadoli-fetch"

        # Probe only when nothing was supplied. The distribution's own files are
        # the weakest of the three sources, and a probe that could only turn up a
        # signature changes no decision here: this container has no OpenPGP tool,
        # so the strength cannot rise above what the digest already gives.
        probes = None
        if expected is None:
            probes, found = gather_probes(session, url, args.timeout)
            if found:
                expected = (found, "distribution")

        downloads_dir = run_dir / "downloads"
        downloads_dir.mkdir(parents=True, exist_ok=True)
        archive_name = Path(urllib.parse.urlparse(url).path).name
        if not archive_name:
            fail(f"cannot name a file from {url}")
        dest = downloads_dir / archive_name
        digest, size = download(session, url, dest, args.timeout)

    fetch = {
        "purl": args.purl,
        "fetched_from": {"url": url, "route": route},
        "archive": {
            "path": f"downloads/{archive_name}",
            "content_hash": f"sha256:{digest}",
            "size_bytes": size,
        },
    }
    if expected is not None:
        value, source = expected
        fetch["expected_digest"] = {
            "value": f"sha256:{value}",
            "source": source,
            "matched": value == digest,
        }
    if probes is not None:
        fetch["probes"] = probes
    fetch["environment"] = {
        "container_digest": args.container_digest,
        "hostname": socket.gethostname(),
        "os_release": pretty_name(),
        "fetch_tool": f"requests {requests.__version__}",
    }
    fetch["allow_list"] = {"present": bool(args.allow_origin), "origin": origin}

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema_version": SCHEMA_VERSION, "fetches": [fetch]}
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")

    # A digest that was available and did not match is a failed fetch, not a weak
    # one -- but the record is written first, so the failure is on the record too.
    if expected is not None and not fetch["expected_digest"]["matched"]:
        fail(
            f"digest mismatch for {url}: expected sha256:{expected[0]} "
            f"({expected[1]}), fetched sha256:{digest}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
