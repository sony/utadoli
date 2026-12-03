<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# attribute to action rows (the canonical table)

An obligation atom of the OSADL Open Source License Obligations Checklists (OSLOC) may carry
an `ATTRIBUTE` subtree. This table says, for each
attribute term, whether it names an act of its own -- and therefore carries an action -- or
describes the manner in which the atom's act must be performed (`manner`). The assessment
skill's `scripts/transform_assessment.py` reads it when it starts, through
`scripts/obligation_rules.py`, and the orchestrator's
`scripts/check_attribute_actions.py` reads it through the same module to hold it against the
obligation database a run fetched. Its companion for the atoms themselves is
`atom-actions.md`.

A row holding a double quotation mark is refused.

**Terms are matched exactly, never by a pattern.** On the atom side an unknown atom falls to
`manual-review` and reaches a person, so a rule may safely cover atoms nobody has looked at.
Here the direction is the opposite: an attribute with no row changes no action, so the
obligation carrying it reads lighter than it is and nobody is asked. That is why every
attribute is listed by its exact term, and why the run records, per obligation, the
attribute segments no row lists (`attributes_no_row`): an attribute nobody reviewed stays
visible as one.

The rows were drawn against the obligation DB taken from the OSADL site at
`2026-07-27T15:06:00+0000` and covered every attribute term it held; most describe a
manner, and a few name an act. The run-up's `check_attribute_actions.py` reports
every attribute of a newly fetched DB that has no row here, and writes a readable table of
the fetched attributes and their rows into the run's work area.

An attribute naming an act raises an obligation of its own with that action. The case that
makes this matter: in the pinned data, MPL-2.0's only source-provision duty for a binary
delivery is an attribute of an atom the atom rules send to a person, so reading the atoms
alone would let the unit pass the gate with no `provide-source` action at all. When the atom
already carries the same action, no second obligation is raised.

## Attributes that name an act

| attribute | action |
|---|---|
| Delayed delivery Of Linkable work | provide-source |
| Delayed source code delivery | provide-source |
| Delayed source code delivery Of the Library | provide-source |
| Source code delivery Via Internet | provide-source |
| Compatible license | same-license |
| Original license | same-license |
| Original license LGPL-3.0-only | same-license |

## Attributes that describe the manner of performance

| attribute | action |
|---|---|
| Appropriately | manner |
| As Highlighted As Attribution notice For Authorship Of Modification | manner |
| As far as Feasible | manner |
| Below Copyright notices | manner |
| Crediting Initial developer | manner |
| Crediting Patent holder AND Trademark holder AND Third-party patents AND Third-party trademarks | manner |
| Customary medium | manner |
| Customary method | manner |
| Documentation of Software modifications | manner |
| Documented format | manner |
| Duration 12 months | manner |
| Duration 3 years | manner |
| Duration 6 months | manner |
| Duration As long as Binary delivery | manner |
| Duration As long as distributed | manner |
| Duration As long as needed | manner |
| Duration As long as product is supported | manner |
| Duration At least 12 months | manner |
| Duration At least 3 years | manner |
| Easily Viewable | manner |
| Effective | manner |
| Equivalent | manner |
| For Debugging Of Modification | manner |
| For own use | manner |
| Highlighted | manner |
| Human-readable Headers | manner |
| In Font File | manner |
| Included In Binary delivery AND Documentation | manner |
| Included In Binary delivery OR Documentation | manner |
| Included In Source code | manner |
| Included in Source code delivery Of the Library | manner |
| Including Copyright notices | manner |
| Including Installation scripts | manner |
| Including Tool chain information | manner |
| Including Warranty disclaimer | manner |
| Inform Recipient | manner |
| Interoperability With Modified library | manner |
| Interoperable With Modified library | manner |
| Machine-readable | manner |
| Machine-readable Metadata fields | manner |
| Modification date | manner |
| No charge | manner |
| No charges | manner |
| No profit | manner |
| Notice Following Copyright notices | manner |
| On Top Of Source code file | manner |
| On same server | manner |
| Prejudicial To Original Author's honor and reputation | manner |
| Public domain | manner |
| Reasonable | manner |
| Same medium | manner |
| Separate Text file | manner |
| Stand-alone | manner |
| Timely | manner |
| To Any third party | manner |
| To Copyright holder Of Original work | manner |
| To Restrict Exercise Of Granted rights | manner |
| Uncombined | manner |
| Verbatim | manner |
| Via Internet | manner |
| Viewable | manner |
| With Source code delivery | manner |
| Within 30 days | manner |
| http://www.qhull.org | manner |
| https://blueoakcouncil.org/license/1.0.0 | manner |
