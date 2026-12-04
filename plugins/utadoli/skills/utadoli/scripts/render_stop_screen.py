#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the whole screen that says where the run stopped, in English.

The block in the middle of that screen is the tool's
(``render_run_stopped.py``). The sentences around it -- whose fault it
is, what was found and where, why it stops the run, what happens to the person's
decisions, what to do now -- would drift if the orchestrator wrote them fresh
each run (a precise place such as "the directory the run was made in or the
user's home directory" can become a vague one the person cannot follow). So the
sentences are fixed per check in
``references/stop-sentences.md`` and this tool fills them with the run's own
values: the real paths, the counts, the version that stopped, the stage a fixed
version re-runs from. The orchestrator says each paragraph in the person's
language and pastes the block and the paste frames unchanged.

**Every value comes from the stop's record** (``manifest.json``'s ``stops``),
the name table, and plugin.json -- the same sources the block reads -- so the
sentences and the block cannot disagree about which file, which stage or which
version. A sentence whose placeholder has no value fails the whole screen rather
than printing a brace: a half-filled sentence on a stop screen is a guess.

**The block is built by ``render_run_stopped.render_stopped``** and inserted
unchanged, so it fails closed on the same moved file the block does.

**The stop's screens say first that nothing the person decided is lost**:
the first sentence after the title names every gate the person
approved in this run. A person who has just answered a gate and is shown a
stop reads it as their work being gone unless the screen says otherwise, so
the screen says so before anything else.

**The stop's screens do not ask for a report**: a person
whose run stopped cannot finish it whether they report or not, and the
repository's contributing guide already says how to report. ``--report`` prints
the report screen -- where to report and the lines to paste -- for a person who
asks how to report. Where to report, and where fixed versions are listed, are
read from plugin.json's ``repository``; when plugin.json names none (a copy
someone edited, for instance), the sentences say to ask the people who gave you
the tool.

CLI:
  render_stop_screen.py --run <run-dir> [--stop N] [--going-on | --report]
                        [--names <screen-names.md>]
                        [--sentences <stop-sentences.md>] [--out <path>]

``--stop`` names the entry; without it, the latest stop still open.
``--going-on`` prints the one screen for resuming once that stop may go on
(``run_stop.py status`` exit 5) instead of the stop's screens, and fails on a
stop that still holds. ``--report`` prints the one report screen, and fails on a
stop whose cause is not the tool's output (nothing of the tool's to report).
``--names``
and ``--sentences`` default to this skill's own references. Exit 0 = screen
written; 1 = no such stop, an input missing or malformed, a row missing, a
placeholder without a value, or a file whose bytes moved (fail closed); 2 =
usage error. Stdlib only, read-only apart from --out.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_tool  # noqa: E402
import preflight  # noqa: E402
import render_run_stopped as stopped  # noqa: E402
import render_scope as scope_renderer  # noqa: E402
import run_stop  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parents[1]
NAMES = SKILL_DIR / "references" / "screen-names.md"
SENTENCES = SKILL_DIR / "references" / "stop-sentences.md"

# A row of the sentence table. Keys may hold a slash, because the per-check rows
# are keyed by stop_causes.CATALOG's own keys; the name table's ROW does not
# allow one, and sentences are not names, so the two tables are read
# by two readers.
ROW = re.compile(r"^\|\s*`([a-z][a-z0-9./-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|$")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
SCREEN_RULE = "#" * 80

# The placeholders a sentence may use; the table's own list is the reader's
# copy, and every row of the table has to use only these.
PLACEHOLDERS = frozenset({
    "tool", "subject", "run", "after", "after_gloss", "made_by", "made_by_gloss",
    "rerun", "rerun_gloss", "gate", "kept", "file", "file_name", "first", "counted",
    "holds", "hash", "invariant", "scope_file", "destination", "url", "skill",
    "coordinate", "report", "exit", "call", "decided", "again", "where"})

# The causes a stop may go on from on resuming (``run_stop.py status`` exit 5),
# each with its own going-on screen. The machine's is always tried again: nothing
# in the run can tell it was fixed, so its screen says the stage is tried again.
GOING_ON_CAUSES = ("tool-output", "declaration", "environment")


def title_key(sentences, check, cause):
    """A check's own title row when it has one (the machine's stops differ in
    what was wrong with the machine), else its cause's."""
    own = f"title.{check}"
    return own if own in sentences else f"title.{cause}"


class MissingValue(scope_renderer.RenderError):
    """A sentence needs a value this stop does not have."""


def read_sentences(path):
    """The sentence table, as ``{key: sentence}``. Rows without an origin are
    not read, as in the name table."""
    sentences = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        match = ROW.match(line.strip())
        if not match:
            continue
        key, sentence, origin = match.groups()
        if not origin.strip():
            continue
        sentences[key] = sentence.strip()
    return sentences


def family(check):
    """The sentence table's key for a check: check_run_consistency.py's
    invariants are one family on screen (the run's records disagree), the rest
    are their own."""
    return "consistency" if check.startswith("consistency/") else check


def fill(sentences, key, values):
    """One row with its placeholders filled. ``<br>`` is a line break (the
    table holds one row per line)."""
    if key not in sentences:
        raise scope_renderer.RenderError(f"the sentence table has no row for {key!r}")
    text = sentences[key]

    def value(match):
        name = match.group(1)
        got = values.get(name)
        if got is None or got == "":
            raise MissingValue(f"the row {key!r} needs {{{name}}}, which this stop "
                               f"does not have")
        return str(got)

    return PLACEHOLDER.sub(value, text).replace("<br>", "\n")


def where_found(sentences, stop):
    """Where the check found the fault, as the screen says it: the step inside
    a stage that ran it (``during``: stage 9's plan), or the end of the stage
    named by ``after``. A stop found in stage 9's plan is recorded after
    assessment, where a run that goes on re-runs from; said as the end of
    assessment, it would send the reader to a stage that ended clean."""
    step = stop.get("during")
    return fill(sentences, f"where.{step}" if step else "where.end",
                {"after": stop["after"]})


def first_gate(stage):
    """The first manual gate a run that re-runs from ``stage`` puts up."""
    for name in stop_causes.STAGE_ORDER[stop_causes.STAGE_ORDER.index(stage):]:
        if name in manifest_tool.MANUAL_APPROVAL_STAGES:
            return name
    return None


def report_destination(plugin_json):
    """Where plugin.json says the tool's issues go, or None."""
    try:
        data = json.loads(Path(plugin_json).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    repository = data.get("repository") if isinstance(data, dict) else None
    if isinstance(repository, dict):
        repository = repository.get("url")
    return repository if isinstance(repository, str) and repository else None


def resume_row(plugin_root=None):
    """The row of the resume text for this set: by the skill's name when the
    plugin is installed, by the orchestrator's path otherwise.

    An installed plugin's copy sits in a directory named for its version
    (``plugins/cache/<catalog>/<plugin>/<version>/``, or ``utadoli-<version>/``
    for one installed from files), and the resume text is pasted after a fixed
    version is installed. A path would name the version that stopped, so the new
    session would go on with that version's guide and scripts, or find nothing
    there. A set that is not installed has no name to resolve, so it keeps the
    path (`references/gates.md`, Session hygiene). Which is which is
    ``preflight.where_it_runs``'s answer, the one place that tells an install
    from a repository or a prepared workspace. Shared with the signing screen,
    which pastes the same text.
    """
    place, _ = preflight.where_it_runs(root=plugin_root)
    return "resume.installed" if place == "installed" else "resume"


def frame(sentences, inside):
    return "\n".join([f"**{sentences['frame.open']}**", "```", inside, "```",
                      f"**{sentences['frame.close']}**"])


def prepare(run, names, sentences, n=None, plugin_json=None):
    """What every screen of one stop is filled from: the stop's record, the
    block, and the values its sentences take."""
    run = Path(run)
    manifest = stopped.read_json(run / "manifest.json")
    stop = stopped.the_stop(manifest, n)
    block = stopped.render_stopped(run, names, stop["n"])

    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    gloss = lambda stage: fill(sentences, f"gloss.{stage}", {})  # noqa: E731
    check = stop["check"]
    key = family(check)
    cause = stop["cause"]
    made_by = stop.get("made_by")
    # None while a stop that named no stage has no fixed version to decide it;
    # the block then says the decisions kept are undecided. None too for a
    # failed call's stop whose stage was made after the call failed: nothing
    # is re-made, and the screens say so (``as_made``).
    rerun = run_stop.rerun_from(run, stop, manifest)
    as_made = run_stop.keeps_as_made(run, stop, manifest)
    call = stop.get("call")
    if call:
        found_path, found_hash = stopped.call_place(run, stop)
        found = {"count": 1, "first": "", "path": ""}
    else:
        found = stop["found"]
        found_path, found_hash = (run / found["path"]).resolve(), found["content_hash"]
    count = found["count"]
    unit = name(f"unit.{stop_causes.unit_of(check)}.{'one' if count == 1 else 'many'}")
    cleared, address = stopped.subject(manifest, run)
    destination = report_destination(plugin_json or manifest_tool.PLUGIN_JSON)

    values = {
        "tool": f"{stop['tool']['name']} {stop['tool']['version']}",
        "subject": cleared,
        "run": address,
        "after": stop["after"],
        "after_gloss": gloss(stop["after"]),
        "where": where_found(sentences, stop),
        "made_by": made_by,
        "made_by_gloss": gloss(made_by) if made_by else None,
        "rerun": rerun,
        "rerun_gloss": gloss(rerun) if rerun else None,
        "file": str(found_path),
        "file_name": found_path.name,
        "first": found["first"],
        "counted": f"{count} {unit}",
        "holds": name(stopped.holds_key(check)),
        "hash": found_hash,
        "exit": call["exit"] if call else None,
        "call": call["tool"] if call else None,
        "invariant": check.split("/", 1)[1] if key == "consistency" else None,
        "scope_file": str((run / run_stop.SCOPE_FILE).resolve()),
        "url": destination,
        "skill": str(SKILL_DIR / "SKILL.md"),
        "coordinate": f"{manifest['run']['coordinate']}/{run.resolve().name}",
    }
    gate = first_gate(rerun) if rerun else None
    values["gate"] = fill(sentences, f"gate.{gate}", {}) if gate else None
    decisions = stopped.kept(run, manifest, stop)
    values["kept"] = (", ".join(name(f"value.kept.{s}") for s in decisions)
                      if decisions else None)
    values["as_made"] = as_made
    values["destination"] = fill(
        sentences, "destination.url" if destination else "destination.none", values)
    approved = stopped.approved(manifest)
    values["decided"] = (", ".join(name(f"value.kept.{s}") for s in approved)
                         if approved else None)
    values["again"] = asked_again(names, approved, decisions)
    return stop, block, values, decisions, rerun, approved


def asked_again(names, approved, decisions):
    """The approved gates a run that goes on asks again (with the earlier
    answers applied), by name; None when there are none, or when which are kept
    is not decided yet."""
    if decisions is None:
        return None
    again = [s for s in approved if s not in decisions]
    return (", ".join(scope_renderer.name_for(names, f"value.kept.{s}") for s in again)
            if again else None)


def safe_row(approved, again):
    """The first sentence of a stop that does not end the run: nothing decided
    is lost, and -- when going on re-makes an approved gate's stage -- which
    approvals are asked again. Said on the first screen because a person who
    reads only "stays recorded" takes the approval to be used as it is."""
    if not approved:
        return "safe.none"
    return "safe.again" if again else "safe.listed"


def kept_row(approved, decisions):
    """The line under "What happens to your decisions" that says what is kept."""
    if decisions is None:
        return "kept.undecided"
    if decisions:
        return "kept.listed"
    return "kept.none.again" if approved else "kept.none"


def rerun_lines(said, rerun, as_made):
    """The line under "What happens to your decisions" that says what going on
    makes again: from which stage, or -- for a failed call's stage made after
    the call failed -- nothing."""
    if as_made:
        return [said("rerun.none")]
    return [said("rerun")] if rerun else []


def compose(run, names, sentences, n=None, plugin_json=None):
    """The screens, as text, one subject each
    (`references/gates.md`, One subject per screen, too): what was found
    with the block, then -- for the declaration and the machine -- what to do
    now, or -- for the tool's output -- what to do once a fixed version is out.
    Each has its own rules, label and title. A stop that ends the run is one
    screen. The report screen is not among them (``compose_report``)."""
    stop, block, values, decisions, rerun, approved = prepare(
        run, names, sentences, n, plugin_json)
    check, cause, key = stop["check"], stop["cause"], family(stop["check"])
    found = {"first": "", "path": ""} if stop.get("call") else stop["found"]
    said = lambda row: fill(sentences, row, values)   # noqa: E731
    paragraphs = [said(f"fault.{cause}"), said(f"found.{key}"), said(f"why.{key}")]
    if check not in stop_causes.ENDS_THE_RUN:
        # First, before whose fault it is: nothing decided is lost.
        # Not said on a stop that closes the run, which cannot go on at all.
        paragraphs.insert(0, said(safe_row(approved, values["again"])))
    if (found["first"] and found["first"] != found["path"]
            and "{first}" not in sentences.get(f"found.{key}", "")):
        paragraphs.append(said("first"))
    paragraphs.append(block.rstrip("\n"))
    title = said(title_key(sentences, check, cause))
    kept_line = said(kept_row(approved, decisions))
    decision_lines = [kept_line] + rerun_lines(said, rerun, values["as_made"])

    # One subject per screen (`references/gates.md`): what was found, then
    # what to do now,
    # then -- for the tool's output -- what to do once a fixed version is out.
    # A stop that ends the run has nothing left to do but close, so it stays one
    # screen.
    if check in stop_causes.ENDS_THE_RUN:
        # The run is closed already (the block says so), so "close it" is not
        # offered.
        paragraphs.append(said("now.ends"))
        return screen(sentences["label"], title, paragraphs)
    if cause == "declaration":
        return with_go_on(sentences, [
            screen(sentences["label.info"], title, paragraphs + [said("next")]),
            screen(sentences["label"], said("title.fix"),
                   [said("now.declaration"), said(f"fix1.{key}"), said(f"fix2.{key}"),
                    said("now.ask"), said("close")])])
    if cause == "environment":
        # The machine, or a place the run fetches from, and the run is not
        # closed: the person fixes it and goes on. Nothing to report -- the
        # tool did nothing wrong -- and no fixed version to wait for.
        return with_go_on(sentences, [
            screen(sentences["label.info"], title, paragraphs + [said("next")]),
            screen(sentences["label"], said("title.machine"),
                   [said(f"fix.{key}"),
                    said("now.environment.kept" if values["as_made"]
                         else "now.environment"),
                    frame(sentences, said(resume_row())),
                    f"**{said('heading.decisions')}**\n" + "\n".join(decision_lines),
                    said("close")])])
    if cause == "tool-output":
        # No report screen: the person learns where fixed versions
        # are listed, and is shown where to report only when they ask.
        return with_go_on(sentences, [
            screen(sentences["label.info"], title, paragraphs + [said("next")]),
            screen(sentences["label.info"], said("title.resume"),
                   [said("watch.url" if values["url"] else "watch.none"),
                    said("now.resume.kept" if values["as_made"]
                         else "now.resume" if rerun else "now.resume.undecided"),
                    frame(sentences, said(resume_row())),
                    f"**{said('heading.decisions')}**\n" + "\n".join(decision_lines),
                    said("now.wait"), said("close")])])
    raise scope_renderer.RenderError(
        f"no sentences say what to do next for a {cause!r} stop that does not "
        f"end the run ({check!r})")


def compose_report(run, names, sentences, n=None, plugin_json=None):
    """The report screen, for a person who asks how to report the stop
   : where to report, and the lines to paste, which carry what the
    screens leave out -- the invariant's id and its condition, the hash.
    Refuses a stop whose cause is not the tool's output: the tool did nothing
    wrong there, so there is nothing of its to report.

    A signed run that holds files not yet deliverable has no stop to name, and
    its files are the tool's output: with no ``n`` and no stop still open, the
    lines are those files', one pair per file (``compose_withheld_report``)."""
    manifest = stopped.read_json(Path(run) / "manifest.json")
    if n is None and not run_stop.open_stops(manifest) and run_stop.open_withheld(manifest):
        return compose_withheld_report(run, names, sentences, manifest, plugin_json)
    stop, _block, values, _decisions, _rerun, _approved = prepare(
        run, names, sentences, n, plugin_json)
    if stop["cause"] != "tool-output":
        raise scope_renderer.RenderError(
            f"a {stop['cause']!r} stop is not an error in the tool's output: "
            f"nothing to report")
    said = lambda row: fill(sentences, row, values)   # noqa: E731
    values["report"] = said(f"report.{family(stop['check'])}")
    paste = "\n".join([said("report.line"), said("report.check")])
    return screen(sentences["label.info"], said("title.report"),
                  [said("now.report"), frame(sentences, paste)])


def compose_going_on(run, names, sentences, n=None):
    """The screen put up on resuming once a stop may go on (``run_stop.py
    status`` exit 5): what changed, the block -- whose state now says the
    re-run -- and what happens to the person's decisions.

    Left to the orchestrator to write, this notice can promise a stage will
    be re-made that the freshness key then keeps.
    Here it says only what the stop's record says: the
    decisions kept and the first gate the re-run puts up -- what comes after
    that gate is for the freshness key to decide, not for this screen to
    foretell. Refuses (exit 1) a stop that still holds, so the screen
    cannot say "goes on" over a version that stopped."""
    run = Path(run)
    manifest = stopped.read_json(run / "manifest.json")
    stop = stopped.the_stop(manifest, n)
    cause = stop["cause"]
    if stop["check"] in stop_causes.ENDS_THE_RUN or cause not in GOING_ON_CAUSES:
        raise scope_renderer.RenderError(
            f"a {cause!r} stop ({stop['check']!r}) has no screen for going on")
    may, why = run_stop.may_go_on(run, stop)
    if not may:
        raise scope_renderer.RenderError(
            f"stop {stop['n']} still holds ({why}): put its stop screens up again")
    as_made = run_stop.keeps_as_made(run, stop, manifest)
    rerun = run_stop.rerun_from(run, stop, manifest)
    if rerun is None and not as_made:
        raise scope_renderer.RenderError(
            f"stop {stop['n']} names no stage to go on from yet: put its stop "
            "screens up again")
    block = stopped.render_stopped(run, names, stop["n"])
    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    gloss = lambda stage: fill(sentences, f"gloss.{stage}", {})  # noqa: E731
    decisions = stopped.kept(run, manifest, stop)
    approved = stopped.approved(manifest)
    gate = first_gate(rerun) if rerun else None
    made_by = stop.get("made_by")
    values = {
        "after": stop["after"],
        "where": where_found(sentences, stop),
        "made_by": made_by,
        "made_by_gloss": gloss(made_by) if made_by else None,
        "rerun": rerun,
        "rerun_gloss": gloss(rerun) if rerun else None,
        "gate": fill(sentences, f"gate.{gate}", {}) if gate else None,
        "kept": (", ".join(name(f"value.kept.{s}") for s in decisions)
                 if decisions else None),
        "again": asked_again(names, approved, decisions),
        "scope_file": str((run / run_stop.SCOPE_FILE).resolve()),
    }
    said = lambda row: fill(sentences, row, values)   # noqa: E731
    kept_line = said(kept_row(approved, decisions))
    # A failed call's stage made after the call failed: the run goes on from
    # where it stopped and makes nothing again, so neither the title nor the
    # decisions name a stage to re-run from.
    own = f"{cause}.kept" if as_made else cause
    return screen(sentences["label.info"], said(f"title.going-on.{own}"),
                  [said(f"going-on.{own}" if f"going-on.{own}" in sentences
                        else f"going-on.{cause}"),
                   block.rstrip("\n"),
                   f"**{said('heading.decisions')}**\n"
                   + "\n".join([kept_line] + rerun_lines(said, rerun, as_made)),
                   said("going-on.now"), said("close")])


def compose_withheld_report(run, names, sentences, manifest, plugin_json=None):
    """The report screen for the files a signature left not yet deliverable:
    the same two lines a stop's report carries, for each file, filled from its
    ``withheld`` entry (the check, the stage that made it, the version, the
    file and its hash)."""
    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    cleared, _address = stopped.subject(manifest, Path(run))
    destination = report_destination(plugin_json or manifest_tool.PLUGIN_JSON)
    values = {"url": destination}
    values["destination"] = fill(
        sentences, "destination.url" if destination else "destination.none", values)
    lines = []
    for entry in run_stop.open_withheld(manifest):
        check = entry["check"]
        path = Path(entry["file"]["path"])
        unit = name(f"unit.{stop_causes.unit_of(check)}.one")
        one = {"tool": f"{entry['tool']['name']} {entry['tool']['version']}",
               "subject": cleared, "made_by": entry["made_by"],
               "file_name": path.name, "counted": f"1 {unit}",
               "holds": name(stopped.holds_key(check)),
               "hash": entry["file"]["content_hash"]}
        one["report"] = fill(sentences, f"report.{family(check)}", one)
        lines += [fill(sentences, "report.line", one), fill(sentences, "report.check", one)]
    return screen(sentences["label.info"], fill(sentences, "title.report", values),
                  [fill(sentences, "now.report", values), frame(sentences, "\n".join(lines))])


def with_go_on(sentences, screens):
    """The screens joined, each but the last ending with the ``go-on`` row:
    the orchestrator puts them up one per reply, the next after the reader's
    word, so a screen that is not the last says how to get the
    next one."""
    out = []
    for i, text in enumerate(screens):
        if i < len(screens) - 1:
            tail = "\n\n" + SCREEN_RULE + "\n"
            if not text.endswith(tail):
                raise scope_renderer.RenderError("a screen does not end with its rule")
            text = text[:-len(tail)] + "\n\n" + sentences["go-on"] + tail
        out.append(text)
    return "\n".join(out)


def screen(label, title, paragraphs):
    """One screen: the rules, the label and title, the paragraphs."""
    head = f"**[{label}] {title}**"
    return "\n\n".join([SCREEN_RULE, head, *paragraphs, SCREEN_RULE]) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--stop", type=int, help="the stop's number (default: the latest open)")
    ap.add_argument("--names", type=Path, default=NAMES,
                    help="the orchestrator skill's references/screen-names.md")
    ap.add_argument("--sentences", type=Path, default=SENTENCES,
                    help="the orchestrator skill's references/stop-sentences.md")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--going-on", action="store_true",
                       help="the screen for resuming once the stop may go on "
                            "(run_stop.py status exit 5)")
    which.add_argument("--report", action="store_true",
                       help="the report screen, for a person who asks how to report")
    ap.add_argument("--out", type=Path, help="write the screen here instead of stdout")
    args = ap.parse_args(argv)

    try:
        names = scope_renderer.read_names(args.names)
        sentences = read_sentences(args.sentences)
        composer = (compose_going_on if args.going_on
                    else compose_report if args.report else compose)
        screen = composer(args.run, names, sentences, args.stop)
    except OSError as error:
        print(f"render_stop_screen: cannot read an input: {error}", file=sys.stderr)
        return 1
    except (scope_renderer.RenderError, screen_block.BlockError,
            stop_causes.UnknownCheck, KeyError) as error:
        print(f"render_stop_screen: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(screen, encoding="utf-8")
    else:
        sys.stdout.write(screen)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
