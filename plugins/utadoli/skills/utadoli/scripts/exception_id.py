#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The one place an exception id is spelled, and the one rule it is spelled by.

An exception id is the key a person's disposition is re-applied by across
re-runs, so an id that moves between runs drops that decision
silently. This file is where every stage builds one and where every stage
reads one back.

**One rule, for all six stages: ``<stage>:<location>:<kind>``.**

    scope           scope:<location>:<kind>
    source          source:downloads[<purl>].verification:<kind>
    interpretation  interpretation:file_findings[<path>].licenses:<kind>
                    interpretation:declarations[<path>]:<kind>
    aggregation     aggregation:declared_vs_detected[<scope>|<expr>|<path>]:<kind>
    conclusion      conclusion:files[<relpath>]:<reason>
                    conclusion:files[<relpath>|<expression>]:conflict-cross-source
                    conclusion:units[<name>]:<reason>
                    conclusion:package:<reason>
    verification    verification:checks[<target>]:<family>/<kind>

Three rules decide every one of those, and nothing else does:

- **The stage name comes first, then the location, then the kind**, joined with
  colons. A reader of the ledger can tell which stage raised an exception from
  the id alone.
- **The location addresses content, never a position in a list.**
  ``file_findings[<path>]``, not ``file_findings[3]``; ``downloads[<purl>]``,
  not ``downloads[0]``. Inserting one entry would renumber the rest and every
  disposition below it would stop matching.
- **Every part that distinguishes one match from another is in the id.**
  aggregation's carries the scope, the expression *and* the path, because one
  expression detected in ten files is ten exceptions; conclusion's conflict
  carries the dissenting expression for the same reason.

**Why one rule and not one per stage.** Per-stage shapes let one decision be
spelled two ways:

- an id with no stage name gets one added when it is copied into the ledger, so
  the same human decision ends up under two keys, one in the ledger and one on
  the check.
- a cell and the exception carried from it can be spelled differently, which is
  the same two-key shape.

A single rule removes the room. Under it, a cell and the exception carried from
it are the same string, which is what they are.

Importable: the functions below. No CLI -- this file is a spelling, not a tool.
Standard library only (runs with the container python3).
"""
import re

#: The six stages that raise exceptions. Every id begins with one of these.
STAGES = ("scope", "source", "interpretation", "aggregation",
          "conclusion", "verification")


def _joined(stage, location, kind):
    """``<stage>:<location>:<kind>`` -- the one rule."""
    if stage not in STAGES:
        raise ValueError(f"not a stage that raises exceptions: {stage!r}")
    return f"{stage}:{location}:{kind}"


# --------------------------------------------------------------------------
# stage 1 scope


def scope(location, kind):
    """A declaration-versus-build finding carried as an exception.

    ``check_declared_vs_built.py`` raises these. The stage part is always
    ``scope`` -- every finding is about the declaration, whichever file it was
    compared against.
    """
    return _joined("scope", location, kind)


# --------------------------------------------------------------------------
# stage 2 source


def source(location, kind):
    """A fetch whose verification is weaker than a checksum.

    A failed or unverifiable fetch fails closed rather than becoming an
    exception, so in practice the kind is ``best-effort`` (source SKILL.md,
    Auto-advance gate).
    """
    return _joined("source", location, kind)


def source_download_location(purl):
    """``downloads[<purl>].verification`` -- addressed by the package URL.

    The PURL is what the result file's download entry carries as its identity,
    and it does not move when another download is added. The entry's index
    (``downloads[0]``) would move, which the location rule forbids.
    """
    return f"downloads[{purl}].verification"


# --------------------------------------------------------------------------
# stage 5 interpretation


def interpretation(location, kind):
    """A marker, a declaration conflict, a role mismatch or a degraded trace.

    The kinds are the ambiguities interpretation's gate carries forward
    (interpretation SKILL.md, Gate).
    """
    return _joined("interpretation", location, kind)


def interpretation_file_location(path, field="licenses"):
    """``file_findings[<path>].<field>`` -- addressed by path, never by index."""
    return f"file_findings[{path}].{field}"


def interpretation_declaration_location(path):
    """``declarations[<path>]`` -- the self-declaration taken from that file."""
    return f"declarations[{path}]"


# --------------------------------------------------------------------------
# stage 6 aggregation


def aggregation(location, kind):
    """One exception per match, not per folded entry."""
    return _joined("aggregation", location, kind)


def aggregation_location(scope_kind, scope_target, expression, path):
    """``declared_vs_detected[<scope>|<expr>|<path>]`` -- all three parts.

    A scope with a target writes ``scope_kind:scope_target`` (``unit:libz.so.1``)
    in the first field; a scope without one writes the kind alone (``package``).
    """
    field = f"{scope_kind}:{scope_target}" if scope_target else (scope_kind or "")
    return f"declared_vs_detected[{field}|{expression or ''}|{path or ''}]"


def is_aggregation_declared_vs_detected(candidate):
    """Whether an id is one of aggregation's ``declared_vs_detected`` exceptions.

    Aggregation carries more than those -- a degraded unit and an adapter gap
    come from the same stage -- and only the ``declared_vs_detected`` ones can
    be re-derived from the artifact, so I12 compares on that subset. Knowing
    which prefix says so is knowing the spelling, which is why the test lives
    here rather than at the place that filters.
    """
    return (isinstance(candidate, str)
            and candidate.startswith("aggregation:declared_vs_detected["))


# --------------------------------------------------------------------------
# stage 7 conclusion


def conclusion_file_location(relpath, expression=None):
    """``files[<relpath>]``, or ``files[<relpath>|<expression>]`` for a conflict.

    ``relpath`` is the path seen from the package, the way the conclusion result
    addresses its own cells. A cross-source conflict carries one exception per
    dissenting expression, so the expression joins the location -- the same
    shape aggregation uses when one expression is detected in several files.
    """
    return (f"files[{relpath}|{expression}]" if expression is not None
            else f"files[{relpath}]")


def conclusion_unit_location(name):
    """``units[<name>]`` -- the distribution unit the cell is about."""
    return f"units[{name}]"


def conclusion_file(relpath, reason):
    """A file cell, and the exception carried from it: they are one string."""
    return _joined("conclusion", conclusion_file_location(relpath), reason)


def conclusion_conflict(relpath, expression):
    """One carried cross-source conflict, named by its dissenting expression."""
    return _joined("conclusion",
                   conclusion_file_location(relpath, expression),
                   "conflict-cross-source")


def conclusion_unit(name, reason):
    """A unit cell: ``conclusion:units[<name>]:<reason>``.

    The reason is the cell's ``machine_reason_code`` (``composed-from-files``,
    ``or-needs-election``). Without it, two unit cells with different reasons
    would share one id.
    """
    return _joined("conclusion", conclusion_unit_location(name), reason)


def conclusion_package(reason):
    """The package cell: ``conclusion:package:<reason>``."""
    return _joined("conclusion", "package", reason)


_CONCLUSION_FILE = re.compile(r"^conclusion:files\[(?P<rel>[^|\]]*)")


def conclusion_file_rel(cell_id):
    """The ``<relpath>`` back out of a conclusion file cell id.

    Built here as well as spelled here, so the two cannot drift apart.
    """
    found = _CONCLUSION_FILE.match(cell_id)
    if not found:
        raise ValueError(f"not a conclusion file cell id: {cell_id!r}")
    return found.group("rel")


# --------------------------------------------------------------------------
# stage 10 verification


def verification(family, kind, target):
    """A check, and the exception carried from it when it stays needs-review.

    ``target`` is the unit the check is about, or ``package``; ``family/kind``
    is what sort of check it is.
    """
    return _joined("verification", f"checks[{target}]", f"{family}/{kind}")
