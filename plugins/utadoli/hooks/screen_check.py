#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Exit hook: record what the run put on screen, and hold a screen that disagrees
with the run's own files.

The shell around the checks. The checks decide nothing new -- the judgement is in
the scripts, the hook only feeds them the text the orchestrator put out (what the
person's screen showed is not observed by any machine)
and turns a non-zero exit into a block (the substance stays in the
script, the hook is the casing).

Why an exit hook at all. The blocks a gate shows are built by a renderer and
pasted unchanged, and the orchestrator is told to run the check before
putting the screen up. But **a screen leaves no trace in the run**: nothing
downstream could tell whether the block was pasted, whether it was edited, or
whether the prose beside it contradicted it, so a lapse would go unseen.
The hook is called by the harness rather than by
the model, so it holds whether or not the model remembered.

It does the following, in this order.

  **Record.** Every turn that put a frame up is copied to ``<run>/screens/``,
  one file per turn, and registered in the manifest (``role: hook-output``).
  What the harness handed over is what lands, so there is no path by which the
  model can rewrite what it said. Turns from before the coordinate is
  resolved go to ``.work/screens/_runup/`` and are moved in when the run
  directory appears. The upstream reader's records an earlier version of its
  exit hook left outside the index are indexed here too, at the same moment
  (``take_reader_records``).

  **Check the screen against the run.** ``check_screens.py`` reads the record back:
  the frames close and carry a label, the paths the screen offered as grounds
  exist and still hash as the run indexed them, and a sentence naming a distribution
  unit carries that unit's concluded licence.

  **Check the blocks.** Every kind below, told apart by the id in the opening
  rule, and one hook does all of this because the harness's
  ``stop_hook_active`` guard is per hook: a second Stop hook would need its own
  copy of the loop guard, the workspace search and the transcript reader. The
  pairing of id to check is one table (``BLOCK_CHECKS``): with an ``if`` per
  kind, each new kind would mean one more place to write.

    ``obligations/list``        what the licenses demand, against the assessment.
    ``scope/confirmed``         what was written to the declaration, against the
                                declaration -- and against what the person was
                                actually shown before it was written. Read with
                                the line that tells a write, below.
    ``assessment/compatibility`` the compatibility verdict, against the
                                assessment.
    ``assessment/reach``        how far the licences reach, against the
                                assessment.
    ``obligations/entry``       the obligation data's entry for a license, put
                                up when a person asks what a condition would
                                require, against the pinned data and what the
                                assessment recorded for each condition.
    ``scope/coverage``          how far the declaration was verified, against
                                the declaration and the comparison records.
    ``wording/confirmed``       what the person confirmed, against the file they
                                confirmed it in.
    ``wording/draft``           the run's draft put up with the question that asks
                                for the confirmation, against the file the person
                                is asked to open, while it is still the draft
                                placed in the run.
    ``assessment/limits``       what the gate does not emit and what the
                                answer rests on, against the assessment and
                                the comparison report.
    ``assessment/clauses``      the obligation data's own sentences, against
                                the assessment and the ranking.
    ``scope/unverified``        the declared values the run cannot check,
                                against the declaration and the comparison
                                report.
    ``conclusion/ranking``      the order the gate walks its decisions in,
                                against the order the run settled.
    ``conclusion/settled``      what the gate approves once -- the cells the
                                script settled, each unit's license, the
                                conditions checked and the
                                sample -- against the same order.
    ``conclusion/file-evidence`` what the run read for one file, against
                                interpretation's and scan's results.
    ``upstream/excerpt``        not a block in the transcript but a one-line
                                marker the display hook expands on the person's
                                screen: each marker must build from the run's
                                record and files, re-hashed, and a block pasted
                                into the reply is held.
    ``upstream/search``         where a pattern occurs in the run's files and how
                                often, against the same record and materials
                                -- every block on the screen, and every search
                                the turn ran, which must have its block on one
                                of the turn's screens.
    ``verification/closed``     how the run closed -- the verdict, who decided
                                and when, and both records by absolute path and
                                content hash -- against the run's own records.
    ``run/stopped``             where the run stopped -- the cause, the check,
                                the file the finding is in by absolute path and
                                content hash, and what the person's decisions
                                are now -- against the stops the run recorded.
    ``verification/signed-substance`` the files the signature names, by
                                absolute path and content hash, against the
                                run's verification result and the bytes on
                                disk.
    ``verification/not-yet-deliverable`` the files withheld from the
                                recipient, with the cause and what did not
                                hold, against the same result.
    ``verification/signed-open`` the screen after a signature that left the
                                run open -- the verdict, both records and the
                                files withheld, by absolute path and content
                                hash -- against the verdict record and the
                                withheld entries the run recorded.
    ``verification/since-last-signature`` what changed since the last
                                signature of a run it left open -- that
                                record by path and hash, whether each signed
                                file has its hash, and which files are
                                deliverable now -- against the withheld
                                entries, that record and the verification
                                result.
    ``report/built-from``       where each licence's text is taken from, at
                                stage 9 report's first stop, against the
                                run's report plan, conclusion, assessment and
                                the files the plan names.
    ``report/deliverable-checks`` what is checked in each file report makes
                                and what the signature covers, against
                                what render_deliverable_checks.py prints
                                (it reads nothing from the run).
    ``report/group-facts``      what the plan puts in the attribution file
                                for a group, on stage 9 report's group
                                screen, against the run's report plan.

  **Check every write into the stage 1 declaration, told or not.** A write is
  told by one line at the head of the next screen (``render_scope.py --line``),
  and the line carries no block for the table above to key on. So
  this check is keyed on the file: the hook keeps the declaration as it was
  last told in the run's ``.side/scope-told.json``, and at the end of every
  turn compares it with the file. A change, or a line on the turn's screens,
  runs ``check_screen_vs_scope.py --before``: the line has to be what the file
  says, its lines have to have been shown first, and every changed line has to
  fall in a range a line names -- a turn that wrote and told nothing is sent
  back. A passing write leaves its record -- the path, the content hash, the
  range and the lines -- in ``<run>/scope-writes/``, one file per write; the
  screen record keeps the line the person saw. A declaration seen for the first
  time is kept as it is without a check: it is the stage's draft, which the
  gate puts up item by item before anything is written. The approved copy
  landing at the run's root with the bytes the staged one was last told with
  is the gate's approval moving it, not a write.

  Every kind is rebuilt here, not a chosen few: no principle tells the kinds
  worth checking from the rest, and a kind left out is checked at most by the
  count from the ledger's side (G3), and possibly by nothing -- not even a check
  that it was pasted rather than written out in prose. A rule that lives only in
  ``gates.md``, such as putting up a closing screen, can be broken with nothing
  able to see that it was, which is why ``verification/closed`` is a kind of its
  own.

  **Hold a block that lost its frame.** A block is only ever pasted inside a
  screen, so a turn holding one with no `#` frame around it is a
  screen that lost its frame -- and, worse, one this hook would otherwise walk
  past, because the frame is what it recognises a screen by. That is the one
  shape of missing frame it can be certain about, so it is the one it holds.
  The rest -- a gate walked with no frames at all -- has no witness in the turn
  itself and is counted from the ledger's side, at the end of the
  run, by ``check_screens.py``.

  **Hold the run's own words that say what this tool does not decide.** On
  every reply inside a run, framed or not, the prose outside the blocks is
  read for the kinds ``references/gates.md`` names (such as asking the person to comply, having
  them vouch for the product, a legal conclusion, who bears responsibility):
  ``check_wording_vs_obligations.py --unsaid-only``. It sends the reply back to
  be rewritten and is one of the checks a reply with no screen gets. Like
  the rest, it reads the closing reply only, not the earlier messages of the
  same turn.

  **Hold a run that took "next" as an answer.** When the person typed the
  word that turns the page (the ``go-on`` sentence's "next") at a screen that
  asks with numbered choices, the turn must put that screen up again rather
  than choose for them: ``check_reply_vs_asking_screen.py``, reading the reply
  the person answered, what they typed, and every reply of this turn. It is
  also read on a reply with no screen, because moving on in prose is
  the same lapse.

  **Hold a turn that says it wrote to the run's notes and did not.** The
  notes file is where a defect found mid-run goes to get fixed, and "I've
  added this to the run's notes" tells the person they need not keep it
  themselves: ``check_reply_vs_notes.py``, reading this turn's text and the
  inputs of its tool calls that did not fail. Read on every reply too.

  **Hold a turn that says it ran a tool or searched for a word before it
  did.** "I ran validate.py and it printed valid" or "I searched for `by`" is
  read as checked, so the run's own call has to come before the sentence --
  a subagent's run of it does not count (``check_reply_vs_calls.py``, reading
  the session's text and calls in order; only this turn's text is judged).
  The same check holds a sentence saying stage 10 checks or compares a file
  report makes, on a turn without the ``report/deliverable-checks`` block.
  Read on every reply too.

  **Hold a turn in which a call stopped the run unrecorded.** A call that
  ended a way the run cannot go past (``stop_causes.failed_call_key``) is a
  stop, and recording it is not left to the orchestrator: when such a call
  ended in this turn and the run has no stop for it, or the turn put up none
  of its screens, the turn goes back (``check_failed_calls.py``).
  The calls are read from two places. The set's tools write their own
  endings to the working tree's ``.work/failed-calls.jsonl``, which holds
  however a call was joined to other commands; a line no stop covers yet is
  held on every turn until one does. The conversation's record -- a Bash
  result with ``is_error`` that starts ``Exit code N``, read only for a call
  of run.sh or preflight.py made on its own, because a command joined to
  another ends with the other's code -- adds the one ending no line is
  written for (run.sh refusing where the shell stands) and whether this
  turn's own call put its screens up. A turn that recorded a stop and put
  none of its screens up goes back too; whether it recorded one is read from
  the manifest (a ``stopped`` entry written since the person last spoke),
  not from the words of the turn's commands. A stopping check that found something
  is held the same way (the checks and exit codes listed in
  ``stop_causes.STOPPING_CHECK_ENDINGS``), until a stop recorded from its report covers it.
  Read on every reply too.

  **Hold a turn that finished a stage and did not tell it, in an explained
  run.** When the run is told (``.side/explained-run.json`` says ``tell``),
  every stage the ledger gained since this hook last looked must have an
  ``After`` beat naming it, written since that stage was delegated
  (``narration_beats.py``). A stage without one sends the turn back once; the
  ``stop_hook_active`` fire that follows never holds, and the ledger's seq the
  hook looked at is kept in ``.side/narration-checked.json`` so the next turn
  does not ask again. Each hold is kept in ``.side/narration-held.json`` for the
  screen check to count after the run. A run first seen with the mode on starts
  from the ledger as it is: a stage finished before that is not asked about.

  **Hold a turn that waited at a boundary the person chose not to cut.** When
  the ledger gained a stage this turn, the person's answer to where the run
  cuts its context (``session_boundaries``) does not cut after it, the next
  stage has not been delegated, and the closing reply neither asks nor shows a
  stop, the turn goes back once with the sentence to go on
  (``boundary_go_on.py``, which keeps the seq it looked at in
  ``.side/boundary-checked.json``).

What it does not do: judge the writing. It compares text against data.

Contract (Claude Code ``Stop``): read the event JSON on stdin, print
``{"decision": "block", "reason": ...}`` to block, print nothing to allow.
When the closing reply itself is held -- not only earlier screens that could
not be recorded -- the output also carries ``systemMessage``, the line Claude
Code draws under the reply telling the person not to answer it, and the hook
leaves a note for the display hook to mark the screen that replaces it
(``sent_back.py``). The screen held stays on the person's terminal:
it was drawn before this hook ran. Any
error is fail-open -- a hook that cannot read its input must not wedge a
session. ``stop_hook_active`` means this hook already fired for this turn, so it
**records and returns**: recording cannot loop, and dropping the record there
would lose exactly the screens that were sent back and put up again, which are
the ones worth having.

Claude Code only.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent / "skills"
SCRIPTS = SKILLS / "utadoli" / "scripts"
NAMES = SKILLS / "utadoli-scope" / "references" / "screen-names.md"
ASSESSMENT_NAMES = (SKILLS / "utadoli-assessment" / "references"
                    / "screen-names.md")
CONCLUSION_NAMES = (SKILLS / "utadoli-conclusion" / "references"
                    / "screen-names.md")
VERIFICATION_NAMES = (SKILLS / "utadoli-verification" / "references"
                      / "screen-names.md")
REPORT_NAMES = SKILLS / "utadoli-report" / "references" / "screen-names.md"
# The stop screen is not one stage's: a check stops the run at the end of
# whichever stage made what it saw, so its table is the orchestrator's.
ORCHESTRATOR_NAMES = SKILLS / "utadoli" / "references" / "screen-names.md"
# The go-on sentence names the word that turns the page; the check that a
# screen which asks did not take that word as an answer reads it there.
STOP_SENTENCES = SKILLS / "utadoli" / "references" / "stop-sentences.md"
# The obligation block reads a canon table of its own: its sentences are held
# 1:1 against the action table they come from, and merging the two tables would
# put that comparison across both of them.
ASSESSMENT_SENTENCES = (SKILLS / "utadoli-assessment"
                        / "references" / "screen-sentences.md")

# The shape of a block and of a screen's frames is not restated here: a copy of
# it in a second file is a copy that drifts when the width or the shape
# changes. An import that fails leaves this hook doing nothing, which
# is the fail-open contract above.
# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

sys.path.insert(0, str(SCRIPTS))
try:
    import screen_block
    from check_screens import STAGE_NAMES
    from render_obligations import BLOCK_ID as OBLIGATIONS_BLOCK
    from render_scope import BLOCK_CONFIRMED as SCOPE_BLOCK
    from render_scope import BLOCK_COVERAGE as COVERAGE_BLOCK
    from render_compatibility import BLOCK_ID as COMPATIBILITY_BLOCK
    from render_reach import BLOCK_ID as REACH_BLOCK
    from render_obligation_entry import BLOCK_ID as ENTRY_BLOCK
    from render_wording import BLOCK_CONFIRMED as WORDING_BLOCK
    from render_wording import BLOCK_DRAFT as WORDING_DRAFT_BLOCK
    from render_assessment_limits import BLOCK_ID as LIMITS_BLOCK
    from render_assessment_limits import CLAUSES_BLOCK_ID as CLAUSES_BLOCK
    from render_scope import BLOCK_UNVERIFIED as UNVERIFIED_BLOCK
    from render_conclusion_ranking import BLOCK_ID as RANKING_BLOCK
    from render_conclusion_ranking import BLOCK_SETTLED as SETTLED_BLOCK
    from render_file_evidence import BLOCK_ID as FILE_EVIDENCE_BLOCK
    from render_excerpt import BLOCK_ID as EXCERPT_BLOCK
    from render_excerpt import markers as excerpt_markers
    from render_search import BLOCK_ID as SEARCH_BLOCK
    from render_run_closed import BLOCK_ID as CLOSED_BLOCK
    from render_run_stopped import BLOCK_ID as STOPPED_BLOCK
    from render_signing import BLOCK_SUBSTANCE as SUBSTANCE_BLOCK
    from render_signing import BLOCK_NOT_YET as NOT_YET_BLOCK
    from render_signing import BLOCK_SIGNED_OPEN as SIGNED_OPEN_BLOCK
    from render_signing import BLOCK_SINCE as SINCE_BLOCK
    from render_report_plan import BLOCK_ID as BUILT_FROM_BLOCK
    from render_deliverable_checks import BLOCK_ID as DELIVERABLE_CHECKS_BLOCK
    from render_report_group_facts import BLOCK_ID as GROUP_FACTS_BLOCK
    from upstream_places import session_workspace
    from stage_in_progress import ledger_reach, run_directory, stage_for_screen
    import sent_back
    import narration_beats
    import boundary_go_on
except Exception:
    screen_block = None
    STAGE_NAMES = {}
    OBLIGATIONS_BLOCK = SCOPE_BLOCK = COMPATIBILITY_BLOCK = None
    REACH_BLOCK = COVERAGE_BLOCK = WORDING_BLOCK = ENTRY_BLOCK = None
    LIMITS_BLOCK = UNVERIFIED_BLOCK = RANKING_BLOCK = SETTLED_BLOCK = None
    CLAUSES_BLOCK = WORDING_DRAFT_BLOCK = None
    FILE_EVIDENCE_BLOCK = EXCERPT_BLOCK = SEARCH_BLOCK = CLOSED_BLOCK = None
    STOPPED_BLOCK = SUBSTANCE_BLOCK = NOT_YET_BLOCK = SIGNED_OPEN_BLOCK = None
    SINCE_BLOCK = BUILT_FROM_BLOCK = DELIVERABLE_CHECKS_BLOCK = None
    GROUP_FACTS_BLOCK = None
    excerpt_markers = None
    session_workspace = None
    sent_back = None
    narration_beats = None
    boundary_go_on = None

RUNS = (".work", "runs")
RUNUP = (".work", "screens", "_runup")
# The stage 1 declaration's two places in a run -- staged while the gate edits
# it, at the root once approved -- the version the hook last saw told, and
# where a told write is kept.
SCOPE_FILE = "distribution-scope.yaml"
SCOPE_STAGED = ".staging/" + SCOPE_FILE
SCOPE_TOLD = (".side", "scope-told.json")
SCOPE_WRITES = "scope-writes"
# How far into a record to look for its content hash. The header is eight lines
# under one heading, and the scan also stops at the body's own heading, so this
# is a ceiling rather than a count that has to track the header's shape.
HEADER_LINES = 20
# The declaration-against-build report sits beside the run rather than inside
# it: it is written before interpretation, from the orchestrator's own step.
STAGE_META = (".work", "stage-meta")
# The files a person confirms wording in: one per gate that records what they
# said, plus the start-up gate's, which is named for what it fills
# rather than for a stage because it runs before stage 1 scope.
# Listed because the block does not name which gate it came from -- the check
# tries each and the block has to rebuild from one of them.
WORDING_FILES = ("conclusion-wording.yaml", "assessment-wording.yaml",
                 "report-wording.yaml", "verification-wording.yaml",
                 "operator-wording.yaml")

PREFIX = "[Screen check]\n\n"
# Before the run's data exists: the S11 finding of check_screens.py, said by
# the hook itself, since no record is there for the script to read.
FENCED_BEFORE_RUN = (
    "The frame is inside a code fence (```), so it is drawn as code: the label "
    "is not bold. Put the frame outside the fence and put it up again. The "
    "samples in references/ are fenced only because they are samples; copy "
    "what is between the fence lines.")
# The S12 finding of check_screens.py, said by the hook for the same reason.
PRESSED_BEFORE_RUN = (
    "The title starts straight after the label's `]`. Put one space there "
    "(**[Confirm] Who approves this gate**), the form this tool's own screens "
    "are printed in, and put it up again.")
SENT_BACK_BEFORE_RUN = (
    "utadoli: this screen did not pass its check and will be put up again. "
    "Do not answer it; answer the next screen.")
# What says a session opened a run before the run's data exists (``run_opened``):
# the orchestrator skill's name in a Skill call, and the first line of the
# skill's text as the harness puts it in the conversation when it loads it.
ORCHESTRATOR_SKILL = "utadoli:utadoli"
ORCHESTRATOR_LOADED = re.compile(
    r"\ABase directory for this skill: [^\n]*[/\\]skills[/\\]utadoli[/\\]?[ \t]*(?:\n|\Z)")
OBLIGATIONS_LEAD = ("This reply shows the obligations, but they disagree with "
                    "the obligation data. Fix it and put it up again.\n\n")
SCOPE_LEAD = ("This turn wrote into the declaration file, or a screen of it "
              "tells a write. The check found the disagreement below. Fix it "
              "and put it up again.\n\n")
COMPATIBILITY_LEAD = ("This reply shows the compatibility values, but they "
                      "disagree with the run's artifacts. Fix it and put it up again.\n\n")
REACH_LEAD = ("This reply shows how far the licenses reach, but the values "
              "disagree with the run's artifacts. Fix it and put it up again.\n\n")
ENTRY_LEAD = ("This reply shows the obligation data's entry for a license, but "
              "it disagrees with what is rebuilt from the pinned data and the "
              "run's artifacts. Fix it and put it up again.\n\n")
COVERAGE_LEAD = ("This reply shows how far the declaration was verified, but "
                 "it disagrees with what is rebuilt from the declaration file "
                 "and the comparison report. Fix it and put it up again.\n\n")
WORDING_LEAD = ("This reply shows what was written into the record as the "
                "wording the person confirmed, but it disagrees with the "
                "confirmed-wording file. Fix it and put it up again.\n\n")
WORDING_DRAFT_LEAD = ("This reply asks the person to confirm wording and shows "
                      "the run's draft, but the draft it shows is not the file "
                      "they are asked to open. Fix it and put it up again.\n\n")
LIMITS_LEAD = ("This reply shows what this stage does not provide and what "
               "the answer rests on, but it disagrees with what is rebuilt from "
               "the run's artifacts. Fix it and put it up again.\n\n")
CLAUSES_LEAD = ("This reply shows the obligation data's own words, but it "
                "disagrees with what is rebuilt from the run's artifacts. Fix it "
                "and put it up again.\n\n")
UNVERIFIED_LEAD = ("This reply shows the items this run cannot check, but it "
                   "disagrees with what is rebuilt from the declaration file and "
                   "the comparison report. Fix it and put it up again.\n\n")
RANKING_LEAD = ("This reply shows the order in which to look at the "
                "decisions, but it disagrees with what is rebuilt from the order "
                "the run decided. Fix it and put it up again.\n\n")
SETTLED_LEAD = ("This reply shows what is approved once, but it disagrees with "
                "what is rebuilt from the order the run decided. Fix it and put "
                "it up again.\n\n")
FILE_EVIDENCE_LEAD = ("This reply shows the values the run read for each "
                      "file, but they disagree with what is rebuilt from the "
                      "run's records. Fix it and put it up again.\n\n")
EXCERPT_LEAD = ("This reply puts upstream text from a place the run's records "
                "point at on the person's screen, and the check found the points "
                "below. Fix it and put it up again.\n\n")
SEARCH_LEAD = ("This turn searched the run's files for where, and how many times, "
               "a pattern occurs, but what is on screen disagrees with what is "
               "rebuilt from the run's records and files, or a search it ran is "
               "not on screen. Fix it and put it up again.\n\n")
CLOSED_LEAD = ("This reply shows how the run closed, but it disagrees with "
               "what is rebuilt from the run's records. Fix it and put it up again.\n\n")
STOPPED_LEAD = ("This reply shows where the run stopped, but it matches no stop "
                "the run recorded. Record the stop with run_stop.py record, render "
                "the block with render_run_stopped.py, and put it up again.\n\n")
BUILT_FROM_LEAD = ("This reply shows where each licence's text is taken from, but "
                   "it disagrees with what is rebuilt from the run's report plan. "
                   "Render the block with render_report_plan.py and put it up "
                   "again.\n\n")
DELIVERABLE_CHECKS_LEAD = ("This reply says what is checked in each file report "
                           "makes and what the signature covers, but it is not "
                           "what render_deliverable_checks.py prints. Run it and "
                           "paste its block unchanged.\n\n")
GROUP_FACTS_LEAD = ("This reply says what the plan puts in the attribution file "
                    "for a group, but it is not what "
                    "render_report_group_facts.py prints from the run's plan. "
                    "Run it with the same --run and --group and paste its block "
                    "unchanged.\n\n")
SIGNING_LEAD = ("This reply names the files the signature covers or the files "
                "not yet deliverable, says the signed run stays open, or says what "
                "changed since the last signature, but it "
                "disagrees with what is rebuilt from the run's records. Render "
                "the block with render_signing.py, and put it up again.\n\n")
RECORD_LEAD = ("This turn had {seen} screen(s) to write into the run's record, "
               "and {missed} of them could not be written. **A screen is a past "
               "event, so writing it afterwards would make it 'a screen written "
               "later', not 'the screen shown at the time'** (this is why "
               "a disagreement left at the close cannot be fixed). Tell the person it could not be written, then go on. "
               "Also check that the run's directory can be written to (free disk "
               "space, write permission).\n\n")
UNSAID_LEAD = ("This reply says, in the run's own words, something this tool does "
               "not decide (references/gates.md, \"What this tool does not "
               "decide\"): it asks the person to comply, has them vouch for the "
               "product, states a legal conclusion, or says who bears "
               "responsibility -- or writes the person's use as shipping a "
               "product, where the person provides the software and may ship "
               "nothing. Say what the run did and did not do instead; a "
               "license's own words stay inside the block a script rendered. "
               "Rewrite the sentences below and put the reply up again.\n\n")
GO_ON_LEAD = ("The person's last message is the word that turns the page, "
              "typed at a screen that asks. The run went on as though it "
              "were a choice.\n\n")
NOTES_LEAD = ("This turn says it wrote to the run's notes file. "
              "The tool calls of the turn do not show it.\n\n")
CALLS_LEAD = ("This turn says the run ran a tool or searched for a word, and "
              "the run's own calls do not show it happening before the "
              "sentence.\n\n")
LATER_CHECK_LEAD = ("This turn says what stage 10 will check in a file report "
                    "makes, and no screen of this session shows the block "
                    "that says it file by file.\n\n")
FAILED_LEAD = ("A call of this turn ended a way the run cannot go past, so the "
               "run has stopped (references/gates.md, \"Say where the run "
               "stopped\"). Say no cause yourself: record the stop, and put up "
               "the screens the tool prints.\n\n")
COMPOSED_LEAD = ("This turn put up a screen that asks the person to decide, and "
                 "its question and choices were not printed by the set's tool "
                 "(references/gates.md, \"The question and the choices are "
                 "printed\"). The person's terminal drew one line in its place, "
                 "so they have not seen it. Put it up again with the block "
                 "render_gate_screen.py --screen <key> prints, pasted unchanged. "
                 "If no screen of the table fits what happened, the guide has no "
                 "way here: say so in a [For information] frame, write it to the "
                 "run's notes file, and wait for the person; do not offer a "
                 "choice of your own.\n\n")
BOUNDARY_LEAD = ("This turn ended at a stage boundary the person chose not to "
                 "cut, waiting for a word from them.\n\n")
NARRATION_LEAD = ("This run is explained (the person asked for it to be "
                  "told), and this turn finished a stage without telling "
                  "it: since the stage was delegated, no After beat names "
                  "it (references/explained-run.md, \"Narrate at the "
                  "processing-step grain\"). Put the After beat on screen "
                  "-- the + rules, the label below, Result / Outputs / "
                  "Effect / What it shows -- before you go on. This is "
                  "asked once for each stage.\n\n")
SCREEN_LEAD = ("This reply puts up a screen. Compared against the run's "
               "artifacts, it shows the disagreements below. Fix it and put it up again.\n\n")
FRAME_LEAD = ("This reply pastes a block a script rendered, but there is no "
              "screen frame around it. A block goes inside a screen. "
              "Without the frame the reader cannot tell where the screen starts "
              "and stops or what kind of act it is, and the reply is not kept in "
              "the run's record either (the frame characters are what mark "
              "'this is a screen').\n\n"
              "Put a `#` rule above and below, put the act's label on the first "
              "line inside the frame (like **[Confirm | …]**, one of {labels}), "
              "and put it up again.")


def text_blocks(content):
    if isinstance(content, str):
        yield content
        return
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                if block.get("text"):
                    yield block["text"]


def assistant_turns(path):
    """Every assistant reply in the transcript, oldest first.

    **One reply, not one row.** The transcript writes a reply's content blocks
    as rows of their own (its text, then each tool call), and the rows of one
    reply share the message's ``id``. Taken row by row, "the reply before this
    one" can be a fragment of this one, so consecutive rows with the same ``id``
    are joined. A row without an ``id`` stands alone.

    **The transcript can lag the turn.** Claude Code writes it asynchronously, and
    its hooks reference says the transcript may not yet hold the last reply when
    Stop fires (``last_assistant_message`` is the field to read for that one).
    So the last item here is not necessarily this turn's closing reply;
    ``earlier_replies`` is what decides that."""
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return []
    turns, last_id = [], None
    for entry in lines:
        if entry.get("type") != "assistant":
            continue
        message = entry.get("message") or {}
        ident = message.get("id")
        text = "\n".join(text_blocks(message.get("content")))
        if ident and ident == last_id and turns:
            if text.strip():
                turns[-1] = turns[-1] + "\n" + text if turns[-1] else text
            continue
        last_id = ident
        turns.append(text)
    return [turn for turn in turns if turn.strip()]


def is_this_reply(turn, final):
    """Whether ``turn`` (one reply from the transcript) is the closing reply.

    The closing reply is ``final``. A reply of several text blocks is joined
    from its rows here, while ``final`` may be only its last block, so a reply
    that ends with ``final`` counts as well."""
    turn, final = turn.strip(), final.strip()
    return bool(final) and (turn == final or turn.endswith(final))


def earlier_replies(turns, final):
    """The replies the person had been shown before the closing one.

    The closing reply is left out only when the transcript already holds it.
    Dropping the transcript's last reply unconditionally is wrong whenever the
    transcript lags: the reply dropped is then the one before, and a line that
    reply showed reads as never shown, so a faithful screen is sent back."""
    if turns and is_this_reply(turns[-1], final):
        return turns[:-1]
    return list(turns)


def searches_this_turn(path, final=""):
    """``(commands, text)``: the ``render_search.py`` command lines the turn ran
    that succeeded, and the text of the turn's replies.

    The turn starts after the person's last message: an entry of type ``user``
    that is neither a tool's result nor one the harness added (``isMeta``, such
    as a hook's send-back, which continues the same turn). Which calls are
    searches is the check's to say (``check_screen_vs_search.ran_selection``);
    this hands it every Bash command that names the script.

    ``final`` is the closing reply, added to the text when the transcript does
    not hold it yet (``assistant_turns`` says why it may not): a block pasted
    only there would otherwise read as missing from the screen."""
    commands, text = _searches_in(path)
    if final.strip() and final.strip() not in text:
        text = text + "\n" + final if text else final
    return commands, text


def _searches_in(path):
    if not path:
        return [], ""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return [], ""
    calls, failed, texts = {}, set(), []
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            results = [b for b in content if isinstance(b, dict)
                       and b.get("type") == "tool_result"] \
                if isinstance(content, list) else []
            if not results and not entry.get("isMeta"):
                calls, failed, texts = {}, set(), []   # the person spoke
                continue
            failed |= {b.get("tool_use_id") for b in results if b.get("is_error")}
        elif entry.get("type") == "assistant" and isinstance(content, list):
            texts += list(text_blocks(content))
            for block in content:
                if (isinstance(block, dict) and block.get("type") == "tool_use"
                        and block.get("name") == "Bash"):
                    command = str((block.get("input") or {}).get("command", ""))
                    if "render_search.py" in command:
                        calls[block.get("id")] = command
    return [c for i, c in calls.items() if i not in failed], "\n".join(texts)


def person_and_asked(path):
    """``(person, asked, turn)``: the person's last message, the reply they
    sent it in answer to, and the text this turn has put out since.

    The person's message is a ``user`` entry that is neither a tool's result nor
    one the harness added (``isMeta``, such as a hook's send-back), as in
    ``searches_this_turn``. ``asked`` is every assistant text between the
    message before it and this one, which is the reply that was on the
    person's screen when they typed. ``None`` when the transcript holds no
    message from the person."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return None
    person, before, since = None, [], []
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            results = [b for b in content if isinstance(b, dict)
                       and b.get("type") == "tool_result"] \
                if isinstance(content, list) else []
            if results or entry.get("isMeta"):
                continue
            person = "\n".join(text_blocks(content))
            before, since = since, []
        elif entry.get("type") == "assistant":
            since += list(text_blocks(content))
    if person is None:
        return None
    return person, "\n".join(before), "\n".join(since)


def check_go_on(root, data, final):
    """The finding when the run took the go-on word as a choice, or None.

    Fail-open like the rest: a transcript it cannot read, or a script that
    cannot run, is no finding."""
    taken = person_and_asked(data.get("transcript_path"))
    if taken is None:
        return None
    person, asked, turn = taken
    if final.strip() and final.strip() not in turn:
        turn = turn + "\n" + final if turn else final
    tmp = root / ".work" / "tmp"
    paths = {name: tmp / f"go-on-{name}.txt" for name in ("asked", "person", "reply")}
    for name, text in (("asked", asked), ("person", person), ("reply", turn)):
        if not write(paths[name], text):
            return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_reply_vs_asking_screen.py"),
         "--asked", str(paths["asked"]), "--person", str(paths["person"]),
         "--reply", str(paths["reply"]), "--sentences", str(STOP_SENTENCES)],
        capture_output=True, text=True)
    if result.returncode != 1:
        return None
    return result.stdout.strip() or None


def calls_this_turn(path):
    """The inputs of the tool calls made since the person last spoke that did
    not fail, or ``None`` when the transcript cannot be read. Where the turn
    starts is read as in ``searches_this_turn``."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return None
    calls, failed = {}, set()
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            results = [b for b in content if isinstance(b, dict)
                       and b.get("type") == "tool_result"] \
                if isinstance(content, list) else []
            if not results and not entry.get("isMeta"):
                calls, failed = {}, set()      # the person spoke
                continue
            failed |= {b.get("tool_use_id") for b in results if b.get("is_error")}
        elif entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    calls[block.get("id")] = block.get("input") or {}
    return [given for ident, given in calls.items() if ident not in failed]


_EXIT_CODE = re.compile(r"Exit code (\d+)\b")
_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)\Z", re.S)
_PYTHON = re.compile(r"python3?(\.\d+)?\Z")


def lone_call(command, cwd):
    """``{"run_sh", "script", "args"}`` for a Bash command that runs
    ``containers/run.sh`` or ``preflight.py`` on its own, else None.

    On its own means what the call's exit code is that tool's: only plain
    ``NAME=value`` assignments before it (joined with ``;`` or ``&&``), and
    nothing after it but redirections. A command joined to anything else ends
    with that other command's code, so it is not read here. The words are
    split by the entry hook's own tokenizer (``upstream_guard.tokens``), and
    the variables the command sets are the only ones expanded, with the
    plugin's root."""
    try:
        import upstream_guard
        items = upstream_guard.tokens(command or "")
    except Exception:
        return None
    commands, ops, current = [], [], []
    for kind, item in items:
        if kind == "op":
            commands.append(current)
            ops.append(item)
            current = []
        else:
            current.append((kind, item))
    commands.append(current)
    while commands and not commands[-1]:
        commands.pop()
        if ops:
            ops.pop()
    if not commands or not all(commands) or any(op not in (";", "&&") for op in ops):
        return None
    values = {"CLAUDE_PLUGIN_ROOT": os.environ.get("CLAUDE_PLUGIN_ROOT",
                                                   str(HERE.parent))}

    def expand(word):
        out = []
        for kind, text in getattr(word, "parts", ()):
            if kind == "lit":
                out.append(text)
            elif kind == "var" and text in values:
                out.append(values[text])
            else:
                return None
        return "".join(out)

    for earlier in commands[:-1]:
        for kind, word in earlier:
            match = _ASSIGNMENT.match(expand(word) or "") if kind == "word" else None
            if match is None:
                return None
            values[match.group(1)] = match.group(2)
    words, rest = [], iter(commands[-1])
    for kind, item in rest:
        if kind == "redir":
            next(rest, None)
            continue
        words.append(expand(item))
    while words and words[0] and _ASSIGNMENT.match(words[0]):
        words.pop(0)
    if not words or None in words:
        return None

    def at(value):
        return str(Path(cwd or ".", value))

    def python_call(args):
        args = list(args)
        while args and args[0].startswith("-"):
            args.pop(0)
        return (args[0], args[1:]) if args else (None, [])

    first, args = words[0], words[1:]
    if os.path.basename(first) in ("bash", "sh") and args and args[0].endswith(
            "containers/run.sh"):
        first, args = args[0], args[1:]
    if first.endswith("containers/run.sh"):
        if args[:1] == ["--build"]:
            return {"run_sh": at(first), "script": None, "args": []}
        while args and args[0] != "--" and args[0].startswith("-"):
            if args.pop(0) == "--venv" and args:
                args.pop(0)
        if args[:1] == ["--"]:
            args = args[1:]
        script, script_args = (python_call(args[1:]) if args and _PYTHON.match(
            os.path.basename(args[0])) else (None, []))
        return {"run_sh": at(first), "script": at(script) if script else None,
                "args": script_args}
    if _PYTHON.match(os.path.basename(first)):
        first, args = python_call(args)
    if first and first.endswith("scripts/preflight.py"):
        return {"run_sh": None, "script": at(first), "args": args}
    return None


def validated_record(args, cwd):
    """The file ``validate.py --schema S [--run R] <file>`` checked, read as
    the tools' own lines are read (``failed_call_lines``)."""
    try:
        import failed_call_lines
    except Exception:
        return None
    return failed_call_lines.validated_record(args, cwd)


def failed_calls_this_turn(path, cwd):
    """The calls of this turn that ended other than 0, as ``check_failed_calls``
    reads them, or ``None`` when the transcript cannot be read.

    A failed call is a Bash call whose result carries ``is_error`` and starts
    ``Exit code N``, and only one that ran ``containers/run.sh`` or
    ``preflight.py`` on its own (``lone_call``) is read. For run.sh, the tool
    is the script it ran, except for run.sh's own 69 and a call with no
    script (``--build``). Where the turn starts is read as in
    ``searches_this_turn``."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return None
    uses, codes = {}, {}
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            results = [b for b in content if isinstance(b, dict)
                       and b.get("type") == "tool_result"] \
                if isinstance(content, list) else []
            if not results and not entry.get("isMeta"):
                uses, codes = {}, {}            # the person spoke
                continue
            for block in results:
                if not block.get("is_error"):
                    continue
                text = "\n".join(text_blocks(block.get("content")))
                match = _EXIT_CODE.match(text.lstrip())
                if match:
                    codes[block.get("tool_use_id")] = int(match.group(1))
        elif entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if (isinstance(block, dict) and block.get("type") == "tool_use"
                        and block.get("name") == "Bash"):
                    uses[block.get("id")] = str(
                        (block.get("input") or {}).get("command", ""))
    out = []
    for ident, code in codes.items():
        call = lone_call(uses.get(ident), cwd)
        if call is None:
            continue
        if call["run_sh"] and (code == 69 or call["script"] is None):
            tool = call["run_sh"]
        else:
            tool = call["script"]
        target = (validated_record(call["args"], cwd)
                  if os.path.basename(tool) == "validate.py" else None)
        out.append({"tool": tool, "exit": code, "target": target})
    return out


def turn_started_at(path):
    """The moment the person's last message was written, as the transcript
    gives it, or ``None`` when it cannot be read or carries none. The person's
    message is read as in ``person_and_asked``."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return None
    started = None
    for entry in lines:
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            continue
        started = entry.get("timestamp") if isinstance(entry.get("timestamp"), str) else None
    return started


def stop_recorded_since(run, started):
    """Whether the run's manifest holds a ``stopped`` entry written at or after
    ``started``. Compared to the second, the manifest's precision. False when
    either cannot be read (fail-open)."""
    if not started or len(started) < 19:
        return False
    try:
        doc = json.loads((Path(run) / "manifest.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    since = started[:19]
    return any(isinstance(e, dict) and e.get("event") == "stopped"
               and str(e.get("at", ""))[:19] >= since
               for e in doc.get("stops") or [])


def check_failed_calls(root, data, final):
    """The finding when a call of this turn stopped the run and the run did
    not record it or put its screens up, or None. Fail-open like the rest."""
    run = run_directory(root)
    if run is None:
        return None
    calls = failed_calls_this_turn(data.get("transcript_path"), data.get("cwd")) or []
    # Any stop recorded this turn -- a failed call's, or one from a stopping
    # check's report -- has to have its screens up. Whether one was is read
    # from the manifest, not from the words of this turn's commands: a note
    # that only mentions run_stop.py and a recorded stop records nothing.
    recorded = stop_recorded_since(run, turn_started_at(data.get("transcript_path")))
    taken = person_and_asked(data.get("transcript_path"))
    turn = taken[2] if taken else ""
    if final.strip() and final.strip() not in turn:
        turn = turn + "\n" + final if turn else final
    tmp = root / ".work" / "tmp"
    given, text = tmp / "failed-calls.json", tmp / "failed-calls-turn.txt"
    if not (write(given, json.dumps(calls)) and write(text, turn)):
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_failed_calls.py"), "--run", str(run),
         "--calls", str(given), "--turn", str(text), "--tree", str(root)]
        + (["--recorded-this-turn"] if recorded else []),
        capture_output=True, text=True)
    if result.returncode != 1:
        return None
    return result.stdout.strip() or None


def check_notes_claim(root, data, final):
    """The finding when the turn says it wrote to the notes and did not, or
    None. Fail-open like the rest."""
    calls = calls_this_turn(data.get("transcript_path"))
    if calls is None:
        return None
    taken = person_and_asked(data.get("transcript_path"))
    turn = taken[2] if taken else ""
    if final.strip() and final.strip() not in turn:
        turn = turn + "\n" + final if turn else final
    tmp = root / ".work" / "tmp"
    reply, given = tmp / "notes-reply.txt", tmp / "notes-calls.json"
    if not (write(reply, turn)
            and write(given, json.dumps(calls, ensure_ascii=False))):
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_reply_vs_notes.py"),
         "--reply", str(reply), "--calls", str(given)],
        capture_output=True, text=True)
    if result.returncode != 1:
        return None
    return result.stdout.strip() or None


def session_events(path, final=""):
    """The session's text blocks and tool calls, oldest first, each marked
    ``"before"`` or ``"turn"`` (since the person last spoke, read as in
    ``searches_this_turn``), or ``None`` when the transcript cannot be read.
    ``final`` is added as the turn's last text when the transcript does not
    hold it yet (``assistant_turns`` says why it may not). A call that failed
    still counts: its output was in front of the run all the same."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return None
    events, start = [], 0
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user":
            results = [b for b in content if isinstance(b, dict)
                       and b.get("type") == "tool_result"] \
                if isinstance(content, list) else []
            if not results and not entry.get("isMeta"):
                start = len(events)            # the person spoke
        elif entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    events.append({"kind": "text", "text": block.get("text", "")})
                elif block.get("type") == "tool_use":
                    events.append({"kind": "call", "name": block.get("name"),
                                   "input": block.get("input") or {}})
    for index, event in enumerate(events):
        event["at"] = "turn" if index >= start else "before"
    turn_text = "\n".join(e["text"] for e in events[start:] if e["kind"] == "text")
    if final.strip() and final.strip() not in turn_text:
        events.append({"at": "turn", "kind": "text", "text": final})
    return events


def before_report_recorded(root):
    """Whether the run this workspace resolves to has no ledger entry for
    stage 9 report yet. Until then a sentence promising what stage 10 will
    check in report's files is held; at stage 10 the run says what it did
    check. No run, or a manifest that cannot be read, counts as before."""
    try:
        run = run_directory(root)
        if run is None:
            return True
        ledger = json.loads((Path(run) / "manifest.json").read_text(
            encoding="utf-8")).get("ledger", [])
    except Exception:
        return True
    return not any(entry.get("stage") == "report" for entry in ledger
                   if isinstance(entry, dict))


def calls_lead(found):
    """The lead for what ``check_reply_vs_calls.py`` printed: one per kind
    of finding it holds, so a held sentence about a later check is not
    introduced as a claim about a tool run."""
    lead = ""
    if "- It says it " in found:
        lead += CALLS_LEAD
    if "- It says what a later check" in found:
        lead += LATER_CHECK_LEAD
    return lead or CALLS_LEAD


def check_calls_claim(root, data, final):
    """The finding when the turn says it ran a tool or searched for a word
    before any call of its own did, or None. Fail-open like the rest."""
    events = session_events(data.get("transcript_path"), final)
    if not events:
        return None
    given = root / ".work" / "tmp" / "calls-events.json"
    if not write(given, json.dumps(events, ensure_ascii=False)):
        return None
    command = [sys.executable, str(SCRIPTS / "check_reply_vs_calls.py"),
               "--events", str(given)]
    if before_report_recorded(root):
        command.append("--later-checks")
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 1:
        return None
    return result.stdout.strip() or None


def check_narration(root, data, final):
    """The stages this turn finished without an ``After`` beat, as the text
    that sends it back, or None (the module docstring has the rule).

    Called only on a first fire: the ``stop_hook_active`` fire that follows a
    hold leaves the mark where this one put it."""
    if narration_beats is None:
        return None
    try:
        run = run_directory(root)
        if run is None or not narration_beats.telling(run):
            return None
        entries = narration_beats.ledger(run)
        last = max((seq for seq, _ in entries), default=0)
        since = narration_beats.checked_seq(run)
        narration_beats.mark_checked(run, last)
        if since is None:
            return None                     # first look: start from here
        names = set(STAGE_NAMES.values()) | {narration_beats.DISPATCHER}
        untold = []
        for seq, stage in entries:
            if seq <= since or not stage or stage in untold:
                continue
            text = narration_beats.since_delegation_of(
                data.get("transcript_path"), stage, names)
            if narration_beats.told(text + "\n" + (final or ""), stage,
                                    "After", STAGE_NAMES):
                continue
            narration_beats.record_hold(run, "After", stage, seq)
            untold.append(stage)
    except Exception:
        return None                         # fail-open
    if not untold:
        return None
    number = {name: n for n, name in STAGE_NAMES.items()}
    return "\n".join(
        f"- {stage}: **[Explanation | "
        f"{('Stage %d/10 %s' % (number[stage], stage)) if stage in number else 'Dispatcher'}"
        f" | Step 5/6 finalize | After]**" for stage in untold)


def check_boundary(root, final):
    """The finding when this turn stopped at a stage boundary the person's
    answer does not cut, or None (``boundary_go_on``, which says when).

    Called only on a first fire, like the narration check."""
    if boundary_go_on is None:
        return None
    try:
        run = run_directory(root)
        return boundary_go_on.finding(run, final) if run is not None else None
    except Exception:
        return None


def check_composed(root, replies):
    """The finding when a reply of this turn holds a deciding screen the set's
    tool did not print, or None (``gate_screen.judge``, the same function the
    display hook uses, so a frame the person did not see is the frame sent
    back). ``replies`` are the turn's framed replies not judged before and the
    closing one. The values a block carries are also built again from the
    run's records (``gate_values.check_shown``), which the display hook cannot
    read: a value the record does not hold -- the approver, a file, a name the
    person typed -- is sent back, so no text of the orchestrator's sits between
    the dotted rules."""
    try:
        import gate_screen
        import gate_values
        table = gate_screen.load()
    except Exception:
        return None                          # fail-open
    run = run_directory(root)
    found, seen = [], set()
    for reply in replies:
        for frame in screen_block.frames(reply):
            if frame.kind != "screen" or frame.in_fence:
                continue
            body = [line for _, line in frame.body]
            verdict = gate_screen.judge(frame.label, body, table)
            head = body[[i for i, l in enumerate(body) if l.strip()][0]].strip() \
                if any(l.strip() for l in body) else ""
            if not verdict.passes:
                line = f"- {head}: {verdict.why}"
            elif verdict.key in gate_values.READERS:
                _, values = gate_screen.values_on(body, table)
                where = (Path(values.get("run", "")) if verdict.key == "startup-resume"
                         else run)
                if where is None:
                    continue
                why = gate_values.check_shown(where, verdict.key, values)
                if not why:
                    continue
                line = f"- {head}: {why}"
            else:
                continue
            if line not in seen:
                seen.add(line)
                found.append(line)
    return "\n".join(found) or None


def run_opened(path):
    """Whether this session loaded the orchestrator skill, the one a run
    starts from (``utadoli:utadoli``).

    Before the run's data exists this is the one sign that the conversation
    is a run: section 0 and the first screen come after the skill is loaded
    and before preflight makes the data. Two shapes in the transcript say it:
    the Skill call that names the skill, and the skill's text the harness puts
    in the conversation when it is loaded, whose first line names the skill's
    directory (this one is there too when the person typed the skill as a
    slash command, with no Skill call). The skill is loaded once, at the start,
    so a transcript that lags the turn (``assistant_turns``) still holds it.

    Fail-open like the rest: a transcript it cannot read is read as no run,
    so the first screen goes unchecked there, as it did before this check
    was added, rather than a conversation outside utadoli being held."""
    if not path:
        return False
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [json.loads(line) for line in handle if line.strip()]
    except Exception:
        return False
    for entry in lines:
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if (isinstance(block, dict) and block.get("type") == "tool_use"
                        and block.get("name") == "Skill"
                        and (block.get("input") or {}).get("skill")
                        == ORCHESTRATOR_SKILL):
                    return True
        elif entry.get("type") == "user" and entry.get("isMeta"):
            if any(ORCHESTRATOR_LOADED.match(text)
                   for text in text_blocks(content)):
                return True
    return False


def final_message(data, turns):
    """The text the person is left reading at the end of this turn."""
    final = data.get("last_assistant_message")
    if isinstance(final, str) and final.strip():
        return final
    return turns[-1] if turns else ""


def workspace(data):
    """The working tree of the run this session is in, or None.

    One answer for every hook of the set (`upstream_places.session_workspace`):
    the directory the session was opened in when a run lives there, else the
    highest directory above the current one that holds a run's data. **No
    fallback to a default location.** A run happens inside its working tree
    (``containers/run.sh`` mounts the working tree and nothing else), so a turn
    from anywhere else is not a run's screen, and holding it against whatever
    run sits in some other place would be a block the reader cannot act on.
    """
    if session_workspace is None:
        return None
    return session_workspace(data)


def candidates(root, name):
    runs = root.joinpath(*RUNS)
    if not runs.is_dir():
        return []
    return sorted(runs.rglob(name))


def write(path, text):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except Exception:
        return False
    return True


# ---------------------------------------------------------------------------
# Recording the screen


def stage_of(reply, run):
    """Which stage a screen belongs to (``stage_in_progress.stage_for_screen``).

    Only a frame's label is read, never the prose: a sentence such as "the run
    stopped before stage 5" names a stage the screen does not belong to. A
    gate's screens go up before the ledger has an entry for that stage, so the
    stage the run last delegated answers when no label does."""
    labels = [dict(frame.body).get(frame.label_line, "")
              for frame in screen_block.frames(reply) if frame.label_line]
    return stage_for_screen(labels, run, STAGE_NAMES)


def next_name(directory, prefix):
    directory.mkdir(parents=True, exist_ok=True)
    taken = len(list(directory.glob(f"{prefix}*.md")))
    return f"{prefix}{taken + 1:02d}.md"


def coordinate_of(root, run):
    """The coordinate the run recorded, not one derived from its path.

    The path under the runs root is the coordinate *plus* the run's own
    directory name (a run is named when it opens), so deriving would put the two
    in one string. The
    manifest is authoritative for identity, so it is read instead.
    """
    try:
        return json.loads((run / "manifest.json").read_text(
            encoding="utf-8"))["run"]["coordinate"]
    except Exception:
        return "(the coordinate cannot be read)"


def not_drawn(frames):
    """How many of the reply's frames the display hook drew as one line
    instead (``gate_screen.judge`` turned them down), as the header says it."""
    try:
        import gate_screen
        table = gate_screen.load()
        count = sum(1 for frame in frames
                    if frame.kind == "screen"
                    and not gate_screen.judge(
                        frame.label, [line for _, line in frame.body], table).passes)
    except Exception:
        return "not counted (the table of gate screens could not be read)"
    return f"{count} deciding screen(s) the set's tool did not print"


def record_text(reply, coordinate, run_name, seq, stage):
    """The hook's header, then the turn unchanged.

    The header is the hook's own: how many frames it counted, and the hash of
    the body it copied, so that a record edited afterwards stops matching its
    own header. Everything below the heading is the turn, byte for byte -- the
    orchestrator keeps no second rendering of it, because a rendering the model
    writes is evidence of nothing.
    """
    frames = screen_block.frames(reply)
    body = body_of(reply)
    digest = digest_of(reply).split(":", 1)[1]
    header = [
        f"- Coordinate: {coordinate}",
        f"- Run: {run_name}",
        f"- Recorded at: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- Ledger reached: seq{seq}" if seq else "- Ledger reached: none yet",
        f"- Stage: {stage}",
        f"- Frames: screen {sum(1 for f in frames if f.kind == 'screen')}"
        f", narration {sum(1 for f in frames if f.kind == 'narration')}",
        f"- Reply content hash: sha256:{digest}",
        f"- Reply bytes: {len(body.encode('utf-8'))}",
        f"- Not drawn: {not_drawn(frames)}",
    ]
    return ("# Screen record\n\n" + "\n".join(header)
            + "\n\n## Screen (copied by the hook, verbatim below)\n\n" + body)


def index_in_run(run, relative):
    """Put the record in the run's file index (role comes from the path)."""
    try:
        subprocess.run([sys.executable, str(SCRIPTS / "manifest.py"), "add-files",
                        "--run", str(run), relative],
                       capture_output=True, text=True, timeout=10)
    except Exception:
        pass                                # fail-open; G2 reports the gap


def take_runup(root, run):
    """Bring the screens shown before the coordinate was resolved into the run.

    Written by the hook rather than by the orchestrator: the hook reads the
    workspace itself, so it can tell that the run directory now exists, and
    the move does not depend on the orchestrator remembering a step. Their
    seq is 0 -- the run had recorded nothing when they went up -- and their
    stage is the run's preparation, which is not one of the ten.
    """
    source = root.joinpath(*RUNUP)
    if not source.is_dir():
        return
    for path in sorted(source.glob("*.md")):
        name = next_name(run / "screens", "seq00-startup-")
        try:
            path.replace(run / "screens" / name)
        except Exception:
            continue
        index_in_run(run, f"screens/{name}")


def take_reader_records(run):
    """Index the upstream reader's records that its exit hook wrote and the
    index does not name yet.

    The reader's exit hook indexes each record as it writes it. A record an
    earlier version of that hook wrote was left outside the index, and the
    check of the kept places stops the run on it; the run then goes on under
    a fixed version, and this brings the record in at the first screen it puts
    up. Which files those are is the reader's hook's to say
    (``excerpt_check.left_out_of_index``).
    """
    try:
        sys.path.insert(0, str(HERE))
        from excerpt_check import left_out_of_index
        rels = left_out_of_index(run)
    except Exception:
        return                              # fail-open; the kept-places check reports it
    for rel in rels:
        index_in_run(run, rel)


def body_of(reply):
    """The reply as it is written into a record: newline-terminated."""
    return reply if reply.endswith("\n") else reply + "\n"


def digest_of(reply):
    """The content hash a record's header carries for this reply."""
    return "sha256:" + hashlib.sha256(body_of(reply).encode("utf-8")).hexdigest()


def recorded_digests(root):
    """The content hash of every reply this workspace has already recorded.

    Read from the records' own headers rather than from a list kept beside
    them: the records are the run's artifacts, and a second list can disagree
    with what is actually there. Only the header is read -- the hash is on one
    of its first lines -- so this stays cheap when a run holds a hundred of them.
    """
    found = set()
    places = []
    run = run_directory(root)
    if run is not None:
        places.append(run / "screens")
    places.append(root.joinpath(*RUNUP))
    for place in places:
        if not place.is_dir():
            continue
        for path in place.glob("*.md"):
            try:
                with open(path, encoding="utf-8") as handle:
                    for _ in range(HEADER_LINES):
                        line = handle.readline()
                        if not line or line.startswith("## "):
                            break
                        if "Reply content hash" in line:
                            found.add(line.split(":", 1)[1].strip())
                            break
            except OSError:
                continue
    return found


def record_pending(root, turns, final):
    """Record every framed reply this workspace has not recorded yet.

    **The trigger is not "the last reply of the turn".** What is recorded is
    the screens of a turn where a frame appeared, and the orchestrator drives a
    stage by calling tools inside one reply, so the screens it puts up on the
    way are not the reply the turn ends with. Most replies that carry a frame
    are not the last of their turn, so reading only the last would lose most
    screens, a whole manual-approval gate among them.

    **What is already recorded is decided by content hash, not by a turn
    boundary.** The hook has no boundary to read -- a transcript's tool results
    arrive as the same kind of row a person's input does -- and a hash also
    catches up a turn the hook missed entirely. Two byte-identical replies count
    as one; they would be indistinguishable in the record anyway.

    **``final`` is recorded even when the transcript is unreadable.** The harness
    hands the closing reply over directly, and that one is the screen most likely
    to be a gate; losing it because a file could not be opened would trade the
    lapse this fixes for a narrower one.

    Returns ``(written, missed)`` where ``written`` is ``(reply, path)`` in the
    order recorded, and ``missed`` counts the ones that could not be written.
    A screen that could not be written is reported, never swallowed: it is a past
    event, so writing it later would make it a record of something else.
    """
    replies = list(turns)
    if final and (not replies or not is_this_reply(replies[-1], final)):
        replies.append(final)
    done = recorded_digests(root)
    written, missed = [], 0
    for reply in replies:
        if not screen_block.frames(reply):
            continue
        digest = digest_of(reply)
        if digest in done:
            continue
        path = record_screen(root, reply)
        if path is None:
            missed += 1
            continue
        done.add(digest)
        written.append((reply, path))
    return written, missed


def record_screen(root, reply):
    """Write this reply where it belongs, and return the record's path, or
    None when it could not be written.

    **A directory that cannot be made is a screen not written, not a crash.**
    The caller counts a None as missed and tells the run; an exception here
    would end the hook before that, and the screen would be lost with nothing
    said (as when a file sits where ``.work/screens`` should be).
    """
    try:
        return _record_screen(root, reply)
    except OSError:
        return None


def _record_screen(root, reply):
    run = run_directory(root)
    if run is None:
        directory = root.joinpath(*RUNUP)
        name = next_name(directory, "runup-")
        text = record_text(reply, "(preparing the run; no coordinate yet)",
                           "(none yet)", 0, "startup")
        return (directory / name) if write(directory / name, text) else None

    take_runup(root, run)
    take_reader_records(run)
    seq, _ = ledger_reach(run)
    stage = stage_of(reply, run)
    name = next_name(run / "screens", f"seq{seq:02d}-{stage}-")
    text = record_text(reply, coordinate_of(root, run), run.name, seq, stage)
    if not write(run / "screens" / name, text):
        return None
    index_in_run(run, f"screens/{name}")
    return run / "screens" / name


def check_screen(record):
    """Findings from the screen check, or None."""
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screens.py"), str(record)],
        capture_output=True, text=True)
    if result.returncode == 0:
        return None
    return "\n".join(line for line in result.stdout.splitlines()
                     if "[error" in line) or result.stdout.strip()


# ---------------------------------------------------------------------------
# Checking the blocks


def check_compatibility(root, screen, shown=None):
    """Findings from the compatibility check, or None.

    Same walk over candidates as the obligation check: several runs can share a
    workspace, and the assessment that produced the block is the one whose
    rebuild matches it. A block built from a different run differs in its source
    line, so a mismatch here means "not this run's" as often as it means
    "wrong" -- the finding is reported only once every candidate has been tried.
    """
    mismatch = None
    for candidate in candidates(root, "assessment-result.json"):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_screen_vs_compatibility.py"),
             "--screen", str(screen), "--assessment", str(candidate),
             "--names", str(ASSESSMENT_NAMES)],
            capture_output=True, text=True)
        if result.returncode in (0, 3):
            return None
        if result.returncode == 2:
            continue                        # this file is not readable; try next
        mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def comparison_reports(root):
    """Every declaration-against-build report this workspace holds.

    The report exists in two places and both are the same report: interpretation
    writes it beside the run (before the coordinate is even resolved) and stage 10
    has it placed inside the run as ``checks/declared-vs-built.json``. Two blocks
    are built from it -- the coverage table at stage 8 and the unverified list
    before the signature -- so the search is here once rather than each check
    knowing one location, so the two cannot drift apart (one question, one
    answer).
    """
    meta = root.joinpath(*STAGE_META)
    found = list(candidates(root, "declared-vs-built.json"))
    if meta.is_dir():
        found += sorted(meta.rglob("declared-vs-built.json"))
    seen, out = set(), []
    for path in found:
        key = path.resolve()
        if key not in seen:
            seen.add(key)
            out.append(path)
    return out


def _scope_block_check(tool, root, screen):
    """Findings from a check that reads the declaration and the report, or None.

    Two artifacts are needed rather than one, so every pair is tried and the pair
    that rebuilds the block is this run's -- the same walk the other checks make
    over their single artifact. Shared by the two blocks built from that pair.
    """
    reports = comparison_reports(root)
    mismatch = None
    for scope_path in candidates(root, "distribution-scope.yaml"):
        for report in reports:
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / tool),
                 "--screen", str(screen), "--scope", str(scope_path),
                 "--report", str(report), "--names", str(NAMES)],
                capture_output=True, text=True)
            if result.returncode in (0, 3):
                return None
            if result.returncode == 2:
                continue                    # this pair is not readable; try next
            mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_coverage(root, screen, shown=None):
    """Findings from the declared-coverage check, or None."""
    return _scope_block_check("check_screen_vs_coverage.py", root, screen)


def check_unverified(root, screen, shown=None):
    """Findings from the unverified-values check, or None."""
    return _scope_block_check("check_screen_vs_unverified.py", root, screen)


def check_obligations(root, screen, shown=None):
    """Findings from the obligation check, or None."""
    for candidate in candidates(root, "assessment-result.json"):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_wording_vs_obligations.py"),
             "--screen", str(screen), "--assessment", str(candidate),
             "--names", str(ASSESSMENT_SENTENCES)],
            capture_output=True, text=True)
        # The unit is read from the block itself, so several runs in one
        # workspace do not have to be told apart here: the assessment that names
        # the unit is the one that answers. An assessment that does not name it
        # exits 1 saying so, which is not this screen's problem -- keep looking.
        if result.returncode in (0, 3):
            return None
        if "unit you provide" in result.stdout and "is not in" in result.stdout:
            continue
        return result.stdout.strip() or result.stderr.strip()
    return None


def check_unsaid(root, screen, shown=None):
    """Findings from the check of what the run does not say, or None.

    Not tied to a block: it reads the run's own words on every reply, framed
    or not (``references/gates.md``, "What this tool does not decide"). A script that cannot run is fail-open, like
    every check here."""
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_wording_vs_obligations.py"),
         "--screen", str(screen), "--unsaid-only"],
        capture_output=True, text=True)
    if result.returncode != 1:
        return None
    return result.stdout.strip() or None


def blocks_outside_fences(reply):
    """The block ids this turn pasted, not counting quoted examples.

    A turn may quote a block inside a code fence -- explaining the convention,
    pasting one into a design discussion -- and a quoted block is not a screen.
    ``screen_block.frames`` already skips quoted lines for the same reason, so
    the side that asks "was there a frame around it?" has to skip them too, or
    an explanation of the convention gets held for not following it. A fence
    around a frame that carries its label is not a quotation
    (``screen_block.screens_in_fences``), on both sides.
    """
    lines = reply.splitlines()
    skip = screen_block.quoted(lines)
    outside = "\n".join(line for index, line in enumerate(lines)
                        if index not in skip)
    return {block_id for block_id, _ in screen_block.parse(outside)[0]}


def declaration_runs(root):
    """The runs whose declaration this turn may have written.

    The run in progress when the workspace has one. A workspace whose runs
    carry no manifest yet (one put together by hand) has no run in progress to
    name, so every run holding a declaration is followed, each on its own."""
    run = run_directory(root)
    if run is not None:
        return [run]
    found = []
    for path in candidates(root, SCOPE_FILE):
        if ".history" in path.parts or ".side" in path.parts:
            continue
        owner = path.parent.parent if path.parent.name == ".staging" else path.parent
        if owner not in found:
            found.append(owner)
    return found


def tells_a_write(text):
    """Whether the text carries a line or a block that tells a write."""
    if SCOPE_BLOCK and SCOPE_BLOCK in text:
        return True
    try:
        import render_scope
        names = render_scope.read_names(NAMES)
        prefix = f"{render_scope.name_for(names, 'title.confirmed')}: "
    except Exception:
        return False                          # fail-open
    return prefix in text


def check_scope(root, screen, shown, second_fire=False):
    """Findings from the declaration check, or None.

    ``screen`` is every reply of this turn not judged before, the closing one
    included: the line goes at the head of the next screen, which need not be
    the reply the turn ends on. On a ``second_fire`` -- the hook already held
    this turn -- nothing is held, but a passing write is still recorded and the
    declaration is taken as told from here: the hold was the notice, and
    keeping the change pending would hold the next turn for a write it did not
    make."""
    tmp = root / ".work" / "tmp"
    found = []
    try:
        text = screen.read_text(encoding="utf-8")
    except OSError:
        return None                           # fail-open
    said = tells_a_write(text)
    for run in declaration_runs(root):
        finding = check_run_scope(run, tmp, screen, shown, said, second_fire)
        if finding:
            found.append(finding)
    return "\n".join(found) or None


def check_run_scope(run, tmp, screen, shown, said, second_fire):
    told_path = run.joinpath(*SCOPE_TOLD)
    try:
        told = json.loads(told_path.read_text(encoding="utf-8"))
        if not isinstance(told, dict):
            told = {}
    except (OSError, ValueError):
        told = {}
    now = {}
    for rel in (SCOPE_FILE, SCOPE_STAGED):
        try:
            now[rel] = (run / rel).read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        except OSError:
            return None                       # fail-open
    if not now and not told:
        return None
    # The approval moves the staged copy to the root: the same bytes, not a
    # write. Read before the staged entry is dropped below.
    if (SCOPE_STAGED not in now and SCOPE_FILE in now
            and told.get(SCOPE_STAGED) == now[SCOPE_FILE]):
        told[SCOPE_FILE] = now[SCOPE_FILE]
    for rel, text in now.items():
        told.setdefault(rel, text)           # first seen: the stage's draft
    for rel in [rel for rel in told if rel not in now]:
        del told[rel]

    live = SCOPE_STAGED if SCOPE_STAGED in now else SCOPE_FILE
    findings = []
    for rel, text in now.items():
        changed = told[rel] != text
        if not (changed or (rel == live and said)):
            continue
        before = tmp / "scope-told-before.yaml"
        if not write(before, told[rel]):
            return None                       # fail-open
        # Only the declaration being edited can be told by a line; a change to
        # the other one is checked against no screen, so it is untold.
        shown_screen = screen
        if rel != live:
            shown_screen = tmp / "scope-no-screen.txt"
            if not write(shown_screen, ""):
                return None
        record = None
        if rel == live:
            seq, _ = ledger_reach(run)
            record = next_record(run / SCOPE_WRITES, f"seq{seq:02d}-")
        command = [sys.executable, str(SCRIPTS / "check_screen_vs_scope.py"),
                   "--screen", str(shown_screen), "--scope", str(run / rel),
                   "--names", str(NAMES), "--before", str(before)]
        if shown:
            command += ["--shown", str(shown)]
        if record is not None:
            command += ["--record", str(record)]
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=60)
        except Exception:
            return None                       # fail-open
        if record is not None and record.is_file():
            index_in_run(run, record.relative_to(run).as_posix())
        if result.returncode in (0, 3) or second_fire:
            told[rel] = text
        elif result.returncode == 1:
            findings.append(result.stdout.strip() or result.stderr.strip())
    write(told_path, json.dumps(told, ensure_ascii=False) + "\n")
    return "\n".join(findings) or None


def next_record(directory, prefix):
    """A record name in ``directory`` that is not taken yet."""
    taken = len(list(directory.glob(f"{prefix}*.json"))) if directory.is_dir() else 0
    return directory / f"{prefix}{taken + 1:02d}.json"


def check_wording(root, screen, shown=None):
    """Findings from the confirmed-wording check, or None.

    Three gates record what a person said, each from its own file, and the block
    does not name which one it came from (one block id serves all
    three, because all three are checked the same way). So every file in the
    workspace is tried and a block that rebuilds from one of them passes. A block
    that rebuilds from none is reported only once they have all been tried, as in
    the declaration check above.
    """
    unmatched = None
    for name in WORDING_FILES:
        for candidate in candidates(root, name):
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "check_screen_vs_wording.py"),
                 "--screen", str(screen), "--wording", str(candidate),
                 "--names", str(NAMES)],
                capture_output=True, text=True)
            if result.returncode in (0, 3):
                return None
            if result.returncode == 2:
                continue                    # this file is not readable; try next
            findings = result.stdout.strip() or result.stderr.strip()
            if "matches no sentence rebuilt from" in findings:
                unmatched = findings
                continue
            return findings
    return unmatched


def check_wording_draft(root, screen, shown=None):
    """Findings from the check of the run's draft on screen, or None.

    The block does not name which gate's draft it is, so each draft under a
    run's ``.side/`` is tried, as for the confirmed wording above. A draft no
    block can be built from (not placed in the run, or changed since) is not
    one the block can have come from; when every draft is such a one, or there
    is no draft at all, the block shows sentences no placed draft holds, and
    that is the finding.
    """
    unmatched, refused = None, []
    for name in WORDING_FILES:
        for candidate in candidates(root, name):
            if candidate.parent.name != ".side":
                continue
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "check_screen_vs_wording.py"),
                 "--screen", str(screen), "--draft", str(candidate),
                 "--names", str(NAMES)],
                capture_output=True, text=True)
            output = result.stdout.strip() or result.stderr.strip()
            if result.returncode in (0, 3):
                return None
            if result.returncode == 2:
                refused.append(output)
                continue
            unmatched = output
    if unmatched:
        return unmatched
    if refused:
        return ("- the block of the run's draft rebuilds from no draft placed "
                "in the run:\n" + "\n".join(f"  {line}" for line in refused))
    return ("- the block of the run's draft is on screen, but the run has no "
            "draft under .side/ to rebuild it from")


def check_reach(root, screen, shown=None):
    """Findings from the reach check, or None.

    This one needs two artifacts, not one: the assessment result says which
    licenses the units concluded, and the run's `reference/license-ranking.json`
    says how far each of them reaches. They are paired by trying the
    combinations -- both lists are the runs in one workspace, so the pair that
    rebuilds the block is the run that produced it, and a pair that does not is
    "not this run's" rather than "wrong". The finding is reported only once
    every pair has been tried, as in the compatibility check above.
    """
    mismatch = None
    for assessment in candidates(root, "assessment-result.json"):
        for ranking in candidates(root, "license-ranking.json"):
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "check_screen_vs_reach.py"),
                 "--screen", str(screen), "--assessment", str(assessment),
                 "--ranking", str(ranking),
                 "--names", str(ASSESSMENT_NAMES)],
                capture_output=True, text=True)
            if result.returncode in (0, 3):
                return None
            if result.returncode == 2:
                continue                    # this file is not readable; try next
            mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_obligation_entry(root, screen, shown=None):
    """Findings from the obligation-entry check, or None.

    Paired the same way as the reach check (the assessment result says which
    conditions held, the ranking which use cases the declared form selects),
    plus the workspace root, which is where the assessment's pinned obligation
    database is read from.
    """
    mismatch = None
    for assessment in candidates(root, "assessment-result.json"):
        for ranking in candidates(root, "license-ranking.json"):
            result = subprocess.run(
                [sys.executable,
                 str(SCRIPTS / "check_screen_vs_obligation_entry.py"),
                 "--screen", str(screen), "--assessment", str(assessment),
                 "--ranking", str(ranking), "--root", str(root),
                 "--names", str(ASSESSMENT_NAMES)],
                capture_output=True, text=True)
            if result.returncode in (0, 3):
                return None
            if result.returncode == 2:
                continue                    # this file is not readable; try next
            mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_conclusion_ranking(root, screen, shown=None):
    """Findings from the conclusion ranking check, or None.

    One artifact, not two: the ordering the run recorded carries everything the
    block prints, and which ranks went on this screen is read back out
    of the block itself rather than passed in -- nothing outside the screen knows
    what the orchestrator put on one screen.
    """
    mismatch = None
    for ordering in candidates(root, "gate-ordering/conclusion.json"):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_screen_vs_conclusion_ranking.py"),
             "--screen", str(screen), "--ordering", str(ordering),
             "--names", str(CONCLUSION_NAMES)],
            capture_output=True, text=True)
        if result.returncode in (0, 3):
            return None
        if result.returncode == 2:
            continue                        # this file is not readable; try next
        mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_file_evidence(root, screen, shown=None):
    """Findings from the per-file evidence check, or None.

    Two artifacts, because the five values live in two: the counts and
    the copyrights are interpretation's, and the scan status and the share of
    license text stay in the scan result.

    **The two are paired inside one run, not across every pair of them.** Both
    sit in the same `stages/` directory, so the directory says which two belong
    together. Pairing every interpretation with every scan -- the shape the
    limits check uses for its two, which come from different places -- would
    build a block across two runs, and the renderer would refuse it on the
    content hashes. That refusal is a mismatch, so the finding a person reads
    could be a clash between runs rather than the difference on their screen.
    """
    mismatch = None
    for interpretation in candidates(root, "interpretation-result.json"):
        scan = interpretation.with_name("scan-result.json")
        if not scan.is_file():
            continue                        # this run has no scan beside it
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_screen_vs_file_evidence.py"),
             "--screen", str(screen), "--interpretation", str(interpretation),
             "--scan", str(scan), "--names", str(CONCLUSION_NAMES)],
            capture_output=True, text=True)
        if result.returncode in (0, 3):
            return None
        if result.returncode == 2:
            continue                        # this file is not readable; try next
        mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_excerpt(root, screen, shown=None):
    """Findings from the upstream excerpt check, or None.

    Not one run at a time like the other material checks: each marker names its
    run, and the check holds it to being one of this workspace's.
    """
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_excerpt.py"),
         "--screen", str(screen), "--workspace", str(root),
         "--names", str(NAMES)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_search(root, screen, shown=None):
    """Findings from the search check, or None.

    With the searches the turn ran (written by ``main`` beside the screen), so a
    search whose block is not on screen is held as well as a block that differs.
    """
    tmp = root / ".work" / "tmp"
    extra = (["--ran", str(tmp / SEARCHES_RAN), "--turn", str(tmp / TURN_TEXT)]
             if (tmp / SEARCHES_RAN).is_file() and (tmp / TURN_TEXT).is_file()
             else [])
    return _run_material_check("check_screen_vs_search.py", root, screen, extra)


SEARCHES_RAN = "searches-ran-this-turn.json"
TURN_TEXT = "turn-so-far.txt"


def _run_material_check(tool, root, screen, extra=()):
    """Run a check that reads one run's record and materials, or None.

    One run at a time, found by its interpretation result: the block reads that
    record's places from that run's materials, so the record says which run's
    files belong to it. A record outside a run's ``stages/`` has no materials
    beside it and is skipped.
    """
    mismatch = None
    for interpretation in candidates(root, "interpretation-result.json"):
        if interpretation.parent.name != "stages":
            continue                        # not inside a run
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / tool),
             "--screen", str(screen), "--run", str(interpretation.parent.parent),
             "--names", str(NAMES), *extra],
            capture_output=True, text=True)
        if result.returncode in (0, 3):
            return None
        if result.returncode == 2:
            continue                        # this file is not readable; try next
        mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_limits(root, screen, shown=None):
    """Findings from the limits and clauses check, or None.

    The two blocks are built from different pairs: the limits block from the
    assessment result and the comparison report, the clauses block from the
    assessment result and the ranking. Every combination is tried, the same walk
    the reach check makes; a combination the screen's block does not need is
    passed anyway and ignored by the checker.
    """
    rankings = candidates(root, "license-ranking.json") or [None]
    reports = comparison_reports(root) or [None]
    mismatch = None
    for assessment in candidates(root, "assessment-result.json"):
        for ranking in rankings:
            for report in reports:
                command = [sys.executable,
                           str(SCRIPTS / "check_screen_vs_limits.py"),
                           "--screen", str(screen),
                           "--assessment", str(assessment),
                           "--names", str(ASSESSMENT_NAMES),
                           "--scope-names", str(NAMES)]
                if ranking is not None:
                    command += ["--ranking", str(ranking)]
                if report is not None:
                    command += ["--report", str(report)]
                result = subprocess.run(command, capture_output=True, text=True)
                if result.returncode in (0, 3):
                    return None
                if result.returncode == 2:
                    continue                # not readable, or not enough; next
                mismatch = result.stdout.strip() or result.stderr.strip()
    return mismatch


def check_closed(root, screen, shown=None):
    """Findings from the closing check, or None.

    One run at a time, and the run is the one this workspace resolves to: the
    block names the coordinate and the run id, so a block built in another run
    cannot rebuild here and the mismatch a person would read would be a clash
    between runs rather than the difference on their screen. Before the
    coordinate resolves there is no run to compare against, and a closing block
    cannot honestly appear then either.
    """
    run = run_directory(root)
    if run is None:
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_closed.py"),
         "--screen", str(screen), "--run", str(run),
         "--names", str(VERIFICATION_NAMES)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_stopped(root, screen, shown=None):
    """Findings from the stop check, or None.

    Resolved the same way as the closing check: one run at a time, the one this
    workspace resolves to. A stop block before any run resolves cannot be one
    the run recorded, but there is then nothing to rebuild it from either.
    """
    run = run_directory(root)
    if run is None:
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_stopped.py"),
         "--screen", str(screen), "--run", str(run),
         "--names", str(ORCHESTRATOR_NAMES)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_built_from(root, screen, shown=None):
    """Findings from the built-from check, or None.

    Resolved the same way as the stop check: the run this workspace resolves
    to, whose plan the block was rendered from.
    """
    run = run_directory(root)
    if run is None:
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_report_plan.py"),
         "--screen", str(screen), "--run", str(run),
         "--names", str(REPORT_NAMES)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_deliverable_checks(root, screen, shown=None):
    """Findings from the deliverable-checks check, or None.

    The block reads nothing from the run, so no run is resolved: the check
    renders it again and compares.
    """
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_deliverable_checks.py"),
         "--screen", str(screen)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_group_facts(root, screen, shown=None):
    """Findings from the group-facts check, or None.

    Resolved the same way as the built-from check: the run this workspace
    resolves to, whose plan the block was rendered from.
    """
    run = run_directory(root)
    if run is None:
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_report_group_facts.py"),
         "--screen", str(screen), "--run", str(run)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


def check_signing(root, screen, shown=None):
    """Findings from the signing check, or None.

    Resolved the same way as the closing check: one run at a time, the one this
    workspace resolves to. Both signing blocks go through the one check, which
    rebuilds whichever of them the screen carries.
    """
    run = run_directory(root)
    if run is None:
        return None
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "check_screen_vs_signing.py"),
         "--screen", str(screen), "--run", str(run),
         "--names", str(ORCHESTRATOR_NAMES)],
        capture_output=True, text=True)
    if result.returncode in (0, 2, 3):
        return None
    return result.stdout.strip() or result.stderr.strip()


# For each kind of block: which check to call, and what to say when it does not
# pass. A table rather than separate `if`s, so a new kind is one more row
# rather than one more place to write. Every row takes the same arguments. Stage 1
# scope's write check is not a row: it is keyed on the declaration file rather
# than on a block, so it runs on every turn, below. The
# confirmed-wording check does not use `shown`, because the person reads the
# file themselves.
BLOCK_CHECKS = (
    (OBLIGATIONS_BLOCK, check_obligations, OBLIGATIONS_LEAD),
    (COMPATIBILITY_BLOCK, check_compatibility, COMPATIBILITY_LEAD),
    (REACH_BLOCK, check_reach, REACH_LEAD),
    (ENTRY_BLOCK, check_obligation_entry, ENTRY_LEAD),
    (COVERAGE_BLOCK, check_coverage, COVERAGE_LEAD),
    (WORDING_BLOCK, check_wording, WORDING_LEAD),
    (WORDING_DRAFT_BLOCK, check_wording_draft, WORDING_DRAFT_LEAD),
    (LIMITS_BLOCK, check_limits, LIMITS_LEAD),
    (CLAUSES_BLOCK, check_limits, CLAUSES_LEAD),
    (UNVERIFIED_BLOCK, check_unverified, UNVERIFIED_LEAD),
    (RANKING_BLOCK, check_conclusion_ranking, RANKING_LEAD),
    (SETTLED_BLOCK, check_conclusion_ranking, SETTLED_LEAD),
    (FILE_EVIDENCE_BLOCK, check_file_evidence, FILE_EVIDENCE_LEAD),
    (EXCERPT_BLOCK, check_excerpt, EXCERPT_LEAD),
    (SEARCH_BLOCK, check_search, SEARCH_LEAD),
    (CLOSED_BLOCK, check_closed, CLOSED_LEAD),
    (STOPPED_BLOCK, check_stopped, STOPPED_LEAD),
    (SUBSTANCE_BLOCK, check_signing, SIGNING_LEAD),
    (NOT_YET_BLOCK, check_signing, SIGNING_LEAD),
    (SIGNED_OPEN_BLOCK, check_signing, SIGNING_LEAD),
    (SINCE_BLOCK, check_signing, SIGNING_LEAD),
    (BUILT_FROM_BLOCK, check_built_from, BUILT_FROM_LEAD),
    (DELIVERABLE_CHECKS_BLOCK, check_deliverable_checks,
     DELIVERABLE_CHECKS_LEAD),
    (GROUP_FACTS_BLOCK, check_group_facts, GROUP_FACTS_LEAD),
)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return                              # fail-open
    if screen_block is None:
        return                              # fail-open

    turns = assistant_turns(data.get("transcript_path"))
    reply = final_message(data, turns)
    blocks, _ = screen_block.parse(reply)
    kinds = {block_id for block_id, _ in blocks}
    # A marker is the excerpt block as the person sees it (the display hook
    # expands it), so it counts as that block here: checked, and held without a
    # frame like any block.
    marked = {EXCERPT_BLOCK} if excerpt_markers(reply) else set()
    wanted = (kinds | marked) & {block_id for block_id, _, _ in BLOCK_CHECKS}
    framed = bool(screen_block.frames(reply))
    # A block with no frame around it is a screen that lost its frame, so it is
    # not "not a screen" -- it is the lapse. It is the
    # one shape of missing frame this hook can be sure about: a block is only
    # ever pasted inside a screen, so there is no reading of an
    # unframed block that makes it correct.
    unframed = (blocks_outside_fences(reply) | marked) if not framed else set()

    root = workspace(data)
    if root is None:
        # Not inside a run's data yet, so nothing is recorded. The run's first
        # screen comes here, though: it is put up right after section 0, before
        # preflight makes the run's data. A frame put inside a code fence is the
        # one thing still held then, because its label is drawn as code (the
        # person sees the ** marks). Only a frame that carries its label is
        # read as one inside a fence (screen_block.screens_in_fences).
        # A title written straight after the label's `]` (S12) is held then
        # too: the first screen's title is one the run writes itself, and S12
        # is a check on that form.
        # **Only in a session that opened a run** (``run_opened``). The hook
        # fires on every conversation of anyone who installed the plugin, and
        # a conversation that pastes one of this tool's sample frames to ask
        # about it is not a run: holding it puts "this screen did not pass its
        # check" into a conversation that has no screen.
        if not data.get("stop_hook_active") and run_opened(
                data.get("transcript_path")):
            screens = [frame for frame in screen_block.frames(reply)
                       if frame.kind == "screen"]
            reasons = []
            if any(frame.in_fence for frame in screens):
                reasons.append(FENCED_BEFORE_RUN)
            if any(frame.label_line and screen_block.TITLE_PRESSED.match(
                    dict(frame.body)[frame.label_line]) for frame in screens):
                reasons.append(PRESSED_BEFORE_RUN)
            if reasons:
                print(json.dumps({"decision": "block",
                                  "reason": PREFIX + "\n\n".join(reasons),
                                  "systemMessage": SENT_BACK_BEFORE_RUN},
                                 ensure_ascii=False))
        return

    # **Recording comes before "is this turn a screen?".** The question that
    # guard asks is about the closing reply, and the screens this trigger exists
    # for are the ones put up earlier in the same turn. Asking it first would
    # drop every one of them whenever the turn ends on something else, and most
    # turns that put a screen up end on something else.
    written, missed = record_pending(root, turns, reply)
    judged = [text for text, _ in written]
    if reply and reply not in judged:
        judged.append(reply)
    tmp = root / ".work" / "tmp"
    # What the person has already been shown, which is every assistant reply
    # but this one. Leaving this one out is what keeps the check honest: the
    # block sits in it, so counting it would make "was this shown first?" always
    # true. Which reply is this one is `earlier_replies`'s to say, because the
    # transcript may not hold it yet.
    shown = None
    earlier = earlier_replies(turns, reply)
    if earlier and write(tmp / "shown-so-far.txt", "\n".join(earlier)):
        shown = tmp / "shown-so-far.txt"
    turn_screens = tmp / "scope-screen-under-check.txt"
    turn_screens = turn_screens if write(turn_screens, "\n".join(judged)) else None
    if data.get("stop_hook_active"):
        # Recorded; never blocks twice. The declaration is still read, so a
        # write told on the screen put up again is kept, and the next turn
        # starts from the file as it is now.
        if turn_screens is not None:
            check_scope(root, turn_screens, shown, second_fire=True)
        return
    scope = check_scope(root, turn_screens, shown) if turn_screens else None
    record = next((path for text, path in written if text == reply), None)
    go_on = check_go_on(root, data, reply)
    notes = check_notes_claim(root, data, reply)
    calls_claim = check_calls_claim(root, data, reply)
    failed = check_failed_calls(root, data, reply)
    composed = check_composed(root, judged)
    narration = check_narration(root, data, reply)
    boundary = check_boundary(root, reply)

    # A search the turn ran is checked even when no search block is on screen:
    # that absence is the lapse (a search over every file retold in prose can
    # drop a file from the retelling).
    ran, turn_text = searches_this_turn(data.get("transcript_path"), reply)
    if ran and SEARCH_BLOCK:
        wanted |= {SEARCH_BLOCK}

    screen = tmp / "screen-under-check.txt"
    if not wanted and not framed and not unframed and not missed:
        # Not a screen, so no block to rebuild -- but still the run's own
        # words, and what this tool does not decide is not said in prose
        # either (references/gates.md). That check runs here, with the one for
        # "next" taken as a choice (going on in prose is that lapse too) and
        # the one for a note said to be written and not written.
        if not write(screen, reply):
            return                          # fail-open
        found = check_unsaid(root, screen)
        problems = [UNSAID_LEAD + found] if found else []
        if scope:
            problems.append(SCOPE_LEAD + scope)
        if composed:
            problems.append(COMPOSED_LEAD + composed)
        if go_on:
            problems.append(GO_ON_LEAD + go_on)
        if notes:
            problems.append(NOTES_LEAD + notes)
        if calls_claim:
            problems.append(calls_lead(calls_claim) + calls_claim)
        if failed:
            problems.append(FAILED_LEAD + failed)
        if narration:
            problems.append(NARRATION_LEAD + narration)
        if boundary:
            problems.append(BOUNDARY_LEAD + boundary)
        if problems:
            hold(data, root, reply, problems, True)
        return

    if not write(screen, reply):
        return                              # fail-open
    # Written every turn, empty or not, so the search check never reads the
    # calls of an earlier turn.
    if not (write(tmp / SEARCHES_RAN, json.dumps(ran) + "\n")
            and write(tmp / TURN_TEXT, turn_text)):
        return                              # fail-open

    problems = []
    if unframed:
        # The labels come from screen_block, not from a list written here: this
        # message tells the model which labels are accepted, and the pattern
        # that accepts them can change.
        problems.append(FRAME_LEAD.format(
            labels=", ".join(screen_block.SCREEN_LABELS)))
    ran = set()
    for block_id, check, lead in BLOCK_CHECKS:
        # The three signing blocks share one check, which rebuilds them; a screen
        # carrying both would otherwise hear the same findings twice.
        if block_id not in wanted or check in ran:
            continue
        ran.add(check)
        found = check(root, screen, shown)
        if found:
            problems.append(lead + found)
    if scope:
        problems.append(SCOPE_LEAD + scope)
    found = check_unsaid(root, screen)
    if found:
        problems.append(UNSAID_LEAD + found)
    if composed:
        problems.append(COMPOSED_LEAD + composed)
    if go_on:
        problems.append(GO_ON_LEAD + go_on)
    if notes:
        problems.append(NOTES_LEAD + notes)
    if calls_claim:
        problems.append(calls_lead(calls_claim) + calls_claim)
    if failed:
        problems.append(FAILED_LEAD + failed)
    if narration:
        problems.append(NARRATION_LEAD + narration)
    if boundary:
        problems.append(BOUNDARY_LEAD + boundary)
    if record is not None:
        found = check_screen(record)
        if found:
            problems.append(SCREEN_LEAD + found)
    # Said here rather than left to the closing check, because a screen is a
    # past event: by the time the run is closing, a screen that did not reach
    # `screens/` cannot be put there -- writing it then would make it a record
    # of when it was written, not of what was shown (which is why the
    # signature is not held for it). Left to the closing checks, the
    # missing screens of an early stage are caught only stages later, by which
    # time nothing can be recovered.
    # Whether the closing reply itself is being sent back, as against only
    # the earlier screens that could not be recorded: only then is the person
    # told this screen did not pass (sent_back.py).
    sent_back_for_content = bool(problems)
    if missed:
        problems.append(RECORD_LEAD.format(missed=missed,
                                           seen=missed + len(written)))

    if problems:
        hold(data, root, reply, problems, sent_back_for_content)


def hold(data, root, reply, problems, sent_back_for_content):
    """Print the block decision. ``sent_back_for_content`` says the closing
    reply itself is held (not only earlier screens that could not be
    recorded), which is when the person is told not to answer it."""
    out = {"decision": "block", "reason": PREFIX + "\n\n".join(problems)}
    if sent_back_for_content and sent_back is not None:
        out["systemMessage"] = sent_back.SENT_BACK
        sent_back.note(root, data.get("prompt_id"), reply)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
