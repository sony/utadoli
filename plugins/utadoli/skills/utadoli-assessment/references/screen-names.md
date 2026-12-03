<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the blocks of stage 8 assessment)

The screens of stage 8 assessment that lead to asking whether the software may be provided carry four blocks built by this tool, each on a screen of its own.

- **The block that lists, by name, what is emitted and what is not**, on the screen right before the approval. Obligations are emitted; what happens if they are not met is not. Each thing not emitted is listed beside the place to take it. Then what this answer rests on: the declared items no comparison looked at, and the obligation data and its version.
- **The block of what the obligation data says in its own words**, on the screen before that one. It carries the `COPYLEFT CLAUSE` and `PATENT HINTS` fields verbatim.
- **The compatibility block**. It gives, as values, what the compatibility matrix was asked and what came back. **Having no pair at all is given as a value too**: the verdict `YES` means both "compared and fine" and "there was nothing to compare against", and unless the block says which, the screen ends up stating something the run did not check.
- **The reach block**. It gives the reach value the run produced and which source said so. **Having no word that limits the scope is given as a value too**: for a license whose obligation data has no such word (most of them, MPL-2.0 among them), a silent screen leaves the orchestrator's sentences as the only thing said about reach, with nothing to hold them against.

A fifth block is put up only when the person asks what a condition would require (if they modify it, provide the source, offer it over a network):

- **The block of the obligation data's entry**. It prints each license's use cases as the obligation data has them, untranslated, and marks what this run recorded: which use case the declared distribution selected, and, under it, whether each condition held, did not hold (with the declared value that said no), or has no record in this run. **Having no record is given as a value too**, because a condition the run could not evaluate and one it never reached would otherwise both look unmarked.

**Every word inside these blocks is in this table.** The four tools that build them (`scripts/render_assessment_limits.py`, `scripts/render_compatibility.py`, `scripts/render_reach.py` and `scripts/render_obligation_entry.py`) read this table and keep no copy of it.

The other thing that goes into the blocks, **the places where the obligation data speaks in its own words, is shown as written**. Explanations go outside the block, written by the orchestrator.

## Group headings

| Key | Name on screen | Origin |
|---|---|---|
| `heading.emits` | Emitted | What is emitted and what is not, listed by name |
| `heading.not-emitted` | Not emitted, and where to take it | What was not received is named, each beside the place it goes; a mark asks for no judgment, it says where to take the item |
| `heading.quotes` | Where the obligation data speaks in its own words (verbatim) | Only the primary source's verbatim text is carried |
| `heading.rests-on` | What this answer rests on | The run's own premises, gathered on the screen right before the approval |

## Emitted, not emitted, and where to take it

| Key | Name on screen | Origin |
|---|---|---|
| `emits.obligation` | Obligations (what the license requires) | Stage 8 assessment goes as far as whether obligations apply |
| `not-emitted.consequence` | What follows if they are not met | This tool writes no causation |
| `not-emitted.legal-merits` | Whether it is legally sufficient | Legal sufficiency is not judged |
| `not-emitted.risk-rating` | How much risk your organization accepts | Applications one step removed go to `local-policy` |
| `not-emitted.own-code` | Whether it can be combined with your own code | The compatibility verdict covers the licenses inside each unit; the reader's own code is not in the run |
| `take-to.license-text` | The license text | The same shape as where the patent mark is taken |
| `take-to.local-policy` | Your organization's own open source rules | Where the organization lays its own judgment on top (`local-policy`); the name of the setting is not on screen, as a reader who has none would not know it |
| `take-to.legal` | Your organization's legal team | A judgment goes to the person who owns it |

## What this answer rests on

| Key | Name on screen | Origin |
|---|---|---|
| `rests-on.declaration-only` | Taken from your declaration only, not compared with the build | The declared items the comparison report calls unverifiable and no comparison looked at; the same derivation as the declared premise's screen |
| `rests-on.obligation-data` | Obligation data the obligations came from | `obligation_db.source` and `obligation_db.version` in the assessment result |
| `rests-on.none` | none | Every declared item was compared with the build, at least in part |

## States of a field, the OSADL note, the source label, and the titles of the limits and clauses blocks

| Key | Name on screen | Origin |
|---|---|---|
| `state.absent` | the obligation data has no such field for this license; that does not say the license has no such terms | A field that is absent is kept apart from one that was not read, and "no such field" is not read as no copyleft and no patent risk |
| `state.unreadable` | not shown here: there is no copy of the obligation data's original text | The copy with quotations is a separate file |
| `note.osadl` | Note in the obligation data | Notes OSADL itself added are primary sources too |
| `label.source` | Built from | A block carries its source, not a claim; shared by the blocks of this stage |
| `title.clauses` | What the obligation data says in its own words | The block title |
| `title.limits` | What this screen gives, and what it does not | The block title |

## Names in the compatibility block

| Key | Name on screen | Origin |
|---|---|---|
| `title.compatibility` | What the compatibility matrix was asked, and what came back | The block title |
| `label.concluded` | Concluded license | The expression stage 7 conclusion confirmed |
| `label.verdict` | Verdict | The five OSADL values gathered |
| `label.pairs` | Pairs compared | A verdict per pair, with direction |
| `label.matrix` | Version of the matrix consulted | The matrix fixed for the run is shared |
| `label.matrix-note` | Note on the matrix | Why it was not consulted is written in the note |
| `state.no-pair` | no pair in this unit, so the matrix was not consulted | Per unit: the case where `YES` means "not compared" is said as a value |
| `state.matrix-absent` | no matrix was consulted in this run | Per run: the run recorded no matrix, as when every unit carries a single license |
| `state.verdict-not-judged` | not judged, as no pair arose | Per unit, on the verdict line: a bare `YES` with no pair reads as "compared and fine" |
| `label.recorded` | recorded value | The value the record keeps (`YES`), shown beside the screen's wording |

## Names in the reach block

| Key | Name on screen | Origin |
|---|---|---|
| `title.reach` | What the run produced about reach | The block title |
| `label.reach` | Reach | The value the run produced, as it is |
| `label.said-by-db` | What the obligation data said | The first source: the pinned obligation database |
| `label.said-by-scanner` | The scanner's category | The second source: the license categories the scanner ships |
| `label.scope-words` | Words that limit the scope (the obligation data's original text) | The license's own words are shown untranslated |
| `label.disagreement` | the two sources disagree | A disagreement is shown as a value, not hidden |
| `state.no-scope-word` | none | Having no such word is said as a value, not left silent |
| `state.scanner-absent` | not taken in this run | Having only one source is kept apart from a disagreement |
| `state.db-absent` | this obligation database has no obligations for this license | Could not read is kept apart from read and found nothing |

**Names of the reach values** (they match the set of values the run produces, one to one).

| Key | Name on screen | Origin |
|---|---|---|
| `reach.network` | as far as users over a network | The path by which offering over a network raises the obligations |
| `reach.not-open-source` | the scanner does not classify it as OSS | The scanner's categories are used as they are |
| `reach.unidentified` | the license has not been identified | Not being able to identify it is kept as a fact |
| `reach.work` | as far as the combined work, with no stated limit | Having no limiting word is what this value means |
| `reach.library` | as far as the library itself | The obligation's wording carries a limit of scope: LGPL |
| `reach.file` | as far as the files carrying this license | The obligation data has no such word, and only the scanner's category says it |
| `reach.notice` | no reciprocity: no source to disclose; the license's other terms apply | Permissive. The name lists no terms: what the license asks differs with how a copy goes out, and the obligations screen reads it from the obligation data |
| `reach.none` | no obligation applies | No obligation fires at all |

## Names in the block of the obligation data's entry

| Key | Name on screen | Origin |
|---|---|---|
| `title.entry` | The obligation data's entry, as written, with what this run recorded | The block title |
| `label.unit` | Unit you provide | The unit the person asked about |
| `label.declared` | What the declaration said (the values the marks are read from) | The marks come from these values and from nothing else |
| `mark.use-case-selected` | this run: selected by the declared distribution form | Read from the run's license ranking, where the use-case keys are read once |
| `mark.use-case-not-selected` | this run: not selected, so nothing below was evaluated | Not selected is said as a value, not left unmarked |
| `mark.condition-holds` | this run: holds | An obligation under it fired |
| `mark.condition-does-not-hold` | this run: does not hold, by the declared value | The declared value that said no follows in brackets |
| `mark.condition-not-judged` | this run: not judged, so what sits under it is recorded as applying only if it holds | No declared value answers it; the obligations under it stay, marked conditional |
| `mark.condition-no-record` | this run: no record of this condition | Never reached is kept apart from does not hold and from not judged |

The block also uses `label.source` and `state.db-absent` from the tables above.

**Values of the obligation data itself** (field names such as `COPYLEFT CLAUSE` and `PATENT HINTS`, values such as `Yes` and `Questionable`, quoted sentences, and the text of OSADL's notes) are taken from the run's data and shown as they are: a block holds only values of the run's data, as they are, and names from this table.
