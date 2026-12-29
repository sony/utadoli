---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-dispatcher
description: >-
  Internal read-only helper of the utadoli pipeline. Extracts
  declared licenses from package manifests (e.g. Debian DEP-5 debian/copyright,
  package.json) by ecosystem, with scope and provenance, and writes them as one
  file for the interpretation stage to read. Not intended for direct invocation.
  Records an honest extraction status (including no-manifest) and never guesses.
model: opus
effort: high
compatibility: >-
  Needs no network, runs only the set's own scripts, and writes only its own
  staged output. Looks at the file names in the already-fetched materials/ tree.
metadata:
  role: dispatcher
  gate: auto-advance
  preconditions:
    - source succeeded
  status: stub
---

# dispatcher (a read-only helper, not a stage)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

A read-only component that extracts declared licenses from package manifests,
by ecosystem. It is **not a stage** and is **not intended for direct invocation**
(skills are not called directly). The orchestrator runs it, and the
interpretation stage reads its output file. Declared licenses are secondary
evidence, never the final conclusion.

## Shared outer frame (the same contract as an auto-advance stage)

The dispatcher is not a stage, yet it runs under exactly the contract an
auto-advance stage runs under. It runs in a subagent. It does the work
and stops; the orchestrator finalizes, records the ledger, and runs the gate
(orchestrator `references/delegation.md`).

1. Read the inputs the orchestrator passed (run directory + `materials/upstream`
   as path + content_hash).
2. **Re-hash each input** and compare to the given content_hash. **Mismatch =
   fail closed**: return `outcome: failure` and stop.
3. Validate inputs against their schema where one exists.
4. Do the work: run `scripts/transform_dispatcher.py` (§ In this version, below).
5. It writes `dispatcher-result.json` under `<run-dir>/.staging/stages/` (it lands
   at `stages/`) — never overwrite a final file, and never write or edit this one
   by hand.
6. Return the **result-meta** JSON with `stage: dispatcher`. Do not rename, edit
   the manifest, or run the gate.

What it does **not** share with a stage: no stage number, no session of its own
(it runs at the start of interpretation's session), and never a manual-approval
gate.

## Role and boundaries

- Extract declared licenses from manifests (`debian/copyright`, `package.json`,
  ...). Attach a `scope` and the ecosystem's own internal precedence; mapping a
  scope onto actual files (granularity resolution) is interpretation's job, not
  the dispatcher's.
- **Read-only towards the materials and the outside world**: no network, no
  command but the set's own scripts, and no writes to any other artifact. The one
  file it writes is its own staged output (above). No normalization, no meaning, no conclusion —
  those belong to interpretation and later. It records what it read; it does not
  resolve conflicts.

## Output

One file, staged at `.staging/stages/dispatcher-result.json` and landing at
`stages/dispatcher-result.json`. The field names are fixed by
`schemas/v1/dispatcher-result.json` — that schema is the contract, and the JSON
below only illustrates it (here, an extracted DEP-5 case):

```json
{
  "schema_version": "1",
  "manifest": "debian/copyright",
  "ecosystem": "deb",
  "extraction": { "status": "extracted" },
  "statements": [
    {
      "raw": "Expat",
      "scope": { "kind": "subtree", "target": "src/foo/**" },
      "location": { "path": "debian/copyright", "lines": [20, 28] },
      "content_sha256": "sha256:...",
      "provenance": "downstream-packager"
    }
  ]
}
```

`extraction.status` is `extracted` | `no-declaration` | `extraction-failed` |
`no-manifest` | `unsupported-ecosystem`; `scope.kind` is `package` | `unit` |
`subtree` | `file`; `provenance` is `upstream-author` | `downstream-packager` |
`registry-metadata` | `unknown` (`registry-metadata` is unused in v1). `manifest`
and `ecosystem` are `null` when there is no manifest to name.

No `spdx_expression` and no `status` per statement — normalization is
interpretation's job. Be honest with `extraction.status`; do not fill by guessing.

## v1 scope

`deb` (DEP-5) is required. `npm` / `cargo` / `python` are easy candidates
(single `package` scope). `rpm` is a candidate (subpackage -> `unit`). `maven` is
held (fetching a parent Project Object Model (POM) file conflicts with the allow-list). `go` has no license field
in `go.mod` -> `no-declaration`.

## Auto-advance gate

Auto-advances when clean, and the orchestrator records one ledger entry
(`stage: dispatcher`, gate kind `auto-advance`). An `extraction.status` other
than `extracted` is **not** a failure: it is the honest result and it advances
(orchestrator SKILL.md § Honest degradation). A hard failure
— an input hash mismatch, or a parser that cannot run at all — returns
`outcome: failure` and fails the dependents closed.

## Freshness key

`inputs_hash` folds the component below; the orchestrator computes it with
`combine_inputs_hash.py --stage dispatcher`, like every other stage. The **name
is folded into the hash**: pass the component under exactly this name. The tool
carries the same row and exits 2 on a name, a kind, or a missing required
component that disagrees with it.

| Component | Kind | Required | Value |
|---|---|---|---|
| `materials/upstream` | tree | yes | the partition's tree hash |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

The dispatcher only looks at the fetched materials; it uses no external tool and
no configuration input, so the upstream tree and this skill are the whole of its
freshness key.

## In this version (stub)

No manifest format is read. What is settled is whether a manifest is there, and
`scripts/transform_dispatcher.py` settles it from the file names:

```
python3 scripts/transform_dispatcher.py --materials materials/upstream \
  --out .staging/stages/dispatcher-result.json
```

| In the tree | `extraction.status` | `completeness` |
|---|---|---|
| a file with a manifest name the script lists | `unsupported-ecosystem` | `partial` |
| none of those | `no-manifest`, with `manifest` and `ecosystem` as `null` | `complete` |

`statements` is empty in both. Copy the `completeness` and `markers` the
script prints into the result-meta as they are: `finalize_and_record.py` holds
them against the record and refuses a pair that does not go with it.

**A file the script does not list is not a manifest here, whatever its name
suggests.** Do not change the record or the two values for one, and do not open
it to find out: zlib carries a `qnx/package.qpg`, and its record is
`no-manifest`. The list is made from the formats the scanner knows, and is not
every format there is. A name says no more than that a manifest is there: a
`pyproject.toml` that declares no license, and a `go.mod`, whose format has no
field for one, are recorded as `unsupported-ecosystem` too. The other three
values are for an adapter that reads a manifest.

`no-manifest` is the correct result for a plain upstream tarball such as zlib,
not an error:
the license-file and file-tag paths (scan) still cover `LICENSE` files and file
headers, so "no declared manifest" does not mean "no license". No per-ecosystem
adapter (DEP-5 included) is implemented in this version; `metadata.status: stub`
means exactly that (orchestrator SKILL.md § Honest degradation defines the three
values).

---
Not intended for direct invocation. The orchestrator runs this before the
interpretation stage; interpretation reads its output file.
