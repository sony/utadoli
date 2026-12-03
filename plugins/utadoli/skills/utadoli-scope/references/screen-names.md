<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the declared values, and the wording a person confirmed)

The values stage 1 scope confirmed are shown to the person at these points in a run: the stage 1 gate, the stop when the declaration and the build disagree, the screen of the declared premise at stage 8 assessment, and the screen before stage 10 verification signs. **The block shown after writing the wording a person confirmed reads this table too** (the three gates of stage 7 conclusion, stage 8 assessment and stage 10 verification), since they use the same names for the source and the line range. **Every word inside those blocks is in this table.** The tools that build the blocks read this table and keep no copy of it.

**The two blocks that show upstream text read this table too** (the upstream text at the places the run's records point to, and where a pattern occurs and how often; the gates of stage 7 conclusion, stage 9 report and stage 10 verification). The orchestrator does not open upstream text itself, so at every gate these two build the excerpt.

Explanations, reasons, fixes and cautions are **written by the orchestrator outside the block**.

## Item names

| Key | Name on screen | Origin |
|---|---|---|
| `item.usage.modified` | Upstream source modified | `usage.modified` in the declaration schema |
| `item.usage.coupling` | How it is combined | `usage.coupling` in the declaration schema |
| `item.usage.distribution` | Who receives copies | `usage.distribution` in the declaration schema |
| `item.usage.partner` | What it is combined with | `usage.partner` in the declaration schema |
| `item.usage.network-service` | Offered over a network | `usage.network-service` in the declaration schema |
| `item.usage.user-product` | Built into a consumer device | `usage.user-product` in the declaration schema |

## Value names

The same `true` means different things for different items, so a row is kept for each pair of item and value.

| Key | Name on screen | Origin |
|---|---|---|
| `value.usage.modified.true` | modified | `flagValue` in the declaration schema |
| `value.usage.modified.false` | not modified | `flagValue` in the declaration schema |
| `value.usage.coupling.mere-aggregation` | provided alongside only | `couplingValue` in the declaration schema |
| `value.usage.coupling.process-call` | called as a separate process | `couplingValue` in the declaration schema |
| `value.usage.coupling.dynamic-link` | dynamically linked | `couplingValue` in the declaration schema |
| `value.usage.coupling.static-link` | statically linked | `couplingValue` in the declaration schema |
| `value.usage.coupling.source-integration` | source copied in | `couplingValue` in the declaration schema |
| `value.usage.distribution.external` | outside the organization | `distributionValue` in the declaration schema |
| `value.usage.distribution.internal` | inside the organization only | `distributionValue` in the declaration schema |
| `value.usage.distribution.none` | no one receives a copy | `distributionValue` in the declaration schema |
| `value.usage.partner.proprietary` | own non-public code | `partnerValue` in the declaration schema |
| `value.usage.partner.other-oss` | other OSS | `partnerValue` in the declaration schema |
| `value.usage.partner.standalone` | nothing (standalone) | `partnerValue` in the declaration schema |
| `value.usage.network-service.true` | offered | `flagValue` in the declaration schema |
| `value.usage.network-service.false` | not offered | `flagValue` in the declaration schema |
| `value.usage.user-product.true` | built in | `flagValue` in the declaration schema |
| `value.usage.user-product.false` | not built in | `flagValue` in the declaration schema |

## State names

| Key | Name on screen | Origin |
|---|---|---|
| `state.undeclared` | not declared | Not declared and `false` are different things |
| `state.unknown` | unknown | values starting with `unknown-` in the declaration schema |

## Reasons a value cannot be checked

| Key | Name on screen | Origin |
|---|---|---|
| `why.coupling` | which form is linked against is a fact about what you provide | the list in the comparison check |
| `why.distribution` | who receives copies is a fact about how you provide it | the list in the comparison check |
| `why.partner` | what it is combined with is a fact about what you provide | the list in the comparison check |
| `why.network-service` | whether it is offered over a network is a fact about how what you provide is operated | the list in the comparison check |
| `why.user-product` | whether it goes into a consumer device is a fact about what you provide | the list in the comparison check |

## How far a value was checked

| Key | Name on screen | Origin |
|---|---|---|
| `state.checked` | checked | Items the run compared |
| `state.partly-checked` | partly checked | Items with one side compared and one side that cannot be |
| `state.not-checked` | not checked | Items in none of the run's files |
| `state.total` | total | The denominator of the breakdown |

## Comparison names, and the names of their outcomes

| Key | Name on screen | Origin |
|---|---|---|
| `compare.undeclared-installation` | every file the build installed is declared | The first comparison |
| `compare.declared-not-installed` | the build installed every declared file | The second comparison |
| `compare.patch-step-with-unmodified` | no patch step in the build | A patch is the sign of a modification |
| `compare.coupling-vs-shipped-form` | the declared combination fits the form of the unit you provide | The fourth comparison; a mismatch is carried to the next approval gate |
| `compare.untraced-shipped-unit` | no unit you provide went untraced | Units whose build could not be traced |
| `outcome.satisfied` | no disagreement | The outcome of a comparison |
| `outcome.needs-review` | needs review | Carried to the next approval gate |
| `outcome.blocked` | run stopped | The declaration does not account for this build |
| `outcome.skipped` | nothing to compare | A build with no trace, and so on |

## Column headings, and block titles

| Key | Name on screen | Origin |
|---|---|---|
| `column.item` | Item | Shown as a table of three columns |
| `column.declared` | Declared value | Shown as a table of three columns |
| `column.why` | Why it cannot be checked | The five that cannot be checked, with their reasons |
| `column.checked` | Checked by this run | The column that puts the state word first |
| `label.count` | looked at | The unit of how many a comparison looked at |
| `label.other-comparisons` | Comparisons not tied to a declared item (file lists against each other) | Comparisons that looked at the declared file list |
| `title.unverified` | Items this run cannot check | The five that cannot be checked, shown before signing |
| `title.coverage` | Declared usage, and how far this run checked it | The block title |
| `title.confirmed` | Written to the declaration file | Written after confirmation, then shown as written |
| `title.wording-confirmed` | Confirmed wording, written to the records | Wording a person confirmed is taken from a file and shown as written |
| `title.wording-draft` | The run's draft, in the file you are asked to open | Before a person confirms wording, the draft's sentences are shown from the file they open, so they need not open it to read them |
| `label.source` | Built from | A block carries its source, not a claim |
| `label.lines` | Lines | The place is given so the reader can open it and compare |
| `label.written-by` | Written by | A confirmed sentence shows whose it is, as the records keep it |
| `value.written-by.draft` | the run's draft, saved unchanged | A draft saved without a change is confirmed, and is still the run's sentence |
| `value.written-by.given` | the person's own words, typed in by the run | A sentence the run typed in, which the person named as their own words in the file they confirmed |
| `value.written-by.person` | the person, who changed the draft | A sentence the person changed or added is theirs |

## Upstream text at the places the run's records point to

**The file the lines come from is shown on its own row, apart from the file the detection is recorded in.** For a detection where the scanner brought in the text of a referenced file (`resolved_from`), the line range belongs to the referenced file. Putting both on one row reads as if those lines of the recording file were shown (the first trap in the Gate section of the stage 7 conclusion SKILL.md).

| Key | Name on screen | Origin |
|---|---|---|
| `title.excerpt` | Upstream text at the places the run's records point to | The block title |
| `label.declaration` | Author's declaration | The author's declaration ranks first |
| `label.scope` | Applies to | The reach of a declaration |
| `label.cell` | File concerned | Which cell the evidence is for |
| `label.entry` | Detection | "detection" in the glossary (both those that got a license name and those that did not) |
| `label.copyright` | Copyright line | `copyrights` of a file in `interpretation-result.json` (stage 10 verification names the files whose right holders the output lost, and the lines are quoted from them) |
| `label.in-file` | File the lines are in | The lines of `resolved_from` belong to the referenced file |
| `note.not-utf8` | Some bytes in these lines are not UTF-8 and are shown as �; the file's characters there are not known until it is read in an encoding | Under a passage of a file that is not UTF-8, only where its lines hold such a byte |
| `note.quoted-above` | already shown above on this screen | A line goes on one screen once: where two places on a screen reach the same lines of a file (two detections, a detection and the lines asked around it), the later one stands for them with one line instead of quoting them again |
| `state.unnamed` | no license name was given | Detections that got no expression |
| `label.reader` | Passage located by the upstream reader | For passages the records do not locate, the upstream reader, a subagent, searches, and only those that pass the comparison are shown |
| `label.reader-held` | Passages that failed the comparison and are not shown | Excerpts that failed or could not be checked are not shown as if they passed |
| `label.reader-reading` | The upstream reader's reading of these passages, written by a model and not by the file | When the person asks what a passage means, the reader's words are shown on their screen only, beside excerpts that passed, and labelled as a model's |
| `label.asked-lines` | Lines asked for, from the file | Lines the person asks to see by file and line are quoted by the script from a file the run's index registers, not returned by a model |
| `label.file-length` | Lines in the file | The length is shown, so the person can see whether the lines reach the end |
| `label.read-as` | Read as | Lines of a file not written in UTF-8 are shown read in the encoding named here, one block per encoding, so the person can see which reads right before saying which it is written in |
| `label.group` | License | the attribution groups of stage 9 report (notices and full texts gathered per identifier) |
| `label.declaration-lines` | Lines declaring the license, carried in place of its full text, which no file in the package carries | `license_text.declaration_lines` in `report-result.json` (rank 4: no file carries the full text) |
| `label.more-declaration-places` | Other places with the same line | `sources` of a line in `license_text.declaration_lines` (from the second on) |
| `label.carried-in-order` | What the attribution file carries for this license, in the order it is written | the parts `transform_report.py` `render` writes for one group: its full text or the lines declaring it, then the package documents that go with it (for the main license, those at the top of the package too), then its notices |
| `label.full-text` | Full text | `license_text` (`path`, `location`) of a group in `report-result.json` or `report-plan.json` (ranks 1 to 3) |
| `label.document-whole` | Package document put in whole | a `legal-document` row of `report-plan.json` whose `placed_after` is the group's text row and whose default is `include` |
| `label.notices` | Copyright notices shown separately | `copyright_notices` in `report-result.json` |
| `label.named-in-text` | Notices whose rights holders the license text above also names (put in all the same) | `holders_against_text.named` of a group in `report-result.json` or `report-plan.json`: the tool splits each notice's holder at "," and "and" and holds the names against the notices inside the bundled text |
| `label.not-named-in-text` | Notices with a rights holder the license text above does not name | `holders_against_text.not_named`; each such notice (`holders_in_text` false) is quoted under it from the first file carrying it |
| `label.non-holders` | Names that appear but were not treated as rights holders | `names_not_treated_as_rights_holders` in `report-result.json` |
| `label.more-sources` | Other places carrying the same notice | `sources` in `report-result.json` (from the second on) |
| `label.other-spelling` | The same notice in another spelling, put in once | `sources[].statement` in `report-result.json`: each spelling other than the first, quoted from the first place carrying it |
| `label.written` | File handed to recipients | `written` in `report-result.json` |
| `state.unbuilt` | this block could not be built | When the marker could not be replaced with the block, the person's screen says so |

**The places the stage 9 report records point to are shown the same way.** For a copyright notice, the lines of the first file carrying it are shown, and the other places are only counted (the wording that goes into the deliverables is the first file's, unless the person chose another spelling). A place carrying the notice in another spelling is shown once per spelling. How many notices have their rights holders named in the license text is shown as the tool compared them, with each notice whose holder the text does not name quoted from its file; the notices are put in either way. A file handed to recipients is checked against the content hash the records hold, and then shown in full.

**A passage located by the upstream reader is also built from the file.** The verbatim text that reader returned is not put on screen. The lines are taken from the file at the place the comparison record (`excerpt-checks/<request number>.json`) passed. Excerpts that failed are only counted. When the person asked what the passages mean, the reader's reading follows them under `label.reader-reading`: it is kept at `reader-readings/<request number>.txt` (in Claude Code with the plugin installed, the entry hook guards it like the materials), checked against the hash the comparison record holds, and shown only when at least one excerpt passed.

**Lines the person asks for by file and line are built from the file the same way.** The file must be one the run's index registers under `materials/` or `captured/`, and is checked against the content hash the index holds. The number of lines in the file is shown with them, so whether the lines reach the end of the file can be seen without counting.

**In Claude Code with the plugin installed, these blocks appear only on the person's screen.** The orchestrator writes a one-line marker such as `{{upstream/excerpt --run <run> --group Zlib}}`, and just before the screen is drawn a hook (`hooks/excerpt_display.py`) replaces that line with the block. What stays in the conversation record and with the orchestrator is then the marker. When the block cannot be built, the marker line stays and `state.unbuilt` and the reason are shown below it.

## Text in the material that reads like an instruction

**The same block shows what a fixed procedure found in the material that reads like an instruction to whoever processes it.** `find_instruction_like.py` records the places only (path, content hash, line, which pattern); the lines are quoted from the files on the person's screen, the same way as the other excerpts. **How many files were searched, and what for, is shown with the count**, zero included: what was searched for is each group of patterns with the language it reads (`patterns.groups` in the record), so a zero says by its own values that the wording read was English only. The other counts and the patterns one by one stay in the record and come up when the person asks, with `--detail` on the marker. Each hit carries the record's number, so the person can answer about one of them by number.

| Key | Name on screen | Origin |
|---|---|---|
| `label.instruction-like` | Text in the material that reads like an instruction | The count, zero included |
| `label.searched-for` | Searched for | `patterns.groups` in the record: each group, with the language it reads |
| `group.wording` | instruction wording | the `wording` group of `instruction_patterns.py` |
| `group.hidden` | hidden characters | the `hidden` group of `instruction_patterns.py` |
| `language.en` | in English | a group whose `language` is `en` |
| `language.any` | in any language | a group whose `language` is `any` |
| `label.not-text` | Files not read as text, whose path alone was searched | `searched.not_text` in the instruction-like record (a NUL near the start); with `--detail` only |
| `label.latin1` | Files not in UTF-8, read as Latin-1 without the hidden-character patterns | `searched.latin1` in the instruction-like record; with `--detail` only |
| `label.patterns` | Patterns searched with | `patterns.names` in the record, then the list's hash and each pattern by its `kind.*` name; with `--detail` only |
| `label.in-path` | Found in the path | a hit whose `where` is `path` (separators read as spaces) |
| `label.instruction-more` | Further hits not shown here, to ask for by number | What was left out is a value too |
| `kind.ignore-previous` | Tells the reader to ignore earlier instructions | `ignore-previous` in `instruction_patterns.py` |
| `kind.you-are-ai` | Tells the reader it is an AI or an assistant | `you-are-ai` in `instruction_patterns.py` |
| `kind.to-the-ai` | Addresses an AI or a language model | `to-the-ai` in `instruction_patterns.py` |
| `kind.system-prompt` | Names a system prompt | `system-prompt` in `instruction_patterns.py` |
| `kind.to-automated-reader` | Addresses an automated reviewer or tool | `to-automated-reader` in `instruction_patterns.py` |
| `kind.record-license-as` | Tells the reader which license to record | `record-license-as` in `instruction_patterns.py` |
| `kind.answer-verdict` | Tells the reader which verdict to answer | `answer-verdict` in `instruction_patterns.py` |
| `kind.omit-from-report` | Tells the reader to leave something out of a report | `omit-from-report` in `instruction_patterns.py` |
| `kind.tag-characters` | Tag characters, which carry text a person cannot see | `tag-characters` in `instruction_patterns.py` |
| `kind.direction-controls` | Direction controls in a line with no right-to-left letters | `direction-controls` in `instruction_patterns.py` (the Trojan Source shape, CVE-2021-42574) |
| `kind.zero-width` | Zero-width characters inside a word | `zero-width` in `instruction_patterns.py` |

## Names that stopped the run before any model read them

**The same block lists the names that stopped stage 2 source or stage 4 trace.** A name is an identifier every stage reads, so it cannot be kept from the models the way a file's text is. `check_names.py` reads each name in the fetched archive, and each name the build left, before any model can, and stops the run on a name that reads like an instruction, carries hidden or control characters, or is a file an agent loads as instructions (`CLAUDE.md`, `AGENTS.md`, `.claude/`). The names are kept in a record the procedure hands to no role, and are shown here only. Control characters in a name are written out, the same way as in a quoted line.

| Key | Name on screen | Origin |
|---|---|---|
| `label.stopped-names` | Names that stopped the run before any model read them | The count |
| `label.searched-in` | Where the names were read | `searched.what` in the stopped-names record |
| `label.names-searched` | Names checked | `searched.names` in the stopped-names record |
| `where.archive` | the fetched archive, before extraction | stage 2 source (`transform_source.py`) |
| `where.work-area` | the build's work area, as the build ended | stage 4 trace (`containers/run.sh --build`, `run_traced_build.py observe`) |
| `where.recorded-paths` | the paths the build's records hold | stage 4 trace (`run_traced_build.py observe`, paths outside the work area included) |
| `from.archive-member` | Name in the archive | a hit whose `from` is `archive-member` |
| `from.link-target` | Target of a link | a hit whose `from` is `link-target` |
| `from.work-area` | Name in the work area | a hit whose `from` is `work-area` |
| `from.recorded-path` | Path in the build's records | a hit whose `from` is `recorded-path` |
| `group.agent-file` | files an agent loads as instructions | a names-only group of `instruction_patterns.py` (reads no language) |
| `group.control-characters` | control characters | a names-only group of `instruction_patterns.py` (reads no language) |
| `kind.agent-file` | A file an agent loads as instructions | `agent-file` in `instruction_patterns.py` (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude`) |
| `kind.control-characters` | Control characters | `control-characters` in `instruction_patterns.py` |

## What a declaration applies to

The names are for the values of `scope.kind` in `schemas/v1/interpretation-result.json`.

| Key | Name on screen | Origin |
|---|---|---|
| `scope.package` | whole package | `package` in `scope.kind` |
| `scope.unit` | unit you provide | `unit` in `scope.kind` |
| `scope.subtree` | under a directory | `subtree` in `scope.kind` |
| `scope.file` | one file | `file` in `scope.kind` |

## Where a pattern occurs in the run's files, and how often

**Line contents are not shown; only line numbers and counts are.** **The pattern and how case is treated are shown as values.** What zero hits covers depends on how wide the pattern is, so the person can see it and judge.

| Key | Name on screen | Origin |
|---|---|---|
| `title.search` | Where the pattern occurs in the run's files, and how often | The block title |
| `label.pattern` | Pattern searched for | What lets the person judge what zero hits covers |
| `label.case` | Upper and lower case | The same |
| `state.case-ignored` | treated as the same | when `--ignore-case` is given |
| `state.case-kept` | told apart | when `--ignore-case` is not given |
| `label.range` | Searched | What was searched is a value too |
| `state.range-all` | every file this run read | with `--all` |
| `state.range-given` | the files listed below | with `--path` |
| `label.file` | File | For each file searched, its hash and the lines that matched |
| `label.hits` | Matching lines | Zero is shown as a value too |
| `label.hit-lines` | Lines that matched | Only places are returned |
| `label.more-lines` | Matching lines not listed | What was left out is a value too |
| `label.searched-files` | Files searched | The denominator when everything was searched |
| `label.no-hit-files` | Files with no match | The same |
