#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Exit hook of the upstream reader: check each passage it returns against the
file it names, record the verdict in the run, and send the reader back once
when one does not pass.

The orchestrator and the stage subagents do not read
upstream text themselves (`upstream_guard.py` holds that), and when the person
asks for a passage the run's record does not place, the upstream reader --
`agents/upstream-reader.md`, holding Read, Grep and Glob and nothing that runs
or writes -- finds it. What the reader returns counts only once it goes through the
check of a quotation against its place. **The check is here, in a hook the
harness calls when the reader stops, and not in a script the orchestrator is
told to run**: an instruction in the passage the reader read could talk the
orchestrator out of running a script, and cannot reach a hook. That is the line
this check holds: the checks and gates sit out of the run's reach.

**What the reader returns** is one JSON object, as the whole of its final
message or as its last ```json block::

  {"request": "<id the orchestrator gave>", "run": "<the run directory>",
   "excerpts": [{"path": "materials/...", "location": "12-18",
                 "quote": "<the words, verbatim>"}],
   "not_found": "<what was looked for and not found>"}   # when excerpts is empty

**What is checked, per excerpt** (the rules are `scripts/quotation.py`'s):
the path is inside the run's `materials/` (a reader's
excerpt is checked against the materials), the run's index (`manifest.json`
`files[]`) holds the file as a material and the file still hashes to what the
index holds, the location is a line range the file has, and the quotation,
normalized, is 8 characters or more and is in those lines. **The hash is taken
by this hook from the index, not from the reader**: the reader cannot hash, and
a hash a model types is a claim, not a check.

**The verdict is recorded in the run**, at `<run>/excerpt-checks/<request>.json`,
by this hook and not by a model. It holds which tool (this file and its hash),
what it read (paths and hashes), the state, what it found per excerpt, and how many it saw. **The record
holds no upstream text**: each quotation is kept as the hash of its normalized
form and its length, so the record sits outside the places the entry hook
guards and the orchestrator may read it. **Each time the record is written, this
hook puts it in the run's file index** (`role: hook-output`), and the reading
too: a screen's excerpt is built from the record, so the record is held by the
index's hashes as the screen record is. A record a version before this one
wrote without indexing it is brought in by the screen hook at the next screen
(`left_out_of_index`), so a run that stopped on it goes on under a fixed
version. `render_excerpt.py --reader <request>`
quotes, from the file and the location, the excerpts that passed, and nothing
else -- so what reaches the person is assembled by a script, as a passage the
record places is.

**A reading, when the person asked what a passage means, is kept apart from the
record**. The reader may add ``"reading"``: its plain words
for what the passages say, written by a model that read upstream text. It is
upstream text in every sense that matters here -- an instruction in the passage
can steer it -- so it is written to ``<run>/reader-readings/<request>.txt``, a
place the entry hook guards like the materials, and the record holds its hash
and length only. ``render_excerpt.py --reader`` puts it on the person's screen
under a label that says a model wrote it, and only beside excerpts that passed:
a reading of a passage nobody could place is not shown.

**When an excerpt does not pass, the reader is sent back once** with what did
not pass (`decision: "block"`: the reader keeps running and reads the reason as
its next instruction). The second time the reader stops (`stop_hook_active`),
it is let go whatever it returns -- a reader that cannot place a passage must
not keep a run waiting -- and the record keeps the last state, which
`render_excerpt.py` reads: a passage that did not pass is not quoted.

**Once the answer is recorded, the reader is sent back once more to end with
one line this hook composes** -- the request id and the counts, nothing else
(`closing_line`). Claude Code hands the caller the reader's final message along
more than one way: as the Agent tool's result, which the result hook
(`reader_result.py`) replaces, but also, when the reader ran in the background
or was moved there, in the notification that it finished, which no hook can
replace (checked on Claude Code 2.1.330: outside auto mode the notification's
`<result>` is the final message, word for word; a reader asked to run in the
foreground is moved to the background after 120 s when
`CLAUDE_AUTO_BACKGROUND_TASKS` or an internal flag is on). Every way that
carries the final message carries this line, so a final message that holds no
upstream text closes them all. **The line is not what the orchestrator relies
on**: in auto mode the notification says only that no report was delivered and
does not show the final message (checked on Claude Code 2.1.334), so for a reader
moved to the background the orchestrator reads this record's verdict with
`scripts/reader_verdict.py`, tied by the agent as the result hook ties it.
This send-back is counted apart from the one that corrects excerpts; when the
reader does not end with the line, it is let go all the same (a reader must not
keep a run waiting) and the record says so (`closing.state`).

**The reader's message does not reach the orchestrator**: the result hook
replaces it with what this hook's record says, finding the record by the agent
that wrote it. So this record is the only thing the orchestrator learns from
the reader -- which is why it holds no quotation.

Contract (Claude Code ``SubagentStop``, matched on the reader's agent type in
`hooks.json`): read the event JSON on stdin; print ``{"decision": "block",
"reason": ...}`` to send the reader back, nothing to let it stop. Outside a
run's working tree it does nothing (``upstream_places.session_workspace``).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "utadoli" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import quotation  # noqa: E402
from upstream_places import RUNS, session_workspace  # noqa: E402

READER = "utadoli:upstream-reader"
RECORDS = "excerpt-checks"
# Where a reader's reading of the passages is kept (an upstream place, guarded by
# the entry hook), and the most of it a screen carries.
READINGS = "reader-readings"
READING_LIMIT = 2000
REQUEST = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
# What the record says of the line the reader is asked to end with.
CLOSING_ASKED, CLOSING_ENDED, CLOSING_NOT_FOLLOWED = "asked", "ended", "not-followed"
JSON_BLOCK = re.compile(r"```json\s*\n(.*?)\n\s*```", re.DOTALL)


def content_hash(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def returned(message):
    """The reader's JSON object, or None."""
    text = (message or "").strip()
    candidates = JSON_BLOCK.findall(text)[::-1] + [text]
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def run_of(value, workspace):
    """The run directory the reader names, if it is a run of this workspace."""
    if not isinstance(value, str) or not value:
        return None
    run = Path(value).resolve()
    runs_root = Path(workspace).joinpath(*RUNS).resolve()
    if runs_root not in run.parents or not (run / "manifest.json").is_file():
        return None
    return run


def runs_of(workspace):
    """Every run directory under the workspace's runs root."""
    root = Path(workspace).joinpath(*RUNS)
    for top, dirs, files in os.walk(root):
        if "manifest.json" in files:
            dirs[:] = []
            yield Path(top)
        else:
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))


def record_of_agent(workspace, agent):
    """``(record, path)`` of the check record this reader's stops wrote, found
    by the agent and not by anything the reader says, or ``(None, None)``."""
    if not isinstance(agent, str) or not agent:
        return None, None
    found = []
    for run in runs_of(workspace):
        for path in (run / RECORDS).glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(record, dict) and record.get("agent_id") == agent:
                found.append((path.stat().st_mtime, str(path), record, path))
    if not found:
        return None, None
    _, _, record, path = max(found)
    return record, path


def passed_and_held(record):
    excerpts = record.get("excerpts") or []
    passed = sum(1 for e in excerpts if e.get("state") == quotation.PASSED)
    return passed, len(excerpts) - passed


def closing_line(record):
    """The one line the reader ends with: its request id and the counts, in
    words this hook chose, so no upstream text can be in it."""
    passed, held = passed_and_held(record)
    return (f"upstream-reader done: request {record['request']}, "
            f"{passed} passed, {held} held")


def closing_reason(line):
    return ("Your answer is recorded. Now end with exactly this line as your "
            "whole final message, and nothing else -- no excerpt, no quotation, "
            "no JSON, no reading:\n" + line + "\nYour final message may be "
            "handed to the orchestrator as it stands, so it must hold no "
            "upstream text. Do not call a tool.")


def index_in_run(run, relative):
    """Put a file this hook wrote in the run's file index (the role,
    ``hook-output``, comes from the path), as the screen hook does for a
    screen record. Called after every write, so the index holds the bytes as
    they are now: the record is written again when the reader is sent back and
    when it ends."""
    try:
        subprocess.run([sys.executable, str(SCRIPTS / "manifest.py"), "add-files",
                        "--run", str(run), relative],
                       capture_output=True, text=True, timeout=10)
    except Exception:
        pass            # fail-open: the check of the kept places reports the gap


def left_out_of_index(run):
    """The files this hook wrote in ``run`` that the index does not name.

    A version of the set before this hook indexed what it wrote left its
    records outside the index, and the check of the kept places stops the run
    on them; the run is then resumed under a fixed version, and the screen hook
    brings them in at the next screen it records (``screen_check.py``). Only
    what this hook wrote is named: a record whose ``tool`` is this file, and the
    reading such a record names, with the hash the record holds. Anything else
    in these two places stays outside the index for that check to report."""
    run = Path(run)
    try:
        doc = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    indexed = {f.get("path") for f in doc.get("files") or []}
    out = []
    for path in sorted((run / RECORDS).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or (record.get("tool") or {}).get(
                "name") != "hooks/excerpt_check.py":
            continue
        rel = f"{RECORDS}/{path.name}"
        if rel not in indexed:
            out.append(rel)
        reading = record.get("reading") or {}
        place = reading.get("path") if isinstance(reading, dict) else None
        if (isinstance(place, str) and place == f"{READINGS}/{path.stem}.txt"
                and place not in indexed and (run / place).is_file()
                and content_hash((run / place).read_bytes())
                == reading.get("content_hash")):
            out.append(place)
    return out


def write_record(path, record):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    index_in_run(path.parent.parent, f"{RECORDS}/{path.name}")


def materials_index(run):
    """``{run-relative path: content hash}`` for the materials the index holds."""
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    return {f.get("path"): f.get("content_hash")
            for f in manifest.get("files") or []
            if f.get("role") == "material" and f.get("path")}


def check_excerpt(run, index, excerpt, read):
    """The record's entry for one excerpt."""
    entry = {"path": excerpt.get("path"), "location": excerpt.get("location")}
    quote = excerpt.get("quote")
    if isinstance(quote, str):
        entry["quote_sha256"] = quotation.quote_hash(quote)
        entry["quote_chars"] = len(quotation.normalize(quote))
    relative = excerpt.get("path")
    if not isinstance(relative, str) or not relative:
        return dict(entry, state=quotation.COULD_NOT_RUN,
                    reason="no path is given")
    place = (run / relative).resolve()
    materials = (run / "materials").resolve()
    if materials not in place.parents:
        return dict(entry, state=quotation.COULD_NOT_RUN,
                    reason="the path is not inside the run's materials/, which "
                           "is what a reader's excerpt is checked against")
    relative = place.relative_to(run.resolve()).as_posix()
    entry["path"] = relative
    expected = index.get(relative)
    if expected is None:
        return dict(entry, state=quotation.COULD_NOT_RUN,
                    reason="the run's index does not hold this file as a "
                           "material, so there is no hash to check it against")
    try:
        data = place.read_bytes()
    except OSError as error:
        return dict(entry, state=quotation.COULD_NOT_RUN,
                    reason=f"the file cannot be read ({type(error).__name__})")
    actual = content_hash(data)
    read.append({"path": relative, "content_hash": actual})
    entry["content_hash"] = expected
    if actual != expected:
        return dict(entry, state=quotation.COULD_NOT_RUN,
                    reason=f"the file hashes to {actual} and the index holds "
                           f"{expected}: it is not the text the run read")
    lines = data.decode("utf-8", errors="replace").splitlines()
    state, reason = quotation.judge(quote, lines, excerpt.get("location"))
    return dict(entry, state=state, reason=reason)


def check(data, workspace):
    """``(record or None, record path or None, reason to send back or None)``."""
    answer = returned(data.get("last_assistant_message"))
    if answer is None:
        return None, None, ("Return one JSON object, as your whole final message "
                            "or as its last ```json block, with `request`, `run`, "
                            "and `excerpts` (each with `path`, `location`, "
                            "`quote`) -- or `not_found` when nothing was found.")
    request = answer.get("request")
    if not isinstance(request, str) or not REQUEST.match(request):
        return None, None, ("`request` must be the id the orchestrator gave you "
                            "(lower-case letters, digits and hyphens).")
    run = run_of(answer.get("run"), workspace)
    if run is None:
        return None, None, ("`run` must be the run directory the orchestrator "
                            "gave you (an absolute path holding manifest.json).")
    path = run / RECORDS / f"{request}.json"
    agent = data.get("agent_id")
    if path.is_file():
        try:
            earlier = json.loads(path.read_text(encoding="utf-8")).get("agent_id")
        except ValueError:
            earlier = None
        if earlier != agent:
            return None, None, (f"The request id `{request}` was already answered "
                                "in this run; return the id you were given for "
                                "this request.")

    excerpts = answer.get("excerpts")
    if not isinstance(excerpts, list):
        excerpts = []
    try:
        index = materials_index(run)
    except (OSError, ValueError) as error:
        index = None
        index_error = type(error).__name__
    read = []
    entries = []
    for number, excerpt in enumerate(excerpts, 1):
        if not isinstance(excerpt, dict):
            entry = {"state": quotation.COULD_NOT_RUN,
                     "reason": "the excerpt is not an object"}
        elif index is None:
            entry = {"path": excerpt.get("path"), "location": excerpt.get("location"),
                     "state": quotation.COULD_NOT_RUN,
                     "reason": f"the run's index cannot be read ({index_error})"}
        else:
            entry = check_excerpt(run, index, excerpt, read)
        entries.append(dict({"excerpt": number}, **entry))

    found_nothing = not excerpts and isinstance(answer.get("not_found"), str) \
        and answer["not_found"].strip()
    if entries:
        state = quotation.worst([e["state"] for e in entries])
    elif found_nothing:
        state = quotation.NOT_APPLICABLE
    else:
        state = quotation.COULD_NOT_RUN
    counts = {s: sum(1 for e in entries if e["state"] == s)
              for s in quotation.STATES}
    record = {
        "request": request,
        "agent_id": agent,
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": {"name": "hooks/excerpt_check.py",
                 "content_hash": content_hash(Path(__file__).read_bytes())},
        "read": read,
        "state": state,
        "seen": len(entries),
        "counts": counts,
        "excerpts": entries,
        "attempts": 1,
    }
    if path.is_file():
        try:
            record["attempts"] = json.loads(
                path.read_text(encoding="utf-8")).get("attempts", 0) + 1
        except ValueError:
            pass

    reading = answer.get("reading")
    reading_back = None
    if isinstance(reading, str) and reading.strip():
        reading = reading.strip()
        if len(reading) > READING_LIMIT:
            reading_back = (f"Keep `reading` within {READING_LIMIT} characters: "
                            f"say what the passages say, not more.")
        else:
            data_bytes = (reading + "\n").encode("utf-8")
            record["reading"] = {"path": f"{READINGS}/{request}.txt",
                                 "content_hash": content_hash(data_bytes),
                                 "chars": len(reading)}
            record["_reading_bytes"] = data_bytes

    back = None
    if state == quotation.COULD_NOT_RUN and not entries:
        back = ("Return at least one excerpt, or say in `not_found` what you "
                "looked for and did not find.")
    elif state in (quotation.FAILED, quotation.COULD_NOT_RUN):
        lines = [f"excerpt {e['excerpt']}: {e['state']} -- {e['reason']}"
                 for e in entries if e["state"] in (quotation.FAILED,
                                                    quotation.COULD_NOT_RUN)]
        back = ("Some excerpts did not pass the check against the file. Read the "
                "file again and return every excerpt with the path under "
                "materials/, the line range it is in, and its words exactly as "
                "the file has them (at least 8 characters); drop one you cannot "
                "place.\n" + "\n".join(lines))
    if reading_back:
        back = reading_back if back is None else back + "\n" + reading_back
    return record, path, back


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if data.get("agent_type") != READER:
        return
    workspace = session_workspace(data)
    if workspace is None:
        return
    # The stop after the reader was asked to end with the closing line: say in
    # the record whether it did, and let it go either way.
    try:
        earlier, earlier_path = record_of_agent(workspace, data.get("agent_id"))
    except Exception:
        earlier, earlier_path = None, None
    if earlier is not None and isinstance(earlier.get("closing"), dict):
        last = (data.get("last_assistant_message") or "").strip()
        closing = earlier["closing"]
        closing["state"] = (CLOSING_ENDED if last == closing.get("line")
                            else CLOSING_NOT_FOLLOWED)
        write_record(earlier_path, earlier)
        return
    try:
        record, path, back = check(data, workspace)
    except Exception as error:                 # fail closed: send it back once
        record, path = None, None
        back = (f"The excerpt check could not judge this answer "
                f"({type(error).__name__}); return it again in the stated shape.")
    if record is not None:
        reading = record.pop("_reading_bytes", None)
        if reading is not None:
            place = path.parent.parent / record["reading"]["path"]
            place.parent.mkdir(exist_ok=True)
            place.write_bytes(reading)
            index_in_run(path.parent.parent, record["reading"]["path"])
    # Correct the excerpts once; after that, or when nothing needs correcting,
    # have the reader end with the closing line.
    if back and not data.get("stop_hook_active"):
        if record is not None:
            write_record(path, record)
        print(json.dumps({"decision": "block", "reason": back}))
        return
    if record is None:
        return                      # no answer could be recorded: let it go
    line = closing_line(record)
    record["closing"] = {"line": line, "state": CLOSING_ASKED}
    write_record(path, record)
    print(json.dumps({"decision": "block", "reason": closing_reason(line)}))


if __name__ == "__main__":
    main()
