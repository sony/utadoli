<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# atom to action rules (the canonical table)

These rules map the obligation atoms of the OSADL
Open Source License Obligations Checklists (OSLOC) onto the
standard actions of the assessment stage. The assessment
skill's `scripts/transform_assessment.py` reads the rules from here when it starts, through
`scripts/obligation_rules.py`, and the orchestrator's `scripts/check_atom_actions.py` reads
them through the same module to hold them against the obligation database a run fetched.

**A rule names a verb, an object and, when it needs one, a qualifier word, in OSLOC's
vocabulary.** An atom can carry a quoted sentence -- a credit line, someone else's copyright
notice, a reserved name -- and the atom is reduced to its words, without those sentences,
before any rule is tried. A rule that holds a double quotation mark is refused, by the
transform and by the check alike.

The rules were drawn against the obligation DB taken from the OSADL site at
`2026-07-27T15:06:00+0000`, and they covered every atom it held. **An atom no rule covers (one a future
OSLOC update brings) falls to `manual-review`** -- obligations are never invented; they go
to a person, and the run records that no rule assigned anything.

## How an atom is read

Before the rules are tried, the atom is reduced to OSLOC's words, in this order:

1. Every run of quoted strings is dropped, together with the commas and the connectors
   (`OR`, `AND`, `or`, `and`) between the strings and one connector directly after the run.
   A quotation mark left unpaired drops everything from it to the end.
2. Every bracketed aside is dropped; an unclosed bracket drops everything from it to the end.
3. The word `Verbatim` is dropped -- it says how quoted text is to be reproduced, and the
   quoted text is gone.
4. A comma or a connector left at the end, and a comma left right after the verb, is
   dropped; whitespace is collapsed.

The first word of what remains is the **verb**; the rest is what the rules call the
**object part**. A credit line with its quoted sentence removed reads as `Credit`, or
`Credit In Documentation`; a promise not to use quoted names in a product name reads as
`Use In Product name`.

## How a rule matches

A rule is one row: verb, object, qualifier, action.

- **verb** -- equal to the atom's verb.
- **object** -- the atom's object part starts with these words. Words compare without
  regard to case, and the last word may differ by a plural `s` (`Copyright notice` matches
  `Copyright notices In Documentation`). `*` matches any object part, including none. An
  empty object matches only an atom whose object part is empty.
- **qualifier** -- when given, these words appear somewhere in the reduced atom
  (`Advertisement`).

**The rules are tried top to bottom and the first match wins.** The rules that send an atom
to a person come first, so that when a person-rule and an action-rule would both match, the
person wins.

## What the run records for a rule to a person

**An explicit rule to `manual-review` is not the same as no rule.** Both reach a person,
but the run records `mapped` for the first and `no-row` for the second, and the obligation
block says which: one was reviewed and deliberately left to a person, the other was
assigned nothing by anyone.

## The criteria behind the rules

**An obligation that no script can check on the deliverables and the build goes to
`manual-review`**, with one exception: a well-known obligation that deserves a mechanical
warning has an action of its own (`provide-installation-information`, for example), so
that it is not buried under a general one such as `provide-source` or `manual-review`.

**Obligations about the work's name split two ways.** A positive obligation to name the work
in a particular way -- rename the modified version, append your name to the original name,
pass the original name on -- states the origin truthfully, so it goes to
`do-not-misrepresent-origin`. A prohibition on using a specific reserved name or trademark
needs the name and a legal judgment, so it goes to `manual-review` with the restrictions on
names and promotion below.

**A credit that has to appear in advertising goes to a person.** This tool does not count an
attribution file as meeting an advertising clause -- its own mapping, not a reading of any
license -- so a `Credit` atom whose reduced words include `Advertisement` is sent to a
person, and every other `Credit` atom is `include-attribution`.

## What the run-up checks against the fetched DB

The obligation DB is fetched fresh on every run, so the rules can fall behind the DB: a new pin can bring an atom no rule covers, and OSADL also revises atoms it
already had -- a credit line can move into advertising, which changes its action. The
run-up runs `check_atom_actions.py` immediately after fetching the DB (orchestrator SKILL.md
section 1b), and it does three things:

- **It refuses a malformed rule table**: a row with a quotation mark, an unknown action, a
  verb that is not one word, a rule an earlier one always takes first (such a rule is a
  mistake rather than a choice).
- **It reports every DB atom no rule covers.** That fails the check, but the run does not
  stop: an uncovered atom falls to `manual-review`, so its obligation is assigned by hand,
  and the run names the atoms on a [For information] screen (orchestrator SKILL.md
  section 1b).
- **It writes a readable table into the run's work area**: every atom the DB holds, as
  fetched, with its kind, the rule that matched and the action. The table lives only in the
  work area -- it holds OSLOC's text, which this file does not -- and it is how a person
  sees a revised atom and what the rules now do with it. A rule that matched nothing in the
  DB is printed as a note: its atom may have been revised, or this DB may not hold it.

## The rules

### manual-review: display in advertising media (an attribution file cannot satisfy it)

| verb | object | qualifier | action |
|---|---|---|---|
| Credit | * | Advertisement | manual-review |

### manual-review: duty to remove notices that no longer apply (what may be removed needs the original text)

| verb | object | qualifier | action |
|---|---|---|---|
| Delete | * | | manual-review |

### manual-review: display at run time (the interactive-program notice; a deliverable file cannot satisfy it)

| verb | object | qualifier | action |
|---|---|---|---|
| Display | * | | manual-review |

### manual-review: individual obligations whose target needs the original text

An empty object here is a `Use` whose object was nothing but quoted names, or nothing at
all.

| verb | object | qualifier | action |
|---|---|---|---|
| End | Binary delivery | | manual-review |
| Inform | Recipients | | manual-review |
| Notify | License | | manual-review |
| Provide | Interface | | manual-review |
| Sell | Font | | manual-review |
| Use | | | manual-review |

### manual-review: the structure of the grant (granting, restricting, and accepting rights; unlike preserving notices, not confirmable by deterministic comparison)

| verb | object | qualifier | action |
|---|---|---|---|
| Grant | * | | manual-review |
| Require | * | | manual-review |
| Restrict | * | | manual-review |
| Search | * | | manual-review |
| Sublicense | * | | manual-review |

### manual-review: Artistic-2.0 section 4(b) (whoever gets the changed package must still be able to use the unchanged one beside it; inside an elective branch)

| verb | object | qualifier | action |
|---|---|---|---|
| Impede | Installation | | manual-review |
| Impede | Running | | manual-review |

### manual-review: indemnity and disclaimer of agency (a legal undertaking)

| verb | object | qualifier | action |
|---|---|---|---|
| Indemnify | * | | manual-review |
| Provide | Service offerings | | manual-review |
| Use | Liability disclaimer On behalf of | | manual-review |
| Use | Warranty disclaimer On behalf of | | manual-review |

### manual-review: technical protection measures and litigation (constraints on conduct)

| verb | object | qualifier | action |
|---|---|---|---|
| Litigate | * | | manual-review |
| Use | Technological measures | | manual-review |

### manual-review: restrictions on names and promotion (conduct constraints the deliverable and build checks cannot catch)

`Use In` is a promise not to use a quoted name in a product name, a font name or a name.

| verb | object | qualifier | action |
|---|---|---|---|
| Prepend | * | | manual-review |
| Promote | * | | manual-review |
| Use | In | | manual-review |
| Use | Original name | | manual-review |
| Use | Primary reserved font name | | manual-review |

### include-attribution

| verb | object | qualifier | action |
|---|---|---|---|
| Credit | * | | include-attribution |
| Disseminate | Patent notice | | include-attribution |
| Forward | Attribution notice | | include-attribution |
| Forward | Copyright notice | | include-attribution |
| Forward | Legal notice | | include-attribution |
| Forward | License notice | | include-attribution |
| Forward | License text | | include-attribution |
| Forward | Patent notice | | include-attribution |
| Forward | Pointer To Warranty disclaimer | | include-attribution |
| Forward | Reference To Warranty disclaimer | | include-attribution |
| Forward | Trademark notice | | include-attribution |
| Forward | Warranty disclaimer | | include-attribution |
| Include | License notice | | include-attribution |
| Include | Non-permissive additional terms | | include-attribution |
| Include | Notice | | include-attribution |
| Notify | Library | | include-attribution |
| Provide | Attribution notice | | include-attribution |
| Provide | Copyright notice | | include-attribution |
| Provide | File | | include-attribution |
| Provide | Legal notice | | include-attribution |
| Provide | License announcement | | include-attribution |
| Provide | License notice | | include-attribution |
| Provide | License text | | include-attribution |
| Provide | License With Notice Of License change | | include-attribution |
| Provide | OR Reference License text | | include-attribution |
| Provide | Pointer | | include-attribution |
| Provide | Standard license notice | | include-attribution |
| Provide | Third-party attribution notice | | include-attribution |
| Provide | Title Of Work | | include-attribution |
| Provide | Trademark notice | | include-attribution |
| Provide | Warranty disclaimer | | include-attribution |
| Reference | License text | | include-attribution |
| Reference | Non-permissive additional terms | | include-attribution |
| Reference | Original work In Distribution material | | include-attribution |
| Reference | http://oss.sgi.com/projects/FreeB/ | | include-attribution |
| Update | File | | include-attribution |

### provide-source

| verb | object | qualifier | action |
|---|---|---|---|
| Ensure | Delivery Of Linkable work | | provide-source |
| Ensure | Source code delivery | | provide-source |
| Include | Retrieval information | | provide-source |
| Include | Source code | | provide-source |
| Provide | Delayed source code delivery | | provide-source |
| Provide | Library | | provide-source |
| Provide | Linkable work | | provide-source |
| Provide | Original work | | provide-source |
| Provide | Retrieval information | | provide-source |
| Provide | Source code | | provide-source |
| Provide | Written offer | | provide-source |
| Publish | Source code | | provide-source |
| Reference | Library | | provide-source |
| Reference | Original source code | | provide-source |
| Reference | Source code | | provide-source |

### provide-installation-information

| verb | object | qualifier | action |
|---|---|---|---|
| Provide | Installation information | | provide-installation-information |

### state-modifications

| verb | object | qualifier | action |
|---|---|---|---|
| Mark | Modification | | state-modifications |
| Mark | Modified work | | state-modifications |
| Provide | Modification author | | state-modifications |
| Provide | Modification date | | state-modifications |
| Provide | Modification notice | | state-modifications |
| Provide | Modification reason | | state-modifications |
| Provide | Modification report | | state-modifications |
| Publish | Modification | | state-modifications |

### same-license

| verb | object | qualifier | action |
|---|---|---|---|
| Fulfill | License obligations | | same-license |
| Use | Compatible license | | same-license |
| Use | Equivalent License obligations | | same-license |
| Use | GPL-2.0-or-later | | same-license |
| Use | GPL-3.0-only | | same-license |
| Use | Identical License obligations | | same-license |
| Use | License | | same-license |
| Use | Original license | | same-license |
| Use | Strong copyleft license | | same-license |

### keep-notices-and-rights

| verb | object | qualifier | action |
|---|---|---|---|
| Modify | Attribution notice | | keep-notices-and-rights |
| Modify | Copyright notice | | keep-notices-and-rights |
| Modify | Legal notice | | keep-notices-and-rights |
| Modify | Liability disclaimer | | keep-notices-and-rights |
| Modify | License | | keep-notices-and-rights |
| Modify | Patent notice | | keep-notices-and-rights |
| Modify | Trademark notice | | keep-notices-and-rights |
| Modify | Warranty disclaimer | | keep-notices-and-rights |

### preserve-relink-and-debug

| verb | object | qualifier | action |
|---|---|---|---|
| Enable | Relinking | | preserve-relink-and-debug |
| Ensure | Functionality Without Linked work | | preserve-relink-and-debug |
| Ensure | Modified work Is Library | | preserve-relink-and-debug |
| Impede | Modification Of the Library | | preserve-relink-and-debug |
| Impede | Reverse engineering | | preserve-relink-and-debug |
| Permit | Binary delivery | | preserve-relink-and-debug |
| Permit | Modification | | preserve-relink-and-debug |
| Permit | Relinking | | preserve-relink-and-debug |
| Permit | Reverse engineering | | preserve-relink-and-debug |
| Use | Shared library | | preserve-relink-and-debug |

### do-not-misrepresent-origin

| verb | object | qualifier | action |
|---|---|---|---|
| Append | Name To Original name | | do-not-misrepresent-origin |
| Forward | Original name | | do-not-misrepresent-origin |
| Misrepresent | Authorship | | do-not-misrepresent-origin |
| Misrepresent | Modified work | | do-not-misrepresent-origin |
| Rename | Modified work | | do-not-misrepresent-origin |
| Rename | Source code | | do-not-misrepresent-origin |
| Rename | Target binary | | do-not-misrepresent-origin |
