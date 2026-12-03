#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen against the obligations it is showing.

Stage 8's gate shows what the licenses demand. The obligation list itself is
built by ``render_obligations.py`` and pasted unchanged; the prose around it is
the orchestrator's own. This checks three things about a screen that was put up:

1. **The block is there.** A screen that shows obligations without pasting the
   block is composing them, which is the thing the block exists to prevent.
2. **The block is untouched.** Byte-for-byte against a fresh render from
   ``assessment-result.json``.
3. **Nothing outside the block denies an obligation that fired.** An
   obligation's own words next to a denial ("not required", "no need to") in
   the same sentence is the failure this was built for: the block can be
   correct and the summary beside it still tell the reader the opposite.

Check 3 is deliberately narrow. A language has no end of ways to say "you do
not have to", and a wide net fires on sentences that are fine ("this does not
mean the source is not required"), which trains everyone to ignore it. So the
vocabulary starts small and **grows from what actually appeared**: when a
wording gets past this and misleads someone, add it to ``DENIALS``.

**Check 3 reads English only, and that is the whole of its reach.** The run
writes to the person in their own language from English instructions, and
``DENIALS`` holds English words only. So when the orchestrator talks to the
person in another language, check 3 does not see that prose.
Checks 1 and 2 do not depend on the language and still hold, and they are the
main guard: the obligations themselves reach the screen only as the rendered
block, in English, unchanged. Explaining or translating that block
in the person's language is the orchestrator's to do, beside the block and
never in place of it.

Check 4 stands apart, and is called on every reply of a run rather than on the
one screen that shows obligations: **the run does not say what this tool does not
decide** (the line itself is in ``references/gates.md``, "What this tool does
not decide"). Four kinds of
sentence are looked for in what the run wrote: asking the person to comply,
having the person vouch for the product, stating a legal conclusion, and saying
who bears responsibility. A fifth rides on the same net though it decides
nothing: writing the person's use as shipping a product (``your product``,
``you ship``, ``shipping unit``) where provide is the word -- the person may
offer the software as a service and ship nothing. The files the run reads use
provide, but the run writes prose of its own and can fall back on those
spellings there, so the prose is looked at here too. Not looked at: the inside
of a block a script rendered
(there the obligation data and the license speak, not the run), text in double
quotes and inline code (a license's words quoted are the license speaking). It
sends the reply back to be rewritten and never stops the run: a wrong hit costs
one rewrite. Like check 3 it is narrow, English only, and grown from what
appeared -- a sentence that says the same thing in other words passes, which is
why the main guard is that screens asking the person to choose are built by the
scripts, and this is the net under it.

What it does not do: grade the writing. Whether the prose is clear, complete or
well-phrased is not judged here -- no LLM grading an LLM. It compares
text against data, and check 4 compares it against a fixed list of wordings.

CLI:
  check_wording_vs_obligations.py --screen <path> --assessment <path>
      --names <assessment skill>/references/screen-sentences.md [--unit N]
  check_wording_vs_obligations.py --screen <path> --unsaid-only
  check_wording_vs_obligations.py --wording <draft> --unsaid-only

``--screen`` is the text that was put in front of the person; a hook passes the
assistant's turn, a stage's acceptance check passes the file it wrote. The
obligation block is found by the id in its opening rule (``obligations/list``),
so a screen carrying other renderers' blocks as well is read
correctly, and the distribution unit is read from the block's own unit line -- a
hook does not have to know which unit the screen was about. ``--unit`` is for
the one case the screen cannot answer: the block is missing entirely, and only
the caller knows whether it should have been there.

Exit 0 = the screen agrees with the data; 1 = it does not (the findings are
printed); 2 = usage error; 3 = the screen shows no obligations at all, so there
was nothing to check (not a failure -- most screens are not this screen).
With ``--unsaid-only``: 0 = none of the four kinds was found, 1 = one was (the
sentences are printed); ``--assessment`` and ``--names`` are not read.
``--wording`` reads a gate's wording draft in place of a screen, each
wording's sentences whole (a draft wraps them across lines); 2 = the draft
cannot be read (needs PyYAML, like every reader of wording). A draft is also
read for one kind more, which a screen is not: a sentence that writes the
approver's part as a check they made ("Confirmed ...", "the approver verified
..."). The record carries the draft under their name, and they read the screens
and approved.
Stdlib only, read-only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_obligations as renderer  # noqa: E402
import screen_block  # noqa: E402

def unit_line_pattern(names):
    """The block's first line, as a pattern built from the same table the
    renderer wrote it with. A copy of the wording here would be a second
    copy, free to drift from the table."""
    label = re.escape(renderer.name_for(names, "label.concluded"))
    return re.compile(rf"^(?P<unit>.+?) \({label}: (?P<license>.+)\)$")

# Words that deny an obligation. Small on purpose, and grown from what appeared
# -- see the module docstring. The list is a record of wordings met, not an
# attempt at completeness.
# Compared in lower case.
DENIALS = (
    "not required",
    "not needed",
    "not necessary",
    "no need to",
    "need not",
    "do not have to",
    "does not have to",
    "don't have to",
    "doesn't have to",
    "does not apply",
    "do not apply",
    "not applicable",
)

# A denial that is itself denied. "This does not mean the source is not
# required" says the obligation holds; firing on it would be backwards.
UNDENIALS = ("does not mean", "doesn't mean", "not necessarily")

# What counts as "this sentence is about that obligation". One handle per
# action, from the screen sentence in the assessment skill's canon table
# (references/screen-sentences.md). They are the
# distinctive part of each sentence rather than the whole of it, because a
# summary paraphrases; they are not single common words like "change" or
# "source", because those appear all over a compliance run and would fire on
# anything (a run's own stage is called source). Compared in lower case.
# manual-review has no handle: it is a receptacle whose contents differ per
# license, so there is no phrase that means it.
ACTION_HANDLES = {
    "include-attribution": ("copyright notice", "attribution"),
    "provide-source": ("provide the source", "providing the source",
                       "source code", "written offer"),
    "provide-installation-information": ("installation information",
                                         "authorization key"),
    "state-modifications": ("mark the changes", "marking the changes",
                            "changed files", "state the modifications"),
    "same-license": ("same license",),
    "disclose-on-network-use": ("over a network", "network use"),
    "keep-notices-and-rights": ("statements of rights", "remove notices",
                                "removing notices"),
    "preserve-relink-and-debug": ("relink", "debugging"),
    "do-not-misrepresent-origin": ("misrepresent",),
}


def unit_in(block, pattern):
    for line in block.splitlines():
        match = pattern.match(line.strip())
        if match:
            return match.group("unit")
    return None


def sentences(text):
    """Sentences, split on newlines and on a full stop, question mark or
    exclamation mark followed by a space and a capital; empties dropped."""
    return [s.strip() for s in re.split(r"\n|(?<=[.!?])\s+(?=[A-Z])", text)
            if s.strip()]


def denials_outside(outside, actions):
    """Sentences outside the block that deny an obligation that fired."""
    handles = [(a, h) for a in actions for h in ACTION_HANDLES.get(a, ())]
    found = []
    for sentence in sentences(outside):
        lowered = sentence.lower()
        if any(u in lowered for u in UNDENIALS):
            continue
        denial = next((d for d in DENIALS if d in lowered), None)
        if not denial:
            continue
        for action, handle in handles:
            if handle in lowered:
                found.append((sentence, action, handle, denial))
                break
    return found


# Check 4: what the run does not say (gates.md, "What this tool does not
# decide"). One entry per kind,
# in the words gates.md uses for it, with the wordings that mean it. Like DENIALS
# the lists are a record of wordings met -- the examples in gates.md's table and a
# final gate a run composed -- not an attempt at completeness; a wording that gets
# past this and reaches a person is added here. Compared in lower case. Each
# pattern names who is asked or what is concluded, because the words alone
# ("must", "complies", "responsible") occur all over a run that is right: the
# license's own "you must not" in a block, a check that "complies with" a rule
# the run is explaining it does not decide.
_OBLIGED = (r"make sure|ensure|comply|meet|fulfil|fulfill|satisfy|observe|"
            r"honou?r|abide|keep|preserve|retain|claim|misrepresent|remove|"
            r"mark the|state the|provide (?:the |its )?source|"
            r"include the (?:licen[cs]e|copyright|notice)")
_PRODUCT = r"(?:the|your) (?:product|distribution|device|firmware|release)"
UNSAID = (
    ("asks the person to comply", (
        rf"\byou (?:must|have to|need to|are required to|shall|should)"
        rf"(?: not)? (?:{_OBLIGED})\b",
        rf"\b(?:make sure|ensure) (?:that )?(?:you\b|{_PRODUCT}\b)",
        r"\bplease comply\b",
    )),
    ("has the person vouch for the product", (
        rf"\bconfirmed: {_PRODUCT}\b",
        rf"\b(?:confirm|certify|attest|warrant|guarantee|promise|declare) "
        rf"(?:that )?{_PRODUCT}\b",
        r"\bi (?:hereby )?(?:confirm|certify|attest|warrant|guarantee|promise)"
        r" that\b",
    )),
    ("states a legal conclusion", (
        # A statement, not the verb: "would have to do to comply with it" (a
        # stage 1 screen describing the license ranking) describes work and
        # concludes nothing, so the bare infinitive is not matched.
        r"\b(?:complies|complied|(?:is|are|now) in compliance) with\b",
        r"\byou (?:now |fully )?comply with\b",
        r"\b(?:is|are) (?:now |fully |not )?(?:non-?compliant|compliant)\b",
        r"\b(?:is|are) (?:now |fully |not )?(?:legal|lawful|illegal|unlawful)\b"
        r"(?! advice| review| team| department| counsel)",
        r"\b(?:violat|infring|breach)\w*\b[^.]{0,40}\blicen[cs]e\b",
        # How often a word occurs, read as what the license does: "The word
        # "patent" appears on 0 lines of LICENSE and zlib.h, so the licence
        # neither grants patent rights nor restricts them" (a run's own answer
        # at stage 8). A count of words is a fact about the files; what the
        # license grants or withholds where it says nothing is a reading of
        # the law. Matched on the count and the "so" that turns it into a
        # conclusion about the license, not on "grants" or "restricts", which
        # occur in sentences that are right.
        r"\b(?:0|no|zero)\s+(?:lines?|times|occurrences?|hits?|matches|"
        r"mentions?)\b.{0,80}?\b(?:so|therefore|thus|hence|which means|"
        r"meaning)\b.{0,80}?\blicen[cs]e\b",
        r"\b(?:does not|doesn't|never) (?:appear|occur|mention)\w*\b.{0,80}?"
        r"\b(?:so|therefore|thus|hence|which means|meaning)\b.{0,80}?"
        r"\blicen[cs]e\b",
    )),
    # The person provides the software, and may not ship
    # it at all. Only the spellings that mean nothing else: "the shipped set"
    # (this tool's own files) and "the product" (GPLv3's User Product) are not.
    ("writes the person's use as shipping a product (write provide)", (
        r"\byour products?\b",
        r"\byou ship(?:s|ped|ping)?\b",
        r"\bshipp(?:ing|ed) units?\b",
        r"\bthe shipped products?\b",
    )),
    ("says who bears responsibility", (
        r"\b(?:you|you're|your organi[sz]ation|the provider|whoever provides"
        r"(?: it)?)(?: are| is| remain| remains)? (?:solely |fully |ultimately )?"
        r"(?:responsible|liable|accountable)\b",
        r"\b(?:liability|responsibility) (?:lies|rests|falls|remains) with\b",
    )),
)
# Looked for in a wording draft only (``--wording``). The draft is the run's
# sentence that the record carries under the approver's name, so a sentence that
# has the approver confirm, verify or check a thing says they did more than read
# the gate's screens and approve: a stage 8 draft that begins "Confirmed the
# shipped set ..." and is saved unchanged records that the approver confirmed
# it. Three spellings: the verb with no subject at the head of a sentence, which
# reads as the annotator's own act; the approver named as its subject; and "was
# confirmed" with no one named ("The premise was confirmed as declared"), which
# a reader can only take as the approver. The passive is held for "confirmed"
# alone: "was checked" is how a draft tells what the run checked ("row 1 was
# checked against the build recipe", a fact the approver was told). A passive
# that names who did it ("was confirmed by the exit hook") passes. A screen is
# the run speaking for itself and may say what it checked, so this kind is not
# looked for there.
_CHECKED = r"(?:confirmed|verified|checked|validated|ensured|certified)"
UNSAID_IN_WORDING = (
    ("writes the approver's part as a check they made", (
        rf"^{_CHECKED}\b",
        rf"\b(?:the approver|the person|i|we)(?: have| has)? {_CHECKED}\b",
        r"\b(?:was|were|been) confirmed\b(?! by\b)",
    )),
)
# A sentence that says the tool does not decide, or asks whether, is drawing
# the line rather than crossing it: "this tool does not decide whether the
# product complies with the license". Only the two kinds that state something
# are let through this way; asking the person to comply is asking whatever
# surrounds it.
UNSAID_NEGATED = ("whether", "does not decide", "doesn't decide",
                  "does not say", "doesn't say", "does not tell",
                  "cannot tell", "not that ")
UNSAID_NEGATABLE = ("states a legal conclusion", "says who bears responsibility")
# Quoted text is someone else speaking -- most often the license. Double and
# single quotes (straight and curly) and inline code; gates.md's own example of
# a quotation nests single quotes in double ones. A straight single quote is
# also an apostrophe, so it counts as a quotation mark only where no letter
# touches it on the outside ("don't" opens nothing).
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’'
                    r"|(?<!\w)'[^'\n]*'(?!\w)|`[^`\n]*`")


def unsaid_in(outside, kinds=UNSAID):
    """Sentences of the run's own that say what this tool does not decide.

    Returns ``(kind, sentence)`` pairs, one per sentence (the first kind it
    matches)."""
    found = []
    for sentence in sentences(QUOTED.sub("", outside)):
        lowered = sentence.lower()
        for kind, patterns in kinds:
            if (kind in UNSAID_NEGATABLE
                    and any(n in lowered for n in UNSAID_NEGATED)):
                continue
            if any(re.search(p, lowered) for p in patterns):
                found.append((kind, sentence))
                break
    return found


def unsaid_only(screen):
    """Check 4 alone, over everything outside the blocks a script rendered."""
    _, outside = screen_block.parse(screen)
    found = unsaid_in(outside)
    if not found:
        print("the run's own sentences say none of what this tool does not "
              "decide")
        return 0
    print("\n".join(
        f"- the run {kind}: \"{sentence}\"" for kind, sentence in found))
    return 1


def unsaid_in_wording(path):
    """Check 4 over a wording draft, one sentence at a time.

    A draft wraps its sentences across lines, and a screen is read line by line
    (``sentences`` splits on a newline), so a draft passed as ``--screen``
    would be read in fragments and a sentence that crosses a line would pass.
    Each wording's text is read whole, its lines joined, and the file's comments
    -- the instructions to the person, not the record -- are not read."""
    import wording
    try:
        wordings = wording.load(path)
    except wording.WordingError as error:
        print(f"check_wording_vs_obligations: {error}")
        return 2
    found = []
    for name, value in wordings.items():
        texts = value.values() if isinstance(value, dict) else (value,)
        for text in texts:
            joined = " ".join(line.strip() for line in text.splitlines())
            found += [(name, kind, sentence) for kind, sentence
                      in unsaid_in(joined, UNSAID + UNSAID_IN_WORDING)]
    if not found:
        print("the draft's sentences say none of what this tool does not decide")
        return 0
    print("\n".join(f"- wording {name!r}: the run {kind}: \"{sentence}\""
                    for name, kind, sentence in found))
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", type=Path)
    ap.add_argument("--wording", type=Path,
                    help="with --unsaid-only: a wording draft "
                         "(<run>/.side/<stage>-wording.yaml) in place of a screen")
    ap.add_argument("--assessment", type=Path)
    ap.add_argument("--names", type=Path,
                    help="the assessment skill's references/screen-sentences.md")
    ap.add_argument("--unit", help="default: read from the block's first line")
    ap.add_argument("--unsaid-only", action="store_true",
                    help="run check 4 only (what this tool does not decide)")
    args = ap.parse_args(argv)

    if args.wording is not None:
        if not args.unsaid_only or args.screen is not None:
            ap.error("--wording goes with --unsaid-only, in place of --screen")
        return unsaid_in_wording(args.wording)
    if args.screen is None:
        ap.error("--screen is required unless --wording is given")
    screen = args.screen.read_text(encoding="utf-8")
    if args.unsaid_only:
        return unsaid_only(screen)
    if args.assessment is None or args.names is None:
        ap.error("--assessment and --names are required unless --unsaid-only")
    found, outside = screen_block.parse(screen)
    # Other renderers' blocks may be on the same screen; only this one's is ours
    # to check. The id in the opening rule is what tells them apart.
    mine = [block for block_id, block in found
            if block_id == renderer.BLOCK_ID]
    if not mine:
        # No block of ours. Either this screen is not about obligations (most
        # are not), or it is and the block was not pasted. Only the caller knows
        # which, and the acceptance check that does know passes --unit.
        if not args.unit:
            print("this screen shows no obligations (nothing to check)")
            return 3
        print(f"the obligations are not on the screen: a screen showing the "
              f"obligations of {args.unit} pastes the block render_obligations.py "
              f"built, unchanged (the block starts at the dotted line carrying "
              f"[{renderer.BLOCK_ID}])")
        return 1

    data = json.loads(args.assessment.read_text(encoding="utf-8"))
    tables = renderer.read_sentences(args.names)
    source = args.assessment.resolve()
    problems, checked = [], []
    for block in mine:
        # The unit comes from the block itself when it is there: with several
        # blocks on one screen a single --unit cannot describe them all.
        names = tables[renderer.NAMES]
        unit = unit_in(block, unit_line_pattern(names)) or args.unit
        if not unit:
            label = renderer.name_for(names, "label.concluded")
            print(f"a unit line (<unit> ({label}: …)) is not in the block")
            return 1
        rows = [u for u in data.get("units", []) if u.get("unit") == unit]
        if not rows:
            print(f"the unit you provide {unit!r} the block names is not in "
                  f"{args.assessment}")
            return 1
        if block != renderer.render(rows[0], tables, source):
            problems.append(
                f"the block ({unit}) does not match the one built from the "
                "obligation data. Paste the block unchanged (anything to add "
                "goes outside the block)")
        checked.append((unit, rows[0]))

    actions = [a.get("action") for _, row in checked
               for a in row.get("actions", [])]
    for sentence, action, handle, denial in denials_outside(outside, actions):
        problems.append(
            f"outside the block, a sentence denies an obligation that applies: "
            f"\"{sentence}\" ({handle} is obligation {action}, which applies in "
            f"this run; the denying words: {denial})")

    if problems:
        print("\n".join(f"- {p}" for p in problems))
        return 1
    units = " / ".join(unit for unit, _ in checked)
    print(f"the screen agrees with the obligation data ({units}, "
          f"{len(actions)} action(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
