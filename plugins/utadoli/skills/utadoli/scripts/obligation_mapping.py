#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The run-up's obligation-mapping check: writing its report, and reading it back
as a precondition of stage 1.

Before a run starts, the orchestrator fetches the obligation database and checks
it against the mapping tables the plugin ships -- once for the obligation atoms
(``check_atom_actions.py``) and once for the attributes hanging under them
(``check_attribute_actions.py``). If the result were only spoken on screen and
written into the run's notes, skipping either would cost nothing: stage 1 would
start either way. The **attribute** half is the expensive one to skip: an
attribute with no row changes no action at all, so the obligation carrying it
reads lighter than it is and nobody is asked.

This module is what makes the check unskippable. Each check writes a
report here; stage 1's precondition refuses to start until both reports exist
**for this run's database and for the tables this plugin currently ships**.

**The verdict is not what is being enforced -- having looked is.** A failing
check does not stop the run: an uncovered atom falls to ``manual-review``, so the
direction is safe, and the tables must not be edited mid-run anyway
(``references/gates.md``). What stops the run is entering stage 1 without having
looked at all.

**Why the reports sit beside the run rather than inside it.** The check runs
before the coordinate is resolved, so there is no run directory yet to write into
(the orchestrator's ``_runup`` rule). The answers are package-independent -- the
same database against the same tables gives the same answer for every package --
which is what makes one shared directory right rather than a per-run one.
Freshness is carried by the recorded versions instead of by the location: a
report made against a different database version, or against tables that have
changed since, does not satisfy the precondition. That is also what stops the
previous run's leftover report from waving the next one through.

Standard library only.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_path  # noqa: E402
from manifest import RUNS_ROOT  # noqa: E402

WORK_DIR = ".work"

# The two halves of the check, and the report each one leaves. Keyed by the name
# the checking tool goes by, so a reader who has the tool in hand can find its
# report without a second lookup.
REPORTS = {
    "atom-actions": "obligation-mapping-atoms.json",
    "attribute-actions": "obligation-mapping-attributes.json",
}

# The reserved single segment the run-up writes under. A coordinate is always
# four segments (host/name/version/label), so the two cannot collide.
RUNUP = "_runup"

# What each half is checked against, relative to the plugin root: the table, and
# the module that reads it and applies it. The module is in the list because a
# change there -- how an atom is reduced to its words, how a rule matches --
# changes the answer just as a change to the table does. The transform is not:
# it reads the same table through the same module and holds no copy of its own.
_ASSESSMENT = "skills/utadoli-assessment"
_RULES_MODULE = f"{_ASSESSMENT}/scripts/obligation_rules.py"
CHECK_INPUTS = {
    "atom-actions": {
        "table": f"{_ASSESSMENT}/references/atom-actions.md",
        "rules": _RULES_MODULE,
    },
    "attribute-actions": {
        "table": f"{_ASSESSMENT}/references/attribute-actions.md",
        "rules": _RULES_MODULE,
    },
}


def plugin_root():
    """The plugin directory holding the skills. ``scripts/`` -> skill -> ``skills/``
    -> plugin, the same walk ``validate.py`` uses for ``schemas/v1``."""
    return Path(__file__).resolve().parents[3]


def work_dir(run):
    """The work directory holding this run, or None when it is not under one.

    Walked up by name rather than counted by level, because a package name may
    itself hold a slash (``place_in_run._work_dir``, same rule). None is a real
    answer here and not a soft one: a run outside the workspace layout has no
    place where a run-up report could be, so the precondition says so rather than
    looking somewhere else.

    The runs root counts only where it sits directly under ``.work/``: its name
    ``runs`` is a plain word, and a coordinate may hold a segment of that name
    (a package called ``runs``), which must not be taken for the root.
    """
    for parent in Path(run).resolve().parents:
        if parent.name == RUNS_ROOT and parent.parent.name == WORK_DIR:
            return parent.parent
    return None


def runup_dir(work):
    return Path(work) / "stage-meta" / RUNUP


def db_timestamp(db_dir):
    """The pinned OSLOC version, taken from the database's own ``pin.json``.

    None when the pin is missing or unreadable. The directory name is a
    *formatting* of the same instant (``20260727T150600Z``), while the manifest
    records the timestamp itself (``2026-07-27T15:06:00+0000``), so deriving it
    from the name would put a second spelling into circulation and make the
    comparison a string-format question.
    """
    pin = Path(db_dir) / "pin.json"
    try:
        return json.loads(pin.read_text(encoding="utf-8")).get("timestamp")
    except (OSError, ValueError):
        return None


def input_hashes(check, root=None):
    """The content hash of each thing this half of the check reads, keyed by
    role. A path that does not exist is recorded as None rather than skipped, so
    the report shows what was looked for."""
    root = Path(root) if root else plugin_root()
    out = {}
    for role, rel in CHECK_INPUTS[check].items():
        p = root / rel
        out[role] = {"path": rel,
                     "content_hash": hash_path(p) if p.is_file() else None}
    return out


def write_report(path, check, verdict, db_dir, counts, problems, root=None):
    """Write one obligation-mapping report.

    ``verdict`` is ``consistent`` or ``not-consistent`` and is recorded rather
    than enforced (see the module docstring). ``problems`` is capped in the
    report at 200 lines: the report is evidence that the check ran and against
    what, not a second copy of its output, which the person has already read on
    screen.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "check": check,
        "verdict": verdict,
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "obligation_db": {
            "path": str(db_dir),
            "osloc_timestamp": db_timestamp(db_dir),
        },
        "inputs": input_hashes(check, root=root),
        "counts": counts,
        "problems": list(problems)[:200],
    }
    if len(problems) > 200:
        doc["problems_truncated"] = len(problems) - 200
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def read_report(work, check):
    """The report for one half of the check, or None when it is absent or will
    not parse. An unreadable report is treated as an absent one: the precondition
    then says the check has to run, which is the safe direction and the one a
    person can act on."""
    p = runup_dir(work) / REPORTS[check]
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def gaps(run, doc, root=None):
    """The unmet halves of stage 1's obligation-mapping precondition.

    ``doc`` is the parsed manifest. Returns a list of sentences, empty when both
    checks have been run against this run's database and this plugin's current
    tables.
    """
    out = []
    work = work_dir(run)
    if work is None:
        return [f"the obligation-mapping check writes its report beside the run, "
                f"under <work>/stage-meta/{RUNUP}/, and this run does not sit "
                f"under a {WORK_DIR}/{RUNS_ROOT}/ directory, so there is nowhere to look"]

    pinned = (doc.get("toolchain") or {}).get("versions", {}).get("osloc_timestamp")
    if not pinned:
        return ["the run has not recorded which obligation database it is bound "
                "to (toolchain.versions.osloc_timestamp), so a mapping check "
                "cannot be tied to it -- record the fetch script's versions block "
                "with 'manifest.py add-versions' first"]

    for check in sorted(REPORTS):
        cmd = ("scripts/check_atom_actions.py" if check == "atom-actions"
               else "scripts/check_attribute_actions.py")
        rep = read_report(work, check)
        if rep is None:
            out.append(
                f"the {check} mapping check has not been run for this run "
                f"(no {REPORTS[check]} under <work>/stage-meta/{RUNUP}/) -- "
                f"run {cmd} with --out and start the stage again")
            continue
        recorded_db = (rep.get("obligation_db") or {}).get("osloc_timestamp")
        if recorded_db != pinned:
            out.append(
                f"the {check} mapping check on record was run against obligation "
                f"database {recorded_db!r}, and this run is bound to {pinned!r} "
                f"-- re-run {cmd} against the database this run uses")
        for role, expected in input_hashes(check, root=root).items():
            recorded = (rep.get("inputs") or {}).get(role) or {}
            if recorded.get("content_hash") != expected["content_hash"]:
                out.append(
                    f"the {check} mapping check on record was run against a "
                    f"different {role} ({expected['path']}) than the one this "
                    f"plugin now ships -- re-run {cmd}")
    return out
