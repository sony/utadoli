#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the whole signing screen, or the screen after a signature that
leaves the run open, in English.

Stage 10 verification's gate puts up two screens whose values are the
tool's: the blocks ``render_signing.py`` renders. The
sentences around them -- what the signature vouches for, that the SBOMs are not
in it, whose fault a file not yet deliverable is, the three answers, what
happens after the signature -- would drift if the orchestrator wrote them fresh
each run. As for the stop screen, they sit in a table the tool fills,
``references/signing-sentences.md``, for these three screens.

**No screen compares the installed copy with its archive**: a person who
installed from GitHub has no archive to compare with, and the run does not
know where one would be.

**Every value comes from the run**: the finalized verification result and the
blocks built from it, the conclusion result (each unit's concluded license), the
report result (how many copyright notices the attribution groups carry), the
manifest (which stage made a file not yet deliverable, and the version the
ledger recorded for that stage), the verdict record and plugin.json. A sentence
whose placeholder has no value fails the whole screen rather than printing a
brace. One placeholder is not the run's: ``{sbom_check}``, what no check covers
in the SBOMs, is read from ``render_deliverable_checks.py``, so the signing
screen and the block stage 9 report pastes say the same of the SBOMs.

**Sentences the stop screen also says are read from its table**
(``references/stop-sentences.md``): whose fault it is, where to report, the
paste frame and the resume text. One sentence then reads the same on both
screens and is corrected in one place.

**What the signer is told of the run's own screens** comes from the screen
records in ``screens/`` (``check_screens.for_the_signer``). When every screen
is on record and none showed what the run's files do not hold, it is one line
on the signing screen. When the run kept none, or one did show such a thing, it
is a [For information] screen of its own before the signing screen. The shape
of a past screen and the warnings are not said: they ask nothing of the signer.

**The blocks are built by ``render_signing.render``** and inserted unchanged,
so this fails closed on the same moved file they do.

**The points kept next to the signer's name come before the question**.
``sign`` reads them from the confirmed
``overrides/verification-wording.yaml`` and puts them up, each as the block
``wording/confirmed``, on a screen of their own before the files not yet
deliverable and the signing screen; the signing screen says how many there are,
or that there are none. Without that file it draws nothing unless
``--no-acknowledged-points`` says no point is left open. Otherwise the points
could be drafted after the person has answered "sign now", because nothing
would make the signing screen wait for them.

CLI:
  render_signing_screen.py --run <run-dir> --screen sign|signed-open
      [--no-acknowledged-points]
      [--names <screen-names.md>] [--sentences <signing-sentences.md>]
      [--stop-sentences <stop-sentences.md>] [--out <path>]

``sign`` prints one of three shapes, chosen from the run's records: the
ordinary signing screen; when a signature left the run open and what is signed
is the same as then with every file deliverable now, the screen that asks only
to check that and sign; otherwise, when a signature left the run open, a
[For information] screen saying what changed since that signature followed by
the ordinary signing screen.

``sign`` is the screen that asks for the
signature (the gate is ``approvable``
or ``approvable-not-yet-deliverable``); ``signed-open`` is the one after a
signature that left files not yet deliverable (``run_stop.py withhold`` exited
6). The table paths default to this skill's own references. Exit 0 = screen
written; 1 = an input missing or malformed, a row missing, a placeholder without
a value, or a file whose bytes moved (fail closed; the run stops there,
``stop_causes.failed_call_key``); 2 = usage error; 3 = a kept place differs from
what the set's writers recorded; 4 = a step before this screen has not been taken
yet, or the run is at another screen, which is not a stop: take the step the
message names and draw the screen again. Such steps are confirming the points kept
next to the signer's name (or passing --no-acknowledged-points), putting the result
that holds the person's answers in the run, running stage 10 verification again
after a deliverable was made again, and recording the verdict. Read-only apart from
--out. Stdlib only, except that reading the confirmed wording file needs PyYAML
(through ``wording``).
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_screens  # noqa: E402
import manifest as manifest_tool  # noqa: E402
import render_deliverable_checks as deliverable_checks  # noqa: E402
import render_scope as scope_renderer  # noqa: E402
import render_signing as signing  # noqa: E402
import render_stop_screen as stop_screen  # noqa: E402
import render_wording  # noqa: E402
import run_stop  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402
import wording  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parents[1]
NAMES = SKILL_DIR / "references" / "screen-names.md"
SENTENCES = SKILL_DIR / "references" / "signing-sentences.md"
STOP_SENTENCES = SKILL_DIR / "references" / "stop-sentences.md"

SCREENS = ("sign", "signed-open")

CONCLUSION = "conclusion-result.json"
REPORT = "report-result.json"

# Where the points the signer acknowledges are confirmed (`references/gates.md`,
# Recording what a person said): the kept file, and the draft the person edits.
WORDING = wording.POINTS_FILE
WORDING_DRAFT = ".side/verification-wording.yaml"
# The words of the block ``wording/confirmed`` are in the scope skill's name
# table, as for every gate that reports confirmed wording (``render_wording.py``).
WORDING_NAMES = SKILL_DIR.parent / "utadoli-scope" / "references" / "screen-names.md"

# The two SBOMs report writes, by run-relative path (transform_report_sbom.py
# writes them under report/). These must stay equal to that script's names,
# as render_signing's NOTICES and LICENSES must.
SBOMS = ("report/sbom-spdx.json", "report/sbom-cyclonedx.json")

# The rows read from the stop screen's table rather than copied here. A file not
# yet deliverable is always the tool's output, so that is the one
# cause whose fault sentence this screen says.
# No row on where to report: as on the stop screens,
# these screens do not ask for a report; they say where fixed versions are
# listed, and the report screen is put up only for a person who asks
# (render_stop_screen.py --report).
SHARED = ("frame.open", "frame.close", "watch.url", "watch.none",
          "resume", "resume.installed", "fault.tool-output", "go-on")
SHARED += tuple(f"gloss.{stage}" for stage in stop_causes.STAGE_ORDER)
SHARED += tuple(f"gate.{stage}" for stage in manifest_tool.MANUAL_APPROVAL_STAGES)

# The rows this tool reads from its own table; the table has exactly these.
ROWS = ("sign.label", "sign.title", "limits.lead", "limits.decide",
        "limits.llm", "limits.dots", "substance.lead", "substance.licenses",
        "substance.notices", "substance.notices.none", "unit.notice.one",
        "unit.notice.many",
        "substance.files", "substance.named", "outside", "left.one", "left.many",
        "sbom",
        "nyd.label", "nyd.title.one", "nyd.title.many", "nyd.if-sign.one",
        "nyd.if-sign.many", "nyd.if-wait", "nyd.next", "heading.answers",
        "answer.sign", "answer.close",
        "answer.sign.withheld.one", "answer.sign.withheld.many", "answer.wait",
        "open.label", "open.title.one", "open.title.many", "open.evidence",
        "open.state.one", "open.state.many", "open.resume.one", "open.resume.many",
        "open.next.title", "open.close-it", "open.close", "open.thanks",
        "again.title", "again.same", "again.named", "kept",
        "answer.again.sign", "answer.again.close",
        "since.label", "since.title", "now-deliverable.one", "now-deliverable.many",
        "since.still.one", "since.still.many", "since.newly.one", "since.newly.many",
        "since.changed", "since.same.withheld", "since.same.deliverable",
        "screens.kept", "screens.none.label", "screens.none.title", "screens.none",
        "screens.found.label", "screens.found.title.one", "screens.found.title.many",
        "screens.found.lead.one", "screens.found.lead.many", "screens.found.after",
        "screens.why.c1", "screens.why.r3", "screens.missing.title",
        "screens.missing.one", "screens.missing.many",
        "ack.label", "ack.title.one", "ack.title.many", "ack.lead.one", "ack.lead.many",
        "ack.change", "ack.on-sign.one", "ack.on-sign.many", "ack.none")

# The placeholders this table's own rows may use: the ones it lists, and the
# stop screen's that it fills the same way (the shared rows use the rest).
PLACEHOLDERS = frozenset({"licenses", "notices", "count", "withheld", "sboms",
                          "rerun_gloss", "gate",
                          "fixed", "made_again_with", "still", "newly", "changed",
                          "left", "gate_report", "screens", "found", "acks",
                          "missing", "sbom_check"})
SHARED_PLACEHOLDERS = frozenset({"tool", "url", "skill",
                                 "coordinate", "run"})


def read_tables(sentences_path, stop_sentences_path):
    """This screen's rows, with the shared rows of the stop screen's table
    added. A key in both tables is refused: the point of sharing is one
    sentence in one place."""
    own = stop_screen.read_sentences(sentences_path)
    stop = stop_screen.read_sentences(stop_sentences_path)
    both = sorted(set(own) & set(SHARED))
    if both:
        raise scope_renderer.RenderError(
            f"{', '.join(both)} belong to the stop screen's table and are read "
            "from there; take them out of the signing table")
    missing = [key for key in SHARED if key not in stop]
    if missing:
        raise scope_renderer.RenderError(
            f"the stop screen's table has no row for {', '.join(missing)}")
    return {**own, **{key: stop[key] for key in SHARED}}


def joined(names):
    """``a``, ``a and b``, ``a, b and c``."""
    names = list(names)
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def one_or_many(key, count):
    return f"{key}.{'one' if count == 1 else 'many'}"


def concluded_licenses(run):
    """``<unit> is <license>`` for each unit the conclusion result concludes."""
    doc = signing.read_json(Path(run) / CONCLUSION)
    said = []
    for unit in doc.get("units") or []:
        name, concluded = unit.get("unit"), unit.get("concluded")
        if not (isinstance(name, str) and name and isinstance(concluded, str) and concluded):
            raise scope_renderer.RenderError(
                f"{CONCLUSION} holds a unit without a name or a concluded license: "
                f"{unit.get('id') or unit!r}")
        said.append(f"{name} is {concluded}")
    if not said:
        raise scope_renderer.RenderError(f"{CONCLUSION} concludes no unit")
    return "; ".join(said)


def notice_count(run):
    """How many copyright notices the attribution groups carry. The notices
    themselves are upstream text and are not read here."""
    doc = signing.read_json(Path(run) / REPORT)
    groups = doc.get("attribution_groups")
    if not isinstance(groups, list) or not groups:
        raise scope_renderer.RenderError(f"{REPORT} holds no attribution group")
    return sum(len(group.get("copyright_notices") or []) for group in groups)


def maker_tool(manifest, stage):
    """The plugin and version the ledger recorded for the latest entry of
    ``stage``: the version whose output that stage's files are."""
    return signing.ledger_tool(manifest, stage)


def withheld_makers(run, manifest, rows):
    """For the files not yet deliverable: the cause they share, the versions
    that made them, and the earliest stage that made one."""
    causes, tools, makers = set(), [], []
    for row in rows:
        key = signing.check_key(row["check_id"])
        causes.add(stop_causes.cause_of(key))
        made_by = stop_causes.made_by_for(key, row["path"], "verification")
        makers.append(made_by)
        tool = maker_tool(manifest, made_by)
        if tool not in tools:
            tools.append(tool)
    if causes != {"tool-output"}:
        raise scope_renderer.RenderError(
            f"files not yet deliverable are the tool's output, and these "
            f"name {sorted(causes)}")
    earliest = min(makers, key=stop_causes.STAGE_ORDER.index)
    return "tool-output", joined(tools), earliest


def frame(sentences, inside):
    return stop_screen.frame(sentences, inside)


# The notice on this tool's own limits, at the head of the screen that asks for
# the signature (`references/gates.md`, What this tool does not decide): the
# lead says why it is here, then the three lines the run's first screen put up,
# word for word. Not a screen of its own, so the run does not stop before the
# signature to show it.
LIMITS = ("limits.decide", "limits.llm", "limits.dots")


def limits_notice(said):
    return "\n".join([said("limits.lead"), *(said(row) for row in LIMITS)])


# What the person about to sign is told of the run's own screens
# (``check_screens.for_the_signer``). When every approved gate has its screen
# on record and no screen showed what the run's files do not hold, that is one
# line on the signing screen, saying only what was checked. When the run kept
# no screen, when an approved gate has none on record, or when a screen showed
# something its files do not hold, it is a [For information] screen of its own
# before the signing screen, saying which in the table's sentences (each screen
# by the path of its record, which the person can open). The form findings and
# the warnings are not told here: they ask nothing of the signer, and a screen
# already shown cannot be changed.
def screens_told(run, sentences):
    """``(line for the signing screen or None, [screen before it])``."""
    count, found, missing = check_screens.for_the_signer(Path(run) / "screens")
    values = {"screens": count, "found": len({name for name, _ in found}),
              "missing": missing}
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    if count and not found and not missing:
        return said("screens.kept"), []
    if not count:
        label, title, body = (said("screens.none.label"), said("screens.none.title"),
                              [said("screens.none")])
    else:
        label = said("screens.found.label")
        body = []
        if found:
            many = values["found"]
            title = said(one_or_many("screens.found.title", many))
            body.append(said(one_or_many("screens.found.lead", many)))
            # One screen a line, with no bullet: this screen goes up outside
            # any code fence, and a line that starts the way a markdown list
            # does is drawn as one (gates.md, Nothing inside the frame may
            # start a line the way markdown starts a construct).
            body.append("\n".join(f"screens/{name}: {said(f'screens.why.{check.lower()}')}"
                                  for name, check in found))
        else:
            title = said("screens.missing.title")
        if missing:
            body.append(said(one_or_many("screens.missing", missing)))
        body.append(said("screens.found.after"))
    head = f"**[{label}] {title}**"
    return None, ["\n\n".join([stop_screen.SCREEN_RULE, head, *body,
                               stop_screen.SCREEN_RULE]) + "\n"]


class NotConfirmed(Exception):
    """The points kept next to the signer's name are not confirmed yet, so the
    screen that asks for the signature is not drawn."""


def checks_filled_from_another(run, path):
    """The checks whose sentence was taken from other bytes than ``path`` holds."""
    result = Path(run) / signing.VERIFICATION_RESULT
    if not result.is_file():
        return []
    held = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    refs = [(check.get("id"), (check.get("human_decision") or {}).get("wording_ref") or {})
            for check in json.loads(result.read_text(encoding="utf-8")).get("checks") or []]
    return [name for name, ref in refs
            if ref.get("path") == WORDING and ref.get("content_hash") != held]


def acknowledged_points(run, none_declared=False):
    """``(path, [names])``: the points the signer acknowledges, read from the
    confirmed file in the run, in the order it carries them.

    The signer sees what the record keeps next to their name before being
    asked to sign, and the points are drafted before that question, not after
    the answer. So the screen is drawn only once they are confirmed: from the file the
    person confirmed and the run placed (``overrides/``), or, when there is no
    such file, when the orchestrator says no point is left open
    (``none_declared``). A point is a wording with a heading (``item``); a
    check's sentence is a plain one. Refused, too: a draft the person changed
    after it was placed (the kept file is then not what they saved), a file
    placed again after the checks took their sentences from it, and
    ``none_declared`` over a file that holds points."""
    run = Path(run)
    path = run / WORDING
    if not path.is_file():
        if none_declared:
            return None, []
        raise NotConfirmed(
            f"not drawn -- the points the signer acknowledges are confirmed before "
            f"this screen, and {path} is not in the run. Draft them in {run / WORDING_DRAFT}, "
            f"ask for the confirmation and place the file (references/gates.md, "
            f"Recording what a person said, steps 1 to 3), then draw this screen. "
            f"When no point is left open and no check was settled, pass "
            f"--no-acknowledged-points")
    draft = run / WORDING_DRAFT
    if draft.is_file() and draft.read_bytes() != path.read_bytes():
        raise NotConfirmed(
            f"not drawn -- {draft} differs from {path}: the person changed the file "
            f"after it was placed. Place it again, then draw this screen")
    try:
        wordings = wording.load(path)
    except wording.WordingError as error:
        raise NotConfirmed(f"not drawn -- {error}") from error
    stale = checks_filled_from_another(run, path)
    if stale:
        raise NotConfirmed(
            f"not drawn -- {path} was placed again after {len(stale)} check(s) of "
            f"{signing.VERIFICATION_RESULT} took their sentences from it "
            f"({', '.join(stale)}), so the closing check would refuse the signature. "
            f"Fill those sentences again from the placed file (apply_wording.py takes "
            f"the decisions as they were filled) and record the result "
            f"as its own ledger entry (the verification skill's SKILL.md, Gate), "
            f"then draw this screen")
    points = wording.points(wordings)
    if none_declared and points:
        raise NotConfirmed(
            f"not drawn -- --no-acknowledged-points was given, but {path} holds "
            f"{len(points)} point(s): {', '.join(points)}")
    return path, points


def compose_acknowledged(sentences, path, points):
    """The screen with the points kept next to the signer's name, each as the
    block ``wording/confirmed`` (what the exit hook holds against the file)."""
    values = {"acks": len(points)}
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    paragraphs = [said(one_or_many("ack.lead", len(points)))]
    wording_names = scope_renderer.read_names(WORDING_NAMES)
    for name in points:
        block, _ = render_wording.render_confirmed(path, name, wording_names)
        paragraphs.append(block.rstrip("\n"))
    paragraphs.append(said("ack.change"))
    head = f"**[{said('ack.label')}] {said(one_or_many('ack.title', len(points)))}**"
    return "\n\n".join([stop_screen.SCREEN_RULE, head, *paragraphs,
                        stop_screen.SCREEN_RULE]) + "\n"


def acknowledged_line(sentences, points):
    """The signing screen's one line on what the record keeps next to the name."""
    if not points:
        return stop_screen.fill(sentences, "ack.none", {})
    return stop_screen.fill(sentences, one_or_many("ack.on-sign", len(points)),
                            {"acks": len(points)})


def compose_sign(run, names, sentences, plugin_json=None, none_declared=False):
    """The screen that asks for the signature -- and, when a signature left
    this run open and it is signed again, what changed since then.

    Which shape is decided here from the run's records, not by the
    orchestrator: when what is signed has the same content hash as
    what the last signature named and nothing is left that cannot be handed
    over, the screen is the one that asks only to check that and sign
    (``compose_signed_again``). What changed is a screen of its own with no
    question ([For information]), put up first in either case, so each screen
    carries one subject
    (`references/gates.md`, One subject per screen, too).

    The points kept next to the signer's name are read first
    (``acknowledged_points``): without them confirmed, nothing is drawn. When
    there are any, they are a screen of their own before the files not yet
    deliverable and the signing screen; the signing screen says how many, or
    that there are none."""
    path, points = acknowledged_points(run, none_declared)
    acks = [compose_acknowledged(sentences, path, points)] if points else []
    ack_line = acknowledged_line(sentences, points)
    since = signing.since_last(run)
    screens = []
    if since is not None:
        screens.append(compose_since(run, names, sentences, since, plugin_json))
    if since is not None and since["same"] and not since["not_yet"]:
        line, before = screens_told(run, sentences)
        screens += before + acks
        screens.append(compose_signed_again(run, names, sentences, since, plugin_json,
                                            line, ack_line))
    else:
        screens += compose_sign_first(run, names, sentences, plugin_json, acks, ack_line)
    return stop_screen.with_go_on(sentences, screens)


def since_values(run, sentences, since):
    """The placeholders the screens about the last signature fill."""
    fixed = [Path(e["file"]["path"]).name for e in since["now_deliverable"]]
    still = [Path(e["file"]["path"]).name for e in since["still"]]
    earlier = {e["file"]["path"] for e in since["now_deliverable"] + since["still"]}
    newly = [Path(row["path"]).name for row in since["not_yet"]
             if row["path"] not in earlier]
    changed = [Path(f["path"]).name for f in since["files"] if f["state"] != "same"]
    values = {"fixed": joined(fixed), "still": joined(still), "newly": joined(newly),
              "changed": joined(changed), "made_again_with": since["made_again_with"],
              "sbom_check": deliverable_checks.SBOM_UNCHECKED}
    values["rerun_gloss"] = stop_screen.fill(
        sentences, f"gloss.{since['made_again_from']}", values)
    return values, fixed, still, newly


def left_to_the_provider(run):
    """How many obligations the signature does not cover: those the
    verification result hands to whoever provides the software, counted the way
    REPORT.md lists them (one per unit, license, kind and wording)."""
    doc = signing.verification_of(Path(run))
    rows = set()
    for entry in doc.get("left_to_the_provider") or []:
        for ob in entry.get("obligations") or []:
            rows.add((entry.get("unit"), ob.get("license"), ob.get("kind"),
                      ob.get("obligation_ref"), ob.get("condition")))
    return len(rows)


def compose_signed_again(run, names, sentences, since, plugin_json=None, line=None,
                         ack_line=None):
    """The signing screen when what is signed is the same as at the last
    signature and every file can be handed over now: check that, and sign.
    What changed since then is on the screen before it (``compose_since``)."""
    run = Path(run)
    values, _, _, _ = since_values(run, sentences, since)
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    left = left_to_the_provider(run)
    values["left"] = left
    paragraphs = [limits_notice(said), said("again.same"), said("outside")]
    if left:
        paragraphs.append(said(one_or_many("left", left)))
    paragraphs += [said("again.named"),
                   signing.render(run, names, signing.BLOCK_SUBSTANCE).rstrip("\n")]
    if line:
        paragraphs.append(line)
    if ack_line:
        paragraphs.append(ack_line)
    answers = [said("answer.again.sign"), said("answer.again.close")]
    numbered = [f"{n}. {answer}" for n, answer in enumerate(answers, start=1)]
    paragraphs.append(f"**{said('heading.answers')}**\n" + "\n".join(numbered))
    head = f"**[{said('sign.label')}] {said('again.title')}**"
    return "\n\n".join([stop_screen.SCREEN_RULE, head, *paragraphs,
                        stop_screen.SCREEN_RULE]) + "\n"


def compose_since(run, names, sentences, since, plugin_json=None):
    """What changed since the last signature, as a screen of its own with no
    question, put up first whenever a signature left the run open."""
    run = Path(run)
    values, fixed, still, newly = since_values(run, sentences, since)
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    paragraphs = [signing.render(run, names, signing.BLOCK_SINCE).rstrip("\n")]
    if fixed:
        paragraphs.append(said(one_or_many("now-deliverable", len(fixed))))
    if still:
        paragraphs.append(said(one_or_many("since.still", len(still))))
    if newly:
        paragraphs.append(said(one_or_many("since.newly", len(newly))))
    if not since["same"]:
        paragraphs.append(said("since.changed"))
    elif since["not_yet"]:
        paragraphs.append(said("since.same.withheld"))
    else:
        paragraphs.append(said("since.same.deliverable"))
    paragraphs.append(said("kept"))
    head = f"**[{said('since.label')}] {said('since.title')}**"
    return "\n\n".join([stop_screen.SCREEN_RULE, head, *paragraphs,
                        stop_screen.SCREEN_RULE]) + "\n"


def compose_sign_first(run, names, sentences, plugin_json=None, acks=(),
                       ack_line=None):
    """The ordinary screen that asks for the signature, as a list of screens.
    Before it come, each only when it has something to say: what the run
    recorded of its own screens (``screens_told``), the screen with the points
    kept next to the signer's name (``acks``, built by the caller), and a
    [For information] screen naming the files that cannot be handed over yet
    and saying what follows each answer (`references/gates.md`, One subject per
    screen, too). Which of them come is the run's, so no sentence names another
    screen by place (`references/signing-sentences.md`, A sentence names
    another screen by what it is)."""
    run = Path(run)
    doc = signing.verification_of(run)
    withheld = doc.get("not_yet_deliverable") or []
    count = notice_count(run)
    values = {
        "licenses": concluded_licenses(run),
        "notices": f"{count} "
                   + stop_screen.fill(sentences, one_or_many("unit.notice", count), {}),
        "count": len(withheld),
        "withheld": joined(Path(row["path"]).name for row in withheld),
        "sbom_check": deliverable_checks.SBOM_UNCHECKED,
    }
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    values["gate_report"] = said("gate.report")
    destination = stop_screen.report_destination(plugin_json or manifest_tool.PLUGIN_JSON)
    values["url"] = destination

    substance = "\n".join([said("substance.lead"), said("substance.licenses"),
                           said("substance.notices" if count
                                else "substance.notices.none"),
                           said("substance.files")])
    paragraphs = [limits_notice(said), substance, said("substance.named"),
                  signing.render(run, names, signing.BLOCK_SUBSTANCE).rstrip("\n"),
                  said("outside")]
    left = left_to_the_provider(run)
    values["left"] = left
    if left:
        paragraphs.append(said(one_or_many("left", left)))
    line, screens = screens_told(run, sentences)
    if line:
        paragraphs.append(line)
    if ack_line:
        paragraphs.append(ack_line)
    screens = screens + list(acks)

    if withheld:
        manifest = signing.read_json(run / "manifest.json")
        cause, tools, earliest = withheld_makers(run, manifest, withheld)
        values["tool"] = tools
        values["rerun_gloss"] = said(f"gloss.{earliest}")
        gate = stop_screen.first_gate(earliest)
        values["gate"] = said(f"gate.{gate}") if gate else None
        sboms = [Path(row["path"]).name for row in withheld if row["path"] in SBOMS]
        values["sboms"] = joined(sboms)
        # The block's own title line ("Not yet deliverable") heads it; no
        # sentence above it says the same again.
        before = [said(f"fault.{cause}"),
                  signing.render(run, names, signing.BLOCK_NOT_YET).rstrip("\n")]
        if sboms:
            before.append(said("sbom"))
        before += [said(one_or_many("nyd.if-sign", len(withheld))), said("nyd.if-wait"),
                   said("nyd.next")]
        head = f"**[{said('nyd.label')}] {said(one_or_many('nyd.title', len(withheld)))}**"
        screens.append("\n\n".join([stop_screen.SCREEN_RULE, head, *before,
                                     stop_screen.SCREEN_RULE]) + "\n")
        answers = [said(one_or_many("answer.sign.withheld", len(withheld))),
                   said("answer.wait"), said("answer.close")]
    else:
        answers = [said("answer.sign"), said("answer.close")]
    numbered = [f"{n}. {answer}" for n, answer in enumerate(answers, start=1)]
    paragraphs.append(f"**{said('heading.answers')}**\n" + "\n".join(numbered))

    head = f"**[{said('sign.label')}] {said('sign.title')}**"
    screens.append("\n\n".join([stop_screen.SCREEN_RULE, head, *paragraphs,
                                 stop_screen.SCREEN_RULE]) + "\n")
    return screens


def compose_signed_open(run, names, sentences, plugin_json=None):
    """The screens after a signature that left files not yet deliverable: that
    it is done and the run stays open, then what to do once a fixed version is
    out
    (`references/gates.md`, One subject per screen, too)."""
    run = Path(run)
    block = signing.render(run, names, signing.BLOCK_SIGNED_OPEN)
    manifest = signing.read_json(run / "manifest.json")
    withheld = run_stop.open_withheld(manifest)
    destination = stop_screen.report_destination(plugin_json or manifest_tool.PLUGIN_JSON)
    values = {
        "count": len(withheld),
        "withheld": joined(Path(entry["file"]["path"]).name for entry in withheld),
        "url": destination,
        "skill": str(SKILL_DIR / "SKILL.md"),
        "coordinate": f"{manifest['run']['coordinate']}/{run.resolve().name}",
        "run": str(run.resolve()),
    }
    said = lambda row: stop_screen.fill(sentences, row, values)   # noqa: E731
    many = len(withheld)

    done = [block.rstrip("\n"), said("open.evidence"),
            said(one_or_many("open.state", many))]
    later = [said("watch.url" if destination else "watch.none"),
             said(one_or_many("open.resume", many)), frame(sentences, said(stop_screen.resume_row())),
             said("open.close-it"), said("open.close"), said("open.thanks")]
    # As on the stop screens: what is done, then what to do once a fixed version
    # is out; no report screen.
    screens = []
    for label, title, paragraphs in (
            (said("open.label"), said(one_or_many("open.title", many)), done),
            (said("open.label"), said("open.next.title"), later)):
        head = f"**[{label}] {title}**"
        screens.append("\n\n".join([stop_screen.SCREEN_RULE, head, *paragraphs,
                                     stop_screen.SCREEN_RULE]) + "\n")
    return stop_screen.with_go_on(sentences, screens)


def compose(run, names, sentences, screen, plugin_json=None, none_declared=False):
    if screen == "sign":
        return compose_sign(run, names, sentences, plugin_json, none_declared)
    return compose_signed_open(run, names, sentences, plugin_json)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--screen", required=True, choices=SCREENS)
    ap.add_argument("--names", type=Path, default=NAMES,
                    help="the orchestrator skill's references/screen-names.md")
    ap.add_argument("--sentences", type=Path, default=SENTENCES,
                    help="the orchestrator skill's references/signing-sentences.md")
    ap.add_argument("--stop-sentences", type=Path, default=STOP_SENTENCES,
                    help="the orchestrator skill's references/stop-sentences.md")
    ap.add_argument("--out", type=Path, help="write the screen here instead of stdout")
    ap.add_argument("--no-acknowledged-points", action="store_true",
                    help="with sign: the run holds no confirmed "
                         "overrides/verification-wording.yaml because no point is "
                         "left open and no check was settled; the signing screen "
                         "then says the record keeps no point next to the name")
    args = ap.parse_args(argv)
    if args.no_acknowledged_points and args.screen != "sign":
        ap.error("--no-acknowledged-points goes with --screen sign")

    # No signing screen over kept places that no longer
    # hold what the set's writers recorded. What the person would sign is the
    # run's kept files; a file something else wrote or rewrote is not what the
    # run produced, and the signature would vouch for it. Checked here, where
    # the screen is built, so it does not rest on the orchestrator running a
    # check first.
    try:
        findings = manifest_tool.kept_place_findings(args.run, unindexed=False)
    except (OSError, ValueError) as error:
        print(f"render_signing_screen: cannot check the kept places: {error}",
              file=sys.stderr)
        return 1
    if findings:
        print("render_signing_screen: not drawn -- what the run keeps differs from "
              "what the set's writers recorded. Show the person "
              "these lines and do not repair the files yourself:\n  "
              + "\n  ".join(findings), file=sys.stderr)
        return 3

    try:
        names = scope_renderer.read_names(args.names)
        sentences = read_tables(args.sentences, args.stop_sentences)
        screen = compose(args.run, names, sentences, args.screen,
                         none_declared=args.no_acknowledged_points)
    except (NotConfirmed, signing.NotReady) as error:
        # Not exit 1: exit 1 is a call that stops the run as the tool's fault
        # (stop_causes.failed_call_key). This is a step the orchestrator has
        # not taken yet; it takes it and draws the screen again.
        print(f"render_signing_screen: {error}", file=sys.stderr)
        return 4
    except OSError as error:
        print(f"render_signing_screen: cannot read an input: {error}", file=sys.stderr)
        return 1
    except (scope_renderer.RenderError, screen_block.BlockError,
            stop_causes.UnknownCheck, KeyError, ValueError) as error:
        print(f"render_signing_screen: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(screen, encoding="utf-8")
    else:
        sys.stdout.write(screen)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
