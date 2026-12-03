#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Screen check: does a screen the run put up hold up against the run itself?

Every screen the run puts up is written to ``<run>/screens/`` by the exit hook,
one file per turn, copied from what the harness handed it. This is
the check over those files. It reads one screen at a time, and over a directory
it adds the checks that only the whole set can answer.

Why it reads screens and not a log. Checking an explanation log written beside
the run would not be evidence of anything: *the same narrator writes both*, so
a faithful log with an unframed screen is still possible, and the direct
measurement -- counting the framing characters in the session's own turns --
lies outside the script. That outside is the hook. With the hook writing what
was displayed, **the same three passes are checks on what actually reached the
person**, which is what makes the display layers checkable at all.

  form-check       the screen's shape, against the display convention
  reference-check  what the screen pointed at, against the real files
  run-check        what the screen claimed, against the run's own artifacts

The fourth layer -- whether the telling is any good -- stays with a person
(no LLM grading an LLM).

What a screen record looks like. The hook writes a short header of its own and
then the turn, unchanged:

    # Screen record

    - Coordinate: zlib.net/zlib/1.3/default
    - Run: 20260815-091200
    - Recorded at: 2026-08-15T09:12:33+00:00
    - Ledger reached: seq11
    - Stage: conclusion
    - Frames: screen 2, narration 1
    - Reply content hash: sha256:9f86d081…
    - Reply bytes: 4213

    ## Screen (copied by the hook, verbatim below)

    ...the turn, byte for byte...

Checks:
  S1  the body still hashes as the header recorded              (error)
  S2  every narration frame closes, and opens with a [Explanation] label (error)
  S3  every presentation frame closes, and opens with one of the
      six act labels (Confirm/Approve/Reply needed/Action needed/
      For information/Review)                                  (error)
  S4  every rule is 80 columns                                (warning)
      ...and a `#` rule of six or fewer is a heading, not a rule (error)
  S5  the label names the stage it belongs to                 (warning)
  S6  a [Explanation] label ends with the beat
      (Before/After/Retrospective)                            (warning)
  S7  narration uses the structured labels (Result:/What it shows:…)
                                                              (warning)
  S8  no line packs more than one sentence                    (warning)
  S9  no line inside a frame starts with a form markdown
      re-renders (screen_block.py's table)            (error; M5 warning)
  S10 a presentation label carries no stage serial number     (warning)
  S11 no frame that carries its label sits inside a code fence (error)
  S12 a presentation label has one space between `]` and the
      title, the form the run's tools print                  (error)

Where each of these applies is declared once, in ``WHERE`` below:
S5 through S8 are the narration layer's conventions, and reading them over a
presentation frame or the prose around it would make most of the form checks'
findings about a layer the convention does not name.
  R1  every path in a References legend resolves to a real file (error)
  R2  every sha256 on the screen matches a file the screen
      pointed at                                (warning; --no-hash skips)
  R3  a referenced run artifact hashes as the manifest recorded
                                                (error; --no-hash skips)
  L1  the seq the record carries exists in the run's ledger      (error)
  C1  a sentence naming a distribution unit carries that unit's
      concluded licence                                          (error)
  C2  every licence identifier on screen is one the run holds  (warning)
  G1  (directory) every approved manual-approval gate has a screen
      carrying [Approve]                                            (error)
  G2  (directory) every screen record is in the run's file index (error)
  G3  (directory) stage 8's approved gate showed the block naming
      what this tool does not emit                                (error)
  G4  (directory) stage 8's approved gate showed the obligations
      as the block the renderer built                             (error)
  G5  (directory) stage 1's approved gate reported the write as a
      block                                                       (error)
  G6  (directory) a gate that asked for a decision has a [Confirm]   (error)
  G7  (directory) a run that stopped has a [Action needed]               (error)
  G8  (directory) the signing gate told the reader before it asked
      (a [For information] screen)                                       (error)
  G9  (directory) stage 8's approved gate showed how far the
      licences reach, as the block the renderer built              (error)
  G10 (directory) stage 8's approved gate showed how far the
      declaration was verified, as that block                     (error)
  G11 (directory) stage 8's approved gate showed the compatibility
      verdict, as the block the renderer built                     (error)
  G12 (directory) the signing gate showed the declared values this
      run cannot check, as that block                              (error)
  G14 (directory) a run that was decided said so on screen, as the
      block naming how it closed -- or, while a signature leaves files
      not yet deliverable, as the block saying the run stays open  (error)
  G15 (directory) each stop the run recorded was shown on screen, as
      the block saying where it stopped                            (error)
  G16 (directory) the signing gate that was approved showed the files
      the signature names, as the block the renderer built         (error)
  G17 (directory) a run whose verification result withholds files
      showed them at its decided signing gate, as that block       (error)
  G18 (directory) a run signed again (or closed) over a signature
      that had left it open said what changed since that signature,
      as the block the renderer built                              (error)
  G19 (directory) stage 7's approved gate showed what it approved
      once -- the cells the script settled, the conditions checked
      and the sample -- as the block the renderer built            (error)
  G20 (directory) stage 8's approved gate showed the obligation
      data's own words (COPYLEFT CLAUSE, PATENT HINTS) as the block
      the renderer built                                           (error)
  G21 (directory) in a run the person asked to have told, every
      ledger entry's stage has a Before and an After beat on the
      screens recorded around it                                 (warning)
  G22 (directory) a stopping check that found something and that a
      later pass of the same check over the same stage covered, so the
      run was not stopped for it: each is named, so the slip is
      counted after the run                                       (warning)

**C1 catches a screen that names a different licence from the artifact**:
the conclusion is Zlib in the artifact and the screen names a
different identifier. It compares a sentence,
because a claim about a unit and the licence it concluded can wrap; the
convention asks for one sentence per line anyway (S8). It runs **only once the
stage's artifact exists**. Before that, the conclusion gate is proposing, and a
proposal cannot disagree with a file that does not hold it yet -- the same line
stage 1 draws, where only the report after the write claims anything about the
file. So the gate's own walk is not compared, and the strong form for
that -- values rendered into a block and compared byte for byte --
is stage 7's block, which G19 checks.

**Why C1 is an error and C2 only a warning.** A sentence that names the
distribution unit and states an identifier carries the unit's concluded value,
so the rule does not flag a correct one. The same sentence rule applied to
*files* flags sentences that are correct -- one about which text a file's
notice matched, not about its conclusion -- and an identifier may be one the
run's data does not hold, as in a sentence saying an obligation's wording came
from ICU, OpenSSL, Apple APSL, W3C and XFree86. One false positive is one too
many for a check that holds a turn, so files are left to C2, which is recorded
and passed.

**G21 counts the stages an explained run left untold, and only warns.** A beat
that never came is not on any screen, so it is the ledger again that says what
should have been told: for each entry, a ``Before`` beat naming its stage on a
screen recorded since that stage's previous entry (or the run's start) and
before this one, and an ``After`` beat on one recorded after that previous
entry and up to this one (``narration_beats.py`` reads the labels). The
tally -- the entries without each beat, and the times the two hooks held a
turn for it (``.side/narration-held.json``) -- goes into the report's
``narration`` object. It warns because the record cannot say a stage was
untold on purpose (a person who turned the telling on halfway through), and
because the signature is not what the telling is for. A step left untold inside
a told stage is out of its reach.

**G1 and G3 through G10 are the other direction.** The rest of these ask whether
what a screen said agrees with the run; these ask whether something the reader
has to be told was said at all. They have to come at it from the ledger's side,
because **a turn with no frame in it is not a screen as far as the hook is
concerned** -- it is neither recorded nor checked (an accepted limit). So
the run's own record of what happened is the only witness left: a gate that was
approved had a screen that took the approval, a gate that asked for a decision
had a screen that asked it, a run that stopped told somebody it had stopped. The
table of those pairings is ``EXPECTED`` below.

G3 is the one of them that names an absence rather than an act. The stage 8 gate
hands over the obligations and asks for a signature, and what it does not hand
over -- what happens if an obligation is not met, whether any of it holds up
legally, how heavily this organisation weighs it -- is invisible unless it is
named. Naming it is a statement about this tool's reach rather than a reading of
any license: it says where the tool's own reach ends, and that is not an
interpretation of the license.

**What none of them do is count items against screens.** The ledger holds the
items a gate displayed as well, and comparing that number against the number
of frames would be the obvious next
check. It is not here: `gates.md` allows ten files carrying identical license
text to go up on one screen, so the count would fail a run that walked its gate
correctly. A check that stops a correct run once is a check that gets ignored,
which is the same reason C2 is a warning.

What none of this reaches: a screen that states the right value in a sentence
that means the opposite ("adler32.c is MIT, not Zlib" carries Zlib and
passes), and a claim the run has no artifact for. Those are for the person.
**Nor does G3 reach the opposite lapse** --
a screen that goes past the boundary and talks about consequence anyway. Scoring
prose is out of reach by design, so what the block does is
remove the need to compose those sentences and put the boundary on the same
screen, where a reader can see the two disagree.

Run (a screen, or a run's whole screens directory):
  python3 scripts/check_screens.py <run-dir>/screens/seq11-conclusion-01.md
  python3 scripts/check_screens.py <run-dir>/screens/
  python3 scripts/check_screens.py --out <report.json> <run-dir>/screens/

Exit 0 = no errors (warnings allowed); 1 = at least one error; 2 = usage error.
Stdlib only, read-only, no network.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402
# The block ids come from the renderers that build them rather than from a copy
# kept here: a second copy is a copy that drifts. The renderers are stdlib-only, so
# importing them costs nothing at startup.
from render_assessment_limits import BLOCK_ID as LIMITS_BLOCK  # noqa: E402
from render_assessment_limits import CLAUSES_BLOCK_ID as CLAUSES_BLOCK  # noqa: E402
from render_obligations import BLOCK_ID as OBLIGATIONS_BLOCK  # noqa: E402
from render_scope import BLOCK_CONFIRMED as SCOPE_BLOCK  # noqa: E402
from render_scope import BLOCK_COVERAGE as COVERAGE_BLOCK  # noqa: E402
from render_reach import BLOCK_ID as REACH_BLOCK  # noqa: E402
from render_compatibility import BLOCK_ID as COMPATIBILITY_BLOCK  # noqa: E402
from render_scope import BLOCK_UNVERIFIED as UNVERIFIED_BLOCK  # noqa: E402
from render_conclusion_ranking import BLOCK_ID as RANKING_BLOCK  # noqa: E402
from render_conclusion_ranking import BLOCK_SETTLED as SETTLED_BLOCK  # noqa: E402
from render_run_closed import BLOCK_ID as CLOSED_BLOCK  # noqa: E402
from render_run_stopped import BLOCK_ID as STOPPED_BLOCK  # noqa: E402
from render_signing import BLOCK_SUBSTANCE as SUBSTANCE_BLOCK  # noqa: E402
from render_signing import BLOCK_NOT_YET as NOT_YET_BLOCK  # noqa: E402
from render_signing import BLOCK_SIGNED_OPEN as SIGNED_OPEN_BLOCK  # noqa: E402
from render_signing import BLOCK_SINCE as SINCE_BLOCK  # noqa: E402
from render_signing import VERIFICATION_RESULT  # noqa: E402
from run_paths import final_relpath_in_run  # noqa: E402  (one spelling for a run-internal address)
import narration_beats  # noqa: E402  (the beat labels, read the same way as the hooks)

# The stage a screen belongs to, by number. Every stage number in the
# documents carries its name; a number without its name is what S5 reports.
STAGE_NAMES = {
    1: "scope", 2: "source", 3: "scan", 4: "trace", 5: "interpretation",
    6: "aggregation", 7: "conclusion", 8: "assessment", 9: "report",
    10: "verification",
}
# The narration label writes the stage as `Stage 6/10 aggregation`, and a stage
# run a second time carries a prime (`Stage 2'/10 source (re-run)`), which the
# pattern has to step over to reach the name (references/explained-run.md).
STAGE_IN_LABEL = re.compile(
    r"[Ss]tage\s*(10|[1-9])[\u2019\u2032']?(?:\s*/\s*10)?\s*([a-z-]+)?")

# Labels the display convention asks the telling to use
# (references/explained-run.md). One is enough for a block to count as
# structured: S7 catches a beat written as undifferentiated prose, it does not
# police which labels appear.
STRUCTURED_LABELS = (
    "What it does:", "Why:", "Background:", "Grounds:", "Inputs:", "Checks:",
    "If it passes:", "Result:", "Outputs:", "Effect:", "What it shows:",
)
BEATS = ("Before", "After", "Retrospective")

BODY_HEADING = "## Screen ("
# `#1: <path>`. The full-width colon (U+FF1A) is accepted as well, because the
# narration around the legend is written in the person's language and a
# Chinese or Japanese sentence pulls that colon in with it.
LEGEND = re.compile(r"^\s*#(\d+)\s*[:\uff1a]\s*(\S.*?)\s*$")
# Where one sentence ends and the next begins, in the person's language: the
# ideographic full stop (U+3002) of Chinese and Japanese, or a Latin full stop,
# question mark or exclamation mark followed by a space and a capital. The
# space-and-capital part is what keeps `libz.so.1` and `sha256:a0ef…` whole.
SENTENCE_BREAK = re.compile(r"(?<=\u3002)|(?<=[.!?])(?=\s+[A-Z])")


def sentence_count(text):
    """How many sentences ``text`` holds, by ``SENTENCE_BREAK``."""
    return sum(1 for piece in SENTENCE_BREAK.split(text) if piece.strip())
HASH = re.compile(r"sha256:([0-9a-f]{6,})")
LICENSE_REF = re.compile(r"(?<![\w.-])(LicenseRef-[A-Za-z0-9.\-]+)(?![\w-])")
# Values that are markers rather than identifiers: they say "no answer yet" and
# "no licence", so comparing them as if they named a licence would be wrong.
MARKERS = {"NOASSERTION", "NONE"}
OPERATORS = {"AND", "OR", "WITH"}
# Fields in the run's artifacts that hold a licence expression. Kept narrow on
# purpose: a wider sweep would pull in prose fields and make C2's vocabulary
# accept anything.
#
# ``declared`` is not one of them. No schema gives that name to a licence: the
# run's only ``declared`` field is the usage value in
# ``checks/declared-vs-built.json`` (``proprietary``, ``external``,
# ``dynamic-link``). Read as licence words, those values made C1 report a
# screen that named a unit and said what its partner's software is.
EXPRESSION_KEYS = {"concluded", "expression", "license", "licenses",
                   "spdx_id", "candidate"}

# Where each form check applies, in one table. One table rather than
# a condition per check for the reason ``BLOCK_CHECKS`` in the exit hook gives
# for its own: with a condition per check, an eleventh check means an
# eleventh place to write one. A finding raised outside the place declared here
# is dropped by ``check_one`` -- not "skipped": the rule it names does not reach
# there at all.
#
#   narration  layer 1, the narration frame (`+` rules, the [Explanation | …] label)
#   screen     layer 2, a presentation for the person (`#` rules, [Confirm | …]…)
#   prose      layer 3, the orchestrator's working notes outside any frame,
#              and the record's own header
#
# The label carrying the stage, and one sentence per line, are both written down
# in `explained-run.md` as the narration layer's conventions ("In the narrated
# blocks"). Read over every layer, S5 and S8 would raise most of the form
# checks' findings outside the layer their convention names.
LAYERS = ("narration", "screen", "prose")
WHERE = {
    "S1": LAYERS,                       # the record as a whole, not a line in it
    "S2": ("narration",),
    "S3": ("screen",),
    "S4": ("narration", "screen"),
    "S5": ("narration",),
    "S6": ("narration",),
    "S7": ("narration",),
    "S8": ("narration",),
    "S9": ("narration", "screen"),
    "S10": ("screen",),
    "S11": ("narration", "screen"),
    "S12": ("screen",),
}

# A presentation label with its title written straight after the bracket
# (`**[Confirm]Who approves…**`). The run's own tools print one space there
# (render_stop_screen.py, render_signing_screen.py), so a title the run writes
# itself without it puts two forms on one run's screens, and a run that has
# copied a sample once does not keep copying it after its conversation is
# summarised. The pattern is screen_block's, which the exit hook also uses
# before the run's data exists.
TITLE_PRESSED = screen_block.TITLE_PRESSED

# A stage's serial number, the way a narration label writes it (`Stage 3/10`).
# A presentation label names the stage without it, and S10 reports
# one that carries it.
STAGE_NUMBER = re.compile(r"[Ss]tage\s*(?:10|[1-9])[\u2019\u2032']?(?:\s*/\s*10)?")

# A line that shows a value to be written, rather than saying something:
# `coupling: dynamic-link`. The key is plain lowercase ASCII without a dot, so a
# legend row naming a file or a distribution unit (`libz.so.1: Zlib`) is not one.
TEMPLATE_LINE = re.compile(r"^[a-z][a-z0-9_]*:\s")

Finding = namedtuple("Finding", "level check line message")
Record = namedtuple("Record", "path header body offset")
Run = namedtuple("Run",
                 "directory ledger units index vocabulary spdx pattern notes")

PASSES = (
    ("form-check", "form",
     ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10",
      "S11", "S12")),
    ("reference-check", "references", ("R1", "R2", "R3")),
    ("run-check", "run",
     ("L1", "C1", "C2", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8",
      "G9", "G10", "G11", "G12", "G13", "G14", "G15", "G16", "G17", "G18",
      "G19", "G20", "G21", "G22")),
)

# The ledger's facts, paired with the mark a screen should then carry.
#
# `Gate` selects the ledger entries (the gate's kind, its stage, how it was
# decided), and `Mark` is what the screens should show (a frame's label, or the
# kind of block a script rendered). When `counted` is true the numbers are
# compared; when false, one screen carrying the mark is enough. **One table,
# because the rows all have the same shape**: with a function per row, each new
# row is one more place to write.
#
# Only the rows whose mark is a block can be narrowed to a stage (G3, G4, G9,
# G10, G11, G5, G12). The three label rows count over the whole run: a gate's
# screens go up **before** the ledger entry that records the approval, so the
# seq a screen carries is not the gate's own.
Gate = namedtuple("Gate", "kind stage decisions")
Mark = namedtuple("Mark", "kind value")
Expectation = namedtuple("Expectation", "check gate mark counted fact fix")

EXPECTED = (
    Expectation(
        "G1", Gate("manual-approval", None, ("approved",)),
        Mark("label", "Approve"), True,
        "approved manual-approval gate(s)",
        "A screen that takes an approval carries the [Approve] label."),
    Expectation(
        "G3", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", LIMITS_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Paste the block that names what this tool does not provide (the "
        "consequences of not meeting an obligation, legal soundness, the "
        "organisation's risk assessment)."),
    Expectation(
        "G4", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", OBLIGATIONS_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Paste the obligations as the rendered block, unchanged (do not restate "
        "them in prose)."),
    Expectation(
        "G9", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", REACH_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Show how far the licenses reach as the block rendered from the run's "
        "values (having no limiting word at all is shown as a value too)."),
    Expectation(
        "G10", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", COVERAGE_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Show how far the six items of the declaration were verified as the "
        "block rendered from the run's values (the number left unverified is "
        "shown as a value too)."),
    Expectation(
        "G11", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", COMPATIBILITY_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Show the compatibility verdict as the block rendered from the run's "
        "values (having no pair to compare is shown as a value too)."),
    Expectation(
        "G13", Gate("manual-approval", "conclusion", ("approved",)),
        Mark("block", RANKING_BLOCK), False,
        "stage 7 conclusion's manual-approval gate was approved",
        "Show the order in which to look at the decisions as the block rendered "
        "from the order the run decided (rows of equal rank show as one rank)."),
    Expectation(
        "G19", Gate("manual-approval", "conclusion", ("approved",)),
        Mark("block", SETTLED_BLOCK), False,
        "stage 7 conclusion's manual-approval gate was approved",
        "Show what is approved once -- the cells the script settled, the "
        "conditions checked over every decided cell and the files sampled -- "
        "as the block rendered from the order the run decided, before asking "
        "for that approval."),
    Expectation(
        "G20", Gate("manual-approval", "assessment", ("approved",)),
        Mark("block", CLAUSES_BLOCK), False,
        "stage 8 assessment's manual-approval gate was approved",
        "Paste the block of the obligation data's own words (COPYLEFT CLAUSE "
        "and PATENT HINTS) on its own screen before the one that names what "
        "this tool does not provide."),
    Expectation(
        "G5", Gate("manual-approval", "scope", ("approved",)),
        Mark("block", SCOPE_BLOCK), False,
        "stage 1 scope's manual-approval gate was approved",
        "Report what was written into the declaration file afterwards, as the "
        "rendered block."),
    Expectation(
        "G6", Gate("manual-approval", None, ("needs-review",)),
        Mark("label", "Confirm"), False,
        "manual-approval gate(s) asked for a decision (needs-review)",
        "A screen that asks for a decision carries the [Confirm] label."),
    Expectation(
        "G7", Gate(None, None, ("blocked", "failed-closed")),
        Mark("label", "Action needed"), False,
        "the run stopped (blocked, failed-closed)",
        "A screen saying the run will not go on until something is fixed "
        "carries the [Action needed] label."),
    Expectation(
        "G8", Gate("manual-approval", "verification", ("approved",)),
        Mark("label", "For information"), False,
        "stage 10 verification's manual-approval gate was approved",
        "Before asking for the signature, open the gate with its "
        "[For information] screen (references/gates.md, How a gate opens)."),
    Expectation(
        "G12", Gate("manual-approval", "verification", ("approved",)),
        Mark("block", UNVERIFIED_BLOCK), False,
        "stage 10 verification's manual-approval gate was approved",
        "Before the signature, show the items this run cannot check as the "
        "rendered block (the items are always the same, whatever the run "
        "compared)."),
    Expectation(
        "G16", Gate("manual-approval", "verification", ("approved",)),
        Mark("block", SUBSTANCE_BLOCK), False,
        "stage 10 verification's manual-approval gate was approved",
        "When asking for the signature, show the files it names -- the "
        "attribution file and the license texts -- as the block "
        "render_signing.py built."),
)


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


# ---------------------------------------------------------------------------
# Reading a record


def parse_record(path):
    """Split a screen record into the hook's header and the turn it copied."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    header, offset = {}, None
    for index, line in enumerate(lines):
        if line.startswith(BODY_HEADING):
            offset = index + 1
            break
        match = re.match(r"^-\s*(.+?)\s*[:\uff1a]\s*(.*)$", line)
        if match:
            header.setdefault(match.group(1).strip(), match.group(2).strip())
    if offset is None:
        # No header at all: read the whole file as the screen. A record written
        # by hand, or a screen recovered from somewhere else, is still worth
        # checking for its shape and its references.
        return Record(path, {}, text, 0)
    while offset < len(lines) and not lines[offset].strip():
        offset += 1
    body = "\n".join(lines[offset:])
    if text.endswith("\n"):
        body += "\n"
    return Record(path, header, body, offset)


def header_get(header, *keywords):
    for key, value in header.items():
        if all(keyword in key for keyword in keywords):
            return value
    return None


def numbered(record):
    """(line number in the record file, line) for the screen's own lines."""
    return [(record.offset + index + 1, line)
            for index, line in enumerate(record.body.splitlines())]


# ---------------------------------------------------------------------------
# Reading the run the screen was shown in


def resolve_run(path, stated):
    """The run directory the screens belong to.

    Screens sit in ``<run>/screens/``, so the run is the parent of the directory
    holding them -- which is also the answer when ``path`` is one screen.
    Screens written before the coordinate was resolved sit in
    ``.work/screens/_runup/`` and belong to no run yet; those come back None and
    the run-side checks report themselves as skipped.
    """
    if stated:
        return stated if (stated / "manifest.json").exists() else None
    directory = path if path.is_dir() else path.parent
    candidate = directory.resolve().parent
    if (candidate / "manifest.json").exists():
        return candidate
    return None


def collect_expressions(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in EXPRESSION_KEYS and isinstance(value, str):
                out.add(value)
            elif key in EXPRESSION_KEYS and isinstance(value, list):
                out.update(item for item in value if isinstance(item, str))
            else:
                collect_expressions(value, out)
    elif isinstance(node, list):
        for value in node:
            collect_expressions(value, out)
    return out


def terms(expression):
    """The identifiers inside an expression, operators and brackets dropped."""
    out = []
    for token in re.split(r"[\s()]+", expression or ""):
        token = token.strip()
        if token and token not in OPERATORS:
            out.append(token)
    return out


def pinned_spdx_ids(run_dir):
    """The identifier registry this workspace pinned, or None.

    The run's own ``.work`` holds it (fetch_spdx_license_ids.py put it there at
    startup). Without it C2 cannot tell an identifier from an ordinary word, so
    it reports itself skipped rather than passing everything.
    """
    for parent in run_dir.resolve().parents:
        directory = parent / "license-ids" / "spdx"
        if not directory.is_dir():
            continue
        versions = sorted(p for p in directory.iterdir() if p.is_dir())
        for version in reversed(versions):
            ids = set()
            for name, key in (("licenses.json", "licenseId"),
                              ("exceptions.json", "licenseExceptionId")):
                path = version / name
                if not path.exists():
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for group in data.values():
                    if not isinstance(group, list):
                        continue
                    for entry in group:
                        if isinstance(entry, dict) and entry.get(key):
                            ids.add(entry[key])
            if ids:
                return ids
    return None


def load_run(run_dir):
    """What the checks compare a screen against."""
    notes = []
    ledger, index, units, vocabulary = [], {}, {}, set()
    manifest = run_dir / "manifest.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        ledger = data.get("ledger", [])
        index = {entry["path"]: entry.get("content_hash")
                 for entry in data.get("files", []) if entry.get("path")}
    except (OSError, ValueError) as error:
        notes.append(("L1", f"cannot read the ledger: {error}"))

    conclusion = run_dir / "conclusion-result.json"
    if conclusion.exists():
        try:
            data = json.loads(conclusion.read_text(encoding="utf-8"))
            for unit in data.get("units", []):
                if unit.get("unit") and unit.get("concluded"):
                    units[unit["unit"]] = unit["concluded"]
        except (OSError, ValueError) as error:
            notes.append(("C1", f"cannot read stage 7 conclusion's artifact: {error}"))
    else:
        notes.append(("C1", "stage 7 conclusion's artifact does not exist yet "
                            "(a screen in the middle of the gate is not compared "
                            "against the conclusion)"))

    # The run's own artifacts, not everything under the run: `materials/` holds
    # the package's source, and a `.json` in there is the upstream's, not this
    # run's judgement. Reading it would widen the vocabulary with values the run
    # never concluded -- and on a large package, walking it would cost more than
    # the whole check.
    for directory in (run_dir, run_dir / "stages", run_dir / "checks",
                      run_dir / "overrides"):
        for path in sorted(directory.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for expression in collect_expressions(data, set()):
                vocabulary.update(terms(expression))
    vocabulary -= MARKERS

    spdx = pinned_spdx_ids(run_dir)
    if spdx is None:
        for check in ("C1", "C2"):
            notes.append((check, "the pinned list of SPDX identifiers is not in "
                                 "the workspace, so the licenses the screen "
                                 "named were not checked"))
    return Run(run_dir, ledger, units, index, vocabulary, spdx,
               identifier_pattern(vocabulary, spdx), notes)


def identifier_pattern(vocabulary, spdx):
    """One regular expression for every identifier a screen could be naming.

    Two sources, and both are needed. The run's own vocabulary is what a correct
    screen draws from; the pinned registry is what makes an identifier the run
    never produced -- MIT on a run that concluded Zlib -- recognisable as an
    identifier at all rather than as an unknown word. Built once per run: a
    screen is read sentence by sentence, and 800 alternatives recompiled per
    sentence is the difference between a hook that answers and one the harness
    times out.
    """
    known = {name for name in set(vocabulary) | set(spdx or ())
             if name not in MARKERS and not name.startswith("LicenseRef-")}
    if not known:
        return None
    return re.compile(r"(?<![\w.\-])(" + "|".join(
        re.escape(name) for name in sorted(known, key=len, reverse=True))
        + r")(?![\w\-])")


def identifiers_in(text, run):
    """Licence identifiers stated in ``text``."""
    found = set(LICENSE_REF.findall(text))
    if run.pattern is not None:
        found |= set(run.pattern.findall(text))
    return found


def sentences(lines):
    """(line number, sentence) for the screen's prose.

    A sentence rather than a line: a claim about a unit and the licence it
    concluded can wrap, and joining the wrap is what keeps the comparison from
    passing on half a sentence. Blank lines and rule lines end a sentence, so a
    claim never runs across a frame boundary.

    **A line showing a value about to be written ends one too.**
    A screen that walks the person through a usage declaration shows
    ``coupling: dynamic-link`` and ``distribution: external``; those are values,
    not claims, and joining them to the prose above put a unit's name and the
    word ``external`` inside one "sentence", which C1 then read as the screen
    stating a licence -- a false positive. The key has to be plain lowercase
    ASCII with no dot, so a legend
    row like ``libz.so.1: Zlib`` is still prose -- that one is a claim.
    """
    out, buffer = [], []

    def flush():
        if not buffer:
            return
        text = "".join(character for _, character in buffer)
        start = 0
        for piece in SENTENCE_BREAK.split(text):
            if piece.strip():
                out.append((buffer[min(start, len(buffer) - 1)][0], piece))
            start += len(piece)
        buffer.clear()

    for number, line in lines:
        stripped = line.strip()
        if (not stripped or screen_block.SCREEN_RULE.match(line)
                or screen_block.NARRATION_RULE.match(line)
                or screen_block.OPENING.match(stripped)
                or screen_block.CLOSING.match(stripped)
                or TEMPLATE_LINE.match(stripped)):
            flush()
            continue
        buffer.extend((number, character) for character in line + "\n")
    flush()
    return out


# ---------------------------------------------------------------------------
# The checks


def check_form(record, out):
    lines = numbered(record)
    body_bytes = record.body.encode("utf-8")
    recorded = header_get(record.header, "content hash")
    if recorded:
        actual = "sha256:" + hashlib.sha256(body_bytes).hexdigest()
        if actual != recorded:
            out.append(Finding("error", "S1", record.offset + 1,
                               f"the recorded screen has changed since it was "
                               f"written (recorded {recorded[:22]}…, now "
                               f"{actual[:22]}…)"))
    else:
        out.append(Finding("skip", "S1", 0,
                           "the header carries no reply content hash, so "
                           "whether the record changed was not checked"))

    frames = screen_block.frames(record.body)
    for frame in frames:
        check = "S2" if frame.kind == "narration" else "S3"
        kind = ("narration" if frame.kind == "narration"
                else "presentation for the person")
        opened = record.offset + frame.opened
        if frame.closed is None:
            out.append(Finding("error", check, opened,
                               f"the {kind} frame does not close. A rule "
                               "above and a rule below make one screen"))
        if frame.label is None:
            out.append(Finding(
                "error", check, opened,
                f"the {kind} frame has no label. On the line after the "
                "rule, put "
                + ("**[Explanation | …]**"
                   if frame.kind == "narration"
                   else "the label naming what is asked, **[Confirm | …]** "
                        "or one of the others")))
    # A frame put inside a code fence. It is read as a frame at all only because
    # it carries its label (screen_block.screens_in_fences); a fence around an
    # unlabelled frame is a quotation and is not seen here. What the fence does
    # to the person's screen is the reason given: the frame is drawn as code, so
    # the label is not bold and nothing marks it as the act it asks for.
    for frame in frames:
        if frame.in_fence:
            out.append(Finding(
                "error", "S11", record.offset + frame.opened,
                "the frame is inside a code fence (```), so it is drawn as "
                "code: the label is not bold. Put the frame outside the "
                "fence. The samples in references/ are fenced only because "
                "they are samples; copy what is between the fence lines"))
    # A label with no rules around it is the other half of the same lapse, and
    # the one that actually occurs: the sentences that belong inside a frame are
    # written, and the frame is not. It is only visible from
    # the label's side -- a turn with no frame at all is not recorded as a screen.
    covered, total = {"narration": set(), "screen": set()}, len(lines)
    for frame in frames:
        end = frame.closed or total
        covered[frame.kind].update(
            range(record.offset + frame.opened, record.offset + end + 1))
    for number, line in lines:
        for kind, label_re, check, rule in (
                ("narration", screen_block.NARRATION_LABEL, "S2", "+"),
                ("screen", screen_block.SCREEN_LABEL, "S3", "#")):
            if label_re.match(line) and number not in covered[kind]:
                out.append(Finding("error", check, number,
                                   f"the label is not inside a frame. Close it "
                                   f"above and below with a `{rule}` rule"))

    for number, line in lines:
        for rule in (screen_block.SCREEN_RULE, screen_block.NARRATION_RULE):
            if not rule.match(line):
                continue
            drawn = len(line.strip())
            # Short is not the same lapse as off-width. A `#` rule of six or
            # fewer characters is itself a heading, so it is not drawn as a
            # frame at all -- the reader sees no boundary. Off by a
            # few columns is untidy; this one takes the frame away.
            if (rule is screen_block.SCREEN_RULE
                    and drawn < screen_block.MIN_RULE):
                out.append(Finding(
                    "error", "S4", number,
                    f"the rule is {drawn} columns. A line of six or fewer `#` "
                    f"is a heading, so it is not drawn as a frame (write "
                    f"{screen_block.WIDTH} columns)"))
            elif drawn != screen_block.WIDTH:
                out.append(Finding("warning", "S4", number,
                                   f"the rule is {drawn} columns (write "
                                   f"{screen_block.WIDTH})"))

    # The lines inside a frame, against the forms markdown re-renders. Only
    # inside: outside a frame the orchestrator writes ordinary prose, and a `##`
    # heading there is what it should be.
    for frame in frames:
        for number, line, rewrite in screen_block.rewrites_in(frame.body):
            out.append(Finding(
                rewrite.severity, "S9", record.offset + number,
                f"a line inside the frame starts with `{line.strip()[:12]}`. "
                f"{rewrite.what} ({rewrite.id})"))

    for frame in frames:
        if frame.label is None:
            continue
        where = record.offset + (frame.label_line or frame.opened)
        label = dict(frame.body)[frame.label_line] if frame.label_line else ""
        match = STAGE_IN_LABEL.search(label)
        if match is None:
            out.append(Finding("warning", "S5", where,
                               "the label does not say which stage the "
                               "screen belongs to"))
        elif match.group(2) != STAGE_NAMES.get(int(match.group(1))):
            out.append(Finding(
                "warning", "S5", where,
                f"the stage number in the label has no stage name: stage "
                f"{match.group(1)} is {STAGE_NAMES.get(int(match.group(1)))}"))
        if frame.kind == "screen":
            carried = STAGE_NUMBER.search(label)
            if carried:
                out.append(Finding(
                    "warning", "S10", where,
                    f"the label carries the stage's serial number "
                    f"({carried.group(0)}). A presentation for the person "
                    "leaves the number out; the stage name can "
                    "stay"))
            if TITLE_PRESSED.match(label):
                out.append(Finding(
                    "error", "S12", where,
                    "the title starts straight after the label's `]`. Put "
                    "one space there (**[Confirm] Who approves this gate**), "
                    "the form this tool's own screens are printed in"))
        if frame.kind == "narration" and not any(
                beat in label for beat in BEATS):
            out.append(Finding("warning", "S6", where,
                               "the narration label does not end with the "
                               "beat (Before / After / Retrospective)"))
        if frame.kind == "narration":
            text = "\n".join(line for _, line in frame.body)
            if text.strip() and not any(label_text in text
                                        for label_text in STRUCTURED_LABELS):
                out.append(Finding("warning", "S7", where,
                                   "the narration uses none of the structured "
                                   "labels (Result:, What it shows: and the "
                                   "others)"))

    inside = screen_block.quoted(record.body.splitlines())
    for index, (number, line) in enumerate(lines):
        stripped = line.strip()
        if index in inside or not stripped or stripped.startswith(("|", ">", "#")):
            continue
        if sentence_count(stripped) >= 2:
            out.append(Finding("warning", "S8", number,
                               "the line holds more than one sentence (start a "
                               "new line after each)"))


def screen_paths(record):
    """(line number, marker, path) for every References legend line on the screen."""
    out = []
    for number, line in numbered(record):
        match = LEGEND.match(line)
        if match:
            out.append((number, match.group(1), match.group(2)))
    return out


def _what_the_reference_names(raw):
    """A finding's words for a References path, without the path itself.

    The report lands in the run's record (``checks/screens.json``), where every
    address has to be run-relative and final (invariant I16), while a screen's
    References legend holds absolute paths for the person to open -- and, when
    the screen is wrong, a staged one. Quoting the path would put the screen's
    slip into the record as the record's own; the finding's ``line`` already
    points at the legend line in the screen, which ``screens/`` keeps.
    """
    if ".staging" in Path(raw).parts:
        return ("the path on that line is under the staging directory, which "
                "finalize renames once the stage ends -- name the finalized file")
    return "the path is on that line of the screen"


def check_references(record, run, hash_enabled, out):
    legend = screen_paths(record)
    measured = {}
    for number, marker, raw in legend:
        path = Path(raw)
        if not path.is_absolute():
            out.append(Finding("warning", "R1", number,
                               f"reference #{marker} is not an absolute path "
                               f"({_what_the_reference_names(raw)})"))
            if run is not None:
                path = run.directory / raw
        if not path.exists():
            out.append(Finding("error", "R1", number,
                               f"no file at reference #{marker} "
                               f"({_what_the_reference_names(raw)})"))
            continue
        if not path.is_file() or not hash_enabled:
            continue
        digest = sha256_of(path)
        measured[digest] = raw
        if run is None:
            continue
        try:
            relative = path.resolve().relative_to(run.directory.resolve())
        except ValueError:
            continue
        recorded = run.index.get(str(relative))
        if recorded and recorded != digest:
            out.append(Finding(
                "error", "R3", number,
                f"reference #{marker} does not match the content hash in the "
                f"run's file index (index {recorded[:22]}…, now "
                f"{digest[:22]}…; {_what_the_reference_names(raw)})"))

    if not hash_enabled:
        out.append(Finding("skip", "R2", 0, "the content-hash comparisons were skipped"))
        return
    if not legend:
        out.append(Finding("skip", "R2", 0,
                           "the screen has no References legend, so where its "
                           "content hashes came from was not checked"))
        return
    for number, line in numbered(record):
        if LEGEND.match(line):
            continue
        for match in HASH.finditer(line):
            if not any(digest[7:].startswith(match.group(1))
                       for digest in measured):
                out.append(Finding(
                    "warning", "R2", number,
                    f"none of the files this screen referenced matches the "
                    f"content hash {match.group(0)[:22]}… it wrote"))


def check_run(record, run, out):
    if run is None:
        out.append(Finding("skip", "L1", 0,
                           "the screen was put up before the run directory "
                           "existed, so it was not compared against the ledger "
                           "or the conclusion"))
        return
    for check, note in run.notes:
        out.append(Finding("skip", check, 0, note))

    stated = header_get(record.header, "Ledger")
    if stated:
        numbers = [int(n) for n in re.findall(r"\d+", stated)]
        known = {entry["seq"] for entry in run.ledger if "seq" in entry}
        for seq in numbers:
            if seq and seq not in known:
                out.append(Finding(
                    "error", "L1", 0,
                    f"seq{seq}, which this record carries, is not in the run's "
                    f"ledger (the ledger holds seq1 to "
                    f"seq{max(known) if known else 0})"))

    lines = numbered(record)
    for number, sentence in sentences(lines):
        found = identifiers_in(sentence, run)
        if not found:
            continue
        for unit, concluded in run.units.items():
            if unit not in sentence:
                continue
            wanted = [term for term in terms(concluded) if term not in MARKERS]
            missing = [term for term in wanted if term not in sentence]
            if missing:
                out.append(Finding(
                    "error", "C1", number,
                    f"the unit you provide {unit} concluded {concluded}, but this "
                    f"sentence says {', '.join(sorted(found))}"))
        if run.spdx is None:
            continue
        for name in sorted(found):
            if name not in run.vocabulary:
                out.append(Finding(
                    "warning", "C2", number,
                    f"{name} is an identifier none of this run's artifacts "
                    "holds"))


def gate_entries(run, gate):
    """The ledger entries one row of ``EXPECTED`` answers to.

    Which entries held a gate, at which stage, and how it came out are the
    ledger's own facts (``gate.kind``, ``stage``, ``gate.decision``), not the
    screen's wording -- reading any of it off a heading made the check depend on
    how the writer titled the sub-step, and both spellings are in use.

    ``kind`` is left open for the row that looks for a run that stopped:
    ``failed-closed`` is recorded on an auto-advance gate and ``blocked`` on a
    manual-approval one, and both mean the same thing to the reader.
    """
    found = []
    for entry in run.ledger:
        recorded = entry.get("gate") or {}
        if gate.kind and recorded.get("kind") != gate.kind:
            continue
        if gate.stage and entry.get("stage") != gate.stage:
            continue
        if recorded.get("decision") in gate.decisions:
            found.append(entry)
    return found


def screens_carrying(records, mark):
    """How many recorded screens carried this mark."""
    seen = 0
    for record in records:
        if mark.kind == "label":
            carried = any(frame.kind == "screen" and frame.label == mark.value
                          for frame in screen_block.frames(record.body))
        else:
            blocks, _ = screen_block.parse(record.body)
            carried = any(block_id == mark.value for block_id, _ in blocks)
        seen += 1 if carried else 0
    return seen


def mark_name(mark):
    # The id keeps its brackets and a noun names what it is, so the
    # sentence around it does not read a block id as a word of its own.
    return (f"a [{mark.value}] frame" if mark.kind == "label"
            else f"the [{mark.value}] block")


def check_expectations(records, run, out):
    """What the ledger says happened, against what the screens show.

    One loop over ``EXPECTED``. Two shapes of finding come out of it:

    **A count**, for the row that can be counted (G1). Four gates were approved
    and four screens should have taken those approvals. Counted over the run
    rather than matched entry by entry, because the gate's screens go up
    **before** the entry that records the approval is appended -- so the seq a
    screen carries is the one the run had reached, not the gate's own. What it
    still catches is the failure that matters most: four approved gates and not
    one [Approve] anywhere.

    **A presence**, for every other row. One screen carrying the mark is enough,
    because the number of screens a gate needs is the gate's business (see the
    docstring above on why items are not counted against frames).

    A row whose ledger side is empty says nothing at all: a run that never
    reached stage 8 is not a run that failed to show stage 8's block.
    """
    for expectation in EXPECTED:
        entries = gate_entries(run, expectation.gate)
        if not entries:
            continue
        seen = screens_carrying(records, expectation.mark)
        mark = mark_name(expectation.mark)
        if expectation.counted:
            if seen < len(entries):
                out.append(Finding(
                    "error", expectation.check, 0,
                    f"{len(entries)} {expectation.fact}, but only {seen} "
                    f"recorded screen(s) carry {mark}. {expectation.fix}"))
        elif seen == 0:
            out.append(Finding(
                "error", expectation.check, 0,
                f"{expectation.fact}, but no recorded screen carries "
                f"{mark}. {expectation.fix}"))


def check_stops_shown(records, run, out):
    """Each stop the run recorded went up as a stop block (G15).

    Not a row of ``EXPECTED``: a stop is not a ledger entry (a check that
    stopped a stage before any person saw it has no gate decision to record), so
    the fact is read from the manifest's ``stops`` instead. Counted, like G1: two
    checks that stopped the run at once are two screens, because the side at
    fault and the fix differ between them.
    """
    try:
        data = json.loads((run.directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return                    # L1 already says the manifest cannot be read
    stopped = [e for e in data.get("stops") or [] if e.get("event") == "stopped"]
    if not stopped:
        return
    mark = Mark("block", STOPPED_BLOCK)
    seen = screens_carrying(records, mark)
    if seen < len(stopped):
        out.append(Finding(
            "error", "G15", 0,
            f"{len(stopped)} stop(s) are recorded in the run, but only {seen} "
            f"recorded screen(s) carry {mark_name(mark)}. Put each stop up as the "
            "screens render_stop_screen.py prints, the first of which carries the "
            "block render_run_stopped.py built from it."))


def working_tree(run_dir):
    """The working tree a run lives in (``<tree>/.work/runs/...``), or None."""
    parts = Path(run_dir).resolve().parts
    if ".work" not in parts:
        return None
    return Path(*parts[:parts.index(".work")])


def check_passed_over(run, out):
    """Each stopping check's finding a later pass covered (G22).

    The run did not stop for it and put up no stop screen
    (``check_failed_calls.py``), so this is where it is still seen: the
    orchestrator slipped in its own call, and the count of such slips is what
    says whether the call's instructions need fixing."""
    tree = working_tree(run.directory)
    if tree is None:
        return
    import check_failed_calls
    for line, given in check_failed_calls.covered_by_pass(run.directory, tree):
        out.append(Finding(
            "warning", "G22", 0,
            f"{line.get('tool')} ended with exit {line.get('exit')} at "
            f"{line.get('at')}, and the same check over the same stage passed at "
            f"{given.get('at')}, so the run was not stopped for it. The failed "
            "call is the orchestrator's own slip: count it."))


def ledger_reached(record):
    """The ledger's seq the record carries (``seq11``), 0 before any."""
    match = re.search(r"seq(\d+)", header_get(record.header, "Ledger") or "")
    return int(match.group(1)) if match else 0


def check_narration_shown(records, run, out):
    """In a told run, each ledger entry's stage was told (G21).

    Returns the tally for the report's ``narration`` object, or None when the
    person did not ask for the run to be told."""
    if not narration_beats.telling(run.directory):
        return None
    by_seq = {}
    for record in records:
        by_seq.setdefault(ledger_reached(record), []).append(record)

    def beat_on(low, high, stage, beat):
        return any(narration_beats.told(record.body, stage, beat, STAGE_NAMES)
                   for seq, found in by_seq.items() if low <= seq <= high
                   for record in found)

    entries = narration_beats.ledger(run.directory)
    without = {"Before": [], "After": []}
    # The window opens where this stage last ended (0 the first time), not at
    # the entry before: two stages delegated together (scan and trace) were
    # both told while the ledger stood before the first of them.
    ended = {}
    for seq, stage in entries:
        if stage:
            since = ended.get(stage)
            if not beat_on(since or 0, seq - 1, stage, "Before"):
                without["Before"].append({"seq": seq, "stage": stage})
            if not beat_on(0 if since is None else since + 1, seq, stage,
                           "After"):
                without["After"].append({"seq": seq, "stage": stage})
            ended[stage] = seq
    for beat, missing in without.items():
        if missing:
            out.append(Finding(
                "warning", "G21", 0,
                f"{len(missing)} of the {len(entries)} ledger entries have no "
                f"{beat} beat naming their stage on the screens recorded around "
                "them, in a run the person asked to have told: "
                + ", ".join(f"seq{m['seq']} {m['stage']}" for m in missing)
                + "."))
    held = narration_beats.holds(run.directory)
    return {"entries": len(entries),
            "without_before": without["Before"],
            "without_after": without["After"],
            "held": {beat: sum(1 for item in held if item.get("beat") == beat)
                     for beat in narration_beats.BEATS}}


DECIDED_SIGNING = Gate("manual-approval", "verification", ("approved", "blocked"))


def check_closing_shown(records, run, out):
    """A decided run said how it ended, as a block (G14).

    Not a row of ``EXPECTED``: which block is owed depends on the
    manifest's ``withheld`` entries, not on the ledger alone. A signature that
    left files not yet deliverable keeps the run open, so its screen is the
    signed-open block, and the closing block is owed only once nothing is
    withheld -- the run was signed again over a new result, or the person closed
    it. A run that was ever left open owes the signed-open block as well: that
    screen is where the person was told the run is waiting for them.
    """
    if not gate_entries(run, DECIDED_SIGNING):
        return
    try:
        data = json.loads((run.directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return                    # L1 already says the manifest cannot be read
    entries = data.get("stops") or []
    withheld = [e for e in entries if e.get("event") == "withheld"]
    settled = {e.get("stop") for e in entries if e.get("event") == "resolved"}
    still_open = [e for e in withheld if e.get("n") not in settled]
    if withheld:
        mark = Mark("block", SIGNED_OPEN_BLOCK)
        if screens_carrying(records, mark) == 0:
            out.append(Finding(
                "error", "G14", 0,
                f"a signature left {len(withheld)} file(s) not yet deliverable, but "
                f"no recorded screen carries {mark_name(mark)}. Say under a [For "
                "information] frame that the run is signed and stays open, as the "
                "block render_signing.py built."))
    if still_open:
        return
    mark = Mark("block", CLOSED_BLOCK)
    if screens_carrying(records, mark) == 0:
        out.append(Finding(
            "error", "G14", 0,
            "stage 10 verification's manual-approval gate was decided (approved, "
            f"blocked), but no recorded screen carries {mark_name(mark)}. Say under "
            "a [For information] frame that the run is closed, and show the verdict "
            "and where both records are as the rendered block (a run that was not "
            "signed shows it too)."))


def check_withheld_shown(records, run, out):
    """A run whose verification result withholds files showed them (G17).

    Not a row of ``EXPECTED``: that the result withholds files is not a ledger
    fact, so it is read from the finalized verification result. Asked only once
    the signing gate was decided (signed or not), because that gate is where the
    person is told; a run still at the gate has not failed to tell them. One
    screen is enough: the block lists every withheld file at once.
    """
    if not gate_entries(run, Gate("manual-approval", "verification",
                                  ("approved", "blocked"))):
        return
    try:
        data = json.loads((run.directory / VERIFICATION_RESULT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return                    # R3 / L1 say what is wrong with the run's files
    if not data.get("not_yet_deliverable"):
        return
    mark = Mark("block", NOT_YET_BLOCK)
    if screens_carrying(records, mark) == 0:
        out.append(Finding(
            "error", "G17", 0,
            f"the verification result lists {len(data['not_yet_deliverable'])} "
            "file(s) not yet deliverable and the signing gate was decided, but no "
            f"recorded screen carries {mark_name(mark)}. Show them on the signing "
            "screen, as the block render_signing.py built."))


def check_since_shown(records, run, out):
    """A run signed again after a signature left it open said what changed (G18).

    Not a row of ``EXPECTED``: the fact is in the manifest's ``stops``, not the
    ledger. A withheld file settled ``re-decided`` was settled by a verdict
    given at the signing gate while an earlier signature held the run open
    (``run_stop.py withhold``), and that gate's screen is where the person is
    told what changed since that signature -- by the block, on the screen that
    asks only to check and sign or on the one before the signing screen. One
    screen is enough for the run: each re-signing settles every open entry.
    """
    try:
        data = json.loads((run.directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return                    # L1 already says the manifest cannot be read
    entries = data.get("stops") or []
    if not any(e.get("event") == "resolved" and e.get("how") == "re-decided"
               for e in entries):
        return
    mark = Mark("block", SINCE_BLOCK)
    if screens_carrying(records, mark) == 0:
        out.append(Finding(
            "error", "G18", 0,
            "a verdict was given over a run an earlier signature had left open, but "
            f"no recorded screen carries {mark_name(mark)}. Say what changed since "
            "that signature, as the block render_signing.py built "
            "(render_signing_screen.py --screen sign prints it)."))


def check_indexed(records, run, out):
    """Every screen record is in the run's file index (G2).

    The hook writes the record and then registers it, and the registration can
    fail on its own -- the hook is fail-open, because a hook that wedges the
    session takes the whole tool with it. A record outside the index is a run
    artifact the manifest does not know about, so it is caught here instead of
    disappearing quietly.
    """
    for record in records:
        try:
            relative = str(record.path.resolve().relative_to(
                run.directory.resolve()))
        except ValueError:
            continue
        if relative not in run.index:
            out.append(Finding("error", "G2", 0,
                               f"the screen record is not in the run's file index: {relative}"))


# ---------------------------------------------------------------------------
# Running


def layer_at(record, frames, line):
    """Which display layer a line of the record sits in.

    A frame's own rule lines count as inside it: S4 reports the width of the
    rule, and a rule belongs to the frame it draws.

    **A label with no frame around it still names its layer.** That lapse -- the
    sentences written, the rules not -- is what S2 and S3 exist to report, so
    deciding the layer only by the enclosing frame would drop the finding for
    the very screen that has none.
    """
    for frame in frames:
        numbers = [number for number, _ in frame.body]
        last = frame.closed if frame.closed is not None else (
            max(numbers) if numbers else frame.opened)
        if record.offset + frame.opened <= line <= record.offset + last:
            return frame.kind
    for number, text in numbered(record):
        if number != line:
            continue
        if screen_block.NARRATION_LABEL.match(text):
            return "narration"
        if screen_block.SCREEN_LABEL.match(text):
            return "screen"
    return "prose"


def within_declared_place(record, findings):
    """Drop the findings raised outside the place ``WHERE`` declares.

    Dropped rather than marked skipped: a skip says "this could not be checked",
    and these could -- the rule the check names simply does not reach that layer.
    A check with no row is left alone, so the run-level and reference checks pass
    through untouched.
    """
    frames = screen_block.frames(record.body)
    kept = []
    for finding in findings:
        places = WHERE.get(finding.check)
        if (places is None or finding.level == "skip"
                or layer_at(record, frames, finding.line) in places):
            kept.append(finding)
    return kept


# What the person about to sign is told of the screens (`for_the_signer`). A
# screen that named another licence than the one concluded for a unit (C1), or
# that pointed at a run file whose bytes are not the ones the run recorded
# (R3), showed the person something the run's files do not hold, which bears
# on what they approve. The form checks, the other reference checks and the
# warnings do not: a past screen cannot be changed, and they ask nothing of
# the signer. Those stay in the report and, in an explained run, its narration.
# One run-wide check bears on it too: an approved gate whose screen is not on
# record (G1) is a screen the person approved at that nothing in the run shows.
# Without it, a run that lost such a screen would be told every screen is on
# record.
FOR_THE_SIGNER = ("C1", "R3")


def for_the_signer(screens_dir, hash_enabled=True):
    """How many screens the run kept, each finding of ``FOR_THE_SIGNER``, and
    how many approved gates have no screen on record.

    Returns ``(count, [(screen name, check), ...], missing)``, a screen named
    once per check. ``missing`` is G1's shortfall: approved manual-approval
    gates less the recorded screens that carry [Approve]. A directory that is
    absent is a run that kept no screen, the same as an empty one. Prints
    nothing.
    """
    screens_dir = Path(screens_dir)
    screens = (sorted(p for p in screens_dir.glob("*.md") if p.name != "README.md")
               if screens_dir.is_dir() else [])
    run_dir = resolve_run(screens_dir, None) if screens else None
    run = load_run(run_dir) if run_dir else None
    found, records = [], []
    for screen in screens:
        record, findings = check_one(screen, run, hash_enabled)
        records.append(record)
        for check in FOR_THE_SIGNER:
            if any(f.level == "error" and f.check == check for f in findings):
                found.append((screen.name, check))
    missing = 0
    if run is not None:
        approve = next(e for e in EXPECTED if e.check == "G1")
        entries = gate_entries(run, approve.gate)
        missing = max(0, len(entries) - screens_carrying(records, approve.mark))
    return len(screens), found, missing


def check_one(path, run, hash_enabled):
    record = parse_record(path)
    findings = []
    check_form(record, findings)
    findings = within_declared_place(record, findings)
    check_references(record, run, hash_enabled, findings)
    check_run(record, run, findings)
    return record, findings


def counts(record, findings, run_dir=None):
    blocks, outside = screen_block.parse(record.body)
    block_lines = sum(len(block.splitlines()) for _, block in blocks)
    frames = screen_block.frames(record.body)
    return {
        # The address a later reader opens; the spelling stays as
        # given when the screen sits outside a run.
        "path": (run_dir and final_relpath_in_run(record.path, run_dir)) or str(record.path),
        "seq": header_get(record.header, "Ledger"),
        "stage": header_get(record.header, "Stage"),
        "content_hash": header_get(record.header, "content hash"),
        "frames": {"screen": sum(1 for f in frames if f.kind == "screen"),
                   "narration": sum(1 for f in frames if f.kind == "narration"),
                   "lapses": sum(1 for f in frames
                                 if f.closed is None or f.label is None)},
        "blocks": len(blocks),
        "block_lines": block_lines,
        "prose_lines": len([line for line in outside.splitlines() if line.strip()]),
        "grounds": len(screen_paths(record)),
        "errors": sum(1 for f in findings if f.level == "error"),
        "warnings": sum(1 for f in findings if f.level == "warning"),
        "findings": [{"level": f.level, "check": f.check, "line": f.line,
                      "message": f.message} for f in findings
                     if f.level != "skip"],
    }


def show(findings, verbose):
    for finding in sorted(findings, key=lambda f: (f.level != "error", f.line)):
        if finding.level == "skip" and not verbose:
            continue
        where = f"L{finding.line}" if finding.line else "--"
        print(f"      [{finding.level:7s}] {finding.check} {where}: "
              f"{finding.message}")


def report(record, findings, verbose):
    print(f"\n{record.path}")
    for _, title, checks in PASSES:
        subset = [f for f in findings if f.check in checks]
        errors = sum(1 for f in subset if f.level == "error")
        warnings = sum(1 for f in subset if f.level == "warning")
        skipped = sum(1 for f in subset if f.level == "skip")
        tail = f", skipped {skipped}" if skipped else ""
        print(f"  {title:<10s} errors {errors}, warnings {warnings}{tail}")
        show(subset, verbose)
    return sum(1 for f in findings if f.level == "error")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", help="a screen record, or a run's screens/")
    parser.add_argument("--run-dir", type=Path,
                        help="the run this screen belongs to, when the path "
                             "does not say")
    parser.add_argument("--no-hash", action="store_true",
                        help="skip the content-hash comparisons")
    parser.add_argument("--verbose", action="store_true",
                        help="list the skipped checks individually")
    parser.add_argument("--out", type=Path,
                        help="write the JSON report here (checks/screens.json)")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.exists():
        print(f"check_screens: no such path: {target}", file=sys.stderr)
        return 2
    screens = sorted(p for p in target.glob("*.md")
                     if p.name != "README.md") if target.is_dir() else [target]
    # An empty screens directory is not a usage error: it is a run that recorded
    # nothing of what it showed, which is a fact worth reporting rather than
    # refusing. The run-level checks below say so -- an approved gate with no
    # screen behind it is exactly what that looks like.
    run_dir = resolve_run(target, args.run_dir)
    run = load_run(run_dir) if run_dir else None

    total, records, per_screen, everything = 0, [], [], []
    narration = None
    for screen in screens:
        record, findings = check_one(screen, run, not args.no_hash)
        records.append(record)
        everything += findings
        total += report(record, findings, args.verbose)
        per_screen.append(counts(record, findings, run_dir))

    if run is not None and target.is_dir():
        whole = []
        check_expectations(records, run, whole)
        check_stops_shown(records, run, whole)
        check_passed_over(run, whole)
        check_closing_shown(records, run, whole)
        check_withheld_shown(records, run, whole)
        check_since_shown(records, run, whole)
        check_indexed(records, run, whole)
        narration = check_narration_shown(records, run, whole)
        everything += whole
        if whole:
            print(f"\n{run.directory} (the whole run)")
            show(whole, args.verbose)
        total += sum(1 for f in whole if f.level == "error")

    warnings = sum(1 for f in everything if f.level == "warning")
    if args.out:
        args.out.write_text(json.dumps({
            "schema_version": "1",
            "overall": {"verdict": "consistent" if not total else "inconsistent",
                        "screens": len(screens), "errors": total,
                        "warnings": warnings},
            "screens": per_screen,
            **({"narration": narration} if narration is not None else {}),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"\n{len(screens)} screen(s) checked, errors {total}, warnings {warnings}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
