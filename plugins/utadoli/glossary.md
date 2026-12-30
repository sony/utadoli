<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Glossary

This glossary defines the terms used by the `utadoli` pipeline. Each entry gives the definition, often a second paragraph on what the term means in practice, and the source. The source is the format, data or external tool the term belongs to when the pipeline reads or writes it. Otherwise, the source says whether it is a general term or one specific to this pipeline.

## Notation

- A skill is called by its full name (for example `utadoli-source`).
- A stage is called by its number and name (for example "stage 7 conclusion"), or by its name alone where only the stage can be meant (for example "conclusion's output").
- File names, directory names, field names and SPDX values are written in code font.

---

## Names and distribution

> **compliance** -- Complying with OSS license obligations, and the end-to-end work to do so. The documents of this set call the work as a whole by this word. Source: General term.

> **clearance** -- The act of reviewing and concluding licenses for each component. Used in prose to refer to that act; the work as a whole is called compliance. Source: General term (license clearance).

> **plugin** -- The distribution unit that bundles the set of skills. On install, the bundle is copied into the user's environment. Source: The plugin mechanism of the agent runtime.

> **the shipped set** -- The single directory `plugins/utadoli/`. Source: Specific to this pipeline.

> **what the recipient receives** -- The part of a run's artifacts that goes to whoever receives what you provide (the contents of `report/`: attribution notices, license texts, SBOMs, the guide and the report). A self-describing binary is not part of it: it is the provided bytes themselves, kept in `supplied/` beside `report/`. The rest of a run's artifacts (stage outputs, the ledger, screens, check results) is for the person who ran it and for auditors, and is not handed over. Source: Specific to this pipeline.

> **distribution** -- Something that someone distributes to others. Always write whose distribution it is ("the upstream distribution" for what the OSS under examination distributed, "the distribution of what you provide"). Not used for this tool itself (that is the shipped set), nor for what the recipient receives. In licensing, "distribution" normally means something handed to others, so without a qualifier it is unclear whose distribution is meant. The field `usage.distribution` in the usage declaration is a different thing: whether copies are distributed (see `usage.distribution`). Source: General term.

> **marketplace** -- A catalog that lists plugins. Source: The catalog mechanism of the agent runtime.

## Kinds of license information

> **declaration** -- Two different things. A *self-declaration* is what the package itself says its license is (see `declared`). A *usage declaration* is what the person states at the start of a run about how the software is distributed and used (stage 1 scope's `usage`: distribution form, distribution target, whether modified, network service, and so on). In licensing the first reading is the usual one, so in this set the bare word means it. The second is always written as "usage declaration". The file holding it (`distribution-scope.yaml`) is still called the declaration file, as the screens call it. Nothing else is called a declaration: a person stating that there are no license terms is written as "stating that there are none", and a checksum published by the upstream project alongside its distribution is a published checksum. Source: General term (declared license).

> **`detected`** -- A license found by scanning. Includes both high-confidence detections and clues below the threshold.
>
> In practice this is only what the scanner read; it is not a conclusion. Nothing goes into the attribution notices or the license texts on the strength of a detection alone: a person confirms it before it becomes `concluded`. Zero detections does not mean "there is no license"; that is what `NONE` is for. Source: SPDX `licenseInfoInFiles`; CycloneDX `evidence.licenses`.

> **`declared`** -- A license that the authors themselves declare, sourced from license files or manifest statements.
>
> In practice this is what the copyright holders themselves said. When it disagrees with `detected`, the work is to find out why before deciding which is right (vendored third-party code, local modification, or a stale statement are all common causes). It is a statement of fact, not yet a conclusion. Source: General term (declared license).

> **`concluded`** -- The final license, confirmed by a person.
>
> In practice this is the value that what you provide carries. It is the only one of the three that decides what goes into what the recipient receives (the attribution notices, the license texts and the SBOM); `detected` appears there only in the SBOM, beside each file's conclusion. A person decides it; this tool only lays out the candidates and the evidence. Source: SPDX `licenseConcluded`; CycloneDX `licenses`.

> **`scope`** -- The effective range attached to a declaration record: `package` (the whole package), `unit` (a named distribution unit), `subtree` (a subtree delimited by a path pattern), or `file` (the file itself). `unit` and `subtree` always name their target.
>
> In practice this is how much of the package a declaration covers. Mixed licenses inside one package are normal (vendored third-party code, subdirectories under another license), so reading every declaration as package-wide misses the mixed parts. `subtree` means "from this directory down", and the path is always stated. Source: Specific to this pipeline.

## Granularity

> **`file` / `distribution-unit` / `package`** -- The three granularities at which license information is viewed: a single file, one distribution unit (one unit of what you provide, such as a shared library), and the whole package.
>
> In practice this is the unit at which the answer is given. Whether something may be provided and what goes into the attribution are decided per distribution unit, because two shared libraries built from the same package can carry different licenses. Files are where the evidence is gathered, and the package is the unit for an overview; neither is where the answer is given. Source: Specific to this pipeline. In the SBOM, the distribution unit is the package and its files are the files.

## Value states

> **`NOASSERTION`** -- A placeholder that deterministic code writes, meaning "processed but undetermined". A person resolves it to a concrete ID or to `NONE`; it is never left in a conclusion.
>
> In practice it marks "not decided yet", not "no license" (that is `NONE`). While it is still in a conclusion, nobody has decided, so no decision to provide the software can rest on it. Source: SPDX.

> **`NONE`** -- Means "no license information exists". Used only for concluded; deterministic code never writes it, only a person does. It is the exception used only when nothing applies, even by inheritance or package declaration (a file that merely lacks its own license statement is not `NONE`, since this tool's inheritance rule gives it a license).
>
> In practice it records a person's finding that, after looking, nothing applies. It is neither "not decided yet" (`NOASSERTION`) nor "this file carries no license statement" (such a file takes the license it inherits; see inheritance). Source: SPDX.

> **`decided` / `proposed` / `pending`** -- The status of each cell in the deterministic conclusion (`conclusion-machine.json`): `decided` (the script settled it), `proposed` (the script proposed a choice, awaiting human confirmation), or `pending` (needs resolution at the human gate).
>
> In practice this is how the work is divided: `decided` only needs reading and confirming, `proposed` needs a yes-or-change on the proposal, and `pending` needs the person to look into it and decide. It says how much thinking is left to the person, not whether the run may continue.

> **`satisfied` / `blocked` / `needs-review` / `not-applicable`** -- The status of each verification check: `satisfied`, `blocked` (a missing `must` or a violated `must-not`), `needs-review` (a person must review), or `not-applicable`. Approval is possible only when there are zero `blocked` and zero unresolved `needs-review`.
>
> In practice this is the list the person signing off reads last. A single `blocked` prevents approval. `not-applicable` means the obligation does not apply to the way the software is provided, and the reason is recorded, because a later change to how it is distributed can make it apply.

> **`needs-decision` versus `needs-review`** -- assessment's `needs-decision` means a choice must be made (which way to satisfy an obligation); verification's `needs-review` means a person must review (coverage or a manual check). They denote different actions.
>
> In practice the two ask for different acts. `needs-decision` asks someone to choose how an obligation will be met (providing the source, or writing a written offer, for example); `needs-review` asks someone to check that the evidence behind a conclusion is complete. The first needs someone who chooses and the second someone who checks, and these can be different roles.

## Copyright terms

> **`copyright notice`** -- A statement asserting copyright, found in source or license files.
>
> In practice this is text handed to the recipient verbatim: it is copied into the attribution notices character for character, without being summarised or translated. Source: General term.

> **`copyright holder`** -- The party that holds the copyright. Not necessarily the author (rights may be assigned to an employer).
>
> In practice the run keeps the holder apart from the author: it records each as detected and does not put one in place of the other. Source: General term.

> **`author`** -- The person who wrote the code. Treated as a weak, separate signal, not a synonym for the holder.
>
> In practice it is a clue toward the holder, never a substitute for one. When only the author is known, that is recorded as such rather than assumed to be the holder. Source: ScanCode detects copyrights, holders and authors separately.

> **`attribution`** -- The obligation to give attribution.
>
> In practice this tool's output for it is the attribution notices: the copyright notices and the license texts, gathered into a document provided with the software. What goes in is driven by the conclusions (`concluded`), not by the detections. Source: General term.

## Data and artifacts

> **artifact** -- Always say whose artifacts they are: a run's artifacts (everything the run produces and keeps) and what the recipient receives (the part handed to whoever receives what you provide). To say who produced a part, write "output": stage output, orchestrator output, hook output, and a stage's own output. So a stage's part is its output, not its artifact, and the whole is the run's artifacts, not the run's output. Source: Specific to this pipeline.

> **distribution SBOM** -- The bill of materials (SBOM) that this tool produces, in both SPDX 2.3 JSON and CycloneDX. It is one of the things the recipient receives.
>
> In practice it is the table the recipient reads to see what is in the provided software and under which license. The per-stage JSON records (`source-result.json`, `conclusion-result.json` and the rest) are not SBOMs: they hold the evidence behind the conclusions and are not handed over. Source: SPDX 2.3 and CycloneDX.

> **record** -- As a verb ("to record"), used as is. As a noun, name which record it is: the run itself (a compliance record; see the run location), the records a run holds (the run's records), the verdict record (`verdict-record.json`), the attestation record (`attestation-record.json`), the screen records (`screens/`), or the ledger (`manifest`). They are different things, so the bare word does not let a reader follow it. Source: Specific to this pipeline.

> **confirm / finalize** -- Three different acts; always say what is being confirmed. (1) Finalizing a stage's output (`finalize`): landing it in a write-once place and recording it in the ledger. (2) A person confirming wording: keeping a drafted file after checking it (the confirmed wording). (3) Confirming a conclusion: stage 7 resolving an either-or into one. For the state of a value, write "a confirmed value". Do not use this word for things that are neither an act nor a value: trust is placed, not confirmed. Source: Specific to this pipeline.

> **`materials`** -- The complete set of input source files that a compliance run analyzes.
>
> In practice this is exactly the extent of what the run can claim to have examined: a file that is not here was not examined and gets no conclusion. Build-generated files that end up in what you provide are part of it too (see `captured build files`).

> **partition** -- A storage area for materials, separated by origin: `upstream`, `build-generated`, and `build-fetched`. Source: Specific to this pipeline.

> **`downloads`** -- A run-root directory holding the transport archive (tarball, etc.) that source fetched, kept apart from `materials/`, which holds only the extracted material. The same word also names `source-result.json`'s top-level `downloads[]` array (the record per acquired item, one entry per PURL); say which is meant.
>
> In practice it keeps the archive exactly as received from upstream, so that later, when asked whether this really was the version and the distribution examined, its digest can be recomputed and shown.

> **origin label** -- A label in the binary-to-license correspondence table marking each source's origin: `upstream`, `captured`, or `build-environment`. Source: Specific to this pipeline.

> **`captured build files`** -- Files generated by the build and involved in it (in neither the upstream materials nor the build environment), recovered after the build.
>
> In practice these are files that are not in the source archive yet end up inside the provided binaries. Looking only at the upstream tarball misses them entirely, and since they can carry their own license statements, missing them can mean providing the software with incomplete attribution.

> **`license findings`** -- The per-file license detection candidates produced by scan.
>
> In practice these are material for a person to read; a person decides which ones to take at the stage 7 conclusion gate. Several candidates per file is normal. A large count does not mean many licenses -- often it is the same statement picked up repeatedly.

> **`manifest`** -- The ledger: a single file at the run directory root. It holds an index of all files (path and content hash) and an append-only record of the run (which stage completed when, with which tool versions).
>
> In practice it is the single record that makes a conclusion traceable afterwards: which stage ran when, with which tool versions, and therefore whether the same conclusion can be produced again. When a question arrives after the software is provided, this is what backs the answer. Source: Specific to this pipeline. Note: this `manifest` (the run ledger) is distinct from `source_kind: manifest` (structured package metadata such as `package.json`), which is a value in the declared container.

> **binary-to-license correspondence table** -- A table that, for each provided binary, gathers the licenses and copyrights detected in its constituent sources. Source: Specific to this pipeline.

> **open data** -- License data that its maintainers publish for anyone to use: the SPDX License List, the OSADL license obligation checklists and compatibility matrix, and the ScanCode LicenseDB. Source: General term.

## Stages and components

> **stage** -- A unit that transforms data in sequence, forming the body of the pipeline. There are ten, each a separate skill. Source: General pipeline term.

> **orchestrator** -- The entry point that drives the whole pipeline. This is the component the user invokes. Source: General orchestration term.

> **dispatcher** -- A read-only component that extracts declared licenses from manifests. Not a stage. In this version it reads no manifest format and extracts no declaration: a script looks for manifest file names and records whether one is there (`no-manifest` when none is); license files and file headers are still read by scan. Source: General dispatch term.

## Cross-cutting mechanisms

> **tool** -- Three different things, told apart by their qualifier. The whole pipeline is "this tool". One script is "the tool for X", named by what it does (the tool for finalizing is `finalize.py`). The external toolchain (the scanning tools and the instrumented build) inside the version-pinned container is "the pinned tools". The bare word is not used. The operations the runtime permits a skill are not called tools; they are written as "the operations the runtime permits". Source: Specific to this pipeline.

> **check** -- Two different things, told apart by their qualifier. Checks inside a run are consistency checks and type validation, kept under `checks/`, which leave their result as an artifact. The run's closing check and the check over the explanation log are both of this kind. Screen checks look at what was shown to a person, at the exit. Source: Specific to this pipeline.

> **screen** -- A screen is one framed block the orchestrator puts into the conversation. The label on the first line inside the frame says what it asks of the reader. `[Confirm]` asks the reader to confirm a fact, and `[Approve]` asks for approval (the run proceeds on this decision). `[Reply needed]` asks for an answer (an answer and its reason settle it). `[Action needed]` asks for a fix (an answer does not settle it, and the run stays stopped until it is fixed). `[For information]` asks nothing (read it), and `[Review]` asks the reader to review a summary. In Claude Code with the plugin installed, every turn that carried a frame is copied into the run as it was (`<run>/screens/`). Source: Specific to this pipeline.

> **choice screen** -- A screen whose question is answered by picking numbered choices, used where a gate needs a fact only the person holds and a list can hold it (how the component is used, at stage 1 scope). Each one offers "None of these fits", which asks the same thing item by item, and "I don't know", which records a value starting with `unknown-`. Source: Specific to this pipeline.

> **choice key** -- The name each choice on a choice screen carries, independent of its place in the list (`consumer-device`). The usage declaration's `usage-answers` keeps keys, not numbers. Source: Specific to this pipeline.

> **confirmation** -- The name of a step where a person or the orchestrator confirms something (the freshness confirmation, the precondition confirmation, the acceptance confirmation). The screen label `[Confirm]` is the same thing: it asks the reader to confirm a fact. The scripts that run inside such a step are called checks and validations; the step itself is not called a check. Source: Specific to this pipeline.

This pipeline separates four parties that decide things: external data, deterministic code, the LLM, and human decision. They form one set, and the artifacts record which of them decided. The next four entries are these four.

> **deterministic code** -- A process that always yields the same answer for the same input; Python scripts carry it here (as do external commands that only query and change nothing). An LLM can answer differently for the same input. Source: General term (determinism). In agent design, a system that runs the LLM and tools along a path fixed in advance (a workflow) is called deterministic, in contrast to one where the LLM decides how to proceed (an agent); that is a different sense.

> **LLM (large language model)** -- A language model whose answer can differ for the same input. It never finalizes anything. Source: General term.

> **external data** -- Data that comes from outside this tool and is read-only for the rest of the run: the reference data obtained when the run opens (see shared reference data) and the scanner's results. Source: A classification specific to this pipeline.

> **human decision** -- The decision a person makes at a manual-approval gate. Source: General term.

> **gate** -- A stopping point between stages: the next stage does not start until the stage before it is complete. At five of them, the manual-approval gates, a person also reviews and approves the stage's output before proceeding. Source: The manual approval gate of CI/CD.

> **guardrails** -- The parts of the harness that stop and check, outside the LLM: hooks, gates, schemas and check scripts. The approval itself is the person's decision (a human decision), not part of the guardrails. They work in full only in Claude Code with the plugin installed (the plugin's README, "Where the guardrails apply"). Source: General term in agent design (checks on input, output and tool calls); the scope here is set by this plugin, since the term has no common scope.

> **harness** -- The part outside the LLM that carries the procedure and the checks. In this plugin it is the skills (the procedure), the deterministic scripts and the guardrails. In Claude Code it runs on top of the harness built into Claude Code (its conversation loop, permissions and sandbox). Source: General term in agent design.

> **up-to-date check** -- The mechanism that decides whether a stage's output is still valid (reusable) against the current inputs. Source: General build term.

> **`write-once`** -- The principle that a stage's output is never changed once written. Fixes are added forward as new runs.
>
> In practice the pipeline's scripts never overwrite the evidence behind a conclusion, so when an audit or a question asks what was decided at the time, the original is kept. What the run's checks cannot find when something else changes a file is listed in the plugin's README, "What the guardrails cannot stop".

> **`local-policy`** -- An organization's policy (such as risk tolerance). The pipeline runs without it.
>
> In practice it is where "how much this organization tolerates" is written. That differs per organization, so it is not carried inside this tool; without it the run still completes and the line is drawn by a person.

> **`override`** -- An overlay of package-specific human judgments, applied when the stage is re-run.
>
> In practice it is where a person supplies the right value when this tool's value does not match reality. This tool's own output is left untouched, and the reason is recorded. Source: Specific to this pipeline.

> **content hash** -- A fingerprint computed from a file's content. The canonical algorithm is SHA-256. Source: General term.

> **`snippet-hash`** -- A hash of a license text snippet after canonicalization. Used as a key to re-apply human judgments.
>
> In practice it is the key that lets a judgment already made be reused on the next run or on another package: when the same license text appears in another file or another version, the same judgment can be applied. Canonicalization absorbs differences in whitespace and line breaks, so the same text formatted differently still yields the same key.

> **`path + digest`** -- The key that uniquely identifies a file.
>
> In practice it is how a file is identified without relying on its name alone. The same name can appear in different places, and the same place can hold different content across versions. So the path and the digest of the content are always written as a pair. This is what keeps a conclusion and its evidence from pointing at two different files.

> **reason code** -- An identifier that deterministic code attaches to a judgment as its reason, so that the result can be reproduced in a fixed form. Source: Specific to this pipeline.

> **preflight** -- Not used as a bare word. It has named both the whole pre-run step and one script, so a reader cannot tell which is meant. Write *environment preparation* or `preflight.py` instead. The word survives only inside the stop cause `call/preflight-refused`, a value written into the run record.
>
> **environment preparation** -- The whole step of preparing the pinned tools and recording in the run that they were prepared.
>
> **`preflight.py`** -- The script that prepares the pinned toolchain container and compares the tool versions inside it against the pins. Always write it with its extension. Source: Specific to this pipeline.

> **attestation record** -- A single write-once record per run, capturing the signature at the final verification gate. It holds the target run, the paths and content hashes of the files that carry the signed substance, the files not yet deliverable, acknowledged points, the verification result hash, the signer, and the timestamp. It records the signer's name and the time; it is not a cryptographic signature. Source: Specific to this pipeline.

> **signed substance** -- What a signature vouches for: what the person judged. The concluded license of each distribution unit, the copyright notices, and the attribution file with the license texts that carry them (`report/ATTRIBUTION_NOTICES.txt` and `report/LICENSES/`). It is not every file the recipient receives: the SBOMs, the self-describing binary, `README-for-recipients.md` and `REPORT.md` are this tool's output, not something the person judged. No check holds the licenses the SBOMs give against the approved conclusion. Source: Specific to this pipeline.
>
> In practice a fault this tool made outside the signed substance does not stop the signature, and a fault inside it does. For example, a right holder left out of the attribution file stops the run, while an SBOM with mangled text is listed as not deliverable yet.

> **not yet deliverable** -- A file outside the signed substance that a stopping check refused. It must not be handed over until a fixed version of this tool makes it again. The recipients' guide names it under `## Not yet deliverable`. It is not an acknowledged point: a broken file is not one that may be handed over as it is. Source: Specific to this pipeline.

> **shared reference data** -- Reference data used across runs and kept by version. It is the five data sets obtained during environment preparation. These are the OSADL license obligation checklists (the obligation DB), the OSADL compatibility matrix, the SPDX id registry, the SPDX template corpus (the license texts), and the scanner's license categories. It is not redistributed. Each run's manifest records the versions used. Source: Specific to this pipeline.

> **run location (`.work/runs/`)** -- The default location for a run (a compliance record). Placed under `.work/` in the user's working area and named by a human-readable coordinate (`…/github/example/foo/1.2.3/default/`). Source: Specific to this pipeline.

> **clean -- the condition for advancing without a stop** -- The condition under which an auto-advance stage (source, scan, trace, interpretation, aggregation) or the dispatcher may advance without a human stop. It holds when the schema is valid, there is no hard failure, and there is not a single surfaceable exception (`scan_status` failure, trace degradation, interpretation conflict, low confidence). When not clean, the auto-advance stage does not stop; it carries the exception up to the next manual-approval gate. Source: Specific to this pipeline.

## License concepts

> **`license file`** -- A file whose body carries license text or notices. Includes not only `LICENSE` and `COPYING` but also `README` and files under `doc/` (defined by content, not by name).
>
> In practice this is where the license texts handed to the recipient come from. It is defined by content because upstream projects often do not use the name `LICENSE`: the text may sit at the end of a `README` or under `doc/`. Searching by name alone can mean providing it without the text. Source: Specific to this pipeline (defined by content, not by name).

> **inheritance** -- The rule that a file without its own license statement takes the license of the nearest enclosing license document, or else the package declaration. Only license documents and manifests are inherited from; a license text inside a README or another document is not. Source: Specific to this pipeline. Note: a file's `declared` license includes what it inherits, not only the statements inside the file itself.

> **`election`** -- Choosing one of the licenses offered by an OR expression (`A OR B`) in conclusion, to settle on a single license. Each side of `A OR B` is called an option. The SPDX specification calls `A OR B` a choice between licenses; from the author's side this is usually called dual licensing (multi-licensing when there are more than two).
>
> In practice it is deciding under which of the offered licenses what you provide takes the software. The choice changes which obligations apply, so a person chooses, and the reason is recorded. Source: The general concept of license election.

> **coupling** -- The degree to which a distribution unit is coupled with other software. Values: `mere-aggregation`, `process-call`, `dynamic-link`, `static-link`, `source-integration`. Source: Specific to this pipeline.

> **`as-built`** -- The form an actual build produces and that is provided, rather than the form the source declares.
>
> In practice the run looks at what is actually provided, not only at what the source declares. Code excluded by the build configuration does not end up in the provided item, and something absent from the declaration can still end up inside. Source: General build and supply-chain term.

> **`PURL` (Package URL)** -- A format for identifying a package (for example, `pkg:github/<owner>/<repo>@<tag>`).
>
> In practice it states, in a single string, exactly which package and which version was examined; a name and a version alone can collide with a different package of the same name. Source: The Package URL (PURL) specification.

> **`trace_status`** -- A value indicating whether a binary has a trace record: `traced`, `no-build`, `off`, or `unable`. At the aggregated distribution-unit view, `mixed` is added when a unit's binaries disagree. A file installed as it is (a script, a header) is `traced` when its bytes equal one upstream file, even without a record of the build (`traced_by: content-match`). So is a distribution unit's text file the build wrote itself (`zlib.pc` from `zlib.pc.in`): stage 4 trace keeps it as a captured file, and that one file is what is examined.
>
> In practice it says whether the sources that went into a binary can be stated with confidence. When they cannot (`off`, `unable`, `no-build`), the conclusion has to be drawn conservatively wide, and more goes into the attribution; when the trace holds, it narrows to the sources that actually went in. Source: Specific to this pipeline.

> **`distribution-form`** -- Whether a distribution unit is delivered in source form or in non-source (object) form. Values: `source`, `binary`, `source-and-binary`. A person confirms it.
>
> In practice the form of delivery changes which obligations the run lists. The OSADL Open Source License Obligations Checklists (OSLOC) set source delivery and binary delivery apart as separate USE CASEs, each with its own obligations. For some licenses, binary delivery carries obligations about the source (providing it, or a written offer). Getting this value wrong changes the whole obligation list. Source: The USE CASEs of OSADL OSLOC (source distribution, binary distribution). Specific to this pipeline.

> **`usage.distribution`** -- Whether copies are distributed: `external` (copies are distributed) or `none` (no copies are distributed). The default is `external`. With `none`, the obligations that come with distribution are not listed, and the run says how many that is.
>
> In practice this is what the person answered to "Do you distribute copies of this software?". What counts as distribution depends on the license and on the law that applies. If copies are distributed later, the value has to be changed and the run done again, or the obligations that come with distribution stay unlisted. Source: Specific to this pipeline.

> **`modified`** -- Whether the source has changed against the pristine upstream (edit, add, delete, or patch). Build flags (configure/make arguments, environment variables) are excluded; those belong to `scope.build`.
>
> In practice whether the source was modified changes what the run lists: OSLOC has Software modification as a condition (IF) under which some licenses carry further obligations, such as marking the changes or providing the modified source. Changing only build arguments, without touching the source, does not count here. Getting it wrong either adds obligations that do not apply or drops ones that do. Source: Specific to this pipeline.

> **`network-service`** -- Whether a distribution unit is offered to users over a network.
>
> In practice this value is the only way the run lists what OSLOC files under its Network service use case. Those entries are listed only when this value is set. Source: The Network service use case of OSADL OSLOC. Specific to this pipeline.

> **license compatibility** -- A directional judgment of whether co-existing licenses are mutually compatible. Uses OSADL's five values (`YES`, `NO`, `UNKNOWN`, `CHECKDEP`, `UNDEF`). Source: The OSADL compatibility matrix.

> **obligation database** -- A reference dataset of obligations keyed by license: OSADL OSLOC (external reference data, frozen for each run and read-only) plus an organization overlay (`local-policy`). This tool ships no per-license obligation data of its own: the obligations come from OSLOC. Source: OSADL OSLOC.

> **action and `materialized_in`** -- An action is a heading that restates an obligation as a concrete "what to actually do" (such as `include-attribution` or `provide-source`). `materialized_in` indicates where the action takes shape (`report-notice`, `source-or-offer`, `constraint`, `manual`). Source: Specific to this pipeline.

> **`verdict`** -- One schema name for two different judgements. In assessment it is the license-compatibility verdict (`YES` / `NO` / `UNKNOWN` / `CHECKDEP` / `UNDEF`); in the final gate's `verdict-record.json` it is whether the run was signed (`signed` / `not-signed`). Always say which judgement is meant.
>
> In practice both surface where a person reads them, but they answer different questions. The compatibility verdict asks whether these licenses may sit together in what you provide. The signing record asks whether a person accepted this run's result. The first is a value read from the OSADL matrix; the second records a person's act of signing, and mixing them up makes a matrix value read like a person's sign-off. Source: Specific to this pipeline.

> **`units[]`** -- The same collision as `verdict`, on the distribution-unit side. interpretation's `units[]` is the per-unit composition (`{unit, binaries[{binary, trace_status, involved_files[]}]}`); conclusion's `units[]` is the unit x concluded cell (`{id, path, content_hash, unit, concluded, status, ...}`). Never write the bare name without saying which artifact's it is.
>
> In practice both are per-distribution-unit tables, but one holds the composition and the other the conclusions. What goes into the attribution and the SBOM is the conclusions; the composition is the evidence behind them. Source: Specific to this pipeline.

> **`resolution_view`** -- A field of `conclusion-result.json` only: per distribution unit, the resolved license of each constituent file. interpretation has no field of this name (its map is `units[].binaries[].involved_files[]`). Always name the artifact when naming the field.
>
> In practice it is the table that says, for one distribution unit, which files it is made of and under which license each stands. What goes into the attribution is decided from this table. Source: Specific to this pipeline.

> **`check_kind`** -- A value marking whether a verification check can be done by deterministic code alone (`auto`) or needs a person (`manual`).
>
> In practice it separates checks that cost a person's time from those that do not: a run with many `manual` checks needs that much reading. Who does the reading -- legal, or engineering -- is not decided here; the action carries that. Source: Specific to this pipeline.
