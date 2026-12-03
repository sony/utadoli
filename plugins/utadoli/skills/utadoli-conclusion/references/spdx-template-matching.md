<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Matching a LicenseRef against the SPDX License List templates

How to build the grounds when a human is about to conclude a `LicenseRef-*`
(a scanner-namespace `LicenseRef-scancode-*` or a custom `LicenseRef-`) as a
standard SPDX id at the conclusion gate.
Worked through on the zlib case: `contrib/iostream2/zstream.h`,
detected as `LicenseRef-scancode-mit-old-style`, concluded as
`HPND-sell-variant`. The detection is never rewritten -- the match result is
gate material for the human decision (an `override` with `machine_value`
recorded), nothing else.

## The canonical comparison target is standardLicenseTemplate, not licenseText

`licenseText` in the SPDX list is only one example rendering of the license.
Real files differ in the varying parts (holder names, subjects, optional
paragraphs), so matching against `licenseText` under-matches. The canonical
object is `standardLicenseTemplate` in the per-license details JSON of the
pinned license-list-data (same pin as the id registry, `references/reference-data-pin.txt` of the utadoli skill):

    .work/license-ids/spdx/<tag>/details/<id>.json  ->  "standardLicenseTemplate"

The details corpus is pinned and fetched by `fetch_spdx_license_templates.py`
(the tarball of the id registry's commit, its `json/details/*.json` extracted
into a `details/` subdirectory of the id registry's pin dir; write-once;
`templates-meta.json` records tag / commit / per-file hashes). The tag is the id
registry's tag, so the id check and the template match share one pin.

## Template semantics

- `<<var;name=...;original=...;match=REGEX>>` -- a varying part; `match` is the
  authoritative regex (e.g. the disclaimer subject: the copyright holder, or the
  few spellings of the no-representations sentence the template allows).
- `<<beginOptional>> ... <<endOptional>>` -- a part that may be absent from a
  conforming text (e.g. HPND-sell-variant's advertising clause and the all-caps
  warranty paragraph). A file lacking an optional part still matches.
- Everything else is mandatory fixed text; whitespace between tokens is
  normalized -- runs of whitespace are equivalent, and a template may omit it
  around optional blocks (so dropping the block leaves no double space).

## Exceptions are matched the same way, against their own corpus

The right side of a `WITH` gets the same treatment: `--details <pin>/exceptions
--corpus exception`. The entries there name themselves `licenseExceptionId` and
carry `licenseExceptionTemplate` instead of `licenseId` and
`standardLicenseTemplate`, and that is the whole difference — same template
syntax, same sweep, same vacuous-match guard.

It matters because an exception is not a footnote on the license. Its own text
can change what the license's terms reach: GNAT-exception keeps a program that only links the
unit from coming under the GPL for that reason alone (read the exception text
in the fetched corpus for its exact terms). Concluding
`GPL-2.0-or-later WITH GNAT-exception` with grounds for the left side and only
"the id exists and is not deprecated" for the right leaves the exception half
unevidenced. The exceptions are pinned alongside the details for that
reason — the id index carries exception ids but no texts, so without the pinned
exceptions a run has to reach out to spdx.org mid-run to answer the question at
all.

Both corpora come from one tarball in one fetch, so the two halves of an
expression can never be evidenced against different versions of the list.

## The mechanical check

This is what `match_spdx_templates.py` does (stdlib only; the orchestrator runs
it at the gate for any `LicenseRef-*`: input = the notice text, `--details` =
the pinned dir).

1. Compile the template to a regex: fixed text escaped, `var` parts replaced by
   their `match` regex, optional blocks wrapped as `(?:...)?`, whitespace between
   tokens as a possessive `\s*+` (flexible, including none -- templates omit
   whitespace around optional blocks so dropping the block leaves no double
   space -- and possessive so whitespace never backtracks).
2. Run the compiled regex over the candidate file's notice text -- and over the
   scanner's own sample text for the LicenseRef, as a cross-check
   (`--scancode-key <key>`, run in the container; see the second route below).
3. Sweep all license templates of the pinned corpus, not just
   the suspected one: the conclusion "uniquely matches X" needs the negative side.
4. Reject vacuous matches: a template whose mandatory fixed text is tiny
   (< 10 mandatory words, `--floor`) can "match" anything because its var parts
   swallow the whole text -- it is skipped without running, and a real match's
   mandatory-word count is reported so its strength is visible.
5. Run a template's regex only when its mandatory words are an ordered
   subsequence of the input words -- a linear necessary condition for a match.
   This filters non-candidates and bounds cost: pathological var-heavy templates
   never run their regex against text they cannot match.

**Input preprocessing (comment markers).** The matcher strips line-comment
markers from the notice text before matching. A C/C++ header carries its license
as `* ...` lines and ScanCode's `matched_text` keeps the leading `*`; the matcher
normalizes whitespace but not comment glyphs, so an un-stripped `*`-prefixed body
would match nothing. Per line, it drops one leading comment marker
(`/*`, `*/`, `//`, `--`, `*`, `#`, `;`) and a trailing block-comment close (`*/`),
then trims. A notice with no comment glyphs (a standalone LICENSE file) is
unchanged -- nothing starts with a marker. zstream.h matches HPND-sell-variant
(42 mandatory words) uniquely only with the strip; the un-stripped body scores 0.
`match_spdx_templates.py` does this by default (`--no-strip-comments` turns it
off), so the orchestrator does not strip first; the report records
`input.comment_markers_stripped`.

**Input preprocessing (a word split at a hyphen across a line break).** Text
re-wrapped to a fixed width breaks after the hyphen of a compound word
(`Jean-` at the end of one line, `loup` at the start of the next). Whitespace
normalization alone turns that into `Jean- loup`, which the template's fixed
`Jean-loup` cannot match, and one such word fails the whole template. The
matcher joins a hyphen that ends a line between two word characters before it
normalizes, and reports how many it joined (`counts.line_break_hyphens_joined`).
Joining never costs a match the unjoined text had, because the compiled template
accepts no whitespace between its tokens too. ScanCode's own sample texts are
wrapped this way, so the second route below depends on it: the
`info-zip-2009-01` text matches SPDX's `Info-ZIP` only with the join.

## Worked example (zlib zstream.h -> HPND-sell-variant)

- Mandatory core matched in full (42 mandatory words by the matcher's count),
  including the distinguishing "and sell" wording; the short as-is disclaimer is present.
- The advertising clause and the all-caps warranty paragraph are optional
  template parts -- absent from zstream.h, still a match.
- The disclaimer subject is a var -- the right holder named in zstream.h matches it.
- Unique among all the license templates of the pinned corpus (others fail the subsequence filter or
  the mandatory-word floor). `mit-old-style`'s own sample notice matches the
  same, and only, template -- the cross-check.
- ScanCode 32.5.0, the version this example was measured with, has no SPDX
  mapping for `mit-old-style`.

## Second route: a file that carries only a notice

A file carrying only a notice -- `contrib/minizip/unzip.c` says the Info-ZIP
license applies and where to find it, and holds no license body -- has no text
of its own to match against a template. The grounds for mapping its
`LicenseRef-*` onto a standard id are built from the license texts its key
points at, as follows.

**Compare the definitions the key points at, not the file.**

1. Establish that the file holds a notice only -- `match_type` of
   `license-reference` / `license-intro`, or a body of one or two lines.
2. Take the sample texts the scanner keeps for the key it assigned *and for the
   other versions of the same license*. `info-zip` and `info-zip-2009-01` are
   two versions of one license, not two licenses, and which one is in play is
   the whole question. The texts are inside the pinned container, where a run
   cannot list or copy files, so let the matcher read them by key: pass the
   key's stem -- the key without its trailing version -- as
   `--scancode-family`, in the container (the matcher finds the scanner's data
   itself and drops each file's YAML front matter):

       containers/run.sh -- python3 <set>/skills/utadoli/scripts/match_spdx_templates.py \
         --details .work/license-ids/spdx/<tag>/details --scancode-family info-zip \
         --out <run>/.side/stage-meta/template-match-<stem>.json

   `--scancode-key <key>` names one key exactly and can be repeated. A key or
   stem the scanner does not know stops the call (exit 2) rather than returning
   an empty comparison, and a stem that selects more than 40 keys is refused as
   too short.
3. The report holds one result per key under `samples` -- the key, its
   `spdx_license_key` field, the hash of the text compared, and the templates it
   matched. The version whose text matches the standard id's template is the
   version that id names.
4. **Compare the texts; do not stop at the scanner's `spdx_license_key`.** In
   ScanCode 32.5.0, the version this was measured with, the field and the texts
   point different ways for this license, and the field is the one that leaves out the standard id:
   `info-zip` (the 1999 text) carries `spdx_license_key: Info-ZIP`, while
   `info-zip-2009-01` (the 2009 text, which is what SPDX's `Info-ZIP` actually
   contains) carries `LicenseRef-scancode-info-zip-2009-01`. Taking the field
   alone leaves the file at a `LicenseRef-*` when a standard id fits exactly.
   Measured with the matcher against the v3.29.0 templates, of the nine versions
   ScanCode 32.5.0 knows (`info-zip` and `info-zip-1997-10` through
   `info-zip-2009-01`), only `info-zip-2009-01` matches, and it matches
   `Info-ZIP` alone.
5. When the notice states a version condition, check the matched version against
   it. `unzip.c` line 23 allows the Info-ZIP version of 2000-04-09 or any later
   one, and 2009-01-02 is inside that.

**What this route rests on.** The scanner's licence collection comes with the
scanner, whose version the image records and the manifest keeps (`scancode` in
`toolchain.versions`), so the comparison reproduces. It is **not** one of the
pinned reference data sets, though: it arrives with the tool rather than being
fetched and pinned in its own right. So keep the report, which records which
texts were compared (each key and the hash of its text), and put both the
matching and the non-matching versions in front of the person at the gate --
the non-match is what shows that the version question was settled rather than
assumed.

## What the result is allowed to do

Present the matcher's report at the manual-approval gate as grounds (the candidate
template ids, the pinned tag + commit, and each match's mandatory-word count).
The person decides; the cell records `human_decision` (`override`,
`machine_value` = the scanner id). Do not rewrite scan/interpretation outputs,
and do not map ids in bulk -- one file, one decision, one record.
