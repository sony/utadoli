<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Run directory, coordinates, and the manifest

The rules below, run-directory
naming and placement included, are self-contained.

## Coordinates (the human-readable address)

The PURL is the canonical identifier and lives in the manifest. The coordinate
is a human address, kept separate. Rule:

```
<provider>/<namespace...>/<name>/<version>/<config-label>
```

- The **last** segment is the config label (`default`); the one before it is
  the version; everything before that is provider / namespace / name (variable
  depth). You do **not** reconstruct the PURL from the coordinate — the manifest
  is authoritative for identity.
- **provider**: a language registry uses its canonical token
  (`pypi` / `npmjs` / `cratesio` / `mavencentral`); a version control system (VCS) uses the host
  (`github.com`); a plain upstream tarball uses the host (`zlib.net`,
  `sourceware.org`); a distro uses distro + suite (`debian/bookworm`,
  `ubuntu/jammy`) — never a mirror host.
- An empty namespace is omitted (`zlib.net/zlib/1.3/default`).
- Examples: `github.com/madler/zlib/v1.3/default`, `pypi/requests/2.32.3/default`,
  `npmjs/@babel/core/7.24.0/default` (`@babel` is the npm scope, part of the
  name), `debian/bookworm/zlib/1:1.2.13.dfsg-1/default`.

### Collisions — three layers

1. Same name+version but a different origin -> different provider/host ->
   different coordinate.
2. Different build configuration -> different `config-label`.
3. Same coordinate but different content -> the manifest's `config_hash` /
   materials hashes disagree -> fail closed (a new label is required). The
   coordinate is the address; the hash is identity.

## Run directory layout

Runs go under `.work/runs/`. `.work/` sits in the working tree
beside the shipped set, and is the write-once area for run data and the pinned
reference data, kept out of version control.

**A run gets a directory of its own when it opens, named for the moment it
opened**: `<runs-root>/<coordinate>/<YYYYMMDD-HHMMSS>/`. The
coordinate is the address -- which package, which version, which build
configuration -- and the directory under it is one run at that address.
`manifest.py init --runs-root <root> --coordinate <c>` makes it and prints the
path back, so the name is derived in one place from the same instant the
manifest records as `run.created_at`. Runs at one coordinate then sit side by
side, oldest first, and **none of them has to be moved before the next one
opens**: the next run cannot see the previous one's working files because they
are inside the previous one. Before opening a new run, `manifest.py list-runs
--runs-root <root> --coordinate <c>` says what is already there and whether each
finished -- a run that stopped part-way may want continuing rather than
replacing.

Reference data lives next to the runs, not inside them, laid out as
category/source/version and shared by every run bound to the same version
(read-only once fetched): `.work/obligations/osloc/<timestamp>/` (the obligation
DB), `.work/compatibility/osadl/<timestamp>/` (the compatibility
matrix) and `.work/license-ids/spdx/<tag>/` (the SPDX id registry and,
under `details/`, the template corpus). A run takes the version current
when it opens and freezes it, so each version keeps its own directory
and a newer fetch leaves an older run's data alone. The versions a run consumed
are recorded in its own manifest's `toolchain.versions`.

**What a run keeps that is not its record lives in `<run>/.side/`**.
Seven things sit there, and none of them is part of what the run produced:

| in `.side/` | what it is |
|---|---|
| `stage-meta/` | working files -- a returned result-meta while it is being validated, a ledger entry being assembled, a check report produced early to see whether the final gate would already block |
| `notes.md` | anything noticed about the pipeline mid-run, written down instead of acted on (`references/gates.md`, where the noticing goes) |
| `tmp/` | the orchestrator's scratch (not `.staging/tmp/`, which is where a stage puts its own throwaway files inside the run's staging area) |
| `explained-run.json` | the three explained-run declarations -- tell, keep, check (`references/explained-run.md`, carrying the choice across sessions) |
| `stage-in-progress.json` | the stage last delegated and the ledger's last seq at that moment, written by the entry hook `hooks/stage_started.py` when a stage's subagent is launched; the exit hook names the screens in `screens/` from it until the ledger moves on. Nothing for you to write or read |
| `scope-told.json` | stage 1 scope's declaration as it was last told, written by the exit hook, which compares it with the file at the end of every turn to find a write no line told. Nothing for you to write or read |
| `asked/` | what a tool recorded about an answer before a screen asks it again. `conclusion-names.json` holds each license name the name check checked, as the person gave it, written by `check_concluded_names.py --run`. `conclusion-units.json` holds the files their unit does not hold, written by `apply_conclusion_overrides.py`. `conclusion-text-sources.json` holds the files a licence's text would come from that stage 7 conclusion's gate has not asked about, written by the same tool. The deciding screens read their values from here, so no text of yours sits between their rules. Nothing for you to write |

They are **inside the run** so they are found with it and go wherever it goes,
and **under a dot-directory the file index never lists** so the run's record
stays exactly what the manifest says it is. That is what keeps working notes out
of the evidence -- not the directory tree, but what is indexed (`.staging/` is the
same shape, holding outputs that are in the run
and not yet in its record).

`.side/stage-meta/` is the orchestrator's by default; the one stage that also
writes there is report, which runs `check_self_describing_binary.py` on its own
embedded binary to decide whether the recipient guide may claim the records can
be matched exactly. It has to be under the working tree, because
`$PLUGIN/containers/run.sh` mounts that tree as the only writable place (beside it
only the shipped set and the toolchain record, both read-only), so anything else
outside is invisible to a tool run in the container -- the run directory is under that
tree, so `.side/` inherits it.

**These four do not sit beside the runs, named by the coordinate alone**
(`.work/stage-meta/<coordinate>/`, `.work/run-notes/<coordinate>.md`,
`.work/tmp/` -- which has no coordinate at all -- and
`.work/explained-run-state/<coordinate>.json`). Every run at the same coordinate shares that name, so it gives no
key to separate one run's files from the next, and the next run at the same
coordinate would open with all four in reach.

**`.work/stage-meta/_runup/` is the same place for the part of the run that has no
coordinate yet.** Obtaining the tools, obtaining the five reference data sets and
the identity interview all happen before the coordinate is resolved (orchestrator
SKILL.md § 1, 1b, 2), so they cannot write under `<coordinate>/`. What they hold is
package-independent — the toolchain block, the reference-data version blocks, the
uncovered-atom list — so one shared directory is correct rather than a per-run one,
and `_runup` is a reserved single segment where a coordinate is always four, so
neither can be mistaken for the other. It is spent once section 2 records those
blocks in the manifest; nothing is moved from it into the run.

**`.work/stage-meta/` holds nothing but `_runup/`.** The per-run working
files are inside the runs (above), and the run-up's are shared by every run at
every coordinate.

```
<run-root>/zlib.net/zlib/1.3/default/20260818-102231/
  README.md                  run guide (write_run_readme.py): what each file is, read order, what to review
  manifest.json              orchestrator-owned: file index + ledger + tool versions
  materials/
    upstream/                upstream author's source
    build-generated/         produced during the build
    build-fetched/           fetched during the build
  downloads/<archive>        fetched transport archive, kept out of the scan tree (source; downloads[].archive)
  captured/<sha256>/{metadata.json,file}   build files recovered after the build (trace)
  instrumented-binaries/<unit>/<basename>  instrumented binary trace preserved for a binary in a distribution unit (output 4), embedded by report
  distribution-scope.yaml    scope output (manual-approval gate; human-edited)
  stages/                    the automatic stages' intermediate results, in pipeline order
    source-fetch.json          source output 1 (what the fetch observed)
    source-result.json         source output 2 (acquisition record)
    scan-result.json           scan output
    trace-result.json          trace output 1 (source -> binary)
    trace-diff.json            trace output 2 (before/after diff)
    trace-records.json         trace output 5 (the instrumentation record as recorded)
    dispatcher-result.json     dispatcher output
    interpretation-result.json
    aggregation-result.json
    conclusion-machine.json    conclusion's deterministic view
    report-plan.json           report's plan, approved before the build (manual-approval gate, first stop)
  conclusion-result.json     conclusion's human-confirmed final (manual-approval gate)
  assessment-result.json     assessment (manual-approval gate)
  checks/<name>.json         the orchestrator's check reports, what the final gate rests on (orchestrator-output)
  screens/<seq>-<stage>-NN.md  what the person was actually shown, one screen per file, written by the exit hook (hook-output)
  scope-writes/<seq>-NN.json  what each told write put into stage 1 scope's declaration -- its path and content hash, the line the screen told it with, each item's range and lines -- one write per file, never rewritten, written by the exit hook (hook-output). The screen carries the line only
  excerpt-checks/<request>.json  the upstream reader's excerpts checked against the materials, one request per file, written by the reader's exit hook (hook-output), put in the index each time it is written (one an earlier version left outside the index is put in by the screen hook at the next screen). Holds each quotation as a hash and a length, never as text
  reader-readings/<request>.txt  the upstream reader's reading of the passages, when the person asked what they mean, written by the reader's exit hook (hook-output). Upstream text: no model in the run opens it, and it reaches the person's screen only through the excerpt marker
  report-result.json         report's record of how the attribution was built (manual-approval gate; not distributed)
  report/{ATTRIBUTION_NOTICES.txt, LICENSES/, sbom-spdx.json, sbom-cyclonedx.json,
          README-for-recipients.md, REPORT.md}   what accompanies the distribution, and nothing else
  supplied/<unit>/<basename>  the self-describing binary report provides (handed over; outside report/)
  embedding-input/<unit>.spdx  what report embedded in that binary (not handed over; outside report/)
  verification-result.json   verification (final manual-approval gate)
  verdict-record.json        what the final gate decided, signed or not
  attestation-record.json    the signed sign-off (only when the verdict is signed)
  overrides/<stage>.json     the person's decisions, re-applied on a re-run (orchestrator-output)
  reference/license-ranking.json  the whole license ranking for this run's usage, built after
                             each approval of stage 1 (orchestrator-output)
  gate-ordering/conclusion.json   the order stage 7's gate presented its decision points in
                             (orchestrator-output)
  .staging/                  temporary outputs; finalize renames into place (write-once)
  .side/                     what the run keeps that is NOT its record: stage working files,
                             the notes written instead of acted on, scratch, the explained-run
                             declarations. Never in the file index
```

The automatic stages' intermediate results live under `stages/`. The run root
keeps the manifest and the human-gate records (`distribution-scope.yaml`,
`conclusion-result.json`, `assessment-result.json`, `report-result.json`,
`verification-result.json`, `verdict-record.json`, `attestation-record.json`).
The last two are the final gate's decision and, when it was a signature, the
signature itself; a run that holds no verdict record has not decided its final
gate at all. The root also keeps `report/`, `supplied/` and `embedding-input/`
(report's provided binaries and the record of what it embedded in them, kept
beside `report/` so that `report/` holds only what accompanies the distribution).
Beside them are `materials/`, `downloads/` (source's
retained transport archives, kept out of the scan tree), `captured/`, and
`instrumented-binaries/` (trace's preserved instrumented binaries, output 4). A stage
stages its intermediate output under `.staging/stages/<name>.json`, so
`finalize.py` (which drops the leading `.staging/`) lands it at `stages/<name>.json`
with no special-casing; the human-gate outputs stage at `.staging/<name>` and land
at the root. **A record is accepted only at its own place.** Each record with a
schema has one place (`validate.py`'s table). A file carrying its name anywhere
else -- the human-confirmed conclusion under `stages/`, a stage's intermediate
result at the root -- is refused, with nothing moved. `finalize.py`, the index
(`manifest.py`) and the ledger's `produced` all refuse it. The refusal names the place to
stage it at; stage it there and finalize again, which is not a stop. `README.md`
is written by `write_run_readme.py` from the manifest.

**`checks/` and `overrides/` hold what the orchestrator places, not a stage.**
`checks/` holds the check reports the final gate rests on. `screens.json` (from
`check_screens.py`) is the check of every screen the person was shown.
`declared-vs-built.json` is the declaration-against-build report interpretation
writes beside the run, placed here for stage 10 verification.
`spdx-id-report.json` and `self-describing-binary-<unit>.json` come from the
orchestrator's `check_spdx_ids.py` and `check_self_describing_binary.py`, and are
handed to verification as its input. `run-consistency.json` (from
`check_run_consistency.py`) is written when the gate is decided rather than handed
to it. The verdict record points at it by path + content hash, and an
`inconsistent` verdict stops the signature. `instruction-like-conclusion.json`
(from `find_instruction_like.py`) is placed before stage 7 conclusion's gate,
because the person is shown it there. The verdict record points at it the same
way, and it does not stop the signature. The final gate does not search again,
because the files searched are complete before stage 7 conclusion, and a run made
again from an earlier stage makes this record again. `overrides/<stage>.json` holds the person's decisions a stage
re-applies on a re-run: `overrides/conclusion.json` is what
`apply_conclusion_overrides.py --decisions` consumes, `overrides/verification.json`
what `transform_verification.py --manual-decisions` consumes -- both are the
override layer, a decision keyed by a deterministic `id` plus the grounds'
content hash. `overrides/report.json` is what `transform_report.py build
--decisions` consumes: the person's approval of stage 9 report's plan (naming
the plan by content hash) and the rows they changed, each keyed by the plan's
row id. Neither travels through `written[]`, so `finalize.py` never sees
them. They go in through `scripts/place_in_run.py place --run <run-dir> --dest
<the path above> --source <the file>`, which does the three things that belong
together: it archives any version already at that name (below), copies the file
in, and registers it with `role: orchestrator-output`. One call, because separate
steps are steps someone can forget — a placement copied in by hand and never
registered is missing from the index.

**`gate-ordering/` holds the order a human gate presented its decision points
in.** It holds one file, `conclusion.json`, written by
`order_gate_items.py --conclusion` before stage 7 conclusion's drill-down screen and placed
with `place_in_run.py` like the other orchestrator outputs. It is neither a stage
output nor reference data: the orchestrator derives it, and it depends on what
the run concluded. Two things need it in the record rather than in scratch. The
gate's own block is rebuilt from it when a screen is checked, and a checker reads
the run's record and nothing else -- no checker locates pinned reference data for
itself. And it is what makes "why was it shown in that order" answerable after
the run is closed: the ranking beside it says how heavy each license is, not
which decision point the reader met first.

**`reference/` holds what this run is judged against, not what it found.** It
holds one file: the license ranking (`license-ranking.json`), which the
orchestrator builds from the obligation DB, the scanner's categories and stage
1's usage declaration — three inputs, none of which depends on what the run
detected. That is why it is neither a stage output nor a check. It is this run's
own copy of reference data. Keeping it is what makes "why was it shown in
that order" answerable after the run is closed. It does **not** go through
`place_in_run.py place`: `build_license_ranking.py` writes it. Run the script
again when the scope declaration is answered again, or when a fixed version of
the plugin is installed. It moves the version that was there to `.history/`,
under the seq of the scope entry it was built after, and puts the new one in its
place. It refuses a table built from another obligation database, other
categories or another license policy, because those do not move during a run.
Register the file with `manifest.py add-files` each time.

**A check report is written into `checks/` only when the final gate rests on it.**
The two input checks are read-only and may be run earlier, to say whether the final
gate is already certain to block (orchestrator SKILL.md § 4); a report produced for
that is the orchestrator's scratch and belongs in `<run>/.side/stage-meta/` --
in the run, and not in its record. The consistency check is the same
rule from the other end: it runs at each acceptance step too, and only the run it
does when the gate is decided is placed. Holding that line is what
keeps `checks/` written once per verification run, and it is also where a report
is written before being placed: `place` refuses a source that is already the
destination, since archiving would then set aside the very version being placed.

## Why `stages/`

The `stages/` layout above exists because a run root holding every JSON file
gives no cue to which file is which, in what order, or which to review. The
`manifest.json` placement is a fixed contract and stays at the root
(`manifest.py` / `finalize.py` / freshness all assume `<run>/manifest.json`);
`stages/` matches the stage names (the
SKILL `stage:` field); the run `README.md` extends the "how to read an artifact"
mechanism to the whole run.

`based_on` is a basename, so a result moving under `stages/` leaves the
references to it unaffected.

## manifest.json (shape)

Owned by the orchestrator; append-only ledger; rewritten atomically
(`manifest.json.tmp` -> `manifest.json`). Its schema is `schemas/v1/manifest.json`;
the shape is:

- `run`: `coordinate`, `package{name,version,purl}`, `config_label`,
  `config_hash` (hash of `distribution-scope.yaml` = the configuration's
  identity), `created_at`, and optionally `approver` -- the `Name <email>`
  elicited once at the startup interview, shown for confirmation on entering each
  manual-approval gate rather than used silently (`references/gates.md`, The
  approver).
- `toolchain`: `container_digest`, `versions{ubuntu,gcc,esstra_commit,scancode,
  python,...}` — written by `preflight.py` and, for the five reference data sets,
  by `manifest.py add-versions` (the coarse record) — and
  `pipeline_provenance` (the maker provenance: a content hash of every transform
  script plus the repo commit, recorded once by `preflight.py`).
  The `versions` map holds versions and nothing else: a count or a destination
  path is not one, so a fetch script prints those under `info` instead, and both
  write paths refuse a non-string value rather than let one land — an
  append-only manifest cannot be corrected afterwards.
  Fine-grained tool versions (the license-db, the scanner, ...) are each stage's
  own freshness concern: a stage records them in its ledger entry's `inputs` as
  `tool-version` components, not in this coarse `versions`
  map; there is no separate `tool_versions` field.
  `operator` is the model driving this run's steps, the setting it runs under,
  where the run cuts its context, and the environment it is carried in
  (`{model, model_off_spec?, effort,
  effort_source, effort_off_spec?, session_boundaries, context_summaries?,
  runtime?, runtime_claudecode_env?,
  runtime_config_dir?, runtime_config_is_default?,
  runtime_instruction_docs_env?, runtime_instruction_docs_disabled?,
  runtime_claude_md_excludes?}`),
  written once near the start by
  `manifest.py set-operator` — field by field, like `add-versions`: adding one
  not yet recorded is allowed, changing one already recorded stops. It sits
  beside `versions` rather than inside it, because a setting is not a version and
  because an LLM is recorded as a versioned tool only where it *produced a value*,
  which is a different role from running the procedure. The model names itself
  for `model`; `session_boundaries` comes from the person, like the approver's
  name, since a model cannot see how its runtime is handling the conversation.
  **`effort` is read, not asked**: the tool reads `CLAUDE_EFFORT` and
  records what it found, falls back to the person's answer only where the runtime
  does not expose it, and says which of the two it was in `effort_source`
  (`observed` / `stated`). **It can read at all because `containers/run.sh` names
  that variable among docker's arguments**: this tool runs inside the container,
  and docker passes nothing through unless it is named, so without that every
  real call would take the fallback instead. A reading away from the setting this skill specifies
  stops the run, above it or below it; carrying on off-spec is allowed, not
  recommended, and recorded in `effort_off_spec` — the specified value of the day,
  the person's name, the time, and their own words.
  `model` is compared too, and first. It cannot be read
  — no variable carries it — so what is compared is the name the caller gives for
  itself, against the `model:` in this skill's frontmatter, matched by family so
  that the alias means "this family, whichever generation is current". A model
  away from the specified one stops the run the same way, and carrying on is
  recorded in `model_off_spec`, a separate field from the setting's because both
  can be off at once and one note cannot say which departure it was given for.
  Both comparisons happen only in Claude Code. `runtime` records
  which it was — `claude-code` when `CLAUDECODE` or `CLAUDE_EFFORT` is set, which
  only Claude Code hands to a subprocess, and `other` otherwise — with the raw
  `CLAUDECODE` value beside it in `runtime_claudecode_env`. Under `other` the
  frontmatter's values are a reference: the model is recorded as named and the
  setting as stated, nothing is compared, and nothing is recorded as off-spec.
  `preconditions` holds the run to the runtime it recorded, as it does the model.
  It is judged before the setting because effort levels are calibrated per model:
  a band confirmed on an unconfirmed model has confirmed nothing.
  This is the run's *second* look at the model; the start-up gate's own is certain
  on one side only, since a frontmatter pin carries the specified value and can
  only make a model look as specified. This block is how a run says which
  conditions it was carried under.
  `runtime_config_dir` is the environment the run was carried in:
  the directory the runtime was pointed at for the operator's own settings — their
  hooks, notes, memories, skills and permissions — read from `CLAUDE_CONFIG_DIR`
  and never asked for, and `null` when no directory was named.
  `runtime_config_is_default` says that second case as a value rather than
  leaving a reader to infer it from an absent one. Being on the default is not a
  fault and never stops a run: someone using this pipeline for their own work
  uses their own environment, and a set that refused that would refuse the
  ordinary case. A run carried *without* the operator's settings says so in its
  own record.
  `preconditions` compares it before every stage, the way it compares the model
  and the setting: what is caught is the environment changing mid-run, not which
  environment it is.
  `runtime_instruction_docs_env` and `runtime_instruction_docs_disabled` are the
  one part of that environment the directory does not cover:
  the operator's instruction documents — their `CLAUDE.md` and everything it
  imports — are loaded whatever `CLAUDE_CONFIG_DIR` says, so a run whose hooks,
  memories and skills were all absent can still have been carried under a long body of
  someone's own instructions. The runtime is told to leave them out by
  `CLAUDE_CODE_DISABLE_CLAUDE_MDS`; the field holds the value read from it and the
  judgement made from that value, for the reason the two directory fields are two:
  a record only a reader who knows the rule can read is not a record for the person
  it was handed to. Read, never asked for, and never a reason to stop — the
  documents being in force is the ordinary case. `preconditions` compares this one
  before every stage too. Two limits, both worth stating. A run that kept the
  documents out some other way — moving the file aside, say — reads here as though
  they were in force,
  because the field watches the variable and nothing else. And whether the runtime
  treats a given string as "off" is that program's business, which is why the value
  read is kept beside the judgement rather than replaced by it.
  `runtime_claude_md_excludes` is the other way to keep those documents out:
  the variable above also stops the runtime's automatic memory, which a person
  using this set may have switched on, so a run carried with it is not carried
  under their conditions. The documents can instead be named in the settings
  directory's `claudeMdExcludes` — every `CLAUDE.md` of the kinds the runtime
  reads, in each directory above where the session opens, the operator's own
  `~/.claude/CLAUDE.md` included. The field holds that setting's value as
  written, or null. The container is not handed the settings directory, so
  `containers/run.sh` reads the file on the host (`effort.py claude-md-excludes`)
  and hands the value in as `UTADOLI_CLAUDE_MD_EXCLUDES`, clearing
  any value the caller had first. No judgement is recorded beside it: which files
  a pattern actually kept out is the runtime's to decide, and `/context` in the
  session lists the memory files it read. Read, never asked for, never a
  reason to stop, and compared before every stage. Its limits: only the settings
  directory's own `settings.json` is read (a project's settings can carry the same
  key), and without `python3` on the host, or outside run.sh, it reads as null.
  `context_summaries` is the list of times the conversation was folded up.
  The orchestrator cannot see it happen — a conversation
  carried forward as a summary looks, from the inside, like one that was never
  broken — so it is recorded when the person notices and says so, with
  `manifest.py note-context-summary`. Each call appends one occasion
  (`{at, stage}`, `stage` being `null` for the run-up and for between two
  stages); nothing is rewritten, and the count is what a later reader needs to
  judge what a run carried through a single conversation is worth as evidence.
- `files`: per-file index `{path, content_hash, role, origin?, stage?}`. Source
  registers materials. Every finalized stage output is registered by
  `finalize.py` itself (its pass 3, with `stage` taken from the result-meta).
  So the rule "stage outputs are registered too" holds by construction rather
  than per-stage discipline. The orchestrator's own `checks/` and `overrides/`
  are registered by `place_in_run.py place`, the same call that puts them in the
  run (`add-files` stays the way to index anything else, such as the material
  tree). `role` is schema-required and says **who put the file there**:
  `material` | `stage-output` | `orchestrator-output` | `hook-output`. The last
  one is what a hook wrote (in Claude Code with the plugin installed), not the
  model: `screens/` and `scope-writes/`, by the exit hook from what the harness
  handed it, and `excerpt-checks/` and `reader-readings/`, by the upstream
  reader's exit hook. It is its own role because a hook is neither the
  orchestrator nor a stage.
  `add-files` derives it from the path when not given, out of a table of the
  known run locations, and **refuses a path that matches no entry** instead of defaulting one. The manifest is append-only, so a role written wrong cannot
  be corrected afterwards (the same reason the `versions` map refuses a
  non-version value). `finalize.py` resolves the role in its pass 1, before any
  rename, so an unrecognised location fails closed with nothing moved. A new
  kind of file in the run is therefore a layout decision: add it to the layout
  above and to the table in `manifest.py`. `stage` is not written on an
  `orchestrator-output` or a `hook-output`. Which stage consumes it, or which
  stage's gate a screen belongs to, is what the path and the file name say.
  Making the field mean both "who produced it" and "who it goes to" would leave
  it readable as neither.
- **What the index deliberately does not carry, and why**.
  Invariant I17 reads the index back against the files on disk, so "in the index"
  is a checkable claim -- but it says nothing about a file the index never
  mentioned, and an unwritten rule about what is left out is how one goes missing
  without anyone noticing.

  | Not in the index | Why |
  |---|---|
  | `README.md` | Generated *from* the index and says nothing the index does not; carrying it would make the index describe its own rendering. |
  | `manifest.json` | The index itself. |
  | `downloads/<archive>` | The transport archive: the fetch stage's record already holds its digest (`stages/source-fetch.json`, `source-result.json`), and it is deliberately outside the scan tree (I6). |
  | `.staging/`, `.history/` | Not finalized yet, and superseded versions. Neither is part of what the run holds now. |
  | `.side/` | What the run keeps that is not its record (What a run keeps that is not its record, above). |

  **`overrides/<stage>-wording.yaml` *is* in the index**, like the `.json`
  beside it: the person edits a draft under `.side/`, and `place_in_run.py`
  places the confirmed file and registers it. `apply_wording.py` registers it
  again as it reads the confirmed bytes (identical bytes change nothing), so the
  index and every `wording_ref` that names it by path and content hash carry the
  same hash. **`overrides/<stage>-wording.drafted.yaml` is in the index too**:
  the run's draft, placed by `place_in_run.py` before the person is asked. The
  fill and the closing check compare the confirmed file with it, which is how a
  `wording_ref` says whether a sentence is still the run's draft
  (`kept_as_drafted`), and, with the confirmed file's `my_own_words` line,
  whether it is the person's own words the run typed in (`given_by_person`).
- `partitions`: cheap freshness via a tree hash per partition
  (`materials/upstream`, `materials/build-generated`, `materials/build-fetched`).
- `ledger`: append-only, one entry per stage run, with the three axes in separate
  fields: `outcome` (success|failure; failure = fail closed), `completeness`
  (complete|partial) + `markers`, and `inputs_hash` (the freshness key).
  Manual-approval gates also carry `gate{kind,decision,by,at,carried_exceptions[],resolutions[],displayed}`.
  A person's answer that sends the run back is `decision: sent-back` with
  `sent_back_to` naming the stage it goes again from (`gates.md`, `send-back`).
  The send-back is open until that stage appends a later entry. While it is
  open, that stage reads stale and the stages after it are not satisfied.
  `by` on an approved manual-approval gate is the approver's name in the same form as the
  attestation signer (`Name <email>`), never a short handle.
  Exceptions live in the result files; the ledger keeps only markers and a count,
  and manual-approval gates carry grounds references (`path` + `content_hash` + exception
  `id`).
  `resolutions[]` is the disposition table for those carried exceptions: one
  `{ref_id, disposition, note}` per disposed `ref.id`, with
  `disposition` = `resolved` (cause removed, value settled) / `accepted`
  (tolerated, the exception stays) / `rejected` (sent back). A manual-approval
  gate disposes of what the upstream auto-advance stages carried to it as well
  as what its own stage raised. So `ref_id` may name any `ref.id` carried
  earlier in the ledger. There is no one-to-one tie to the stage's own list, and `check_run_consistency`'s I8 is what stops a `ref_id` nothing ever carried
  (`gates.md`, carrying exceptions). Do not write gate
  minutes or the substance of decisions here — the substance lives in the stage
  result file (for conclusion, each cell's `human_decision`); `note` is one
  short line, optionally pointing there. The unresolved list is derived
  **ledger-wide**, never stored: every `ref.id` any entry carried, minus every
  `ref_id` any entry's `resolutions` names.
  A carried exception may also take a one-line `note` of its own — the cause,
  which the reference alone does not give the next gate (`gates.md`, Carrying
  exceptions).
  `displayed` records what a manual-approval gate put in front of the person:
  `items`, the ids it presented in the order it presented them, and `evidence`,
  the materials it showed as path + content hash. Every
  manual-approval entry carries both: the schema requires `displayed` when `kind`
  is `manual-approval` and `evidence` inside it, and the write path validates the
  whole manifest before appending, so an entry that leaves either out is refused
  at the entrance.
  Each `evidence` entry has to resolve inside the run:
  either the index carries that path with that content hash, or an archived
  version under `.history/` carries those bytes. A path outside the run, or one
  under `.side/`, is refused — a file under the workspace's `.work/obligations/`,
  for instance, is in no part of the run, so grounds a person approved on could
  not be reopened.
  The archive counts because a gate records the bytes it *showed* while the index
  says what the run holds *now*: a stage that runs twice moves the shown version
  to `.history/`, so demanding the index alone would refuse a correct run.
  Invariant I19 checks the same thing again when the run closes. The entrance is where it has to be refused, because
  writing `displayed` after the fact records what someone reconstructed rather
  than what the gate showed. Auto-advance entries do not carry it — they put
  nothing in front of a person. The wording is
  deliberately absent: it is composed fresh each time, so recording it would make
  the run's record differ on identical input. What this buys is that "a gate
  approved what it displayed, and nothing else" becomes checkable —
  `check_run_consistency`'s I9 refuses a `ref_id` disposed of at a gate whose
  `displayed.items` does not name it.
  `effort_observed` is the setting in force when this stage ran,
  stamped by `append_ledger_entry` itself — the one write path — so it is a
  reading and not a value anyone retyped. A setting persists across sessions, so
  another skill's gate can move it between two stages of the same run. That is why
  the per-entry field exists alongside the run-level one. It is also why
  `manifest.py preconditions` refuses to start a stage whose setting no longer
  matches what the run recorded.
  The model is checked at the same place, but has no per-entry field.
  `preconditions --model-id <the model you are>` compares
  the name the caller gives against `operator.model` and refuses a stage where they
  differ. A model chosen in one session lingers as the next one's default. That
  is the same exposure the setting has, and a larger one, since nothing was
  looking. It is stricter than the opening comparison, on purpose. The
  frontmatter holds an alias, so any generation of the specified family may open a
  run. But `operator.model` is the full identifier the run recorded, so a later
  stage on a newer generation counts as a change. A run that recorded one
  generation and carried a stage on another cannot say which model it was measured
  on. There is no per-entry stamp because there is nothing to read. Stamping
  the caller's own word on every entry would put a report where the setting has a
  reading. What the run can read about its own conditions it reads, and a
  person's word stands in only where nothing can be read. One comparison at the opening and one
  before each stage is what the model gets.
  `started_at` and `ended_at` say when the stage ran. `ended_at` is
  taken by `finalize_and_record.py` itself, which knows it for certain;
  `started_at` is passed in with `--started-at`, because only the caller was there
  when the stage began — take it at the stage's entrance with
  `date -u +%Y-%m-%dT%H:%M:%SZ`. The pair is what separates the time spent inside
  a stage (the transforms, and the person reading at a manual-approval gate) from
  the time between stages (thinking, and changing sessions); with `ended_at`
  alone the two fold into one interval. **The person's reading time is inside the
  stage because of when the entry is written**. At a manual-approval stage, the
  append is the step after the gate, not before it (`gates.md`). So `ended_at` falls at or after the gate's own `at`. `ended_at` is always taken;
  `started_at` is optional, and `finalize_and_record.py` prints a note when it is
  called without `--started-at` — a half-measured stage should not look measured.
  `check_run_consistency`'s I11 refuses a time that does not parse, a
  `started_at` later than its own `ended_at`, and an `ended_at` earlier than the
  previous entry's (equal times pass: one approval can finalise two entries).

## Which key identifies a file

A file in a run is identified by **its content and its place, as a pair**. Neither
half alone is the key, and which half a given question needs is not a matter of
taste:

| The question | The key | Why |
|---|---|---|
| What licence did we conclude for this file? | content hash | Same bytes, same conclusion. A run can hold the same file at several places and must not conclude two different things about them. |
| How many files are provided, and how many were examined? | place | Same bytes at two places is two files to a recipient and two rows in a census. Counting by content alone undercounts whenever the same bytes sit at two places. |
| Has anything been tampered with? | content hash | Changed bytes give a different hash, wherever the file sits. |

**A file the build generated has two true spellings**, and the run uses each in
one place only:

    where the build had it        build/zlib-1.3/zconf.h
      -> the name a recipient reads (the SBOMs and the embedding input), because
         it says "this file was generated during the build". Carried from stage 5 interpretation
         onwards as `build_path`, and kept for good in the captured store's index
         (`captured/<sha256>/metadata.json`, `original_path`).
    where the run keeps it        materials/build-generated/zlib-1.3/zconf.h
      -> every reference inside the run, from the moment the source re-run
         incorporates it. One internal spelling, so everything joins.

Stage 4 trace's record is the exception, and only in itself: at the time it is written
the file is not in the partition yet, so the build spelling is the only place it
can name (`trace-result.json`, `involved_files[].path`). Stage 5 interpretation swaps it.

**Getting this wrong reaches what a recipient gets.** A captured file carried
into resolution_view under the build spelling is missed by both consumers that
join that list to the per-file findings by path: the file is classified as outside
every distribution unit, and its copyright notice falls out of the attribution the recipient
receives. Invariant I18 compares the two sides by path, so the gap cannot reopen
silently.

## Freshness (is a stage stale?)

A stage's `inputs_hash` is computed from **only its inputs** — the
upstream content hash(es) it consumes, the tool versions, and the configuration
inputs. Each input is a **typed component**: `artifact` (a file's
hash), `tree` (a partition's tree hash), `tool-version`, or `options`. The
orchestrator folds them with `scripts/combine_inputs_hash.py --stage <s>`, which
prints `{inputs_hash, inputs}`; it passes `.inputs_hash` to `scripts/manifest.py
freshness` (that tool only compares it to the stage's latest ledger entry and
prints `up-to-date` / `stale`) and keeps the whole `inputs` map for the ledger
entry. The `--stage` argument is what makes the component names enforceable: the
combiner holds a table of the names each stage may fold, with each name's kind
and whether it is required, and exits 2 on anything that disagrees. The recorded components fold back to `inputs_hash` —
`check_run_consistency`'s I5 verifies `combine({name: value}) == inputs_hash` —
so the freshness key is a reproducible record, not an opaque scalar. The
code that makes each stage's output is in the key as `skill`, which the
combiner computes itself from the installed plugin (the stage's skill directory
and the shared scripts it reaches) and refuses on the command line: a fixed
version installed into a stopped run re-runs the stages whose code changed and
their downstream, and no other. The provenance of the whole set is still
recorded once in `toolchain.pipeline_provenance`. Each stage's SKILL.md states
which components go into its freshness key.

Re-runs keep final names stable; a superseded version is moved aside to
`.history/` rather than deleted, **named with the ledger seq that produced it**:
`.history/seq<N>-<final-name>` (e.g. `.history/seq3-scan-result.json` after the
captured re-scan, `.history/seq17-verification-result.json` after the manual
confirmation was overlaid). The seq prefix ties each superseded version to the
ledger entry that finalized it, so the full succession can be replayed from the
ledger alone. `.history/` sits at the run root, so `<final-name>` is the final
path's last component (`stages/scan-result.json` archives as
`seq3-scan-result.json`).

An `orchestrator-output` has no producing entry — the ledger holds one entry per
stage run — so it takes the seq of the entry that **consumed** it: a
`checks/spdx-id-report.json` superseded because verification is being re-run is
archived under the seq of the verification entry that last read it. The
succession still replays from the ledger; only the direction of the tie changes.
This stays rare by construction, because a check report enters `checks/` only
when the final gate rests on it (layout, above).

**`scripts/place_in_run.py` is the one door that does this**, and both ways into
the run go through it: `finalize.py`'s pass 2 for a stage output (planned in its
pass 1, so a name that cannot be derived stops the call with nothing moved), and
`place` for the orchestrator's own `checks/` and `overrides/`. Without one door
the rule would be discipline only, and a rename straight over the file that is
there loses the version it replaces. Which entry a
superseded version belongs to is derived, not stated:

- a **stage output** takes the seq of the last ledger entry whose `produced`
  names that final path — the entry that put those bytes there.
- an **orchestrator-output** takes the seq of the last entry whose recorded
  freshness `inputs` folded this file's content hash (a check report is a
  component of the stage it is handed to, so the fold *is* the record of the
  reading). When no entry folded it — `overrides/<stage>.json` is not a freshness
  component, except `overrides/report.json`, which stage 9 report folds — the
  path names the consuming stage, so that stage's last entry is the answer. `checks/run-consistency.json` answers to neither: it is
  written after verification has been recorded (folding it would mean verification
  consumed a report about verification) and its path names no stage, so it takes the
  seq of the entry that produced `verdict-record.json` — the artifact that points at
  it. A ledger with no such entry refuses the placement and says which artifact it
  looked for.
- when neither answers, the call is **refused** and `--seq <N>` states the number
  instead. This is what a per-unit `self-describing-binary-<unit>.json` placed
  into `checks/` without being folded into verification's freshness key looks
  like: the placing and the folding have come apart, which is worth surfacing
  rather than guessing a number for.

Two more rules keep the archive honest. **Identical bytes supersede nothing**: a
file re-finalized unchanged is not archived, because the `.history/` copy would
carry no information. And **nothing is ever overwritten in `.history/` either**:
when two versions land on one archive name (the same entry finalized a name
twice, or two files share a last path component) the tool appends `.2`, `.3` and
reports the name it used, rather than dropping the version it exists to keep.

The run's `README.md` is outside all of this. `write_run_readme.py` regenerates
it from the manifest, and it says nothing the manifest does not, so it is neither
indexed nor archived.

## Starting another run at the same coordinate

**Nothing has to be moved.** A run opens in a directory of its own, named for the
moment it opened (above), so the next run at the same coordinate opens beside it
rather than on top of it:

```
<run-root>/zlib.net/zlib/1.3/default/
  20260720-091502/     a run that stopped at seq1
  20260721-140233/     the next one, opened the following day
  20260818-102231/     the newest
```

**Look before opening.** `scripts/manifest.py list-runs --runs-root <root>
--coordinate <c>` reports each run at that coordinate: when it opened, how far
its ledger got, and whether it finished (a verification entry recording success).
A run that stopped part-way is not waste -- it may want continuing rather than
replacing -- so which to do is the person's answer, not the tool's. A run that
finished is left where it is: its record is what a later reader comes back for.

**Nothing is deleted.** A run body is write-once and never committed, so a
deleted run is gone for good, and `.work/` is outside version control, so keeping
it costs nothing but disk. No
tool here removes a run; when a workspace fills up, that is a person's call.

**The `.history/` inside a run is a different thing**: it holds
superseded versions of that run's own files, put there by `place_in_run.py` when
a re-run of a stage replaces an output (above).

**A run is not set aside before the next one opens, because each run has a
name of its own**. A body sitting directly at `<coordinate>/` would
leave a second run at the same coordinate nowhere else to go. Setting the old
body aside is fragile because of everything a run leaves *outside* itself. Stage
working files and notes keyed by the coordinate, and scratch files keyed by
nothing at all, do not move with the body. So the next run would open with the
previous package's answers readable. A run's own name is what lets those files
move inside it, where they are carried without anyone having to remember them.
