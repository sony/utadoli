---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-scan
description: >-
  Internal stage 3 (scan) of the utadoli pipeline. Runs a static
  license scan (ScanCode) over the whole fixed material set and emits file-level
  detection facts (licenses and copyrights, with locations). Detection only -- no
  resolution. Auto-advance gate. Normally invoked by the orchestrator; invoke directly
  only to re-run this single stage against an existing run directory.
model: opus
effort: high
compatibility: >-
  Runs ScanCode from the pinned toolchain container over materials/. Read-only
  with respect to the source; writes one result file. No network.
metadata:
  role: stage
  stage: scan
  stage_number: 3
  gate: auto-advance
  preconditions:
    - source succeeded
  status: implemented
---

# scan (stage 3)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

**Responsibility**: run a static license scan over the fixed material set and
emit file-level detection facts. scan **detects**; it does not decide whether a
detection is a false or excess positive (that is later stages).

## Shared outer frame (every stage follows this)

This stage runs in a subagent. It does the work and stops; the orchestrator
finalizes, records the ledger, and runs the gate (orchestrator
`references/delegation.md`).

1. Read the inputs the orchestrator passed (run directory + the `materials/`
   partition hashes as content_hash). **scan takes nothing from scope.**
2. **Re-hash the materials** and compare. **Mismatch = fail closed.**
3. Validate inputs against their schema where one exists.
4. Do the stage work (below).
5. Write `.staging/stages/scan-result.json` (it lands at `stages/`) — never overwrite a final file.
6. Return the **result-meta** JSON.

## Stage work

Scan **all files** in `materials/` — no excludes (excludes apply only at the
assessment stage); scan does not map files to distribution units (that is
aggregation). **This holds on a re-run too**: `scan-result.json` is one document
covering every file, so scanning only what was just incorporated and writing that
out drops the verdicts for everything else. Nothing downstream would stop it —
the schema asks for no count, so the acceptance check passes and interpretation
carries files with no per-file verdict, which is exactly the defect the
incorporation re-run exists to fix. In v1 the scanner is ScanCode Toolkit, run
from the container, e.g.

```
scancode --license --copyright --info --classify --license-text --license-references \
  --json-pp .staging/tmp/scan-result.raw.json --processes 4 materials/
```

**`--classify` is what lets stage 9 report offer the package's own legal
documents.** It adds the scanner's own classification of each file
(`is_legal`, `is_readme`, `is_top_level` and the like) to the file's entry, which
this stage keeps whole in `raw_output`. Stage 9 report reads `is_legal` to put a
`NOTICE`, a `COPYING` or a `PATENTS` at the top of the package into its plan as
a document to put in whole, and `is_community` to offer an `AUTHORS` and its
fellows (the scanner decides both from the file name, as it does for source).
A scan without it still works: those documents are then offered only on what
they carry or, for a list of authors, on what stage 5 interpretation reads from
its lines, and the legal files are left out by default.

**`--license-references` is what makes the scanner publish what it knows, and
this stage reads both blocks it adds.** They are not the same block and they do
not carry the same thing:

- `license_references`, per license **key**: its own license category, whether it
  flags the key as unidentified (`is_unknown`) or as a rule that names only a
  family (`is_generic`), and the page that explains it. Stage 5 interpretation
  decides marker-or-detection from those instead of from a key list this
  tool keeps, and the human gate reads them out beside a held marker.
- `license_rule_references`, per **rule** identifier: the six match-nature flags
  (full text, notice, reference, tag, intro, clue) and the rule's own SPDX
  expression. Stage 7 conclusion's confidence ranking keys on the flags.

The option leaves the per-file results and the detection list byte-identical, so
nothing else in this stage changes.

**The flags come from this option, not from the scanner's own rule database,
and that is why the option is not optional here.** The stage does not read the
database on disk (the container's `licensedcode/data` directory). A raw output produced without the option therefore **stops** this stage: the
flags are hand labels nothing else carries, and carrying on without them would
leave every match unclassifiable and weaken stage 7 conclusion without saying so. The facts
block is different -- absent, stage 5 interpretation falls back to its known-key set -- so its
absence does not stop anything.

**The raw output is scratch, so it goes under `.staging/tmp/`, not at the
`.staging/` root.** `delegation.md` puts every file that is not awaiting finalize
there — a scanner's raw output before normalization is its example — and keeps it
out of `written[]`, so it never lands in the run. Dropping it beside the real
staged outputs is what makes a later reader ask whether finalize missed a file.

(the option string actually passed is the `scan-options` row of the freshness
key below). Then normalize into
`scan-result.json` with three layers per file; the normalization is
implemented as this skill's `scripts/transform_scan.py` (stdlib only, 1:1
with the rules here; every value it carries over comes from the raw output,
none from the scanner's files on disk -- the one other thing it reads is the
list of files in `materials/`, for the check below):

```
python3 scripts/transform_scan.py --raw .staging/tmp/scan-result.raw.json \
  --materials materials --out .staging/stages/scan-result.json
```

**Every file in `materials/` has a record, or the stage stops.** The scanner
leaves some files out of its output without an error, and a file with no record
drops out of every later stage without anyone seeing it: interpretation marks it
`not-scanned`, aggregation does not count it, and conclusion has no row to ask
about, so its license is missing from the conclusion and the attribution
documents. The transform therefore compares the regular files under
`materials/` with the output's `type: file` records:

- **A file with a record** goes on as below.
- **A file with no record whose path has a segment among the version-control
  names the pinned scanner always skips** (`.git`, `.gitignore`,
  `.gitattributes`, `CVS` and their fellows, matched on any segment, case
  folded, as the scanner does) is written to `skipped_files` with its
  content hash and the name, and the stage goes on. These are not clearance
  material and no compiler opens them, so the scanner is not made to read them.
  Should one still end up in a provided binary, interpretation marks it
  `not-scanned` and aggregation stops on it.
- **Any other file with no record stops the stage**, naming the files. The list
  of names is copied from the pinned scanner: a version that skips a new name
  lands that name here, so the change is never silent.

Symbolic links and other special files are not compared: the scanner does not
read them and the run's own hashing does not count them. An empty file is read
by the scanner but given no checksum (all three are null); the transform gives it
the hash of zero bytes.

1. **Common, scanner-independent fields**: the raw detected license id string
   (`license`), the `scanner`, and the `location` (line range). `location` is
   **required** so the copyright<->license pairing can be reconstructed. Per
   file, also carry `percentage_of_license_text` when the scanner reports it
   (an auxiliary signal only — it cannot by itself tell a genuine short grant
   from a one-line reference).
2. **A small scanner-specific block**: only the few values later stages key on
   (`score`, `match_coverage`, `rule`, `matcher`, the match-nature fields and
   the scanner's own facts about the matched key, both below) — not a full copy
   of the raw output.
3. **The attached raw output**: the scanner's per-file raw JSON kept whole (the
   primary fact; matched text, lines, copyrights).

**Match nature and the scanner's SPDX.** Per match, bake
into the scanner block:

- The rule's **nature flags** (`is_license_text`, `is_license_notice`,
  `is_license_reference`, `is_license_tag`, `is_license_intro`,
  `is_license_clue`) — hand-labeled in the scanner's rule database, and
  absent from the per-file output, but published in the raw output's own
  `license_rule_references` block: look each match's `rule_identifier` up there
  (the labels are the pinned container's, whichever door they arrive
  through). A `.LICENSE` rule arrives with `is_license_text` already true, so
  nothing is baked. An identifier the block does not list gets no flags, which
  later stages read as unclassifiable rather than as all-false.
- **`from_file`**: which file's content the match came from. ScanCode follows
  "see elsewhere" references and reports the referenced file's text as a
  detection on the referring file (with the *referenced* file's line numbers) —
  when `from_file` differs from the scanned path, the match is such a
  brought-in text (an apparent full text) and later stages must not treat it
  as the scanned file's own body match.
- **`rule_relevance`** and `matched_length` (auxiliary size signals).
- **`license_expression_spdx`**: the scanner's own SPDX expression for this
  match (layer-1 `license` stays the scanner key). Interpretation uses it as
  the first source when normalizing to SPDX, so no later stage has
  to open the raw output just to get the SPDX form.
- **The scanner's own facts about the matched key** (`category`, `is_unknown`,
  `is_generic`, `licensedb_url`), copied from the raw output's own
  `license_references` block, which the invocation above asks for.
  Copy them only when the match's expression is a single key: a compound
  expression (AND/OR/WITH) is a combination of identified licenses, not a key
  whose family is in doubt. A raw output produced without that option carries
  no facts, and then the four fields are simply absent —
  stage 5 interpretation falls back to its known-key set.

scan only carries these; the normalization to `match_type` is interpretation's,
and the confidence category is conclusion's. Changing scan options (e.g. adding
reference output) changes the freshness key, so old and new results never mix.

Emit **copyrights in parallel** (`statement`, `holder`, `scanner`, `location`),
so that author and license can be paired later; `location` is required on both so
the pairing is recoverable by proximity (do not assert the pairing here — that is
interpretation/conclusion). Carry scanner pseudo-ids and markers (`unknown`,
`unknown-license-reference`, `generic-cla`, `LicenseRef-...`) **verbatim** in
`license`; their meaning and SPDX normalization are interpretation's job. Capture
both confident detections and below-threshold clues; do not drop by confidence.

Every file/unit gets a `scan_status`. `transform_scan.py` derives it from the
scanner's per-file errors: `scanned` when there are none, `timeout` when one
says so, and `scanner-crashed` for any other error. The schema also lists
`parse-error` and `decode-failed`, which `transform_scan.py` does not produce. Anything
not `scanned` is excluded from a
complete-coverage claim and surfaced as a `markers` entry with
`completeness: partial`.

Patents are out of scope for scanning (license-embedded patent clauses are caught
by the license detection; a standalone `PATENTS` file is picked up as a file and
recognized later by interpretation).

## Auto-advance gate

Auto-advances when clean. Degraded `scan_status` values are exceptions carried
forward to the next manual-approval gate; a scanner crash over the whole set fails closed.

## How to read the output

**This stage has no gate of its own.** A degraded `scan_status` is carried by
reference to the next manual-approval gate, so the person disposing of it is
reading this file. Offer the guide there and give it only on request
(`references/gates.md`). Fill the shape with **this run's actual values**; the
numbers below are from one zlib run, as a worked example.

1. **What it is.** Every file the scanner walked, with what it found in each --
   in three layers: scanner-independent fields, a small scanner-specific block,
   and the raw per-file output kept whole. Detection only: it resolves nothing.
2. **Where the answer is.** `scanned_files[].licenses` (example: 134 entries over
   98 of 243 files) and `.copyrights` (141 entries, 140 with a holder joined).
   `scan_status` says whether the file was actually scanned (example: all 243
   `scanned`).
3. **What is easy to misread.**
   - **Silence is a result.** In the example, 145 of the 243 files carry no
     license entry. That
     is the scanner saying it found nothing there, not a file it skipped --
     `scan_status` is where a failed scan would show, and `skipped_files` lists
     the files the scanner left out by name (example: absent, none skipped). A
     file with no record of either kind would have stopped the stage.
   - **Confident detections and bare clues sit in the same array.** Nothing is dropped by a confidence threshold here; the entry's own fields say which it is, and turning that into a marker-or-detection judgement belongs to stage 5 interpretation.
   - **`percentage_of_license_text` is not on every file** (example: 120 of
     243). It appears where
     a licence or a copyright was found. Its absence is not "not examined".
     `raw_output` is on every file: a file with neither still carries the
     scanner's author lines, its classification and whether it is source,
     which stage 5 interpretation and stage 9 report read.
   - **`percentage_of_license_text` cannot carry a decision.** A genuine short
     grant and a one-line reference land in the same band, which is why the
     confidence judgement reads the match's nature instead.
   - **A copyright without a holder is not an error.** The holder is joined only
     when its line range equals the statement's (example: 140 of 141). The
     unjoined one is left for a later stage to pair by proximity rather than
     asserted here.
4. **How to re-check it.** Each entry names its file, and the manifest's file
   index carries that file's content hash: re-hash and compare. **The scan
   itself is not reproducible from the run alone** -- the raw scanner invocation
   output is not kept outside the per-file copies -- so re-running the
   scanner in the pinned container is what reproduces it.
5. **What it came from, where it goes.** The materials tree, the pinned scanner and its license data, and the invocation options (its freshness key below -- change an option and this artifact is legitimately different). stage 5 interpretation normalises what is here; nothing later re-reads the scanner.

## Freshness key

`inputs_hash` folds the components below; the orchestrator computes it with
`combine_inputs_hash.py --stage scan`. The **names are folded into the hash**:
pass each component under exactly its name here. The tool carries the same rows
and exits 2 on a name, a kind, or a missing required component that disagrees with
them.

| Component | Kind | Required | Value |
|---|---|---|---|
| `materials/upstream` | tree | yes | the partition's tree hash |
| `materials/build-generated` | tree | no | the incorporated captured files; absent on the first pass |
| `scancode` | tool-version | yes | line 1 of `scancode --version`, verbatim: `ScanCode version: <version>` |
| `license-db` | tool-version | yes | line 3 of the same output, verbatim: `SPDX License list version: <version>` |
| `scan-options` | options | yes | the invocation options as one string: `--license --copyright --info --classify --license-text --license-references --json-pp --processes 4` |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

`materials/build-generated` does not exist on the first pass, because trace has
not produced anything yet. So the first scan folds four components and the
re-scan folds five: that difference is what makes the re-scan run, and it is the
intended behaviour rather than a gap.

`license-db` is the license data the scanner ships. The toolchain block does not
carry it, so read it from the tool itself. **The line read is a stand-in, and the
component name says the thing it stands for**: what changes a scan's answers is
the rule database, and what that line reports is the SPDX license list the build
was made against. They move together in practice — a scanner build carries one
rule database and one list version — but they are not the same thing. Versions
are pinned by the container and recorded **in `inputs`** (kind `tool-version`)
— not in a separate ledger field, so there is one source of truth and a
scanner-version drift cannot arise. The same input with the same scanner is not re-scanned;
a new scanner version in the image changes this key, and that re-scans.

`--processes` is folded with everything else even though it does not change what
the scanner finds. One string — the one actually passed — leaves no gap between
the options that were hashed and the options that ran. Changing it re-scans, as
a new scanner version does.

---
Normally invoked by the orchestrator; invoke directly only to re-run this single
stage against an existing run directory.
