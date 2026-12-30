#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Run manifest: file index + append-only ledger.

The orchestrator owns ``<run-dir>/manifest.json``; this tool is its hands. The
manifest has two roles: a per-file index (path + content hash, for integrity)
and an append-only execution ledger (one entry per stage run,
with the three failure-isolation axes kept in separate fields:
``outcome`` success|failure, ``completeness`` complete|partial, ``inputs_hash``
the freshness key). It is always rewritten atomically
(``manifest.json.tmp`` -> ``manifest.json``); past ledger entries are never mutated.

Subcommands:
  init           open a run: make its directory under the coordinate, named for
                 the moment it opened, and write the manifest skeleton there.
                 Prints the directory it made.
  list-runs      the runs already at a coordinate: when each opened, how far it
                 got, and whether it finished.
  set-toolchain  record the toolchain block from environment preparation (from a JSON file).
  add-versions   merge a fetch script's versions block into toolchain.versions.
  set-config-hash set run.config_hash to the hash of distribution-scope.yaml
                 (scope's confirmed output = the configuration's identity).
  add-files      add per-file index entries and recompute partition tree hashes
                 (role defaults by path: materials/* = material, else
                 stage-output -- the schema requires a role on every entry;
                 finalize.py registers finalized stage outputs itself).
  append-ledger  append one ledger entry (assigns ``seq`` and ``prev_entry_hash``;
                 never mutates prior ones; refuses when a kept file differs from
                 what its writer recorded or the chain is broken).
  freshness      compare a caller-computed ``--inputs-hash`` to the latest ledger
                 entry for a stage -> prints ``up-to-date`` | ``stale``. Also
                 ``stale`` for a stage a person sent the run back to, and for a
                 stage an open failed call's stop names that nothing finished
                 after the call failed (``made_after_failed_call``).
  preconditions  check a stage's declared preconditions against the ledger and run
                 state -> exit 0 satisfied / 1 unsatisfied (gaps listed) / 2 usage.
  status         short human-readable summary.
  verify-kept    the kept places against the index, files there the index does
                 not name, and the ledger's chain -> exit 0 holds / 3 findings
                 (run before a gate goes on screen).

The freshness key is stage-specific (e.g. scan = materials hash + scanner version
+ license-db version + scan options), so the orchestrator computes ``inputs_hash``
(using hash.py over the stage's inputs) and passes it here; this tool only compares.

Preconditions are freshness's sibling: freshness asks "is the prior output still
valid?"; preconditions ask "is this stage allowed to run yet?" -- are its declared
upstream stages successful (and, for a manual-approval upstream, approved), and are
any stage-specific run-state rules met (interpretation: the captured build files
must be incorporated into materials first). The rule table lives here because the
manifest is the canon of run state; each stage SKILL's frontmatter carries the
human-readable mirror of the same declaration.

Standard library only (runs with the system python3 in the container).
"""
import argparse
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_path, hash_file_hex  # noqa: E402
# A run's conditions are two, the model and the setting, and both are judged in
# the same three places -- the start-up gate on the host, and set-operator and
# preconditions in here -- so the reading and the comparison are held in one file
# all three import rather than written out in each. The setting is read from the
# environment; the model has no variable to read, so the caller names it and
# only the comparison is shared. The environment the run is carried in -- where
# the operator's own settings live -- is read from the same file and recorded
# without being judged: it is a fact about the run, not a condition it has to
# meet.
from effort import (CLAUDE_MD_EXCLUDES_KEY, CONFIG_DIR_ENV,  # noqa: E402
                    EFFORT_ENV, INSTRUCTION_DOCS_ENV, RUNTIME_CLAUDE_CODE,
                    RUNTIME_ENV, classify_model, instruction_docs_disabled,
                    observed_claude_md_excludes,
                    observed_config_dir, observed_effort,
                    observed_instruction_docs_env, observed_runtime,
                    observed_runtime_env, specified_effort,
                    specified_model)
# A reason for carrying a run off-spec is the person's own sentence, so it comes
# from the file they confirmed rather than from a flag the orchestrator fills
# (the shape every gate that records a person's words uses).
import wording  # noqa: E402

SCHEMA_VERSION = "1"

# The plugin this script belongs to: scripts/ -> the orchestrator skill ->
# skills/ -> the plugin root, whose plugin.json names the installed version.
PLUGIN_JSON = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"


def installed_tool():
    """``{name, version}`` of the plugin installed now, or None when plugin.json
    cannot say. Read here rather than passed in: a run that goes on under a fixed
    version holds two versions, and only a reading can say which stage passed
    under which."""
    try:
        data = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not (isinstance(data, dict) and data.get("name") and data.get("version")):
        return None
    return {"name": data["name"], "version": data["version"]}

# The file the person confirms at the start-up gate, and the two names in it. The
# names are fixed because the two departures are kept in separate fields:
# both conditions can be off at once, and one sentence covering both leaves a
# reader unable to tell which it was given for. The file is named for what it
# fills (the operator record) rather than for a stage -- the start-up gate is
# before stage 1 scope, so there is no stage name to borrow.
OFF_SPEC_WORDING_FILE = "overrides/operator-wording.yaml"
OFF_SPEC_WORDING_NAMES = {"model": "model-off-spec", "effort": "effort-off-spec"}
PARTITIONS = ["materials/upstream", "materials/build-generated", "materials/build-fetched"]

# --- preconditions ----------------------------------------------------------
# Each stage declares (in its SKILL frontmatter, for a human) the run state it
# needs before it may run; the deterministic judgment lives here, because the manifest
# is the canon of run state. The two layers are kept in agreement by discipline,
# like the orchestrator's `manual_approval_gates:` list. STAGE_PRECONDITIONS maps
# a stage to its immediate upstream stages (whose latest ledger entry must record
# success -- and, for a manual-approval upstream, approval) and any special
# run-state rule. Immediate predecessors suffice: each stage's own precondition
# was checked when it ran, so the chain holds by transitivity.
MANUAL_APPROVAL_STAGES = {"scope", "conclusion", "assessment", "report",
                          "verification"}

# Where a run cut its context (`toolchain.operator.session_boundaries`). The
# schema carries the same set as an enum, and the two have to stay equal: a
# value added to one and not the other would be accepted by one door and
# refused by the other.
SESSION_BOUNDARY_VALUES = ("per-stage", "manual-gates-only", "none")

STAGE_PRECONDITIONS = {
    "scope":          {"upstream": [],
                       "special": ["operator-recorded",
                                   "obligation-mapping-checked"]},
    "source":         {"upstream": ["scope"]},
    "scan":           {"upstream": ["source"]},
    "trace":          {"upstream": ["source"]},
    "dispatcher":     {"upstream": ["source"]},
    "interpretation": {"upstream": ["scan", "trace", "dispatcher"],
                       "special": ["captured-incorporated"]},
    "aggregation":    {"upstream": ["interpretation"]},
    "conclusion":     {"upstream": ["aggregation"]},
    "assessment":     {"upstream": ["conclusion"]},
    "report":         {"upstream": ["assessment"]},
    "verification":   {"upstream": ["report"]},
}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_dir_name(created_at):
    """The run's directory name, made from the moment it opened.

    ``2026-08-18T10:22:31Z`` -> ``20260818-102231``. A colon cannot go into a
    directory name everywhere, and the compact form sorts the way the instants
    do, so the newest run at a coordinate is the last line of ``ls``.
    """
    date, _, clock = created_at.partition("T")
    return date.replace("-", "") + "-" + clock.rstrip("Z").replace(":", "")


def valid_coordinate(coordinate):
    """A coordinate addresses a run; it must stay under the runs root.

    At least four segments -- provider / name / version / config-label, with any
    number of namespace segments in between (run-and-manifest.md, Coordinates)
    -- and nothing that climbs out of the root.
    """
    if not coordinate or not coordinate.strip():
        return False
    parts = PurePosixPath(coordinate).parts
    return (not PurePosixPath(coordinate).is_absolute()
            and ".." not in parts and len(parts) >= 4)


def manifest_path(run):
    return Path(run) / "manifest.json"


# The directory the run coordinates live under, inside the work directory.
# Used to find the work directory back from a run path.
RUNS_ROOT = "runs"

SIDE_DIR = ".side"


def side_dir(run):
    """Where a run keeps what is *not* its record.

    The stage working files, the notes written instead of acted on, the scratch
    files, and the explained-run declarations. They sit inside the run directory
    so they are found and carried with it, but under a dot-directory that the
    file index never lists -- so the run's record stays exactly what the manifest
    says it is (``.staging/`` is the same shape).
    """
    return Path(run) / SIDE_DIR


def load(run):
    p = manifest_path(run)
    if not p.exists():
        raise FileNotFoundError(f"no manifest at {p} (run 'init' first)")
    return json.loads(p.read_text(encoding="utf-8"))


def atomic_write(run, doc):
    p = manifest_path(run)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _recompute_partitions(run):
    parts = {}
    for rel in PARTITIONS:
        d = Path(run) / rel
        if d.is_dir():
            parts[rel] = hash_path(d)
    return parts


def cmd_init(args):
    """Open a run: make its own directory, then write the manifest into it.

    The directory is named for the moment the run opened, so a run has a name
    from its first breath rather than only once it is set aside. The
    tool that writes the instant is the tool that names the place, which is why
    this, and not the orchestrator, does the path arithmetic.
    """
    if not valid_coordinate(args.coordinate):
        print(f"manifest: not a usable coordinate: {args.coordinate!r} -- it needs "
              f"at least provider/name/version/config-label and may not climb out "
              f"of the runs root", file=sys.stderr)
        return 2

    # The label is the coordinate's last segment, so it is read rather than
    # taken as a second argument: two ways to state one value can disagree.
    config_label = PurePosixPath(args.coordinate).name

    created_at = now_iso()
    run = Path(args.runs_root) / args.coordinate / run_dir_name(created_at)
    if run.exists():
        print(f"manifest: {run} is taken -- another run opened at this coordinate "
              f"in the same second. Wait a moment and open again", file=sys.stderr)
        return 2
    run.mkdir(parents=True)

    run_entry = {
        "coordinate": args.coordinate,
        "package": {"name": args.name, "version": args.version, "purl": args.purl},
        "config_label": config_label,
        "config_hash": None,
        "created_at": created_at,
    }
    if args.approver:
        # Kept so nobody has to restate it every session; shown for confirmation
        # when a manual-approval gate is entered, never used silently (gates.md).
        run_entry["approver"] = args.approver
    doc = {
        "schema_version": SCHEMA_VERSION,
        "run": run_entry,
        "toolchain": {},
        "files": [],
        "partitions": {},
        "ledger": [],
    }
    atomic_write(run, doc)
    print(json.dumps({"run_dir": str(run), "coordinate": args.coordinate,
                      "config_label": config_label, "created_at": created_at},
                     ensure_ascii=False))
    return 0


def open_stops(doc):
    """The run's ``stopped`` entries no ``resolved`` entry names, in order. Here
    because the manifest is the canon of run state; run_stop.py writes the
    entries and imports this to read them back."""
    entries = doc.get("stops") or []
    settled = {e.get("stop") for e in entries if e.get("event") == "resolved"}
    return [e for e in entries
            if e.get("event") == "stopped" and e.get("n") not in settled]


def open_withheld(doc):
    """The run's ``withheld`` entries no ``resolved`` entry names, in order:
    files a signature left not yet deliverable, which keep the run open for a
    fixed version. A run with any is signed but not closed."""
    entries = doc.get("stops") or []
    settled = {e.get("stop") for e in entries if e.get("event") == "resolved"}
    return [e for e in entries
            if e.get("event") == "withheld" and e.get("n") not in settled]


def failed_call_ended_at(run, doc, stop):
    """When the call a failed call's stop records ended, or None when that is
    not known.

    Read from the line the tool wrote for its own ending
    (``failed_call_lines``): the latest line in the run's working tree for the
    same tool and ending, written after the run opened and no later than the
    stop. The stop's own ``at`` is when it was recorded, which can be after the
    call was made again. None for a run outside a working tree, or a tree whose
    file holds no such line."""
    call = stop.get("call")
    if not call:
        return None
    import failed_call_lines  # sibling; read only here
    tree = failed_call_lines.working_tree(run)
    if tree is None:
        return None
    opened = str((doc.get("run") or {}).get("created_at") or "")
    stopped_at = str(stop.get("at") or "")
    times = [line["at"] for line in failed_call_lines.read(tree)
             if line.get("tool") == call.get("tool")
             and line.get("exit") == call.get("exit")
             and isinstance(line.get("at"), str)
             and opened <= line["at"] <= stopped_at]
    return max(times) if times else None


def made_after_failed_call(run, doc, stop):
    """Whether the stage a failed call's stop names was made after the call
    failed: its latest ledger entry ended after the call did.

    **The one measure of whether going on from such a stop makes that stage
    again.** A ledger entry is appended only when every check of
    the write path passes, and it holds the content hash of what it names, so
    an entry that ended after the call failed is a whole one: going on keeps it.
    A stage with no such entry -- the call failed in it, and nothing finished it
    since -- is made again.
    The freshness check (``freshness``) and the stop's screens
    (``run_stop.rerun_from``) both read this, so the screen never promises a
    stage is made again that the freshness check then keeps, or the other way.
    False when the call's ending time is not known: the stage is made again."""
    ended = failed_call_ended_at(run, doc, stop)
    if ended is None:
        return False
    latest = latest_for_stage(doc, stop.get("made_by"))
    return latest is not None and str(latest.get("ended_at") or "") > ended


def cmd_list_runs(args):
    """The runs already sitting at a coordinate, oldest first.

    Read before opening a new one: a run that stopped part-way is still live and
    may want continuing rather than replacing. A directory with no
    manifest is not a run and is skipped rather than guessed about.
    """
    base = Path(args.runs_root) / args.coordinate
    runs = []
    if base.is_dir():
        for d in sorted(x for x in base.iterdir() if x.is_dir()):
            try:
                doc = load(d)
            except (FileNotFoundError, ValueError):
                continue
            ledger = doc.get("ledger") or []
            last = ledger[-1] if ledger else {}
            runs.append({
                "run_dir": str(d),
                "created_at": (doc.get("run") or {}).get("created_at"),
                "last_seq": last.get("seq", 0),
                "last_stage": last.get("stage"),
                # Finished = the last stage reached success. Anything else is a
                # run someone may still be in the middle of.
                "finished": any(e.get("stage") == "verification"
                                and e.get("outcome") == "success" for e in ledger),
                # A run a check stopped is still open, and the next session has
                # to read why before it does anything: the count says
                # so here, and run_stop.py status says what each stop needs.
                "open_stops": len(open_stops(doc)),
                # A run signed with files not yet deliverable is finished at the
                # signature but not closed: it waits for a fixed version to make
                # those files again and ask for the signature over them.
                "open_withheld": len(open_withheld(doc)),
            })
    print(json.dumps(runs, ensure_ascii=False))
    return 0


# JSON Schema type name -> the Python type an instance of it may have. Only the
# names the manifest actually uses need an entry; anything else fails closed in
# check_versions_types rather than being accepted unchecked.
JSON_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}


def check_versions_types(versions):
    """Fail closed (``ValueError``) if a ``toolchain.versions`` value is not the
    type the schema requires.

    The type is read from ``schemas/v1/manifest.json``
    (``toolchain.versions.additionalProperties.type``) so the write path and the
    schema keep one copy of the contract -- the same shape as
    ``check_gate_enums`` further down, and for the same reason: the manifest is
    append-only, so a wrong value has to be stopped *before* it is written, not
    found afterwards. The block holds pins only; the fetch scripts print counts
    and destination paths under a separate ``info`` key that never reaches here,
    because a run that leaves that decision to whoever reads the output records
    counts as versions.
    """
    from validate import default_schema_dir  # sibling; stdlib-only at import time
    schema = json.loads((default_schema_dir() / "manifest.json").read_text(encoding="utf-8"))
    want = schema["properties"]["toolchain"]["properties"]["versions"]["additionalProperties"]["type"]
    py_type = JSON_TYPES.get(want)
    if py_type is None:
        raise ValueError(f"toolchain.versions: schema asks for {want!r}, which this check cannot enforce")
    bad = [f"{k}={v!r}" for k, v in sorted(versions.items()) if not isinstance(v, py_type)]
    if bad:
        raise ValueError(
            f"toolchain.versions takes {want} values only (counts and paths are not "
            "versions -- a fetch script prints those under 'info') -- " + "; ".join(bad))


def cmd_set_toolchain(args):
    doc = load(args.run)
    block = json.loads(Path(args.from_).read_text(encoding="utf-8"))
    # preflight.py's block carries the interpreter and tool versions, so it reaches
    # toolchain.versions through the same type check as add-versions -- both
    # write that object, so both are checked at the same door.
    if isinstance(block, dict) and isinstance(block.get("versions"), dict):
        check_versions_types(block["versions"])
    doc["toolchain"] = block
    atomic_write(args.run, doc)
    print("toolchain set")
    return 0


def cmd_add_versions(args):
    """Merge a fetch script's ``versions`` block into ``toolchain.versions``.

    Takes what a fetch script printed, verbatim: the file holds ``versions``
    (pins) next to ``info`` (counts, destination path), and only ``versions`` is
    recorded -- so the caller never has to decide which keys are versions.
    Adding the same pin again is a no-op; changing one already recorded stops,
    because the manifest records what the run used, not what it is using now.
    """
    doc = load(args.run)
    block = json.loads(Path(args.from_).read_text(encoding="utf-8"))
    if not isinstance(block, dict) or not isinstance(block.get("versions"), dict):
        print(f"manifest: {args.from_} has no 'versions' object "
              f"(a fetch script prints one next to 'info')", file=sys.stderr)
        return 2
    incoming = block["versions"]
    check_versions_types(incoming)  # ValueError -> main() reports it and exits 2
    versions = doc.setdefault("toolchain", {}).setdefault("versions", {})
    changed = [f"{k}: {versions[k]!r} -> {v!r}"
               for k, v in sorted(incoming.items())
               if k in versions and versions[k] != v]
    if changed:
        print("manifest: refusing to change a version already recorded -- "
              + "; ".join(changed), file=sys.stderr)
        return 2
    added = sorted(k for k in incoming if k not in versions)
    versions.update(incoming)
    atomic_write(args.run, doc)
    if added:
        print(f"versions added: {len(added)} ({', '.join(added)})")
    else:
        print("versions added: 0 (all already recorded, unchanged)")
    return 0


def off_spec_reason(args, which):
    """The person's confirmed sentence for one departure, with its reference.

    Returns ``(note, wording_ref)`` or raises ``wording.WordingError``. The
    orchestrator never passes the sentence: it drafts the file, the person edits
    and confirms it, and this reads it (leaving a string
    flag in place would leave the copying path in place).
    """
    name = OFF_SPEC_WORDING_NAMES[which]
    path = Path(args.wording)
    wordings = wording.load(path)
    note = wording.text_of(wordings, name, "note")
    # Whose sentence it is: the run drafts the reason, and a draft saved unchanged
    # is recorded as the run's, not as the person's (gates.md, Recording what a
    # person said). The draft is placed before the person is asked.
    drafted = wording.load_drafted(path)
    whose = wording.ref_fields(wordings, drafted, wording.own_words(path), name,
                               ["note"])
    run = Path(args.run)
    try:
        rel = path.resolve().relative_to(run.resolve()).as_posix()
    except ValueError as error:
        raise wording.WordingError(
            f"{path} is not inside the run {run} -- the file the person confirmed "
            f"is part of the run's record, so the reference has to resolve inside "
            f"it") from error
    return note, {"path": rel, "content_hash": hash_path(path), "name": name,
                  **whose}


def cmd_set_operator(args):
    """Record the model driving this run's steps, and the setting it runs under.

    An LLM that *produces a value* is recorded as a versioned tool. This records
    the one *running the procedure*, which is what a setting like effort applies
    to, so that the run can say which conditions it was carried under. It goes
    beside ``versions`` rather than into it: that object is "tool -> version",
    and a setting is not a version.

    The setting is read, not asked. What belongs in the ledger is the
    value the run actually carried, so the environment is read first and the
    person's answer is the fallback for a runtime that does not expose it; the
    field says which of the two it was. Reading it here rather than in
    ``preflight.py`` keeps ``operator`` with the command that writes
    ``operator``.

    A value away from the specified one stops the run (exit 3) whether it is
    above or below: the start-up gate asks for the specified setting, so any
    other value means the gate was not honoured, and a run carried under a
    better setting is not a run carried under the conditions it is specified for.
    Off-spec is allowed but not recommended, and only with the person's stated
    reason recorded beside it -- an exception no one can read afterwards is not
    an exception, it is a silent change of conditions.

    **The model is judged the same way, and first**. This
    is the model's second reading: the start-up gate's own
    reading is certain only on one side, because a frontmatter pin carries the
    specified value and so can only make a model look as specified. This call
    lands after the person has replied to section 2's interview, which is a later
    turn, so the pin has lapsed and what the caller names here is the session's
    own model. It is judged before the setting because effort levels are
    calibrated per model: a band confirmed on an unconfirmed model has confirmed
    nothing. Unlike the setting, the model is not read but named, so
    what is compared is the caller's own word for it -- which is the only thing
    there is, and is the same thing the gate compares.

    **Both are judged only in Claude Code**.
    The frontmatter's values are Claude Code's names; in another agent they are a
    reference, so the model is recorded as named and the setting as stated, and
    neither is compared. Which runtime it was is recorded beside them.

    Field by field, like add-versions: recording a field again with the same
    value is a no-op, adding one not yet recorded is allowed, and changing one
    already recorded stops -- the manifest records what the run used.
    """
    doc = load(args.run)
    runtime = observed_runtime()
    model_spec = specified_model()
    model_state = classify_model(args.model, model_spec)
    if runtime != RUNTIME_CLAUDE_CODE:
        model_state = "not-compared"
    model_off_spec = None
    if model_state == "unspecified":
        print("manifest: cannot read the specified model from the orchestrator's "
              "frontmatter -- stopping. Nothing is wrong with the "
              "model in force; this tool failed to reach its own canon",
              file=sys.stderr)
        return 3
    if model_state == "unknown-shape":
        print(f"manifest: {args.model!r} has no family in it, so there is nothing "
              f"to compare against the specified {model_spec!r} -- stopping. "
              f"This version of the plugin does not know that shape of "
              f"model name", file=sys.stderr)
        return 3
    if model_state not in ("as-specified", "not-compared"):
        if not args.wording:
            print(f"manifest: the model in force is {args.model!r}, but this run "
                  f"is specified to run on {model_spec!r} -- stopping. "
                  f"Ask the person to set /model {model_spec} and say so, then "
                  f"call this again. Running off-spec is allowed but not "
                  f"recommended; to do it, draft "
                  f"{OFF_SPEC_WORDING_FILE} with a "
                  f"{OFF_SPEC_WORDING_NAMES['model']!r} wording, have the person "
                  f"edit it and say it is confirmed, then pass --wording with it "
                  f"and --by with their name", file=sys.stderr)
            return 3
        if not args.by:
            print("manifest: --wording needs --by -- an off-spec condition is "
                  "recorded as the person's own decision, so it carries their "
                  "name the way a gate approval does", file=sys.stderr)
            return 2
        try:
            note, ref = off_spec_reason(args, "model")
        except wording.WordingError as error:
            print(f"manifest: {error} (the reason is the person's "
                  f"sentence, so nothing is recorded until the file they "
                  f"confirmed can be read)", file=sys.stderr)
            return 3
        model_off_spec = {"specified": model_spec, "by": args.by, "at": now_iso(),
                          "note": note, "wording_ref": ref}
    spec = specified_effort()
    observed = observed_effort()
    if observed:
        effort, source = observed, "observed"
    else:
        effort, source = (args.effort or None), ("stated" if args.effort else None)

    off_spec = None
    if observed and spec and observed != spec:
        if not args.wording:
            print(f"manifest: the setting in force is {observed!r}, but this run is "
                  f"specified to run under {spec!r} -- stopping. Ask the "
                  f"person to set /effort {spec} and say so, then call this again. "
                  f"Running off-spec is allowed but not recommended; to do it, draft "
                  f"{OFF_SPEC_WORDING_FILE} with an "
                  f"{OFF_SPEC_WORDING_NAMES['effort']!r} wording, have the person "
                  f"edit it and say it is confirmed, then pass --wording with it and "
                  f"--by with their name", file=sys.stderr)
            return 3
        if not args.by:
            print("manifest: --wording needs --by -- an off-spec condition is "
                  "recorded as the person's own decision, so it carries their name "
                  "the way a gate approval does", file=sys.stderr)
            return 2
        try:
            note, ref = off_spec_reason(args, "effort")
        except wording.WordingError as error:
            print(f"manifest: {error} (the reason is the person's "
                  f"sentence, so nothing is recorded until the file they "
                  f"confirmed can be read)", file=sys.stderr)
            return 3
        off_spec = {"specified": spec, "by": args.by, "at": now_iso(),
                    "note": note, "wording_ref": ref}

    incoming = {"model": args.model, "runtime": runtime,
                "runtime_claudecode_env": observed_runtime_env()}
    if model_off_spec:
        incoming["model_off_spec"] = model_off_spec
    if effort:
        incoming["effort"] = effort
        incoming["effort_source"] = source
    if off_spec:
        incoming["effort_off_spec"] = off_spec
    if args.session_boundaries:
        incoming["session_boundaries"] = args.session_boundaries
    # Where the operator's own settings live. Read like the setting and
    # unlike it in one way: nothing is compared and nothing is stopped, because a
    # person running this pipeline for their own work runs it in their own
    # environment, and a run that refused that would refuse the ordinary case.
    # What it buys is that a run carried in a bare environment says so.
    config_dir = observed_config_dir()
    incoming["runtime_config_dir"] = config_dir
    incoming["runtime_config_is_default"] = config_dir is None
    # And whether the operator's instruction documents were kept out of this
    # session, which the settings directory does not cover: pointing that
    # elsewhere moves the hooks, memories, skills and permissions and leaves the
    # documents in force. Two fields: the value as read, so a reader is not
    # taking this file's word for what another program does with it, and the
    # judgement, so the record is readable without knowing that rule.
    docs_env = observed_instruction_docs_env()
    incoming["runtime_instruction_docs_env"] = docs_env
    incoming["runtime_instruction_docs_disabled"] = instruction_docs_disabled(docs_env)
    # And which instruction documents the settings directory told the runtime to
    # skip -- a way to keep them out that, unlike the variable above, leaves the
    # automatic memory on. The settings file is read on the host by
    # containers/run.sh and arrives here as a variable; the value is kept as
    # written, and only the value, because which files it actually kept out is
    # the runtime's to decide.
    incoming["runtime_claude_md_excludes"] = observed_claude_md_excludes()
    operator = doc.setdefault("toolchain", {}).setdefault("operator", {})
    changed = [f"{k}: {operator[k]!r} -> {v!r}"
               for k, v in sorted(incoming.items())
               if k in operator and operator[k] != v]
    if changed:
        print("manifest: refusing to change an operator field already recorded -- "
              + "; ".join(changed)
              + " (a run records the conditions it was carried under; if the "
                "driver really changed, that is a different run)", file=sys.stderr)
        return 2
    added = sorted(k for k in incoming if k not in operator)
    operator.update(incoming)
    atomic_write(args.run, doc)
    if added:
        print(f"operator recorded: {', '.join(f'{k}={operator[k]}' for k in added)}")
    else:
        print("operator unchanged (all fields already recorded)")
    if operator.get("runtime") == RUNTIME_CLAUDE_CODE:
        print(f"  note: carried in Claude Code ({RUNTIME_ENV}="
              f"{operator.get('runtime_claudecode_env')!r}), so the model and the "
              f"setting were compared against this skill's frontmatter")
    else:
        print(f"  note: not carried in Claude Code ({RUNTIME_ENV} and {EFFORT_ENV} "
              f"are both unset here), so the frontmatter's model and setting are "
              f"a reference only -- the model is recorded as named and the "
              f"setting as stated, and neither was compared")
    if operator.get("effort_source") == "stated":
        # Not an error: some runtimes do not expose the setting, and a run there
        # is still usable. Say which kind of value is in the ledger, so a reader
        # does not take a report for a reading.
        print(f"  note: {EFFORT_ENV} is not set here, so the recorded setting is "
              f"what the person said, not what was read -- it cannot be checked "
              f"against the specified value")
    if "effort" not in operator:
        print("  note: no effort recorded yet -- the runtime does not expose it and "
              "none was given; ask the person and set it, or the run cannot say "
              "which setting it was carried under")
    # Said out loud even when nothing is wrong, for the reason the gate says its
    # own reading out loud: a reading that has quietly stopped happening looks
    # exactly like one that found nothing to say.
    if operator.get("runtime_config_is_default"):
        print(f"  note: {CONFIG_DIR_ENV} names no directory here, so this run is "
              f"recorded as carried under the runtime's default settings -- the "
              f"ordinary case, and not a fault")
    else:
        print(f"  note: settings directory recorded as "
              f"{operator.get('runtime_config_dir')!r} -- this run is not carried "
              f"under the runtime's default settings")
    # Said out loud in both directions, for the same reason as the line above.
    if operator.get("runtime_instruction_docs_disabled"):
        print(f"  note: {INSTRUCTION_DOCS_ENV}="
              f"{operator.get('runtime_instruction_docs_env')!r}, so this run is "
              f"recorded as carried with the operator's instruction documents kept "
              f"out of the session")
    else:
        print(f"  note: {INSTRUCTION_DOCS_ENV} names nothing that reads as off "
              f"here, so this run is recorded as carried with the operator's "
              f"instruction documents in force -- the ordinary case, and not a "
              f"fault")
    # Said out loud in both directions, for the same reason again.
    if operator.get("runtime_claude_md_excludes") is not None:
        print(f"  note: the settings directory's {CLAUDE_MD_EXCLUDES_KEY} is "
              f"recorded as {operator.get('runtime_claude_md_excludes')!r} -- the "
              f"instruction documents it names were set to be kept out of the "
              f"session")
    else:
        print(f"  note: the settings directory sets no {CLAUDE_MD_EXCLUDES_KEY} "
              f"that reached this tool, so none is recorded -- the ordinary case, "
              f"and not a fault")
    if model_off_spec:
        print(f"  note: recorded as off-spec on the model ({args.model} against "
              f"the specified {model_spec}) on {args.by}'s stated reason -- the "
              f"manifest keeps the reason beside the model, and no other output "
              f"prints it")
    if off_spec:
        print(f"  note: recorded as off-spec ({observed} against the specified "
              f"{spec}) on {args.by}'s stated reason -- the manifest keeps the "
              f"reason beside the setting, and no other output prints it")
    if "session_boundaries" not in operator:
        # Same shape as the fallback above: where the context was cut is the
        # person's to say, because the orchestrator cannot see how its runtime
        # handles the conversation. Without it, a run that was carried
        # straight through cannot be told apart from one cut at every stage, and
        # the two are not comparable.
        print("  note: no session_boundaries recorded yet -- ask the person and "
              "set it, or the run cannot say how its context was cut")
    return 0


def cmd_note_context_summary(args):
    """Record that the conversation carrying this run was summarized.

    A runtime folds the conversation up on its own schedule, and from the inside a
    conversation carried forward as a summary looks like one that was never
    broken, so the run cannot notice it by itself. The way out is
    the one the approver's name and the boundaries take: the person notices and
    says so, and the run writes down what they said.

    **Why it is not a count on a ledger entry.** A ledger entry is one stage
    execution, so there is nowhere to put a summary that happened during the
    run-up or between two stages; and a stage summarized mid-flight is redone from
    step 1 (`references/gates.md`), which throws away the attempt the summary
    happened in. The occasion worth recording is exactly the one a ledger entry
    would lose.

    Appends; never rewrites. Two calls mean two summaries -- this is a log of
    occasions, not a field whose value is being corrected, so recording the same
    occasion twice is a wrong count rather than a no-op. Nothing else in the run
    depends on the number: it is read afterwards, by someone asking what a run
    carried through one conversation is worth as evidence.
    """
    doc = load(args.run)
    operator = doc.setdefault("toolchain", {}).setdefault("operator", {})
    summaries = operator.setdefault("context_summaries", [])
    # The stage is written even when there is none, rather than left out: a reader
    # cannot tell an absent key from an unanswered question, and "not inside a
    # stage" is an answer.
    summaries.append({"at": now_iso(), "stage": args.stage or None})
    atomic_write(args.run, doc)
    during = f"during {args.stage}" if args.stage else "outside any stage"
    print(f"context summary recorded ({during}) -- {len(summaries)} so far in this run")
    return 0


def cmd_set_config_hash(args):
    # config_hash = hash of distribution-scope.yaml (the configuration's identity,
    # run-and-manifest.md / scope SKILL.md). Computing it here keeps the definition
    # in one place rather than trusting a caller-supplied value.
    doc = load(args.run)
    doc["run"]["config_hash"] = hash_path(args.from_)
    atomic_write(args.run, doc)
    print(f"config_hash set: {doc['run']['config_hash']}")
    return 0


# Which role a path implies. The index's ``role`` says **who put the file
# there**, so this table is keyed by producer, not by function: `checks/` and
# `overrides/` are the orchestrator's, everything a stage finalizes is a
# stage's (run-and-manifest.md, "Run directory layout").
ROLE_BY_PREFIX = (
    ("materials/", "material"),
    ("checks/", "orchestrator-output"),
    ("overrides/", "orchestrator-output"),
    # What the person was actually shown, written by the exit hook rather than by
    # anyone inside the run: the hook receives the turn's output from the harness,
    # so nothing in the model's control can rewrite it. It is its own
    # role because the table says *who put the file there*, and the hook is
    # neither the orchestrator nor a stage.
    ("screens/", "hook-output"),
    # What each stage 1 write put into the declaration, kept by the same exit
    # hook when the write is told: the screen carries one line of it, so the
    # lines themselves, the range and the content hash are kept here. The
    # hook's, for the reason screens/ is.
    ("scope-writes/", "hook-output"),
    # What the upstream reader's exit hook keeps when the person asks for a
    # passage: the verdict of each excerpt checked against the materials
    # (hashes and lengths, no quotation), and the reader's reading when the
    # person asked what the passages mean. A screen's excerpt is built from the
    # verdict, so the hook indexes it each time it writes it, as a screen is
    # indexed. The hook's, for the reason screens/ is.
    ("excerpt-checks/", "hook-output"),
    ("reader-readings/", "hook-output"),
    # Reference data particular to this run: not a stage's output, because
    # nothing in it depends on what the run detected. The
    # orchestrator builds it, so by this table's rule it is the orchestrator's.
    ("reference/", "orchestrator-output"),
    # The order a human gate presented its decision points in. The
    # orchestrator derives it, so by this table's rule it is the orchestrator's.
    # It is not `reference/`: that holds what the run is judged against, and an
    # ordering depends on what the run concluded. Keeping it is what makes "why
    # was it shown in that order" answerable after the run is closed, and it is
    # what the gate's own block is rebuilt from when a screen is checked.
    ("gate-ordering/", "orchestrator-output"),
    ("stages/", "stage-output"),
    ("report/", "stage-output"),
    # Report's other two places, outside report/ so that report/ holds only
    # what accompanies the distribution: the provided bytes (the
    # self-describing binaries) and the record of what was embedded in them.
    ("supplied/", "stage-output"),
    ("embedding-input/", "stage-output"),
    ("captured/", "stage-output"),
    ("instrumented-binaries/", "stage-output"),
)

# The human-gate records, the final gate's verdict, and the sign-off, which land
# at the run root. The verdict record is written whenever the final gate is
# decided; the attestation only when it was signed.
ROLE_BY_NAME = {
    "distribution-scope.yaml": "stage-output",
    "conclusion-result.json": "stage-output",
    "assessment-result.json": "stage-output",
    "report-result.json": "stage-output",
    "verification-result.json": "stage-output",
    "verdict-record.json": "stage-output",
    "attestation-record.json": "stage-output",
}


def role_for_path(rel):
    """The index role a path implies; an unrecognised path is refused.

    There is deliberately no fallback. The manifest is append-only, so a role
    written wrong cannot be corrected afterwards -- the same reason the
    ``versions`` map refuses a non-version value. A new kind of file in the run
    is a layout decision: add it to the table above and to run-and-manifest.md,
    rather than letting it land under whichever role happens to be the default.

    A prefix alone would also give a role to a contracted record at another
    record's place (``stages/conclusion-result.json`` is under ``stages/``), so
    those are refused first, by the table that says where each belongs
    (``validate.misplaced_record``).
    """
    from validate import misplaced_message, misplaced_record  # sibling; stdlib-only at import time
    belongs = misplaced_record(rel)
    if belongs is not None:
        raise ValueError(misplaced_message(rel, belongs))
    for prefix, role in ROLE_BY_PREFIX:
        if rel.startswith(prefix):
            return role
    if rel in ROLE_BY_NAME:
        return ROLE_BY_NAME[rel]
    raise ValueError(
        f"no index role for {rel!r}: not a known run location. The manifest is "
        "append-only, so an unrecognised path is refused rather than defaulted "
        "(run-and-manifest.md, Run directory layout)."
    )


def register_files(run, rels, role=None, origin=None, stage=None):
    """Add per-file index entries and recompute partition tree hashes.

    The schema requires ``role`` on every entry (enum
    material|stage-output|orchestrator-output|hook-output). When the caller does not state
    one it is derived from the path by ``role_for_path``, which refuses an
    unrecognised location instead of defaulting. Callable from finalize.py --
    registering a finalized stage output in the index is finalize's job (the
    single enforcement point), not a per-stage courtesy.
    """
    run = Path(run)
    doc = load(run)
    index = {f["path"]: f for f in doc.get("files", [])}

    for rel in rels:
        fp = run / rel
        if not fp.is_file():
            raise FileNotFoundError(f"not a file: {rel}")
        entry = {"path": rel, "content_hash": "sha256:" + hash_file_hex(fp)}
        entry["role"] = role or role_for_path(rel)
        if rel.startswith("materials/upstream"):
            entry["origin"] = "upstream"
        elif rel.startswith("materials/build-generated"):
            entry["origin"] = "build-generated"
        elif rel.startswith("materials/build-fetched"):
            entry["origin"] = "build-fetched"
        if origin:
            entry["origin"] = origin
        if stage:
            entry["stage"] = stage
        index[rel] = entry

    doc["files"] = [index[k] for k in sorted(index)]
    doc["partitions"] = _recompute_partitions(run)
    atomic_write(run, doc)
    return len(doc["files"])


def cmd_add_files(args):
    run = Path(args.run)

    rels = list(args.paths)
    if args.materials:
        mroot = run / "materials"
        if mroot.is_dir():
            for dirpath, dirnames, filenames in os.walk(mroot):
                dirnames.sort()
                for name in sorted(filenames):
                    fp = Path(dirpath) / name
                    if fp.is_file() and not fp.is_symlink():
                        rels.append(fp.relative_to(run).as_posix())

    try:
        total = register_files(run, rels, role=args.role, origin=args.origin, stage=args.stage)
    except (FileNotFoundError, ValueError) as e:
        print(f"manifest add-files: {e}", file=sys.stderr)
        return 2
    print(f"indexed {len(rels)} file(s); {total} total in index")
    return 0


def check_gate_enums(gate):
    """Fail closed (``ValueError``) if a ledger entry's gate ``kind``/``decision``
    fall outside the schema enums.

    The allowed values are read from ``schemas/v1/manifest.json`` ($defs.gate) so
    the ledger's write path and the schema keep one copy of the vocabulary -- no
    second value list to drift. Membership only; which decision goes with which
    stage is ``check_gate_of_stage``'s. A missing ``kind``/``decision`` is
    ``None``, in neither set, so absence also fails closed (the schema requires
    both).
    """
    from validate import default_schema_dir  # sibling; stdlib-only at import time
    schema = json.loads((default_schema_dir() / "manifest.json").read_text(encoding="utf-8"))
    props = schema["$defs"]["gate"]["properties"]
    kinds = set(props["kind"]["enum"])
    decisions = set(props["decision"]["enum"])
    bad = []
    if gate.get("kind") not in kinds:
        bad.append(f"kind={gate.get('kind')!r} not in {sorted(kinds)}")
    if gate.get("decision") not in decisions:
        bad.append(f"decision={gate.get('decision')!r} not in {sorted(decisions)}")
    if bad:
        raise ValueError("ledger gate outside schema enum -- " + "; ".join(bad))


# What a person's answer can be recorded as at a stage whose gate asks one
# (MANUAL_APPROVAL_STAGES). Every other stage advances by itself.
MANUAL_DECISIONS = ("approved", "needs-review", "blocked", "sent-back")


def gate_kind(stage):
    """The kind of ``stage``'s gate: it follows from the stage alone."""
    return "manual-approval" if stage in MANUAL_APPROVAL_STAGES else "auto-advance"


def auto_decision(outcome, carried):
    """The decision an auto-advance gate records: it follows from the stage's
    own result, so no caller chooses it."""
    if outcome != "success":
        return "failed-closed"
    return "carried-forward" if carried else "auto-advanced"


def check_gate_of_stage(entry):
    """Fail closed (``ValueError``) when a gate is not one its stage can record.

    A gate that advances by itself has one right kind and one right decision,
    and a person's gate is never recorded as having advanced by itself. The
    ledger is append-only, so a wrong one (an automatic stage recorded as
    ``approved``, by nobody) would stand for good; before the entry is written
    it is one more attempt at the record.
    """
    stage, outcome = entry.get("stage"), entry.get("outcome")
    gate = entry.get("gate") or {}
    kind, decision = gate.get("kind"), gate.get("decision")
    if kind != gate_kind(stage):
        raise ValueError(
            f"stage {stage!r} has the gate kind {gate_kind(stage)!r}, not {kind!r}. "
            f"Nothing was written; correct the gate and record again")
    if kind == "manual-approval":
        if decision not in MANUAL_DECISIONS:
            raise ValueError(
                f"stage {stage!r} asks a person, so its decision is what the person "
                f"answered ({', '.join(MANUAL_DECISIONS)}), not {decision!r}. "
                f"Nothing was written; correct the gate and record again")
        if decision == "approved" and outcome != "success":
            raise ValueError(
                f"stage {stage!r} is recorded as approved, but its outcome is "
                f"{outcome!r}. Nothing was written")
        if decision != "approved" and "attestation-record.json" in (
                entry.get("produced") or []):
            raise ValueError(
                f"the entry holds the signature record, which only an approval "
                f"makes, but its decision is {decision!r}. Nothing was written; "
                f"record it as approved")
        return
    carried = gate.get("carried_exceptions")
    if not isinstance(carried, list) and entry.get("exception_count"):
        raise ValueError(
            f"exception_count={entry['exception_count']!r} but the gate carries no "
            f"list: an auto-advance gate names each exception it carries forward "
            f"(gates.md, Carrying exceptions). Nothing was written; put "
            f"carried_exceptions in the gate file and record again")
    want = auto_decision(outcome, carried)
    if decision != want:
        raise ValueError(
            f"stage {stage!r} advances by itself, and this result is recorded as "
            f"{want!r}, not {decision!r}. Nothing was written; leave the decision "
            f"out (finalize_and_record.py fills it in) or give {want!r}, and "
            f"record again")


def check_completeness_and_markers(entry):
    """Fail closed (``ValueError``) when ``completeness`` and ``markers`` say
    different things: ``partial`` is a result something was left out of, and a
    marker names what."""
    completeness, markers = entry.get("completeness"), entry.get("markers")
    if completeness == "partial" and not markers:
        raise ValueError(
            "completeness is 'partial' but markers is empty: name what the result "
            "leaves out, or say 'complete'. An exception carried forward is not a "
            "reason to say 'partial'. Nothing was written")
    if completeness == "complete" and markers:
        raise ValueError(
            "completeness is 'complete' but markers name something the result "
            "leaves out: say 'partial', or leave markers empty. An exception "
            "carried forward is not a marker. Nothing was written")


def upstream_closure(stage):
    """Every stage that runs before ``stage`` on some path to it.

    Read from ``STAGE_PRECONDITIONS`` (immediate upstreams), followed back to
    stage 1, so the order lives in one table.
    """
    seen, todo = set(), list(STAGE_PRECONDITIONS.get(stage, {}).get("upstream", []))
    while todo:
        up = todo.pop()
        if up not in seen:
            seen.add(up)
            todo.extend(STAGE_PRECONDITIONS.get(up, {}).get("upstream", []))
    return seen


def check_send_back(gate, stage):
    """Fail closed (``ValueError``) on a send-back that does not say where to.

    A person's choice whose way on is ``send-back`` (gate-screens.json) is
    recorded as ``decision: sent-back`` with ``sent_back_to`` naming the stage
    the run goes again from: this gate's own stage or one before it. A
    send-back with no stage, a stage named without a send-back, a name that is
    no stage, and a stage after this gate's are all refused before anything is
    written, because the ledger cannot take an entry back.
    """
    decision, target = gate.get("decision"), gate.get("sent_back_to")
    if decision != "sent-back":
        if target is not None:
            raise ValueError(
                f"sent_back_to={target!r} is written only with decision sent-back "
                f"(decision is {decision!r})")
        return
    if target is None:
        raise ValueError(
            "a sent-back gate needs sent_back_to: the stage the person sent the "
            "run back to (--sent-back-to)")
    if target not in STAGE_PRECONDITIONS:
        raise ValueError(
            f"sent_back_to={target!r} is no stage ({sorted(STAGE_PRECONDITIONS)})")
    if target != stage and target not in upstream_closure(stage):
        raise ValueError(
            f"sent_back_to={target!r} does not run before {stage!r}: a gate sends "
            f"the run back to its own stage or one before it")


def open_send_backs(doc):
    """The send-backs still open: ``[(entry, target)]`` in ledger order.

    A send-back is open until the stage it names appends a ledger entry with a
    later ``seq`` -- the order of the append-only ledger is what closes it, so
    nothing is rewritten and no mark is added.
    """
    ledger = doc.get("ledger", [])
    found = []
    for e in ledger:
        gate = e.get("gate") or {}
        if gate.get("decision") != "sent-back":
            continue
        target = gate.get("sent_back_to")
        if not any(x.get("stage") == target and (x.get("seq") or 0) > (e.get("seq") or 0)
                   for x in ledger):
            found.append((e, target))
    return found


def check_exception_count(exception_count, gate):
    """Fail closed (``ValueError``) when a ledger entry's ``exception_count``
    disagrees with the exception list its gate carries.

    The same rule as ``check_run_consistency``'s I7, held at the write path as
    well. I7 runs after the entry is written, and the ledger is append-only, so a
    count it finds wrong stays wrong in that entry for good: the run stops, and
    only re-running the stage writes an entry that agrees (I7's note then names
    the old one). Checked here, before anything is written, the same mistake is
    one more attempt at the record rather than a stop.

    An entry whose gate carries no list -- a write-back -- states no length to
    compare against, and is not checked here, as I7 does not flag it either.
    """
    carried = (gate or {}).get("carried_exceptions")
    if not isinstance(carried, list):
        return
    if exception_count != len(carried):
        raise ValueError(
            f"exception_count={exception_count!r} but the gate carries "
            f"{len(carried)} exception(s): the count is the length of the carried "
            f"list (gates.md, Carrying exceptions). Nothing was written; give the "
            f"count the list's length and record again")


def _history_candidates(run, path):
    """Archived versions this path could have been set aside as.

    ``place_in_run.py`` archives a superseded version as
    ``.history/seq<N>-<final path's last component>``, with ``.2``/``.3``
    appended when that name is taken. Globbing on the basename bounds the read
    to the handful of versions of the same file.
    """
    base = PurePosixPath(path).name
    if not base:
        return []
    history = Path(run) / ".history"
    if not history.is_dir():
        return []
    return sorted(history.glob(f"seq*-{base}*"))


def check_displayed_evidence_resolves(run, gate, doc):
    """Fail closed unless every ground a gate showed resolves inside the run.

    A manual-approval gate records the materials it put in front of the person
    as path + content hash (`displayed.evidence`). Those bytes must
    still be reachable: a gate can name files under the workspace's
    `.work/obligations/`, outside the run entirely, whose bytes are in no part
    of the run -- and then the grounds a person approved on cannot be reopened.

    Resolving means one of two things:

      * the index carries that path with that content hash, or
      * an archived version under `.history/` carries those bytes.

    The second is not a loophole but the honest case: what a gate records is the
    bytes it *showed*, and what the index says is the bytes the run holds *now*.
    A stage that runs twice moves the shown version to `.history/`, which is
    deliberately outside the index (`references/run-and-manifest.md`), so
    demanding the index alone would refuse a correct run.

    Checked here, at the one write path, because "the gate relied on this" is a
    past event: written afterwards it is a reconstruction, not a record.
    """
    displayed = gate.get("displayed")
    if not isinstance(displayed, dict):
        return  # whether it is required at all is the schema's call
    indexed = {}
    for entry in doc.get("files", []):
        if isinstance(entry, dict):
            indexed[entry.get("path")] = entry.get("content_hash")
    unresolved = []
    for shown in displayed.get("evidence") or []:
        if not isinstance(shown, dict):
            continue  # shape is the schema's call
        path = shown.get("path")
        want = shown.get("content_hash")
        if not path or not want:
            unresolved.append(f"{path!r}: no path or no content_hash")
            continue
        if indexed.get(path) == want:
            continue
        archived = [c for c in _history_candidates(run, path)
                    if c.is_file() and hash_path(c) == want]
        if archived:
            continue
        if path in indexed:
            why = (f"the index carries it as {indexed[path]}, and no archived "
                   f"version under .history/ has these bytes")
        else:
            why = ("it is not in the index, and no archived version under "
                   ".history/ has these bytes")
        unresolved.append(f"{path!r} ({want}): {why}")
    if unresolved:
        raise ValueError(
            "the gate names grounds that do not resolve inside the run, so the "
            "entry was not appended. Show a file the run keeps -- a "
            "path outside the run, or one under .side/, cannot be reopened by "
            "whoever reads the run later:\n  " + "\n  ".join(unresolved))


def validator_interpreters():
    """Interpreters that might be able to run validate.py, best first.

    This module is stdlib-only and the pipeline runs it under the container's
    system python3, which has no jsonschema -- that lives in the helper venv. So
    the validation is not done here; it is handed to validate.py, the one place
    that knows how to validate, under an interpreter that can.
    """
    candidates = []
    told = os.environ.get("OSSLC_VALIDATOR_PYTHON")
    if told:
        candidates.append(told)
    candidates.append("/opt/helper-venv/bin/python")  # the container's
    candidates.append(sys.executable)                 # whoever is running us
    seen, ordered = set(), []
    for c in candidates:
        if c and c not in seen:
            seen.add(c)
            ordered.append(c)
    return ordered


def validate_document(doc, what="the ledger entry"):
    """Fail closed (``ValueError``) unless ``doc`` validates as a manifest.

    Checking only that the gate's ``kind`` and ``decision`` are in the schema's
    enums (check_gate_enums) lets a misspelled *field* go straight through --
    ``exceptions`` written where the schema says ``carried_exceptions`` is
    noticed only when a person reads the ledger. The schema's ``gate``
    sets ``additionalProperties: false``, so validating the whole document names
    the offending field instead.

    Validated before the write, so a refused entry leaves the run untouched. An
    interpreter that cannot validate is a refusal too, not a pass: "not checked"
    and "checked clean" must not look the same.
    """
    from validate import default_schema_dir  # sibling; stdlib-only at import time
    schema_dir = default_schema_dir()
    tmp = tempfile.NamedTemporaryFile(
        "w", suffix=".json", prefix="manifest-prospective-", delete=False,
        encoding="utf-8")
    try:
        json.dump(doc, tmp, ensure_ascii=False)
        tmp.close()
        validator = Path(__file__).resolve().parent / "validate.py"
        tried = []
        for python in validator_interpreters():
            try:
                proc = subprocess.run(
                    [python, str(validator), "--schema", "manifest",
                     "--schema-dir", str(schema_dir), tmp.name],
                    capture_output=True, text=True)
            except OSError as exc:
                tried.append(f"{python}: {exc.strerror or exc}")
                continue  # not an interpreter here; try the next candidate
            if proc.returncode == 0:
                return
            if proc.returncode == 1:
                raise ValueError(
                    f"{what} would make the manifest invalid against "
                    "schemas/v1/manifest.json, so it was not appended:\n"
                    + (proc.stdout or proc.stderr).strip())
            last = (proc.stderr or "").strip().splitlines()
            tried.append(f"{python}: {last[-1] if last else 'exit ' + str(proc.returncode)}")
        raise ValueError(
            f"no interpreter could validate the manifest, so {what} was not "
            "appended -- an unchecked append and a checked one must not look "
            "alike. Point OSSLC_VALIDATOR_PYTHON at an interpreter "
            "with jsonschema, or run under the container's "
            "/opt/helper-venv/bin/python. Tried: " + "; ".join(tried))
    finally:
        os.unlink(tmp.name)


# The kept-place check: the places the run keeps, checked against
# what their writers recorded. The writers are the set's scripts (finalize.py,
# place_in_run.py, this file, the screen hook); each records a file's content
# hash in the index as it puts the file in place. A file whose bytes no longer
# hash to that value, a file the index names that is gone, and -- at a gate and
# at the close -- a file in a kept place the index does not name, were written
# by something else. So is a ledger entry whose predecessor no longer hashes to
# what it recorded (`prev_entry_hash`). The check is a script's, never a
# model's, and it does not prevent a write; it stops the run from going on past
# one (the append below refuses, preconditions reports a gap, the signing screen
# is not drawn).
#
# What is not indexed, by design (references/run-and-manifest.md, "Not in the
# index"): the manifest itself, the README rendered from it, the transport
# archive under downloads/, and the drafts and superseded versions.
NOT_INDEXED_FILES = frozenset({"manifest.json", "README.md"})
NOT_INDEXED_DIRS = frozenset({".staging", ".side", ".history", "downloads"})
# What the first entry's prev_entry_hash holds: the hash of nothing.
CHAIN_START = "sha256:" + hashlib.sha256(b"").hexdigest()


def entry_hash(entry):
    """The content hash of one ledger entry, as the next entry records it.

    Canonical JSON (keys sorted, no insignificant whitespace, UTF-8), so a
    rewrite of any field -- a renamed key, a changed value -- changes it,
    and re-saving the same entry does not."""
    data = json.dumps(entry, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def chain_breaks(doc):
    """Each place the ledger's chain does not hold, as a sentence.

    Every entry carries `prev_entry_hash`: ``append_ledger_entry`` sets it. What
    it cannot see: a rewrite of the latest entry, which no later entry has
    recorded yet."""
    out = []
    ledger = doc.get("ledger") or []
    for i, e in enumerate(ledger):
        seq = e.get("seq", i + 1)
        if "prev_entry_hash" not in e:
            out.append(f"ledger seq {seq} carries no prev_entry_hash: the entry was "
                       "written by something other than manifest.py")
            continue
        want = entry_hash(ledger[i - 1]) if i else CHAIN_START
        if e["prev_entry_hash"] != want:
            what = (f"its predecessor (seq {ledger[i - 1].get('seq', i)})" if i
                    else "the start of the chain")
            out.append(f"ledger seq {seq} does not match {what}: an earlier entry "
                       "was rewritten, or this one was")
    return out


def kept_place_findings(run, doc=None, unindexed=True):
    """What in the run's kept places differs from what the writers recorded.

    Returns a list of sentences, empty when everything holds: index entries
    whose file is gone or hashes to something else, ledger chain breaks, and,
    with ``unindexed``, files in a kept place the index does not name. The
    append leaves the last kind out: between a script writing a file and the
    orchestrator indexing it (the material tree after stage 2 source, a
    reference built at the run-up) a file is legitimately not in the index
    yet, while at a gate and at the close everything kept is. A run whose
    ledger is still empty has had nothing recorded by the writers, so files
    outside the index are looked for once it has an entry."""
    run = Path(run)
    if doc is None:
        doc = load(run)
    out = []
    indexed = set()
    for f in doc.get("files") or []:
        rel = f.get("path")
        if not rel:
            continue
        indexed.add(rel)
        p = run / rel
        if not p.is_file():
            out.append(f"{rel}: the index names it, and it is not there")
        elif f.get("content_hash") and "sha256:" + hash_file_hex(p) != f["content_hash"]:
            out.append(f"{rel}: its bytes differ from the content hash its writer "
                       "recorded in the index")
    out += chain_breaks(doc)
    if unindexed and doc.get("ledger"):
        out += [f"{rel}: in a place the run keeps, and not in the index -- none "
                "of the set's writers put it there" for rel in unindexed_kept(run, doc)]
    return out


def unindexed_kept(run, doc):
    """The files in the run's kept places that the index does not name."""
    run = Path(run)
    indexed = {f.get("path") for f in doc.get("files") or []}
    out = []
    for p in sorted(run.rglob("*")):
        if not (p.is_file() or p.is_symlink()):
            continue
        rel = p.relative_to(run).as_posix()
        if rel in indexed or rel in NOT_INDEXED_FILES:
            continue
        if rel.split("/", 1)[0] in NOT_INDEXED_DIRS:
            continue
        out.append(rel)
    return out


def cmd_verify_kept(args):
    findings = kept_place_findings(args.run, unindexed=not args.no_unindexed)
    for f in findings:
        print(f"kept: {f}")
    if findings:
        print(f"verify-kept: {len(findings)} finding(s) -- something other than the "
              "set's writers changed what the run keeps. Do not go on: show the "
              "person these lines, and do not repair the files yourself.",
              file=sys.stderr)
        return 3
    print("verify-kept: the kept places hold what their writers recorded",
          file=sys.stderr)
    return 0


def check_produced_places(produced):
    """Fail closed (``ValueError``) when an entry's ``produced`` names a contracted
    record at another record's place.

    finalize and the index refuse such a file before it moves; this is the same
    table held at the ledger's door, which a hand-assembled entry
    (``manifest.py append-ledger``) or ``--also-produced`` reaches without
    passing finalize. The ledger is append-only, so a ``produced`` path written
    wrong stays in that entry for good.
    """
    from validate import misplaced_message, misplaced_record  # sibling; stdlib-only at import time
    for rel in produced or []:
        belongs = misplaced_record(rel)
        if belongs is not None:
            raise ValueError("the ledger entry was not appended: "
                             + misplaced_message(rel, belongs))


def append_ledger_entry(run, entry):
    """Append one ledger entry, assigning ``seq``; never mutates prior ones.

    Returns the assigned ``seq``. Importable so finalize_and_record.py records
    through the same append-only path (the ledger is written in one place). The
    new entry's gate is checked against the schema enums here -- the single write
    path is the one place a retired value like ``advanced`` can be stopped
    before it reaches the append-only ledger -- and its ``exception_count``
    against the list the gate carries (``check_exception_count``). It fails
    closed before any file I/O,
    so a rejected entry leaves the run untouched; past entries are never
    re-checked (they are not re-appended).

    The setting this stage ran under is stamped here, read rather than passed: it
    is a reading, and a reading the orchestrator retypes is a report.
    Here rather than in the CLI wrapper because this is the one write path --
    ``finalize_and_record.py`` imports this function and never goes through that
    wrapper. Left out where the runtime does not expose the setting, so the field
    stays optional.
    """
    doc = _prospective_ledger(run, entry)
    atomic_write(run, doc)
    return entry["seq"]


def check_ledger_entry(run, entry, displayed_evidence=True):
    """Run every check ``append_ledger_entry`` runs, and write nothing.

    Raises the same ``ValueError`` the append would. ``entry`` is not changed
    (the checks work on a copy). The caller is a tool that has more to do before
    the append -- ``finalize_and_record.py`` moves the staged files out of
    ``.staging/`` first -- and has to know the entry will be taken before it does
    any of that: a refusal after the move leaves files finalized with no entry
    naming them.

    ``displayed_evidence=False`` leaves out the one check that reads files the
    caller is about to put in place (the grounds a gate showed): before the move
    they may not be where the check looks. The append runs it.
    """
    _prospective_ledger(run, copy.deepcopy(entry),
                        displayed_evidence=displayed_evidence)


def check_ledger_invariants(run, doc):
    """Refuse (``ValueError``) an entry the run's consistency check would stop
    the run for.

    ``check_run_consistency.py`` reads the ledger after the entry is in it, and
    an append-only ledger cannot take the entry back, so a slip it finds in an
    entry -- a hash copied wrong, a mistyped exception id, a time from another
    stage -- is a stop. Its own functions are asked here, before the entry is
    written, over the last entry of ``doc``. Only what that entry adds is
    refused: a fault an earlier entry already holds is the check's to report,
    and must not keep the run from recording what comes after.
    """
    import check_run_consistency as consistency  # sibling; it imports this module
    run = Path(run)
    entry = doc["ledger"][-1]
    # The result as it will stand once this stage is finalized: the staged file
    # while there is one, the final one after the move.
    aggregation = "stages/aggregation-result.json"
    results = {aggregation: consistency.load_json(run / ".staging" / aggregation)
               or consistency.load_json(run / aggregation)}
    before = dict(doc, ledger=doc["ledger"][:-1])
    found = []
    for check in (consistency.inv_i5_inputs_hash_recompute,
                  consistency.inv_i8_resolutions_reference_carried,
                  consistency.inv_i9_dispositions_were_displayed,
                  consistency.inv_i11_ledger_times_move_forward,
                  consistency.inv_i12_aggregation_exceptions_are_per_match):
        known = set(check(run, {"manifest": before, "result_docs": results})[0])
        found += [line for line in
                  check(run, {"manifest": doc, "result_docs": results})[0]
                  if line not in known]
    foreign = consistency.foreign_spellings(run)
    found += consistency.unopenable_addresses("the entry", entry, foreign)
    if found:
        raise ValueError(
            "the ledger entry was not appended: the run's own check would stop "
            "the run for it. Nothing was written; correct the result-meta or the "
            "gate, and record again:\n  " + "\n  ".join(found))


def _prospective_ledger(run, entry, displayed_evidence=True):
    """The manifest with ``entry`` appended, checked and validated, not written.

    Fills in ``entry``'s stamps (``effort_observed``, ``tool``,
    ``prev_entry_hash``, ``seq``) as the append records them.
    """
    check_gate_enums(entry.get("gate") or {})
    check_send_back(entry.get("gate") or {}, entry.get("stage"))
    check_exception_count(entry.get("exception_count"), entry.get("gate") or {})
    check_gate_of_stage(entry)
    check_completeness_and_markers(entry)
    check_produced_places(entry.get("produced"))
    doc = load(run)
    if displayed_evidence:
        check_displayed_evidence_resolves(run, entry.get("gate") or {}, doc)
    observed = observed_effort()
    if observed and "effort_observed" not in entry:
        entry["effort_observed"] = observed
    # Which version this stage passed under, read rather than passed, for the
    # same reason: a run may go on under a fixed version.
    installed = installed_tool()
    if installed and "tool" not in entry:
        entry["tool"] = installed
    # The kept-place check: nothing is appended over kept places that no longer
    # hold what their writers recorded, or over a ledger whose chain is broken
    # -- the entry would vouch for what nobody wrote.
    findings = kept_place_findings(run, doc, unindexed=False)
    if findings:
        raise ValueError(
            "the ledger entry was not appended: what the run keeps differs from "
            "what the set's writers recorded, so something else wrote it. "
            "Show the person these lines and do not repair "
            "the files yourself:\n  " + "\n  ".join(findings))
    ledger = doc.get("ledger") or []
    entry["prev_entry_hash"] = entry_hash(ledger[-1]) if ledger else CHAIN_START
    seqs = [e.get("seq", 0) for e in ledger]
    entry["seq"] = (max(seqs) + 1) if seqs else 1
    doc.setdefault("ledger", []).append(entry)
    validate_document(doc)
    check_ledger_invariants(run, doc)
    return doc


def cmd_append_ledger(args):
    entry = json.loads(Path(args.entry).read_text(encoding="utf-8"))
    seq = append_ledger_entry(args.run, entry)
    print(f"appended ledger seq={seq} stage={entry.get('stage')}")
    return 0


def latest_for_stage(doc, stage):
    matches = [e for e in doc.get("ledger", []) if e.get("stage") == stage]
    return matches[-1] if matches else None


def cmd_freshness(args):
    doc = load(args.run)
    latest = latest_for_stage(doc, args.stage)
    if latest is None:
        print("stale")  # never run
        return 0
    if any(target == args.stage for _, target in open_send_backs(doc)):
        # A person sent the run back to this stage: its inputs have not moved,
        # but what was made from them was not taken, so it goes again.
        print("stale")
        return 0
    if any(stop.get("made_by") == args.stage
           and not made_after_failed_call(Path(args.run), doc, stop)
           for stop in open_stops(doc) if stop.get("call")):
        # A call failed in this stage and stopped the run, and nothing finished
        # the stage after it: what the call was to write may be missing, so the
        # stage goes again even where its inputs have not moved.
        print("stale")
        return 0
    prev = latest.get("inputs_hash")
    print("up-to-date" if (prev is not None and prev == args.inputs_hash) else "stale")
    return 0


def _upstream_gaps(doc, stage):
    """List the unmet upstream-success preconditions for ``stage``.

    An open send-back to a stage before this one is a gap too: the person sent
    the run back there, so nothing after it goes on until it has gone again.
    Immediate upstreams are not enough for this one -- the stages between keep
    their approved entries -- so the whole of what runs before is read.
    """
    gaps = []
    before = upstream_closure(stage)
    for sent, target in open_send_backs(doc):
        if target in before:
            gaps.append(
                f"the person sent the run back to {target!r} at {sent.get('stage')!r}'s "
                f"gate (seq={sent.get('seq')}); {target!r} goes again before {stage!r}")
    for up in STAGE_PRECONDITIONS[stage].get("upstream", []):
        latest = latest_for_stage(doc, up)
        if latest is None:
            gaps.append(f"upstream stage {up!r} has no ledger entry (not run yet)")
            continue
        if latest.get("outcome") != "success":
            gaps.append(
                f"upstream stage {up!r} did not succeed "
                f"(seq={latest.get('seq')}, outcome={latest.get('outcome')!r})"
            )
            continue
        if up in MANUAL_APPROVAL_STAGES:
            decision = (latest.get("gate") or {}).get("decision")
            if decision != "approved":
                gaps.append(
                    f"upstream manual-approval stage {up!r} is not approved "
                    f"(seq={latest.get('seq')}, decision={decision!r})"
                )
                continue
        if up == "report":
            gaps += _report_plan_gaps(doc, latest)
    return gaps


REPORT_DECISIONS = "overrides/report.json"


def _report_plan_gaps(doc, entry):
    """Stage 9 report stops for a person twice: before the build, on the plan,
    and after it, on what was built. Its one ledger entry records both, and the
    approval of what was built alone does not let stage 10 start -- the person
    has to have decided what the build would take, too."""
    plan = (entry.get("gate") or {}).get("plan")
    if not plan:
        return [f"stage 'report' (seq={entry.get('seq')}) records no approval of "
                f"its plan (gate.plan): the deliverables were approved without the "
                f"person deciding, before the build, what they would carry"]
    ref = plan.get("ref") or {}
    indexed = {f.get("path"): f.get("content_hash") for f in doc.get("files", [])}
    if ref.get("path") != REPORT_DECISIONS:
        return [f"stage 'report' (seq={entry.get('seq')}) names "
                f"{ref.get('path')!r} as its plan approval, not {REPORT_DECISIONS}"]
    if indexed.get(REPORT_DECISIONS) != ref.get("content_hash"):
        return [f"stage 'report' (seq={entry.get('seq')}) records the plan approval "
                f"{ref.get('content_hash')!r}, but the index holds "
                f"{indexed.get(REPORT_DECISIONS)!r} for {REPORT_DECISIONS}: the "
                f"decisions changed after the stage was recorded"]
    return []


def _special_gaps(run, doc, stage):
    """List the unmet special (run-state) preconditions for ``stage``."""
    gaps = []
    for rule in STAGE_PRECONDITIONS[stage].get("special", []):
        if rule == "captured-incorporated":
            # One definition of "captured involved files are in materials": reuse
            # check_run_consistency's I2 so the precondition (before the stage) and
            # the acceptance check (after it) never drift. Lazy import keeps the
            # other subcommands independent of that module.
            from check_run_consistency import inv_i2_captured_in_materials, load_json
            run_dir = Path(run)
            trace = load_json(run_dir / "stages" / "trace-result.json")
            # Every invariant returns (violations, note); only the violations
            # are gaps (reading the pair as a list would make the note a gap).
            violations, _note = inv_i2_captured_in_materials(
                run_dir, {"trace": trace, "manifest": doc})
            for v in violations:
                body = v[len("I2 "):] if v.startswith("I2 ") else v
                gaps.append(
                    "captured build files must be incorporated into materials before "
                    "interpretation -- " + body
                )
        elif rule == "operator-recorded":
            # A run has to name the conditions it was carried under. The
            # operator fields are append-only, so any stage that ran before they
            # were recorded stays unattributable: if set-operator is first called
            # during stage 8, stages 1 to 7 are left with no named conditions and
            # no honest way to add them after the fact. Checking it at the first
            # stage is what prevents that -- the note set-operator prints is easy
            # to walk past,
            # a stage that will not start is not.
            # session_boundaries is here for the same reason: since
            # one stage per session is a default rather than a rule, how the
            # context was cut is not implied by the canon, and a run that
            # cannot say it cannot be compared with one cut differently. Asking
            # at the first stage is what keeps it answerable -- the field is
            # append-only too.
            operator = (doc.get("toolchain") or {}).get("operator") or {}
            missing = [f for f in ("model", "effort", "session_boundaries")
                       if not operator.get(f)]
            if missing:
                gaps.append(
                    "the run must record who is driving it before its first "
                    "stage -- missing " + ", ".join(missing)
                    + " (scripts/manifest.py set-operator --run <run-dir> "
                      "--model <model> --effort <setting> "
                      "--session-boundaries <where the context is cut>)"
                )
        elif rule == "obligation-mapping-checked":
            # The run-up checks the fetched obligation database against the
            # mapping tables the plugin ships. Without this nothing would depend
            # on its having happened: the result is spoken on screen and written
            # into the run notes, and stage 1 would start either way. The attribute
            # half is the costly one to skip -- an attribute with no
            # row changes no action, so the obligation reads lighter than it is
            # and reaches nobody. Asking here is what makes skipping cost the
            # stage instead of nothing. What is required is that the
            # check ran against *this* database and these tables, not that it
            # passed: an uncovered atom falls to manual-review, which is the safe
            # direction, and the tables must not be edited mid-run anyway.
            # Lazy import for the same reason as above.
            from obligation_mapping import gaps as mapping_gaps
            gaps.extend(mapping_gaps(run, doc))
        else:
            gaps.append(f"unknown special precondition {rule!r}")
    return gaps


def _condition_gaps(doc, model_id):
    """The conditions the run recorded, against the ones in force now.

    A condition persists across sessions, so another skill's gate can leave it
    lower between two stages of the same run, and the run would carry those
    stages under conditions it does not name. The comparison is against what the
    run recorded, not against the specified value: a run the person deliberately
    carried off-spec keeps going, and what is caught is the *change*. Nothing is
    compared when the recorded value was the person's report rather than a
    reading, or when this runtime does not expose the setting.

    **The model is compared the same way**. A run cuts its
    context at every stage by default, so it spans sessions, and a
    model chosen in one session lingers as the next one's default -- a path that
    can carry a whole session off-spec. There is no
    variable to read here either, so what is compared is the name the caller gives
    for itself, which is what changed when the model changed.

    **Comparing against the record makes this stricter than the opening check, and
    that is right.** ``classify_model`` compares by family when the value it is
    given is an alias and in full when it is an identifier, so ``set-operator``,
    which holds an alias from the frontmatter, lets any generation of the specified
    family open a run -- and this comparison, which holds the identifier the run
    recorded, counts a new generation as a change. A run that recorded one
    generation and carried a later stage on another cannot say which model it was
    measured on, which is the whole point of recording it.
    """
    operator = doc.get("toolchain", {}).get("operator", {})
    gaps = []
    recorded_runtime = operator.get("runtime")
    runtime = observed_runtime()
    if recorded_runtime and recorded_runtime != runtime:
        gaps.append(f"this run recorded the runtime {recorded_runtime!r}, but this "
                    f"stage is about to run in {runtime!r} -- its conditions "
                    f"changed mid-run; carry it on in the runtime it "
                    f"opened in, or open a new run")
    recorded_model = operator.get("model")
    if recorded_model and classify_model(model_id, recorded_model) == "off-spec":
        switch = (f"set /model {recorded_model}" if runtime == RUNTIME_CLAUDE_CODE
                  else f"switch the agent back to {recorded_model}")
        gaps.append(f"the model in force is {model_id!r}, but this run recorded "
                    f"{recorded_model!r} -- its conditions changed mid-run; "
                    f"{switch} and try again, or "
                    f"open a new run")
    gaps.extend(_config_dir_gaps(doc))
    gaps.extend(_instruction_docs_gaps(doc))
    gaps.extend(_claude_md_excludes_gaps(doc))
    if operator.get("effort_source") != "observed":
        return gaps
    observed = observed_effort()
    recorded = operator.get("effort")
    if not observed or observed == recorded:
        return gaps
    gaps.append(f"the setting in force is {observed!r}, but this run recorded "
                f"{recorded!r} -- its conditions changed mid-run; set "
                f"/effort {recorded} and try again, or open a new run")
    return gaps


def _config_dir_gaps(doc):
    """Where the settings are now, against where the run recorded them.

    Recording it once at the run-up says only where the *first* session stood. A
    run spans sessions by default, and the environment is chosen when
    a session is opened, so a later stage can be carried somewhere else without
    anything in the record changing. That is the one failure this field exists to
    rule out: a run recorded as carried without the operator's own settings,
    whose stage 5 was carried with them.

    Nothing is compared before the run has recorded its operator (the start-up
    records it, this field with it). What is caught is the *change*,
    not the value: carrying a run under one's own settings is the ordinary case
    and is never a gap on its own.
    """
    operator = doc.get("toolchain", {}).get("operator", {})
    if "runtime_config_is_default" not in operator:
        return []
    recorded = operator.get("runtime_config_dir")
    in_force = observed_config_dir()
    if in_force == recorded:
        return []
    return [f"the settings in force are {_config_dir_said(in_force)}, but this run "
            f"recorded {_config_dir_said(recorded)} -- the environment it is "
            f"carried in changed mid-run; set {CONFIG_DIR_ENV} back to "
            f"what the run recorded and try again, or open a new run"]


def _instruction_docs_gaps(doc):
    """Whether the instruction documents are in force now, against what the run
    recorded.

    The same failure as `_config_dir_gaps` rules out, one field over: a run
    recorded as carried without the operator's own notes on how to work, whose
    later stages were carried with them. Nothing is compared where the
    run has no record of it, and the *change* is the gap -- carrying a run with
    one's own documents in force is the ordinary case.
    """
    operator = doc.get("toolchain", {}).get("operator", {})
    if "runtime_instruction_docs_disabled" not in operator:
        return []
    recorded = bool(operator.get("runtime_instruction_docs_disabled"))
    in_force = instruction_docs_disabled()
    if in_force == recorded:
        return []
    return [f"the operator's instruction documents are "
            f"{'kept out of' if in_force else 'in force in'} this session, but "
            f"this run recorded them as "
            f"{'kept out' if recorded else 'in force'} -- the environment it is "
            f"carried in changed mid-run; set {INSTRUCTION_DOCS_ENV} "
            f"back to what the run recorded and try again, or open a new run"]


def _claude_md_excludes_gaps(doc):
    """The settings' `claudeMdExcludes` now, against what the run recorded.

    One field over from `_instruction_docs_gaps`, for the setting that keeps the
    documents out while leaving the automatic memory on. Nothing is compared
    where the run has no record of it,
    and the *change* is the gap -- a run carried with no such setting is the
    ordinary case.
    """
    operator = doc.get("toolchain", {}).get("operator", {})
    if "runtime_claude_md_excludes" not in operator:
        return []
    recorded = operator.get("runtime_claude_md_excludes")
    in_force = observed_claude_md_excludes()
    if in_force == recorded:
        return []
    return [f"the settings directory's {CLAUDE_MD_EXCLUDES_KEY} is now "
            f"{in_force!r}, but this run recorded {recorded!r} -- the environment "
            f"it is carried in changed mid-run; open the session with "
            f"the settings the run recorded and try again, or open a new run"]


def _config_dir_said(value):
    """A settings directory as a person reads it, with the absent case named.

    "None" is not an answer a reader can act on, so the default is said as what it
    is rather than as the lack of a value (the shape empty answers take elsewhere
    in the run).
    """
    return repr(value) if value else "the runtime's default settings"


def cmd_preconditions(args):
    doc = load(args.run)
    stage = args.stage
    if stage not in STAGE_PRECONDITIONS:
        print(f"manifest preconditions: unknown stage {stage!r}", file=sys.stderr)
        return 2
    gaps = (_upstream_gaps(doc, stage) + _special_gaps(args.run, doc, stage)
            + _condition_gaps(doc, args.model_id)
            + [f"kept place changed outside the set's writers: {f}"
               for f in kept_place_findings(args.run, doc, unindexed=False)])
    for g in gaps:
        print(f"preconditions: {g}")
    if gaps:
        print(f"preconditions: {stage} unsatisfied ({len(gaps)} gap(s))", file=sys.stderr)
        return 1
    print(f"preconditions: {stage} satisfied", file=sys.stderr)
    return 0


def cmd_status(args):
    doc = load(args.run)
    run = doc.get("run", {})
    print(f"coordinate: {run.get('coordinate')}")
    print(f"purl: {run.get('package', {}).get('purl')}")
    print(f"files indexed: {len(doc.get('files', []))}")
    led = doc.get("ledger", [])
    if not led:
        print("ledger: (empty)")
        return 0
    print("ledger:")
    for e in led:
        gate = e.get("gate", {})
        to = f"(to {gate['sent_back_to']})" if gate.get("sent_back_to") else ""
        print(
            f"  seq={e.get('seq')} stage={e.get('stage')} "
            f"outcome={e.get('outcome')} completeness={e.get('completeness')} "
            f"gate={gate.get('kind')}:{gate.get('decision')}{to}"
        )
    for sent, target in open_send_backs(doc):
        print(f"open send-back: the person sent the run back to {target} at "
              f"{sent.get('stage')}'s gate (seq={sent.get('seq')}); go again from "
              f"{target}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="manifest.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init")
    p.add_argument("--runs-root", required=True,
                   help="the runs root (.work/runs); the "
                        "run's own directory is made under it and printed back")
    p.add_argument("--coordinate", required=True)
    p.add_argument("--purl", required=True)
    p.add_argument("--name")
    p.add_argument("--version")
    p.add_argument("--approver",
                   help='the run\'s approver as "Name <email>"; shown for '
                        "confirmation at each manual-approval gate")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("list-runs")
    p.add_argument("--runs-root", required=True)
    p.add_argument("--coordinate", required=True)
    p.set_defaults(func=cmd_list_runs)

    p = sub.add_parser("set-toolchain")
    p.add_argument("--run", required=True)
    p.add_argument("--from", dest="from_", required=True)
    p.set_defaults(func=cmd_set_toolchain)

    p = sub.add_parser("add-versions")
    p.add_argument("--run", required=True)
    p.add_argument("--from", dest="from_", required=True,
                   help="a fetch script's printed block (its 'versions' object is recorded)")
    p.set_defaults(func=cmd_add_versions)

    p = sub.add_parser("set-operator")
    p.add_argument("--run", required=True)
    p.add_argument("--model", required=True,
                   help="the model driving the steps, as it names itself "
                        "(the identifier, claude-<family>-<generation>)")
    p.add_argument("--effort",
                   help="the setting, for a runtime that does not expose it; when "
                        f"{EFFORT_ENV} is set it is read from there instead and "
                        "this is ignored")
    p.add_argument("--wording", type=Path,
                   help="the file the person confirmed, carrying their reason for "
                        f"running off-spec ({OFF_SPEC_WORDING_FILE}; the names in "
                        f"it are "
                        + " and ".join(repr(n) for n in
                                       sorted(OFF_SPEC_WORDING_NAMES.values()))
                        + "). Without it an off-spec model or setting stops the "
                          "run. There is no flag that takes the sentence itself: "
                          "the reason is the person's, so it arrives from the file "
                          "they confirmed and no path exists along which it could "
                          "be reworded on the way in")
    p.add_argument("--by",
                   help="who stated that reason (the same spelling as a gate "
                        "approval); required with --wording")
    p.add_argument("--session-boundaries", choices=SESSION_BOUNDARY_VALUES,
                   help="where this run cuts its context; ask the person -- the "
                        "orchestrator cannot see how the runtime handles the "
                        "conversation")
    p.set_defaults(func=cmd_set_operator)

    p = sub.add_parser("note-context-summary")
    p.add_argument("--run", required=True)
    p.add_argument("--stage", choices=sorted(STAGE_PRECONDITIONS),
                   help="the stage being driven when the person said the "
                        "conversation had been summarized; leave it off for the "
                        "run-up and for between two stages")
    p.set_defaults(func=cmd_note_context_summary)

    p = sub.add_parser("set-config-hash")
    p.add_argument("--run", required=True)
    p.add_argument("--from", dest="from_", required=True)
    p.set_defaults(func=cmd_set_config_hash)

    p = sub.add_parser("add-files")
    p.add_argument("--run", required=True)
    p.add_argument("--role", choices=["material", "stage-output", "orchestrator-output",
                                      "hook-output"])
    p.add_argument("--origin", choices=["upstream", "build-generated", "build-fetched"])
    p.add_argument("--stage")
    p.add_argument("--materials", action="store_true", help="rescan materials/ and add every file")
    p.add_argument("paths", nargs="*", help="explicit relative paths to index")
    p.set_defaults(func=cmd_add_files)

    p = sub.add_parser("append-ledger")
    p.add_argument("--run", required=True)
    p.add_argument("--entry", required=True)
    p.set_defaults(func=cmd_append_ledger)

    p = sub.add_parser("freshness")
    p.add_argument("--run", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--inputs-hash", required=True)
    p.set_defaults(func=cmd_freshness)

    p = sub.add_parser("preconditions")
    p.add_argument("--run", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--model-id", required=True,
                   help="the model about to run this stage, as it names itself. "
                        "Required rather than optional: a stage whose model was "
                        "never named has not had its conditions checked, and a "
                        "missing flag is a fact about the call, not a gap in the "
                        "run -- so it exits 2 (usage) rather than joining the "
                        "gaps, which would say the preconditions are unsatisfied "
                        "when they are simply unknown")
    p.set_defaults(func=cmd_preconditions)

    p = sub.add_parser("status")
    p.add_argument("--run", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("verify-kept",
                       help="check the kept places against what their writers "
                            "recorded, and the ledger's chain; "
                            "run before putting a gate on screen. Exit 0 holds / "
                            "3 findings")
    p.add_argument("--run", required=True)
    p.add_argument("--no-unindexed", action="store_true",
                   help="leave out files not in the index (between a script "
                        "writing a file and its indexing, as the append does)")
    p.set_defaults(func=cmd_verify_kept)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as e:
        print(f"manifest: {e}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"manifest: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
