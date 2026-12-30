<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Human gates

This file carries the gate weights, how a human gate is presented,
the display layers made checkable (where the one-decision-per-screen rule and the
layer-② frame obligation come from), and when a manual-approval stage's ledger
entry is written.

## Manual-approval vs auto-advance

Two gate kinds -- the internal identifiers, carried in the ledger's `gate.kind` and each SKILL's `gate:` field; the user-facing display is "manual-approval gate" / "auto-advance gate", said in the person's language.

- **Manual-approval gates always stop** for a person: **scope, conclusion,
  assessment, report, verification**. These are where intent, license values,
  obligations, what the recipient is handed, and the final sign-off are decided.
  report is among them so that the deliverables are not seen for the
  first time at the signature, which would make that gate carry a first reading
  as well as a sign-off.
- **Auto-advance gates advance when clean**: source, scan, trace, interpretation,
  aggregation. If an auto-advance stage raises an exception, it is
  **carried forward by reference** to the next manual-approval gate rather than
  resolved in place. A **hard failure** at any stage fails closed.

**The two kinds record the ledger entry at different moments**. An
auto-advance gate's decision follows from the stage's own result, so
`finalize_and_record.py` fills it in, nobody writes it, and the whole of step 5
is one call. (`approved` is a person's answer; an auto-advance entry never says
it, and the tool refuses one that does.) A
manual-approval gate's decision does not exist until the gate has been held, and
the gate has to show the finalized file (Showing the evidence, below). So the
order at those five stages is finalize, gate, then append. The append is the
same tool's second half (`finalize_and_record.py --already-finalized`), never an
entry assembled by hand. One consequence is worth naming: the stage's `ended_at`
is taken after the gate, so the interval `started_at`..`ended_at` contains the
time the person spent reading, which is what that interval is meant to measure.

**Carrying forward is the whole of an auto-advance gate's remit.** Record the
marker, carry the reference, move on. Diagnosing the root cause of an exception,
and proposing or making a fix to the pipeline itself, are outside the run: write
them to the run's notes file (`Not while the run is going`, below) and leave them
for a later decision. Do not follow the cause mid-run, name a fix site, or edit
files in the originals repository.

**A check that will block stage 10 verification stops the run where the fault was made; do
not ask about it ahead.** The checks that can block stage 10 verification also
run at the end of the stage that made what they look at, and a block there is
recorded as a stop (Say where the run stopped, below). The stop's screens say
what was found and offer only the ways the run can carry out: re-run from the
stage the record names once the cause is fixed, or close the run without
signing. So do not run a check ahead of that stage to put a choice of your own
to the person: a way such as "fix it first" names no stage to re-run from, and
nothing in the run can take it.

## The approver (`gate.by`)

The person approving the manual-approval gates is elicited **once, at the startup
interview** (orchestrator SKILL.md §2), in the `Name <email>` form -- the same
form as the attestation signer. The orchestrator uses that one
approver for every manual-approval gate's `gate.by` and for the final attestation
signer. It is **never** derived from an environment variable (e.g. a shell user
identity), a past run, or any recalled fact: the skill decides nothing from memory
at runtime, so the approver must come from the person running it. Who may sign is
governed by `local-policy`.

**Kept in the manifest, never used silently.** Store that one answer in the
manifest's own header -- `run.approver`, written by
`manifest.py init --approver "Name <email>"` -- so no session has to make the
person restate it. Then, **on entering each manual-approval gate, show the name
that is about to be recorded and take one line of confirmation**, on a [Confirm]
screen of its own right after the gate's opening screen (Putting a gate on screen,
How a gate opens). Its question and choices are the block

    render_gate_screen.py --screen approver-confirm --run <run>

prints (The question and the choices are printed, below) -- the name is read
from the manifest, not given to the tool -- which reads

    The approval at this gate will be recorded as Taro Yamada <taro.yamada@example.invalid>.

      1. That is right.
      2. Someone else is approving. Say who, as Name <email>.

That block is the whole screen besides its title: it says what is recorded
and what each answer does, so write nothing above it, of where the name is
kept or of why the gate asks. There is one exception. When the person did
not give the name at the interview, say so above the block, as the
orchestrator's SKILL.md asks (`I filled in this value; it was not given in
the interview`, in the person's language).

On 2, the name the person gives goes into this gate's `gate.by` -- the
`--by` of the tool that records the gate where it has one (stage 7 conclusion's `build_conclusion_gate.py`, stage 9 report's
`transform_report.py decide`), and the ledger entry's `gate.by` otherwise.
`run.approver` is not changed, so the next gate shows it and asks again.

Five gates, five confirmations; the auto-advance stages never ask. The point of
naming an approver is that whoever is present says who is approving,
and a name taken silently from the manifest defeats it: a different person
resuming a later session would approve under the previous person's name. The
manifest removes the retyping, not the confirming.

**Show the value; do not narrate where it came from.** The line above says what
is about to be recorded and asks whether that is right. It deliberately does not
say how the value got there. "The value you gave us when the run started" is a
claim about a past event that the person cannot check from the screen, and it is
the kind of claim that carries a false record all the way to an approval: the
approver may never have been asked while the log says they were, and the gate
repeats it. What a person *can* check is the value itself, so
put that on screen and let them say yes or no to it. The same holds for every
value a gate inherits from an earlier step -- name the value and where it is
recorded, not the history of how it was obtained.

## Session hygiene (keeping the context short)

Length is the enemy at **every** stage -- auto-advance or manual-approval alike.
A long session makes the work cut corners (skipped checks, evidence asserted
rather than shown) and drift; a conclusion gate entered at the tail of a long run
produces a visibly off review. The stage *kind* is not the
criterion -- the session's accumulated length is -- so guard structurally, not by
feel.

**A boundary does three things, and all three are worth keeping.**

1. **It cuts the length**, which is the point above.
2. **It narrows what crosses**: the run's deterministic state does, and what the
   previous session learned about the canon does not (below).
3. **It exercises the rebuild**: every boundary is one live proof that the run
   reconstructs from the manifest alone, which is what makes an interrupted run
   recoverable (below, when a session is cut off).

**The default is one stage per session**, because it meets all three at once and
needs no judgement at the boundary: stop when a stage is finalized and its gate
resolved, then start the next stage fresh. Every manual-approval gate (scope,
conclusion, assessment, report, verification) is then entered on fresh context,
which is where it matters most. **It is a default, not a rule -- do not require
the person to work this way.** Moving between sessions is a cost they pay, and
nothing in the design depends on where the cuts fall, only on the three above
being met.

**The person's answer holds at every boundary, the run-up's end included.**
The run asks once where to cut (`startup-boundaries`) and records the answer
(`session_boundaries`); at each boundary it then does what was answered and
nothing else (orchestrator SKILL.md section 4, step 7). A boundary the answer
does not cut is not a stop: the run starts the next stage in the same reply,
without a screen that only says the next stage is coming and without waiting
for the person to say "go on". A run that stops there anyway makes the answer
"not at all" untrue, and leaves the person to push the run on by hand at every
stage.

**The context grows with the conversation, not with the stages.** Each stage runs
in its own subagent, so the orchestrator holds references rather than data and
its context does not grow with the number of stages (`delegation.md`, why
delegate). The person is engaged only at the manual-approval gates; the
auto-advance stages put nothing in front of anyone. So the cut that buys the most is the one right after a manual-approval
gate, and a cut between two auto-advance stages buys almost nothing.

**If the runtime offers another way to cut, judge it by the three above.** Some
runtimes can start a fresh context without leaving the terminal; some carry the
conversation forward as a summary rather than dropping it. The first keeps all
three -- what crosses is still only the text handed over. The second keeps the
first alone: a summary is composed by the model, so what crosses is no longer
something this run decides, and no boundary is crossed for the rebuild to be
proven at. **Which one is in use is not something this tool can detect**, so the
run records what the person says it is (`manifest.py set-operator
--session-boundaries`, orchestrator SKILL.md section 2).

Do not batch stages on a guess that the next one is cheap. At a boundary you
cannot know how heavy the next stage will be -- it depends on the target's data
and on what only surfaces while running: detection and exception counts, whether
a re-run is needed, and a gate's weight (how many unresolved or conflicting items
appear). And a stage cannot be cut cleanly midway -- each is one delegated +
finalize unit -- so a "continue" can strand the work inside a long stage. That
bounds *where* a cut can land; it does not say how many there must be. Cut at a
stage boundary, and choose which boundaries by the paragraph above.

**One state reads as half-finished and is not: a manual-approval stage cut between
its finalize and its record** (orchestrator SKILL.md step 5). The file
index holds the stage's output and the ledger holds no entry for it. That is the
stage waiting for its gate, not a stage that failed: resume by holding the gate
and recording, never by re-running. Re-running is for an output that has to
change, and there the version being discarded belongs to no entry, so
`finalize.py` needs `--seq 0` to name its archive.

This is safe and cheap because the run's state lives entirely in the manifest --
the append-only ledger, the file index, the `based_on` chains -- and **not** in
the session transcript ("Session transcripts are not relied on", `explained-run.md`;
`run-and-manifest.md`). A fresh session rebuilds everything by reading
`scripts/manifest.py status` and the ledger; nothing is lost.

**What crosses the boundary is the run's deterministic state, and only that** -- the
ledger, paths, content hashes, the approver. What does *not* cross is what the
previous session learned about the canon: that a stage's wording is ambiguous,
that a script's argument is spelled differently than documented, where the last
gate found the answer. Handing those forward makes the next stage depend on what
one session happened to learn, which the manifest does not record: a stage told
the answer in its prompt cannot show whether the canon carries it, and a run
resumed from the manifest alone does not get that prompt. This is the same discipline the orchestrator puts on a stage ("Other
runs ... are records, not templates", delegation.md), applied to itself. Notes of
that kind belong in the run's own notes file (`.side/notes.md`), which is written
to as the run goes and read after it ends. The only cost is the
person's effort to launch the next session, so make that effort near-zero (next).

**Make the handoff one copy-paste.** Migrating is a human action at every
boundary, so the boundary prompt must hand the person a ready-to-paste resume
line, never leave them to compose one. Present it as a layer-2 (`#`) item stating:
the stage just finished, the next stage, the run coordinate and
run directory (full absolute path), and the text to paste into a new
conversation, e.g.

    ▼ From here (paste only what is inside the frame below)

    Read the orchestrator skill at
    <plugin>/skills/utadoli/SKILL.md
    and resume run <coordinate> (run dir: <full absolute path>)

    ▲ To here (do not paste the explanation outside the frame)

**Mark the paste range, and keep the orchestrator's own prose outside it.** A
fenced block on its own is not enough: the sentences around it get pasted too,
and they land in the next session's input: review and working context then flow
into what the next session is meant to derive for itself from the manifest. The
boundary prompt above shows the markers.

**Name the orchestrator by absolute path in that text, exactly as a stage is
named** (`delegation.md`, launching a stage subagent). A skill name only resolves
where the plugin is installed; until it is, `utadoli` resolves to
nothing in the fresh session and the handoff dead-ends -- at *every* boundary, a
dozen-odd times per run. When the plugin is installed, name it by the skill
instead, with no path: `Use the utadoli skill to resume run <coordinate> (run
dir: <full absolute path>)`. An installed copy sits in a directory named for its
version, so a path names this version, and a session that reads the text after
another version is installed goes on with the wrong guide. The stop and signing
screens print the line for you, choosing the form the same way.

The next session reads `scripts/manifest.py status` and the ledger, resumes at the
next unfinished stage on its own, and continues. The prompt relies on **no** resume
memo and **no** recalled state -- the manifest alone -- the same memory-independence
rule as the approver above.

**Do not hand the next session a downstream verdict.** Leave out how a check
further down is expected to come out, and what the final gate will therefore
decide. The stage that runs it has to be able to reach that on its own, and a
stage told the answer in advance is no longer evidence that it can. For example,
a stage 9 report handoff needs no line saying that stage 10 verification's
self-describing-binary check will come out blocked, that the final gate will
therefore be blocked, or that there will be no attestation: the checker compares
hashes and returns blocked whether or not anyone said so beforehand.

Where to draw the line, when leaving something out feels risky: **supply by hand
what would break the run itself, not what would cost a session.** Editing
`plugins/` mid-run or rebuilding the workspace breaks the run -- the thing being
recorded changes while it is being recorded -- so say it. Re-running a stage
because a check's `fix` field points there costs a session, and that cost shows
a gap in the canon to write to the run's notes file; supplying the answer hides
the gap. When you do supply something, say in the handoff that it is a hand-added
correction.

Two things are not stages, and they fall on opposite sides of this rule.

Before the run-up there is one more stop that is not a stage: the **reasoning
effort gate** (orchestrator SKILL.md section 0). It is the run's first output and
nothing moves until the person answers, because a floor that only gets checked
after the tools are fetched has already let the run start below it. It is a
setup gate, not a stage gate: no ledger entry, no `gate.by`, no evidence to show
— just a request and a wait. If the person keeps a setting that is off, the
gate's screen tells them the run stops once more before it starts on the
package. That stop is `set-operator` in section 2, which asks for the reason in
a file and records it (When the setting is not the specified one, below). It is
the stop this gate announced, not a second asking of the same question.

The **run-up is its own session.** The steps before stage 1 scope — obtain the tools,
the startup interview, `manifest.py init`, record the tools (execution
order 1 to 4) — end a session, even though none of them is a stage. Three things
make that boundary as real as a stage's: obtaining the five reference data
sets is long and mostly waiting; the interview is a round trip with a person, so
its length is not knowable in advance; and stage 1 scope is the first manual-approval
gate, which is where fresh context is worth most. So the run-up is not a warm-up
to be tacked onto stage 1 scope — when the toolchain block is recorded, stop and hand
over the same resume text a stage boundary hands over.

The **dispatcher** is not its own session: it runs at the start of
interpretation's session. It is not a stage, but it does pass an **auto-advance
gate** and gets its own ledger entry — what it lacks is a session
boundary, not a gate.

**A stage too large for one session.** For a large or complex target a *single*
stage may itself grow too long for one session. A stage cannot be cut midway --
it is an atomic delegated + finalize unit whose intermediate state is not kept
for a resume -- so stop at the last clean stage boundary and say the stage is
too large for one session, rather than improvising a resume from the middle of
one.

### When a session is cut off mid-stage

A session also ends without anyone choosing it: the model's service returns
errors until the automatic retries run out, the terminal dies, the person has
to stop. **The run is not damaged.** Nothing was written to the ledger for the
stage in flight, and whatever that stage had produced sits unfinalized in
`<run>/.staging/`, which is not part of the run's record. The cost is redoing
that one stage, not a broken run.

To pick it up, open a new session and hand it the same resume text a stage
boundary hands over (above). The orchestrator reads `scripts/manifest.py
status`, finds the first unfinished stage, and starts that stage again at its
freshness check. **Stages already finalized are not redone** -- their
freshness key still matches, so they are skipped, and nobody is asked to
approve the same thing twice.

When the errors are the service's and not the run's, say so plainly and hand
the person the wait rather than a diagnosis: there is nothing in the run to
fix, and retrying inside a session that keeps failing only costs time. When a
gate meets repeated `API Error: 529 Overloaded`, recovery can take several
sessions -- some of them producing nothing at all -- and the run stays intact
the whole time. What the person needs
to hear is which stage is unfinished, that its work will be redone rather than
lost, and that the ledger up to there still stands.

### When the context is summarized mid-session

A runtime that carries the conversation forward as a summary does so on its own
schedule, usually as the context fills up. The person may not have asked for it
and may not be able to prevent it -- turning the behaviour off typically means
the session stops at the limit instead -- so treat it as something that happens
rather than something chosen.

**The run is not damaged.** Its state is the manifest and the files on disk, and
neither of those is in the conversation. What is lost is what the orchestrator
knew and had not written down.

**At a stage boundary the run already checks itself.** Step 1 of the per-stage
protocol recomputes the freshness key and asks the ledger (`manifest.py
freshness`), so a stage already finalized is skipped rather than redone and
nobody is asked to approve the same thing twice; step 2 asks the ledger for the
upstream entries (`manifest.py preconditions`) and fails closed when they are
missing. A summary that misremembers where the run stands therefore cannot carry
it forward -- the ledger answers, not the recollection.

**Mid-stage there is nothing to answer with.** What the stage had gathered so far
-- which files were read, what a check reported, which exceptions were being
carried -- exists only in the conversation, and a summary of it is the model's
own composition. So when the context was summarized while a stage was in flight,
**redo that stage from step 1**. Its unfinalized output sits in
`<run>/.staging/`, which is not part of the run's record, so discarding it costs
that one stage and nothing more -- the same position as a session cut off
mid-stage (above).

**Never read the summary as the ledger.** If it says a stage is done and the
ledger holds no entry for it, the ledger is right. The rule the resume text obeys
-- no resume memo, no recalled state, the manifest alone -- holds here too, and a
summary is recalled state wearing the shape of a record.

**Record that it happened**. Run `scripts/manifest.py
note-context-summary --run <run-dir> [--stage <s>]` -- once per occasion, with
the stage left off during the run-up and between two stages. You cannot see the
folding yourself, so what starts this is the person saying it: when they mention
that the conversation was summarized or compacted, write it down before doing
anything else with the run, and say in one line that you have. If they mention
several at once, that is several calls.

Why a run keeps the count: a run carried through one conversation and a run cut
at every stage are different runs, and how often the conversation had to be
folded is part of what the first one costs. Without the count, a run that was
folded eight times reads afterwards exactly like one that was never folded at
all, and the question "does this fit in a single conversation?" has no answer in
the record. The number is never checked against anything and never stops a
stage -- it is written for the person who reads the run later.

## Not while the run is going (the orchestrator does not change the machinery during a run)

Three things are out of bounds for you, the orchestrator, from the moment a run is opened until it ends -- and a signed run left open for a fixed version has not ended:

- **Do not edit the pipeline itself** -- `plugins/`: the SKILL.md files, the
  scripts, the schemas, these references.
- **Do not rebuild the set this run is using.** The workspace is a copy, so
  making it again mid-run swaps the pipeline out from under the run. (The
  `.utadoli-prepared` marker says to edit the originals and copy
  again; that, too, waits until the run has ended.)
- **Do not add to the run's configuration part-way through.**

The reason holds whatever the run is for: if the tools or the configuration
change while a run is going and nothing records it, the run's record cannot say
which tools it passed under. It is also the brake on one specific failure -- a person notices a defect and asks for it to be fixed,
and the orchestrator starts fixing instead of finishing the run.

**What is allowed: going on under a fixed version the person installed**. When a check stopped the run because of the tool's
output, or a signature left files not yet deliverable, the run stays open (Say
where the run stopped, below). A person who installs a
published fixed version and resumes goes on with the same run: the stage whose
skill changed and every stage after it are re-run, because each stage's freshness
key holds its skill's content hash, and the person's decisions are
applied again by their content-hash keys and shown at their gates. The record
still says which tools each stage passed under: every ledger entry carries the
plugin and version it ran under (`tool`) and its stage's skill hash
(`inputs.skill`), so a run that went on under a second version holds both and says
which stage passed under which. Installing the version is the person's act; you
do not fetch, build or install one, and you do not suggest a version you made.

**Where the noticing goes instead.** Gaps in the canon and defects found mid-run
are written down, not acted on: one file per run, at `<run-dir>/.side/notes.md`.
It sits inside the run so it is carried with it, and under a dot-directory
the file index never lists, so it is not part of the run's record.
Head each entry with the stage and the ledger `seq` it came from.

**Write the entry before you say you have**: "I've added this to the run's notes" tells the
person they need not keep it themselves, so an entry said and not written is a
defect lost with nobody told. The exit hook holds a turn that says so with no
call writing to the file since the person last spoke
(`hooks/screen_check.py` → `check_reply_vs_notes.py`).

**Append to it; do not read it back while the run is going** -- reading hands this session what
an earlier one already found, and a stage told the answer cannot show whether the
canon carries it (Session hygiene, above).

**A heading states no count of what is under it**. Write "findings
from the proposal step", not "six findings": the heading is written before its
entries are, so a count in it goes stale the moment one more entry is appended,
and the file is append-only until the run ends, so nothing goes back and fixes it
while the run is on. Keep a multi-item entry as a list of sub-headings or
bullets; the reader takes the count from the list. Stage and `seq` numbers are
addresses, not counts.

At the end of the run, run `scripts/check_note_headings.py
<run-dir>/.side/notes.md`, **delete the counts it names** -- delete, do not
recount: counting the section by hand is the defect the heading rule exists for
-- and then say where the file is.

**What does not go in this file: anything the person said.** These notes are for
defects and for gaps in the canon, not for a record of who asked what. Nothing
here asks the run to collect the wording people use at a gate.

## When the setting is not the specified one

`manifest.py set-operator` exits 3 when the setting in force is not the one this skill specifies, above it or below it. The run stops there and these two screens are what the person sees, one per reply (One subject per screen, too, below): first what does not match and why the run stops, then the two ways on. The second is an [Action needed] screen -- something has to be fixed before the run goes on, or formally waived -- because neither of the two ways out is an answer to a question: one is typing the setting, the other is stating a reason that goes into the record.

**Say both values and where the specified one comes from.** A reader who is told
only "the setting is wrong" cannot tell whether to raise or lower, and a reader
who is told only the specified value cannot tell what is in force. **Say that
off-spec is allowed and not recommended** -- leaving either half out makes the
screen either a wall or a shrug.

```
################################################################################

**[For information] The run's setting is not the specified one**

  Setting in force:          max
  This skill's specified:    high

  The run stops above the specified value too. The specified value is the
  condition this skill is checked under, not a minimum.

  Going ahead with this setting is allowed, but the skill does not recommend it.
  If you do, the reason you write stays in the run's manifest as written,
  beside the setting it explains.

  When you have read this screen, say "next", and the next one comes up.

################################################################################
```

```
################################################################################

**[Action needed] Match the setting, or write why the run goes ahead with this one**

  1. Match the specified value. Type the line below, then say you have typed it.

/effort high

  2. Go ahead with this setting. Write why in the file below, save it, and reply
     "confirmed". A draft is in place; saving it unchanged confirms it as it is.

     <run>/.side/operator-wording.yaml

################################################################################
```

**The reason arrives from the file, not from you.** Draft
`<run>/.side/operator-wording.yaml` from
`references/operator-wording.example.yaml` (comments and all -- they are what tells
the reader that saving unchanged is a confirmation recorded as the run's draft).
Place the draft with `place_in_run.py place --dest
overrides/operator-wording.drafted.yaml --source <run>/.side/operator-wording.yaml`
before you put the absolute path on screen. Put the draft's sentences beside it
(`render_wording.py --draft <run>/.side/operator-wording.yaml`; step 2 of
"Recording what a person said", below), and wait. When they say it is
confirmed, have `place_in_run.py place
--dest overrides/operator-wording.yaml --source <run>/.side/operator-wording.yaml`
put it in the run, and pass `<run>/overrides/operator-wording.yaml` to
`set-operator --wording` with their name in `--by`. You write the draft, never the
placed file. **There is no flag that takes
the sentence**. A reason recorded as the person's is the person's. So it reaches
the record only from the file they confirmed, as every sentence recorded in a
person's name does (Recording what a person said, below). What lands in the
manifest is the specified value of the day, the name, the time, the sentence, and
a `wording_ref` to the file they confirmed. The `wording_ref` says whether the
sentence is still the run's draft (`kept_as_drafted`) or the person's own words
that you typed in (`given_by_person`). So a reader months later can see that the condition was
changed deliberately, by whom, and in whose words.

**Then report the write inside a block**, in a [For information] frame, the same as the three gates below:

    render_wording.py --wording <run>/overrides/operator-wording.yaml
                      --name effort-off-spec
                      --names <scope skill's screen-names.md>

The exit hook holds the turn if the block is not what the file says, and the
closing consistency check (invariant I15) holds the manifest against the file when
the run ends. Do not proceed on a bare "go ahead": the tool refuses it, because a
run nobody explained is a run whose conditions changed silently.

**Do not offer a third way.** There is no "record it as high and carry on":
that is the silent change of conditions the reading exists to catch.

## When the model is not the specified one

`manifest.py set-operator` also exits 3 when the model you name for yourself is not the one this skill specifies, and it judges that **before** the setting: effort levels are calibrated per model, so a band confirmed on an unconfirmed model has confirmed nothing. Everything about the two screens is the sibling of the pair above -- both values and why the run stops, then an [Action needed] screen with two ways out.

**Both screens are Claude Code's.** In another agent `set-operator` compares neither the model nor the setting -- the frontmatter's values are Claude Code's names, and a reference there -- so neither screen is shown; the call records the run as `runtime: other`. Say in one line that the model and the setting are not checked in this agent, without the field's name.

**Say which model you are naming, not just that it is wrong.** The reader cannot
see your context, so "the model is off-spec" leaves them unable to tell whether
you are on a smaller model or a different family altogether. And say that the
frontmatter is where the specified value lives, so nobody looks for it here.

```
################################################################################

**[For information] The run's model is not the specified one**

  Model the run names:       claude-sonnet-5
  This skill's specified:    opus (an alias for the latest generation of that family)

  Going ahead with this model is allowed, but the skill does not recommend it.
  If you do, the reason you write stays in the run's manifest as written,
  beside the setting it explains.

  When you have read this screen, say "next", and the next one comes up.

################################################################################
```

```
################################################################################

**[Action needed] Match the model, or write why the run goes ahead with this one**

  1. Match the specified model. Type the line below, then say you have typed it.

/model opus

  2. Go ahead with this model. Write why in the file below, save it, and reply
     "confirmed". A draft is in place; saving it unchanged confirms it as it is.

     <run>/.side/operator-wording.yaml

################################################################################
```

**The reason goes under its own name in the same file.** The file carries two
names, `model-off-spec` and `effort-off-spec`, and the person keeps the one that
applies: both conditions can be off in the same call, and one sentence covering two
departures leaves a reader unable to tell which it was given for. One
`--wording` covers both -- the names, not the flags, tell them apart. Everything
else is as above -- the file is theirs, no composing, no bare "go ahead", no third
way, and the block after the write.

**Two more shapes stop here, and neither is about the person's setting.** If the
name you give has no family in it, or if the specified model cannot be read out of
the frontmatter, the tool stops and says so. Neither is fixed by anything the
person types, so do not ask them for a `/model` line that would not help. Say that
the run cannot check its model here and does not go on, and that a fixed version
of the tool is what lets it. The cause goes to the run's notes file: the first is
a sign the runtime changed how it names models, the second that the canon is
unreadable from here.

**The stages are checked too, not only the opening.** `manifest.py preconditions`
compares the model you name against the one the run recorded, and refuses to start
a stage where they differ (the same shape as the setting, and for the same reason
-- a run cuts its context at every stage by default, so it spans sessions, and a
model chosen in one session lingers as the next one's default). Pass `--model-id`
on every call; leaving it off is a usage error, not a way through.

## Carrying exceptions

A stage records its exceptions in its own result file; the gate carries each into
the ledger as a grounds reference (`path` + `content_hash` + a stable exception
`id`). A manual-approval gate also records the person's disposition (`resolved` /
`accepted` / `rejected`) and a short note; an auto-advance gate
carries without disposing, which is what its `carried-forward` decision means.
Its gate file is `{"carried_exceptions": [...]}` and nothing more.
The stable `id` (stage + location + kind) lets a disposition be re-applied across
re-runs.

**The id is spelled `<stage>:<location>:<kind>`, joined with colons, and every
stage in the table below spells it that way**. `<stage>` is the stage name; `<location>`
addresses the thing inside that stage's result file, written the way the file
itself addresses it; `<kind>` is what sort of exception it is.

| stage | id |
|---|---|
| scope | `scope:<location>:<kind>` |
| source | `source:downloads[pkg:generic/zlib@1.3].verification:best-effort` |
| interpretation | `interpretation:file_findings[materials/upstream/zlib-1.3/win32/DLL_FAQ.txt].licenses:marker-unknown` |
| aggregation | `aggregation:declared_vs_detected[package\|GPL-1.0-or-later\|materials/upstream/zlib-1.3/FAQ]:detected-not-declared` |
| conclusion | `conclusion:files[win32/DLL_FAQ.txt]:unresolved-marker` |
| conclusion (a conflict) | `conclusion:files[examples/zlib_how.html\|CC-BY-ND-4.0]:conflict-cross-source` |
| conclusion (a unit) | `conclusion:units[libz.so.1]:or-needs-election` |
| conclusion (the package) | `conclusion:package:declared-with-discrepancies` |
| verification | `verification:checks[libz.so.1]:notices/keep-rights` |

**conclusion spells a cell and the exception carried from it the same way**,
because they are the same thing. A cross-source conflict is the one place they
differ, and only in granularity: the cell is about the file, and one exception is
carried per dissenting expression, so the expression joins the location -- the
same shape aggregation uses when one expression is detected in several files.

**Every stage uses the one shape, because per-stage shapes bring two defects.**
An id that carries no stage name gets one added when it is copied into the
ledger, so the same human decision ends up under two keys; and a cell and its
carried exception get spelled differently. An id is the key a
disposition is re-applied by, so a second spelling would drop the disposition
silently.

**Every one of these forms is built in one place: `scripts/exception_id.py`**. Do not compose an id by hand and do not copy a precedent by eye --
call the function for the stage, and the id comes out spelled the way the table
above says. Reading an id back goes through the same file. Every stage in the
table is covered there (scope's declaration-versus-build findings included: whenever
they are raised they carry ids of the same shape), so an id spelled anywhere
else is a defect, not a variant.

**This matters because a hand-composed id drifts.** A run can carry
`interpretation:file_findings[74].licenses[0]:unresolved-reference` and
`aggregation:declared_vs_detected[0..8]:detected-not-declared` -- both
addressing a position in a list, the form the rules below forbid -- while the
next run addresses the same exceptions by content. The same exception then has
two ids, so a disposition made in one run cannot re-apply in the other.

**source, interpretation and conclusion carry the list in their own result
files**, as a `carried_exceptions` array with the same shape as this ledger
gate's. Copy that array into the ledger entry verbatim -- there is nothing left
to compose. The array is optional in the schema; when a result file holds none,
compose from the table above. Two kinds always need that, because the stage
cannot derive them: interpretation's role
mismatch (deciding what a filename reads as is a judgement, not a fact in the
file) and its degraded trace (a carried exception needs a `content_hash`, and
the trace record carries none for a binary).

Two rules keep it stable, which is the whole point — a disposition is re-applied by
id, so an id that moves between runs loses the person's decision silently. **The
location addresses content, never a position in a list**: `file_findings[<path>]`,
not `file_findings[3]`, because inserting one finding would renumber the rest.
**Every part that distinguishes one match from another is in the id**: aggregation's
carries the scope, the expression *and* the path, since one expression detected in
ten files is ten exceptions. A scope with a target writes `scope_kind:scope_target`
(`unit:libz.so.1`) in that first field. `check_run_consistency`'s I12 derives
aggregation's ids from `declared_vs_detected` and compares them against what the
gate carried, so a drifting spelling is caught rather than discovered later by a
disposition that failed to re-apply.

**Re-carrying the same exception is not a second finding.** A stage that runs twice
in one run — the incorporation re-run, an interpretation re-run — re-raises whatever
still holds, so the same id appears in two entries. `exception_count` is **per
entry**: it counts what *that* entry carried, so both entries say 1 rather than the
second saying 2. Nothing is double-counted downstream because the unresolved set is
derived ledger-wide as a set of ids (below), and the same id twice is one member.
Say so in the `note` of the later one, for example:
"Unchanged from ledger seq2 and re-carried, not a second finding." Without that line
the two entries read as two problems, and whoever disposes of them at the next gate
has to work out which — the ledger is append-only, so the earlier note cannot be
amended to say it was re-raised.

**Carry the cause with it, in one line** (`carried_exceptions[].note`). The
reference says which item this is; it does not say why the item exists, and the
next manual-approval gate is where someone has to dispose of it. Without that
line, the ledger shows which exception was carried but not its cause -- for
example, that an earlier stage wrote a captured file's storage path where its
original path belonged. The orchestrator then has to recover the cause from the
previous session's explained-run log. That log is not part of the run, and so is
outside "resume from the ledger alone" (Session hygiene, above). One line, the same size as the
disposition's `note`; the substance stays in the stage's result file.

**A manual-approval gate disposes of everything standing in front of it, not
only what it raised itself.** The exceptions an auto-advance stage carried
forward since the last manual-approval gate arrive at this gate (orchestrator
SKILL.md § 5; conclusion's gate section says the same from the stage's side), so
`resolutions[].ref_id` may name **any** `ref.id` carried earlier in the ledger
and not yet disposed of -- this stage's own `needs-review` entry, or an upstream
`carried-forward` entry. There is no one-to-one tie to the stage's own list.
Loosening that tie does not let a typo through: `check_run_consistency`'s I8
refuses a `ref_id` that no entry ever carried.

**The unresolved list is derived ledger-wide, never stored**: every `ref.id` any
entry carried, minus every `ref_id` any entry's `resolutions` names. Deriving it
from one stage's pair of entries instead leaves a gate's work unaccounted for. A
conclusion gate that disposes of exceptions carried from source, interpretation
and aggregation then has nowhere in the ledger to put them. So its `resolutions`
holds only the ones the stage raised itself, and the derivation still shows the
others open at the end of the run. Their disposition survives only in
`conclusion-result.json`, which the derivation does not read.

`exception_count` is the length of that same carried list -- the ledger states
the number and the references, so the two have to agree. On a write-back entry,
which carries no list of its own, it is what the derivation above leaves at that
point: everything carried so far, minus every `ref_id` disposed of so far. The count is the stage's own
declaration rather than something the pipeline derives, which is why it is
checked instead of trusted (`check_run_consistency` I7 compares it against the
list): a stage can declare 0 at report while carrying the exception that goes
on to block the final gate. It is checked twice. The ledger's write path
(`manifest.py`'s `append_ledger_entry`, and `finalize_and_record.py` before it
finalizes anything) refuses an entry whose count disagrees with the list it
carries, so the mistake is caught while the record can still be made again. I7
checks the written ledger. An entry that was written wrong anyway stays in the
append-only ledger: once I7 has stopped the run for it and a fixed version has
re-run its stage, I7 names it in its note rather than stopping the run again,
and compares the re-run's entry as usual. When the person answers that gate
again, record it with `finalize_and_record.py --gate-from-seq <the earlier
entry's seq> --gate-decision <their answer>`: the tool carries what the earlier
entry recorded they were shown and disposed of, and refuses when the re-run
changed it. Do not write the gate by copying the earlier entry's lines.

For **conclusion**, the deterministic view (`conclusion-machine.json`) emits the
`carried_exceptions` list deterministically from its non-decided cells -- so the
gate copies it verbatim rather than hand-building it. One entry per
dissenting detection for a cross-source conflict; one per cell for a marker, an
OR-election unit, or a package discrepancy; a `decided` cell (including a
confident-detection-over-inheritance override) is not carried. `exception_count`
is the list's length -- the approved entry included, since it still carries the
list its `resolutions` dispose of -- and `apply_conclusion_overrides.py
--emit-meta` reads it from that list. **The gate object of conclusion's first
approval is built by `build_conclusion_gate.py`** (the conclusion skill's
scripts), not typed. It copies that list and writes one `resolution` per exception
still open in the ledger. An exception that a cell's or a file's decision settles
is `resolved`, with a note saying which, and whether the file was approved once
without being opened. An exception that names a cell this gate does not ask
about is closed `out-of-scope` by the tool. Such a cell has `gate_scope`
`outside`: a file not built into a distribution unit and not a source of a
licence text stage 9 report copies, or the whole-tree package cell. Nobody looked at
its content, and `out-of-scope` is not a toleration. So do not put it to the
person as an item, and do not pass it in `--dispositions`: the tool refuses
`out-of-scope` there. The person sees only how many there are and which files,
on the [For information] screen stage 7 conclusion's SKILL.md describes. Only
when they name one of those files does their answer go in `--dispositions`, in
place of `out-of-scope`. For the rest that no cell settles, such as the
archive's best-effort verification, it takes the person's answer from
`--dispositions`. It also writes `displayed` from the gate
ordering. Pass its output to `finalize_and_record.py --gate`.

## A screen is for the person's decision, not for this tool's design (all screens)

Every screen is read by a person clearing the licenses of what they provide. It is there so that their approvals are well made and quick. It is not there to explain how this tool is built. This holds on every screen, at a gate or between gates, and in every answer to a question.

**What goes on a screen**: the facts and data of the package and of this run, with the blocks the tools print pasted unchanged. Then what the person does: what each answer leads to, and what follows for what they provide and for their recipients.

**What stays with you**:

- **The reasons this set gives you about its own design.** Many instructions here come with a reason: why a check exists, why you do not read a text, why a rule is built the way it is. The reason is for you to follow, not for you to pass on. It stays yours when it sits next to an instruction to say something. The reason an item needs the person is not one of these: it is a fact about the item, and every item opens with it (Say why each item needs a person, below).
- **What you do not read or are kept from.** When the person asks about a passage, put it up and say "Here is the passage". Do not say that you do not read it or that the run keeps it from you.
- **How the run is put together.** The internal rule a value follows, how a gate is built to choose what it asks, a hook, an exit code, an internal field used as an explanation. Say the fact this comes to in the person's terms instead. For example, say "this file is not built into what you provide, so it is not asked about; name it and it is", not "it is outside the gate (`gate_scope: outside`), so no gate asked about it".
- **Your own earlier wording.** When a screen you put up was wrong or incomplete, put up the corrected fact. Do not report on how your earlier line was made.
- **A gap in this set, or a defect in it you settled on the way.** It goes to the run's notes file. It reaches a screen only when it changes what the person decides or receives, and then the screen says that change, not the gap.

**When the run does not hold a fact the person needs**, say what they can check and where. Do not say "the run does not know" and stop there: that leaves them asking what the tool is for.

**What still goes on a screen although it is the tool's**: a path, a value or a command the person opens, types or pastes. A sentence a script prints is said as printed. So does the name of the call that printed what you put up (Answering what the person asks, below). A stage's name, and a field's name that is a value's only name, go on screen glossed (Gloss an identifier, below). The answer to "what was this value made from?" is its chain: file, lines, content hash, and the earlier stage that folded it. Beyond these, where an instruction elsewhere in this set tells you to say a design reason on screen, this section decides.

**Two kinds of screen the person asked for are not held to this.** The narration of an explained run (`explained-run.md`) is there to show what the run does and under which rule, so it says so. The reading guide of a stage's output (Offer how to read it, below) names the fields of the file the person has opened, because that is where the answers are. Both are put up only when the person chose them.

## Putting a gate on screen (all gates)

The person's side of a run is where defects gather even when the script's
record of the run is sound. The rules below hold at every gate.

**Check the kept places before a gate goes on screen**:

    $PLUGIN/containers/run.sh -- python3 $ORCH/scripts/manifest.py verify-kept --run <run>

Exit 0: the manifest, the stage results, `checks/`, `overrides/`, `report/` and
`screens/` hold what the set's writers recorded, and the ledger's chain holds.
Exit 3: something else wrote one of them. Do not put the gate up, and do not
repair the files: show the person the lines it printed, in an [Action needed]
frame, and stop there. What the person would approve is the run's kept files,
and a file nobody's writer placed is not what the run produced. The same check
runs without you at three points -- the ledger append refuses, `preconditions`
names a gap, and the signing screen is not drawn -- so skipping this step does
not let a rewrite through; it only shows it one screen later.

**One decision per screen.** Present the big picture first, then walk the open items **one at a time**: take the reader's OK/NG for one point before showing the next, and never put a batch of decisions on one screen. A stage's SKILL.md listing four things to present is listing four screens, not four frames on one screen. How coarse a screen is stays the orchestrator's call (Never put an internal design choice to the person, below): seventeen items one by one, or ten identically-worded ones as a single decision with each file's path, hash and lines still listed. What is not a choice is putting two decisions up at once.

**One subject per screen, too.** A screen that asks one question can still carry two subjects: what can be signed and what cannot be handed over yet, or what to do now and what to do once a fixed version is out. The reader then holds both at once to answer the one question. So each subject is a screen of its own, and **the screens go up one per reply**. Put up the first, stop, and put up the next only after the reader says so (any reply will do; the screen says "next"). Several screens in one reply make the reader scroll back to answer, whether or not each screen asks. The [For information] screens that tell come before the screen that asks, and what the reader does later comes after what they do now. A screen that asks keeps only what its answers rest on; what follows each answer goes on the screen before it, so that the answers stay one line each. The screens a tool prints whole (`render_stop_screen.py`, `render_signing_screen.py`) are already split this way. That is why they print more than one frame, each but the last ending with the sentence that says to say "next". Put them up one per reply, in the order printed, and keep the rest for the replies after. A screen you compose follows the same rule, and every one but the last ends with the same `go-on` sentence of [stop-sentences.md](stop-sentences.md), in the person's language. Where a stage's SKILL.md lists what belongs on one screen, it already lists one subject; where its list reads like two, it says which screen each goes on. One line that says an answer was taken is not a subject of its own. It goes at the head of the next screen, in the same reply. Two such lines are the line saying the run was set to an explained run after the person chose one, and the line stage 1 scope prints after a write into the declaration (The stage 1 scope declaration gate, below).

**How a gate opens.** Every manual-approval gate opens on the same two screens, one per reply, before its first item. The first is a [For information] screen that says which gate this is and what it will put in front of the reader, and carries the "what may be asked here" lines (Say what may be asked here, below); it asks nothing. Right under its heading line it carries the block `$ORCH/scripts/render_progress.py --stage <this gate's stage>` prints, pasted unchanged: the stages, which are done, which is this gate, and how many of the stages that stop for the person come after it. A reader many screens into a run otherwise cannot tell whether they are near the start or close to the end. It gives the position, not a count of screens -- how many a later gate puts up depends on what that stage finds and on the answers -- so do not add a count of your own. The second is the [Confirm] screen that names the approver (The approver, above). The limits notice is not one of them at any gate: it went up on the run's first screen (What this tool does not decide, below). A first screen that carries the approver's name, the question examples and the gate's first item together puts a confirmation, a piece of information and a decision on one screen, and lets one answer stand for all three.

**Frame it, and let the label name the act.** A gate presentation is display layer ② (`explained-run.md`, the three display layers). It has a `#` rule line above and below -- 80 columns, the width every rule in this tool uses -- and a bold label naming what is being asked. The labels are [Confirm] to confirm a fact, [Approve] to approve, [Reply needed] when an answer settles it, and [Action needed] when an answer cannot settle it and something has to be fixed before the run goes on. The other two are [For information] to tell and [Review] to review. [Reply needed] and [Action needed] are also the action headings for two kinds of item. One "is settled by a judgement and its reason"; the other "cannot be settled by an answer -- it is fixed and re-made, or formally waived". Each of these two frames a whole screen for the same reason it heads an item. (That is six. The signature-prep screen and the wording-file screen below are framed [Reply needed].) Both rules are one rule: an opening `#` rule with no closing one leaves the reader unable to see where the screen ends, which is the state the frame exists to prevent. This holds whether or not explained-run narration is on, and **the label has to match the act**: the screen that takes an approval carries [Approve]. A final gate that carries neither — not one framing rule character and not one [Approve] — leaves the approver unable to tell whether an approval was taken or where it ended.

**Nothing inside the frame may start a line the way markdown starts a
construct**. A screen goes up outside any code fence, so markdown
draws it: a line beginning with `#` and a space is a heading, `>` is a
blockquote, a line of `---` or `***` is a horizontal rule, and a line of `===`
turns the line above it into a heading. Each of those is drawn as that construct
instead of as part of the screen. **So the frame has no left or right edge** --
the rule above and the rule below are the whole of it. Drawing a left edge with
`# ` puts every line of a frame on screen as a heading, while the characters
still look like a frame to the side that wrote them. The exit hook reports
bullets (`- `, `1. `) but does not hold them: they are still readable, only
shifted. It leaves a row starting with `|` alone -- stage 8 assessment's
three-column table means to use it. The rule itself is bound by the same thing: `#` opens a
heading up to six of them, so a rule shorter than seven characters is drawn as
an empty heading rather than as a boundary. At 80 columns it is a rule.

**Pick the label by what the reader does next, not by where the finding sits in the design.** The declaration-against-build screen (orchestrator SKILL.md § 4) reads as [For information] if you reason that the fix happens outside the run, so the screen only tells. From the reader's chair the run has stopped and stays stopped until they fix something, which is [Action needed]. Both readings describe the same screen truthfully and only the reader's one picks the label. The four action headings are already written this way — an answer settles it, an answer does not, a sample, nothing is asked — so reading them from the reader's side is what makes them pick themselves.

**End the screen with what the reader does now.** A screen that closes on what
will happen later ("you will be asked to confirm these before signing") leaves
the reader with nothing to do and no way to tell whether that is correct. Ending
on what to do now lets the reader see what is being asked of them. Where the reader can act now,
say that too — the same five values are shown at assessment, where a wrong one is
still cheap to correct, and at verification, where correcting it costs a re-run;
a screen that does not say which of the two it is invites the reader to wait for
the other one.

**Offer the answer as numbered choices.** Do not close with an open question when the answers are known: give them as a short numbered list, each saying what follows from it ("1. Everything is right -> go on to build the list of obligations"). The reader should not have to remember which **options** exist: they are shown, one choice out of a list, with a line that says only one is taken. Numbering is also how this pipeline lets a reader point at things at all: a text-only dialogue has no clickable parts, so a number is the handle. Two choices are usually enough at a gate: it is as declared, or something differs and the reader says what.

**"next" is not one of the choices.** The screens that tell end by saying "next" turns the page (the `go-on` row of [stop-sentences.md](stop-sentences.md)), so a reader may type it at a screen that asks as well. It is not an answer there, and you do not choose for them, not even the choice that looks like the obvious one: the record would then hold your decision as theirs. Put the same screen up again, with one line above it saying it needs one of its numbers. The exit hook holds a turn that went on instead, whether to another screen or in prose (`hooks/screen_check.py` → `check_reply_vs_asking_screen.py`). Any other reply that is not a number, such as "yes" or "the first one", is yours to read; when you cannot tell which choice it means, ask again the same way.

**Say what may be asked here, once per gate.** A gate is a stop for someone who may be less practised than the person who designed it, and what they can ask for is not guessable from the screen. So the gate's **opening** screen (How a gate opens, above) carries a short list — at most three lines — of the kinds of question this gate can answer, phrased as the reader would say them, drawn from the "what may be asked here" list in the producing stage's SKILL.md and filled with this run's values. Once per gate, not once per screen: the examples are about the gate, so repeating them on every item would bury the ask they sit next to. Unlike the reading guide (below) this one is printed rather than offered, because three lines cost little and the person who most needs them is exactly the person who would not know to ask. An approver's questions at a gate often point at defects worth writing to the run's notes file — whether a line number belongs to the file it is shown under, what a field name means, where the shippable binary is.

**The three lines are drawn from two pools, and one rule decides what fills
them.** The producing stage's SKILL.md holds the questions that are about *that
stage's substance* — which build output is in a distribution unit, whether ten files carry the licence
text or a pointer to it, which pairs the compatibility verdict came from. This
file holds the ones that hold at *any* gate, because they are about how the run is
run rather than about what is on screen. In priority order:

- "I won't take this proposal. Make it a different conclusion." — the script's proposal is a proposal. The person may set it aside, name a different conclusion, or send the item back; the gate records what they decided, not what was proposed (automation bias is a first-class risk). At a gate after stage 7 conclusion the licenses are no longer proposals: a different one is a send-back, a re-run forward from stage 7 conclusion, and the run comes back through the gates after it.
- "What was this value made from?" — the chain of inputs behind a displayed value: which file, which lines, which content hash, and which earlier stage folded it. The run holds all of it.
- "Show me what the stages that did not stop did." — an auto-advance stage put nothing in front of anyone, and its work is still fully readable afterwards: what was tried, where, and with what result.
- "Show them one at a time." / "Put the ones with the same wording together." — how coarsely items are presented. Both directions can be asked for at any time, and the granularity stays the orchestrator's default, not the person's duty to specify (Never put an internal design choice to the person, below).

**The rule: spend the lines on what the reader would not think to ask.** An approver shown no examples at all still asks for a coarser presentation unprompted ("show them one at a time"): what someone reaches for when a screen is hard to read, they reach for without being told. What a reader does not reach for unprompted is the other kind: that a value's origin can be traced, and that a stage which did not stop can still be opened. Those are capabilities of this pipeline, not reactions to a screen, so nothing on the screen suggests them. **Setting the proposal aside sits between the two**: a reader does set one aside, but by arguing the licence text on its merits, not by knowing the request was available — so it comes out of the reader who has the material to argue with, and not out of the reader who does not. Lines spent on the first kind are wasted; lines spent on the second kind are the only way the reader learns the capability exists.

**There is no fixed split between the two pools.** Apply the rule above at each
gate and let it decide how many of the three lines come from which pool.

**Gloss an identifier the moment it enters a sentence in the person's language.** Internal vocabulary stays off the screen, and that still holds — but "off screen" is not reachable for every word, because a value's schema field name is sometimes the only name it has, and an earlier gate is identified by its stage. So the rule has a second half: when an identifier or a field name does go into a sentence, its plain-language meaning goes **in that sentence**, next to it. Not in a glossary the reader would have to go and open — a reader mid-gate does not open one. A gate that writes "`verdict` is YES, and 0 pairs were compared" gets the answer "what is `verdict`?"; write "the verdict on whether they can be combined (`verdict`) is yes, and 0 pairs were compared" instead. The same applies to a fact settled earlier: "this is the value Yamada-san approved at stage 1" names a stage number the reader is not holding, so say which gate it was in the reader's words ("the value you approved when the scope was set"). Stage names are exempt — they are vocabulary this skill's users know (the final-gate section says the same). `glossary.md` is where the vocabulary itself can be written down; it is not what stops the sentence.

**Look the shape up; compose only the wording -- and print the question.**
Almost nothing about how a screen here is built is invented on the spot: the
frame and its label, one decision per screen, the evidence, the question
examples and what closes the screen are all settled -- in this file and in
`explained-run.md`. So the move when a stage puts up a screen is to read those
rules and fill them with this run's values, not to write a screen as prose and
check it afterwards. A screen written as prose first tends to lose the closing
frame rule, present as a table something that is not one, and close with an open
question where the answers are known. What is composed fresh is the wording
around the decision; the question and its choices are printed (next section).

## The question and the choices are printed (all gates)

**Every screen that asks the person to decide carries a block a tool printed;
ask nothing any other way.** A [Confirm], [Approve] or [Reply needed] screen ends
with the block

    render_gate_screen.py --screen <key> [--run <run> <selector>]

prints, pasted unchanged as the last thing inside the frame. The question and
the numbered choices are in that block, in English, as every fixed text of the
set is (What this tool does not decide, below); the frame's label, its title,
the explanation and the evidence above the block are yours, in the person's
language. Which screens exist, their labels and their placeholders are
`render_gate_screen.py --list`; the words are `gate-screens.json` beside this
file. The stage 1 scope usage screens (`render_scope.py --screen`) and the signing
screens (`render_signing_screen.py`) are printed whole by their own tools and
are not in that table.

**A screen whose table entry has `lead` opens its block with those lines.**
They say what the choice means for the person, the same on every run (where
the run stops and what they do at a cut; what the approver answers and
signs). They are printed above the question, inside the dotted rules, so the
explanation of that screen is the tool's, not yours: write none above the
block. Retold by the run, the same explanation came out with this tool's
design reasons in it (A screen is for the person's decision, not for this
tool's design, above).

**The values on the block are the run's, never yours.** What the tool prints
between the dotted rules is the run's values and the table's words, and nothing
a model wrote; paste it unchanged. So a screen with places for values -- the file, the name the person
typed, the approver, the count -- is printed with `--run <run>` and the one
thing that says which entry of the record it is about (`--path`, `--item`,
`--unit`, `--group`, `--check`, `--stage`; `render_gate_screen.py --list` says
which screen takes which), and the tool reads the values from the record. It
refuses an entry the record does not hold, and there is no way to hand it a
value's text. A name the person typed reaches the block only after the tool
that checks it has recorded it (`check_concluded_names.py --run`): the screen
puts the recorded name in front of them, and their reply is what confirms it.
Say in your own words outside the block what the entry is.

**A screen whose choices are the run's licenses takes the run.** The
question of stage 7 conclusion about one file (`conclusion-cell`) offers the licenses
the run recorded for the files on it, so it is printed with `--run <run>` and
a `--path` for each of those files, and `--after` is given the same two; the
tool reads the licenses from the run's record and `--after` names the
expression the chosen number stands for. No other screen takes them.

**A screen whose choices are the plan's offers takes the run, and may take
several numbers.** Stage 9 report's heading screen, the screen of a group's
changes and the approval screen (`report-heading`, `report-group-change`,
`report-plan-approve`) number the ways the run's plan lets each one change:
one choice for each option a row offers besides the one the plan takes,
worded by its kind. A group's changes also offer adding a line and taking a
notice out, each one choice for the group, and going back. A notice or a
name is named by the file and line it was read at, since its words are
upstream text, and a file is named from the package's top directory. Print
them with `--run <run>` (and `--group` for a group), and give `--after` the
same, with one `--answer` per number the person gave: a group's changes and
the approval take several, except a choice the screen says is chosen alone,
and two that change one row. For each change, `--after` prints
`choose: ROW=OPTION`, which is what the approval records -- for adding a line
or taking a notice out, `FILE:LINE` is the place the person names next; for a
way back, `back to:` and the screen. Do not number the changes yourself in
the explanation: the block's numbers are the ones the person answers with.

**Why the choices are not yours to write.** A deciding screen looks the same
whoever composed it, so the person reads its choices as the ways the tool was
built to go on. A screen composed where this guide has no way forward can offer
ways nothing in the set can carry out -- approving past a check's finding,
approving or stopping over a matter outside the run. Every choice the table
holds has a way on.

**What the hooks do with a screen that is not printed.** The display hook
holds a deciding frame off the person's terminal until its closing rule
arrives, then draws it whole if it holds one `gate/` block the table renders
unchanged under the table's label, and otherwise draws one line saying a
screen is being rebuilt. The exit hook judges the same frames with the same
function (`gate_screen.judge`), sends the turn back, and also builds each
block's values again from the run's records and sends back a block whose value
the record does not give (the approver, a file, a name, a count). A frame that
tells or stops ([For information], [Action needed]) is not judged. Asking with
the AskUserQuestion tool is stopped on entry: its options would be words no
table holds.

**What follows an answer is the table's, too.** Once the person answers,

    render_gate_screen.py --after <key> --answer <number>

names the choice and the way on (and, for a choice that names a license
expression, the expression; for one the plan offers, the row and option, or
the screen to go back to). Do not take another. The ways:

- `go-on` -- record the answer the way the stage's guide records it, and put up
  the next screen it lists.
- `name-approver` -- the reply carries a `Name <email>`; record it as this
  gate's approver (`gate.by`). `run.approver` stays, so the next gate shows it
  and asks again (The approver, above).
- `write-and-report`, `propose-rewrite` -- stage 1 scope's per-item steps (The stage 1
  scope declaration gate, below).
- `check-name`, `sample-wrong`, `unit-wrong` -- stage 7 conclusion's checks of a
  name as it is given, of a sampled file found wrong and of a unit's license
  found wrong (that stage's SKILL.md, Gate).
- `send-back` -- nothing at this gate is recorded as approved; the run goes
  again from the stage the choice names (`scope`, `conclusion`, the stage that
  raised the exception, or the stage named on screen; on a screen whose
  choices are the plan's own, `--after` prints it as `sent back to:`). **Record the answer in
  the same turn**: this gate's entry, through `finalize_and_record.py
  --already-finalized` with `--gate-decision sent-back --sent-back-to <that
  stage>` and the gate's `displayed`. Then say so, and take the re-run path the
  stage's guide gives. The entry is what keeps the answer when the session
  ends: until the stage it names appends a later entry, `manifest.py
  freshness` reads that stage as stale, `manifest.py preconditions` lists the
  send-back as a gap for every stage after it, and `manifest.py status` prints
  it -- so a resumed run goes again from there instead of reusing what the
  person sent back. What it cannot keep is an answer the session lost before
  the call was made.
- `place-wording` -- the steps after "confirmed" (Recording what a person
  said, below).
- `back-to-screen` -- record no approval; put up again the screen of this gate
  the person names, or the choice names (`back to:` in what `--after`
  prints), take its answer, and come back to the screen that asked.
- `ask-reason` -- stage 9 report's first stop: the person chose a change the
  plan offers. Ask next for the reason of each change chosen, in one sentence,
  keep each `choose: ROW=OPTION` that `--after` printed for the approval's
  `decide`, and go on (report SKILL.md, The first stop: the plan).
- `ask-place-and-reason` -- the same, for adding a line or taking a notice
  out: ask next for the file and the line, named from the package's top
  directory, and the reason, and keep the `choose:` line with `FILE:LINE`
  written as the person named it, once for each place. `decide` checks the
  place against the plan and reads the lines itself.
- `ask-heading` -- the person chose to write the heading: ask next only for
  the heading as it should read ("Write the heading as it should read."), no
  reason, since the heading is the person's to decide.
- `show-changes` -- put up the screen of the group's changes
  (`report-group-change`, the same `--run` and `--group`), and take its
  answer there.
- `ask-again` -- put the same screen up again with the answer taken into what
  it shows.
- `decide-again` -- stage 9 report's second stop: back to the first stop's
  screens, then build again (that stage's SKILL.md, Gate). It is a send-back
  to the stage's own beginning, and is recorded the same way, with
  `--sent-back-to report`, in the same turn.
- `close-unsigned` -- close the run without signing and keep it as the record,
  the person's answer being the reason (Say where the run stopped, below).
- `resume` -- resume the unfinished run (orchestrator SKILL.md, step 2).

**When no screen of the table fits, the guide has no way here.** Do not compose
a screen with choices of your own, and do not ask in prose. Say in a
[For information] frame what happened and that the run has no next step for it
here. Write it to the run's notes file, and wait for what the person says next.

## What this tool does not decide (the run's first screen and the signature)

**Two places in a run carry a three-line notice about this tool's own limits**: the run's *first* screen and the screen that asks for the final signature (stage 10 verification). The first screen is the one put up right after the reasoning-effort check of the orchestrator's SKILL.md section 0 passes, in the same reply as its line `The model and reasoning effort are as specified ...`: the notice in its own [For information] frame, ending with the `go-on` row of [stop-sentences.md](stop-sentences.md), before section 1 starts. It comes first because every screen after it -- the preparation's too, not only the gates' -- is written by a large language model, and a notice that comes later reaches the person after they have read some. At stage 10 it is **at the head of the [Approve] screen that asks for the signature**, inside that frame, after a lead line, because that is the moment the person takes it on; it is not a screen of its own, so the run does not stop before the signature to show it. `render_signing_screen.py --screen sign` prints it there (the rows `limits.` of [signing-sentences.md](signing-sentences.md)), so do not add it yourself. The first screen's notice, print word for word:

    This tool does not decide the conclusions or whether to provide the software. What you approve in this run is recorded as your decision.
    The explanations and proposals on screen were written by a large language model (LLM) and can be wrong.
    The values between two rules of dots (....) are not: a script renders them from the run's records.

The signing screen carries the same three lines, word for word, under the lead `Before you sign, the same notice as at the start of this run:`.

**The two placements are not a repetition.** The run's first screen says what the person
is about to be handed; the signing screen says what they are about to take on. All three
lines are on both, because the person who signs need not be the one who read the first
screen: approvers can change from gate to gate, and a later session can be resumed by
someone else (The approver, above). No
other gate carries it -- a notice on every screen is a notice nobody reads. Like
any other screen content, what was displayed is recorded, so the run shows that the
approver met it.

**What this tool does not say, at any gate**. The notice above states the tool's limits; this is the line the run holds in everything it writes -- on a screen, in the prose around one, and in a sentence it drafts for a record. The run does not say any of these four:

| Not said | What it sounds like |
|---|---|
| ask the person to comply | "you must make sure the product ...", "ensure that you comply" |
| have the person vouch for how the product behaves | a choice like "Confirmed: the product makes no false claim ...", or a sentence saying so recorded in the person's name |
| a legal conclusion | "this distribution complies with ...", "you are compliant", "this is legal" |
| who bears responsibility | "you are responsible for ...", "the liability lies with ..." |

What the run may say is what it did and did not do, and a quotation: the obligation data's wording or a license's own text, either inside the block a script rendered or named and put in quotation marks ("The Zlib license text says: '...'"). A sentence of the license quoted that way (zlib's first numbered condition, for example) is the license speaking; the same words written by the run to the person, without saying whose they are, are the run asking them to comply. **What the licenses ask of whoever provides the software is handed over, not confirmed**: stage 10 verification raises no check for it, REPORT.md lists it under "What the licenses ask of whoever provides it", and the signing screen says the signature does not cover it (stage 10 verification's SKILL.md). The exit hook holds this line: on every reply the run writes, it reads the sentences outside the blocks and quotations for the four kinds above and sends a reply that says one back to be rewritten. It reads English and catches the wordings it lists, so a sentence that says the same in other words still rests on this paragraph.

The full statement is the Disclaimer section of `README.md`, which is part of the runtime-visible set; this is its short form for the screen. Like every fixed text in the shipped set it is in English, and it is printed as it stands even when the rest of the screen is in another language: a translation made at run time would be the orchestrator's text, not the fixed wording. The example screens elsewhere in this file are shapes, not fixed wording: the orchestrator writes them in the person's language. Only what this file says to print word for word is fixed.

## Showing the evidence (all gates)

At a gate, show the **real** evidence so the reviewer can open it and confirm
the AI did not fabricate it: resolve the detection's location against the
materials and present the local path, the content hash, and the location
(lines). Opening is read-only — nothing is edited here. **What is opened differs
by stage**: verification opens the deliverables and the requirements; conclusion
opens the source. Do not open upstream text yourself, at any gate: the source, and the deliverables built from it, go on the
person's screen only, as the block the display hook puts in place of an
`{{upstream/excerpt ...}}` marker line, built from the places the record holds
(orchestrator SKILL.md, the run's files).

**Say it is done once it is, and say what an output holds once you have read it.** A sentence in the past tense about your own act ("I've written", "I've checked", "it prints") is read as done, and the person goes on on the strength of it. So write it only after the call that did it, and say what a command or a file will show only after you have its output in front of you. Until then, make the call if one of yours can produce it (a script of this set, a field of the run's records, the upstream reader), and put its output on screen. Say that you have not seen it, and what would show it, only when no call of yours can (Answering what the person asks, below). A guess about an output, however likely, is not evidence: a field that a command looks as if it would print may not be printed at all. A subagent's run is not yours: what it reports goes on screen as its report ("the subagent reports `validate.py` printed valid"), not as something you saw. What a later stage will do has not happened either. Say it as what the run is set to do next, never as a fact of this run ("the conclusion review is set to ask you about this file"). Two of these have a check behind them, in the exit hook. One is a sentence saying an entry went into the notes (Where the noticing goes instead). The other is a sentence naming a tool with what it did or printed, or a word you searched for, with no call of your own before it (`check_reply_vs_calls.py`). Everything else rests on this paragraph.

**A gate approved what that gate displayed, and nothing else.** A value sitting
in an approved artifact looks authoritative and is not: for any field the gate
never put on screen, "it came through an approval" says nothing at all. Stage 7 conclusion's
gate approves license expressions -- none of its carried items is about the
spelling of a path -- so a diagnosis that leans on "`resolution_view` holds
`captured/<hash>/file`, so that value was approved at the manual-approval gate"
is wrong. When the question is whether a value is
right, the canon to read is the SKILL.md and the schema. The run's own data is not the definition of correct.
The same holds for a gate put up again after the run was reinstalled: its wording
file says what this gate showed. A sentence the person confirmed at the earlier
gate about what was shown there stays true of that gate, and its record is
untouched. To keep it in the new wording, write it as that gate's, named in the
earlier ledger entry's seq ("at the previous gate (seq 12), the scanner records
of the other 24 were also shown on request"). Do not drop it silently: say on the screen that the earlier sentence is carried over as the earlier gate's.

**Record what was displayed; do not record the wording.** Write the items you put
up, in the order you put them up, and the materials you showed as path + content
hash, into the ledger entry's `gate.displayed` (`run-and-manifest.md`). An item is
named by its carried `ref.id`, or by the result file's check id when the stage
raised it itself. The screen text and the person's replies stay out: the wording
is composed fresh every time, so keeping it would make the run's record differ on
identical input, and long prose drags internal vocabulary and asides into the
record. This is what makes the rule above checkable rather than a matter of
memory -- `check_run_consistency`'s I9 refuses a disposition that names an item
this gate never displayed. Leaving `displayed` out is not an option
at a manual-approval gate: the ledger's write path validates the entry against
the schema before appending, and the schema requires the field there -- and
`evidence` inside it -- so the append is refused and the stage cannot be
recorded. **Show a file the run
keeps.** The append also checks that each `evidence` path resolves inside the
run: indexed with that content hash, or archived under `.history/` with those
bytes. Naming the staged copy, a path under `.side/`, or anything outside the
run is refused, because whoever reads the run later cannot open it -- files
under the workspace's `.work/obligations/`, for one, have their bytes in no part
of the run. The field is required because without it a manual-approval entry
could carry no record of what was shown while every check still passes -- the
values all in the run, only the record of having shown them missing. Auto-advance gates write
no `displayed`: they put nothing in front of a person.

## Answering what the person asks (all gates)

A question the person asks at a gate is answered, not declined. You do not open upstream text, and you do not count or describe what you have not read: those rules decide **how** an answer is made, never **whether** one is. So turn the question into a request to something that can answer without guessing, put what it prints on screen, and say which call printed it. "I can't", "I don't open them" and "it is kept out of my view" are not answers: the person asked for one, and the run holds the means to give it. Nor do these rules go on screen as the reason for how the answer looks: put up what the call printed, and say what it is ("Here is the passage"). The same holds when a hook stops the call you reached for: take the call it names, and when it names none, it is a missing piece (below).

| The question is about | What gives the answer |
|---|---|
| a count, or whether two things agree | the output of a script of this set that reads the run's files, pasted unchanged -- never a number you counted |
| whether the licence text of an attribution group names every rights holder its notices name ("does the top LICENSE leave out an author?") | the two count lines of the group's excerpt block, `scripts/render_excerpt.py --group <license id>` (with `--plan` before stage 9 report builds), and the notices it quotes under them |
| what a file says | the marker line `scripts/render_excerpt.py` takes (`--lines`, `--written`, `--group`), which puts the lines on the person's screen only |
| what an upstream passage means | the upstream reader, whose reading goes on the person's screen only (orchestrator SKILL.md) |
| what a later check does with a file stage 9 report makes (an SBOM, the attribution file, the binary), or which of them the signature covers | the block `scripts/render_deliverable_checks.py` prints, pasted unchanged -- never a sentence of your own. Stage 10 verification does not compare the SBOMs with the conclusion, and the exit hook holds a sentence saying a later stage checks a deliverable on a screen without the block |
| what the records embedded in a binary hold | the report of `scripts/check_self_describing_binary.py`, file by file; the whole output, on request, from `containers/run.sh -- esstra show <file>` run by you |
| what a word on the screen means, why this screen or question is put to them, or what follows from a choice | the line of this file or the producing stage's SKILL.md that says it. This set's own text is not upstream text: you may read it. Say in their words what it comes to for them: what they decide here and what each answer leads to. Do not quote this set's reasons about its own design (A screen is for the person's decision, above) |
| where a value or a sentence on screen came from | the record field it was read from (What was this value made from?, above) |
| what a licence obligation requires, or how to write a conclusion the data does not settle | the obligation data's rows, as far as they go; past them, say that the rest is a reading of the licence and that the person makes it |
| whether something you said you did was done | the call run again, its output on screen |

**When nothing in the set gives the answer**, say that the run holds no answer to that question, and what the person can check instead and where, if anything. Write the question and what would answer it (a field, a script) to the run's notes file (Where the noticing goes instead, above); the field and the script stay off the screen. When the question is why a screen is put up and nothing here says it, answer with what the person decides there and what each answer leads to, and write the gap to the notes file. The gate's choices stay as they are: the person decides whether to go on without the answer.

## Offer how to read it (all gates)

Asking a person to confirm an artifact without being able to explain how to read
it is not a real confirmation. At every gate, alongside the
evidence, offer the reading guide in one line -- and give it **only when asked**.
The default is not to print it: an unrequested guide buries the decision the gate
is actually asking for.

    I can also explain how to read this output (where to look for what, what is easy
    to get wrong, and how to check it). Just ask if you want that.

The content comes from the producing stage's SKILL.md, section **"How to read the
output"** (every stage's SKILL.md has one). Do not improvise it: read that section and
**fill it with this run's actual values** -- the counts, the expressions, the
paths -- because a guide without them cannot be checked against anything. The
run-wide counterpart, which file to read in what order, is the run's own
`README.md` (`run-and-manifest.md`).

This applies **whether or not explained-run narration is on**. Gates exist in a
plain run too, so the offer belongs to the gate, not to the narration mode
(`explained-run.md`).

## Say why each item needs a person (reason category)

When you put an item up for a decision, lead with a one-line, plain-language
reason for **why it cannot auto-advance**. Examples are a weak or partial match
that may be a false positive, a confident detection outside the declared license,
or an in-file conflict across sources. Others are a decision to map a
`LicenseRef-*` to a standard SPDX id, an unresolved marker, or a
package/declaration discrepancy. Derive it
from the script's reason code, with the code itself kept off screen. Without the
reason the reviewer re-derives "why is this in front of me" for every item
(automation bias is a first-class risk, so every stop is justified to
the person). The per-stage taxonomy of reason categories lives in that stage's
SKILL.md (the richest set is conclusion's).

**A held marker carries what the scanner was pointing at.** A stage may lift
a scanner marker (an unresolved one, `unknown` / `unresolved-reference`). Then read
out the evidence's `scanner_license` beside the reason: the raw scanner key, the
scanner's own license category, and the page that explains it. Add one plain
sentence for what that category means. Say whether the category is one to look
at twice (Commercial, Proprietary Free, Copyleft) -- and say so when it is not,
because an unchecked marker and a checked "nothing alarming" read the same
otherwise. Facts and reading stay separate, as everywhere else on a screen. A
run whose scan result does not carry the facts says the key alone, and says that
no category came with it.

## Never put an internal design choice to the person

Outside a manual-approval gate, stop the person **only** when every assumption available is either dangerous or makes the result meaningless. Two canon documents that disagree, a schema that contradicts its own prose, a vocabulary table with a hole: these are defects in this skill's design. The orchestrator settles them, proceeds, and writes the decision to the run's notes file. A [For information] screen says it only when the decision changes what the person decides or receives, and then says that change in their terms, not the defect. Handing one over as a choice hands over a question the reader has no basis to answer.

**The granularity of a presentation is the orchestrator's call too.** One way is
to walk seventeen items one at a time. Another is to present the ten that carry
identical wording as one decision, each file's path, hash and lines still listed
individually. Which to take is a judgement about the reader's time, made against
what the stage's SKILL.md asks for. Make it, do it, and say in one line what is
put together and that the person can ask for the items one by one. It is not a
question to hand over.

Such occasions share one shape -- for example, two canon passages disagree on
where an incorporated file is written (stage 2' source), or the drill-down
granularity is in doubt (stage 7 conclusion). The choice is not dangerous --
both branches leave a sound run -- and the orchestrator can form a
recommendation before asking. **A formed recommendation is the signal to decide
and write it down, not to ask.**

**What belongs to the person stays theirs**, and the boundary is what the
answer rests on. Which identifier to conclude, whether to accept a residual
risk, what is provided -- these rest on facts and policy the canon cannot supply, so
they are gate material however small they look. Choosing between two spellings
of an internal path rests on the canon alone, so it is not.

Where the report goes: a defect settled this way is a gap in the canon, so it is
written to the run's notes file (`Not while the run is going`, above) for a
later decision. The notes file is what gets it fixed; the person hears of it only
through what it changes for them (above).

## The stage 1 scope declaration gate (propose, confirm, then write)

Stage 1 scope's is the only gate whose artifact a person edits: `distribution-scope.yaml`
is written here and everything downstream follows from it. So this gate has an
order of its own, and it is not the obvious one.

**Propose, take the confirmation, then write. Never write first.** Writing before
the confirmation puts a value nobody has confirmed into the file, and if the
session ends there it stays as though it had been. Confirming is the act that
makes a wording the person's, so the file must only ever hold wording
they have confirmed.

Per item, that is four steps:

1. **Propose, outside a block.** Show the candidate line and its own comment lines, plainly, in a [Confirm] frame. **No `.` rules around them**: a proposal is not yet anybody's decision, and the block mark says "this is checkable against something that already exists". The question and the choices under them are the block `render_gate_screen.py --screen scope-item-propose --run <run> --item <the item, e.g. usage.coupling>` prints (The question and the choices are printed, above), and that block carries the question alone, not the line.
2. **If the person corrects it, propose the rewrite** — again outside a block, again in a [Confirm] frame. Their answer to *this* screen is what gets written, so it has to carry the exact line. The question and the choices are `render_gate_screen.py --screen scope-item-rewrite --run <run> --item <the item>`, whose first line says the file has not been touched yet.
3. **Write, once confirmed.**
4. **Tell the write in one line, at the head of the next screen you put up.** Build the line, do not compose it:

       render_scope.py --line --scope <distribution-scope.yaml>
                       --item usage.coupling --names <scope skill's screen-names.md>

   Put the line it prints, unchanged, under the label of the next screen -- the next item's [Confirm] frame, a choice screen, or, after the last item, the [Approve] screen of the whole declaration -- and go straight on: the write is not a screen of its own and does not wait for the reader's word. The line names the item and the lines it holds in the file, and nothing else; the exit hook keeps the lines themselves and the file's content hash in the run's `scope-writes/`.

**Step 4 happens even when nothing was corrected.** Confirming a candidate as it
stands is still the act of confirming, and a line that tells it is what lets the
exit hook hold the file against what the person was shown.

**The six usage values are asked on choice screens instead**, after the build
steps are confirmed. The screens ask whether copies are distributed
(`where-copies-go`), how it is used in what is provided (`how-used`), and
whether the source was changed (`upstream-changed`). `how-other-oss-uses`
follows `how-used` when its answer leads there. Each screen is
one decision, and choosing on it is the confirmation. The words and the table
that turns an answer into values are the scope skill's
`references/usage-choices.json`; nothing on these screens is yours to write,
and no value is yours to choose. The gate's opening [For information] screen
carries, as printed, the lines `render_scope.py --screen opening --choices
<usage-choices.json>` prints: what "None of these fits" and "I don't know" lead
to is said there once, so that each answer on the screens stays one line.

Per screen, four steps:

1. **Print the screen**, in a [Reply needed] frame, unchanged:

       render_scope.py --screen <screen key> --choices <usage-choices.json>
                       [--scope <the staged distribution-scope.yaml>]

   `--scope` is needed for `upstream-changed`, whose last line names the
   candidate from the confirmed build steps.
2. **Turn the reply into what to write**, with the numbers the person gave:

       scope_usage.py --choices <usage-choices.json> --screen <screen key>
                      --numbers <the reply, e.g. 1,4>
                      --answers <the staged distribution-scope.yaml>

   Write the `usage-answers` line and each value under `usage` exactly as it
   prints them, keeping each item's comment lines from the template. Exit 1
   means the reply is not one the screen takes (a lone choice with another, two
   numbers where one is taken): say which, and put the same screen up again.
3. **Tell the write in one line** for the answer, at the head of the next
   screen you put up, as in step 4 above:

       render_scope.py --line --scope <distribution-scope.yaml>
                       --answer <screen key> --choices <usage-choices.json>
                       --names <scope skill's screen-names.md>

   The line names the answer and every value it led to, with the lines each
   holds: this line is the only place those values reach the screen.

4. **Follow what step 2 printed last.** "next: the screen ..." names the
   follow-up screen, which comes next. "asked item by item: ..." lists the items
   "None of these fits" sends to the one-item-at-a-time steps above; each is a
   decision of its own.

**Last, the approval of the whole declaration**, once every item and every
usage screen is confirmed: an [Approve] frame ending with the block
`render_gate_screen.py --screen scope-approve` prints. It is recorded under
the approver confirmed when the gate opened (The approver, above). On 1 the gate is recorded as approved and the run goes on to fetch
the source; on 2 the item the person names goes up again on its own screen,
and this screen comes back after it.

The exit hook accepts the values written from an answer although they were never
on screen themselves, provided the choice screen was, and the values and reasons
are what the table derives from the answers the file holds. A value the answer
does not lead to is held like any line nobody was shown.

**The exit hook holds the turn if any of three is wrong** (`hooks/screen_check.py`
→ `check_screen_vs_scope.py`): if the line is not what the declaration actually
says, if a line the file holds was never put in front of the person earlier in
the session, or if the declaration changed and no line on the turn's screens
tells that write. None is visible to the reader, which is why they are checked
rather than left to discipline. The hook is keyed on the file, not on the
screen: a turn that writes the declaration and tells nothing is sent back,
whatever else it put up.

## Recording what a person said (draft, confirm in a file, then fill)

Three gates keep sentences that stand in the run as **what a person said**:
conclusion (the decision behind each cell, and the gate's own note), assessment
(what the gate confirmed, and each unit's disposition), verification (each check
the person settled, and the points they acknowledge in signing). Those sentences
are the person's, not yours, and stage 1 scope's order --
propose, confirm, then write -- does not transfer as it stands: its artifact is a
file the person edits, and these three are records you assemble.

**So the sentences move out into a file the person edits**. You draft
it in the run's draft place, they edit it there, and once they have confirmed it
`place_in_run.py` puts it in the run, where it is kept:

    drafted and edited                        kept (what the artifacts point at)
    <run>/.side/conclusion-wording.yaml       <run>/overrides/conclusion-wording.yaml
    <run>/.side/assessment-wording.yaml       <run>/overrides/assessment-wording.yaml
                                              (the gate's notes and dispositions)
    <run>/.side/verification-wording.yaml     <run>/overrides/verification-wording.yaml
                                              (the checks and the signature's points)

Stage 9 report keeps the reasons for the rows the person changed the same way
(`.side/report-wording.yaml` to `overrides/report-wording.yaml`; that skill's
SKILL.md, Gate), and takes the same five steps and the same screens.

You write the draft and never the kept file: the places the run keeps are written
by the set's scripts, and the entry hook stops a write into
`overrides/`.

Per gate, that is five steps:

1. **Draft it into the draft file.** Give each sentence a name, and write the sentence
   under `|-` (a name they will not have to read twice, and no trailing blank
   line). Drafting is yours -- asking someone to write record-bound wording from
   nothing stalls them, which is why the draft exists. Take the shape from the
   skill's `references/<stage>-wording.example.yaml`, comments and all: the
   comments are what tells the reader that saving unchanged is a confirmation
   recorded as the run's draft, and that renaming a wording breaks what points
   at it.

   **Do not write the state of a place the run is still filling**. Such
   a sentence is true when it is drafted and false when it is confirmed, and it is
   the person's name that stands beside it. A signature point that reads
   "screens/ holds three files, for seq 3, 5 and 6, and nothing after" turns false
   the moment another screen is recorded, and `verdict-record.json` then gives a
   different `screens.recorded`. Three places grow at every stage until the run
   closes -- `screens/`, the ledger and `checks/` -- so the size of one of them,
   or what it does and does not hold, is a fact about how far the run has got.
   Naming one file inside them is not: `checks/declared-vs-built.json`
   points at something that does not move.

   Facts from outside the run are what these sentences are best used for -- a line
   number in the upstream FAQ, how many terms a sweep used, why an item is left
   open. Where a value a field already carries is worth stating, point at the
   field. That part is guidance rather than the rule: a stage-7 gate note can
   carry counts the run's fields hold (file cells, those in a distribution unit,
   those approved as a group, and the bands they come from) without any of them
   being overtaken -- what they describe is settled at that gate.
   The judgement is yours, not theirs: the person confirming has no way to know
   which fields the run holds.

   Two checks hold the rule, and neither judges the sentence.

       check_wording_vs_growing_places.py --wording <the draft>

   right after this step: it reads the draft and names any wording that talks
   about one of the three places.

       check_wording_vs_obligations.py --wording <the draft> --unsaid-only

   also right after this step, for a different rule. The draft is the run's
   own words under the person's name, so it does not say what this tool does
   not decide either ("What this tool does not decide", above). Those are
   asking for compliance, vouching for the software provided, a legal conclusion
   (a count of words read as what the license grants among them), and who bears
   responsibility. The check reads each wording whole, because a draft wraps its sentences across lines.
   In a draft it also looks for one kind more: a sentence that has the approver
   confirm, verify or check a thing ("Confirmed the shipped set ..."). What they
   did at the gate is read the screens and approve, so say that, and say what
   the run did as the run's ("The approver was shown ..., as the run resolved
   them"). A sentence the person gave you in those words is theirs: leave it,
   and name that wording outside the block as for any sentence they gave.
   If it names a sentence, rewrite that sentence before step 2; it is still
   yours, nobody has confirmed it.

       check_run_moved_since_wording.py --run <run> --stage <stage> --snapshot

   also right after this step, and again without `--snapshot` before step 3.
   This one does not read the sentences at all -- it compares the run's file list
   at the two moments -- so it reaches what wording cannot show: a sentence
   describing such a place without naming it, and a value taken from a file that
   was not written yet. Both can occur at the gates that keep wording: a stage-10
   sentence such as "the gates for stages 8 assessment, 9 report and 10 verification put nothing on that record" can refer
   back to the sentence before it and name nothing, and a stage-7 draft can quote
   a count from `conclusion-result.json` before that file exists. If it fires
   before step 3, do not place it or fill: say what moved, say which sentences rest on it,
   and ask again: the sentence is theirs so you cannot correct it,
   and neither the placing nor the fill has happened, so there is somewhere to
   go back to.

   Last, place the draft in the run, before you ask:

       place_in_run.py place --run <run> --dest overrides/<stage>-wording.drafted.yaml
                             --source <run>/.side/<stage>-wording.yaml

   A draft saved unchanged is a confirmation, but the sentence is still yours,
   and the records say so: the fill compares the confirmed file with this one
   and records, for each sentence, whether it is still the run's draft
   (`kept_as_drafted` in the `wording_ref`), and the report carries that. Without
   it, a draft saved unchanged would stand in the records, and in the report, as
   the person's own words. The order is what makes it true: once the person
   has the file open, what is under `.side/` is theirs. If the draft was not
   placed before you asked, the fill refuses; do not place the file they edited
   as the draft. Draft again, place that, and ask again.

   **When the person gave the words, the draft still says they are yours.** A
   person often gives a sentence in the conversation -- an answer typed at an
   earlier screen, a sentence pasted in, or what a sentence is to say -- and you
   type it into the draft. The bytes are then yours, and comparing the two files
   records it as your draft; only the person can say it is theirs. They say it
   on one line of the file they confirm, `my_own_words: [<name>, <name>.<field>]`,
   which the example file carries as a comment. Leave that line a comment in
   the draft: a draft that names a sentence there is you saying the words are
   theirs, and the fill, the block and the closing check refuse it. When you
   typed in a sentence they gave, say so on the screen of step 2, name the
   wording, and say that the line is how the records keep it as their words.
   Do not copy a sentence they gave into the draft in other words without
   saying what you changed (capitals, a dropped word): what they name on that
   line is what you typed, and they are naming it as theirs.
2. **Ask them to open it, change what they want to change, save, and say it is confirmed.** Put the absolute path of the draft (`<run>/.side/<stage>-wording.yaml`) on screen in a [Reply needed] frame, as the block `render_gate_screen.py --screen wording-file --run <run> --stage <stage>` (it reads the path from the run and refuses one not placed yet) prints it (The question and the choices are printed, above). Above that block, in the same frame, put the draft's sentences as the block `render_wording.py --draft <run>/.side/<stage>-wording.yaml --names <scope skill's screen-names.md>` prints it, pasted unchanged (`wording/draft`). The person then reads what they are asked to confirm without opening the file first, and the exit hook holds the block against the file they open. The tool builds it only while that file is still the draft placed in step 1, so put it up before they edit. Once they have changed the file, the sentences in it are theirs, and the write is reported in step 5. When you typed in a sentence they gave, name that wording outside the block (step 1). **At stage 8 assessment, put the obligation data's entry on the same screen when a sentence says what an obligation requires or under which condition** (`render_obligation_entry.py`, the assessment skill's "When a person asks what a condition would require"). The person confirming then has the data's own tree beside the sentence, and a condition the sentence moved is visible where they sign it. No check reads the sentence against the tree -- whether a sentence is borne out is not judged by a machine here. **Saving without a change is a confirmation** -- choosing the draft is a judgement, and nothing about the record needs them to have typed. It does not make the sentence theirs: the records keep a sentence saved unchanged as the run's draft, confirmed by them, unless they named it on the `my_own_words` line, and the screen after the write says which (step 5). Do not paraphrase what they typed back at them, and do not offer to write it for them.
3. **Put the confirmed file in the run** with the tool, once
   `check_run_moved_since_wording.py` (without `--snapshot`) has passed:

       place_in_run.py place --run <run> --dest overrides/<stage>-wording.yaml
                             --source <run>/.side/<stage>-wording.yaml

   It copies the bytes they saved and registers them in the index. If they
   change the draft after this, place it again: the version already placed
   moves to `.history/` (`--seq` names the gate's ledger entry when the tool
   cannot derive it).
4. **Fill the artifact with the tool, never by hand.**

       apply_wording.py --wording <run>/overrides/<stage>-wording.yaml --run <run>
                        --in <run>/.staging/<artifact>.json --out <same path>

   The artifact names the wording it wants (`note_wording`, `comment_wording`,
   `item_wording`) and the tool puts the sentence in, byte for byte, with the
   `wording_ref` the schemas define. The reference lists the sentences that are
   still the run's draft (`kept_as_drafted`), from comparing the file with the
   draft placed in step 1. It also lists those the person named on the `my_own_words`
   line (`given_by_person`). The tool refuses when that draft is not in the run, or
   when the draft carries that line. **It refuses a field you have already filled
   with text**: the sentence comes from the wording file, not from the field. It also prints the
   sentences this artifact did not ask for. One file can serve two artifacts:
   stage 10 verification's carries the checks and the signature's acknowledged points. So
   whether a confirmed sentence reached anything at all is not asked here, but when the run
   closes (invariant I15). Of the acknowledged points it is asked when
   `build_attestation.py` writes the signature record. A confirmation that reaches nothing was
   thrown away, and the person cannot see that it was.
5. **Report the write inside a block**, in a [For information] frame. Build it, do not compose it:

       render_wording.py --wording <run>/overrides/<stage>-wording.yaml
                         --name <the wording's name>
                         --names <scope skill's screen-names.md>

   Paste the output unchanged. One block id serves all three gates
   (`wording/confirmed`), because all three are checked the same way. The block
   says whose each sentence is ("Written by"): the run's draft, saved unchanged,
   the person's own words typed in by the run, or the person's -- the same answer
   the record holds.

**Step 5 happens even when nothing was changed**, for the same reason it does at
stage 1 scope: confirming a draft as it stands is still confirming, and skipping the
report would leave part of the record with nothing to check it against later.

**Put the confirmed file in the gate's `displayed.evidence`** when you record the
ledger entry (path + content hash). That is what says, in the run itself, which
file the person had in front of them.

**The exit hook holds the turn if the block is not what the file says**
(`hooks/screen_check.py` → `check_screen_vs_wording.py`). The closing
consistency check holds the artifacts against the file when the run ends
(invariant I15). A sentence reworded after the tool put it in fails there. So
does a reference whose `kept_as_drafted` or `given_by_person` is not what
comparing the file with the run's draft, and reading its `my_own_words` line,
gives. What neither can see is whether they read the draft; that
limit stays, and it is the same one the screen record has. The records say whose
sentence it is, not whether it was read.

## The final verification gate

The orchestrator renders `verification-result.json` into a human gate in the
signer's words:

- action headings with plain labels — [Reply needed][Action needed][Confirm only][For information] — plus a number, the status, and plain ASCII (no raw JSON for the reader).
- **Sign-off substance first**: show what is being signed right after the
  scope confirmation, before any consistency-check listing. What is signed is
  (1) the concluded license per distribution unit (one table even when there
  are several units), (2) the authors (copyright notices) and (3) the
  attribution files that realize (1) and (2). The attribution files come with
  their provenance (real paths + content hashes).
  Consistency checks and items given for information only come after. (1), (3)
  and the count of (2) are on the signing screen `render_signing_screen.py`
  prints, each with the gate that approved it. **What an earlier gate showed is
  not put up again**. The person has seen it already, and the final gate's
  screens are kept for what no earlier gate showed. The authors' names were on
  the gate of stage 9 report, and the lines that read like an instruction were
  on the gate of stage 7 conclusion. **Nothing is put up for the person to
  compare by hand**: what a tool can compare, the tool compares in full (every
  notice against the lines it was copied from, `notices/as-in-source`). A fault
  there stops the run rather than asking the signer. The order of the gate's screens, one per
  reply, is in stage 10 verification's SKILL.md (Gate).
- For facts confirmed at an earlier gate, say where — in the reader's words
  (e.g. "approved at the license-conclusion review") — so the signer does not
  re-verify everything at the end. Use one term per object throughout, avoid
  translationese and ad-hoc coinages, and keep internal vocabulary (reason
  codes, schema field names, step numbers, and cell-state values such as
  `decided` / `pending` / `proposed`) off the screen -- say "the script settled
  this cleanly" in plain words, never the raw state name; developer-facing
  observations go to a separate dev note, never into the gate. **Stage names
  (scope, scan, trace, conclusion, assessment, verification) are fine** — they
  are official vocabulary the skill's users know; don't paraphrase them away.
- Present the big picture first, then walk the open items **one at a time**
  (Putting a gate on screen, above).
  For each point, lead with a one-line gist, then the evidence (excerpt around the
  spot, real path, content hash), and offer the ability explicitly ("I can pull
  the exact passage here") so the reader knows they can ask instead of opening
  files themselves.
- **This gate's screens are framed and labelled like any other gate's, and this is the one where that is most easily missed.** A final gate can produce no layer-② frame at all and never once use [Approve] even when the earlier manual-approval gates framed every presentation, and then **the heaviest approval in the pipeline is taken unframed.** So, concretely: the sign-off substance goes up inside [Confirm] frames, the screen that asks for the signature is a [Approve] frame, and the frame characters are actually on screen — an unframed final gate is a defect in the gate, not a matter of taste.
- **Close the gate by saying it is closed.** After the signature (or after recording that there is none), put up one [For information] screen stating what was decided, where the attestation or verdict record landed (full absolute path + content hash), and that the run is over. Without it the approver has to ask "is that the end?", because the session simply stops producing screens. A gate that goes quiet has not told anyone it finished. Its label is [For information | Run closed], and its values are the block `render_run_closed.py` builds (`verification/closed`), pasted unchanged like any other. The lines around the block are prescribed rather than composed. The block and those lines are both **step 7 of stage 10 verification's recording order** (that SKILL.md, Recording). Put it up framed: a closing summary put up unframed is not recognised by the hook as a screen, and the run's own record then holds no trace of the screen most of its readers see. The closing check finds this screen by its block id, not by its label, which many of a run's screens carry. **A signature that leaves files not yet deliverable does not end the run**. The screens after it say the signature is done and the run stays open, then what to do once a fixed version is out. The first carries the block `verification/signed-open` (`render_signing.py`), and `render_signing_screen.py` prints both. The closing screen goes up only when the run is signed again over a new result or the person closes it (the same step 7; `render_run_closed.py` refuses while files are withheld).
- **Never ask the reader to author record-bound wording from nothing.** When a
  human-only confirmation needs a recorded statement, draft the statement from
  already-confirmed facts. **An answer to a question whose answers are fixed is
  not drafted at all**: the tool writes its sentence from what was shown and the
  answer chosen (the declaration's five values; stage 10 verification's SKILL.md).
  No gate here asks the person to confirm how the software is provided (What this
  tool does not say, above).
  "Reply and I'll record it verbatim" stalls the reader (no format, no
  granularity to hold on to). **The confirmation is not an "ok" in the
  conversation, though**: the draft goes into the file they edit, and what reaches
  the record is what they saved (Recording what a person said, above).
  The same holds for the points they acknowledge in signing.
- The orchestrator **holds the gate**: while any open item remains, no
  attestation is produced. There is no bulk approval.
- **However the gate ends, write one dated verdict record**
  (`verdict-record.json`): the run, the verification result hash and gate, the
  verdict (`signed` / `not-signed`), who decided, when, and — when unsigned —
  every check that held the gate with its grounds (path + content hash), so the
  record can be re-read later, once the cause has been fixed and the same
  compliance run is made again. Verification's `scripts/build_verdict_record.py`
  assembles it: the held items are derived from `verification-result.json`, while
  the verdict, the name and the timestamp arrive as inputs. Without it, the
  only mark of a run that stopped here would be a **missing** attestation, and an
  absence cannot say whether the answer was no, whether the run never reached the
  gate, or whether the file was lost. Deciding is what triggers the
  record: when nothing holds the gate and the person is simply not signing today,
  the gate is still being held and no verdict record is written yet — the tool
  refuses that combination rather than record a decision nobody made.
- On sign-off, **also** write one named, dated **attestation record**
  (`attestation-record.json`): the run, the deliverable paths + content hashes,
  the acknowledged points, the verification result hash, the signer, the
  timestamp. It records that the named person signed off what the run produced;
  whether that meets the licenses is the signer's judgement, not this tool's
  finding. The assurance
  level is derived from the verification state (not chosen by the signer) and the
  internal words (complete / limited) are not shown. v1 is a named, dated record,
  not a cryptographic signature — do not overstate it. Who may sign is governed by
  `local-policy`. The verdict record then points at it by path + content hash and
  carries no open items. The attestation is never widened to cover a run that
  could not be signed: its name is the claim that it was.
- After a re-run, surface what changed since last time before anything else.
  Auto-reapplication of past decisions (same id + same grounds hash) applies to
  re-runs of the same run only. A run that goes on under a fixed version the
  person installed is the same run, so this applies to it;
  signing it again writes a new attestation and verdict record, and the earlier
  ones are kept under `.history/` (finalize archives what it supersedes). **On a fresh run (a new run, not a re-run of this one),
  never ask "same as last time, ok?"** — build each proposal independently from
  this run's evidence (itemize: what was detected → adopted/rejected with the
  reason → the proposed conclusion).

**When the deterministic verdict stays blocked.** Stage 10 verification fails closed on a blocked
check -- record the stop and put up its screen first (Say where the run stopped, below) -- and the two ways out of that state are fixed, so present them as the two
they are rather than composing a fresh pair each run (the section above: a
settled presentation is not a question). Say, in the reader's words and without
the internal verdict name on screen:

- **(1) Fix the cause and re-run forward from the stage that made it.** For a
  cause that is the tool's output, the fix is a fixed version the person installs,
  and the same run goes on from the stage the stop names (Say where the run
  stopped, below): the decisions already given are applied
  again and shown at their gates rather than asked from nothing. What it buys is a
  run that reaches a signature.
- **(2) Close this run without signing, and keep it as the record.** No
  signature is produced; what it buys is a record that the final gate stopped
  where it should have, and one session rather than several.

Both are legitimate and the choice **is** the person's — it rests on how much
the signature is needed now, which the canon cannot supply. The choice is made
against the actual obstruction rather than in the abstract: the stop's screens
already say, per blocking check, what was found with its evidence and why it
stops the run, and for the tool's output what happens once a fixed version is
installed and what "close it" does (Say where the run stopped). So put
those up and compose no further screen with the pair; what follows is what each
answer records.

Recording choice (2): the ledger entry takes `decision: blocked`, the approver's
name in `gate.by`, and `resolutions` for **only** the items actually disposed of
— an open item stays open, and the derived unresolved list is what says so. Do
not invent a disposition to make the entry look tidy. Then write the verdict
record with `--verdict not-signed`, so the run states its own outcome instead of
leaving the next reader to infer it from a file that is not there.

## Say where the run stopped (any stage)

**When a check stops the run, record the stop before you say anything, and put the screen up from the record.** A check stops the run when it finds something that must not reach a person or a recipient. Such checks are stage 10 verification's blocking checks, and the same checks run again at the end of the stage that made what they look at (stage 4 trace and stage 9 report, through `check_run_consistency.py --stage`). They also include the declaration-versus-build comparison at the end of stage 4 trace, the SPDX id check over a stage's own output, and the names check in stage 2 source and stage 4 trace. **A call that ended a way the run cannot go past stops it too**. One such call is a script that fell over and ended with 70. (One that ended with 2 wrote nothing and is called again: orchestrator SKILL.md, Helper scripts.) The others are `containers/run.sh` refusing on the machine's account (69), and `preflight.py` refusing the image (2 or 3). They also include `render_signing_screen.py` refusing to build its screen (1), and `validate.py` refusing a record a stage's tool wrote (1). Which endings those are is the tool's (`stop_causes.failed_call_key`), not yours, and the exit hook holds a turn in which one ended unrecorded or with none of its screens up. The tools write their own endings (`scripts/failed_call_lines.py`), so the hook sees such a call however it was joined to other commands, and holds every turn until a stop is recorded for it. A stopping check that found something is held the same way. `check_run_consistency.py` ending with 1, `check_declared_vs_built.py` with 3 and `check_spdx_ids.py` with 3 (`stop_causes.STOPPING_CHECK_ENDINGS`) are held until a stop recorded from that check's report covers them. So the screen a person sees after such a finding is the tool's, never one you wrote around it. A stop that leaves nothing in the run lets the screen name a cause the orchestrator guessed, and the next session opens on a manifest that looks like a stage half-way through.

1. **Record**: `scripts/run_stop.py record --run <run-dir> --after <the stage that ran the check> (--verification <run>/verification-result.json | --consistency <the stage-end report of check_run_consistency.py> | --declared-vs-built <the comparison's report> | --spdx-ids <check_spdx_ids.py's report over the stage's output> | --names | --failed-call --tool <the script, or containers/run.sh for its own 69> --exit <the call's exit code> [--target <the record validate.py checked>])`. `--failed-call` takes the call as it ended, so record it before calling the tool again. `--names` reads the record `check_names.py` left for the stage named by `--after`, and writes no name into the entry. It appends one entry per blocking check to the manifest's `stops`, with the cause the tool holds for that check (`stop_causes.py`: the tool's output, the machine or a place the run fetches from, a value the person entered, or the declaration). **Never say the cause yourself.** Exit 3 means a check the tool does not know the cause of: say so as [For information], write it to the run's notes file, and put up the screen without the block -- a block with a guessed cause is the failure this rule removes.
2. **Render the screens**: `scripts/render_stop_screen.py --run <run-dir> --stop <n>` for each entry `record` printed. It prints the stop's screens in English, one subject each (One subject per screen, above). The first is a [For information] screen. It says first that nothing the person decided is lost, naming every gate they approved. Then it says whose fault it is, what was found with the real paths, why that stops the run, and the block (`render_run_stopped.py`'s, unchanged; its words are in [screen-names.md](screen-names.md)). Next, for the declaration, comes an [Action needed] screen with the two fixes to choose from, and for the machine, one with how to fix it and go on. For the tool's output, a [For information] screen says what to do once a fixed version is out. It gives where fixed versions are listed, the resume text in a paste frame, what happens to the person's decisions, and what "close it" does. A stop that ends the run is one [Action needed] screen. No screen of a stop asks for a report, and neither do you (a person whose run stopped cannot finish it whether they report or not, and the repository's contributing guide already says how to report). Only when the person asks how to report, or where to tell someone, put up the one screen `scripts/render_stop_screen.py --run <run-dir> --stop <n> --report` prints: where to report and the lines to paste. It refuses a stop whose cause is not the tool's output; say then that the tool did nothing wrong there, as [For information]. **Write none of these sentences yourself**: they are in [stop-sentences.md](stop-sentences.md), one set per check, and the tool fills them from the stop's record. Exit 1 means it could not fill one -- a moved file, or a value the stop does not have: say that as [For information] rather than writing the sentence. **One set of screens per stop**: two checks that stopped the run at once differ in who is at fault and in what fixes them. When there is more than one, open with a screen that gives the number and which checks.
3. **Put the screens up as printed**, one per reply, in the order printed, the next after the reader's word (One subject per screen, above). Say every paragraph in the person's language, in the order printed, adding none and dropping none, and keep the paths, hashes, numbers, the version and the stage names exactly as printed. Paste the block, and what is inside each paste frame, unchanged: the resume text goes into a new session and, when the person asked how to report, the report lines go to the people who maintain the tool; both are read as written. The words to translate are only the sentences and the frame's markers.

**On resuming any run, read the stops first**: `scripts/run_stop.py status --run <run-dir>`, before `manifest.py status` and before anything else runs. It lists the files a signature left not yet deliverable (`event: withheld`) too: those keep a signed run open for a fixed version. Exit 4 = a stop still holds (the installed version is the one that stopped, or the declaration has not been changed). Then put the same screens up again from the record and run nothing; for withheld files, that is the signed-open screen (stage 10 verification's SKILL.md, Recording, step 7). Exit 5 = every open stop can go on; each names the stage to re-run from, or says `kept_as_made: true`. That is a failed call's stop whose stage was finished after the call failed. What the stage made passed every check a record passes before it is kept, so nothing is made again. The run goes on from where it stopped. Before re-running, put up for each such stop the one screen `scripts/render_stop_screen.py --run <run-dir> --stop <n> --going-on` prints, as printed, and wait for the reader's word. It carries the block, whose state row now says the fixed version (or the changed declaration) is in and which stage the run re-runs from. The row is read the same way `status` reads it. Some stops' blocks said the decisions kept are decided when a fixed version is installed (a broken invariant that did not say which stage made the fault). Such a stop learns that stage only now, and the block names those decisions. Under the block it says which decisions are kept and the first gate the re-run puts up. It says nothing about the stages after that gate: whether they are made again is the freshness key's to decide when the run gets there. **Write no notice of the re-run yourself** -- a notice you write can promise that a later stage is re-made when the freshness key then keeps it. Re-run from there, and once the check that stopped the run passes, `run_stop.py resolve --run <run-dir> --stop <n> --how re-run`. For a stop kept as made there is nothing to re-run: the call that stopped it went through when it was made again, so resolve it the same way once the reader's word comes, then go on. When the person says to close the run instead, `--how closed`. Withheld files are not settled here: re-running from the stage that made them leads back to stage 10's signing gate, and the verdict given there settles them (`run_stop.py withhold`, that SKILL.md's Recording, step 6b).

**What "a fixed version" means here.** The tool compares the content hash of the skill that made what the check saw, now, with the one it recorded at the stop. For a stop that names no such stage it compares every stage's skill up to the one the run stopped after, and re-runs from the earliest that changed. A version whose only change is outside that skill (the schemas, `glossary.md`, this skill's `references/`) reads as the same version, which is the same answer the freshness key gives (it folds each stage's skill into that stage's key, nothing more).
