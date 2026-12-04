<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the screen that says where the run stopped, and the files the signing screen names)

The block on the screen a run puts up when a check stops it (§Say where the run stopped in `gates.md`) reads this table. Behind that screen is one rule: the run records each stop and which side of the run the fault comes from, and the screen is rendered from that record. **Every word inside that block is in this table, except the run's own values** -- the package's name and version, the run's folder, the file's path and content hash, the count, and the first thing found. The tool that renders the block (`render_run_stopped.py`) reads this table and keeps no copy of it.

**The signing screen's two blocks read this table too**: `verification/signed-substance` (the files that carry what the person judged) and `verification/not-yet-deliverable` (the files a stopping check refused outside that substance). Their tool is `render_signing.py`. A file not yet deliverable is a check that would have stopped the run had its file been in the substance, so it is named with the same cause and the same condition as a stop -- `value.cause.` and `holds.` rows.

**The screen after a signature that leaves the run open reads this table as well**: `verification/signed-open`, rendered by the same tool. It says what the closing screen says (the verdict, who decided and when, both records) and adds the files not yet deliverable and that the run waits for a fixed version, so its place is beside the signing screen's blocks, whose files it names again.

**So does the block that says what changed since the last signature**: `verification/since-last-signature`, rendered by the same tool when a run a signature left open comes back to the signing gate. It names the last signature record, compares each file of the signed substance with the one that record names by content hash, and names the files withheld then that are deliverable now and the ones that are not yet, with the same `holds.` rows as the other blocks.

Two stages are named on this screen, and they are not the same one. **The stage that ran the check** is the one the run stopped after (`after`, the row *Stopped after*). **The stage that made what the check found wrong** (`made_by`) is the one a fixed version re-runs from; it decides which of the person's decisions are kept.

**Some field names are also in stage 10 verification's table** (the closing screen's), and one of them carries a different value here. On these screens, *Where the run is* is the run's folder by absolute path, because a run left open is one the person comes back to. On the closing screen, it is the coordinate with the run's id.

Why the run stopped in the person's words, what happens to their decisions, and what to do next are **sentences outside the block, in [stop-sentences.md](stop-sentences.md)**, which `render_stop_screen.py` fills from the stop's record. The sentences around the signing screen's blocks are in [signing-sentences.md](signing-sentences.md), which `render_signing_screen.py` fills from the run.

**The origin column is required.** It says where the name comes from. A row with it empty is not allowed.

## Field names

| Key | Name on screen | Origin |
|---|---|---|
| `label.subject` | Subject | Put first so the reader need not read the subject off a path |
| `label.run-address` | Where the run is | Where the run is placed, and its name |
| `label.after` | Stopped after | `after` in the manifest schema's `stopEntry` |
| `label.cause` | Cause | `cause` in the manifest schema's `stopEntry` |
| `label.tool` | Tool | `tool` in the manifest schema's `stopEntry` (the plugin and its version installed when the run stopped) (shown only when the cause is that plugin's output) |
| `label.holds` | What did not hold | `check` in the manifest schema's `stopEntry` |
| `label.found` | Where it was found | `found` in the manifest schema's `stopEntry` |
| `label.kept` | Kept without asking | The approved gates upstream of `made_by`, the stage that made what the check found wrong: the approvals a run that goes on does not ask again. Named for that set, which is not every approval: the screen's first sentence says every approval stays recorded. For a failed call's stage made after the call failed, nothing is made again, so the set is every approval (`run_stop.keeps_as_made`) |
| `label.state` | State of the run | The state of the run is given as a value |
| `label.attribution-file` | Attribution file | `attribution-notices` in `deliverables` of the attestation record schema (the signed substance) |
| `label.license-text` | License text | `license-texts` in `deliverables` of the attestation record schema (the signed substance) (on the block saying what changed since the last signature, followed by the file's name) |
| `label.file` | File | `path` in `not_yet_deliverable` of the verification result schema |
| `label.found-reason` | Found | `reason` of the file's entry in the check's `coverage.uncovered`, or the check's `detail` when its finding is the whole file |
| `label.verdict` | Verdict | `verdict` in the verdict record schema (the screen after a signature that leaves the run open; the same name as on the closing screen) |
| `label.decided-by` | Decided by | `decided_by` in the verdict record schema |
| `label.decided-at` | Decided at | `decided_at` in the verdict record schema |
| `label.attestation` | Signature record | `attestation` in the verdict record schema |
| `label.verdict-record` | Verdict record | The record written however the gate ended |
| `label.not-yet-deliverable` | Not yet deliverable | `withheldEntry` in the manifest schema (`file`) |
| `label.last-attestation` | Last signature record | `attestation` in the manifest schema's `withheldEntry` (the signature record of the signature that left the run open) |
| `label.signed-at` | Signed at | `signed_at` in the attestation record schema |
| `label.signed-with` | Signed with | `tool` in the manifest schema's `withheldEntry` (the plugin and version installed when that signature was recorded) |
| `label.made-again-with` | Remade with | `tool` of the ledger's latest entry for the stage that made the files the last signature withheld |
| `label.now-deliverable` | Fixed | A file the last signature left not yet deliverable that the verification result no longer lists in `not_yet_deliverable` |

## Value names

| Key | Name on screen | Origin |
|---|---|---|
| `value.cause.tool-output` | the tool's output | `tool-output` in `stop_causes.CAUSES` |
| `value.cause.environment` | the machine the run is made on, or a place it fetches from | `environment` in `stop_causes.CAUSES` |
| `value.cause.human-judgement` | a value you entered | `human-judgement` in `stop_causes.CAUSES` |
| `value.cause.declaration` | the declaration and the build disagree | `declaration` in `stop_causes.CAUSES` |
| `value.kept.none` | none | No approved gate upstream of the stage that made what the check saw |
| `value.kept.undecided` | recorded; which are asked again is decided when a fixed version is installed | An invariant whose violations do not say which stage made what it found wrong; the fixed version decides it; says first that they are recorded, so that it does not read as decisions that may be lost |
| `value.kept.scope` | the scope | the scope gate |
| `value.kept.conclusion` | the concluded licenses | the conclusion gate |
| `value.kept.assessment` | the obligation list | the assessment gate |
| `value.kept.report` | the deliverables you reviewed | the report gate |
| `value.verdict.signed` | signed | `signed` in `verdict` of the verdict record schema (a run that withholds files is open only after a signature) |
| `value.found.first` | the first: | `found.first` in the manifest schema's `stopEntry` |
| `value.found.exit` | ended with exit | `call.exit` in the manifest schema's `stopEntry` (a call that stopped the run; the exit code follows it) |
| `value.since.same` | same as last time | The file's content hash equals the one the last signature record's `deliverables` names for its path |
| `value.since.changed` | changed | The file's content hash differs from the one the last signature record's `deliverables` names for its path |
| `value.since.new` | new since last time | A file of the signed substance now that the last signature record's `deliverables` does not name |
| `value.since.gone` | no longer made | A file the last signature record's `deliverables` names that the run no longer holds |
| `value.since.before` | last time | The content hash the last signature record names |
| `value.since.now` | now | The content hash of the file in the run now |
| `value.since.none` | none | No file in this row |
| `value.since.still` | still: | Put before the `holds.` name on the row *Not yet deliverable* when the last signature left the file not yet deliverable too |
| `value.since.newly` | now fails: | Put before the `holds.` name on the row *Not yet deliverable* when the last signature could hand the file over. Without it the row would print the name of the check alone, which reads as if the check held |
| `value.state.waiting-fix` | open, waiting for a fixed version | A stop whose cause is the tool's output, or a signed run that withholds files |
| `value.state.waiting-declaration` | open, waiting for the declaration to be corrected | A stop whose cause is the declaration |
| `value.state.waiting-environment` | open, waiting for the machine or the source to be fixed | A stop whose cause is the environment |
| `value.state.waiting-answer` | open, waiting for your answer | A stop whose cause is a value the person entered |
| `value.state.fixed-installed` | open, a fixed version is installed; re-running from | A stop whose cause is the tool's output, once `run_stop.py status` reads a different skill than the one that stopped (`may_go_on`). The stage name follows it, from the stage names below |
| `value.state.fixed-installed.kept` | open, a fixed version is installed; going on from where it stopped | A failed call's stop whose stage was made after the call failed (`run_stop.keeps_as_made`), once a fixed version is installed: nothing is re-run, so no stage name follows it |
| `value.state.declaration-changed` | open, the declaration was changed; re-running from | A stop whose cause is the declaration, once the declaration's content hash differs from the one recorded at the stop. The stage name follows it |
| `value.state.ended` | closed, this version cannot run this subject | `stop_causes.ENDS_THE_RUN` (a subject whose tree carries a name that reads like an instruction cannot be run in this version) |

## Stage names

| Key | Name on screen | Origin |
|---|---|---|
| `stage.scope` | scope | `stageName` in the manifest schema |
| `stage.source` | source | `stageName` in the manifest schema |
| `stage.scan` | scan | `stageName` in the manifest schema |
| `stage.trace` | trace | `stageName` in the manifest schema |
| `stage.dispatcher` | dispatcher | `stageName` in the manifest schema |
| `stage.interpretation` | interpretation | `stageName` in the manifest schema |
| `stage.aggregation` | aggregation | `stageName` in the manifest schema |
| `stage.conclusion` | conclusion | `stageName` in the manifest schema |
| `stage.assessment` | assessment | `stageName` in the manifest schema |
| `stage.report` | report | `stageName` in the manifest schema |
| `stage.verification` | verification | `stageName` in the manifest schema |

## What each check holds

One row per check in `stop_causes.CATALOG`: the condition the check holds the run to, which is what failed when it stopped.

| Key | Name on screen | Origin |
|---|---|---|
| `holds.verification.attribution.full-text` | the full text of every concluded license is in the attribution file | `verification/attribution/full-text` in `transform_verification.py` |
| `holds.verification.notices.keep-rights` | every right holder in the source's copyright lines is in the deliverables | `verification/notices/keep-rights` in `transform_verification.py` |
| `holds.verification.notices.as-in-source` | every copyright notice is as the file it was copied from writes it, and is in the attribution file | `verification/notices/as-in-source` in `transform_verification.py` |
| `holds.verification.attribution.package-documents` | every package document put in whole is in the attribution file as read | `verification/attribution/package-documents` in `transform_verification.py` |
| `holds.verification.license-text.non-selected-side` | no full license text the conclusion did not select is bundled | `verification/license-text/non-selected-side` in `transform_verification.py` |
| `holds.verification.self-describing-binary.consistency` | the values embedded in the binary are the concluded ones and cover its files | `verification/self-describing-binary/consistency` in `transform_verification.py` |
| `holds.verification.encoding.deliverables` | the text is valid UTF-8, without a byte order mark, with LF line breaks and one line break at the end | `verification/encoding/deliverables` in `transform_verification.py` |
| `holds.verification.builder-paths.deliverables` | no path under the run's folder or your home folder | `verification/builder-paths/deliverables` in `transform_verification.py` (no deliverable names where the run was made) |
| `holds.verification.spdx-ids.expressions` | every license expression resolves in the pinned SPDX list, spelled as it spells it | `verification/spdx-ids/expressions` in `transform_verification.py` (expressions are checked against the pinned SPDX list) |
| `holds.verification.recipient-guide.not-yet-deliverable` | the recipients' guide names every file that cannot be handed over yet | `verification/recipient-guide/not-yet-deliverable` in `transform_verification.py` (what is signed is the substance the person judged) |
| `holds.verification.declared-vs-built.declaration` | the declaration describes this build | `verification/declared-vs-built/declaration` in `transform_verification.py` |
| `holds.scope.undeclared-installation` | every file the build installed is in the declaration | `undeclared-installation` in `check_declared_vs_built.py` |
| `holds.scope.declared-not-installed` | every file in the declaration was installed by the build | `declared-not-installed` in `check_declared_vs_built.py` |
| `holds.scope.patch-step-with-unmodified` | no build step patches sources the declaration calls unmodified | `patch-step-with-unmodified` in `check_declared_vs_built.py` |
| `holds.spdx-ids.stage-output` | every license expression this stage wrote resolves in the pinned SPDX list | `check_spdx_ids.py` (expressions are checked against the pinned SPDX list at the stage that writes them) |
| `holds.names.instruction-like` | no name upstream or its build chose reads like an instruction or names an agent's instruction file | `check_names.py` (a name that would reach a model as an instruction stops the run where it enters) |
| `holds.call.tool-crashed` | every script the run calls finishes, or says why it stopped | `call/tool-crashed` in `stop_causes.failed_call_key` (a script that fell over ends with exit 70) |
| `holds.call.run-sh-refused` | the tool's container starts | `call/run-sh-refused` in `stop_causes.failed_call_key` (`containers/run.sh` refusing on the machine's account ends with exit 69) |
| `holds.call.preflight-refused` | the tool's image is present and is the one this plugin pins | `call/preflight-refused` in `stop_causes.failed_call_key` (`preflight.py` ends with exit 2 or 3) |
| `holds.call.signing-screen-refused` | the signing screen is built from the run's records | `call/signing-screen-refused` in `stop_causes.failed_call_key` (`render_signing_screen.py` ends with exit 1 when it does not build the screen) |
| `holds.call.output-fails-its-format` | every record a stage's tool writes passes its format check | `call/output-fails-its-format` in `stop_causes.failed_call_key` (`validate.py` ends with exit 1 over a record in `stop_causes.TOOL_WRITTEN_RECORDS`) |
| `holds.consistency` | the run's records agree with each other | The block's row for the invariants as one family, as the sentence above the block says one kind of fault; each invariant's own condition below goes only into the lines a person who asks how to report pastes |
| `holds.consistency.i1` | resolution_view entries are backed by files[] cells | I1 in `check_run_consistency.py`'s registry |
| `holds.consistency.i2` | captured build files are incorporated into materials, by hash and by path | I2 in `check_run_consistency.py`'s registry |
| `holds.consistency.i3` | based_on pointers resolve | I3 in `check_run_consistency.py`'s registry |
| `holds.consistency.i4` | conclusion evidence under materials/ resolves | I4 in `check_run_consistency.py`'s registry |
| `holds.consistency.i5` | ledger inputs fold back to inputs_hash | I5 in `check_run_consistency.py`'s registry |
| `holds.consistency.i6` | retained transport archive stays out of the scan tree; no version control system (VCS) metadata under materials/ | I6 in `check_run_consistency.py`'s registry |
| `holds.consistency.i7` | exception_count matches the carried exception list | I7 in `check_run_consistency.py`'s registry |
| `holds.consistency.i8` | every disposition points at an exception the ledger carried | I8 in `check_run_consistency.py`'s registry |
| `holds.consistency.i9` | every disposition names an item the same gate displayed | I9 in `check_run_consistency.py`'s registry |
| `holds.consistency.i10` | a captured involved file is named by where the build had it | I10 in `check_run_consistency.py`'s registry |
| `holds.consistency.i11` | the times recorded in the ledger move forward | I11 in `check_run_consistency.py`'s registry |
| `holds.consistency.i12` | aggregation carries one exception per match, with the canonical id | I12 in `check_run_consistency.py`'s registry |
| `holds.consistency.i13` | an accepted disposition names what was looked at | I13 in `check_run_consistency.py`'s registry |
| `holds.consistency.i14` | the final gate's grounds resolve, by path and by bytes | I14 in `check_run_consistency.py`'s registry |
| `holds.consistency.i15` | every sentence recorded as the person's is the sentence they confirmed | I15 in `check_run_consistency.py`'s registry |
| `holds.consistency.i16` | a record names run-internal things run-relatively, by their final names | I16 in `check_run_consistency.py`'s registry |
| `holds.consistency.i17` | every file the index names is there and hashes to what the index says | I17 in `check_run_consistency.py`'s registry |
| `holds.consistency.i18` | every resolution_view entry's path is a path the per-file findings carry | I18 in `check_run_consistency.py`'s registry |
| `holds.consistency.i19` | every ground a manual-approval gate showed resolves inside the run | I19 in `check_run_consistency.py`'s registry |
| `holds.consistency.i20` | every file in a kept place is in the index, and the ledger's chain holds | I20 in `check_run_consistency.py`'s registry (no signing screen over kept files something other than the set's writers wrote or rewrote) |
| `holds.consistency.i21` | every license a file you provide concluded is part of its unit's conclusion, and the unit keeps no detected license its files were answered away from | I21 in `check_run_consistency.py`'s registry (no obligations read from a unit that leaves out a license a person answered for one of its files, and none from a license the scanner read that a person answered every file away from) |

## Count units

| Key | Name on screen | Origin |
|---|---|---|
| `unit.expressions.one` | expression | `expressions` in `stop_causes.UNITS` |
| `unit.expressions.many` | expressions | `expressions` in `stop_causes.UNITS` |
| `unit.files.one` | file | `files` in `stop_causes.UNITS` |
| `unit.files.many` | files | `files` in `stop_causes.UNITS` |
| `unit.flagged-names.one` | name | `flagged-names` in `stop_causes.UNITS` |
| `unit.flagged-names.many` | names | `flagged-names` in `stop_causes.UNITS` |
| `unit.violations.one` | disagreement | `violations` in `stop_causes.UNITS`; said as the sentence above the block says it, two records that should agree and do not |
| `unit.violations.many` | disagreements | `violations` in `stop_causes.UNITS`; said as the row above says it |
| `unit.findings.one` | finding | `findings` in `stop_causes.UNITS` |
| `unit.findings.many` | findings | `findings` in `stop_causes.UNITS` |
| `unit.licenses.one` | license | `licenses` in `stop_causes.UNITS` |
| `unit.licenses.many` | licenses | `licenses` in `stop_causes.UNITS` |
| `unit.notices.one` | notice | `notices` in `stop_causes.UNITS` |
| `unit.notices.many` | notices | `notices` in `stop_causes.UNITS` |
| `unit.names.one` | name missing | `names` in `stop_causes.UNITS` |
| `unit.names.many` | names missing | `names` in `stop_causes.UNITS` |
| `unit.steps.one` | step | `steps` in `stop_causes.UNITS` |
| `unit.steps.many` | steps | `steps` in `stop_causes.UNITS` |
| `unit.values.one` | value | `values` in `stop_causes.UNITS` |
| `unit.values.many` | values | `values` in `stop_causes.UNITS` |
| `unit.calls.one` | call | `calls` in `stop_causes.UNITS` |
| `unit.calls.many` | calls | `calls` in `stop_causes.UNITS` |

## Block title

**The title goes on the block's first line, above the dotted line that opens the block** (the one carrying the block's id, such as `[run/stopped]`). The tool that reads the block back and compares it starts from the line above that dotted line (`parse` in `screen_block.py`), so the title is compared byte for byte too.

| Key | Name on screen | Origin |
|---|---|---|
| `title.stopped` | Where this run stopped | The block title |
| `title.signed-substance` | What the signature names, by file | The block title; the files are those the attestation record's `deliverables` names |
| `title.not-yet-deliverable` | Not yet deliverable | The block title; `not_yet_deliverable` in the verification result schema |
| `title.signed-open` | This run's signature, and what is not yet deliverable | The block title; the screen after a signature that leaves the run open |
| `title.since-last-signature` | What changed since your last signature | The block title; a run a signature left open, signed again |
