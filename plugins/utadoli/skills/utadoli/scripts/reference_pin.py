# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Read the pin of the reference data that has releases (references/reference-data-pin.txt).

One reader for the fetch scripts, so the tag they fetch and the commit they
expect come from one declaration. Standard library only.
"""

from pathlib import Path

# Counted off this script's place, which stays inside the shipped set.
PIN_FILE = Path(__file__).resolve().parents[1] / "references" / "reference-data-pin.txt"


def read_pins(path=PIN_FILE):
    """Return {name: (tag, commit)} from the pin file."""
    pins = {}
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 3:
            raise ValueError(f"{path}:{n}: want '<name> <tag> <commit>', got {line!r}")
        name, tag, commit = parts
        if name in pins:
            raise ValueError(f"{path}:{n}: {name} pinned twice")
        pins[name] = (tag, commit)
    return pins


def pinned(name, path=PIN_FILE):
    """Return (tag, commit) for one pinned name, or raise KeyError."""
    pins = read_pins(path)
    if name not in pins:
        raise KeyError(f"{name} is not pinned in {path}")
    return pins[name]
