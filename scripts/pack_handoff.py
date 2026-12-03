#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Pack what a user receives: the catalog and the shipped set, with checksums.

**The image does not travel**: whoever runs the pipeline builds it from the recipe in the shipped set
(``containers/``), and preflight.py checks that it carries the pinned versions.
So a handoff is the skill alone, and this tool packs it:

  the skill   the catalog (``.claude-plugin/``) and the shipped set
              (``plugins/utadoli/``), as one tar whose single top
              level is ``utadoli-<version>/``. Unpacked, that
              directory is a marketplace a runtime can add as it stands.
  the sums    ``SHA256SUMS``, in the form ``sha256sum -c`` reads.

The image is not packed here, because handing someone the image is handing them every third-party
binary inside it, which carries obligations of its own.

**The version is read, never typed, and lives in one place.** ``plugin.json``
holds it and the catalog entry does not. Claude Code lets the
manifest's value win over the entry's without a warning, so a release that
bumped one and not the other would install as one version while reporting the
other. A catalog entry that declares a version stops the pack before anything
is written. The tar name carries the version.

Where the output goes: ``~/utadoli-handoff/`` by default, outside
the repository -- the same reasoning that puts ``prepare_workspace.py``'s output
at ``~/utadoli-runs``.

CLI: ``pack_handoff.py [--dest DIR] [--source DIR]``
  --dest        where the files land (default: ~/utadoli-handoff)
  --source      the repository root to pack from (default: this script's parent)
Exit: 0 packed; 2 usage / no version in plugin.json / a version in the catalog.

Interpreter: standard library only.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

# The two things a handoff carries on the skill side (the second is *the*
# shipped set; the first is the catalog that points at it, which the
# set does not contain and a runtime needs in order to install it).
_CATALOG_REL = Path(".claude-plugin")
_PLUGIN_REL = Path("plugins") / "utadoli"
_NAME = "utadoli"

_SUMS = "SHA256SUMS"
_READ_SIZE = 4 << 20  # 4 MiB


def fail(message, code=2):
    print(f"pack_handoff: {message}", file=sys.stderr)
    return code


def read_version(source):
    """The version from plugin.json, or None when it cannot be the only one.

    Claude Code installs a plugin under its resolved version and only offers an
    update when that value changes. When both plugin.json and the catalog entry
    set a version, the manifest wins without a warning, and Claude Code's own
    guidance is not to set both. So the version lives in plugin.json
    alone, and a catalog entry that declares one is refused here: once packed,
    a handoff that reports one version and runs another cannot be fixed.
    """
    manifest = source / _PLUGIN_REL / ".claude-plugin" / "plugin.json"
    catalog = source / _CATALOG_REL / "marketplace.json"
    for path in (manifest, catalog):
        if not path.is_file():
            print(f"pack_handoff: missing in the source tree: {path}", file=sys.stderr)
            return None
    plugin_version = json.loads(manifest.read_text(encoding="utf-8")).get("version")
    entries = json.loads(catalog.read_text(encoding="utf-8")).get("plugins", [])
    named = [e for e in entries if e.get("name") == _NAME]
    if len(named) != 1:
        print(f"pack_handoff: the catalog lists {len(named)} plugins named {_NAME}; "
              f"expected exactly one", file=sys.stderr)
        return None
    if not plugin_version:
        print(f"pack_handoff: {manifest} declares no version", file=sys.stderr)
        return None
    if "version" in named[0]:
        print(f"pack_handoff: the catalog entry declares a version "
              f"({named[0]['version']!r}) and plugin.json says {plugin_version!r}. "
              f"Remove the version from {catalog}: plugin.json carries it, and "
              f"Claude Code uses plugin.json's value without a warning when both "
              f"are set.", file=sys.stderr)
        return None
    return plugin_version


def _drop_caches(info):
    """Leave compiled bytecode behind, the way prepare_workspace.py does."""
    parts = Path(info.name).parts
    if "__pycache__" in parts or info.name.endswith(".pyc"):
        return None
    return info


def pack_skill(source, dest, version):
    """Write the skill-side tar and return its path.

    One top-level directory, named for the version: unpacked, it is a marketplace
    that can be added where it lands, with no step that asks the recipient to
    arrange files themselves.
    """
    top = f"{_NAME}-{version}"
    out = dest / f"{top}.tar.gz"
    with tarfile.open(out, "w:gz") as tf:
        for rel in (_CATALOG_REL, _PLUGIN_REL):
            tf.add(source / rel, arcname=f"{top}/{rel.as_posix()}", filter=_drop_caches)
    return out


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_READ_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sums(dest, paths):
    """Write SHA256SUMS in the form ``sha256sum -c`` reads, and return its path.

    Names only, no directories: the recipient runs the check in the directory the
    files arrived in, wherever that turns out to be.
    """
    out = dest / _SUMS
    out.write_text("".join(f"{sha256_of(p)}  {p.name}\n" for p in paths),
                   encoding="utf-8")
    return out


def uncommitted_in_handoff(source):
    """How many packed files differ from HEAD, or None when git cannot answer.

    Said, not refused: a handoff cut from a tree with pending edits is a real
    thing to want (trying something on another machine), and it is the caller's
    call. What it costs is traceability in the other direction: an installed set
    records the version and the script-set hash but no commit -- there is none
    beside it to read -- so if what was packed matches no
    committed state, nothing afterwards leads from what a recipient ran back to
    what the repository held.
    """
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "--",
                        str(_CATALOG_REL), str(_PLUGIN_REL)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return len([line for line in r.stdout.splitlines() if line.strip()])


def receiving_steps(version, skill_tar):
    """The lines a recipient follows, printed so the sender can pass them on."""
    top = f"{_NAME}-{version}"
    lines = [
        "",
        f"Packed version {version}. What the recipient does, in order:",
        "",
        f"  sha256sum -c {_SUMS}",
        f"  tar -xzf {skill_tar.name}",
        "",
        "Then, in Claude Code, from the directory holding that unpacked directory:",
        "",
        f"  /plugin marketplace add ./{top}",
        f"  /plugin install {_NAME}@{_NAME}",
        "",
        f"Or, without installing: stand in the working tree, put {top}/ beside the",
        "run data, and hand the orchestrator SKILL.md's path. The run then uses",
        "the same set, but no hook runs: treat it as unguarded",
        f"({top}/plugins/{_NAME}/README.md, 'Where the guardrails apply').",
        "",
        "The tool image is built on the recipient's machine the first time a run",
        "prepares its environment (preflight.py --build; containers/README.md,",
        "'Building the image'). It needs the network and takes a while.",
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pack_handoff.py")
    ap.add_argument("--dest", default="~/utadoli-handoff",
                    help="where the files land (default: ~/utadoli-handoff)")
    ap.add_argument("--source", help="repository root to pack from (default: this script's parent)")
    args = ap.parse_args(argv)

    source = Path(args.source).expanduser().resolve() if args.source \
        else Path(__file__).resolve().parent.parent
    dest = Path(args.dest).expanduser().resolve()

    version = read_version(source)
    if version is None:
        return 2

    dest.mkdir(parents=True, exist_ok=True)
    pending = uncommitted_in_handoff(source)
    if pending:
        print(f"pack_handoff: {pending} packed file(s) are not committed, so what this "
              f"handoff carries matches no recorded state. A run started from it records "
              f"the version and the script-set hash but no commit, so afterwards there is "
              f"no way back from what a recipient ran to what the repository held. Commit, "
              f"then pack again.", file=sys.stderr)

    skill_tar = pack_skill(source, dest, version)
    print(f"pack_handoff: wrote {skill_tar.name} "
          f"({skill_tar.stat().st_size // 1024} KiB)", file=sys.stderr)
    sums = write_sums(dest, [skill_tar])
    print(f"pack_handoff: wrote {sums.name} in {dest}", file=sys.stderr)
    print(receiving_steps(version, skill_tar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
