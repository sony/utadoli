---
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

name: utadoli-assessment
description: >-
  Internal stage 8 (assessment) of the utadoli pipeline. From the
  concluded licenses, evaluates obligation applicability (re-derived from the
  OSADL Open Source License Obligations Checklists (OSLOC) this run is bound to, never invented) by selecting the USE CASE from the scope's
  usage, evaluates license compatibility (OSADL 5-value matrix), and holds the
  distribution gate (fail-closed on an incompatible pair, NOASSERTION, an
  undefined id, a concluded license absent from the obligation DB, or an
  unresolved choice). It gates the distribution units; the package union of
  components outside every distribution unit is a report/summary concern, not a distribution gate.
  Writes assessment-result.json. Manual-approval gate. Normally invoked by the orchestrator;
  invoke directly only to re-run this single stage.
model: opus
effort: high
compatibility: >-
  Reads the conclusion and scope outputs from the run and the obligation
  database (OSADL OSLOC, as published) and compatibility matrix (read-only,
  fetched when the run opened); no network at run time. Deterministic transform for the
  deterministic view; runs with the container python3 (helper venv for YAML/schema).
metadata:
  role: stage
  stage: assessment
  stage_number: 8
  gate: manual-approval
  preconditions:
    - conclusion is approved
  status: implemented
---

# assessment (stage 8)

**Vocabulary**: what the terms and values used here mean, in the work sense, is in
[`glossary.md`](../../glossary.md). That is the one place to look them up.

**Files this skill carries**:
- [`references/atom-actions.md`](references/atom-actions.md)
- [`references/attribute-actions.md`](references/attribute-actions.md)
- [`references/screen-names.md`](references/screen-names.md)
- [`references/screen-sentences.md`](references/screen-sentences.md)

**Responsibility**: from the concluded licenses, evaluate the applicability of
obligations and the compatibility of co-existing licenses, and hold the
distribution go/no-go gate (fail-closed). Obligations are not invented:
they are re-derived from the OSADL OSLOC (Open Source License Obligations
Checklists) this run is bound to, by selecting the USE CASE and IF conditions
from the scope's usage. Assessment does not judge "fulfilled or not" or
"legally sufficient" -- that is human review / local-policy. It gates the distribution units
(`units[]`); the package-level importance-ordered union lives in the conclusion
and is a report/SBOM summary, not a distribution gate target. The downstream structural check is
stage 10 verification. Output schema:
`schemas/v1/assessment-result.json`.

## Shared outer frame (every stage follows this)

This stage runs in a subagent. It does the work and stops; the orchestrator
finalizes, records the ledger, and runs the gate (orchestrator
`references/delegation.md`).

1. Read the inputs (run directory + prior outputs as path + content_hash).
2. **Re-hash each input** and compare. **Mismatch = fail closed.**
3. Validate inputs against their schema where one exists.
4. Do the stage work (below) -- the **deterministic** view.
5. Write `.staging/assessment-result.json` -- never overwrite a final file.
6. Return the **result-meta** JSON. Do not rename, edit the manifest, or gate.

## Inputs

- `conclusion-result.json` -- the human-confirmed conclusion (stage 7). Assessment reads
  `units[]` (each distribution unit's `unit` name and `concluded` expression). The
  `package` cell and the `files[]` cells outside every distribution unit are **not** gated here; they
  are the report's concern. The final file holds no NOASSERTION / unresolved OR /
  undefined id (resolved at conclusion's gate) -- assessment fails closed if any remain.
- `distribution-scope.yaml` -- `usage` (`coupling`, `partner`, `modified`,
  `distribution`, `network-service`, `user-product`) and each
  `distribution-units[].distribution-form`.
  These select the OSLOC USE CASE and IF conditions.
- **Obligation DB** (read-only, fetched when the run opened):
  `obligations/osloc/<version>/<license>.json` (the OSADL site's own JSON, taken as
  published). The result references it by version once. Alongside it,
  `licenses/<license>.txt` holds the quoted raw checklist for the same version --
  the sentence of license text each obligation name came from. Nothing in this
  stage reads those copies; they are kept because the site serves only the current
  version.
- **OSADL compatibility matrix** (read-only, fetched when the run opened, by
  `scripts/fetch_osadl_compatibility.py`; passed as `--compatibility-matrix`) --
  consulted only when a unit has two or more licenses; a single-license unit is
  trivially compatible and never consults it.
- the run's `reference/license-ranking.json` (**required**), built by the
  orchestrator once stage 1 scope was approved. This is where the obligation
  database's USE CASE keys are read; this stage does not read them itself, so
  the burden and the obligations cannot read the same keys differently. It is
  also where the two consequence-bearing top-level fields are read -- `COPYLEFT
  CLAUSE` and `PATENT HINTS`, with the license sentences the quoted checklist
  copy holds for them, which the site's JSON does not carry. The gate's fourth
  screen prints them verbatim; nothing in the deterministic transform reads them.
- `materials/upstream` (**required**) -- the package's extracted tree. Only one
  condition is answered from data rather than from the scope: Apache-2.0's,
  ECL-2.0's and ImageMagick's `IF Work Includes File "NOTICE"`, which holds when a
  file named `NOTICE` -- with or without an extension, in any case -- sits
  anywhere in the tree. Not only the files a unit is built from: a NOTICE is never
  compiled into a binary, so that narrower reading would answer "no" for every
  binary delivery and drop the obligation.
- local-policy overlay (optional).

## Stage work (deterministic view -> `assessment-result.json`)

Deterministic; implemented as this skill's `scripts/transform_assessment.py`
(stdlib only, 1:1 with the rules here; PyYAML reads the scope when available,
a minimal fallback reader otherwise). Call it with every input above. The
obligation DB and the matrix are shared reference data outside the run, and
`--obligation-db` is recorded as written, so give it from the workspace root:

```sh
transform_assessment.py --conclusion <run>/conclusion-result.json \
    --scope <run>/distribution-scope.yaml \
    --obligation-db .work/obligations/osloc/<version> \
    --license-ranking <run>/reference/license-ranking.json \
    --materials-dir <run>/materials/upstream \
    --out <run>/.staging/assessment-result.json \
    [--compatibility-matrix .work/compatibility/osadl/<version>]
```

**`--materials-dir` is not optional.** The tool refuses to run without it.
Without the tree the NOTICE condition is recorded as not evaluated, and none of
the NOTICE obligations under it reach the gate. For each distribution `unit` in
`conclusion-result.json.units[]`:

- **Decompose** `concluded` into individual licenses (split AND/OR; keep `WITH`).
- **Take the fired USE CASEs from the ranking table** (`use_cases.fires_when`,
  keyed by this unit's `distribution-form`) rather than reading the keys here
  (what is handed over is the mechanism below, not a per-license table). What
  the selection comes to:
  - `distribution-form` `binary` -> `Binary delivery`; `source` -> `Source code
    delivery`; `source-and-binary` -> both. A key written as OR alternatives
    (`Source code delivery OR Binary delivery`, as many licenses have it)
    fires on either side.
  - a combining `coupling` (`dynamic-link`, `static-link`, `source-integration`)
    with `partner` != `standalone` -> the combined-work / library / linked-work
    USE CASEs (only fire if the license's OSLOC has them; a permissive license
    like Zlib has none, so nothing extra fires -- the coupling input is still
    recorded in `selection.from`). Silence and an `unknown-...` value are
    weighed as combining, never as a "no".
  - `modified: true` -> the `IF Software modification` branch; `network-service: true`
    -> the `Network service` USE CASE whatever the distribution, and with
    `distribution: external` also the `IF Service offerings` branch.
  - `distribution: none` -> the person answered that no copies are distributed: the
    USE CASEs that come with distribution do not fire (the network case is judged
    on its own). Record them with the number of obligations under each in
    `selection.use_cases_not_fired`, and emit a `notice` that gives the number.
- **Re-derive obligations**: read each license's checklist in the Open Source
  License Obligations Checklists (OSLOC) from the DB and
  collect the `YOU MUST` / `YOU MUST NOT` atoms under the fired `USE CASE` keys and the
  satisfied IFs. Elective obligations (`EITHER`/`OR`) become `choices`, left
  unselected: which way is taken is how the software is provided, so an open
  choice does not hold the gate and stage 10 verification hands it over. Do not invent obligations; unknown OSLOC atoms map to
  `manual-review` (fail toward human). An IF condition with no declared input
  (outside the selection rules above) is not judged: the obligations under it
  are emitted with `status: conditional` and the condition's name in
  `condition`, and a `notices` entry (`unevaluated-condition`) says so -- never
  dropped, never read as holding. Dropped, they would leave every screen and
  REPORT.md (GPLv3's installation information under `User product`, CC-BY's URI
  under `Pointer To Copyright notices OR License`). A `conditional` obligation
  does not hold the gate, and its action is in `actions` like any other, so
  stage 9 report and stage 10 verification name it. Only the nine keys
  `YOU MUST`, `YOU MUST NOT`, `IF`, `EXCEPT IF`, `EITHER`, `OR`, `EITHER IF`,
  `OR IF` and `ATTRIBUTE` are read inside a use case (besides the branch
  numbers and the names). Any other key stops the transform, because walking
  past it would drop what it holds.
- **Read what sits under an atom, too**. An atom's `ATTRIBUTE` subtree
  says how the act must be performed (machine-readable, for three years, at no
  profit) and is recorded as `obligations_resolved[].attributes`, nesting as
  "A / B" paths; an IF holding only attributes becomes a path segment rather
  than a notice, because it fires nothing. An attribute naming an act of its own
  raises its own obligation -- **MPL-2.0's entire source-provision duty exists
  only as the attribute of `Inform Recipients`**, so reading atom names alone would
  let an MPL-2.0 unit pass the gate with no `provide-source` action. The table is
  `references/attribute-actions.md`, one row per exact attribute term (a few
  name an act; most are manner-of-performance). The transform
  reads it at start through `scripts/obligation_rules.py` -- there is no second
  copy -- and the orchestrator's `scripts/check_attribute_actions.py` checks it
  is complete over the DB each run fetches. **Completeness matters more here
  than for atoms**: an ungrouped atom falls to `manual-review` and reaches a
  person, while an ungrouped attribute changes nothing and the obligation simply
  reads lighter than it is -- which is why its rows are exact terms and never
  patterns.
  For `EITHER`, both branch positions are read -- OSLOC writes the first
  branch directly under `EITHER` and the rest under `OR`. Reading only `OR`
  would drop the first option, and many checklists put one there
  (Apache-2.0's four ways to pass on a NOTICE file would read as three;
  GPLv2's "hand over the source" would read as no alternative at all). Each branch's
  obligations carry `status: choice-required` and `depends_on_choice`; a branch offering only a different manner contributes
  its attributes as the option text.
- **Read an elective block whole**. A branch is walked like any other body: an
  `IF`, an `EXCEPT IF` or another elective block inside it is read, not only its
  atoms (LGPL-2.1's ways to pass on a combined work hold an `EXCEPT IF`).
  `EITHER IF` / `OR IF` is the same kind of block, with a condition naming each
  way. GPLv3's binary delivery is the case: on a customary medium or installed,
  or via the internet. The checklist writes the first way directly under
  `EITHER IF` and the rest under `OR IF` inside it. The condition names are the
  option text. They are not judged from the declaration, because how the copy
  goes out is the choice.
- **Normalize to actions**: each atom -> a standard action
  (`include-attribution`, `provide-source`, `provide-installation-information`,
  `state-modifications`, `same-license`, `disclose-on-network-use`,
  `keep-notices-and-rights`, `preserve-relink-and-debug`,
  `do-not-misrepresent-origin`, `manual-review`), with `materialized_in`
  (`report-notice` / `source-or-offer` / `constraint` / `manual`). The
  atom->action mapping is a set of rules over OSLOC's verbs and objects in
  `references/atom-actions.md` -- never OSLOC's text: an atom is reduced to its
  words (quoted strings and bracketed asides dropped) and the first matching
  rule gives its action. The transform reads the rules at start through
  `scripts/obligation_rules.py`, the only copy. **The DB is fetched fresh on
  every run**, so it can bring atoms no rule covers. The run-up therefore runs
  the orchestrator skill's `scripts/check_atom_actions.py` right after fetching
  the DB (orchestrator SKILL.md section 1b) and writes a readable table of the
  fetched atoms and the rule each one matched into the work area. Uncovered atoms fall to `manual-review` with `mapping_status: no-row`,
  so the gap is safe in direction -- what it costs is that the obligation is
  assigned by hand rather than by a rule.
  Notable mappings: "misrepresent origin" atoms
  (`Misrepresent Authorship` / `Misrepresent Modified work`, and the
  rename-the-modified-work atoms as their positive form) map to
  `do-not-misrepresent-origin`, never folded into `keep-notices-and-rights`
  (keeping notices and not lying about origin are different obligations, and
  they verify differently: notice-keeping compares source vs output deterministically,
  origin claims need a human); `Provide Installation information`
  (GPLv3/LGPLv3/AGPLv3 anti-tivoization) maps to the dedicated
  `provide-installation-information`, not generic `provide-source`. The one
  context rule: provide-source atoms fired under the `Network service` USE
  CASE become `disclose-on-network-use`. `actions` dedupes across obligations
  for report/humans.
- **Compatibility**: a single-license unit is `verdict: YES`, `pairs: []`.
  Two or more licenses -> read the OSADL matrix in **both directions** for every
  co-existing pair (`matrix[outbound][inbound]`, 5-value
  `YES`/`NO`/`UNKNOWN`/`CHECKDEP`/`UNDEF`; a license absent from the matrix is
  `UNDEF`) and aggregate by "is there a license every other can be taken into?"
  No such outbound -> `verdict: NO` (mutually or
  cyclically incompatible, hard block). A single viable outbound with a one-way
  `NO` -> `verdict: YES` but **propagation**: emit a `license-propagation` notice
  naming the license every other license in the unit can be taken into (the
  matrix's own answer, pair by pair) and route to the human gate. Only-uncertain
  blockers -> `UNKNOWN`/`CHECKDEP`/`UNDEF`, human gate. assessment recomputes on the
  final set (does not reuse conclusion's election). "Is the co-existence intended?"
  is dispositioned by the existing mechanisms (scope `excludes`/`non-distribution-units`
  for non-shipped, `gate.resolutions` for accept/reject, `local-policy`) -- no
  separate ignore list.
- **Gate** (fail-closed): `blocked` on a residual NOASSERTION, an
  unresolved OR, an undefined/unknown id, a concluded license **absent from the
  obligation DB** (i.e. not in OSLOC), or a compatibility `NO` (no viable outbound);
  `needs-decision` on license **propagation** (a
  one-way `NO`, `verdict: YES`), an uncertain compatibility
  (`UNKNOWN`/`CHECKDEP`/`UNDEF`), or an `unknown-*` usage; otherwise `pass`.
  `blocked`/`needs-decision` are not a ruling of "violation" -- they stop the
  go/no-go until a person resolves them.
- Each obligation carries `obligation_ref` (a key into the pinned DB); the verbatim
  text is **not** copied into the result.

> **Attribution goes in even where no obligation asks for it.** Even when no
> obligation requires attribution (e.g. Zlib binary delivery), report still puts
> the concluded (selected-side) license's copyright notices and its text as the
> package carries it -- the full text, or the lines that declare the license
> where the package has no full text -- into `ATTRIBUTION_NOTICES.txt`.
> assessment stays OSLOC-faithful about the obligation (not required); passing
> on the authors' own notices is report's default, a layer apart from the
> obligations. When you explain the block's last group under it, say it that
> way: it goes in although no obligation asks for it, because the authors put
> those notices there. Never say it goes in whatever the obligations say, or
> despite them -- that reads as overriding the obligation data, and nothing
> here does. This version has no setting that leaves it out, so do not offer one.

## Gate

**Manual-approval: always stops for a person -- this is the distribution go/no-go.**
Stage 10 verification later checks, structurally, that the `actions` were materialized in
the artifacts; assessment decides what is required, not whether it was done.
The orchestrator finalizes the deterministic view, records it as `needs-review`, then presents
the gate **top-down**, in the reader's language, with no internal ids / schema
field names / stage numbers on screen.

**The five below (1, 2, 3, 3b, 4) are screens, not five frames on one screen** -- 3 and 3b are two blocks and two screens, and 1 and 4 are more than one screen each, because each carries more than one subject (`references/gates.md`, One subject per screen, too). Put one up, take the reader's answer or their word to go on, then put up the next — the run-wide rule (`references/gates.md`, One decision per screen) applies here too. Put them all up at once and the approver has to send the screen back. Each screen is a layer-② `#`-rule frame with the act named in its label ([For information]/[Confirm]/[Approve]); a screen that asks ends with exactly one thing being asked, and one that tells ends with the sentence that says to say "next". The gate's two opening screens come before the first (`references/gates.md`, How a gate opens).

1. **Whole picture, on two screens.** First a [For information] screen with what is provided -- the distribution units and their concluded licenses -- which asks nothing. Then a [Confirm] screen with the scope premise the person declared (the six `usage` values: modified, coupling, distribution, partner, network-service, user-product) and what was compared against it; everything below about the premise goes on that second screen. The two are two subjects: what this run concluded, and what the person declared about what they provide. A view over `conclusion-result.json` and `distribution-scope.yaml` -- no new data. The premise arrives here with what was compared against it. The orchestrator ran `check_declared_vs_built.py` before interpretation and its report is in `<run>/.side/stage-meta/declared-vs-built.json`; this screen is where the run shows what came of it, since a passing check that nobody sees is a check that bought nothing. **Do not compose this table.** Run the orchestrator's `scripts/render_scope.py --block scope/coverage --scope <the run's distribution-scope.yaml> --report <that report> --names <scope skill>/references/screen-names.md` and paste the block it prints, unchanged. It carries the six values in a three-column table -- the value, what was declared, how far it was checked -- **each third cell beginning with *checked* / *partly checked* / *not checked*** and the reason after it, plus a tally of how many are in each state. The reader is looking at six things, not twelve, and the first thing they need is which of the six have any backing at all.
   - **Three were compared, each with the files it was compared from.** That every
     installed file is accounted for in the declaration and every declared file was
     installed (against `stages/trace-diff.json`); that a declaration of unmodified
     sources has no patch step in the recipe (inside the declaration itself); that the
     declared coupling and the distribution units' form sit together, and that no distribution unit
     went untraced (against `stages/trace-result.json`). **The block already carries the
     counts** the report holds, so the screen says how much was looked at.
   - **Five were not compared, and the block says so on their own rows.** Whether copies are distributed, what it is combined with, whether the function is offered over a network, whether it is provided inside a consumer device, and which form the provided software links against. Every one of them is a fact about the **product**, which no file in the run records; say that once, in your own words, below the block. Coupling is the one row that reads *partly checked* -- the form was checked, the provided software's actual linking was not. When the build makes both a shared and a static library, the run does not hold which one the provided software uses.
   - **An undeclared optional value is not a false one.** `user-product` may be left out, and stage 8 assessment treats absent as "nobody has decided yet" -- it lists the obligations under that condition as conditional and leaves a notice -- while `false` is a decision. Say which of the two this run has, right under the table, so *not declared* is not read as *not built in*.
   - **Close with the choice, not with a promise.** These five are still cheap to correct
     here: a wrong one is fixed by re-running forward from scope, and the obligation set
     is chosen again. Say that, say they will be shown once more before the signature,
     and then ask one question with two numbered answers -- it is as declared, or
     something differs and the reader says what. The question and the two answers are
     the block the orchestrator's `scripts/render_gate_screen.py --screen assessment-premise` prints, pasted
     unchanged as the last thing in the frame (`references/gates.md`, The question and
     the choices are printed). A screen that closes on the later confirmation alone
     reads as "nothing to do now".
2. **Per distribution unit: what has to happen. Do not compose this list.** Run the orchestrator's `scripts/render_obligations.py --assessment <this stage's output> --unit <unit> --names <this skill>/references/screen-sentences.md` and paste the block it prints, unchanged. A large language model (LLM) composing obligation sentences can deny one that fired, narrow its condition, or state a way of satisfying it that does not satisfy it. Those three errors mislead the reader, and reading the sentence does not catch them; only comparing the sentence with the data does. The block already carries what the screen needs. It carries the grouping by where each obligation is fulfilled, the direction on the prohibitions routed to a person, the *Built from* line per item, and the firing condition or the statement that the data has none. It also carries the attributes one per line or the same statement for them, and the `obligation_ref` grounds (openable in the pinned DB, so the person can verify and nothing can be fabricated). Last, the block carries the names of what is handed over regardless, and the path and content hash of the file the block was built from. Write the explanation outside the block, below it. The block prints the licenses' own use cases, conditions and attributes in English, verbatim, because translating them would put a reading of the license into the shipped tool. Explaining those in the person's language is yours to do, under the block, where the reader can hold it against the original directly above. The concluded value's own grounds (`conclusion-result.json`, path + content hash) also go outside the block. **What the block does not know**, and you add below it: the compatibility notice if one applies, and one line saying that the *Grounds* and *Condition* entries are the obligation data's own words. A remark about how to read a block is not a value or a name, so the remark belongs outside the block. In what you write below it, never call an obligation "unconditional" because the data states no condition for it: that reads a meaning out of an absence. **Why an obligation is in front of the person is in the block too, so do not restate it**. An obligation reaches `manual-review` two ways. Either a rule of the mapping table sends the atom to a person, or no rule covers the atom and the fallback put it there with no action assigned by anyone. The block says which, on the line under the atom's name. The same holds for the attributes: `attributes` is where "for three years", "to any third party", "at no profit", "machine-readable", "including the installation scripts and the tool chain information" live. The attributes decide what stage 9 report has to produce and what stage 10 verification can check. So the block names any of them the attribute table has no row for -- and says so when none of them lacks a row. An attribute with no row changed no action at all, so the obligation may demand more than the screen shows. Both values come from this stage's own output, so no check is re-run at the gate for them.

   The block gives a condition this run could not judge (`status: conditional`) on a
   line of its own, apart from the conditions that held.

3. **Compatibility. Do not compose this one either.** Run the orchestrator's
   `scripts/render_compatibility.py --assessment <this stage's output> --names
   <this skill>/references/screen-names.md` and paste the block it prints,
   unchanged. The block carries, per unit, the verdict, how many pairs were
   judged and each pair with its direction and value, plus the matrix version
   the run consulted. The block also says so when no pair arose. (See "What is
   easy to misread" below: a `YES` with an empty `pairs` means nothing was
   compared. A sentence saying "compatibility checked, no problems" then
   asserts something the run never established.) The exit hook rebuilds the block and compares it, so an edited
   one is held.
   Write the reading outside the block, below it. When a license propagates,
   name the license the notice names (the one every other license in the unit can
   be taken into, by the matrix), so the person confirms the distribution unit is as
   intended. That is a
   reading of the values, not a value, so it does not go inside.
3b. **How far each license reaches, on a screen of its own after compatibility. Do not compose this one either.** Run the
   orchestrator's `scripts/render_reach.py --assessment <this stage's output>
   --ranking <run>/reference/license-ranking.json --names
   <this skill>/references/screen-names.md` and paste the block it prints,
   unchanged. Per concluded license it carries the reach the run
   computed, what each of the two sources said, and the obligation wording
   that narrows the reach -- or the fact that there is none. That last line is
   the point: the obligation data has narrowing wording for only a few
   licenses (the LGPL licenses among them), and MPL-2.0's file-level limit is one of the things it has
   no word for. The
   run computes the reach from stage 1 scope on; without this block, how far a
   license goes would be said here in prose alone, with nothing to compare it
   against. **Say nothing outside the block that adds a limit the
   data does not state** -- the check that reads the prose around a block finds
   denials, not additions, so this one is on you. The exit hook rebuilds the
   block and compares it, and the run's closing screen check fails (G9) when an
   approved stage 8 assessment gate left no screen carrying it.
4. **The go/no-go, one subject per screen.** Each `blocked`/`needs-decision`
   item first, one per screen, with the ways to resolve it -- each is a decision of
   its own. There is no choice to select here: an elective obligation does not
   hold the gate, and no tool records a pick. Do not ask which way the provided software
   will take. Offer only the ways below for the item's reason (the start
   of its line in `gate.reasons`), and no other: each is one the run can carry
   out. Sending it back is a re-run forward from the stage named, recorded as
   `rejected`; accepting it is `accepted` -- the unit goes on, the record keeps
   the reason with what was looked at, and stage 10 verification puts it to the
   signer as a disposition to confirm. The question and the ways are the
   block the orchestrator's `scripts/render_gate_screen.py --screen <key> --run <run> --unit <the unit>`
   prints, the key chosen by the reason: `assessment-item-license-open`,
   `assessment-item-no-obligations`, `assessment-item-combination` or
   `assessment-item-usage-unknown`, as each bullet below names. What the
   answer leads to is `render_gate_screen.py --after <key> --answer <number>`.
   - `noassertion`, `unresolved-or` (`assessment-item-license-open`): only send it back to stage 7 conclusion,
     to answer the license or elect a side there. Do not offer accepting it:
     stage 9 report stops on a NOASSERTION left in a unit, and an OR left in
     one makes stage 10 verification's checks need a review that no answer at
     that gate settles, so the run could not be signed.
   - `missing-from-obligation-db` (`assessment-item-no-obligations`): say that the license is not in the
     obligation data, so none of its obligations has been assessed. Then offer the two ways: send it back to
     stage 7 conclusion when the concluded license is wrong, or accept it (the
     unit goes on with no obligations assessed for that license). Do not offer
     to fetch or pin that license's checklist: the fetch takes the whole
     published set and cannot add one the site does not publish.
   - `incompatible-licenses`, `license-propagation`, `compatibility-uncertain`
     (`assessment-item-combination`): send it back to stage 1 scope when the unit holds files that are
     not provided (declare them in `excludes` or `non-distribution-units`), send it
     back to stage 7 conclusion when a concluded license is wrong, or accept it
     -- as intended, or settled by someone the person names, whose issue or
     document URL goes in `references`.
   - `usage-unknown` (`assessment-item-usage-unknown`): accept it (the obligations stay as
     listed: the unknown value was already read as the answer under which more
     obligations apply), or send it back to stage 1 scope to declare the value.

   Then
   the [For information] screen of what the obligation data says in its own
   words, and the [For information] screen that says what this gate does not
   emit (both below).
   Last, the [Approve] screen: the gate `status` and its `reasons`, and the
   approval of the distribution, closing on the block the
   orchestrator's `scripts/render_gate_screen.py --screen assessment-approve`
   prints. One screen carrying all three would ask for
   the approval, the open items' resolutions and the reading of the limits at
   once. The result is the override layer, re-applied on re-run by the
   stable key + grounds hash. "Who does this" (clearance / engineering / legal) is the
   organization's to assign (role neutrality).
   Put the obligation data's own words on a screen of their own, and do not compose them. Run
   `scripts/render_assessment_limits.py --block assessment/clauses --assessment <this stage's output>
   --ranking <run>/reference/license-ranking.json --names
   <this skill>/references/screen-names.md` and paste the block unchanged. It carries the obligation data's own `COPYLEFT CLAUSE` and `PATENT HINTS` sentences verbatim, and, for a field the license does not have, says so together with what that does not mean. The block's English is the licenses' own and is not translated -- write the explanation in the person's language below it, outside the block, as with the obligation list. Say once, below the block, that the quotations are unfolded and can be copied out as they are. Nothing folds them here: inserting a newline the license does not have would break a reader copying the sentence out to search for it (that reason is yours). Do not describe how the quotation will look. How many lines it takes, whether a word breaks in the middle, where a continuation starts: none of that is known here. It depends on the width of a terminal this tool cannot see, and the reader is already looking at it. Saying it would put a claim about the reader's own screen into a screen that is otherwise made of measured values. These sentences are one subject, what the data says; what this tool does not say is the next screen's, and on one screen the two would put two subjects in front of the reader at once.

   **Say what this gate does not emit, on a screen of its own right before the [Approve] one, and do not compose that either.** Run
   `scripts/render_assessment_limits.py --block assessment/limits --assessment <this stage's output>
   --report <run>/.side/stage-meta/declared-vs-built.json --names
   <this skill>/references/screen-names.md --scope-names <the scope skill>/references/screen-names.md` and paste the block unchanged. It
   names what is emitted (the obligations), what is not (the consequence of not meeting one, the legal merits, this organization's own risk rating, whether the licenses combine with the person's own code), and, beside each thing not emitted, where to take it. Then it names what this answer rests on: the declared usage items no comparison looked at, which the answer takes from the declaration alone, and the obligation data and its version. Those were on the declared premise's screen and the compatibility screen before; they are gathered here because this is where the person signs. **The reader is being asked to sign; what they did not receive is invisible unless it is named**, and naming it is a statement about this tool's reach rather than a reading of any license, which is why it can ship at all (EU AI Act Article 14(4)(a)). Write the explanation in the person's language below it, outside the block. Do not answer a follow-up about consequence from your own knowledge: the answer is the quotation in the clauses block and the place this block lists beside that question. Say the place by its name; "the places in the block" leaves the reader to work out which place answers which question. `check_screens.py` fails the run's closing check if an approved stage 8 assessment gate left no screen carrying this block (G3), or none carrying the clauses block (G20).

### What may be asked here

The gate's opening screen carries at most three of these, filled with this run's
values (`references/gates.md`, Putting a gate on screen). The three are picked
from this pool **and** from the common requests in that same reference, by the
rule stated there: spend them on what the reader would be least likely to think of
asking. What follows is this stage's pool, not a fixed set of three.

- "What exactly do I have to produce to meet this obligation?" — which artifact realizes each obligation, and which ones constrain behaviour instead of producing a file.
- "Which combination of licenses was this verdict looked up for?" — which pairs were looked up in the compatibility matrix, in which direction, and which pair produced the verdict.
- "What would change if I modified it, provided the source, or offered it over a network?" — the obligation data's entry for the license, with what this run recorded for each use case and condition (below).

### When a person asks what a condition would require

**Do not answer from your own reading of the license. Paste the entry.** When a person asks what providing a unit would require under a condition -- if they modify it, provide the source, offer it over a network, link it statically -- run the orchestrator's `scripts/render_obligation_entry.py --assessment <this stage's output> --ranking <run>/reference/license-ranking.json --root <workspace root> --unit <unit> --names <this skill>/references/screen-names.md` and paste the block it prints, unchanged, on a screen of its own. It prints each license's use cases as the pinned obligation data has them, untranslated, and marks what this run recorded: which use case the declared distribution form selected, and under it whether each condition held, did not hold (with the declared value that said no), or has no record in this run. Write the answer below the block, and **say each condition and obligation by pointing at the line in the block that carries it**; a condition that sits under a use case this run did not select changes nothing this run requires. The exit hook rebuilds the block and compares it, so an edited one is held.

**The block ends with what goes into the deliverables even where no obligation asks for it** -- the same group, in the same words, as the obligation list's last group. A tree that lists "Forward License text" only under a use case this run did not select reads, on its own, as if a binary goes out without the license text. A sentence or a question may touch something that goes with a copy, such as the license text or the copyright notices. Then point at both places in the block: the line in the tree for what the obligation data requires, and the closing group for what goes in anyway. Say the second the way "Attribution goes in even where no obligation asks for it" above says it.

For example, asked what providing `libz.so.1` requires, an answer from reading alone can say that modifying zlib would select another part of the checklist. The Zlib entry attaches `IF Software modification` only under `Source code delivery`, so under binary delivery nothing changes; that answer is wrong, and the record of what the person confirms would carry it. With the entry on the screen, the line that carries the condition shows where it sits.

**What the block does not answer.** A question the data has no word for is not answered from the block or from your own knowledge. Such questions include patents where the license says nothing, the legal effect of a clause and what follows if an obligation is not met. For such a question, say that the obligation data has no such word, and that the question goes to the place the limits block lists beside it, said by its name. **A count of words is not an answer about the license** -- "patent" occurring on no line of the license text is a fact about the files, not a statement of what the license grants or withholds.

**Write down what the gate showed and settled, in `annotations`.** After approval, add one
SPDX-Annotation entry per thing the person actually settled -- **the entry's frame
here, its sentence from the file they confirmed** (`comment_wording` naming a
wording in `overrides/assessment-wording.yaml`, filled by `apply_wording.py`).
The things settled are what the gate showed the person, what the person asked and
what they were told, which carried item was disposed of and how, and what was
sent back. Give each entry the same `annotator` spelling as the ledger's
`gate.by` (`Name <email>`). The ledger
records *that* it was approved, by whom and when; it is a table of dispositions by
design and is not where reasoning goes. This is the distribution go/no-go, so a
later auditor holding only the run should be able to see what was looked at, not
just a signature. Stage 7 conclusion carries the same field. Without it, everything the
gate examined is left outside the run's records.

Record the disposition itself in `units[].human_decision`. The line between
the two fields is one sentence: `annotations` holds **what the gate showed and settled**,
`human_decision` holds **the disposition that let this unit move on**.
Write one per unit that was disposed of, with `action` carrying the same three
values as the ledger's `disposition` (`resolved` / `accepted` / `rejected`). This
is where an accepted incompatibility lives -- the ledger is a table of
dispositions and is not where the reasoning goes.

- **`grounds` -- you fill these, from what this gate put on screen.** Do not ask
  the person which facts they looked at: what a person holds after deciding is
  the decision and the words for it, not a path and a content hash. The first
  screen already showed the scope premise, so "not modified" is a fact this run
  displayed; point at `distribution-scope.yaml` with its content hash and
  `location: usage.modified`, `role: requirement` (the same use as stage 10 verification
  pointing at `conclusion-result.json` -- what an upstream stage settled and this
  decision rests on).
- **`references` -- only what the person named.** An upstream report is outside
  the run; nothing in it can be derived from the run. If they name none, leave it
  empty. Filling it by guesswork is not a record.
- **`note` -- draft it; do not ask them to write it from nothing.** Take their words and compose the sentence: drafting the recorded text is the orchestrator's work, and the person only confirms or changes it. **Then put the draft in the file they edit** -- `.side/assessment-wording.yaml`, which `place_in_run.py` puts at `overrides/assessment-wording.yaml` once they confirm it -- and let `apply_wording.py` fill it in; do not type the sentence here, and do not settle for an "ok" in the conversation (`references/gates.md`, Recording what a person said).
- **Refuse the blame form.** If the reason offered is "it is upstream's problem",
  that sentence does not go in: it says who is at fault, which nothing in the run
  records, so it is a claim and not a fact. Say that, and ask for the upstream report
  instead -- an issue or discussion URL is a fact and goes in `references`.

**Do not build candidates out of earlier runs.** Do **not** build a candidate list out of what this organization
wrote in earlier runs: that is a record of how this organization has been
disposing of license problems, and shipping it would put this organization's
reading of licenses into a tool that ships none. A list grown
that way belongs in `local-policy`, where it stays with the organization that
grew it and starts empty for everyone else.

## How to read the output

A person is asked to confirm this output, so the orchestrator must be able to
hand over **how to read it** when asked. Offer the guide at the
gate and give it only on request; fill it with **this run's actual values**.

1. **What it is.** Per distribution unit, the obligations the concluded license
   raises for the declared usage, plus the license-compatibility verdict.
2. **Where the answer is.** `units[].obligations_resolved` (the obligations that
   fired) and `units[].actions` (what to do about them, e.g.
   `do-not-misrepresent-origin`). `units[].gate.status` is this stage's own
   check, not the final approval. An obligation's `attributes` are the conditions
   on carrying it out, and `status: choice-required` with
   `depends_on_choice` marks one that only applies if that `choices` entry is
   settled that way. `status: conditional` marks one under a condition this
   run could not judge from the declaration (the condition is in `condition`):
   it applies only if that condition holds, and nothing in the run says whether
   it does.
3. **What is easy to misread.**
   - **`compatibility.verdict: "YES"` can mean "nothing was compared".** When a
     unit carries a single license there is no pair to judge, so the OSADL
     matrix is never consulted: `compatibility.pairs` is empty and
     `compatibility_matrix.version` is `null`, with the reason written in its
     `note`. Read the verdict
     together with `pairs` -- an empty `pairs` means no pair arose, not that
     pairs were checked and cleared.
     **The block in step 3 already says which of the two it is** on the
     gate's screen. The trap is in the data itself, so anything else reading
     these fields -- a later stage, a report, an organisation's own tooling --
     meets it too.
   - **The obligation count is usage-dependent, not license-wide.** The single
     entry for `libz.so.1` is what fires for the declared `selection.use_cases`
     (`Binary delivery`) and the `from` values. Change the coupling, provide
     source, or expose it over a network and the set changes. Quote the
     `selection` block whenever you quote the count.
   - The obligations come from an external database (`obligation_db`: OSADL
     OSLOC at the version this run took when it opened). A different version can
     yield a different set, so name the version whenever the obligations
     themselves are questioned.
4. **How to re-check it.** Re-hash and compare against the manifest's index. For
   one obligation, follow `obligations_resolved[].obligation_ref` into the
   database under `obligation_db.path` and read the entry; the sentence of
   license text it came from is in the quoted copy kept alongside it
   (`licenses/<license>.txt`). The transform is
   deterministic: the same conclusion, pins, and usage reproduce the same bytes.
5. **What it came from, where it goes.** `based_on` names the conclusion it
   consumed. Stage 9 report turns `actions` into the deliverables handed over, and
   stage 10 verification checks that each one was actually carried out.

## Freshness key

`inputs_hash` folds the components below; the orchestrator computes it with
`combine_inputs_hash.py --stage assessment`. The **names are folded into the
hash**: pass each component under exactly its name here. The tool carries the
same rows and exits 2 on a name, a kind, or a missing required component that
disagrees with them.

| Component | Kind | Required | Value |
|---|---|---|---|
| `conclusion` | artifact | yes | the content hash of `conclusion-result.json` |
| `scope` | artifact | yes | the content hash of `distribution-scope.yaml` |
| `materials/upstream` | tree | yes | the partition's tree hash: the tree the File "NOTICE" condition is answered from |
| `osloc` | tool-version | yes | the obligation DB's version: the OSADL site timestamp the run is bound to (`toolchain.versions.osloc_timestamp`), as in `2026-07-27T15:06:00+0000` |
| `compatibility-matrix` | tool-version | no | the matrix's version (its own timestamp); folded only when a unit carries two or more licenses |
| `local-policy` | options | no | the organisation's policy input (`@path`), folded only in a run that has one |
| `skill` | tool-version | yes | computed by the combiner, never passed: the content hash of this skill's directory and of the orchestrator's shared scripts it reaches, so a fixed version of the tool re-runs this stage |

The obligation version is one value because the site's data is taken as
published — nothing in this tool converts it, so there is no converter or
preprocessing version to fold in as well. A newer obligation version re-assesses; the same inputs are not
re-assessed automatically.

Getting a name wrong costs more here than elsewhere. This stage ends in a
manual-approval gate, so a key that moves for no real reason does not just spend
compute time — it asks a person to approve the same thing twice.

---
Normally invoked by the orchestrator; invoke directly only to re-run this single
stage against an existing run directory.
