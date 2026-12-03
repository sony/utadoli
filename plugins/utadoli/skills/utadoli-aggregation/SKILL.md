---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-aggregation
description: >-
  Internal stage 6 (aggregation) of the utadoli pipeline. Rolls
  up the file-level detections (scan, via interpretation) into higher-granularity
  views -- per distribution-unit and per package -- using the trace-derived
  binary<->license correspondence. A pure factual summary: it does not select
  values, compose expressions, or judge confidence (that is conclusion). Unions
  are by reference (a normalized SPDX set plus source content_hashes); the
  copyright<->license pairings stay in the file findings. Also records
  declared-vs-detected discrepancies, the untraced upper bound, adapter gaps, and
  the bare-GNU-id distribution. Auto-advance gate. Normally invoked by the orchestrator;
  invoke directly only to re-run this single stage.
model: opus
effort: high
compatibility: >-
  Reads interpretation and dispatcher outputs from the run; no network or build.
  Deterministic transform; runs with the container python3.
metadata:
  role: stage
  stage: aggregation
  stage_number: 6
  gate: auto-advance
  preconditions:
    - interpretation succeeded
  status: implemented
---

# aggregation (stage 6)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

**Responsibility**: roll the file-level detections (scan, via interpretation)
into higher-granularity summary views -- per distribution-unit and per
package -- using the binary<->license correspondence from trace. The stage is
**fact aggregation only**: it does not select values, compose expressions, or
judge confidence (that is conclusion's; "do not bake in a magic number").
Unions are by reference: the actual license/copyright data is not copied, it is
recovered from `interpretation-result.json`'s `file_findings` by
`content_hash`, and the copyright<->license pairings stay there. Output schema:
`schemas/v1/aggregation-result.json`.

## Shared outer frame (every stage follows this)

This stage runs in a subagent. It does the work and stops; the orchestrator
finalizes, records the ledger, and runs the gate (orchestrator
`references/delegation.md`).

1. Read the inputs (run directory + prior outputs as path + content_hash).
2. **Re-hash each input** and compare. **Mismatch = fail closed.**
3. Validate inputs against their schema where one exists.
4. Do the stage work (below).
5. Write `.staging/stages/aggregation-result.json` (it lands at `stages/`) -- never overwrite a final file.
6. Return the **result-meta** JSON. Do not rename, edit the manifest, or gate.

## Inputs

- `interpretation-result.json` -- the normalized `file_findings` (per-file
  detections + roles), `declarations` (self-declarations), and `units`
  (distribution unit -> binaries -> involved files, joined to file_findings by
  `content_hash`).
- `dispatcher-result.json` -- the declared extraction status per ecosystem; used
  only to detect adapter gaps (zlib: `no-manifest`).

## Stage work (deterministic transform -> `aggregation-result.json`)

The transform is deterministic given the rules below; it is implemented as this
skill's `scripts/transform_aggregation.py` (stdlib only, 1:1 with the rules
here). It never selects, composes, or thresholds; markers (`kind: marker`)
never enter any `license_set`, and a detection the prior stage classified as a
clue (`match_type: license-clue`) goes to the `clues` vessel instead
of the union (a scan result without `match_type` carries no such tag, so
everything it detected stays in the union -- tolerant reader).

**Before any output, a file of the package itself with no scan record stops the
stage.** An involved file marked `not-scanned` whose `origin` is `upstream` or
`captured` went into a provided binary, yet stage 3 scan has no record of it; counting
on would leave its license out of the unit, the conclusion and the attribution
documents without anyone seeing it. The transform names each such file with its
unit and exits non-zero. `not-scanned` with `origin: build-environment` (a
header from another package -- zlib: all of them) is expected and does not stop. A
captured file is scanned once the source re-run has incorporated it and stage 3 scan
has run again, so on a normal run this check finds nothing; it is the catch for
what stage 3 scan's own check cannot see (its SKILL.md).

Seven outputs:

1. **`units` (unit x detected).** For each `distribution-scope` unit, fold its
   binaries: for the `traced`/`no-build` binaries, union the detections of their
   `involved_files` (join each `content_hash` to `file_findings`; take
   `kind: detection` `expression`s). `license_set` = that union; `sources` = the
   involved files that have a detection (path + content_hash, by reference).
   `trace_status` = the unit's aggregate (a single binary carries its own; binaries
   that disagree -> `mixed`, with the untraced part going to output 5). The
   source count is whatever trace recorded for that unit, and it grows when the
   source re-run incorporates a build-generated file, so an earlier pass's number
   is not the expected one.
2. **`package` (package x detected).** Union the detections over **all** scanned
   `file_findings` (no exclusion -- SPDX's `PackageLicenseInfoFromFiles`).
   `sources` = every file with a detection. Wider than the union of units (it
   includes doc/test/contrib files that are in no binary). Expect the package
   set to be both larger and more varied than any unit's: documentation, tests
   and contributed subtrees bring in licenses the provided code never carries.
   (A scan result without `match_type` folds some assertions into whole-file
   compound or neighbouring expressions; the per-match form surfaces each
   separately, so the two forms of the same scan do not yield the same set.)
3. **`clues`.** Carry the clue tags the prior stage classified (low-confidence
   partial matches kept out of the `license_set`). Do not judge confidence here.
   zlib: empty (no match is classified `license-clue`).
4. **`declared_vs_detected`.** Resolve each `declaration`'s `scope` by inheritance
   (nearest enclosing subtree > package; a file's own tag is not a declaration
   here, since interpretation records it as a detection) and compare the
   detected set against the covering declared, per unit and per package. Record
   both directions and **do not resolve**: `detected-not-declared` and
   `declared-not-detected`. A source with no notice inheriting an enclosing
   license file is **not** a discrepancy, and neither is one covered by a subtree declaration -- so the discrepancies that
   remain are typically the licenses of contributed and documentation files that
   no declaration reaches.
5. **`untraced_upper_bound`.** For `off`/`unable` units, give the conservative
   union of all materials as the upper bound; never narrow by guessing, never
   subtract sources assigned to traced units. zlib: empty (all traced).
6. **`adapter_gaps`.** Mark, by a deterministic predicate, detections whose
   location is inside a known manifest file while the dispatcher returned
   `no-declaration` for that ecosystem. A developer hint, not a block.
   zlib: empty (dispatcher returned `no-manifest`).
7. **`gnu_ambiguity`.** Tally the only/or-later/+ distribution of the bare GNU
   ids that interpretation flags ambiguous, as material for conclusion.
   Interpretation does not emit that flag, so the vessel is empty in every run;
   the transform fills it only from an input that carries the flag.

## Gate

Auto-advance: auto-advances when clean. Discrepancies (`declared_vs_detected`), any
degraded/untraced unit, and adapter gaps are **exceptions carried forward by
reference** to the next manual-approval gate (conclusion) with a stable id -- the stage
does not judge them. `exception_count` = the number carried, **counted per match**
-- one per detected-not-declared assertion, not one per folded expression. The
distinction is not academic: a form of the scan without `match_type` folds
some assertions into compound or neighbouring expressions, so the same package
carries fewer exceptions under it. What decides the count is the scan this stage
was given, never a figure carried over from another pass.
If this stage runs twice in one run (an interpretation re-run carries markers the
first pass had not seen yet), the count differs between the two ledger entries
and the later one is the run's; that is the ledger recording a change, not a
discrepancy to reconcile. An exception that still holds is re-carried, not
re-found: same id, `exception_count` counted per entry, and a `note` saying it is
unchanged (`references/gates.md`, Carrying exceptions).

**Do not expand the folded output by hand.** `declared_vs_detected` is folded one
entry per (scope, direction, expression) with every matching file hanging off it as
a `sources[]` cell, so the per-match list the count needs is one cell per
exception — 9 entries can carry 22 exceptions, for example. The expansion is
deterministic, so it is derived rather than built by eye:
`check_run_consistency`'s I12 computes it from the artifact and compares it
against what the gate carried, both the count and the id spelling. Take the list
from there rather than counting entries.
**This is the half I7 cannot see.** I7 compares the declared `exception_count`
against the length of the carried list, and this stage states both — so carrying the
folded 9 and declaring 9 satisfies I7 while breaking the rule above. I12 compares
against `declared_vs_detected` instead, which the stage does not get to restate.

The id form is `aggregation:declared_vs_detected[<scope>|<expression>|<path>]:<direction>`,
where `<scope>` is `scope_kind` alone, or `scope_kind:scope_target` when the entry
has a target (`references/gates.md` holds the general form and why it is stable).

## How to read the output

**This stage has no gate of its own, and that is why the guide is here.** Its
discrepancies are carried by reference to the next manual-approval gate
(conclusion), so the person who meets them is reading *this* file with the other
stage's screen in front of them. A run can carry more from here than from any
other stage (22 in the worked example below), so this is the artifact a reviewer
is most likely to open and the least likely to have been introduced to. Offer
the guide there and give it only on request (`references/gates.md`). Fill the
shape below with **this run's actual values**; the numbers quoted come from one
zlib run, as a worked example, not as expected values.

1. **What it is.** The detected licenses gathered two ways -- per distribution unit
   and over the whole scanned tree -- plus the comparison against what the
   authors declared. It gathers and compares; it selects nothing and resolves
   nothing.
2. **Where the answer is.** `units[].license_set` for what a provided binary's own
   files detect (example: `libz.so.1` -> `Zlib`, one id) and
   `package.license_set` for the whole tree (example: 11 ids).
   `declared_vs_detected` holds the comparison.
3. **What is easy to misread.**
   - **The package set is not the set for what is provided.** In the example,
     11 ids against one, in the same file. The wider set includes documentation, examples and contributed
     subtrees that are in no binary. A reviewer who reads `package` as "the
     answer" reports terms the provided software does not carry.
   - **The rows and the carried count answer different questions.**
     In the example, `declared_vs_detected` had 9 rows (one per expression) while the ledger
     recorded 22 exceptions (one per detected source). Both are right: one
     `GPL-2.0-or-later WITH GNAT-exception` row named 10 files. State both
     numbers whenever you cite either.
   - **"Files" is counted three ways.** In the example, the unit's
     `involved_files` in the prior stage were 123; 23 of them carry a detection, which is what `sources` holds;
     and `package.sources` was 97, out of 243 files the scan walked. None of the
     three is a subset check on the others.
   - **An empty vessel was examined.** `clues`, `untraced_upper_bound`,
     `adapter_gaps` and `gnu_ambiguity` were all empty; the first three each for a
     stated reason (no match classified as a clue, every unit traced, the dispatcher found no
     manifest). Empty says the question was asked and nothing landed, not that
     it was skipped. `gnu_ambiguity` is the exception: it is empty because
     interpretation does not flag bare GNU ids, so its question is not asked.
   - **The comparison is against the covering declaration, not a global list.**
     Each row's `declared_covering` is what inheritance resolved for that scope
     (nearest enclosing license file, then package; interpretation records no
     file-tag declarations).
     A source with no notice of its own, inheriting the enclosing license file,
     is not a discrepancy.
4. **How to re-check it.** Re-run `scripts/transform_aggregation.py` on the same
   `interpretation-result.json` and `dispatcher-result.json` and compare the
   bytes: the transform is deterministic, so the same inputs give the same
   bytes. Every entry in `sources` and in each row names a path with its content
   hash, so any single line can be opened and re-hashed.
5. **What it came from, where it goes.** It reads the prior stage's findings and
   the dispatcher's declarations -- both in its freshness key below. Stage 7 conclusion
   conclusion takes `package.license_set` as the candidate set for the package
   union, and the discrepancies recorded here are the material a person disposes
   of at that gate. An expression missing here is missing from the union
   proposal, and a discrepancy dropped here is one nobody is asked about.

## Freshness key

`inputs_hash` folds the components below; the orchestrator computes it with
`combine_inputs_hash.py --stage aggregation`. The **names are folded into the
hash**: pass each component under exactly its name here. The tool carries the
same rows and exits 2 on a name, a kind, or a missing required component that
disagrees with them.

| Component | Kind | Required | Value |
|---|---|---|---|
| `interpretation` | artifact | yes | the content hash of `interpretation-result.json` |
| `dispatcher` | artifact | yes | the content hash of `dispatcher-result.json` |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

A component takes the name of the stage that produced it, not the name of the
file that carries it. The same inputs are not re-aggregated automatically.

---
Normally invoked by the orchestrator; invoke directly only to re-run this single
stage against an existing run directory.
