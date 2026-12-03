#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print what the upstream reader's check recorded, for a reader that was moved
to the background: the state, the counts and, when one passed, the marker that
puts the passed excerpts on the person's screen.

When the reader runs in the foreground, the result hook (`hooks/reader_result.py`)
replaces the Agent tool's result with this. When Claude Code moves the reader
to the background, the hook sees only the launch, and the reader's end comes
later in a notification no hook replaces. **What that notification carries is
not relied on**: in auto mode it says only that no report was delivered, and
the reader's own last message -- the closing line its exit hook had it end
with -- is not shown (checked on Claude Code 2.1.334). So the orchestrator runs
this when the notification comes, whatever it says, and gets the same words the
hook gives in the foreground.

**The record is tied by the agent, and by nothing the reader said.** `--agent`
is the notification's task id, which is the reader's agent id, written by the
harness; the record is the one the reader's exit hook wrote for that agent
(`excerpt_check.record_of_agent`). `--reader` and `--run` are what the
orchestrator gave the reader, and the record must hold both: a record of that
agent under another request id, or in another run, is not this answer.

**Nothing of upstream is printed.** The record holds no quotation (each is kept
as a hash and a length), and the reading the reader may have written is in a
place the entry hook guards; this names neither. The passed excerpts reach the
person through the marker, which the display hook expands on their screen only.

CLI:
  reader_verdict.py --run <run-dir> --reader <request id> --agent <task id>

Exit 0 = printed the record's verdict; 3 = no record of that agent for that
request in that run (printed what to tell the person; nothing can be shown);
2 = usage error, or the run is not a run of a working tree. Stdlib only,
read-only.
"""
import argparse
import os
import sys
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parents[2] / "hooks"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HOOKS))
from excerpt_check import REQUEST, record_of_agent, run_of  # noqa: E402
from reader_result import AGENT_ID, NO_RECORD, said_of_record  # noqa: E402
from upstream_places import workspace_of  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", required=True)
    parser.add_argument("--reader", required=True,
                        help="the request id given to the reader")
    parser.add_argument("--agent", required=True,
                        help="the notification's task id (the agent's id)")
    args = parser.parse_args(argv)
    if not REQUEST.match(args.reader) or not AGENT_ID.match(args.agent):
        print("reader_verdict: --reader takes the request id given to the "
              "reader (lower-case letters, digits, hyphens) and --agent the "
              "notification's task id", file=sys.stderr)
        return 2
    workspace = workspace_of(args.run)
    run = run_of(args.run, workspace) if workspace else None
    if run is None:
        print(f"reader_verdict: {args.run} is not a run of a working tree",
              file=sys.stderr)
        return 2
    record, path = record_of_agent(workspace, args.agent)
    if (record is None or path.parent.parent.resolve() != run
            or record.get("request") != args.reader):
        print(NO_RECORD)
        return 3
    print("\n".join(said_of_record(record, path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
