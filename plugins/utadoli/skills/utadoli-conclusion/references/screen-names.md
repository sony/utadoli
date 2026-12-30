<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the blocks of stage 7 conclusion)

The screens of stage 7 conclusion that ask for a judgment carry three blocks built by the tools that read this table. The two blocks that show upstream text (the upstream text at the places the run's records point to, and where a pattern occurs and how often) go on the same screens; their names are in the stage 1 scope table.

- **The block that says which judgment to look at first**. It gives, as values, the order the run decided and why each item is where it is, its burden, its marks and the assumptions it declares. **The run decides the order, so the screen shows it as the run's values**, and what is said on screen about the order can be held against the run's records.
- **The block that says what the gate approves once**. It gives, as values, how many cells the script settled, the license concluded for each unit you provide, and how the script settled the cells. It also gives which conditions were checked over every decided cell and how many cells each moved to be asked one at a time, and which files were sampled. **This one approval covers most of the package**, so what it covers has to be on screen as the run's values before it is asked for.
- **The block of values the scanner read for one file**. It gives, as values, whether the scanner read the file, how many detections got a license name, how many did not and what they were, how many copyright notices there are, and how much of the file is license text. **The unit of each count belongs to the name** (the name says what is counted, such as "Detections with a license name", and the value is a bare number), so the tool holds no words of its own. **The run holds these five, so a screen that says them in its own words can disagree with them**: for a file with one detection that got no license name, saying "this file has no license detection at all".

**Every word inside these blocks is in this table.** The two tools that build them (`scripts/render_conclusion_ranking.py` and `scripts/render_file_evidence.py`) read this table and keep no copy of it.

The other thing that goes into the blocks, **values the run states in its own words, is shown as written**. Why an item is where it is, what a burden says and what a mark says are values the run built, and they are shown as they are, not translated. Explanations go outside the block, written by the orchestrator.

The origin column says where the name comes from.

## Block titles, and row labels

| Key | Name on screen | Origin |
|---|---|---|
| `title.ranking` | Which judgment to look at first (the order the run decided) | The block title |
| `label.rank` | Rank | Ties are shown as one rank |
| `label.rank-size` | Items at this rank | How many rows share the rank |
| `label.state` | State | A state row carries a label, as a value row does |
| `label.concluded` | Concluded license | The expression stage 7 conclusion confirmed |
| `label.cells` | Files | How many files one rank gathers (each row of the ordering is one file) |
| `label.burden` | What complying takes | The title of the burden table |
| `label.why-here` | Why it is in this place | The axes of the order, given as values |
| `label.asked-alone` | Asked one file at a time because | The reasons the ordering records for asking a cell by itself; the sentence is the run's |
| `label.marks` | Marks | A mark asks for no judgment; it says where to take the item |
| `label.assumptions` | Assumptions made | Assumptions are shown as assumptions, not as findings |
| `label.policy` | Decided by the organization's policy | Where the organization lays its own judgment on top (`local-policy`) |
| `label.source` | Built from | A block carries its source, not a claim |

## States of a field

| Key | Name on screen | Origin |
|---|---|---|
| `state.no-mark` | no mark fired | An absence is a value too |
| `state.no-assumption` | no assumption made | An absence is a value too |
| `state.not-in-unit` | not in a unit you provide | The axis that puts what is provided first |
| `state.needs-person` | a decision is left to a person | The axis that puts what a person decides first |
| `state.machine-overrode` | the script took the detection over a conflicting inherited value | The axis that puts a judgment that overrode a conflict before a plain one |

## What the gate approves once

The cells the script settled and no condition moved are approved once, on a screen of their own after the last one asked about. This block says, as values, what that one approval covers and what was checked before it.

| Key | Name on screen | Origin |
|---|---|---|
| `title.settled` | What you approve once (what the script settled) | The block title |
| `label.decided-cells` | Files the script decided | Every decided file cell this gate asks about, before the conditions were checked |
| `label.not-asked-cells` | Files not asked about | Files neither built into a distribution unit nor the source of a licence's full text; the line under it says why |
| `label.not-asked-undecided` | of which the script could not settle | Recorded as NOASSERTION, not asked |
| `label.asked-cells` | Files asked one at a time | The cells on the screens before this one |
| `label.settled-cells` | Files approved once | The cells this approval covers |
| `label.units-settled` | Units you provide, approved once | The unit conclusions this approval covers; the obligations are worked out from them |
| `label.units-alone` | Units you provide, asked by themselves (not in this approval) | The units whose license the script could not settle, or the person gave |
| `label.unit` | Unit | The name declared in stage 1 scope |
| `label.settled-by` | How the script settled them | One entry per way of settling, with the run's sentence for it |
| `label.sampled` | Sampled | How many of that way's cells are in the sample |
| `label.conditions` | Checked over every decided cell, and moved to be asked one at a time | The conditions under which a way of settling would be wrong |
| `label.moved` | Files moved | How many cells the condition moved |
| `state.not-checked` | not checked in this run | A condition the run had no record to check against |
| `label.returned-by-sample` | Asked one at a time after a sample was found wrong | A way of settling the person found wrong in the sample |
| `label.sample` | Files sampled for you to check | The files whose own text is shown after this block |
| `label.sample-rule` | How they were chosen | The rule is the script's, not the run's |
| `label.content-hash` | Content hash | The file shown is the file the record names |
| `state.none` | none | An absence is a value too |

## What an assumption and an organization policy hold

An assumption (`assumptions`) and an organization policy (`policy`) are made of several parts. Their contents are not listed as they are; each part is shown under its own name.

| Key | Name on screen | Origin |
|---|---|---|
| `label.assumes` | Assumption | Assumptions are shown apart from findings |
| `label.assumption-source` | Source of the assumption | The primary source is named |
| `label.assumption-quote` | Text of the source | The text is shown as it is, not translated |
| `label.not-observed` | Not looked at by this tool | Says which axis was not read |
| `label.policy-effect` | Decided by the policy | The organization's judgment is shown as such, not as the script's |
| `label.policy-said` | The organization's own text | The organization's text is shown apart from the clause it cites |
| `label.policy-clause` | Text of the clause the organization cites | The clause is shown as it is, not translated |
| `label.policy-clause-source` | Source of the clause | The primary source is named |

## The seven burden names

**The rows follow `BURDEN_ORDER` in `scripts/license_tier.py`**, one row per entry, in its order. Five are burdens, and two are cases where the burden cannot be decided. Those two come second and third not because they are less risky but because their burden is not measured.

| Key | Name on screen | Origin |
|---|---|---|
| `burden.whole-product` | Disclose source, plus install information or an offer to network users | A burden: the GPLv3 family in a consumer device (the source, plus the Installation Information of GPLv3 §6), or the AGPL offered over a network when you modified it or do not know whether you did (the source, offered to users who interact with it remotely, AGPL-3.0 §13, which attaches the offer to a modified version) |
| `burden.not-open-source` | Possibly not open source | Burden cannot be decided: the scanner puts the license outside open source |
| `burden.unidentified` | No obligation checklist to read | Burden cannot be decided: no obligation checklist can be looked up for the identifier |
| `burden.own-source` | Disclose your own non-public source | A burden: copyleft over the combined work, actually combined with your non-public source |
| `burden.oss-source` | Disclose that OSS's source only | A burden: copyleft that stops at the component, the LGPL linked dynamically, or plain bundling |
| `burden.notices` | No source to disclose; other terms apply | A burden: a license with no reciprocity (permissive). The name lists no terms: what the license asks differs with how a copy goes out, and the obligations screen reads it from the obligation data |
| `burden.none` | No obligation is listed | A burden: no obligation in the obligation data fires, or the run declares that no copies are distributed. The name says what the list holds, not what the license asks |

## Values the scanner read for one file

**The word "clue" is not used.** It already has two meanings in this tool: the glossary uses "detection" as the wider word, covering both high-confidence detections and clues, while stage 6 aggregation puts only those whose `match_type` is `license-clue` into its bin of clues. In the same run, that bin can hold zero while this block counts one. **The same word would give two numbers, so the row names say what was counted.** Both are detections, as the glossary says.

| Key | Name on screen | Origin |
|---|---|---|
| `title.file-evidence` | Values the scanner read for this file | The block title |
| `label.file` | File | Shown when one file is shown |
| `label.scan-status` | Read by the scanner | The first row of the table |
| `label.named-detections` | Detections with a license name | `kind` is `detection`: those that got an expression |
| `label.unnamed-detections` | Detections without a license name | `kind` is `marker`: those that got no expression |
| `label.lines` | Lines | Where each detection is: the place in the file, or in the file the lines were taken from |
| `label.lines-in` | taken from the file | The lines are another file's: the scanner brought that file's text in, and the place is in that file |
| `label.points-to` | These words point to | The file names the scanner's rule for these words sends the reader to (`referenced_filenames`): why another file's text came in |
| `label.scanner-answer` | The scanner's answer for the whole file | `detected_license_expression_spdx` in the scanner's raw output: what the scanner made of all its matches in the file together |
| `label.coverage` | of the scanner's rule matched | `match_coverage`: how much of the scanner's rule the file's words matched. Under 100 the words only resemble the rule |
| `match.license-text` | full license text | `match_type` `license-text` |
| `match.license-notice` | license notice | `match_type` `license-notice`: words that state the license, short of its full text |
| `match.license-reference` | words that name or point to a license | `match_type` `license-reference` |
| `match.license-tag` | license tag | `match_type` `license-tag`: a structured tag such as SPDX-License-Identifier |
| `match.license-intro` | words that introduce a license | `match_type` `license-intro` |
| `match.license-clue` | a weak sign of a license | `match_type` `license-clue` |
| `match.unknown` | kind of words not recorded | `match_type` `unknown`: the scanner's rule carried no flag |
| `label.copyrights` | Copyright notices | The fourth row of the table |
| `label.license-text-share` | Share of license text | The fifth row of the table |

## Scan states

The rows are the values of `scan_status` in `schemas/v1/scan-result.json`, one row per value.

| Key | Name on screen | Origin |
|---|---|---|
| `state.scanned` | read | `scanned` in `scan_status` |
| `state.parse-error` | not read (the contents could not be parsed) | `parse-error` in `scan_status` |
| `state.timeout` | not read (timed out) | `timeout` in `scan_status` |
| `state.decode-failed` | not read (the characters could not be decoded) | `decode-failed` in `scan_status` |
| `state.scanner-crashed` | not read (the scanner stopped partway) | `scanner-crashed` in `scan_status` |
| `state.not-recorded` | not recorded by this run | An absence is a value too |
