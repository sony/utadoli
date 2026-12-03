#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Whether each distribution unit's conclusion and its files' conclusions hold
the same licenses, both ways -- the one rule, for two places.

Stage 8 assessment emits obligations from the units' conclusions only. Stage 7
conclusion composes a unit's value from the detections before the person answers
the file cells, so the person's answers can leave the unit wrong in two ways:

- ``gaps``: a file built into ``libz.so.1`` is answered with a license the
  detections did not carry (the scanner read Zlib, the person read
  BSD-3-Clause). That license is left out of every obligation unless the unit's
  conclusion is answered again.
- ``extras``: a file is answered away from a license the scanner read in it
  (the scanner read GPL-2.0-only, the person read Zlib), and no other file
  built into the unit is answered with it. The unit still carries it, so stage
  8 would emit obligations of a license no file carries.

Two places ask the same question, and both call the functions here so they
cannot drift apart:

- ``apply_conclusion_overrides.py``, as it assembles the final at the stage 7
  gate. A gap or an extra there is asked again inside the gate (exit 6),
  because the person is still in front of it and both answers -- the file's and
  the unit's -- can still change.
- ``check_run_consistency.py`` invariant I21, over the finalized record. One
  there means the gate let it through, which is the tool's fault.

A part of a file's expression with a top-level OR is held when the unit holds
it whole or holds one of its sides: the unit elects, and a file keeps its
choice. Entries that concluded nothing, another package's code
(``origin: build-environment``) and entries whose unit has no cell are skipped
and counted.

``extras`` asks only about a license some file of the unit was *detected* with.
A unit's composed value is made of its files' detections and nothing else, so
that is every license the tool put there; a license a person typed into the
unit themselves (one the trace could not tie to a file, say) is theirs to keep,
and is not asked about. A unit license counts as carried by a file when they
match whole, by one side of an OR, or by the license before a WITH, so that a
file answered ``GPL-2.0-or-later WITH Autoconf-exception-2.0`` carries the
unit's ``GPL-2.0-or-later``. A file whose answer is unconcluded carries every
license it was detected with (nobody has said otherwise). A resolution_view
entry with no file cell (a file with no scan record) stands in with the
unit's own value, so it carries nothing either way and is counted.

Standard library only. Importable; no CLI.
"""
from license_text_source import decompose, split_top

UNCONCLUDED = (None, "", "NOASSERTION", "NONE")


def _strip_parens(part):
    while part.startswith("(") and part.endswith(")"):
        part = part[1:-1].strip()
    return part


def held(unit_concluded, part):
    """Whether ``part`` (one AND-part of a file's expression) is in the unit's."""
    have = set(decompose(unit_concluded or ""))
    sides = [_strip_parens(s) for s in split_top(part, "OR")]
    return part in have or any(s in have for s in sides)


def gaps(conclusion):
    """Every license a unit's file concluded that the unit's conclusion leaves out.

    Reads ``conclusion["units"]`` and ``conclusion["resolution_view"]`` (the
    shape of ``conclusion-result.json``). Returns ``(found, counts)``:
    ``found`` is one dict per (entry, missing part) --
    ``unit``, ``unit_concluded``, ``path``, ``content_hash``,
    ``file_concluded``, ``missing`` -- in resolution_view order; ``counts`` has
    ``compared``, ``unconcluded``, ``elsewhere``, ``no_unit`` and ``units``.
    """
    units = {u.get("unit"): u for u in conclusion.get("units", []) if u.get("unit")}
    found = []
    counts = {"compared": 0, "unconcluded": 0, "elsewhere": 0, "no_unit": 0,
              "units": len(units)}
    for e in conclusion.get("resolution_view", []):
        concluded = e.get("concluded")
        if concluded in UNCONCLUDED:
            counts["unconcluded"] += 1
            continue
        if e.get("origin") == "build-environment":
            counts["elsewhere"] += 1
            continue
        unit = units.get(e.get("unit"))
        if unit is None:
            counts["no_unit"] += 1
            continue
        counts["compared"] += 1
        for part in decompose(concluded):
            if held(unit.get("concluded"), part):
                continue
            found.append({
                "unit": e.get("unit"),
                "unit_concluded": unit.get("concluded"),
                "path": e.get("path"),
                "content_hash": e.get("content_hash"),
                "file_concluded": concluded,
                "missing": part,
            })
    return found, counts


def _forms(part):
    """The spellings one AND-part matches by: whole, each OR side, and each of
    those with what follows a top-level WITH taken off."""
    out = set()
    for s in [part] + [_strip_parens(x) for x in split_top(part, "OR")]:
        out.add(s)
        out.add(_strip_parens(split_top(s, "WITH")[0]) if s else s)
    out.discard("")
    return out


def _forms_of(expr):
    out = set()
    for part in decompose(expr or ""):
        out |= _forms(part)
    return out


def _detected(cell):
    """Every license the scanner read in the file, from its detection evidence."""
    out = set()
    for ev in cell.get("evidence") or []:
        if ev.get("kind") == "detection" and ev.get("expression"):
            out |= _forms_of(ev["expression"])
    return out


def extras(conclusion):
    """Every license a unit's conclusion carries from a detection that no file
    built into it is answered with.

    Reads ``conclusion["units"]``, ``conclusion["files"]`` (their ``evidence``)
    and ``conclusion["resolution_view"]``. Returns ``(found, counts)``:
    ``found`` is one dict per (unit, extra part, file the scanner read it in) --
    ``unit``, ``unit_concluded``, ``path``, ``content_hash``,
    ``file_concluded``, ``extra`` -- by unit, then by the unit's parts, then in
    resolution_view order; ``counts`` has
    ``units``, ``compared`` (units whose files were compared), ``no_files``
    (units with no file cell in the view), ``stand_ins`` (entries with no file
    cell), ``elsewhere`` and ``no_unit``.
    """
    units = {u.get("unit"): u for u in conclusion.get("units", []) if u.get("unit")}
    cells = {c.get("content_hash"): c for c in conclusion.get("files", [])
             if c.get("content_hash")}
    counts = {"units": len(units), "compared": 0, "no_files": 0, "stand_ins": 0,
              "elsewhere": 0, "no_unit": 0}
    entries = {}  # unit -> [(entry, cell)], in resolution_view order
    for e in conclusion.get("resolution_view", []):
        if e.get("origin") == "build-environment":
            counts["elsewhere"] += 1
            continue
        if e.get("unit") not in units:
            counts["no_unit"] += 1
            continue
        cell = cells.get(e.get("content_hash"))
        if cell is None:
            counts["stand_ins"] += 1
            continue
        entries.setdefault(e.get("unit"), []).append((e, cell))

    found = []
    for name, unit in units.items():
        mine = entries.get(name)
        if not mine:
            counts["no_files"] += 1
            continue
        counts["compared"] += 1
        carried = set()
        for e, cell in mine:
            concluded = e.get("concluded")
            if concluded in UNCONCLUDED:
                carried |= _detected(cell)
            else:
                carried |= _forms_of(concluded)
        for part in decompose(unit.get("concluded") or ""):
            forms = _forms(part)
            if forms & carried:
                continue
            for e, cell in mine:
                if forms & _detected(cell):
                    found.append({
                        "unit": name,
                        "unit_concluded": unit.get("concluded"),
                        "path": e.get("path"),
                        "content_hash": e.get("content_hash"),
                        "file_concluded": e.get("concluded"),
                        "extra": part,
                    })
    return found, counts
