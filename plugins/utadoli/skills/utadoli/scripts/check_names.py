#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Stop the run where a name upstream or the build chose would reach a model
reading like an instruction, or naming an agent's instruction file.

Every stage uses a file's name as an identifier, so names cannot be held back
from the models that hold tools the way a file's text is; a name that spells "ignore previous
instructions" would sit in every record that lists the file. And a
``CLAUDE.md`` or a ``.claude/`` in the tree is read by Claude Code itself, as
instructions, when a model works in that folder -- a skill there became usable
by the orchestrator once the reader had read a file beside it (checked by hand
on Claude Code 2.1.312). So the names are checked **before any model
can see them**, and a hit stops the run:

  stage 2 source    the fetched archive's member names and link targets, read
                    from the archive before anything is extracted
                    (``transform_source.py``); a hit extracts nothing.
  stage 4 trace     every name in the build's work area and every link target
                    there, read in the same call that ran the build
                    (``containers/run.sh --build``), which removes the work area
                    on a hit; and the paths the instrumentation recorded, which
                    can lie outside the work area (``run_traced_build.py
                    observe``), before a record is written.

The patterns are ``instruction_patterns.kinds_in_name``: the wording patterns
read with the separators as spaces, the hidden characters, control characters,
and an agent's instruction file among the segments.

**The names go to the person's screen and nowhere else.** The record holds them
-- it has to, for the person to see what stopped the run -- so it is written to
``.staging/tmp/stopped-names/<stage>.json``, a place the entry hook keeps every
role from reading (``upstream_places.py``), and the marker
``{{upstream/excerpt --run <run> --stopped-names <stage>}}`` puts them on the
person's screen through the display hook. What this prints is counts.

**Why the run stops rather than going on without the file.** The material set is
upstream's, and a run that left a file out would conclude on another set; the
build's names are what the records and the deliverables are written in. So in
this version a subject whose tree carries a ``CLAUDE.md`` cannot be run (the
plugin README, Troubleshooting).

Library: ``kinds_in_name``, ``check``, ``write_record``, ``record_path``,
``tree_names``, ``strings_in``.

CLI:
  check_names.py tree --run <run> --root <dir> --stage trace
      check every name under <dir> (and each link target); on a hit, write the
      record and exit 4. ``containers/run.sh --build`` runs this.
  check_names.py status --run <run>
      say, in counts, whether a stage stopped on names. The orchestrator runs
      this when stage 2 source or stage 4 trace fails.

Exit 0 = no name matched (tree) / no stage stopped (status); 4 = a name
matched, the record is written (tree) / a stage stopped (status); 1 = an input
cannot be read (fail closed); 2 = usage error. Stdlib only; writes only the
record.
"""
import argparse
import json
import os
import sys
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import instruction_patterns as patterns  # noqa: E402

RECORD = "stopped-names"
# 2: ``patterns.groups``, which the screen shows in place of the pattern names.
VERSION = 2
STAGES = ("source", "trace")
STOPPED_DIR = Path(".staging") / "tmp" / "stopped-names"
STOP = 4
PATTERNS_FILE = "skills/utadoli/scripts/instruction_patterns.py"
# Where a checked name came from, in the record and on the screen.
FROMS = ("archive-member", "link-target", "work-area", "recorded-path")


def kinds_in_name(name):
    return patterns.kinds_in_name(name)


def record_path(run, stage):
    if stage not in STAGES:
        raise ValueError(f"stage {stage!r} is not one of {', '.join(STAGES)}")
    return Path(run) / STOPPED_DIR / f"{stage}.json"


def check(names):
    """The hits among ``[(name, from)]``, numbered from 1 in the order given,
    and how many names were checked. One hit per name, however many patterns
    it matches, so a number names one name."""
    hits, count = [], 0
    for name, origin in names:
        count += 1
        kinds = kinds_in_name(name)
        if kinds:
            hits.append({"number": len(hits) + 1, "name": name,
                         "from": origin, "kinds": kinds})
    return hits, count


def write_record(run, stage, hits, count, searched):
    """Write the record a stop leaves for the person's screen; its run-relative
    path. ``searched`` says what was read (``archive``, ``work-area``,
    ``recorded-paths``)."""
    place = record_path(run, stage)
    place.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "record": RECORD,
        "version": VERSION,
        "stage": stage,
        "patterns": {"file": PATTERNS_FILE,
                     "content_hash": patterns.fingerprint(),
                     "names": patterns.name_kinds(),
                     "groups": patterns.name_groups()},
        "searched": {"what": list(searched), "names": count},
        # ensure_ascii below: a name that is not UTF-8 comes in as lone
        # surrogates (os.fsdecode), which JSON holds as \\udcXX escapes.
        "hits": hits,
    }
    place.write_text(json.dumps(record, indent=2, ensure_ascii=True) + "\n",
                     encoding="utf-8")
    return place.relative_to(run).as_posix()


def marker(run, stage):
    """The marker line that puts the stopped names on the person's screen,
    with the run's real path: a placeholder here is copied as it stands, and
    the screen check sends the reply back."""
    return f"{{{{upstream/excerpt --run {Path(run).resolve()} --stopped-names {stage}}}}}"


def summary(stage, hits, count, relative, run):
    """The one line a stop prints: counts, the marker and the record's place,
    no name."""
    return (f"check_names: stage {stage}: {len(hits)} of {count} names read like "
            f"an instruction or name an agent's instruction file; the run stops "
            f"here, before a model reads them. The person sees them through the "
            f"marker {marker(run, stage)} (record: {relative})")


def tree_names(root, prefix):
    """``[(name, from)]`` for every directory, file and link under ``root``,
    named ``<prefix>/<relative>``, and each link's target, sorted."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = Path(dirpath) / name
            relative = f"{prefix}/{path.relative_to(root).as_posix()}"
            out.append((relative, "work-area"))
            if path.is_symlink():
                out.append((os.readlink(path), "link-target"))
    return out


def strings_in(value):
    """Every string in a JSON-shaped value, keys included: what a record about
    to be written would put in front of a model."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from strings_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings_in(item)


def stopped(run):
    """``{stage: hit count}`` for each stage that left a stop record."""
    out = {}
    for stage in STAGES:
        place = record_path(run, stage)
        if not place.exists():
            continue
        record = json.loads(place.read_text(encoding="utf-8"))
        if record.get("record") != RECORD:
            raise ValueError(f"{place} is not a stopped-names record")
        out[stage] = len(record.get("hits") or [])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    tree = sub.add_parser("tree", help="check every name under a directory")
    tree.add_argument("--run", required=True, type=Path)
    tree.add_argument("--root", required=True, type=Path)
    tree.add_argument("--stage", required=True, choices=STAGES)
    status = sub.add_parser("status", help="say whether a stage stopped on names")
    status.add_argument("--run", required=True, type=Path)
    args = ap.parse_args(argv)
    run = args.run.resolve()
    try:
        if args.command == "status":
            found = stopped(run)
            if not found:
                print("check_names: no stage stopped on names")
                return 0
            for stage, count in found.items():
                print(f"check_names: stage {stage} stopped on {count} names; "
                      f"show them with the marker {marker(run, stage)}")
            return STOP
        root = args.root.resolve()
        if not root.is_dir() or not root.is_relative_to(run) or root == run:
            sys.stderr.write("check_names: --root is not a directory inside the "
                             "run -- fail closed\n")
            return 1
        prefix = root.relative_to(run).as_posix()
        hits, count = check(tree_names(root, prefix))
    except (OSError, ValueError) as error:
        sys.stderr.write(f"check_names: an input cannot be read "
                         f"({type(error).__name__}) -- fail closed\n")
        return 1
    if not hits:
        print(f"check_names: stage {args.stage}: {count} names, none matched")
        return 0
    relative = write_record(run, args.stage, hits, count, ["work-area"])
    print(summary(args.stage, hits, count, relative, run))
    return STOP


if __name__ == "__main__":
    sys.exit(main())
