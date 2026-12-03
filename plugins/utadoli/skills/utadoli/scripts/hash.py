#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Deterministic content hashing for the utadoli pipeline.

The canonical content hash is SHA-256. The output form is
always ``sha256:<hex>`` so it round-trips through the schemas' ``contentHash``.

- A file hashes to the SHA-256 of its bytes.
- A directory hashes to an order-independent *tree hash*: list the regular
  files recursively (relative to the directory), sort by relative path, build
  one ``<relpath>:<sha256hex>`` line per file, join them, and SHA-256 the whole.
  Sorting makes the result independent of filesystem walk order, so the same
  tree always hashes the same.
- That folding rule is ``hash_entries_hex``, which takes the (name, hex) pairs
  directly. A directory reaches it by walking the disk; a set of hashes already
  recorded elsewhere -- the transform scripts in a run's provenance -- reaches it
  from the record. One definition, so the two cannot drift apart.

Importable: ``hash_path(path) -> "sha256:<hex>"``, ``hash_file_hex(path)`` and
``hash_entries_hex(entries)``.
CLI: ``hash.py <path>``  -- prints the hash, exit 0; errors to stderr, exit 2.

Standard library only (runs with the system python3 in the container).
"""
import hashlib
import os
import sys
from pathlib import Path

_CHUNK = 1024 * 1024


def hash_file_hex(path):
    """SHA-256 of a file's bytes, as a hex string (no ``sha256:`` prefix)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_entries_hex(entries):
    """Fold (name, hex-hash) pairs into one hex hash, independent of their order.

    Sort by name, build one ``<name>:<hex>`` line each, join them, SHA-256 the
    result. Callers pass either a sequence of pairs or a dict's ``.items()``.
    """
    entries = sorted(entries, key=lambda e: e[0])
    blob = "".join(f"{name}:{h}\n" for name, h in entries)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def hash_tree_hex(root):
    """Order-independent tree hash of a directory, as a hex string."""
    root = Path(root)
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            fp = Path(dirpath) / name
            # Hash regular files only; skip symlinks and special files so the
            # result is reproducible and never follows a link out of the tree.
            if fp.is_symlink() or not fp.is_file():
                continue
            rel = fp.relative_to(root).as_posix()
            entries.append((rel, hash_file_hex(fp)))
    return hash_entries_hex(entries)


def hash_path(path):
    """Return ``sha256:<hex>`` for a file or a directory tree."""
    p = Path(path)
    if p.is_dir():
        return "sha256:" + hash_tree_hex(p)
    if p.is_file():
        return "sha256:" + hash_file_hex(p)
    raise FileNotFoundError(f"not a file or directory: {path}")


def main(argv):
    if len(argv) != 2:
        print("usage: hash.py <path>", file=sys.stderr)
        return 2
    try:
        print(hash_path(argv[1]))
        return 0
    except Exception as e:  # noqa: BLE001 - report any failure on the CLI
        print(f"hash: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
