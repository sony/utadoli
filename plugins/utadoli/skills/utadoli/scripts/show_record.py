#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print a record that mixes upstream text with the run's own values, with the
upstream text left out.

The records in `upstream_places.MIXED_RECORDS` hold both: scan's result carries
the copyright lines the scanner copied and the text it matched, interpretation's
carries them forward, the dispatcher's carries a declaration as written, and
report's two -- its plan and its record -- carry the holders it will print. Every stage after scan reads one of
them, and the orchestrator reads them at the gates. Upstream text is kept away
from both (the subagent is handed a result with the fields that carry upstream
text taken out), and the set's hook stops them
opening these files directly -- **so this is how they are read.**

**A string is printed only when its field is listed as shown.** Every other
string -- the fields listed as hidden, and any field the table has not
classified -- is replaced by a stand-in that gives its length and the start of
its content hash:

    "holder": "<hidden: upstream text, 16 chars, sha256:4f1c0d2e9a7b>"

The hash lets two values be compared (the same holder in two files) without
either being read. Numbers, booleans and nulls are printed as they are: they
carry no text.

**Only those records, and only where the run keeps them.** A file of the
same name inside the material tree is upstream's, whatever it is called, and
this refuses it, as it refuses any other file -- otherwise this would be a way
round the hook, which lets every role run it.

**Report's plan is printed without the options that cannot be chosen.** A
row's option whose `selectable` is false is one no screen offers, so it is
left out here as well: what the orchestrator does not see, it does not tell
the person about, and a person told of a file they cannot choose only asks
what that file is and what they may choose instead.

`--where path=<value>` keeps, in every list, only the items whose `path` is that
value -- one file's findings out of hundreds -- and `--field` prints one part of
the record (`--field units`). Both select; neither changes what is hidden.

CLI:
  show_record.py <record> [--field <dotted.path>] [--where path=<value>]

Exit 0 = printed; 1 = the file cannot be read or is not JSON; 2 = usage error,
or the file is not one of those records where a run keeps them. Stdlib only,
read-only.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upstream_places import (MIXED_RECORDS, classify, is_shown,  # noqa: E402
                             mixed_record_kind, workspace_of)


def stand_in(value):
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
    return f"<hidden: upstream text, {len(value)} chars, sha256:{digest}>"


def redact(kind, node, field="$"):
    if isinstance(node, dict):
        return {key: redact(kind, value, f"{field}.{key}") for key, value in node.items()}
    if isinstance(node, list):
        return [redact(kind, item, field + "[]") for item in node]
    if isinstance(node, str):
        return node if is_shown(kind, field) else stand_in(node)
    return node


# The record whose options that cannot be chosen are left out (above).
PLAN = "report-plan.json"


def choosable_only(plan):
    """The plan with each row's options that cannot be chosen taken out."""
    rows = plan.get("rows") if isinstance(plan, dict) else None
    if not isinstance(rows, list):
        return plan
    kept = []
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("options"), list):
            row = {**row, "options": [option for option in row["options"]
                                      if not (isinstance(option, dict)
                                              and option.get("selectable") is False)]}
        kept.append(row)
    return {**plan, "rows": kept}


def keep_where(node, key, value):
    if isinstance(node, dict):
        return {k: keep_where(v, key, value) for k, v in node.items()}
    if isinstance(node, list):
        if any(isinstance(item, dict) and key in item for item in node):
            node = [item for item in node
                    if not isinstance(item, dict) or item.get(key) == value]
        return [keep_where(item, key, value) for item in node]
    return node


def pick(node, dotted):
    for part in dotted.split("."):
        if isinstance(node, list) and part.isdigit():
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise KeyError(part)
    return node


def refuse(message):
    print(f"show_record: {message}", file=sys.stderr)
    sys.exit(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("record")
    parser.add_argument("--field")
    parser.add_argument("--where", help="path=<value>")
    args = parser.parse_args()

    path = Path(args.record).resolve()
    kind = mixed_record_kind(path)
    if kind is None:
        refuse(f"{args.record} is not one of the records this prints "
               f"({', '.join(sorted(MIXED_RECORDS))}); read any other run file "
               "with the Read tool")
    # The working tree is found from the path as given: the run's data sits in
    # it, and a `.work` linked to another disk resolves away from it.
    root = workspace_of(Path(args.record).absolute().parent)
    if root is None or classify(path, root) != f"record:{kind}":
        refuse(f"{args.record} is not where a run keeps its {kind} -- a file of "
               "that name inside the material tree or the deliverables is "
               "upstream's own")

    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"show_record: cannot read {args.record}: {type(e).__name__}",
              file=sys.stderr)
        return 1

    if kind == PLAN:
        record = choosable_only(record)
    shown = redact(kind, record)
    if args.where:
        key, sep, value = args.where.partition("=")
        if not sep or key != "path":
            refuse("--where takes path=<value>")
        shown = keep_where(shown, key, value)
    if args.field:
        try:
            shown = pick(shown, args.field)
        except (KeyError, IndexError) as e:
            refuse(f"--field {args.field}: no such part ({e})")
    print(json.dumps(shown, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
