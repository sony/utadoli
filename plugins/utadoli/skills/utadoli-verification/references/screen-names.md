<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Names shown on screen (the screen that closes the run)

The block on the screen stage 10 verification shows at the end of a run (§Close the gate by saying it is closed in `gates.md`, and step 7 of Recording in this SKILL.md) reads this table. **Every word inside that block is in this table.** The tool that builds the block (`render_run_closed.py`) reads this table and keeps no copy of it.

The verdict names are the values of `verdict` in the verdict record schema (`schemas/v1/verdict-record.json`), one row per value.

Explanations, reasons, what to do next and a word of thanks are **written by the orchestrator outside the block**; their wording is in step 7 of Recording in this SKILL.md.

The origin column says where the name comes from.

## Field names

| Key | Name on screen | Origin |
|---|---|---|
| `label.subject` | Subject | Put first so the reader need not read the subject off a path |
| `label.run-address` | Where the run is | Where the run is placed, and its name |
| `label.verdict` | Verdict | `verdict` in the verdict record schema |
| `label.decided-by` | Decided by | `decided_by` in the verdict record schema |
| `label.decided-at` | Decided at | `decided_at` in the verdict record schema |
| `label.attestation` | Signature record | `attestation` in the verdict record schema |
| `label.verdict-record` | Verdict record | The one record written whether or not it was signed |
| `label.state` | State of the run | That the run is over is given as a value |

## Value names

| Key | Name on screen | Origin |
|---|---|---|
| `value.verdict.signed` | signed | `signed` in `verdict` of the verdict record schema |
| `value.verdict.not-signed` | not signed | `not-signed` in `verdict` of the verdict record schema |
| `value.attestation.none` | none | A run that could not be signed gets no signature record |
| `value.state.closed` | closed | That the run is over is given as a value |

## Block title

**The title goes on the block's first line (above the opening rule)**, and it is compared byte for byte like the rest of the block. **It does not overlap the frame's label**: the label names what this screen does (says the run is over), and the title names what this block holds.

| Key | Name on screen | Origin |
|---|---|---|
| `title.closed` | This run's verdict, and where the records are | The block title |
