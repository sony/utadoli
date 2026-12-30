---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-scope
description: >-
  Internal stage 1 (scope) of the utadoli pipeline. Confirms the
  declaration of "what this package is, how it is used, and what is provided" and
  writes distribution-scope.yaml. This is a manual-approval gate: the LLM proposes and
  a person confirms. This stage has no deterministic transform of its own -- unlike
  the later stages, nothing here is a script's output. Normally invoked by the orchestrator; invoke directly only
  to re-run this single stage against an existing run directory.
model: opus
effort: high
compatibility: >-
  Reads package identity from the run; may read ecosystem metadata to propose
  distribution units. No network or build is performed here.
metadata:
  role: stage
  stage: scope
  stage_number: 1
  gate: manual-approval
  preconditions:
    - none (scope is the first stage)
  status: implemented
---

# scope (stage 1)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

**Files this skill carries**:
- [`references/screen-names.md`](references/screen-names.md)
- [`references/usage-choices.json`](references/usage-choices.json) -- the choice
  screens that ask how the component is used, and the table that derives the
  six usage values from the answers
- [`references/distribution-scope.example.yaml`](references/distribution-scope.example.yaml)
  -- the annotated example the declaration is written from

**Responsibility**: confirm the declaration of what this package is, how it is
used, and what is provided. The output is one file, `distribution-scope.yaml`.

## Shared outer frame (every stage follows this)

This stage runs in a subagent. It does the work and stops; the orchestrator
finalizes, records the ledger, and runs the gate (orchestrator
`references/delegation.md`).

1. Read the inputs the orchestrator passed (run directory + the package
   identity; for re-runs, the existing `distribution-scope.yaml` as
   path + content_hash).
2. **Re-hash each input** and compare to the given content_hash. **Mismatch =
   fail closed**: return `outcome: failure` and stop.
3. Validate inputs against their schema where one exists.
4. Do the stage work (below).
5. Write the output under `<run-dir>/.staging/` — never overwrite a final file.
6. Return the **result-meta** JSON. Do not rename, edit the manifest, or run the
   gate.

## Stage work

Produce `.staging/distribution-scope.yaml`. The LLM **proposes**; a person
**confirms** at the manual-approval gate. Write it from the commented template
`references/distribution-scope.example.yaml`, keeping the per-line comments so the
person at the gate reads a self-explanatory file. Those comments are read at the
gate: a per-line comment says what its own field means, and the writing guidance
and fill-in examples stay in the template's header block above `schema_version`.
Do not move guidance onto a field's line — there it becomes text a person is
asked to approve. Fields (schema: `schemas/v1/distribution-scope.json`):

- `package`: `name`, `version`, `purl` (the identification fact layer; PURL e.g.
  `pkg:generic/zlib@1.3?download_url=https://zlib.net/fossils/zlib-1.3.tar.gz`).
  **The purl carries `download_url`, naming a tar archive of the source**: stage 2
  source fetches only through that qualifier, so a purl that leans on its type's
  default location (`pkg:github/<owner>/<repo>@<tag>` alone) or names a zip
  archive stops it. The schema refuses a purl without `download_url`.
- `build`: a runnable build recipe — `type` (label; not interpreted here),
  `platform`, `steps` (command list), `env`. Trace consumes the steps and env.
  `platform` is the operating system and CPU the built files run on in what is
  provided. Stage 9 report writes it into the recipients' guide and `REPORT.md`,
  so a recipient can tell which CPU they describe. It is
  asked on a screen of its own before the build steps, and it is
  required when there are steps. Ask which CPU that is; do not take it from the
  computer the run is on, which can differ. Only `linux/amd64` is taken (below).
  What happens on another CPU is said on that screen before the person answers,
  and the sentences are the tool's. Put up the lines
  `scope_refusals.py --ahead other-cpu` prints, above the proposed lines. Say
  them in the person's language as printed, adding none, and do not word them
  yourself (Five things a declaration cannot say in this version, below). **The steps have to stage
  the install**: trace passes `INSTALL_ROOT` in the environment and decides the
  distribution-unit candidates from what lands there, so end the list with
  `make install DESTDIR=$INSTALL_ROOT` or its equivalent. A recipe that only builds
  stages nothing, leaves no candidate, and stops the stage. **The steps run with
  no network**, in a container that can write only the build's work
  area, so a step that fetches -- a dependency download, `git submodule update`,
  a `pip install` -- fails there. Where the source has its dependencies vendored,
  build from those. Do not propose a step that fetches; tell the person that the
  build has no network and no route through an approved mirror.
  Build configuration changes the clearance result (e.g. ffmpeg
  `--enable-gpl`); one run = one build configuration.
- `trace`: `on` | `off` (the switch seat; off behavior is trace's degraded mode).
- `usage` (defaults; `unknown-*` is a legal value, distinct from NOASSERTION)
  has six items. `modified`: was upstream source changed (build flags do not count).
  `coupling`: `mere-aggregation`|`process-call`|`dynamic-link`|`static-link`|
  `source-integration`. `distribution`: `external` (copies are distributed) |
  `none` (no copies are distributed). Whether they are is the person's answer,
  never yours: do not say for them that a hand-over is or is not distribution.
  With `none` the network use case still fires if `network-service` is true.
  `partner`: `proprietary`|`other-oss`|`standalone`. `network-service`: true or false.
  `user-product`: is it provided built into a device that individuals or
  households buy and use? It selects the obligation data's case for such
  devices. It is the one optional value, reported by stage 8 assessment as undeclared
  rather than assumed false. Where the line comes from is in the schema's
  description of the item, to show when the person asks; it is not put on the
  screen.
  **The six are asked on choice screens, not one by one** (the gate below), and
  the values written are the ones `scripts/scope_usage.py` derives from the
  answers. `usage-answers` keeps what was chosen, by the choice's key.
  **Each item may be written as the value alone, or as `value` plus the `reason`
  this run chose it**. What the item *means* stays in the line
  comments -- that is the shipped explanation, the same for every run. What
  *this* run judged goes in `reason`. Written into the same comment block, the
  two are indistinguishable to the reader and to a script, and the gate's block
  excerpts both together.
- `distribution-units`: the items provided (the LLM proposes candidates from
  ecosystem metadata or trace install records; a person confirms). Each has
  `name`, `type`, `distribution-form` (`source`|`binary`|`source-and-binary`),
  `files` (exact install-tree paths), and an optional two-layer decision reason
  (`reason` internal code + `comment` free text). There is no per-unit `usage`:
  the one `usage` above holds for every unit. **This list also decides which
  files stage 7 conclusion asks about** -- the source files built into these
  units and the file each license's full text is taken from, or every file when
  stage 4 trace cannot follow a unit's build -- so a file left out of every unit
  here is never asked about. The template's comments on this field, on
  `non-distribution-units` and on `excludes` say so on the screen where each is
  confirmed; keep them when proposing. `distribution-form` is the form the
  unit's own files are handed over in; `source` does not widen what
  stage 7 conclusion asks about to the whole source tree.
- `non-distribution-units`: units considered as candidates and then **decided
  not to distribute** (e.g. `libz.a` when only the shared
  library is provided; build-time-only headers). `reason` is required (the recommended
  vocabulary is the four values that follow:
  `alternative-form-not-distributed` /
  `build-time-only` / `not-in-this-product` / `other`; a plain string in v1),
  `comment` optional. One entry = one decision: a set removed for the same
  reason may be bundled under a human-given `name` with `files`
  (exact paths). Same semantics as excludes (out of the distribution
  assessment and the distribution SBOM, never out of the detection record) at
  the unit granularity. The LLM's candidate list resolves into these two
  fields, so every accept/reject decision lands with its reason.
- `excludes`: files the install places that need no decision and go in no
  unit (an installed manual page, installed documentation), with a `pattern`,
  `reason` (a short word such as documentation or test), and comment. **A pattern is a path
  in the install tree**, the same tree as `files` above (`usr/share/man/**`),
  never a path in the source tree (`doc/**`, `test/**`, `contrib/**`): which
  source files stage 7 conclusion asks about is decided from the trace (the
  files built into a distribution unit, and the file a licence's full text comes
  from), so a source-tree pattern would match nothing. Do not propose
  source-tree directories (`contrib/`, `examples/`, `win32/`, a vendored
  `third_party/`, a test framework) as excludes. Excludes drop items from the
  distribution assessment and the distribution SBOM, not from the detection
  record. The dividing line from `non-distribution-units`: whether a decision
  was needed.

**Five things a declaration cannot say in this version.** The schema refuses
all five. Do not propose them. **What the person is told is the tool's, not
yours**. What this version cannot do, why, and what it can do instead are
sentences in [`references/refusal-sentences.md`](references/refusal-sentences.md). The orchestrator's
`scripts/scope_refusals.py` fills them with the value and prints one paragraph
per thing. When the person asks for one, run `scope_refusals.py --asked <kind>
--value <what they named>`. Before a declaration is confirmed, run
`scope_refusals.py --scope <distribution-scope.yaml>` alongside `validate.py`;
exit 1 means it holds one, so do not confirm it. Either way, say every paragraph
printed in the person's language, in the order printed, adding none and
dropping none, and keep the value as printed. Exit 2 prints nothing on standard output. When the last line of
its error output starts with `entry.py:`, do what that line says; otherwise say
that the value cannot be declared in this version, and write the empty refusal
to the run's notes file.

- **A static library as a distribution unit** (a file ending in `.a` under
  `distribution-units`). `ar` does not merge its members' build records, so stage
  4 trace cannot read which sources went into it and stops. Record it under
  `non-distribution-units` instead (`alternative-form-not-distributed` when the
  shared library is provided).
- **A pattern in `files`.** The declared-versus-built check, trace and
  interpretation each compare a path as written, so a pattern reads as a file
  declared and never installed, and the run stops. Patterns belong to `excludes`
  only.
- **Usage per distribution unit.** No later stage reads one; obligations follow the
  one `usage`. A unit used differently (a command called as a separate process
  beside a linked library) is declared in a run of its own.
- **A purl without `download_url`, or one naming a zip archive** (under
  `package` above). Stage 2 source fetches only through `download_url`, and
  extracts tar archives only.
- **A CPU other than `linux/amd64` for what is provided** (`build.platform`). The tool image
  builds for `linux/amd64` only, and some packages build different sources for
  another CPU (a directory of code written for that CPU alone). The result would then not describe
  what is provided on that CPU. A package
  that is not built (no `steps`) leaves `platform` out, since no build chooses its
  sources.

The kinds `--asked` takes, in the order above: `static-library`,
`file-pattern`, `unit-usage`, `purl-without-download-url`, `zip-archive`,
`other-cpu`.

For a plain upstream tarball such as zlib: `build.type: autotools`,
`platform: linux/amd64`, `steps: ["./configure", "make", "make install DESTDIR=$INSTALL_ROOT"]`,
`trace: on`, default `usage`, candidate units
`libz.so.1` (shared) and `libz.a` (static). When only dynamic linking is provided, the
person keeps `libz.so.1` in `distribution-units` and records `libz.a`
(`reason: alternative-form-not-distributed`) and the development headers
(`reason: build-time-only`) in `non-distribution-units`; an exclude for the
installed manual page (`usr/local/share/man/**`, `reason: documentation`).
`./configure` with no `--prefix` installs under `/usr/local`, so every path in the
declaration starts `usr/local/`, and a pattern written for another prefix
matches nothing.

The configuration's identity hash (`config_hash`) is the hash of this file; the
orchestrator records it in the manifest.

## Manual-approval gate

The orchestrator stops for a person to confirm or edit the proposed scope before
any downstream stage runs. While `unknown-*` values remain, assessment will not
give a final verdict — flag them for resolution before distribution.

**The order is propose, confirm, then write** — never write and then ask, because
that puts wording nobody confirmed into the file. Each item is proposed outside a
block, written only once confirmed, and the write is then told in one line at
the head of the next screen (`render_scope.py --line`), not on a screen of its
own; the exit hook holds a turn that changed the file and told nothing, and
keeps what was written in the run's `scope-writes/`. **The six usage values are the exception in how they
are proposed**: they are asked on choice screens, where choosing is confirming,
and the values follow from the answer by a table rather than from a proposal.
They come after the build steps are confirmed, because the screen that asks
whether the source was changed names its candidate from those steps. The
orchestrator runs the gate, so the procedure lives where it reads it:
`references/gates.md`, *The stage 1 scope declaration gate*.

### What may be asked here

The gate's opening screen carries at most three of these, filled with this run's
values (`references/gates.md`, Putting a gate on screen). This is the run's first
stop, so the reader has seen nothing yet and the examples matter most here. The
three are picked from this pool **and** from the common requests in that same
reference, by the rule stated there: spend them on what the reader would be least
likely to think of asking. What follows is this stage's pool, not a fixed set of
three.

- "Is this unit really what is provided, and not an intermediate of the build?" — which of the built artifacts is the distribution unit, and what makes it that one.
- "What does each of these six usage values change?" — which obligations each of `modified` / `coupling` / `distribution` / `network-service` / `partner` / `user-product` turns on, in one line each.
- "Does this excluded directory stay out of what is provided?" — what the exclusion means downstream, and where to see that it held.
- "Which files will I be asked to conclude at stage 7 conclusion?" — the source files built into the distribution units confirmed here and the file each license's full text is taken from (every file when stage 4 trace cannot follow a unit's build); how many is known only after stage 4 trace.

## How to read the output

A person confirms this file at the gate and may be asked to re-read it later, so
the orchestrator must be able to hand over **how to read it** when asked.
The file already carries a comment on nearly every line, so the
guide covers what those comments cannot: what to check, and what is easy to get
wrong.

1. **What it is.** The declaration of what is provided and how it is used. The LLM
   proposes and the person decides here. Everything downstream -- which
   obligations fire, what the deliverables must contain -- follows from it.
2. **Where the answer is.** `distribution-units` (what is provided) and `usage` (how it
   is used).
3. **What is easy to misread.**
   - **`usage` decides the obligations.** Its six values (`modified`,
     `coupling`, `distribution`, `partner`, `network-service`, `user-product`)
     are the input to
     stage 8 assessment. A wrong value produces a clean-looking run with the wrong
     obligation set -- which is why scope is a manual-approval gate. They are
     asked on the choice screens `references/usage-choices.json` holds, each
     screen one decision: whether copies are distributed, how it is used in what is provided, and
     whether the source was changed. `usage-answers` says what was chosen, and
     each value's `reason` names the choice and the screen it came from.
   - **Part of what is declared here is compared later; five values never are.**
     Before interpretation the orchestrator runs `check_declared_vs_built.py`
     against this run's own installation record. Three findings stop the run
     outright. They are a file the build installed that no declaration accounts for, a
     declared file the build never installed, and a recipe that patches sources
     this file calls untouched. **After such a stop the person decides and this
     stage writes.** On the stop screen the person picks one of the two fixes
     (correct what the declaration provides, or correct its build steps) and says
     what changes. The orchestrator re-runs this stage against the run. The stage
     proposes the changed items, the person confirms them, and it writes them as
     on the first pass (propose, confirm, then write). The run never picks the
     fix; only the person can say which side is wrong. The file is not
     edited by hand, so that every write is one the gate told. In Claude Code
     with the plugin installed, the exit hook holds a turn that wrote the file
     and told nothing. What nothing compares is the five values that
     state facts about **what is provided**. They say whether copies are distributed, what it is
     combined with, and whether the function is offered over a network. They also say whether it is
     provided inside a device that individuals or households buy, and which form
     the provider's own software links against. No file in the
     run holds them, so they travel to the
     final gate as a check the signer answers. A run that builds both a shared and a static library says
     nothing about which one the provided software links against. Besides this gate, they are shown
     again on the stage 8 assessment gate's screen of the declared premise and on a screen of
     their own before the signature.
   - **Each decision of the gate has a screen of its own** (one decision per
     screen, gates.md). They are the usage screens, the distribution units, the units
     decided against distributing, the excludes, the CPU, and the build steps
     with whether tracing is possible. An answer of "None of these fits" asks that screen's items one
     at a time, as decisions of their own.
   - **There are two ways of leaving something out of what is provided, and they differ.**
     `non-distribution-units` records a decision that had to be made (a reason is
     required, one entry per decision); `excludes` drops installed paths that
     never needed one (`usr/share/man/**`). The line between them is whether a
     judgment was needed. Files in the source tree that never enter what is provided
     (tests, examples, `contrib/`) need no declaration: the trace already shows
     they are not built in, and stage 7 conclusion does not ask about them.
   - **Excluding is not hiding.** Both only remove things from the distribution
     assessment and the distribution SBOM. Everything stays in the detection record,
     so an exclusion never makes a detection disappear.
   - `distribution-units[].files` are paths **after install**, not paths in the
     source tree. `package` is a record of fact, not a choice.
4. **How to re-check it.** Validate against `schemas/v1/distribution-scope.json`
   with the orchestrator's `scripts/validate.py`. Compare `distribution-units[].files` against what
   the build actually installed; trace refines this list, so a mismatch that
   appears after trace is a real signal, not noise.
5. **What it came from, where it goes.** This is the first stage: its input is
   the person, not another artifact. Every later stage reads it.

## Freshness key

`inputs_hash` folds the component below; the orchestrator computes it with
`combine_inputs_hash.py --stage scope`. The **name is folded into the hash**:
pass the component under exactly this name. The tool carries the same row and
exits 2 on a name, a kind, or a missing required component that disagrees with it.

| Component | Kind | Required | Value |
|---|---|---|---|
| `scope` | artifact | yes | the content hash of `distribution-scope.yaml` |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

This stage's key is its own output — the confirmed configuration is the
configuration's identity. **So on the pass that creates
`distribution-scope.yaml` there is no key yet**: the file the only component
names does not exist until this stage has run, and nothing can be compared
anyway, because a ledger with no scope entry has already said the stage must run.
The orchestrator therefore folds the key after the stage returns, from the staged
file, and this stage returns its result-meta without `inputs_hash` and
`inputs` on that pass (orchestrator SKILL.md, per-stage protocol steps 1 and 4).
On every later pass the file is in place and the key is computed before the stage
as usual — which is what keying scope on itself buys: a declaration edited
between runs reads as stale and comes back for approval.
The component is named `scope`, the bare stage name,
and every downstream stage that consumes the same file folds it under that same
name and kind: one file, one name, one kind, whoever reads it. The package
identity (PURL) is not in the key; it is fixed within a run and kept as
provenance in the manifest (`run.package`).

---
Normally invoked by the orchestrator; invoke directly only to re-run this single
stage against an existing run directory.
