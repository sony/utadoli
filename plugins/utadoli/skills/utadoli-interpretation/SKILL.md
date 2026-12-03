---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-interpretation
description: >-
  Internal stage 5 (interpretation) of the utadoli pipeline.
  Makes raw detections and declarations comparable: normalizes scanner ids to
  current SPDX, classifies scanner markers by nature, flags legal-document roles,
  records self-declarations, and joins the as-built file set (trace) to the
  detections (scan) by content hash -- without selecting values. Auto-advance gate.
  Normally invoked by the orchestrator; invoke directly only to re-run this stage.
model: opus
effort: high
compatibility: >-
  Reads scan, trace, and dispatcher outputs plus distribution-scope from the run;
  no network or build. Deterministic transform; runs with the container python3.
metadata:
  role: stage
  stage: interpretation
  stage_number: 5
  gate: auto-advance
  preconditions:
    - scan, trace, and dispatcher succeeded
    - every captured build file involved in a distribution unit is incorporated into materials
  status: implemented
---

# interpretation (stage 5)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

**Responsibility**: take the detections (scan) and the as-built facts (trace) and
make the raw detections and declarations comparable, **without selecting values**
(OR election and expression composition are conclusion; granularity roll-up and
unions are aggregation). The rules below
cover markers by nature, roles, the binary<->license map, build-environment,
trace_status, scope, and declared values as secondary evidence. Output schema:
`schemas/v1/interpretation-result.json`.

## Shared outer frame (every stage follows this)

This stage runs in a subagent. It does the work and stops; the orchestrator
finalizes, records the ledger, and runs the gate (orchestrator
`references/delegation.md`).

1. Read the inputs (run directory + prior outputs as path + content_hash).
2. **Re-hash each input** and compare. **Mismatch = fail closed.**
3. Validate inputs against their schema where one exists.
4. Do the stage work (below).
5. Write `.staging/stages/interpretation-result.json` (it lands at `stages/`) -- never overwrite a final file.
6. Return the **result-meta** JSON. Do not rename, edit the manifest, or gate.

## Inputs

- `scan-result.json` -- per-file detections (licenses, copyrights, and the
  scanner's per-file `raw_output`).
- `dispatcher-result.json` -- declared statements from manifests (zlib: `no-manifest`).
- `trace-result.json` -- the as-built `involved_files` per binary, with `origin`.
- `distribution-scope.yaml` -- the confirmed distribution units (names + files).
- the run directory (`--run-dir`) -- the scanned paths are relative to it. The
  `author` role reads a non-source document's own lines from it (the scan
  result does not carry them), after checking the file's content hash against
  the scan's; a file it cannot read, or one whose hash differs, fails closed.

## Stage work (deterministic transform -> `interpretation-result.json`)

The transform is deterministic given the rules below; it is implemented as this
skill's `scripts/transform_interpretation.py` (stdlib only, 1:1 with the rules
here). Three outputs:

### 1. `file_findings` (one entry per scanned file, all of them)

The count is whatever `scan-result` walked: the upstream material plus any
build-generated file the source re-run incorporated. It grows at that re-run, so
a number carried over from an earlier pass is a reason to re-read the input, not
to drop a file.

Per file, normalize from `scan-result` (the layer-2 `license_expression_spdx`
is the first source for SPDX; `raw_output` is the fallback):

- **`licenses[]`** -- one entry per scan detection (`raw` = the scanner key, kept
  verbatim). Decide **detection vs marker**:
  - **Judge it from the scanner's own facts about the key** -- its `category`,
    `is_unknown` and `is_generic`, carried in the layer-2 block by scan. The table:

    | the scanner's facts | this entry is |
    |---|---|
    | `is_unknown`, and the match's nature is a reference | marker, `unresolved-reference` |
    | `is_unknown`, any other nature | marker, `unknown` |
    | `is_generic`, category Commercial / Proprietary Free / Copyleft | marker, `unknown` |
    | `is_generic`, category Unstated License / CLA | marker, `not-a-license` |
    | `is_generic`, category Permissive / Public Domain | detection |
    | `is_generic`, a category not in this table | marker, `unknown` |
    | neither flag | detection |

    A held generic key is `unknown` because what is unknown is *which* license
    it is; that its family is one to look at twice is said at the conclusion
    gate from these same facts, not stamped into the artifact. A category this
    table does not know is held, not trusted -- the same way `license_tier.py`
    treats one. The schema has `or-signal` for an OR/choice signal, which the
    transform does not produce.
  - **A scan result carrying no facts falls back to the known-key set**
    (`unknown`, `unknown-license`, `unknown-license-reference`, `free-unknown`,
    `warranty-disclaimer`, `commercial-license`, `generic-*`), with
    `marker_category` by key: `*-reference` -> `unresolved-reference`;
    `warranty-disclaimer`/`commercial-license`/clauses -> `not-a-license`;
    `unknown*`/`free-unknown` -> `unknown`. A compound
    expression (AND / OR / WITH) never carries facts, so it always comes
    here, and it is a detection even when its first key starts `generic-`:
    it combines identified licenses, and is not one key whose family is in doubt.
  - For a marker, set `expression: null` and `kind: marker`. Markers stay
    recorded (only excluded from the license set the conclusion considers).
  - **detection** otherwise: `kind: detection`, `expression` = the scanner's own
    SPDX (do not invent), taken in this order. **First** take the
    per-match `license_expression_spdx` in the scanner block (layer 2). For
    a scan result without the field, lift it into the block from the
    same match's record preserved in `raw_output`, like the nature flags.
    Else build a key->SPDX map from the raw output, **most specific
    first**. Take per-match pairs (`license_detections[].matches[]`:
    `license_expression` -> `license_expression_spdx`), then detection-level,
    then file-level pairs. So `zlib` -> `Zlib`, `boost-1.0` -> `BSL-1.0`, and
    a match inside a compound detection still gets its own SPDX. A
    detection-level-only map would fold a dissenting match into the
    surrounding expression and hide it from conclusion. A real license with
    no SPDX id keeps the scanner's `LicenseRef-scancode-<key>` (do not force an
    official id). Carry the `scancode` block (`score`, `match_coverage`,
    `rule`, `matcher`, `license_expression_spdx`, and the match-nature fields)
    for the conclusion's confidence ranking, plus `scanner` and `location`.
  - **`match_type`**: normalize the rule nature flags (scan's scanner
    block) into one value per detection -- `license-text` / `license-notice` /
    `license-reference` / `license-tag` / `license-intro` / `license-clue`; no
    flag available -> `unknown` (never guess toward the stronger nature). When
    the scanner resolved a reference internally and brought in the referenced
    file's text (`from_file` differs from the scanned path), set
    `resolved_from` = that referenced path: the match is not the scanned file's
    own body (its line numbers are the referenced file's), and conclusion
    treats it as a reference. `percentage_of_license_text` stays auxiliary.
- **`copyrights[]`** -- carry `scan-result` copyrights as-is (`statement`,
  `holder` when parsed, `scanner`, `location`).
- **`roles[]`** -- the file's role **as a legal document**, by content
  (filename is a weak hint):
  - `license` if the file is **not source code** (`raw_output.is_source == false`)
    and `raw_output.percentage_of_license_text` is high (the file is
    *predominantly* license text; threshold ~50). A standard license **header**
    in a source file (even a small `.h` that is mostly the notice) is a notice,
    not a license document -> no `license` role.
  - `copyright` if the file is non-source (`raw_output.is_source == false`) and
    carries copyright/authorship.
  - `author` if the file is non-source, has no `license` role, is not binary,
    and **at least half of its non-blank lines (and at least one) are author
    entries**. An author entry is a line the scanner found an author on (`raw_output.authors`), or
    a line shaped as one entry of a list of people. Such a line has an optional list marker and
    an optional one-word label (`arch: David MacKenzie`). Then comes a name of two to five
    words, each starting with a capital. A short particle such as `van` inside
    the name is allowed; a word in a script without case passes; a word all in
    capitals beyond one letter does not. Optional contact parts follow (`<mail>`,
    `(handle)`, `[note]`, a URL). One word is enough with a mail address after
    it or in a script without case. A line of a mail address alone is an entry.
    A line that is only a bracketed part (an XML tag, a remark in parentheses)
    is not. The scanner finds an author only where a word such as "Author:" or
    "written by" introduces it, so an `AUTHORS` of names alone carries no
    scanner fact and is told by its shape. zlib: `contrib/blast/README` only (a pointer line, then the
    author's name and mail address); its top directory has no list of authors.
  - `patent` (patent-grant document): not present in zlib.
  - Source files keep `roles: []` even with header notices/copyright; their
    detections still feed downstream via `licenses[]`/`copyrights[]`.
  - If a filename looks legal but content yields no matching role -> carry as an
    exception to the manual-approval gate (not present in zlib).

### 2. `declarations` (self-declarations -- conclusion's rank 1)

- From **dispatcher** statements -> `source_kind: manifest`, copied through as
  given. A dispatcher at `status: stub` (its SKILL.md) writes none (zlib: none).
- From each **`license`-role file** -> `source_kind: license-file`, one
  declaration per distinct expression the file was detected to carry:
  `expression` = that detected SPDX, `scope` = `package` for a root license file
  (else `subtree`), `provenance: upstream-author`, `content_sha256` = the file
  hash, `status: mapped`, `location` = the detection's lines. The files below
  its folder inherit it. zlib: `LICENSE` -> one package-scope `Zlib`.
- From each **other file that is not source**, whose own body carries a licence
  text or notice (`match_type` `license-text` or `license-notice`, not brought
  in from another file) -> `source_kind: other-file`, one declaration per
  distinct expression, in the same shape. It records what the file says and **no
  file inherits from it**: the `license` role is a predominance heuristic, so it
  decides which kind a text is, not whether the text is recorded. Where such a
  text disagrees with what the files beside it inherit, stage 7 conclusion's gate asks
  about each of those files. zlib: 20, e.g. `contrib/iostream3/README` (lines
  26-27, `LicenseRef-scancode-other-permissive`) and the notices on line 6 of
  the `contrib/ada` sources the scanner does not class as source.
- Declarations of one scope that do not all say the same expression are all
  marked `status: conflict` (two expressions in one licence document, or two
  licence documents in one folder that disagree); `other-file` declarations are
  not compared. The conflict is carried to the gate once per file (part 4).
  zlib: none.
- The `file-tag` (SPDX-License-Identifier) and `readme` source kinds are defined
  in the schema but not produced by the transform.

### 3. `units` (distribution unit -> binaries -> involved files)

For each `distribution-scope` unit, match the trace binary whose name is in the
unit's `files`, and carry its `involved_files` **by reference only**
(`path`, `content_hash`, `origin`, `package` when build-environment,
`detection_status`). **Do not copy license data and do not union** (that is
aggregation). `detection_status`: `detected` if `file_findings` has a license
detection for that content_hash; `no-detection` if the file is in `file_findings`
with no license; `not-scanned` if its content_hash is not in `file_findings`
(captured build output, or another package's system header). `origin` carries the
inheritance treatment downstream: `upstream`/`captured` are the package's own
files; `build-environment` is another package's code recorded with its `package`.

### 4. `carried_exceptions` (what the gate hands to the next person)

The transform derives this array and spells each id through the orchestrator's
`scripts/exception_id.py`, the one place any stage's exception id is built.
**Copy it into the ledger entry verbatim** -- do not compose an id and do not
copy a precedent by eye: an id spelled by position in a list
(`interpretation:file_findings[74].licenses[0]:unresolved-reference`) in one run
and by path in the next gives one exception two ids and drops the disposition
made under the first.
`exception_count` is the length of this array.

**Two of the Gate's four kinds are not in it**, and both still need composing by
hand at the gate: a *role mismatch* (deciding what a filename reads as is a
judgement, and this transform makes none) and a *degraded trace* (a carried
exception needs a `content_hash`, and the trace record carries none for a
binary). Neither occurs in zlib.

## Gate

Auto-advance: auto-advances when clean; ambiguities (marker `unknown`/`unresolved-reference`,
declaration `conflict`, role mismatch, any degraded `trace_status`) are exceptions
carried forward by reference to the next manual-approval gate (conclusion).
The first two arrive already derived in `carried_exceptions` (part 4 above).

## How to read the output

**This stage has no gate of its own.** Markers, declaration conflicts and role
mismatches are carried by reference to the next manual-approval gate, so the
person disposing of them is reading this file. Offer the guide there and give it
only on request (`references/gates.md`). Fill the shape with **this run's actual
values**; the numbers below are from one zlib run, as a worked example.

1. **What it is.** The scanner's own vocabulary normalised to SPDX, with each
   finding classed as a real detection or as a marker that needs a person -- plus
   the self-declarations and each distribution unit's composition. It normalises and
   classes; it selects no value.
2. **Where the answer is.** `file_findings[].licenses` (example: 134 entries =
   130 detections + 4 markers), `declarations` (2, both license files),
   `units` (1, with its binaries and their `involved_files`), and
   `carried_exceptions` (example: 3 -- two unresolved-reference markers and
   one unknown marker).
3. **What is easy to misread.**
   - **A marker's `expression` is null by design.** It is not a missing value:
     the scanner pointed at something it could not identify, and the entry keeps
     its raw key and the scanner's own facts about it so the gate can say what
     was pointed at.
   - **Some detections are not this file's own text** (example: 31 of the
     130). They carry
     `resolved_from`, meaning the scanner followed a "see elsewhere" reference and
     reported the referenced file's text here -- with the referenced file's line
     numbers. Opening this file at those lines finds something else.
   - **`match_type` is the nature of the match, not its confidence.** The example has 56 `license-text`, 50 `license-reference`, 24 `license-notice`. Only `license-text` and `license-notice` can settle a value at stage 7 conclusion (and only at full coverage and not brought in from another file), and that rule lives there -- this stage only says which kind it was.
   - **Roles come from content, never from the file name.** 2 files were classed
     `license` and 37 `copyright` in the example. A file called `LICENSE` that
     holds no license text is not classed as one, and that is the intent.
   - **The number of declarations is not the number of licenses for the package** (example: 2). Which declaration covers a given file is resolved by inheritance later (file tag, then nearest enclosing license file, then package), and stage 6 aggregation is where the covering one is compared against what was detected.
4. **How to re-check it.** Re-run `scripts/transform_interpretation.py` on the
   same scan, dispatcher, trace and scope inputs and the same run directory,
   and compare the bytes: the
   transform is deterministic, so the same inputs give the same bytes. Every
   finding names its file and the `location` inside it, and `units` joins to
   findings by content hash, so any single line can be opened.
5. **What it came from, where it goes.** The scan result, the dispatcher's declarations, trace and scope (its freshness key below). stage 6 aggregation gathers what is here and stage 7 conclusion decides on it -- a finding misclassed here is a value decided on the wrong material.

## Freshness key

`inputs_hash` folds the components below; the orchestrator computes it with
`combine_inputs_hash.py --stage interpretation`. The **names are folded into the
hash**: pass each component under exactly its name here. The tool carries the
same rows and exits 2 on a name, a kind, or a missing required component that
disagrees with them.

| Component | Kind | Required | Value |
|---|---|---|---|
| `scan` | artifact | yes | the content hash of `scan-result.json` |
| `trace` | artifact | no | the content hash of `trace-result.json`; absent in a run built with tracing off |
| `dispatcher` | artifact | yes | the content hash of `dispatcher-result.json` |
| `scope` | artifact | yes | the content hash of `distribution-scope.yaml` |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

A component takes the name of the stage that produced it, not the name of the
file that carries it: `scan`, not `scan-result` and not `scan-result.json`. The
same inputs are not re-interpreted automatically.

---
Normally invoked by the orchestrator; invoke directly only to re-run this single
stage against an existing run directory.
