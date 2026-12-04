#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render where the run stopped as the block the stop screen pastes.

When a check stops the run, the screen has to say which side is at fault, what
did not hold, where it was found, what the person's decisions are now, and that
the run is still open -- and every one of those is a value the run holds:
``run_stop.py record`` wrote it into ``manifest.json``'s ``stops`` from the
check's own report. A screen written in prose instead would have the orchestrator
guess the cause and retype the path, and a person who has finished every
judgment then reads a stop at the last stage as their own mistake.
So this module builds the values, the screen pastes the block unchanged, and
``check_screen_vs_stopped.py`` rebuilds it from the same records to compare.

**One block per stop.** A check that stopped the run is one entry; two checks
that stopped it at once are two entries and two screens, because the fix and the
side at fault differ between them (gates.md, Say where the run stopped).

**It fails closed on a file that moved.** The entry names the file the finding is
in by path and content hash; if the bytes on disk now hash to something else,
the block would show a hash for a file that no longer holds what was found, so it
is not built.

**A call that stopped the run is shown by its tool**:
the row *Where it was found* names the record the call checked, or else the
tool itself, with the content hash recorded at the stop and how the call ended.
These are not checked against the bytes on disk: a fixed version is expected to
change the tool, and the block is put up again over that version.

**Nothing in a block is written here.** Every word comes from the orchestrator's
``references/screen-names.md``; this module holds no copy. The sentences around
the block are the orchestrator's to write outside it.

CLI:
  render_run_stopped.py --run <run-dir> --names <screen-names.md> [--stop N] [--out <path>]

``--stop`` names the entry; without it, the latest stop still open. Exit 0 =
block written; 1 = no such stop, an input missing or malformed, a name missing
from the table, or a file whose bytes moved (fail closed); 2 = usage error.
Stdlib only, read-only apart from --out.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import run_stop  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402
from manifest import MANUAL_APPROVAL_STAGES  # noqa: E402

BLOCK_ID = "run/stopped"

STATE_FOR_CAUSE = {
    "tool-output": "value.state.waiting-fix",
    "declaration": "value.state.waiting-declaration",
    "environment": "value.state.waiting-environment",
    "human-judgement": "value.state.waiting-answer",
}

# A stop the run may now go on from, by the cause whose "fixed" the tool can
# tell from a recorded hash (run_stop.may_go_on): a different skill for the
# tool's output, a changed declaration for the declaration. The block is put up
# again on resuming before the re-run, and a state still saying "waiting for a
# fixed version" there contradicts the re-run the same screen announces. An
# environment stop is left out: it may always be tried again, so "fixed" is
# never known, and it stays waiting until the re-run passes.
STATE_GOING_ON = {
    "tool-output": "value.state.fixed-installed",
    "declaration": "value.state.declaration-changed",
}
# The same, for a failed call's stop whose stage was made after the call
# failed (``run_stop.keeps_as_made``): the run goes on from where it stopped,
# so the state names no stage to re-run from.
STATE_GOING_ON_KEPT = "value.state.fixed-installed.kept"


def state_value(run, stop, name):
    """The block's state: still waiting, or going on and from which stage.

    Read the same way ``run_stop.py status`` reads it, so the block and the
    exit code that sent the run on never disagree."""
    if stop["check"] in stop_causes.ENDS_THE_RUN:
        return name("value.state.ended")
    going_on = STATE_GOING_ON.get(stop["cause"])
    if going_on:
        may, _ = run_stop.may_go_on(run, stop)
        if may and run_stop.keeps_as_made(run, stop):
            return name(STATE_GOING_ON_KEPT)
        stage = run_stop.rerun_from(run, stop) if may else None
        if stage is not None:
            return f"{name(going_on)} {name(f'stage.{stage}')}"
    return name(STATE_FOR_CAUSE[stop["cause"]])

def holds_key(check):
    """The name table's key for a check: its catalog key with dots for slashes,
    lower-cased, since the table's keys are (an invariant's id is ``I16``)."""
    return "holds." + check.replace("/", ".").lower()


# The block's "what did not hold" row for check_run_consistency.py's
# invariants: one name for the family, as the sentences above it say one kind
# of fault (the run's records disagree). Each invariant's own condition is a
# developer's sentence ("based_on pointers resolve") the person cannot act on,
# so it goes only into the lines a person who asks how to report pastes.
HOLDS_CONSISTENCY = "holds.consistency"


def shown_holds_key(check):
    """The name the block shows for a check: the family's for an invariant."""
    return HOLDS_CONSISTENCY if check.startswith("consistency/") else holds_key(check)


# The keys this renderer takes from the name table, which has to carry exactly
# these. The families (stages, causes, checks, units) are listed from the sets
# they name, so a check added to the catalog without a name is a key with no
# row, and the render stops on it rather than putting an unnamed value on screen.
KEYS = (("title.stopped",
         "label.subject", "label.run-address", "label.after", "label.cause",
         "label.tool", "label.holds", "label.found", "label.kept", "label.state",
         "value.kept.none", "value.kept.undecided", "value.found.first",
         "value.found.exit")
        + tuple(f"value.cause.{c}" for c in stop_causes.CAUSES)
        + tuple(sorted(set(STATE_FOR_CAUSE.values())))
        + tuple(sorted(set(STATE_GOING_ON.values())))
        + (STATE_GOING_ON_KEPT,)
        + ("value.state.ended",)
        + tuple(f"value.kept.{s}" for s in stop_causes.STAGE_ORDER
                if s in MANUAL_APPROVAL_STAGES and s != "verification")
        + tuple(f"stage.{s}" for s in stop_causes.STAGE_ORDER)
        + tuple(holds_key(key) for key in stop_causes.CATALOG)
        + (HOLDS_CONSISTENCY,)
        + tuple(f"unit.{u}.{n}" for u in stop_causes.UNITS for n in ("one", "many")))


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise scope_renderer.RenderError(f"cannot read {path}: {error}")


def subject(manifest, run):
    """`(what is being cleared, the run's folder by absolute path)`.

    The closing block names the run by its coordinate and id, because by then the
    reader is done with it. This one names the folder itself: the person is about
    to open files in it, report it, and paste it into a new session to go on, and
    an absolute path is the one spelling that opens from anywhere."""
    package = (manifest.get("run") or {}).get("package") or {}
    name, version = package.get("name"), package.get("version")
    coordinate = (manifest.get("run") or {}).get("coordinate")
    if not (name and version and coordinate):
        raise scope_renderer.RenderError(
            "the index does not name the package and the coordinate "
            "(run.package.name / run.package.version / run.coordinate)")
    return f"{name} {version}", str(Path(run).resolve())


def the_stop(manifest, n):
    """The entry to render: ``n``, or the latest one still open."""
    entries = [e for e in manifest.get("stops") or [] if e.get("event") == "stopped"]
    if n is not None:
        for entry in entries:
            if entry.get("n") == n:
                return entry
        raise scope_renderer.RenderError(f"this run has no stop numbered {n}")
    still = run_stop.open_stops(manifest)
    if not still:
        raise scope_renderer.RenderError("this run has no stop that is still open")
    return still[-1]


def kept(run, manifest, stop):
    """The gates the person approved that the run goes on keeping: the manual
    gates upstream of the stage that made what the check saw, whose latest entry
    is approved. Re-running from ``made_by`` re-opens that stage's gate and the
    ones after it, so they are not kept. A failed call's stop whose stage was
    made after the call failed re-makes nothing (``run_stop.keeps_as_made``),
    so every approved gate is kept (``approved``).

    None when that stage is not decided yet: a stop that names no stage (an
    invariant whose violations did not say) learns it only from the fixed
    version, as the earliest stage whose skill changed.
    Promising a set before then could re-open a gate the screen said was kept."""
    if run_stop.keeps_as_made(run, stop, manifest):
        return approved(manifest)
    stage = run_stop.rerun_from(run, stop, manifest)
    if stage is None:
        return None
    ledger = manifest.get("ledger") or []
    names = []
    for stage in stop_causes.upstream_of(stage):
        if stage not in MANUAL_APPROVAL_STAGES:
            continue
        entries = [e for e in ledger if e.get("stage") == stage]
        if entries and (entries[-1].get("gate") or {}).get("decision") == "approved":
            names.append(stage)
    return names


def approved(manifest):
    """Every manual gate the person approved in this run, in stage order: the
    gates whose latest ledger entry is approved. The stop's screens name them
    to say that nothing decided is lost, whichever of them a fixed
    version keeps (``kept``) and whichever it asks again with the earlier
    answers filled in."""
    ledger = manifest.get("ledger") or []
    names = []
    for stage in stop_causes.STAGE_ORDER:
        if stage not in MANUAL_APPROVAL_STAGES or stage == "verification":
            continue
        entries = [e for e in ledger if e.get("stage") == stage]
        if entries and (entries[-1].get("gate") or {}).get("decision") == "approved":
            names.append(stage)
    return names


def call_place(run, stop):
    """``(absolute path, content hash)`` a failed call's stop is shown by: the
    run's file the call checked, else the tool inside the plugin, as recorded."""
    call = stop["call"]
    target = call.get("target")
    if target:
        return (Path(run) / target["path"]).resolve(), target["content_hash"]
    tool = call["files"][0]
    return (run_stop.PLUGIN_ROOT / tool["path"]).resolve(), tool["content_hash"]


def found_file(run, stop):
    """The found file's absolute path and hash, failing closed if it moved."""
    if "call" in stop:
        return call_place(run, stop)
    found = stop["found"]
    path = Path(run) / found["path"]
    if not path.is_file():
        raise scope_renderer.RenderError(
            f"the stop names {found['path']}, which is not in the run")
    actual = scope_renderer.content_hash(path)
    if actual != found["content_hash"]:
        raise scope_renderer.RenderError(
            f"{found['path']} hashes as {actual}, and the stop recorded "
            f"{found['content_hash']}: the file no longer holds what was found")
    return path.resolve(), actual


def render_stopped(run, names, n=None):
    """The block saying where the run stopped."""
    run = Path(run)
    manifest = read_json(run / "manifest.json")
    stop = the_stop(manifest, n)

    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    shows_tool = stop["cause"] == "tool-output"
    label_keys = ["label.subject", "label.run-address", "label.after", "label.cause",
                  "label.holds", "label.found", "label.kept", "label.state"]
    if shows_tool:
        label_keys.append("label.tool")
    column = max(scope_renderer.width(name(k)) for k in label_keys) + 2

    def row(key, value):
        return scope_renderer.pad(name(key), column) + value

    def continuation(value):
        return " " * column + value

    cleared, address = subject(manifest, run)
    body = [name("title.stopped"),
            screen_block.opening_rule(BLOCK_ID),
            row("label.subject", cleared),
            row("label.run-address", address),
            row("label.after", name(f"stage.{stop['after']}")),
            row("label.cause", name(f"value.cause.{stop['cause']}"))]
    if shows_tool:
        body.append(row("label.tool", f"{stop['tool']['name']} {stop['tool']['version']}"))
    body.append(row("label.holds", name(shown_holds_key(stop["check"]))))

    path, digest = found_file(run, stop)
    found = stop.get("found") or {"count": 1, "first": "", "path": ""}
    count = found["count"]
    unit = name(f"unit.{stop_causes.unit_of(stop['check'])}."
                f"{'one' if count == 1 else 'many'}")
    tally = f"{count} {unit}"
    first = found["first"]
    if first and first != found["path"]:
        tally += f", {name('value.found.first')} {first}"
    if "call" in stop:
        tally += f", {name('value.found.exit')} {stop['call']['exit']}"
    body.append(row("label.found", str(path)))
    body.append(continuation(digest))
    body.append(continuation(tally))

    decisions = kept(run, manifest, stop)
    if decisions is None:
        body.append(row("label.kept", name("value.kept.undecided")))
    else:
        body.append(row("label.kept", ", ".join(name(f"value.kept.{s}") for s in decisions)
                        if decisions else name("value.kept.none")))
    body.append(row("label.state", state_value(run, stop, name)))
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--names", required=True, type=Path,
                    help="the orchestrator skill's references/screen-names.md")
    ap.add_argument("--stop", type=int, help="the stop's number (default: the latest open)")
    ap.add_argument("--out", type=Path, help="write the block here instead of stdout")
    args = ap.parse_args(argv)

    try:
        names = scope_renderer.read_names(args.names)
        block = render_stopped(args.run, names, args.stop)
    except OSError as error:
        print(f"render_run_stopped: cannot read an input: {error}", file=sys.stderr)
        return 1
    except (scope_renderer.RenderError, screen_block.BlockError,
            stop_causes.UnknownCheck) as error:
        print(f"render_run_stopped: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
