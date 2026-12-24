<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Words shown on screen (the canonical table)

Every word the obligation block contains of its own: the wording shown for each action, the headings that group them, and the labels and states around them. The orchestrator's `scripts/render_obligations.py` reads this table at run time.

**They are pulled, not written.** An LLM composing obligation sentences can deny one that fired, narrow its condition, or state a way of satisfying it that does not satisfy it. All three mislead the reader and none is caught by reading the sentence. So the gate pastes a block built from these, and writes its own explanation outside the block.

## Actions

| Key | Name on screen | Origin |
|---|---|---|
| `include-attribution` | Include the copyright notices and attribution in the deliverables | The action said as what has to be done |
| `provide-source` | Provide the source or a written offer | The action said as what has to be done |
| `provide-installation-information` | For a consumer product, provide the information users need to install and run a modified version (instructions and authorization keys) | The action said as what has to be done |
| `state-modifications` | Mark the changes in the files that were changed | The action said as what has to be done |
| `same-license` | Distribute under the same license | The action said as what has to be done |
| `disclose-on-network-use` | Disclose the source to users over a network | The action said as what has to be done |
| `keep-notices-and-rights` | Do not remove notices or statements of rights | The action said as what has to be done |
| `preserve-relink-and-debug` | Leave room for relinking and debugging | The action said as what has to be done |
| `do-not-misrepresent-origin` | Do not misrepresent the origin | The action said as what has to be done |
| `manual-review` | A person decides | The action said as what has to be done |

## Group headings (where it is met)

| Key | Name on screen | Origin |
|---|---|---|
| `report-notice` | Goes into the deliverables | Where the action is met, said as what happens to it |
| `source-or-offer` | Handed over as source or a written offer | Where the action is met, said as what happens to it |
| `constraint` | Constraints to keep (no deliverable is made) | Where the action is met, said as what happens to it |
| `manual` | For a person to decide | Where the action is met, said as what happens to it |

## Block labels and states

| Key | Name on screen | Origin |
|---|---|---|
| `title.obligations` | List built by a fixed procedure from the obligation data | A block title says where it came from and makes no claim |
| `label.concluded` | Concluded license | The expression stage 7 conclusion confirmed |
| `label.source-licenses` | Required by | Each item says which license requires it |
| `label.condition` | Condition | When an obligation arises is decided by USE CASE and IF |
| `label.condition-not-judged` | Condition this run could not judge | No declared value answers it, so the obligation applies only if it holds |
| `label.attribute` | How it is met | The field that decides how it is fulfilled |
| `label.grounds` | Grounds | Points to a place that can be opened in the obligation database |
| `label.source` | Built from | A block carries its source, not a claim |
| `heading.none` | None | Groups that did not arise are named too |
| `heading.unconditional` | Goes into the deliverables even where no obligation asks for it | What goes in even when no obligation arises: the authors' own notices, passed on as they put them, apart from the obligations and never against them |
| `unconditional.license-text` | Text of the concluded license as the package carries it (its full text, or the lines that declare the license) | The first thing that always goes in; a package with no full text gives the lines that declare the license (stage 9 report) |
| `unconditional.copyright` | Copyright notices of the source | The second thing that always goes in |
| `mark.prohibition` | prohibited by this license | A prohibition is written as a prohibition, on its own row |
| `state.no-condition` | the obligation data states no condition | An absence is said as a value, not left silent |
| `state.no-attribute` | the obligation data states no condition on how it is met | The same shape applied to how it is met |
| `label.assignment` | Assignment | For an obligation sent to a person, why it is before a person is said first |
| `state.assigned-by-table` | this obligation is set to be decided by a person | The table has a row and sends it to a person |
| `state.no-table-row` | no action is assigned to this obligation | There is no row, and it fell into the default bin |
| `label.attribute-no-row` | Conditions on how it is met with no action assigned | An attribute with no row changes nothing, so the obligation reads lighter than it is |
| `state.none` | none | An absence is said as a value, not left silent |
| `heading.not-fired` | Conditions the declaration did not meet | Conditions answered false are given as values too |
| `state.none-not-fired` | no condition was ruled out by the declaration | Having no false answer is a value too |
| `heading.not-distributed` | By your answers, no copies are distributed, so the obligations that come with distribution are not listed | The number after it is how many the declaration left out |
| `label.declared-from` | Declaration answered false | Points to the declaration that ruled it out |
| `label.actions-under-condition` | Actions under this condition | Names what did not arise |
| `label.obligations-if-true` | Obligations that arise if this condition is true | A count is given with what it counts |

**Conditions the declaration did not meet are shown too**. When the obligation data has a condition and the usage declaration answers it "no", no obligation under it arises. When it is true the condition's name is shown, and when it cannot be evaluated a notice is shown, but **only a "no" left nothing behind**. A reader looking at a screen with few obligations then cannot tell whether that is the nature of the license or the result of one declaration. Four things are shown: the condition's name, the licenses that have it, where the declaration that answered no is, and the actions and the number of obligations under it. When there are none, "no condition was ruled out by the declaration" is shown as a value. What is counted is the obligations that would arise if this condition alone were true, which is not the number that comes back when the declaration is flipped (nested conditions can read the same declaration). An action named under the condition may also arise from other obligations.

**A declaration that no copies are distributed is said first, with a number.** The use cases that come with distribution then do not fire, and the number is how many obligations would be listed under them if the declaration said copies are distributed, everything else as declared. It is printed even when it is 0. In such a run "no condition was ruled out by the declaration" is not printed.

**For an obligation sent to a person, why it is before a person is said first**. One the table sent to a person on purpose and one that came to a person only because the table has no row look the same on screen, as one line, but they are not the same situation. The second has no action assigned anywhere, so no one is looking at that obligation. **Conditions on how it is met with no action assigned are said the same way**: when there are none, "none" is shown as a value. An attribute with no row changes no action, so silence would make the obligation read lighter than it is.

**The two states are printed, not omitted**. Many licenses carry no condition at all, or no attribute -- MIT, BSD-3-Clause and ISC among them -- and a block that goes quiet there leaves the reader with nothing to hold a sentence against. "Unconditional" is never written: reading "then it always applies" out of an absence is a reading of the license, which the shipped tool does not do.

**The title says where the block came from, and claims nothing.** At the foot of the block are the path and content hash of the file it was built from.

**These are the only words of its own the block contains.** Everything else in it -- the licenses' use cases, conditions, attributes, and the `obligation_ref` grounds -- is printed verbatim from the obligation data, because rewording those would put a reading of the license into the shipped tool. Any explanation of them is written outside the block, by the orchestrator, where the reader can hold it against the original directly above.
