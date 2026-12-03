#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check that a reply saying it ran a tool or searched for a word did so first.

A sentence in the past tense about the run's own act ("I ran validate.py and it
printed valid", "I searched for `by`") is read as done, and the person goes on
on the strength of it (``references/gates.md``, Say it is done once it is). A
sentence like that written before the call -- or about a call a subagent made
and the run never saw -- tells the person something nobody checked.

So two kinds of sentence in this turn's text are held against the calls the
run itself made before the sentence, in the same session:

  **A tool named with what it did.** A sentence naming a script (``<name>.py``,
  ``<name>.sh``) or ``sha256sum``, together with the run's own act on it ("I
  ran", "I checked", "I verified", "I validated", "I re-ran", "I hashed") or
  with its output in the past tense ("printed", "returned", "reported",
  "exited", "came back", "passed", "exit 0"), needs a Bash call before it whose
  command names that tool. A subagent's prompt naming the tool is not a run of
  it.

  **A word said to have been searched for.** A sentence saying the run
  searched or grepped for a quoted word needs a call before it (Bash, Grep)
  whose input holds that word, case aside.

A sentence that gives the result as someone else's -- "the subagent reports",
"according to the reader" -- is not the run's claim and is not held; that is
also one of the two ways out the finding names.

A third kind is held against the turn's own screen rather than a call:

  **A later check said to cover a file report made** (only with
  ``--later-checks``, which the exit hook passes until stage 9 report is
  recorded: stage 10 itself says what it checked). A sentence outside any
  block naming stage 10 verification (or the final or signing gate) with a
  check in the present or future tense ("checks", "compares", "will verify",
  "is checked again") and a deliverable (an SBOM, the attribution file, the
  license texts, the binary, the two documents, "the deliverables", "these
  files") needs the block ``render_deliverable_checks.py`` prints, in this
  turn or an earlier one of the session (stage 9 puts one screen up per
  reply, so the block is often a turn back). A sentence that says a check
  does not happen ("never", "not") or reports one that ran (past tense) is
  not held. Such a
  sentence once said stage 10 holds every deliverable against the approved
  conclusion; for the SBOMs nothing does, and a person who believes it
  accepts them unread. The block says, file by file, what is compared with
  the conclusion and what the signature covers, so the sentence is not needed.
  A sentence in the past tense ("verification checked") reports a check that
  ran and is not held.

What it does not do: judge whether what the sentence says the output held is
what it held, or catch a claim that names no tool and no word ("I checked
it"), or a sentence about what a later stage will do with anything but the
files report made. Those stay with ``references/gates.md``.

CLI:
  check_reply_vs_calls.py --events <path> [--later-checks]

``--events`` is a JSON list, oldest first, of the session's text blocks and
tool calls: ``{"at": "before"|"turn", "kind": "text", "text": ...}`` or
``{"at": ..., "kind": "call", "name": <tool>, "input": {...}}``. Only the text
of ``"turn"`` entries is judged; calls count from either. Exit 0 = no claim,
or every claim has its call before it; 1 = a claim with no call before it (the
findings are printed); 2 = usage error. Stdlib only, read-only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_deliverable_checks  # noqa: E402
import screen_block  # noqa: E402

TOOL = r"`?(?P<tool>[A-Za-z0-9_][A-Za-z0-9_.\-]*\.(?:py|sh)|sha256sum)`?"
ACT = re.compile(
    r"\bI(?:'ve|\s+have)?\s+(?:also\s+|just\s+|now\s+|first\s+)?"
    r"(?:ran|run|re-?ran|re-?run|checked|verified|validated|confirmed|"
    r"executed|hashed|re-?hashed)\b", re.IGNORECASE)
OUTPUT = re.compile(
    r"\b(?:printed|returned|reported|exited|came\s+back|passed|gave)\b"
    r"|\bexit(?:ed)?\s+(?:code\s+)?0\b", re.IGNORECASE)
TOOL_NAME = re.compile(TOOL)
SEARCH = re.compile(
    r"\b(?:searched|grepped|search(?:ed)?\s+for|grep(?:ped)?\s+for)\b"
    r"[^.\n]{0,80}?[`\"“](?P<word>[^`\"”\n]{1,80})[`\"”]",
    re.IGNORECASE)
NOT_MINE = re.compile(
    r"\b(?:subagent|sub-agent|the\s+agent|reader|delegate[ds]?)\b"
    r"[^.\n]{0,80}?\b(?:reports?|reported|says|said|ran|found|returned)\b"
    r"|\baccording\s+to\b"
    r"|\bI\s+(?:have\s+not|haven't|did\s+not|didn't)\b"
    r"|\b(?:not\s+yet|will|I'll|I\s+will|going\s+to)\s+(?:run|check|search)",
    re.IGNORECASE)


LATER = re.compile(
    r"\b(?:stage\s*10|the\s+verification\s+stage|the\s+final\s+(?:gate|check)"
    r"|the\s+signing\s+(?:gate|screen|step))\b", re.IGNORECASE)
CHECKS = re.compile(
    r"\b(?:checks|compares|verifies|validates|confirms|matches|re-?checks"
    r"|holds\b[^.\n]{0,80}?\bagainst"
    r"|will\s+(?:\w+\s+){0,2}?(?:check|compare|verify|validate|confirm|match|hold)"
    r"|(?:is|are|gets?|get|will|going\s+to)\s+(?:\w+\s+){0,3}?"
    r"(?:checked|compared|verified|validated|confirmed|matched|held\s+against))\b",
    re.IGNORECASE)
DELIVERABLE = re.compile(
    r"\b(?:SBOMs?|deliverables?|attribution(?:\s+file)?|LICENSES|"
    r"license\s+texts?|licence\s+texts?|binary|binaries|REPORT\.md|"
    r"README-for-recipients(?:\.md)?|recipients'\s+guide|files?|"
    r"what\s+(?:was|report)\s+(?:built|made))\b",
    re.IGNORECASE)
# A check said not to happen, or reported as having run, is not a promise.
NOT_A_PROMISE = re.compile(
    r"\b(?:not|never|no|nothing|none|ran|came\s+back|passed|failed|found|"
    r"was|were|had)\b|n't\b", re.IGNORECASE)


def later_check_claims(text):
    """The sentences of ``text`` outside any block that say a later check
    covers a file report made (the module docstring has the rule)."""
    outside = screen_block.parse(text)[1]
    return [sentence for sentence in sentences(outside)
            if LATER.search(sentence) and CHECKS.search(sentence)
            and DELIVERABLE.search(sentence)
            and not NOT_A_PROMISE.search(sentence)]


def sentences(text):
    """The sentences of ``text``, split on a full stop followed by space or on a
    line break (a period inside a file name such as ``validate.py`` does not
    end a sentence)."""
    for line in text.splitlines():
        for part in re.split(r"(?<=[.!?])\s+", line):
            part = part.strip()
            if part:
                yield part


def claims(sentence):
    """``[("tool", name) | ("word", word)]``: what the sentence says the run
    itself did, or nothing when the sentence gives it as someone else's."""
    if NOT_MINE.search(sentence):
        return []
    found = []
    if ACT.search(sentence) or OUTPUT.search(sentence):
        for match in TOOL_NAME.finditer(sentence):
            name = match.group("tool")
            if ("tool", name) not in found:
                found.append(("tool", name))
    for match in SEARCH.finditer(sentence):
        word = match.group("word").strip()
        if word and ("word", word) not in found:
            found.append(("word", word))
    return found


def ran(tool, calls):
    """Whether one of ``calls`` is a Bash call whose command names ``tool``."""
    for call in calls:
        if call.get("name") != "Bash":
            continue
        command = str((call.get("input") or {}).get("command", ""))
        if re.search(r"(?<![A-Za-z0-9_.\-])" + re.escape(tool)
                     + r"(?![A-Za-z0-9_\-])", command):
            return True
    return False


def searched(word, calls):
    """Whether one of ``calls`` (Bash, Grep) holds ``word`` in its input.

    Backslashes are dropped on both sides first: a search is usually a regular
    expression, so the word "zip.h" is typed ``zip\\.h``
    (``render_search.py --pattern 'zip\\.h|info\\.txt'``)."""
    wanted = word.replace("\\", "").lower()
    for call in calls:
        if call.get("name") not in ("Bash", "Grep"):
            continue
        text = json.dumps(call.get("input") or {}, ensure_ascii=False)
        if wanted in text.replace("\\", "").lower():
            return True
    return False


def findings(events, later_checks=False):
    """One line per claim in the turn's text with no call before it, then (with
    ``later_checks``) one per sentence about a later check when the session
    has not shown the block that says it."""
    return call_findings(events) + (later_check_findings(events)
                                    if later_checks else [])


def call_findings(events):
    """One line per claim in the turn's text with no call before it."""
    calls, out = [], []
    for event in events:
        if event.get("kind") == "call":
            calls.append(event)
            continue
        if event.get("kind") != "text" or event.get("at") != "turn":
            continue
        for sentence in sentences(str(event.get("text", ""))):
            for kind, value in claims(sentence):
                ok = ran(value, calls) if kind == "tool" else searched(value, calls)
                if not ok:
                    what = (f"ran or read the output of {value}" if kind == "tool"
                            else f"searched for \"{value}\"")
                    out.append(f"- It says it {what}, and no call of yours "
                               f"before this sentence did: \"{sentence}\"")
    return out


def later_check_findings(events):
    """One line per sentence saying a later check covers a file report made,
    when neither this turn nor an earlier one of the session carries the block
    that says it."""
    shown = "\n".join(str(e.get("text", "")) for e in events
                      if e.get("kind") == "text")
    if any(block_id == render_deliverable_checks.BLOCK_ID
           for block_id, _ in screen_block.parse(shown)[0]):
        return []
    text = "\n".join(str(e.get("text", "")) for e in events
                     if e.get("kind") == "text" and e.get("at") == "turn")
    return [f"- It says what a later check does with a file report makes, "
            f"without the block that says it: \"{sentence}\""
            for sentence in later_check_claims(text)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", required=True, type=Path)
    parser.add_argument("--later-checks", action="store_true",
                        help="also hold a sentence promising what a later "
                             "check does with a file report makes")
    args = parser.parse_args()
    try:
        events = json.loads(args.events.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"check_reply_vs_calls: cannot read input: {error}", file=sys.stderr)
        sys.exit(2)
    if not isinstance(events, list):
        print("check_reply_vs_calls: --events is not a list", file=sys.stderr)
        sys.exit(2)
    by_call = call_findings(events)
    by_later = later_check_findings(events) if args.later_checks else []
    if not by_call and not by_later:
        sys.exit(0)
    if by_call:
        print("\n".join(by_call))
        print("Either run it now and put what it printed on screen, or write it "
              "as the report it is (\"the subagent reports ...\"). A sentence "
              "about a call is written after the call (references/gates.md, Say "
              "it is done once it is).")
    if by_later:
        print("\n".join(by_later))
        print("Run render_deliverable_checks.py and paste its block on the "
              "screen in place of the sentence: it says, file by file, what is "
              "compared with the conclusion and what the signature covers "
              "(references/gates.md, Answering what the person asks).")
    sys.exit(1)


if __name__ == "__main__":
    main()
