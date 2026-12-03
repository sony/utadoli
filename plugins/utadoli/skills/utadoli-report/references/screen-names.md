<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the block on the first screen of stage 9 report's plan)

The first stop of stage 9 report opens on the screen that says what the deliverables will be built from. It carries one block built by this tool, `scripts/render_report_plan.py` in the orchestrator's skill. The block holds the conclusion, one line per distribution unit, and one table with a row per concluded licence. Each row gives how many obligations stage 8 assessment found for the licence, the file its text is taken from by default, the lines taken, and what kind of place that is. When the plan has any, the block also holds a second table of the documents at the top of the package put in whole or left out.

**Every word inside the block is in this table.** The tool reads it and keeps no copy of it.

What the screen says around the block -- that a licence with no obligation is still carried as its authors placed it -- is said by the orchestrator under the block (stage 9 report's `SKILL.md`, The first stop).

The origin column says where the name comes from.

## Names in the block

| Key | Name on screen | Origin |
|---|---|---|
| `title.built-from` | What it will be built from | the first screen of the first stop (`SKILL.md`, The first stop) |
| `label.concluded` | Concluded | stage 7 conclusion's value per distribution unit (`conclusion-result.json`) |
| `label.package-root` | Paths below are under | the directory the package was unpacked to in the run (`materials/upstream/`) |
| `label.source` | Source | the files the block was built from, by absolute path and content hash |
| `column.licence` | Licence | the attribution group's identifier (`report-plan.json`, `license_id`) |
| `column.obligations` | Obligations (assessment) | how many obligations `assessment-result.json` resolved for the licence |
| `column.file` | Text taken from | the default text's file (`report-plan.json`, the first option of the text row) |
| `column.lines` | Lines | the lines the build takes from that file |
| `column.kind` | Kind of place | the rank the ranked search gave the file (`license_text_source.py`, `TIER_NAMES`) |
| `state.no-obligation` | none | an obligation count of zero, said as a value |
| `state.whole-file` | the whole file | rank 1: a licence document is taken whole |
| `state.no-file` | none in the package | rank 5: no file carries the text or a line declaring it |
| `kind.root-document` | licence document at the package root | rank 1, the file directly under the package root |
| `kind.subdir-document` | licence document in a subdirectory | rank 1, a file below the package root |
| `kind.prose` | README or document page | rank 2 (`prose-carrying-the-full-text`) |
| `kind.header-comment` | header comment of a source file | rank 3 (`source-header-comment`) |
| `kind.declaration-lines` | lines declaring the licence | rank 4 (`licence-declaration-lines`) |
| `kind.nothing` | nothing stands in for the text | rank 5: `REPORT.md` hands the text to whoever provides the software |
| `label.documents` | Documents, each taken whole when put in | the plan's `legal-document` rows at the top of the package (`placed_after` heading) and those that go with no group |
| `column.document` | Document | the document's file (`report-plan.json`, the row's `path`) |
| `column.default` | By default | the rule's default on the row (`default`: include or leave-out) |
| `column.place` | Goes, when put in | where it goes in the attribution file (`placed_after`) |
| `state.put-in` | put in | the row's default `include` |
| `state.left-out` | left out | the row's default `leave-out` |
| `place.after-heading` | right after the heading | `placed_after` heading: a document at the top of the package |
| `place.after-groups` | after all the groups | `placed_after` absent: a document below the top with no provided file under its directory |
