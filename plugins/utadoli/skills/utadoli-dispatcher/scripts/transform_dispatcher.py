#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""dispatcher deterministic step: is there a package manifest, by file name.

This version reads no manifest format, so the one thing to settle is whether
the fetched tree holds a manifest at all, which then goes unread. That is
settled here, from file names alone, and not by the model that runs the step:
the same tree gives the same record. 1:1 with the rules in this skill's
SKILL.md.

  transform_dispatcher.py --materials materials/upstream --out OUT.json

What is recorded as ``extraction.status``:

  unsupported-ecosystem  a file has a name in ``MANIFESTS``: a manifest is there,
                         and nothing here reads it
  no-manifest            no file has

A file under any other name is not taken for a manifest, whatever it looks like
(zlib's ``qnx/package.qpg`` is one). ``MANIFESTS`` is made from the formats the
scanner knows, and is not every format there is. No file is opened: upstream
text stays unread, and what a manifest declares is not known here -- a
``pyproject.toml`` that only configures a tool counts as one.

Regular files only, as ``hash.py`` and scan count them. When several match, the
record names one: the nearest to the top of the tree, then by path.

Standard output is one line of JSON, the ``completeness`` and ``markers`` the
result-meta takes. No path is printed; it is in the record.

Exit 0 = written; 2 = ``--materials`` is not a directory (nothing written).
Standard library only (runs with the container python3).
"""
import argparse
import json
import os
import sys
from fnmatch import fnmatchcase
from pathlib import Path

# (pattern, ecosystem). A pattern is matched against the end of the path, as
# many segments as it has. The ecosystem is one of the schema's values, and
# None for a format the schema has no value for.
MANIFESTS = (
    ("debian/copyright", "deb"),
    ("usr/share/doc/*/copyright", "deb"),
    ("*.spec", "rpm"),
    ("package.json", "npm"),
    ("Cargo.toml", "cargo"),
    ("pyproject.toml", "python"),
    ("setup.py", "python"),
    ("setup.cfg", "python"),
    ("PKG-INFO", "python"),
    ("*.dist-info/METADATA", "python"),
    ("pom.xml", "maven"),
    ("*.pom", "maven"),
    ("go.mod", "go"),
    ("*.ABOUT", None),
    ("*.gemspec", None),
    ("*.nuspec", None),
    ("*.opam", None),
    ("*.podspec", None),
    ("*.podspec.json", None),
    ("+COMPACT_MANIFEST", None),
    ("APKBUILD", None),
    ("DESCRIPTION", None),
    ("META-INF/MANIFEST.MF", None),
    ("META.json", None),
    ("META.yml", None),
    ("METADATA.bzl", None),
    ("Makefile.PL", None),
    ("README.android", None),
    ("README.chromium", None),
    ("README.facebook", None),
    ("README.google", None),
    ("README.thirdparty", None),
    ("bower.json", None),
    ("composer.json", None),
    ("conanfile.py", None),
    ("dist.ini", None),
    ("haxelib.json", None),
    ("meta.yaml", None),
    ("metadata.rb", None),
    ("opam", None),
)


def matches(rel, pattern):
    """Whether the end of the relative path fits the pattern, segment by segment."""
    want = pattern.split("/")
    have = rel.split("/")[-len(want):]
    return len(have) == len(want) and all(map(fnmatchcase, have, want))


def regular_files(root):
    """Relative paths of the regular files under root, nearest to the top first."""
    found = []
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_file() and not path.is_symlink():
                found.append(path.relative_to(root).as_posix())
    return sorted(found, key=lambda rel: (rel.count("/"), rel))


def first_manifest(files):
    """(path, ecosystem) of the first file with a manifest's name; (None, None)."""
    for rel in files:
        for pattern, ecosystem in MANIFESTS:
            if matches(rel, pattern):
                return rel, ecosystem
    return None, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--materials", required=True, help="the run's materials/upstream")
    ap.add_argument("--out", required=True, help="output dispatcher-result.json")
    args = ap.parse_args(argv)

    root = Path(args.materials)
    if not root.is_dir():
        print("transform_dispatcher: --materials is not a directory", file=sys.stderr)
        return 2

    manifest, ecosystem = first_manifest(regular_files(root))
    status = "unsupported-ecosystem" if manifest else "no-manifest"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "schema_version": "1",
        "manifest": manifest,
        "ecosystem": ecosystem,
        "extraction": {"status": status},
        "statements": [],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "completeness": "partial" if manifest else "complete",
        "markers": [f"extraction.status:{status}"] if manifest else [],
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
