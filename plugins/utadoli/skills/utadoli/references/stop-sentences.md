<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Sentences on the screen that says where the run stopped

The screens a run puts up when a check stops it (§Say where the run stopped in `gates.md`) -- one subject each: what was found, then what to do now, or, for the tool's output, what to do once a fixed version is out -- have a block on the first and sentences around it. The first sentence after the title says that nothing the person decided is lost, naming every gate they approved (a person shown a stop just after answering a gate reads it as their work gone, unless the screen says otherwise first). No screen of a stop asks for a report (a person whose run stopped cannot finish it whether they report or not, and the repository's contributing guide already says how to report); the report screen, where to report and the lines to paste, is put up only for a person who asks how to report (`render_stop_screen.py --report`). The block's words are names, in [screen-names.md](screen-names.md). **The sentences around it are here**, and the tool `scripts/render_stop_screen.py` fills them with the run's own values -- the real paths, the counts, the tool's version, the stage to re-run from -- and prints the whole screen in English. The block itself is rendered by `scripts/render_run_stopped.py` and put in unchanged.

**A call that stopped the run has rows too**: a script that fell over, `containers/run.sh` refusing on the machine's account, `preflight.py` refusing the image, the signing screen's tool not building it, and the format check refusing a record a stage's tool wrote. Two of them are the machine's and do not end the run, so the machine's cause has its own screens: what was found, then how to fix the machine and go on. A value the person entered is asked again inside the gate that took it and is not recorded as a stop, so that cause needs no rows.

**Some rows are read by the signing screen too.** `scripts/render_signing_screen.py` reads `fault.tool-output`, the `watch.` and `frame.` rows, `go-on`, `resume`, and the `gloss.` and `gate.` rows from this table rather than keeping copies ([signing-sentences.md](signing-sentences.md)), so a change to one of them changes both screens.

**Why the tool holds them rather than the orchestrator.** These sentences say whose fault a stop is, what was found and where, and what the person does next. Written fresh each run, they drift: a screen can shorten "the directory the run was made in or the user's home directory" to "the machine's place", and the person cannot tell what it points at. A sentence the tool fills carries the real path, so even when it is said in another language the place it points at survives.

**How the orchestrator uses them** (the split of a message catalog: the text lives in one table with slots for values, and whoever renders it keeps the slots' values as they are). Say every paragraph the tool printed, in the person's language, in the order printed, adding none and dropping none. Keep the paths, hashes, numbers, version and stage names exactly as printed. Paste the block, and what is inside each paste frame, unchanged: the resume text goes into a new session, and the report lines, when the person asked how to report, go to the people who maintain the tool; both are read as written.

**Placeholders** are in braces and the tool fills each one from the run's record (`manifest.json`'s `stops` entry). A sentence whose placeholder has no value is not printed with the brace left in: the tool fails instead.

| Placeholder | Filled with |
|---|---|
| `{tool}` | the plugin and its version recorded with the stop (`tool`) |
| `{subject}` | the package's name and version |
| `{run}` | the run's folder, by absolute path |
| `{after}` | the stage that ran the check (`after`) |
| `{after_gloss}` | the same stage with its `gloss.` row |
| `{where}` | where the check found it: the `where.` row of the step inside a stage that ran it (`during`), or `where.end` |
| `{made_by}` | the stage that made what the check found wrong (`made_by`) |
| `{made_by_gloss}` | the same stage with its `gloss.` row |
| `{rerun}` | the stage a fixed version re-runs from |
| `{rerun_gloss}` | the same stage with its `gloss.` row |
| `{gate}` | the `gate.` row of the first gate a run that goes on puts up |
| `{kept}` | the approved gates the run keeps, by their names in screen-names.md |
| `{decided}` | every gate the person approved in this run, by the same names (`render_run_stopped.approved`) |
| `{again}` | the approved gates a run that goes on asks again, with the earlier answers applied: those in `{decided}` and not in `{kept}`, by the same names |
| `{file}` | the file the stop's record names (`found.path`), by absolute path. Which file that is depends on the check: the file the fault is in, the record of what the build installed, or the check's own report. Each row says which in its sentence |
| `{file_name}` | the name alone of the file `{file}` names |
| `{first}` | the first thing the check found (`found.first`), as the check reports it: a file, a place in a file, or where a name came from. Each row says which in its sentence |
| `{counted}` | the count and its unit, as the block says it (for example `12 files`) |
| `{holds}` | the check's name in screen-names.md (`holds.`); used only in the lines to paste for the people who maintain the tool, since an invariant's condition is a developer's sentence |
| `{hash}` | the content hash of the file `{file}` names |
| `{invariant}` | an invariant's id (`I16`); used only in the lines to paste for the people who maintain the tool |
| `{scope_file}` | the scope declaration, by absolute path |
| `{destination}` | the `destination.` row: where to report it |
| `{url}` | where plugin.json says the tool's issues are reported (`repository`) |
| `{skill}` | this skill's `SKILL.md`, by absolute path |
| `{coordinate}` | the run's coordinate and its folder's name |
| `{report}` | the check's `report.` row, filled (the first line to paste) |
| `{exit}` | how a call that stopped the run ended: its exit code (`call.exit`) |
| `{call}` | the script, or `containers/run.sh`, that was called, by its path inside the plugin (`call.tool`); used only in the lines to paste for the people who maintain the tool |

**A sentence holds only what the person needs to act.** No check id, no check's own condition, no file inside this plugin goes into a sentence: the person reads the screen, not the canon. The lines to paste for the people who maintain the tool may carry them, because the maintainers read those. The origin column is not printed: it names the check, the file or the section of this plugin that a sentence rests on.

**Rows match their sets one to one.** The `found.`, `why.` rows have one row per check in `stop_causes.CATALOG`, with the invariants of `check_run_consistency.py` as one family (`consistency`): the person sees one kind of fault there, the run's records disagreeing, and the invariant's id and condition come in as values. `report.` rows exist for every check whose cause is the tool's output, `fix1.`/`fix2.` rows for every check whose cause is the declaration, `fix.` rows for every check whose cause is the machine and that does not end the run, and `fault.` rows for every cause a check in the catalog has. `title.` rows exist for the tool's output and the declaration, and for each check whose cause is the machine, because what was wrong with the machine differs between them. `gloss.` and `gate.` rows match the stages and the manual gates. `render_stop_screen.py` fails (exit 1) on a key that has no row, so a check added to the catalog without its rows cannot reach a screen with a sentence missing.

**The origin column is required.** It says what the sentence rests on. A row with it empty is not read.

## The frame

| Key | Sentence | Origin |
|---|---|---|
| `label` | Action needed | A stop leaves something to fix outside the run; the stop screens (`gates.md`, Say where the run stopped). It heads the screen that asks the person to act, and a stop that ends the run, since a stop is one screen per subject |
| `label.info` | For information | The first screen of a stop that leaves something to do: it says what was found and asks nothing (`gates.md`, One subject per screen, too) |
| `frame.open` | ▼ From here (paste only what is inside the frame below) | `gates.md`, Session hygiene (mark the paste range) |
| `go-on` | When you have read this screen, say "next", and the next one comes up. | Ends every screen but the last of a stop, and of the screens around the signature: they go up one per reply, the next after the reader's word (`gates.md`, One subject per screen, too, and End the screen with what the reader does now) |
| `frame.close` | ▲ To here (do not paste the explanation outside the frame) | `gates.md`, Session hygiene |

## Titles and whose fault it is

| Key | Sentence | Origin |
|---|---|---|
| `title.tool-output` | An error in the tool's output was found {where}, so the run is stopped | the stop screen for the tool's output (`gates.md`, Say where the run stopped) |
| `title.declaration` | The scope declaration and the build disagree, so the run is stopped | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `title.names/instruction-like` | Names that upstream chose were found at the end of {after}, so the run is stopped | The names check's cause is the place the run fetches from |
| `title.call/run-sh-refused` | The tool's container could not be started during {after}, so the run is stopped | `containers/run.sh` refused on the machine's account (exit 69) |
| `title.call/preflight-refused` | The tool's image is not ready on this machine, so the run is stopped | `preflight.py` refused the image (exit 2 or 3) |
| `fault.tool-output` | This is not an error in your judgement. It is an error in the output of the tool, {tool}. | the stop screen for the tool's output (`gates.md`, Say where the run stopped); the output that failed the check is the tool's, not the person's |
| `fault.declaration` | This is not an error in the tool. The scope declaration and the build that really ran in trace disagree. This tool cannot decide which of the two is right: whether the build steps changed or the declaration was written wrong is known only to the person who was there. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `fault.environment` | This is not an error in your judgement, and not an error in the tool's output. It comes from outside the tool: the machine the run is made on, or the source the run fetched. | The cause is the machine or the place the run fetches from, not the person and not the tool; a call refused on the machine's account is a stop too, so the row names both |

## What was found, and why it stops the run

| Key | Sentence | Origin |
|---|---|---|
| `found.verification/attribution/full-text` | The attribution file that {made_by_gloss} made does not carry the full text of every license the conclusion concluded, or the files under LICENSES/ for them ({counted}). The check's findings are in {file}. | `verification/attribution/full-text`; shown as the stop screen for a fault in report's output (`gates.md`, Say where the run stopped); every record this check compares is report's own output, so a fault stops the run at the end of report rather than waiting on a person who cannot settle it |
| `why.verification/attribution/full-text` | The attribution file is part of what you sign. Handed over without a license's full text, it does not carry the text the license asks to go with the software, so the run stops here, before it reaches a recipient. | Bundling the concluded license's full text is unconditional |
| `found.verification/notices/keep-rights` | The attribution file that {made_by_gloss} made does not keep every right holder in the source's copyright lines ({counted}). The check's findings are in {file}. | `verification/notices/keep-rights`; the stop screen for a fault in report's output (`gates.md`, Say where the run stopped) |
| `why.verification/notices/keep-rights` | The attribution file is part of what you sign. Handed over with a right holder left out, it no longer carries every copyright line the source carries, so the run stops here, before it reaches a recipient. | the stop screen for a fault in report's output (`gates.md`, Say where the run stopped) |
| `found.verification/notices/as-in-source` | Copyright notices that {made_by_gloss} copied from the source files are not as those files write them, or are not in the attribution file ({counted}). The check's findings are in {file}. | `verification/notices/as-in-source`; shown as the stop screen for a fault in report's output (`gates.md`, Say where the run stopped); every record this check compares is report's own output, so a fault stops the run when report writes its plan, at the end of report, or at the final gate, rather than waiting on a person who cannot settle it |
| `why.verification/notices/as-in-source` | A recipient would be given a copyright notice that is not what its authors wrote, or would not be given it at all, so the run stops here, before it reaches a recipient. | Every notice is read again against its lines by the tool; no person compares notices by hand |
| `found.verification/attribution/package-documents` | The attribution file that {made_by_gloss} made does not carry, as they were read, the package documents it put in whole ({counted}). The check's findings are in {file}. | `verification/attribution/package-documents`; shown as the stop screen for a fault in report's output (`gates.md`, Say where the run stopped); every record this check compares is report's own output, so a fault stops the run at the end of report rather than waiting on a person who cannot settle it |
| `why.verification/attribution/package-documents` | The attribution file is part of what you sign. A recipient would read a document as carried in it when it is not, so the run stops here, before it reaches a recipient. | Which documents to put in is decided at report's plan; the check confirms they are there |
| `found.verification/license-text/non-selected-side` | What {made_by_gloss} bundled holds the full text of a license the conclusion did not select ({counted}). The check's findings are in {file}. | `verification/license-text/non-selected-side`; shown as the stop screen for a fault in report's output (`gates.md`, Say where the run stopped) |
| `why.verification/license-text/non-selected-side` | What is bundled would then carry the full text of a license you did not select, so the run stops here, before it reaches a recipient. | The conclusion always selects one side, so a text of the other side is one report failed to leave out |
| `found.verification/self-describing-binary/consistency` | The values {made_by_gloss} embedded in the binary that records its sources are not the concluded licenses, or do not cover its files ({counted}). The check's findings are in {file}. | `verification/self-describing-binary/consistency` |
| `why.verification/self-describing-binary/consistency` | A recipient who reads the binary's record would read licenses other than the ones you concluded, so the run stops here, before it reaches a recipient. | The self-describing binary carries the concluded licenses |
| `found.verification/encoding/deliverables` | What {made_by_gloss} wrote holds text that is not valid UTF-8, or that does not follow the deliverables' convention of no byte order mark, LF line breaks and one line break at the end ({counted}), first in {file}. | `verification/encoding/deliverables`; a file in the signed substance still stops the run; report writes the convention, so a deviation from it stops the run too |
| `why.verification/encoding/deliverables` | This file is part of what you sign. A notice a recipient's tools cannot read, or read otherwise than it was written, does not reach the recipient as it was written, so the run stops here, before it reaches a recipient. | What a person signs is the substance they judged, so an error inside it stops the run |
| `found.verification/builder-paths/deliverables` | What {made_by_gloss} made holds paths that name the folder the run was made in, your home folder, or a place inside the run such as materials/upstream/ ({counted}), first in {file}. | `verification/builder-paths/deliverables`; the stop screen for a fault in trace's output (`gates.md`, Say where the run stopped); the run's own places are looked for too |
| `why.verification/builder-paths/deliverables` | Handed over as it is, the file would show every recipient where the run was made: a path under your home folder carries your account's name, and a place inside the run means nothing outside it. A file once handed over cannot be taken back, so the run stops here. | the stop screen for a fault in trace's output (`gates.md`, Say where the run stopped); the run's own places are looked for too |
| `found.verification/spdx-ids/expressions` | License expressions that {made_by_gloss} wrote into what is handed over do not resolve in the pinned SPDX license list, or are not spelled as it spells them ({counted}). The check's findings are in {file}. | `verification/spdx-ids/expressions`; shown as the stop screen for a fault in report's output (`gates.md`, Say where the run stopped); a deprecated id or a spelling the list does not use stops the run too, since a name you gave was checked when you gave it |
| `why.verification/spdx-ids/expressions` | The names you gave were checked when you gave them, so a name that does not resolve here is one the tool failed to carry over. A recipient who looks it up would not find the license, so the run stops here. | A name a person types is checked where it is given |
| `found.verification/recipient-guide/not-yet-deliverable` | The recipients' guide that {made_by_gloss} wrote does not name exactly the files that cannot be handed over yet ({counted}). The check's findings are in {file}. | `verification/recipient-guide/not-yet-deliverable` |
| `why.verification/recipient-guide/not-yet-deliverable` | A recipient reads that guide to learn what they may pass on. A guide that misses a file that cannot be handed over yet tells them it can, so the run stops here. | The guide has to name exactly the files that cannot be handed over yet |
| `found.verification/declared-vs-built/declaration` | The scope declaration {scope_file} does not describe the build that ran ({counted}). The comparison's findings are in {file}. | `verification/declared-vs-built/declaration` |
| `why.verification/declared-vs-built/declaration` | Every obligation in this run is chosen from the scope declaration. A declaration that does not describe this build chooses the wrong obligations, so the run stops here. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `found.scope/undeclared-installation` | The build installed files the scope declaration {scope_file} does not list ({counted}), first {first}. The record of what the build installed is {file}. | `undeclared-installation` in `check_declared_vs_built.py`; the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `why.scope/undeclared-installation` | Every obligation in this run is chosen from the scope declaration. A declaration that does not describe this build chooses the wrong obligations, so the run stops before any stage uses it. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `found.scope/declared-not-installed` | The build did not install files the scope declaration {scope_file} lists ({counted}), first {first}. The record of what the build installed is {file}. | `declared-not-installed` in `check_declared_vs_built.py` |
| `why.scope/declared-not-installed` | Every obligation in this run is chosen from the scope declaration. A declaration that does not describe this build chooses the wrong obligations, so the run stops before any stage uses it. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `found.scope/patch-step-with-unmodified` | The scope declaration {scope_file} says the source is unmodified, and its build steps apply a patch ({counted}). | `patch-step-with-unmodified` in `check_declared_vs_built.py` |
| `why.scope/patch-step-with-unmodified` | Whether the source was modified decides obligations of its own, and the declaration says both, so the run stops before any stage uses it. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `found.names/instruction-like` | In what {after_gloss} read, upstream or its build chose names that read like an instruction to an AI agent, or that name an agent's instruction file ({counted}). The first comes from {first}. The names are in the list just above, which is put on your screen only. | `check_names.py`. The list comes from the marker the orchestrator writes before the block. It goes to the person's screen only, so that the names do not reach the model writing it. That reason is the orchestrator's, not the screen's |
| `why.names/instruction-like` | Leaving those files out would conclude on another set of files than upstream's, and taking them in would let their text steer the run, so this version cannot run this subject. | A name is read by every stage, so it cannot be kept from the models the way a file's text is |
| `found.spdx-ids/stage-output` | License expressions that {made_by_gloss} wrote do not resolve in the pinned SPDX license list ({counted}), first in {first}. The check's report is {file}. | `check_spdx_ids.py` |
| `why.spdx-ids/stage-output` | Every later stage, and in the end what is handed over, would carry a license name a recipient cannot look up, so the run stops at the end of the stage that wrote it. | A failed SPDX check is a tooling or input problem, so it stops the stage, fail closed |
| `found.consistency` | Two of the run's own records that should agree do not ({counted}). The check's report is {file}. | `check_run_consistency.py`'s registry; the invariant's id and its condition are not in the sentence, since the person cannot act on them; they go to the report lines |
| `why.consistency` | Later stages, and you at each gate, read these records as the state of the run. Going on from records that disagree would build on a state the run does not have, so the run stops here. | A stopping check runs at the end of the stage that made what it checks |
| `found.call/tool-crashed` | One of the tool's scripts failed with an error it did not catch while {after_gloss} ran, and ended with exit {exit}. The script is {file}. | `call/tool-crashed` |
| `why.call/tool-crashed` | The script did not finish, so what it was to write may be missing or incomplete, and the run cannot tell which. Going on could build on it, so the run stops here, before anything it wrote enters the run. | A script that fell over is the tool's fault (`stop_causes.py`, the four causes) |
| `found.call/run-sh-refused` | The script that starts the tool's container, {file}, refused to start it and ended with exit {exit}: the folder this session started from, or the tool's image, is not one the run can use. | `call/run-sh-refused` |
| `why.call/run-sh-refused` | Every stage runs its tools inside that container, so the run cannot go on until the machine is fixed. | `containers/run.sh` refuses rather than start a tool where it could write outside the run or on an image the run did not check |
| `found.call/preflight-refused` | The check of the tool's image, {file}, found the image missing or not the one this plugin pins, or found that docker cannot be used, and ended with exit {exit}. | `call/preflight-refused` |
| `why.call/preflight-refused` | Every stage runs its tools in that image, and another image can give other results, so the run does not go on until the image is the one this plugin pins. | `preflight.py` holds the image to the pin |
| `found.call/signing-screen-refused` | The tool that builds the screen asking for your signature, {file}, did not build it and ended with exit {exit}, so the screen was not shown. | `call/signing-screen-refused` (the signing screen's tool refuses, for example, when it does not find a record where it looks) |
| `why.call/signing-screen-refused` | You sign only what that screen shows, so the run does not ask for your signature without it. | The signing screen is built from the run's records (`render_signing_screen.py`) |
| `found.call/output-fails-its-format` | The record that {made_by_gloss} wrote, {file}, does not pass the format check for that record. | `call/output-fails-its-format` (a stage's tool can write a field the record's format does not allow) |
| `why.call/output-fails-its-format` | Later stages read this record in that format, and a record that fails it does not enter the run, so the run stops here, before it enters. | A record enters the run only after it passes its format check (`finalize.py`) |
| `first` | The first is {first}. | `found.first` in the manifest schema's `stopEntry` (printed when the sentence above does not already name it) |

## What happens to the person's decisions

| Key | Sentence | Origin |
|---|---|---|
| `safe.listed` | Nothing you decided is lost: your approvals of {decided} stay recorded in this run. | The first sentence of a stop that does not end the run: a person shown a stop just after confirming a gate asks first whether anything they approved or confirmed is lost, so the screen says first that nothing is |
| `safe.again` | Nothing you decided is lost: your approvals of {decided} stay recorded in this run. Going on with a fixed version asks you to confirm {again} again, with your earlier answers applied. | the same, when going on re-makes the stage of an approved gate. It is said on the first screen too. A person who reads only that "stays recorded" takes it that the approval is used as it is, and the next screen then says it is asked again |
| `safe.none` | Nothing you decided is lost: you have not approved anything in this run yet. | the same, for a run with no approved gate |
| `heading.decisions` | What happens to your decisions | the stop screen for the tool's output (`gates.md`, Say where the run stopped) |
| `kept.listed` | Your approvals of {kept} are recorded. Going on with a fixed version does not ask them again. | the stop screen for the tool's output (`gates.md`, Say where the run stopped) |
| `kept.none` | You have not approved anything in this run yet. | `value.kept.none` in screen-names.md, for a run with no approved gate |
| `kept.none.again` | None of your approvals is kept as it stands: going on asks you to confirm {again} again. | `value.kept.none` in screen-names.md, for a run whose every approval is at or after the stage a fixed version re-runs from, which may be scope, the first stage |
| `kept.undecided` | All of them stay recorded. Which of them you confirm again is decided when a fixed version is installed: the run goes on from the earliest stage that version changed, you confirm from there with your earlier answers applied again, and the screen that says where the run stopped is put up again then, naming the approvals it keeps. | The kept decisions are known only once a fixed version shows the earliest stage it changed; said so that it does not read as decisions that may be lost |
| `rerun` | Going on re-makes {rerun_gloss}. A stage after it is made again only if what it reads has changed. The first thing you see then is {gate}, with your earlier answers applied again rather than asked from nothing. | the stop screen for a fault in report's output (`gates.md`, Say where the run stopped); it does not say "and what comes after it", because the freshness key keeps a later stage whose inputs did not change |
| `rerun.none` | Going on does not make {made_by_gloss} again. It was finished after the call that stopped the run failed, and its record passed every check before it was kept. So what it made is used as it stands. | A failed call's stop whose stage has a ledger entry that ended after the call failed (`run_stop.keeps_as_made`); the freshness check reads the same measure (`manifest.made_after_failed_call`), so it does not make the stage again either |
| `gate.scope` | the confirmation of the scope declaration | the scope gate |
| `gate.conclusion` | the confirmation of the concluded licenses | the conclusion gate |
| `gate.assessment` | the confirmation of the obligation list | the assessment gate |
| `gate.report` | the confirmation of the deliverables that were made | the report gate; the stop screen for a fault in report's output (`gates.md`, Say where the run stopped) |
| `gate.verification` | the request for your signature | the final gate |

## What to do now

| Key | Sentence | Origin |
|---|---|---|
| `next` | What to do now is on the next screen. | `gates.md`, End the screen with what the reader does now (`gates.md`, One subject per screen, too) |
| `title.report` | How to report this error | the stop screen for the tool's output (`gates.md`, Say where the run stopped), on a screen of its own (`gates.md`, One subject per screen, too); put up only when the person asks how to report, never as a step of a stop |
| `now.report` | Report this error {destination}. The lines inside the frame below say what happened. | the stop screen for the tool's output (`gates.md`, Say where the run stopped); only on the report screen a person asked for |
| `now.wait` | You may close this session. The run stays stopped until a fixed version is installed. | said after the text to paste, so that no one closes the session before reading it; the stop screen for the tool's output (`gates.md`, Say where the run stopped), the second thing to do now (`gates.md`, One subject per screen, too) |
| `destination.url` | at {url} | `repository` in plugin.json |
| `destination.none` | to the people who gave you this tool | used while plugin.json names no `repository` |
| `report.line` | {tool}: {report} ({subject}) | the stop screen for the tool's output (`gates.md`, Say where the run stopped) (the first line to paste) |
| `report.check` | check: {holds} / {hash} | the stop screen for the tool's output (`gates.md`, Say where the run stopped) (the second line to paste) |
| `report.verification/attribution/full-text` | {made_by} left the full text of concluded licenses out of the attribution file, {counted} | `verification/attribution/full-text` |
| `report.verification/notices/keep-rights` | {made_by} left right holders out of the attribution file, {counted} | `verification/notices/keep-rights` |
| `report.verification/notices/as-in-source` | {made_by} wrote copyright notices that are not as their files write them, or left them out of the attribution file, {counted} | `verification/notices/as-in-source` |
| `report.verification/attribution/package-documents` | {made_by} did not put the package documents it chose into the attribution file as read, {counted} | `verification/attribution/package-documents` |
| `report.verification/license-text/non-selected-side` | {made_by} bundled license text the conclusion did not select, {counted} | `verification/license-text/non-selected-side` |
| `report.verification/self-describing-binary/consistency` | {made_by} embedded values that are not the concluded ones, {counted} | `verification/self-describing-binary/consistency` |
| `report.verification/encoding/deliverables` | {made_by} wrote text that is not valid UTF-8, or not in the deliverables' convention, in {file_name}, {counted} | `verification/encoding/deliverables` |
| `report.verification/builder-paths/deliverables` | {made_by} left paths under the run's folder or the home folder, or names of places inside the run, in {file_name}, {counted} | `verification/builder-paths/deliverables` |
| `report.verification/spdx-ids/expressions` | {made_by} wrote license expressions that do not resolve in the pinned SPDX list, or are not spelled as it spells them, {counted} | `verification/spdx-ids/expressions` |
| `report.verification/recipient-guide/not-yet-deliverable` | {made_by} wrote a recipients' guide that does not name the files not yet deliverable, {counted} | `verification/recipient-guide/not-yet-deliverable` |
| `report.spdx-ids/stage-output` | {made_by} wrote license expressions that do not resolve in the pinned SPDX list, {counted} | `check_spdx_ids.py` |
| `report.consistency` | the run's records broke {invariant} at the end of {after}, {counted} | `check_run_consistency.py` |
| `report.call/tool-crashed` | {call} failed with an uncaught error (exit {exit}) during {after} | `call/tool-crashed` |
| `report.call/signing-screen-refused` | {call} did not build the signing screen (exit {exit}) | `call/signing-screen-refused` |
| `report.call/output-fails-its-format` | {made_by} wrote {file_name}, which fails its own format check | `call/output-fails-its-format` |
| `watch.url` | Fixed versions are listed at {url}/releases. | the stop's screens do not ask for a report, and the person learns that a fixed version is out from the releases page, which the screen points at |
| `watch.none` | The people who gave you this tool can tell you when a fixed version is out. | the same, used while plugin.json names no `repository` |
| `title.resume` | When a fixed version is out | the stop screen for the tool's output (`gates.md`, Say where the run stopped): what to do once a fixed version is out, on a screen of its own (`gates.md`, One subject per screen, too). The screens split from one say each thing the same way (`gates.md`, The final verification gate: one term per object). It is the same title as on the screens after a signature |
| `now.resume` | Once a fixed version is out, install it, then paste the text inside the frame below into a new session: the run goes on from {rerun}. | the stop screen for the tool's output (`gates.md`, Say where the run stopped); the screens split from one say each thing the same way (`gates.md`, The final verification gate: one term per object) |
| `now.resume.undecided` | Once a fixed version is out, install it, then paste the text inside the frame below into a new session: the run goes on from the earliest stage that version changed. | The stage to go on from is known only once a fixed version is installed; the screens split from one say each thing the same way (`gates.md`, The final verification gate: one term per object) |
| `now.resume.kept` | Once a fixed version is out, install it, then paste the text inside the frame below into a new session: the run goes on from where it stopped. | `rerun.none`: nothing is made again, so no stage is named to go on from |
| `resume` | Read the orchestrator skill at<br>{skill}<br>and resume run {coordinate} (run dir: {run}) | `gates.md`, Session hygiene (the resume text): a set that is not installed, where the skill's name resolves to nothing in a new session |
| `resume.installed` | Use the utadoli skill to resume run {coordinate} (run dir: {run}) | `gates.md`, Session hygiene (the resume text): an installed plugin, named by the skill and not by a path. Its copy sits in a directory named for the version, so a path names the version that stopped, and a session that reads it after a fixed version is installed goes on with the stopped version's guide |
| `title.fix` | Correct the scope declaration, in one of two ways | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), what to do now, on a screen of its own (`gates.md`, One subject per screen, too) |
| `now.declaration` | There are two ways to fix it. Both change the scope declaration {scope_file}, and you confirm it again at the confirmation of the scope declaration. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `fix1.verification/declared-vs-built/declaration` | 1. Correct what the declaration says you provide, so that it lists what the build installs. The build steps do not change, so trace does not run again; interpretation and every stage after it run again, up to verification. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement; provide, not ship, since the person may offer the software as a service and ship nothing |
| `fix2.verification/declared-vs-built/declaration` | 2. Correct the build steps in the declaration, so that the build installs what the declaration lists. trace then runs again. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement |
| `fix1.scope/undeclared-installation` | 1. Correct what the declaration says you provide: if you provide these files too, add them. The build steps do not change, so trace does not run again; only the comparison of the declaration with the build does. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement; provide, not ship, since the person may offer the software as a service and ship nothing |
| `fix2.scope/undeclared-installation` | 2. Correct the build steps in the declaration: if these files are not to be made, change the steps so that the build does not make them. trace then runs again. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement |
| `fix1.scope/declared-not-installed` | 1. Correct what the declaration says you provide: if you do not provide these files, take them out. The build steps do not change, so trace does not run again; only the comparison of the declaration with the build does. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement; provide, not ship, since the person may offer the software as a service and ship nothing |
| `fix2.scope/declared-not-installed` | 2. Correct the build steps in the declaration, so that the build installs these files. trace then runs again. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement |
| `fix1.scope/patch-step-with-unmodified` | 1. Declare that the source is modified. The build steps do not change, so trace does not run again; only the comparison of the declaration with the build does. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement |
| `fix2.scope/patch-step-with-unmodified` | 2. Take the patch step out of the build steps. trace then runs again. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol), the two fixes for each kind of disagreement |
| `now.ask` | Tell me which one, by its number. The run does not go on until the declaration is corrected. | the stop screen for a scope declaration that disagrees with the build (the orchestrator's SKILL.md, 4. Per-stage protocol) |
| `now.ends` | This version cannot go on with this run. You may close this session. | `value.state.ended` |
| `title.machine` | Fix the machine, then go on | A stop whose cause is the machine and that does not end the run: what to do now, on a screen of its own |
| `fix.call/run-sh-refused` | If this session started inside the plugin, in your home folder or in /, start it again from a folder of its own. If the tool's image was rebuilt or removed after the run checked it, put back the image the run checked. The plugin's README, under Troubleshooting, has the rows for exit 69. | The two refusals the README's Troubleshooting table gives for exit 69 |
| `fix.call/preflight-refused` | Install docker if it is missing, then build the tool's image as the plugin's README says under The tool image. If the image is there but is not the one this plugin pins, build it again from this plugin. | `preflight.py`'s messages for exit 2 and 3 |
| `now.environment` | Once it is fixed, paste the text inside the frame below into a new session: the run tries {rerun} again. | Nothing in the run can tell the machine was fixed, so going on is trying again (`run_stop.py`, what "may go on" means) |
| `now.environment.kept` | Once it is fixed, paste the text inside the frame below into a new session: the run goes on from where it stopped. | `rerun.none`, for a stop whose cause is the machine |
| `close` | If you decide not to go on with this run, say "close it". The run is closed and its records stay in its folder, but it cannot be taken up again: a new run of the same package asks everything from the beginning. | the stop screens (`gates.md`, Say where the run stopped); says what closing does to the person's work, and that a new run does not reuse earlier answers (a run redone as another run proposes from its own evidence, not from the earlier run's decisions) |

## Going on, once the stop may go on

The one screen put up on resuming when `run_stop.py status` exits 5 (`render_stop_screen.py --going-on`). It says what the stop's record says and nothing further: the decisions kept and the first gate the re-run puts up. Which later stages are re-made is for the freshness key to decide when the run gets there, so no sentence here foretells it.

| Key | Sentence | Origin |
|---|---|---|
| `title.going-on.tool-output` | A fixed version is installed, so the run goes on from {rerun} | An orchestrator that writes this notice itself can promise that a stage is re-made which the freshness key then keeps; so the notice is a row of this table, and the orchestrator writes no sentence of a stop's screens |
| `title.going-on.declaration` | The scope declaration was changed, so the run goes on from {rerun} | the same screen for a stop whose cause is the declaration (a changed declaration is what lets it go on) |
| `going-on.tool-output` | The version installed now is not the one that stopped the run {where}: the part that made what was found wrong has changed. | A fixed version is told by the content hash of the skill that made what the check saw |
| `going-on.declaration` | The scope declaration {scope_file} is not the one the run stopped on. | A changed declaration is told by its content hash |
| `title.going-on.tool-output.kept` | A fixed version is installed, so the run goes on from where it stopped | `rerun.none`: the going-on screen for the tool's output names no stage to re-run from |
| `title.going-on.environment` | The run tries {rerun} again | A stop whose cause is the machine may always be tried again (`run_stop.py`, what "may go on" means) |
| `going-on.environment` | Nothing in the run can tell whether the machine was fixed, so the run tries {rerun} again. If the problem is still there, it stops at the same place and says so again. | The block's state stays "waiting for the machine" until the re-run passes (`render_run_stopped.py`) |
| `title.going-on.environment.kept` | The run goes on from where it stopped | `rerun.none`, for a stop whose cause is the machine |
| `going-on.environment.kept` | Nothing in the run can tell whether the machine was fixed, but {made_by_gloss} was finished after the call that stopped the run failed, so nothing is tried again. If the problem is still there, the run stops where it meets it next and says so again. | `rerun.none`, for a stop whose cause is the machine; said in place of `going-on.environment`, which names a stage tried again |
| `going-on.now` | When you have read this screen, say "next", and the run goes on. | `go-on`, for the one screen of going on: the run does not start re-making stages before the reader's word |

## Where a check found it

The `{where}` placeholder is filled from these rows. Most checks run at a stage's end, and the run is recorded as stopped after that stage. Stage 9's plan is checked before the person reads it (`check_run_consistency.py --stage report-plan`), inside stage 9: its stop is recorded after assessment, because a run that goes on re-makes report from the start, and the stop's record says the step (`during`). Said as the end of assessment, the title would send the reader to a stage that ended clean.

| Key | Sentence | Origin |
|---|---|---|
| `where.end` | at the end of {after} | A check run at a stage's end (`after` in the manifest schema's `stopEntry`) |
| `where.report-plan` | while report was making its plan, before you read the plan | A check run on stage 9's plan before the person reads it (`during` in the manifest schema's `stopEntry`; `run_stop.STEPS`) |

## Stage names with what they do

Each row names a stage with a phrase saying what it does; the `{after_gloss}`, `{made_by_gloss}` and `{rerun_gloss}` placeholders are filled from these rows.

| Key | Sentence | Origin |
|---|---|---|
| `gloss.scope` | scope (the stage that fixes the package, its version and how it is used in what you provide) | plugin `README.md`, stage 1 |
| `gloss.source` | source (the stage that fetches the source, records its origin and unpacks it) | plugin `README.md`, stage 2 |
| `gloss.scan` | scan (the stage that scans every file for license and copyright statements) | plugin `README.md`, stage 3 |
| `gloss.trace` | trace (the stage that builds the package and records which source files went into each output) | plugin `README.md`, stage 4; the stop screen for a fault in trace's output (`gates.md`, Say where the run stopped) |
| `gloss.dispatcher` | dispatcher (the step that reads the licenses the package declares in its manifests) | plugin `README.md`, the dispatcher's row |
| `gloss.interpretation` | interpretation (the stage that reads the scan and the package's declarations into license expressions) | plugin `README.md`, stage 5 |
| `gloss.aggregation` | aggregation (the stage that rolls file results up to each output and the package) | plugin `README.md`, stage 6 |
| `gloss.conclusion` | conclusion (the stage where each license is concluded and you approve it) | plugin `README.md`, stage 7 |
| `gloss.assessment` | assessment (the stage that works out the obligations for what you provide) | plugin `README.md`, stage 8 |
| `gloss.report` | report (the stage that makes the attribution file, the license texts and the SBOMs to hand over) | plugin `README.md`, stage 9; the stop screen for a fault in report's output (`gates.md`, Say where the run stopped) |
| `gloss.verification` | verification (the stage that checks the run end to end and asks for your signature) | plugin `README.md`, stage 10 |
