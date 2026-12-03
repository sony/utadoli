<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Explained runs

Unchanged by this mode: `gates.md` (gate presentation) and `delegation.md` (stage delegation) -- this reference layers a presentation mode on top of them and alters neither.

## What this is, and what it is not

An **explained run** is the same run, narrated: the orchestrator explains what
it is doing while doing it, so a developer or auditor can follow the automatic
stretch between the manual-approval gates ("what happened in there, and did it happen
right?"). It extends the REPORT.md traceability style -- every claim paired
with where to check it -- from the deliverables to the execution itself.

It **adds nothing** to what the run's record proves. The narration is kept with
the other screens, but it leaves no mode marker in the run directory: **a run's
evidentiary power is identical with and without narration**. The record is carried, as always,
by the script machinery -- the manifest's append-only ledger, content hashes,
`based_on` chains, pins, and the determinism of the transforms.

## Tell, and what the run keeps without being asked

The mode covers three things -- tell, keep, check -- and **only the first is a choice.**

- **Tell** -- narrate on screen as the run goes. This is the mode proper, and **the only one the person is asked about**.
- **Keep** -- not a choice. In Claude Code with the plugin installed, the exit hook writes every screen the run puts up into `<run>/screens/`, the narration among them, because what the person was shown is part of the run's record. A run can no more choose not to keep it than it can choose not to keep its ledger.
- **Check** -- not a choice either. The exit hook checks each screen as it writes it, so a run whose screens were recorded has had them checked.

**Checking is not offered as a choice** because a check that can be turned off
lets a run's screens skip `scripts/check_screens.py`. A defect the checker would
catch -- narration produced with no framing at all, in every session -- is then
found only afterwards, if a person reads the transcript.

Turning the mode off still means fewer screens are recorded, because narration
that was never produced cannot be. **The gates' own screens are recorded either
way** (by the exit hook, where it runs): those are put up whether or not the run
is being explained.

What stops a person's "just fix it while you are in there" is the run-scoped bar
in `gates.md`. Not handing the next session a downstream verdict applies to every
run (`gates.md`, with the handoff).

The mode is not a flag or a config entry. In Claude Code with the plugin
installed, the exit hook writes and checks the screens in every run, whether the
mode is on or off.

### Ask it once, as yes or no, when a run opens

**On a new run, the second question of the interview asks it**: the
`startup-explained` screen, whose question and choices
`scripts/render_gate_screen.py --screen startup-explained` prints (orchestrator
SKILL.md section 2). It is a plain yes or no, because tell is the only thing
left to choose. The screen says what is lost without it: **the narration is the
only place the automatic stages say anything to the person at all**. The gates'
screens are recorded either way, but the six stages between stage 1 scope's
approval and stage 7 conclusion's gate put up no screen of their own, so without
narration the person sees nothing of that stretch.

The answer is then carried across sessions exactly as below, so it is asked once
per run and not once per stage.

## Offering the mode

On a new run, the `startup-explained` screen is the offer. At every resume, tell
the user this option exists, in the user's language. The gist:

    The run can also be narrated. At each step I explain what I run, under
    which rule, and what came of it, with things you can check (paths, content
    hashes, ledger seqs). Say so if you want it. You can turn it on or off and
    change the depth at any time, but a step does not stop in the middle, so a
    change takes effect at the next stage boundary. You can also ask for an
    after-the-fact explanation of a finished run whenever you like.

Default is **off**. There is no flag and no config entry: opting in, opting
out, and changing the depth are natural-language requests, honored at any
step boundary mid-run.

**Say when a change takes effect, not just that it can be asked for.** A
stage does not pause in the middle, so a request made while one is running is
honored at the next stage boundary. The offer above says so in the same
breath as the offer itself. Saying only "any time" reads as "interrupt me
now", and the person who tries finds the run unresponsive until the stage
ends: they reach for the opening the canon promised and find it shut. Do **not** repeat the offer at
every stage boundary to compensate: a run would then carry the offer once per
stage. Once at run start, once at each resume, with the timing stated, is
enough.

### Carrying the choice across sessions

A run may span many sessions: one stage per session is the default, and where the
cuts fall is the person's to choose (`gates.md`, session hygiene). Carried that
way, the offer above comes round ten-odd times in a single run; carried straight
through it is made once. With no memory of the answer the
person must opt in again at every resume, and the mode lapses whenever they do
not, so continuation holds only as long as the person restates it each time.
The orchestrator therefore **remembers the
declaration, in the run's side area rather than in its record**:

- **Where**: inside the run, at `<run-dir>/.side/explained-run.json`. It sits
  under a dot-directory the file index never lists, because it is the run's own
  setting rather than a record of what the run did (`run-and-manifest.md`); and
  `.work/` is outside version control, so one person's preference never lands in
  another's checkout. A run has a directory of its own from the moment it opens,
  so the file belongs to one run by sitting in it and does not have to carry the
  run's identity.
- **Shape**: the three declarations, and nothing else.

      {"tell": true, "keep": false, "check": false}

  The file names neither the coordinate nor the run's `created_at`: it sits in
  the run's own directory, which cannot be another run's. Depth is **not**
  stored: it returns to the default (per processing step, above) every session.
  `keep` and `check` are written and read, and ignored -- neither is a choice,
  since keeping and checking the screens are the exit hook's.
- **Read** it at start and at resume, right after the run is opened
  (orchestrator SKILL.md §2). Absent, unreadable, or malformed means the default:
  off. An object with any other set of keys is malformed rather than partly
  read -- a file written by something that knows more than this reference does
  is safest taken as "I do not know what this is", which is off.
- **Write** it whenever the person states a choice: their answer to the offer,
  and any mid-run "start explaining" / "stop explaining". Nothing else writes it,
  and it is not deleted when the run ends -- an after-the-fact explanation may
  still want to look at it. On a **new** run the answer arrives during the
  startup interview, before the run directory exists; hold it and write the file
  as soon as `manifest.py init` has made the directory. On a **resume** the run
  is known first, so read, ask if needed, and write in that order.

Both go through `scripts/explained_run_state.py`, which owns the path arithmetic
and the fallbacks so neither has to be reconstructed from this prose once per
session:

```sh
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/explained_run_state.py read  --run <run-dir>
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/explained_run_state.py write --run <run-dir> \
    --tell on --keep on --check off
```

Each prints one JSON object carrying the three declarations plus `state`, which
says how the answer was reached (`ok`, `absent`, `unreadable`, `malformed`, or
`written`) -- so a fall back to off can be explained rather than merely happen. A
declaration left off the write command is stored as off, so one command always
leaves the file complete. Exit 0 covers every read, fallbacks included; 1 is a
write that could not be completed; 2 is usage, including a run directory that is
not there. Where this prose and the script disagree, the script is what runs.

This is **state the orchestrator keeps, not a switch the user sets**. The
mode has no flag or config entry -- no user-facing switch declared ahead of
time: the choice is made in natural language, and this file only records the
answer.

**Same run, continued: say it in one line and carry on.** When `state` is `ok`,
do not re-ask. Open the reply with one information-sharing line naming what stays
on, and continue. The gist, in the person's language:

    As you chose earlier, I will keep narrating. Tell me if you want to change
    that.

Re-asking at every one of a dozen boundaries is itself the cost this avoids: the
person would answer the same question ten-odd times to keep a mode they already
chose for this run.

**Anything else asks.** Any `state` other than `ok` -- no file yet, or one that
cannot be read -- means the generic offer above, not a confirmation. Never
resume narrating unasked: narration is long, so someone who has stopped wanting
it would have to read past it in order to stop it. **There is no second way to reach the offer**: a run opens in a
directory of its own and the file sits inside it, so the file cannot
belong to an earlier run at the same coordinate, and no identity comparison is
needed to catch that case.

## The common rule (both forms)

**Every sentence of an explanation points at something the reader can
check**: a real path, a `content_hash`, a ledger `seq`, a gate record, or the
section of a skill / reference / schema that mandates the behavior. No claim
without its check. Where a step is the orchestrator's own judgment, say so
and point at the rule it followed ("per `references/gates.md`, carrying this
exception forward").

**A claim about a past exchange is not checkable, so do not write one.** "The approver came from the person at the interview, and not from an environment variable or a past record" points at nothing in the run: no later reader can tell from the log whether that exchange happened. Such a sentence can be logged when the exchange never took place, and the gate that follows then repeats it to the person, who approves it. What *is* checkable is where the value sits -- `manifest.json`'s `run.approver`, or `gate.by` on a named ledger `seq` -- so write that. When the provenance of a value genuinely matters and the run cannot show it, the honest form names the gap rather than filling it: "This value is in `run.approver`. Who said it is not kept in the run's record."

The audience is developers and auditors, so internal vocabulary -- stage
names, file names, schema fields, `seq` numbers -- is **correct
here**, the reverse of the user-facing gate rule.

The reader is a competent engineer or auditor who knows the general domain
(licenses, builds, hashing, SPDX) but has not read this skill's files.
So internal vocabulary is still written precisely (a checkable
claim needs the real `seq`, `content_hash`, schema field, path), but a term or
step specific to this skill is glossed briefly on first use (see "Gloss
skill-specific machinery on first use"). Genuinely standard terms (SHA-256,
gcc, SPDX, ScanCode, JSON) are never glossed -- doing so is noise.

The skill's own vocabulary is welcome; the narrator's habitual shorthand is not -- say it in plain language ("the version fixed in advance", not "the pin"; "the starting point", not "the anchor"). The gate texts themselves are never blended with narration: when a gate comes up, present it exactly as `gates.md` prescribes; narration goes before and after the gate, never inside it.

## Telling narration apart from the dialogue

Narration must be visually separable from the orchestrator's ordinary dialogue
-- progress notes, questions, and the gate texts. Both forms follow one
convention:

- **Delimit every narrated beat with a horizontal rule line above and below it, plus a bold label line -- do NOT use a markdown blockquote (`>`).** A blockquote's background fill repaints unreliably in some terminals (observed in TeraTerm): characters stay unreadable until a resize forces a repaint. Instead write a rule line (a run of `+`), then the bold label on its own line, then the beat's sentences as plain lines, then a closing rule line. The rule and the bold label separate narration from ordinary dialogue with no spanning background color, so it renders reliably. The label ends with the beat -- `Before` for the *before* beat, `After` for the *after* beat of a live-narration unit (form 1), `Retrospective` for a form-2 after-the-fact explanation -- and carries the stage and the sub-step before it (full form under "the label carries the stage ... and the in-stage progress", below). Example:

  ```
  ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
  **[Explanation | Stage 6/10 aggregation | Step 3/6 delegation | Before]**
  What it does:
  The aggregation transform transform_aggregation.py(#1) runs inside the container.
  Why:
  It regroups the license findings for each file into a summary for each unit you provide.
  Grounds:
  What this stage does is set out in the stage-work section of SKILL.md(#2).
  Inputs:
  (1) Stage 5's result interpretation-result.json(#3) (content hash sha256:a0ef083b…).
  (2) The dispatcher's result dispatcher-result.json(#4) (content hash sha256:ad49fcd0…).
  Checks:
  (1) The two inputs are hashed again on the spot and match the content hashes above.
  (2) The output fits the shape of the schema aggregation-result(#5).
  If it passes:
  It is established that this stage's output was made from the declared inputs only.
  References:
  #1: <plugin>/skills/utadoli-aggregation/scripts/transform_aggregation.py
  #2: <plugin>/skills/utadoli-aggregation/SKILL.md
  #3: <root>/.work/runs/zlib.net/zlib/1.3/default/20260818-102231/stages/interpretation-result.json
  #4: <root>/.work/runs/zlib.net/zlib/1.3/default/20260818-102231/stages/dispatcher-result.json
  #5: <plugin>/schemas/v1/aggregation-result.json
  ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

  $ python3 transform_aggregation.py --interpretation interpretation-result.json --dispatcher dispatcher-result.json --out .staging/stages/aggregation-result.json
  (exit 0)

  ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
  **[Explanation | Stage 6/10 aggregation | Step 3/6 delegation | After]**
  Outputs:
  aggregation-result.json(#1) (content hash sha256:e7fb4232…, 28622 bytes, ledger seq9).
  Effect:
  The license of libz.so.1, the unit you provide, came together as Zlib, and the package as a whole was reduced to 11 expressions.
  What it shows:
  The output was made by a script from the recorded inputs, not written by the LLM.
  References:
  #1: <root>/.work/runs/zlib.net/zlib/1.3/default/20260818-102231/stages/aggregation-result.json
  ++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
  ```

  `<root>` above stands for the absolute path of the tree the run happens in.
  On screen it is written out in full: the rule is a complete absolute path,
  never elided, and the placeholder is only so this example does not carry one
  person's directory layout.
- **The frame is not decoration, and a beat without it is not a beat.** Before
  sending a narrated beat, check that the two rule lines and the bold label are
  actually there. If they are not, the mode has lapsed for that beat -- put them
  back before sending, do not send the sentences bare. Check it before every
  beat, because the frame is the only thing that separates narration from
  ordinary dialogue, and it is the first thing that goes when the session gets
  long: a run can carry every narrated
  sentence faithfully and not one framing character, across all its sessions.
  Losing the frame is not a
  cosmetic loss. A reader who cannot tell narration from dialogue cannot tell
  what they are being asked to act on, which is the same failure the gate-side
  rules guard against (`gates.md`, Putting a gate on screen).
- **The screens are recorded as they were displayed, and the exit hook does the recording**. The orchestrator does not copy beats into a log or rewrite the `References:` legend in another form: the hook writes what the harness handed it, unchanged, and resolves the legend itself (below). **A record that is allowed to differ from the screen cannot show frames going missing** -- its silence about frames means nothing -- and even a record in the same form as the screen can be faithful while the screen went unframed, as long as the same narrator writes both. **Because the screen itself is recorded**, there is no second rendering to diverge from, so `check_screens.py`'s frame checks (`S2`, `S3`, and `G1` over the whole run) run against what was actually put up.
- **The *run* beat** -- the actual `scripts/…` command lines and their exit lines -- is the tool invocation itself, shown between the `Before` and `After` blocks; it needs no separate label.
- **Ordinary dialogue stays in plain body text** and never goes inside a narration block: the run-level summaries, the one-at-a-time OK/NG prompts, and the [For information] / [Checkpoint] items the orchestrator already uses.
- **Reference files by a short marker in the body, resolved in a per-block legend.** A full absolute path inline makes a beat unreadable. Instead write the file as `basename(#n)` in the body, and put a `References:` legend as the last item inside the same [Explanation] frame, one line per marker (`#n: <full absolute path>`). The number restarts at #1 in each [Explanation] block, so a block is self-contained. **A file already shown in an earlier block is listed again -- with its full absolute path -- in every later block that references it; never drop a marker's path because it "appeared before" (no "omitted, shown above").** "Self-contained" means exactly this: each block's `References:` legend resolves every marker that block uses, with no dependence on scrolling back to an earlier block. A run spans several sessions, and even within one session a later block can sit far from the first mention, so an earlier block's legend is not reachable in practice -- repeating the full path in every block is the point, not redundancy. The `content_hash` and the `seq` just appended to the `ledger` stay inline in the body next to the marker; the legend carries only the path. Either way the reader can open the real file; the path sits at the block's foot instead of inline. The run beat (the command line between the `Before` and `After` frames) is outside any frame: show it with basenames and rely on the `Before` block's legend just above. **The legend is also what the script reads**: the exit hook takes each `#n:` line, checks that the path exists, and records the content hash it measures for itself. No parallel `refs:` block with the narrator's own hashes sits beside the legend: two renderings of one reference set would allow a hash that was declared rather than measured.
- **Gate texts are presented per `gates.md`**, never inside a narration block.
- **Narrate at the processing-step grain, not the stage, and in the dialogue.** The unit is the ledger-visible processing step of Form 1 -- freshness check, preconditions, stage delegation, acceptance checks, finalize, gate (plus environment preparation and run-resolve at the start) -- not the stage as a whole; one stage holds several such units. Put the `Before` and `After` of each unit into the conversation the user is reading, *including* inside the auto-advance-gate stages (source, scan, trace, interpretation, aggregation), where it is tempting to just run the tools. Depth stays elastic (above): coarser (stage boundaries only) or finer on request, but the **default is per processing step**. Running a stage as a stretch of silent tool calls -- or even one lump per stage -- means the mode has lapsed; do not let that happen.
- **A stage the ledger records is a stage that was told, and the hooks hold the run to it.** While `tell` is on, a delegation with no `Before` beat naming its stage -- written since the last delegation came back -- is denied by the entry hook, and a turn that finished a stage with no `After` beat naming it -- written since that stage was delegated -- is sent back once by the exit hook. **Whether a beat is on screen is read from the conversation's record, never from what you say**: once the record shows the hold, the next delegation of that stage with no `Before` written after the hold is denied again, up to three times at one place in the ledger; then it goes ahead and the holds are counted. Saying "the beat is already on screen" without writing it is what the second hold catches. What they read is the label's stage field and its last field, so write the stage there exactly as the label rule below says: two stages delegated together may share one field (`Stage 3/10 scan and Stage 4/10 trace`), and the dispatcher, which has no number, is written `Dispatcher`. After the run, `check_screens.py` (G21) counts the ledger entries left without either beat, and the holds, into `checks/screens.json`; it warns and does not stop the signature. The hooks see stages, not steps: a step left untold inside a stage that was told at all passes them, which is why the default above is still yours to keep.
- **Write each beat in plain, complete sentences.** State one point per sentence, with the connective and the reason in words. Do not pack a beat into telegraphic fragments, chains of clauses run together with separators, or parenthetical shorthand: readability outranks brevity, and a longer beat that reads in one pass is better than a dense one the reader has to decode. This holds *inside* the narrated blocks too -- the audience is a person following along, not a log line. (A narrated beat is not exempt because it is technical.)
- **One sentence per line.** In the narrated blocks, put each sentence on its own line, whatever language the narration is in. A run of sentences packed into one paragraph is hard to follow; a line per sentence makes the beats scannable.
- **Enumerations use list markers, not prose ordinals.** When a beat lists several parallel items -- the checks about to run, the outputs produced -- mark them `(1) (2) (3)` (or `-` bullets), one item per line, instead of threading them as "first ... second ..." prose. The list form is scannable; the prose-ordinal form makes the reader count along. This composes with one-sentence-per-line: each list item is its own line. Keep the lead-in ("There are four checks.") and each item a plain complete sentence.
- **Label every line (or block) with the part it states, from one vocabulary.**
  Each line, or each multi-line block, of a beat opens with a label naming what
  that line is, so the reader knows -- before reading it -- whether it is the
  action, the reason, an input, a result. One vocabulary covers both beats and
  both forms:
  - `Before`: `What it does:` (what the step mechanically does, naming the script), `Why:` (the purpose), `Background:` (context the reader needs; only when needed), `Grounds:` (the section of this skill set that governs the step), `Inputs:` (the input files), `Checks:` (the checks about to run), `If it passes:` (what passing establishes).
  - `After`: `Result:` (what happened / observed values), `Outputs:` (the files produced), `Effect:` (what it buys), `What it shows:` (what the result establishes). The set is defined but open: add a label, in the same `Label:` form, when a line does not fit. Fold synonyms into the canonical label (intent, reason -> `Why:`; expected effect -> `Effect:`; conclusion -> `What it shows:`) so the vocabulary stays small. **The labels are fixed English, whatever language the narration is in**, the same as the frame labels: they are what `check_screens.py` reads (S7), and a label translated into the person's language is a label the check does not see. The sentences under them are in the person's language. Enumerations under a label are one item per line (`(1) (2)`). Before showing a beat, the narrator checks that each line's content matches its label (a `Result:` line states an observed value; a `Why:` line states a purpose), so a reader -- or a rule-based check -- is never misled. The labels are also what lets a reader line up each claim with the `ledger` entry or artifact it points at.
- **Every beat carries its trace anchors, so the display alone is traceable.** A reader must be able to trace from the shown narration what governed the step, what ran, and which files went in and out. Each beat therefore states, always: `Grounds:` (the section of this skill set mandating the step), the script it runs (inside `What it does:`), `Inputs:` (each input file with its `content_hash`), and `Outputs:` (each output file with its `content_hash`, plus the `seq` just appended to the `ledger`). And, where they occur: the computed `inputs_hash` (in a freshness `Result:`), the schema validated against (in `Checks:`), the gate record -- approver, time, resolutions -- (in a manual-approval gate's `After`), and the toolchain versions (at set-toolchain and in a stage's `result-meta`). Making a path absolute when you mention one is not enough: these anchors must appear.
- **A claim of the form "the place to fix this is X" lists X itself among its
  anchors.** If it cannot, it is a hypothesis rather than a claim, and says so.
  Anchors that exist and hash correctly still mislead when they support a
  different proposition: a wrong diagnosis can carry several real anchors,
  every one about how some comparison works, and none about the stage it
  names as the fix site. `check_screens.py` sees that the anchors exist, not
  that they support the sentence, so this one is on the narrator.
- **When the narration is in a language other than English, do not blend English descriptive words into it.** They blur into the genuine English identifiers. Say "the gate that waits for a person" in the person's language, not the internal identifier "manual-approval gate"; say "no problems found", not "clean". Exempt, and only these: real code identifiers (schema field names, stage names as they appear in code, `seq`), tool names (ESSTRA, ScanCode, gcc), paths, and the fixed labels above.
- **Do not coin compressed technical terms; describe plainly.** Not a coinage like "instrumented build" but "a build with the gcc that has ESSTRA built in".
- **Prefer the everyday word over a literal translation (calque).** When the narration is in another language, use the word its readers use for a subdirectory, not a word-for-word translation of "subtree": the literal translation reads as jargon even though it is in the reader's language.
- **Gloss skill-specific machinery on first use.** When a beat first names a term or processing step specific to this skill -- the freshness check, `inputs_hash`, `result-meta`, finalize, the ledger, `based_on`, the acceptance checks, the gate kinds, stage delegation -- add a short "what it is and why it is done" in plain language, so a reader not holding the internals can follow. Gloss once per run, at first appearance; use it bare thereafter (repeating the gloss every time fights brevity). This is one level above the plain-language rules above: those replace a bad word; this keeps the real term and adds its meaning and purpose. Standard-domain terms are exempt (see the reader definition above).
- **These plain-language rules govern the narration as it is spoken.** The
  narration the reader sees in the dialogue is what must read plainly; a word
  barred above -- a coinage, a blended-in English word, a literal translation --
  is barred in every beat. A discipline that is applied only where text is
  written to a file, and allowed to lapse in the live telling, has lapsed.
- **The label carries the stage, the pipeline progress, the sub-step, and the in-stage progress**, so a reader is never left thinking a stage ended when it only finished one sub-step. Write `[Explanation | Stage 5/10 interpretation | Step 5/6 finalize | After]`:
  - `Stage 5/10` -- this stage's number out of the ten pipeline stages (overall progress). **A stage run a second time, to take in what a later stage produced, carries a prime**: after the traced build, source and scan run again as `Stage 2'/10 source (re-run)` and `Stage 3'/10 scan (re-run)`. The prime says "this same stage once more", so the reader is not left counting twelve stages in a ten-stage pipeline, and the number still says where in the ten the run is. **The dispatcher, which runs before interpretation and has no number, writes `Dispatcher` in this field** (`[Explanation | Dispatcher | Step 3/6 delegation | Before]`). Two stages delegated together share the field (`Stage 3/10 scan and Stage 4/10 trace`);
  - `interpretation` -- the stage name;
  - `Step 5/6 finalize` -- the sub-step's position among this stage's processing steps, and its name. **The six are freshness -> preconditions -> delegation -> acceptance -> finalize -> gate**, one for each numbered step of §4 in the orchestrator's SKILL.md (§4's step 7, the session boundary, is not a sub-step: it comes after the stage is over). **The denominator is always 6**, stage 1 scope included: the preconditions sub-step runs there too and simply has no upstream stage to check, so say that rather than skipping it. Skipping shifts every later number by one, so the same sub-step `finalize` ends up labelled `4/6` in one stage and `5/6` in another, and the two cannot both be right. The ledger entry is not a sub-step of its own, because when it is written depends on the gate kind: an auto-advance stage writes it together with the finalize (one call), while a manual-approval stage finalizes, opens the gate, and writes its single ledger entry only after the approval. Number the sub-steps as they occur; a repeated sub-step (a re-run after a fix) keeps its number with a note (e.g. `Step 3/6 delegation (re-run)`);
  - `After` -- the beat (`Before` before the run, `After` after; `Retrospective` for a form-2 explanation). Without the sub-step field, an `After` beat followed by the next sub-step's `Before` reads as if the whole stage had ended and restarted.
- **Name the actor.** The orchestrator is the `utadoli` skill; the one performing it is Claude. On first use write "the orchestrator (the `utadoli` skill; the one running it is me, Claude)", then "the orchestrator" thereafter -- never a bare "I" that could mean either the skill or the model.

## The three display layers

Everything the orchestrator puts on screen falls into one of three layers, each
visually self-classifying so a reader -- and a later rule-based check -- can tell
them apart at a glance:

- **① Narration** -- a frame of `+` rule lines (above and below) with a `**[Explanation | …]**` label, exactly as specified in the section above. This is the explained-run mode's own output.
- **② A presentation for the person** -- a confirmation, an approval request, a screen an answer settles, a screen an answer cannot settle, an information share, a review summary, or the startup interview's approver check (the `Name <email>` confirmed at run start, orchestrator SKILL.md §2). Frame it with `#` rule lines (above and below) and a bold label naming the act: `**[Confirm | …]**` / `**[Approve | …]**` / `**[Reply needed | …]**` / `**[Action needed | …]**` / `**[For information | …]**` / `**[Review | …]**`. Inside the frame put the four parts from "Presenting an output for a person to confirm" (below) -- what to check / where (full absolute path, never elided) / the pass criterion / the single ask -- and, for a gate item, the reason category (why a person is needed; `gates.md`). The `#` rule is what tells it apart from narration at a glance. **The boundary that matters inside layer ② is asking versus telling, not the frame.** [Confirm] and [Approve] ask the person to decide, so they carry only what is theirs to decide -- a license value, a residual risk, what is provided. A defect in this skill's own design is never one of them: settle it and report it as [For information], which is telling (`gates.md`, never put an internal design choice to the person). **[Action needed] is neither**: the run has stopped on something an answer cannot settle, and it stays stopped until the person fixes it -- their declaration or their build recipe, never this skill's own design. [Reply needed] is the other half of that pair: an answer does settle it, and it frames the screen that hands over a file for the person to confirm, and at verification the screen of the five values no file records, before the signature. Pick between the six by what the reader does next (`gates.md`, Putting a gate on screen). Layer ③ is for asides that need no report at all, so a settled design decision does not belong there either -- the person is told, just not asked.
- **③ The orchestrator's own working notes** -- plain body text, no frame: progress asides and thinking-aloud that are neither narration nor a request to the person.

**Inside layer ② sits a fourth kind of rule: a block a script rendered.** Where a screen carries values -- the obligations that fired, a conclusion and its grounds -- the orchestrator does not compose those lines: a script renders them and the block is pasted unchanged, because an LLM composing them can get the substance wrong in ways that reading the sentence does not catch. A block is bounded by `.` rules, and **its opening rule carries the block's id in brackets**, which is what lets a check tell one renderer's block from another's and re-render the right one to compare:

    ........ [obligations/list] ....................................................
    libz.so.1 (Concluded license: Zlib)
    ...
    ................................................................................

The id goes in the opening rule only -- one place, not two -- and nowhere else on
screen, so no internal name lands in a sentence the reader is reading.
Inside a rule it reads as part of the boundary. **Paste the block as it is**: not
one character, not the indentation, not the heading line above the opening rule.
Whatever has to be said about it goes outside the block, and the check compares
the block byte for byte.

**Every rule is 80 columns** -- `+`, `#` and `.` alike. It is the classic width
of a text terminal, which this reader would recognise, and it leaves a rule
readable as a boundary with an id sitting in it. **The
content is not folded to fit.** A block's widest line can run past 80, because
obligation grounds and attributes are printed verbatim in English, and folding them would hide where one
requirement ends and the next begins, which is the reading the block exists to
prevent. So a rule is a boundary marker and not an enclosure, and the same holds
for the `#` rule of a screen: it says where the screen starts and stops, not how
wide its contents are.

**The rule characters are ASCII on purpose.** Box-drawing characters (`─`
U+2500, `═` U+2550) are classed *Ambiguous* in Unicode's East Asian Width data:
wide in East Asian usage, narrow elsewhere (UAX #11). This tool's screens
are often in Chinese, Japanese or Korean, so many of its readers sit on the side where the width changes -- and in such a
terminal the single and double rules can look identical, which would leave
layer ① and layer ② indistinguishable, the one thing the frame exists to
prevent. ASCII is `Na` (narrow) everywhere, so the screens use ASCII rules only.

**Layers ② and ③ apply whether or not the explained-run mode is on.** The
presentation for the person and the unframed working notes are the orchestrator's
normal dialogue discipline; only layer ① (narration, single rule) is specific to
this mode. So the `#`-rule presentation of a gate or an information share is
required in a plain (non-narrated) run too.

### Both frames go missing unless stated, so both are stated as obligations

The two failures have the same shape and are found the same way: by counting the
framing characters in the screen record.

- **Layer ① (narration) can go entirely unframed.** A run can go through every
  session without one frame while the narration itself is produced: the logs
  hold the beats, with their labels and their anchors. What is absent is the frame, which is the only thing that says
  "this is narration". The check-before-sending in the display-convention
  section above is what prevents it.
- **Layer ② can go missing from the final gate specifically.** The earlier manual-approval gates can frame every presentation while stage 10 frames none and uses the [Approve] label not once in the session where the signature is taken, so stage 10 is where both layers can be missing at the same time. The obligation lives on the gate side (`gates.md`, Putting a gate on screen and The final verification gate); what belongs here is the shape: **the screen that takes an approval is a `#` frame labelled [Approve]**. The exit hook records each screen as it was put up, so nothing has to copy the frames anywhere else; what the ledger keeps is `gate.displayed` (`gates.md`, Record what was displayed).

**Counting the characters is the direct measurement.** A run is counted on `+` and `#` in the assistant's own turns, per session. The hook is handed the turn itself and writes it unchanged, so counting the frames in the record is counting them in the session. What stays outside the count is a turn that put up no frame at all -- there is nothing for the hook to recognise as a screen -- so the run-level check comes at that from the other side, by asking whether an approved gate has a [Approve] screen.

The `#`-rule frame for layer ② is only the visual form; its *content* rules
stay `gates.md` (manual-approval gates) and "Presenting an output for a person to confirm"
(below). The layering makes the display classify itself, so only genuine asides
land unframed; and, as with the labeled beats above, it lets a
reader line up each on-screen claim with the `ledger` entry or artifact it
points at. The gate texts themselves are still presented exactly as `gates.md`
prescribes -- layer ② is that presentation, not a paraphrase of it.

The structured labels and the `References:` legend live inside a layer-① block. Layer ② keeps its four-part content; its "where" path may use the same marker+legend device.

## Presenting an output for a person to confirm

An auto-advance gate advances in a production run. When the run is being
reviewed, the presentation is **layer ②** (the `#` rule frame from "The three
display layers" above, not a `+` narration block). That covers a review of an
auto-advance-gate output and any "please confirm this" summary in the dialogue.
The presentation must let the reviewer actually *check*, not just read a list of
counts. One thing to confirm
goes on a screen (`gates.md`, One subject per screen, too); for it, give four
parts, and reduce the whole to **one** decision:

- **What to check** -- a one-line gist of the claim or output to check.
- **Where to look** -- the **full absolute path** (never elided with `…`/`...`, never a bare filename, never a run-relative path), plus the exact spot (line range, or the JSON location) and the content hash where it matters. When the evidence is short, **show the excerpt inline**; otherwise offer to pull it ("I can pull that passage out and show it to you"). A path a reader cannot open is not evidence.
- **What it looks like if it is right** -- what the correct/expected state concretely is (the value, the count, the shape), so "looks right" has a definition.
- **the single ask** -- end with exactly one judgment being requested (proceed?),
  never a batch of decisions on one screen.

For a **structural or negative claim** ("this stage did not select or compose
values", "this file is not in the unit you provide"), **show the structure** the reviewer
would inspect -- the keys actually present, one example entry, or the verified
absence -- rather than asserting it and expecting trust. This composes with the
manual-approval gates in `gates.md` (big picture first, then open items one at a time, offer to pull
each passage). The full-absolute-path requirement is the same rule stated for
narration above; it is repeated here because a review that elides a path with `…`
cannot be acted on.

## Form 1: live narration

The unit of narration is a ledger-visible processing step -- environment
preparation, run resolve, freshness check, preconditions, stage delegation,
acceptance checks, finalize, gate (the ledger entry is written with the finalize
at an auto-advance stage, and after the gate at a manual-approval stage) -- with
three beats per unit:

1. **Before**: what is about to run, and which design rule mandates it (file
   + section, e.g. "per SKILL.md §4 step 1, computing this stage's
   `inputs_hash`").
2. **Run**: the actual invocations, shown as executed (the `scripts/…`
   command lines and their exit lines).
3. **After**: what came into being -- paths, `content_hash`es, the ledger
   `seq` just appended -- and, for deterministic outputs, that same inputs
   would reproduce the same bytes.

Stages run in delegated subagents (`delegation.md`) and **delegation is not
altered by this mode** -- pulling stage work into the orchestrator to make it
visible would make the narrated run a different run. So the narration has two
layers:

- **The orchestrator's own actions** (everything in the list above): narrate
  live and verbatim.
- **Inside a stage subagent**: narrate as *before* (which sections of
  `utadoli-<stage>` govern the work) and *after* (the
  result-meta -- `written`, `inputs` (the freshness key's components),
  `exception_count` -- then the finalized outputs, their `based_on` chain, and
  which transforms could be re-run to re-derive them). The subagent's interior
  tool calls are not replayed; its work is accounted for by its outputs.

Depth is elastic: on request, go finer (per tool call for the orchestrator's
own actions; per output field for a stage) or coarser (stage boundaries
only). For "explain that stage in more detail", apply the form-2 pattern
below to that one stage.

## Form 2: after-the-fact explanation

Not a mode -- an operation, available any time, on any completed (or
interrupted) run, narrated or not:

1. **What happened**: reconstruct the timeline from the manifest's `ledger`
   (the `seq` order is the authoritative history) and the `based_on` chains
   in the result files.
2. **Evidence**: pair every statement with its artifact -- path +
   `content_hash` + `seq`, gate records including the named approver.
3. **How to check**: give concrete verification steps the reader can run --
   re-hash a file, re-run a deterministic transform and byte-compare against
   the output already recorded.

The label vocabulary, the first-use gloss, and the per-block `References:` legend apply to a `Retrospective` as well.

Honesty boundary: everything recorded is provable (what ran, from which
inputs, what it produced, who approved it, in what order). The LLM-side
conduct *between* the records is stated as "per <the governing rule's
section>" -- pointing at the rule that was followed -- not replayed. Session
transcripts are not relied on.

## The screen record

**Written by the exit hook, in Claude Code with the plugin installed**. Each screen the run puts
up lands as one file under `<run>/screens/`, named `seq<N>-<stage>-NN.md`: the
ledger seq the run had reached, the stage it belongs to, and a two-digit counter
for a further screen of that stage. Screens put up before the coordinate is
resolved go to `.work/screens/_runup/` and are moved in by the hook once the run
directory exists.

The record is a run artifact -- write-once, indexed in the manifest as
`role: hook-output`, kept with the run body. **It sits inside the run, not
beside it**, because what the person was shown is part of what the run records,
the narration included.

The orchestrator does not maintain the record's shape -- the hook copies the
screen. What the orchestrator owns is **the shape of the screen itself**
(the display convention above), and that is what `scripts/check_screens.py` reads.

### Running the checker

**Run by the exit hook, in Claude Code with the plugin installed**, over the screens it has just written. There is no separate decision to make: the checking happens where the writing happens (tell, keep, check, above).

```sh
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/check_screens.py <run-dir>/screens/seq07-conclusion-01.md
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/check_screens.py <run-dir>/screens/
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/check_screens.py --out <report>.json <run-dir>/screens/
$PLUGIN/containers/run.sh -- python3 $ORCH/scripts/check_screens.py --verbose <run-dir>/screens/seq07-conclusion-01.md
```

Stdlib only, read-only. The hook runs it on the host; run by you, it goes through `containers/run.sh` like the set's other scripts. Exit 0 = no error (warnings are printed
and allowed), 1 = at least one error, 2 = usage. Three passes run — `form-check`
against the display convention, `reference-check` against the real files, and
`run-check` against the run's own artifacts; the fourth layer, the quality of the
telling, stays with a person. The individual checks, and whether
each is an error or a warning, are listed in the script's docstring.

**Checked where it is written, which is when the check works.** At that moment
the run's outputs are still the bytes the screen described, so the hash
comparisons have something real to compare against. Run it again later — reading
a closed run, say — and pass `--no-hash`; the skipped comparisons are counted and
reported rather than dropped in silence. A record outside a run directory (the
run-up screens) skips the run-side checks the same way, and says so.

`--verbose` lists those skipped checks one by one. The count alone does not say what went uncompared, and a single skip can stand for a whole layer: before stage 7's artifact exists, the conclusion comparison has nothing to compare against and skips wholesale (`C1`), which prints as the modest-looking `skipped 1`. Reach for it whenever a summary line shows a skip you cannot account for.

Given a directory, the checker reads every `*.md` in it, adds the checks only the whole set can answer, and closes with a total line. Those are of two sorts: a record the manifest does not know about, and **the ledger's own facts against the marks the screens carried** -- an approved gate with no [Approve] screen, a gate that asked for a decision with no [Confirm], an approved stage 8 assessment gate that never showed the obligations block, and so on. The table of those pairings is `EXPECTED` in `scripts/check_screens.py`; a run that walked a gate with no frames at all leaves nothing else behind to check. `--out` writes the same result as JSON, which is the shape stage 10 verification places in the run as `checks/screens.json`.
