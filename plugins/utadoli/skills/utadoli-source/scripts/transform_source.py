#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""source (stage 2) deterministic transform: lay out materials, assemble the record.

The stage's deterministic half: extract the retained archive into
``materials/upstream/`` and assemble ``source-result.json`` out of two inputs that
both live in the run -- the fetch observation (``source-fetch.json``) and the
extracted tree. Nothing here reaches outside the run, so the record can be
rebuilt later from the run alone. 1:1 with the rules in this skill's SKILL.md
("The acquisition record, field by field").

What is left to the person is passed in, and nothing else:
``--independent-anchor`` is the one sentence of ``verification.details`` that does
not follow from the fetch (where an independent corroboration might live does not
follow from the PURL), and ``--key-trust established`` is the only way a run
claims ``signature-verified``. The other three labels of ``details`` are written
here from the observation, which is what makes two runs record the same facts the
same way.

The re-run pass (``--incorporate-captured``) folds trace's captured files into
``materials/build-generated/``. Every path the index carries is incorporated, not
just one: the captured store is content-addressed, so one stored file can stand
for a file the build placed at several paths, and a path left out is never walked
by scan. The index field is read as a string or as a list: a single path is
written as a string, several as a list.

Extraction uses the standard library's data filter, which refuses absolute paths
and paths that climb out of the destination -- the traversal check is the
extractor's, not a hand-written one (Python 3.12+).

An existing ``materials/upstream/<name>`` is left alone rather than re-extracted:
the run is write-once, the archive it came from is itself write-once
(fetch_source.py), and the tree hash is recomputed here every time, so a tree
that was tampered with changes the hash this record carries and the downstream
checks see it.

**The archive's names are checked before anything is extracted**
(``check_names.py``): a member name or a link target that reads like an
instruction, or a ``CLAUDE.md``/``AGENTS.md``/``.claude`` among a
name's segments, stops the stage with exit 4 and extracts nothing. Once a tree
is extracted, its names are one ``ls`` away from a model; read from the archive
here, they reach none. The names go to ``.staging/tmp/stopped-names/source.json``
for the person's screen; what this prints is counts.

CLI: transform_source.py --run RUN_DIR --fetch source-fetch.json \\
         --independent-anchor TEXT [--key-trust established] \\
         [--incorporate-captured] [--work-area-root build] --out OUT.json
Exit: 0 ok; 2 usage or input failure (fail closed); 3 a destination exists with
different content; 4 a name in the archive stopped the run (nothing extracted).

Interpreter: standard library only (the container system python3).
"""
import argparse
import json
import os
import shutil
import sys
import tarfile
from collections import Counter
from pathlib import Path

# hash.py and exception_id.py live in the orchestrator skill's scripts/
# (shared helpers); from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
from hash import hash_file_hex, hash_path  # noqa: E402
import exception_id  # noqa: E402  (the one place an exception id is spelled)
import check_names  # noqa: E402  (names checked before a model can read them)

SCHEMA_VERSION = "1"

#: The verification strength this stage's gate carries forward (SKILL.md,
#: Auto-advance gate). A failed or unverifiable fetch, and a failed integrity
#: reconciliation, fail closed instead -- a stopped run raises no exception.
WEAK_VERIFICATION = "best-effort"

# How each expected-digest source reads in the Means sentence.
EXPECTED_SOURCE_TEXT = {
    "purl-checksum": "the PURL's checksum qualifier",
    "verification-spec": "the run's verification-spec",
    "distribution": "the distribution's own published digest",
}


def fail(message, code=2):
    print(f"transform_source: {message}", file=sys.stderr)
    sys.exit(code)


def count_tree(root):
    """(regular files, symlinks) under root -- what the Means sentence reports."""
    files = 0
    links = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_symlink():
                links += 1
            elif path.is_file():
                files += 1
    return files, links


def top_level_name(archive_path):
    """The single top-level directory inside the archive, or None.

    Almost every source archive unpacks into one directory named after the
    release, and that name is what ``materials/upstream/<name>`` becomes. An
    archive that spreads its files across the root has no such name, and the
    caller falls back to the archive's own basename.
    """
    try:
        with tarfile.open(archive_path, "r:*") as tar:
            tops = {Path(member.name).parts[0] for member in tar.getmembers()
                    if member.name not in (".", "./")}
    except (tarfile.TarError, OSError) as e:
        fail(f"cannot read {archive_path} as a tar archive ({e})")
    if len(tops) == 1:
        only = next(iter(tops))
        if only not in ("", "/"):
            return only
    return None


def archive_names(archive_path):
    """``[(name, from)]`` for every member of the archive and every link target
    in it, as the archive spells them -- what the extracted tree would be named,
    read before anything is extracted."""
    out = []
    try:
        with tarfile.open(archive_path, "r:*") as tar:
            for member in tar.getmembers():
                out.append((member.name, "archive-member"))
                if member.issym() or member.islnk():
                    out.append((member.linkname, "link-target"))
    except (tarfile.TarError, OSError) as e:
        fail(f"cannot read {archive_path} as a tar archive ({type(e).__name__})")
    return out


def stop_on_names(run_dir, archives):
    """Stop before extracting when a name in the archives reads like an
    instruction or names an agent's instruction file (``check_names.py``). Once
    extracted, every name is one ``ls`` away from a model, so this is the last
    point where a name can be checked before one reads it. The names go to a
    record the entry hook keeps every role from reading; this prints counts."""
    names = [pair for archive in archives for pair in archive_names(archive)]
    hits, count = check_names.check(names)
    if not hits:
        return
    relative = check_names.write_record(run_dir, "source", hits, count,
                                        ["archive"])
    print(check_names.summary("source", hits, count, relative, run_dir),
          file=sys.stderr)
    sys.exit(check_names.STOP)


def extract(archive_path, dest_parent, name, top):
    """Extract archive_path into dest_parent/name, or leave an existing tree.

    Returns the destination path. When the archive holds a single top-level
    directory, that directory *is* the destination; otherwise the members are
    unpacked under a directory named for the archive. ``top`` is that top-level
    name (or None), passed in so the archive is opened once.
    """
    dest = dest_parent / name
    if dest.exists():
        return dest
    dest_parent.mkdir(parents=True, exist_ok=True)
    target = dest_parent if top == name else dest
    try:
        with tarfile.open(archive_path, "r:*") as tar:
            tar.extractall(path=target, filter="data")
    except (tarfile.TarError, OSError, ValueError) as e:
        # A member with an absolute path or one climbing out of the destination
        # arrives here, refused by the data filter rather than by our own check.
        fail(f"cannot extract {archive_path} into {target} ({e})")
    if not dest.is_dir():
        fail(f"extraction produced no directory at {dest}")
    return dest


def summarize_probes(probes):
    """One sentence about the places looked at, or None when none were.

    The enumeration is folded into a single sentence with one representative URL
    rather than the whole list: labels alone do not make a wall of text readable
    (SKILL.md). Because the counts come from the record, the number stated and
    the number probed cannot drift apart.
    """
    if probes is None:
        return None
    if not probes:
        return "No candidate location for a digest or a signature resolved."
    kinds = Counter(probe.get("kind", "unspecified") for probe in probes)
    kind_text = ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))
    statuses = Counter(probe["status"] for probe in probes)
    if len(statuses) == 1:
        code = next(iter(statuses))
        status_text = f"all {code}" + (" (no reply)" if code == 0 else "")
    else:
        status_text = ", ".join(
            f"{code} ({count})" + (" no reply" if code == 0 else "")
            for code, count in sorted(statuses.items())
        )
        status_text = f"statuses {status_text}"
    return (f"Probed {len(probes)} places for a digest or a signature "
            f"({kind_text}); {status_text} (e.g. {probes[0]['url']}).")


def means_label(fetch, tree_hash, file_count, symlink_count):
    archive = fetch["archive"]
    env = fetch["environment"]
    files = f"{file_count} regular file" + ("s" if file_count != 1 else "")
    links = ("no symlinks" if symlink_count == 0
             else f"{symlink_count} symlink" + ("s" if symlink_count != 1 else ""))
    text = (
        f"The hashes were computed inside the pinned toolchain container "
        f"(digest {env['container_digest']}, verified by the orchestrator with "
        f"preflight.py): the fetched archive is {archive['content_hash']} "
        f"({archive['size_bytes']} bytes) and the extracted tree is {tree_hash} "
        f"over {files}, {links}. The evidence that this ran in the container, "
        f"taken in the same invocation as the fetch, is hostname {env['hostname']} "
        f"with /etc/os-release PRETTY_NAME=\"{env['os_release']}\" "
        f"({env['fetch_tool']})."
    )
    expected = fetch.get("expected_digest")
    if expected and expected.get("matched"):
        source = EXPECTED_SOURCE_TEXT.get(expected["source"], expected["source"])
        text += (f" The fetched bytes match the expected digest "
                 f"{expected['value']}, taken from {source}.")
    else:
        text += (" With no expected digest to compare against, the computed hash "
                 "records what arrived rather than confirming it.")
    return text


def limits_label(fetch, key_trust):
    parts = []
    if not fetch.get("expected_digest"):
        parts.append(
            "Nothing upstream-declared existed to check the bytes against -- "
            "neither the run's verification-spec nor the PURL carried a digest -- "
            "which is why the strength is best-effort rather than checksum-verified."
        )
    probe_text = summarize_probes(fetch.get("probes"))
    if probe_text:
        parts.append(probe_text)
    signature = fetch.get("signature")
    if signature is None:
        parts.append(
            "No signature was verified in this run, so no signing key trust "
            "applies to the record."
        )
    elif key_trust == "established":
        parts.append(
            "A signature was verified and the person established the signing key's "
            "trust for this run."
        )
    else:
        parts.append(
            "A signature was found, but the signing key's trust is not established "
            "in this run, so it does not raise the strength."
        )
    return " ".join(parts)


def degradation_label(fetch):
    allow = fetch["allow_list"]
    probes = fetch.get("probes")
    requests_text = ("the download alone" if not probes
                     else f"the download and {len(probes)} probes")
    if allow["present"]:
        return (f"The fetch was confined to the approved origin {allow['origin']}; "
                f"every request ({requests_text}) went there.")
    return (f"This run has no fetch allow-list (no local-policy), so the fetch "
            f"degraded to the PURL default origin. Every request "
            f"({requests_text}) went to that origin ({allow['origin']}).")


def carried_exceptions(downloads):
    """The exceptions this stage carries forward, derived from its own output.

    One kind reaches the next manual-approval gate: a fetch whose verification
    is weaker than a checksum (SKILL.md, Auto-advance gate). Everything else
    this stage can go wrong at fails closed, and a stopped run carries nothing.

    Deriving the id here rather than leaving the orchestrator to compose one by
    eye is what keeps a person's disposition re-applying across re-runs; the
    spelling lives in the orchestrator's ``exception_id.py``.

    **The reference points at the material, not at this file.** A carried
    exception names ``path`` plus ``content_hash``, and a transform cannot hash
    the output it is still writing. The material tree is also the thing whose
    provenance is unproven, which is what the person is being asked about --
    the same choice conclusion makes when it points a carried cell at the file
    the cell is about.
    """
    carried = []
    for entry in downloads:
        if (entry.get("verification") or {}).get("method") != WEAK_VERIFICATION:
            continue
        location = entry.get("location") or {}
        carried.append({"ref": {
            "path": location.get("path"),
            "content_hash": location.get("content_hash"),
            "id": exception_id.source(
                exception_id.source_download_location(entry.get("purl")),
                WEAK_VERIFICATION),
        }})
    return carried


def verification_method(fetch, key_trust):
    """The honest strength, derived from the observation (SKILL.md).

    A verified signature counts only when the person established the key's trust;
    a matched digest counts on its own; anything else is best-effort.
    """
    signature = fetch.get("signature")
    if signature and signature.get("verified") and key_trust == "established":
        return "signature-verified"
    expected = fetch.get("expected_digest")
    if expected and expected.get("matched"):
        return "checksum-verified"
    return "best-effort"


def build_details(fetch, key_trust, anchor, tree_hash, file_count, symlink_count):
    """The four labelled parts, in fixed order, separated by newlines."""
    # The person's sentence is folded onto one line: the four parts are read apart
    # by their newlines, so a newline inside one of them would split a label.
    return "\n".join([
        "Means: " + means_label(fetch, tree_hash, file_count, symlink_count),
        "Limits: " + limits_label(fetch, key_trust),
        "Independent anchor: " + " ".join(anchor.split()),
        "Degradation: " + degradation_label(fetch),
    ])


def original_paths(metadata):
    """The captured file's build-work-area paths, as a list.

    Read as a string or a list: the captured index writes a single path as a
    string, and several paths for one stored file as a list.
    """
    value = metadata.get("original_path")
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    return []


def incorporate_captured(run_dir, work_area_root):
    """Fold captured files into materials/build-generated/; return the paths.

    An incorporated file keeps its path relative to the build work area, so the
    work-area root is stripped and the rest is preserved under the partition
    (SKILL.md). A path that does not start with that root is refused rather than
    placed somewhere plausible.
    """
    captured_dir = run_dir / "captured"
    if not captured_dir.is_dir():
        fail(f"no captured/ directory in {run_dir}: nothing to incorporate")
    partition = run_dir / "materials" / "build-generated"
    incorporated = []
    for meta_path in sorted(captured_dir.glob("*/metadata.json")):
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        stored = meta_path.parent / "file"
        if not stored.is_file():
            fail(f"captured entry without a file: {meta_path.parent}")
        recorded = metadata.get("content_hash", "")
        actual = "sha256:" + hash_file_hex(stored)
        if recorded != actual:
            fail(f"{stored} hashes as {actual}, recorded as {recorded}")
        paths = original_paths(metadata)
        if not paths:
            fail(f"captured entry has no original_path: {meta_path}")
        for original in paths:
            parts = Path(original).parts
            if not parts or parts[0] != work_area_root:
                fail(
                    f"captured original_path {original} does not start with the "
                    f"build work area root {work_area_root!r}; pass "
                    "--work-area-root to name the root this build used"
                )
            relative = Path(*parts[1:])
            dest = partition / relative
            if dest.exists():
                if "sha256:" + hash_file_hex(dest) != actual:
                    fail(f"{dest} exists with different content (write-once; not "
                         "overwriting)", code=3)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(stored, dest)
            incorporated.append(str(dest.relative_to(run_dir)))
    return sorted(incorporated)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="transform_source.py",
                                 description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, help="the run directory")
    ap.add_argument("--fetch", required=True,
                    help="the fetch observation (source-fetch.json)")
    ap.add_argument("--independent-anchor", required=True,
                    help="the person's Independent anchor sentence; when nothing "
                         "is obtainable, say that in one sentence")
    ap.add_argument("--key-trust", choices=["established", "not-established"],
                    default="not-established",
                    help="established only when this run has grounds for trusting "
                         "the signing key (default: not-established)")
    ap.add_argument("--incorporate-captured", action="store_true",
                    help="the re-run pass: fold captured files into "
                         "materials/build-generated/")
    ap.add_argument("--work-area-root", default="build",
                    help="the build work area's directory name, stripped from a "
                         "captured original_path (default: build)")
    ap.add_argument("--out", required=True, help="output source-result.json")
    args = ap.parse_args(argv)

    run_dir = Path(args.run)
    if not run_dir.is_dir():
        fail(f"not a run directory: {run_dir}")
    observation = json.loads(Path(args.fetch).read_text(encoding="utf-8"))
    fetches = observation.get("fetches") or []
    if not fetches:
        fail(f"{args.fetch} records no fetch")

    archives = []
    for fetch in fetches:
        archive_path = run_dir / fetch["archive"]["path"]
        if not archive_path.is_file():
            fail(f"the recorded archive is missing: {archive_path}")
        recorded = fetch["archive"]["content_hash"]
        actual = "sha256:" + hash_file_hex(archive_path)
        if recorded != actual:
            fail(f"{archive_path} hashes as {actual}, recorded as {recorded}")
        archives.append(archive_path)
    stop_on_names(run_dir, archives)

    downloads = []
    for fetch, archive_path in zip(fetches, archives):
        top = top_level_name(archive_path)
        name = top or archive_path.name.split(".tar")[0]
        dest = extract(archive_path, run_dir / "materials" / "upstream", name, top)
        tree_hash = hash_path(dest)
        file_count, symlink_count = count_tree(dest)

        entry = {
            "purl": fetch["purl"],
            "fetched_from": dict(fetch["fetched_from"]),
            "verification": {
                "method": verification_method(fetch, args.key_trust),
                "details": build_details(fetch, args.key_trust,
                                         args.independent_anchor, tree_hash,
                                         file_count, symlink_count),
            },
            "location": {
                "path": str(dest.relative_to(run_dir)),
                "content_hash": tree_hash,
            },
            "archive": {
                "path": fetch["archive"]["path"],
                "content_hash": fetch["archive"]["content_hash"],
            },
        }
        if fetch.get("upstream_source"):
            entry["upstream_source"] = dict(fetch["upstream_source"])
        downloads.append(entry)

    incorporated = (incorporate_captured(run_dir, args.work_area_root)
                    if args.incorporate_captured else [])

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema_version": SCHEMA_VERSION, "downloads": downloads,
           "carried_exceptions": carried_exceptions(downloads)}
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")

    # The incorporation itself is not recorded in source-result.json (SKILL.md:
    # downloads[] records acquisition); the paths are printed so the orchestrator
    # can put them in the ledger entry's produced.
    print(json.dumps({
        "out": str(out),
        "materials": [entry["location"]["path"] for entry in downloads],
        "incorporated": incorporated,
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
