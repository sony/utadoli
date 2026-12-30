#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""What this run has to do to comply, and how heavy that is.

Shared by the conclusion gate (stage 7) and the assessment gate (stage 8), which
both face a list and have to put the weightiest thing first.
Importable as a module; also runnable, to classify one expression by hand.

**The question is not what kind of license this is.** Whoever runs this pipeline
received the software and has to satisfy its terms; the useful question is what
*they* must do before providing it. The same license asks for
different work depending on how it is bound in, what it is bound to, and how the
result goes out -- so the burden is a property of (license x this run's usage),
never of the license alone.

**Five burdens, heaviest first.**

  whole-product   on top of the source the license asks for, the Installation
                  Information needed to install a modified version on a User
                  Product (GPLv3 section 6), or a source offer to users who
                  interact with it over a network (AGPL-3.0 section 13). Neither
                  asks for the whole of what you provide
  own-source      the organisation's own proprietary source falls under the duty
                  (or has to be provided in a relinkable form)
  oss-source      only the OSS component's own source has to be offered
  notices         no source to provide; the license's other terms (which the
                  obligation data lists, and which differ with how a copy goes
                  out) still apply
  none            no obligation is listed: none in the obligation data fires,
                  or the run declares that no copies are distributed

  plus two bands that are not a burden at all and rank with the top:
  not-open-source (the scanner classifies it outside open source) and
  unidentified (no checklist: the obligations cannot be read).

This ladder is this tool's default, not a reading of any license. The
top rung -- installation information for a device, and a network offering --
is this tool's own addition.

**What decides each rung**

  whole-product   the run declares user-product and the license branches on
                  "IF User product" (GPL-3.0, LGPL-3.0, AGPL-3.0),
                  or the run declares network-service and the license's
                  network-service use case, read the way stage 8 reads it
                  (IF branches included), asks for the source. A few
                  checklists have that use case (AGPL-3.0, OSL-3.0, AFL-3.0 --
                  and they do not all spell the key the same way, which is
                  why the keys go through `scenes_of_key` rather than an
                  equality match); only AGPL-3.0's asks for the source, and
                  only when the run modified it (or does not know). Where the
                  use case fires obligations but no source duty, the burden
                  is at least `notices`, even in a run that distributes
                  no copies
  own-source      the duty reaches the combined work AND this run actually
                  combines (dynamic/static link, or source integration) AND the
                  partner is proprietary; or a library-scoped duty (LGPL) that
                  is statically linked into proprietary code
  oss-source      a reciprocal duty that stops at the component: MPL, CDDL, EPL,
                  LGPL dynamically linked, or a copyleft merely aggregated
  notices / none  no reciprocity; whether any obligation fires at all

The reach a duty *can* have is read from two independent sources, neither of
them a list of license names this tool keeps: the pinned OSADL obligation DB, and the
license metadata the scanner already ships (ScanCode LicenseDB's `category`,
extracted by extract_license_categories.py). Neither alone separates all the
cases -- the obligation DB has no word for MPL's file-level limit, the scanner
does not single out the network case -- and where they disagree the wider
reading wins and the disagreement is recorded.

**What was not read** is said out loud rather than left implicit. Where reading
the coupling alone is what dropped a work-level duty off the organisation's own
source, the
result carries an `assumptions` entry: what was taken for granted, which axis
went unread, and the primary source (the entry and where to open it). That
source names two inputs -- how the parts talk to each other, and what they say -- and a run can
declare only the first, so the second is named rather than guessed at, defined
here, or put to the user as a question the source itself leaves open.

**Marks** sit beside the burden rather than inside it, because they are separate
exposures that do not compare: `patent` is about granting away one's own patents
(or losing the license by asserting them), while the burden is about disclosure.
Ordering those against each other is a business judgement, so both are shown and
a default order is offered.

  license-borne:  patent          the license speaks about patents
                  choice          an obligation is satisfiable more than one way
                  interactive     an interactive program must display a notice
                  advertising     an advertising clause
  usage-driven:   consumer-device provided in a User Product adds duties
                  network         offering it over a network adds duties
                  modification    changing the source adds duties
                  commercial      commercial distribution adds duties

A usage-driven mark has three states, because "not declared" is not the same
answer as "no". An undeclared condition is weighed on the safe side and said to
be undeclared -- the same way stage 8 surfaces a condition it cannot evaluate.

**An organisation's own reading** of a particular license goes in its local
policy, never in what is shipped. The distribution carries one default table of
what counts as binding a component in, and no per-license list beside it. Where
an organisation has read a license's own wording and concluded otherwise, the
orchestrator hands that over as `--license-policy`, and the result says the
organisation decided it, quoting the clause the organisation read.

CLI (for checking one id or expression by hand):
  license_tier.py --obligation-db DIR [--categories categories.json]
      [--license-policy licenses.json]
      [--usage user-product=true] [--usage coupling=static-link] EXPRESSION

Standard library only; reads only.
"""
import argparse
import functools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scope_usage  # noqa: E402

MUST = ("YOU MUST", "YOU MUST NOT")
# The one "you must not" that points at why two licenses do not go together --
# shown beside an incompatibility verdict, never used to derive one.
RESTRICT_ATOM = "Restrict Granted rights"
# The two top-level fields whose own wording says what a license does to a work
# that carries it, and what it does to whoever asserts a patent. They are the
# only place in the pinned data where the licenses speak about a consequence
# rather than about a duty, which is why they are carried verbatim to the
# assessment gate instead of being read as a flag and dropped.
CLAUSE_FIELDS = ("COPYLEFT CLAUSE", "PATENT HINTS")
# The one wording in the obligation data that narrows a copyleft's reach (LGPL).
# "Of Combined work" and "Of Library AND Linked work" widen it -- they are the
# GPL-style "the whole thing" -- so they must not be read as narrowing.
SCOPE_QUALIFIERS = ("Of the Library",)
# The database writes its USE CASE keys in three shapes, and matching them by
# equality reads only one (checking the pinned data against a published list
# of copyleft families shows the other two):
#
#   (a) alternatives joined with OR -- many of the pinned licenses; most of
#       those carry "Source code delivery OR Binary delivery", MIT and ISC among
#       them;
#   (b) a delivery qualified with "Of ..." -- "Binary delivery Of Combined work",
#       or LGPL's "Of Linked work With Header files Of Library Included In
#       Linked work";
#   (c) wording that varies between entries -- "Network services" where AGPL has
#       "Network service", "Work Delivery" where every other key lower-cases the
#       noun, "Combined work delivery" with the qualifier ahead of the noun.
#
# (a) and (b) are the data's own syntax: OR is its operator and "Of" its
# qualifier, so splitting on them reads what is written. (c) is a reading, and
# a reading needs its ground stated -- so each alias, where it is applied,
# carries the clause OSADL quotes on that very line of the license being read,
# and every consumer shows the two together rather than presenting the
# substitution as a fact of its own. The clause is read at run time from the
# quoted checklist copy the run fetched (`alias_ground`), never kept here.
# `seen_in` names the license the alias was first written for.
SCENE_ALIASES = {
    "Network services": {
        "read_as": "Network service",
        "seen_in": "OSL-3.0",
    },
    "Work Delivery": {
        "read_as": "Any delivery",
        "seen_in": "MirOS",
    },
    "Combined work delivery": {
        "read_as": "Any delivery Of Combined work",
        "seen_in": "Sleepycat",
    },
}
# What each scene needs from the run's declaration before it fires. "Any
# delivery" is how a license whose own wording does not split source from binary
# arrives (MirOS's single scene covers any kind of work and any dealing with it),
# so it fires on any hand-over. Font and image deliveries fire the same way: nothing in the
# scope declaration says which kinds of material this run provides, and an
# undeclared item is weighed as firing, not as absent.
SCENE_TRIGGERS = {
    "Source code delivery": "source",
    "Binary delivery": "binary",
    "Any delivery": "any",
    "Font delivery": "any",
    "Image delivery": "any",
    "Network service": "network",
}
# Qualifiers that tie a scene to how this run binds the component in. All of
# them say the same thing here -- the scene waits for an actual combination --
# so they share one test rather than each carrying its own.
COMBINING_QUALIFIERS = ("Combined work", "Combined library", "Linked work")
# ScanCode's own split (licensedcode/models.py: FOSS_CATEGORIES /
# OTHER_CATEGORIES). Kept verbatim so a category this tool has not seen arrives as an
# unknown -- which fails closed -- instead of quietly counting as either.
OPEN_SOURCE_CATEGORIES = {
    "Copyleft", "Copyleft Limited", "Permissive", "Public Domain",
    "Patent License", "CLA",
}
NON_OPEN_SOURCE_CATEGORIES = {
    "Commercial", "Non-Commercial", "Proprietary Free", "Free Restricted",
    "Source-available", "Unstated License",
}
# The categories that make a *generic* key -- one whose rule names a
# family rather than a license -- worth a second look. Stage 5 interpretation
# holds such a key as a marker instead of concluding it, and the conclusion
# gate puts a row carrying one ahead of a plain unresolved marker in the same
# band. This is deliberately not NON_OPEN_SOURCE_CATEGORIES: "Unstated License"
# sits in that set and is the plain unknown case, which every held marker
# carries, so it would separate nothing.
CAUTION_FAMILY_CATEGORIES = {"Commercial", "Proprietary Free", "Copyleft"}
REACH_ORDER = {
    "network": 10,
    "not-open-source": 13,
    "unidentified": 15,
    "work": 20,
    "library": 30,
    "file": 35,
    "notice": 45,
    "none": 50,
}
# The five burdens, heaviest first: what this run must actually do. Two bands
# that are not burdens rank with the top, because an unreadable or non-open
# license is not a small exposure, it is an unmeasured one.
BURDEN_ORDER = {
    "whole-product": 10,
    "not-open-source": 13,
    "unidentified": 15,
    "own-source": 20,
    "oss-source": 30,
    "notices": 40,
    "none": 50,
}
BURDEN_SAYS = {
    "whole-product": "on top of the source the license asks for, the Installation "
                     "Information needed to install a modified version on a User "
                     "Product, or a source offer to users who interact with it "
                     "over a network",
    "not-open-source": "the scanner does not classify this as open source, so "
                       "whether it may be provided at all comes before how far a "
                       "duty reaches",
    "unidentified": "no obligation checklist can be read for this license -- "
                    "which license it is is not settled, or the obligation data "
                    "has no entry for it -- so the obligations cannot be read at "
                    "all",
    "own-source": "the organisation's own proprietary source falls under the duty, or has to be "
                  "provided in a form the recipient can relink",
    "oss-source": "only this component's own source has to be offered",
    # Not a list of what to do: under one rung sit licenses that ask for the
    # notices and the license text, and licenses that, for a binary, ask only
    # not to misrepresent the authors (Zlib). The terms themselves are the
    # obligation data's, read for this run's use at the assessment.
    "notices": "no source has to be provided; the license's other terms, as "
               "the obligation data lists them, still apply",
    "none": "by this run's declaration, no obligation in the obligation data "
            "applies",
}
# The same rung where the person answered that no copies are distributed. The
# obligations are left out by that answer, not by the license, so the sentence
# names the answer; the obligation screen says it in the same words, with how
# many were left out.
NOT_DISTRIBUTED_SAYS = ("by your answers, no copies are distributed, so the "
                        "obligations that come with distribution are not listed")
# Couplings this tool's default counts as binding the component into the
# organisation's own work. A mere aggregation (providing side by side) or a call
# across a process boundary is not counted. The primary source attaches
# conditions to that line (the call has to be a plain one, and each side has to be able to
# stand on its own in practice), and those conditions are carried in
# NOT_COMBINING_ASSUMES below.
#
# That line is drawn on one of two inputs the source names (the
# mere-aggregation entry below): how the parts communicate, and what kind of
# information they exchange. A run declares the mechanism; nothing here
# observes the semantics, and the source gives no test
# for it -- only adjectives about how close and how complex the exchange is.
# So the default reads the half it has and says so, rather than defining the
# missing half or asking the user a question the primary source leaves
# undefined (state the axis you did not read; do not draw the line).
COMBINING_COUPLINGS = {"dynamic-link", "static-link", "source-integration"}
# The one default above is every license's default, and the distribution holds no
# per-license list beside it: reading a particular license's own wording as
# reaching (or not reaching) a process call is an application of that wording,
# not the wording itself. An organisation that has made that reading
# states it in its local policy; the orchestrator projects the result into the
# shape below and hands it over, so this script never learns local-policy's own
# format (the same arrangement as the fetch allow-list).
#
#   {"<license id>": {"combining_couplings": ["process-call", ...],
#                     "organisation_says": "...",     # the organisation's own words
#                     "clause_quote": "...",          # the license text, verbatim
#                     "clause_source": "..."}}        # where that text is from
#
# The organisation's sentence and the quoted clause stay in separate fields, so
# a reader can see which is the text and which is the reading of it.
POLICY_FIELDS = ("organisation_says", "clause_quote", "clause_source")
# Said only where reading the mechanism alone is what dropped a work-level duty
# off the organisation's own source -- elsewhere it would be noise the reader
# has to skip.
# Each entry points at the source entry it rests on rather than quoting it, so
# the reader opens the source.
NOT_COMBINING_ASSUMES = {
    "process-call": {
        "assumes": "the other program is only started and handed its input, "
                   "with no close, ongoing exchange between the two",
        "source": "GNU GPL FAQ, entry #GPLPlugins "
                  "(https://www.gnu.org/licenses/gpl-faq.html#GPLPlugins)",
    },
    "mere-aggregation": {
        "assumes": "the two are only provided side by side, and do not pass "
                   "each other their internal data",
        "source": "GNU GPL FAQ, entry #MereAggregation "
                  "(https://www.gnu.org/licenses/gpl-faq.html#MereAggregation)",
    },
}
NOT_OBSERVED = ("this tool reads how the parts talk to each other, which the "
                "run declares; it does not read the semantics -- what they say "
                "-- which nothing here observes")

# A mark's `condition` is the obligation DB's own wording, matched on prefix.
# `declaration` names the scope usage field that turns a usage-driven mark on;
# license-borne marks have none. `weight` orders marks within one reach in this
# tool's default order. No local-policy setting reads these weights: the order
# gate items and the ranking table use them as they stand here.
MARKS = {
    "consumer-device": {
        "condition": "User product", "declaration": "user-product", "weight": 10,
        "says": "shipping this in a User Product (as GPLv3 section 6 defines "
                "the term: broadly, a product for consumers or for the home) "
                "adds a duty: the Installation Information needed to install "
                "and run a modified version",
    },
    "network": {
        "condition": None, "declaration": "network-service", "weight": 12,
        "says": "offering it over a network adds duties of its own: the "
                "license has a network-service use case",
    },
    "patent": {
        "condition": None, "declaration": None, "weight": 20,
        # Three parts on purpose, because this mark must not ask the
        # reader for a judgement. What patents one's own company holds is, in a
        # large organisation, something only its legal function knows and does
        # not volunteer -- so "your own patents are in play" puts a decision to
        # someone with none of the material. Instead: the fact this license's
        # data carries; what such licenses do in general, said as a generality
        # rather than as a claim about this one; and where to take it.
        "says": "the obligation data marks this license as speaking about patents",
        "general": "licenses that speak about patents sometimes grant them "
                   "royalty-free, and sometimes end the license for whoever "
                   "asserts one; that is what such licenses do in general, not "
                   "a statement about this one",
        "takes_you_to": "read the license text, and take it to whoever handles "
                        "patents in your organisation. This tool judges neither "
                        "the grant nor the termination, and freedom to operate "
                        "against third-party patents is outside its scope "
                        "entirely.",
    },
    "choice": {
        "condition": None, "declaration": None, "weight": 30,
        "says": "at least one obligation can be satisfied more than one way, so "
                "nothing is settled until the way is chosen",
    },
    "modification": {
        "condition": "Software modification", "declaration": "modified", "weight": 40,
        "says": "changing the source adds duties this run would not otherwise carry",
    },
    "source-term": {
        "condition": None, "declaration": None, "weight": 14,
        "attributes": ("Duration At least 3 years", "Duration 3 years",
                       "Duration As long as product is supported"),
        "says": "the source has to stay available for a term the obligation "
                "data states (a number of years, or as long as the product is "
                "supported)",
    },
    "no-charge": {
        "condition": None, "declaration": None, "weight": 16,
        "attributes": ("No charge",),
        "says": "the obligation data qualifies the source hand-over with "
                "\"No charge\"",
    },
    "toolchain": {
        "condition": None, "declaration": None, "weight": 18,
        "attributes": ("Including Tool chain information",),
        "says": "what has to be handed over includes the build toolchain's own "
                "information, not just the source",
    },
    "relinkable": {
        "condition": None, "declaration": None, "weight": 22,
        "attributes": ("Uncombined",),
        "says": "the work has to be handed over in a form the recipient can "
                "relink against a different version of the library",
    },
    "commercial": {
        "condition": "Commercial distribution", "declaration": None, "weight": 50,
        "says": "distributing commercially adds duties",
    },
    "interactive": {
        "condition": "Interactive", "declaration": None, "weight": 60,
        "says": "an interactive program has to display a notice",
    },
    "advertising": {
        "condition": "Advertisement", "declaration": None, "weight": 70,
        "says": "an advertising clause applies to how what you provide is promoted",
    },
}
MARK_ORDER = [name for name, _ in sorted(MARKS.items(), key=lambda kv: kv[1]["weight"])]


def name_of(key):
    """The name part of an OSLOC key ("Provide Source code | <quote>")."""
    return key.split(" | ")[0].strip()


def split_top(expr, operator):
    """Split a license expression on a top-level operator (parens respected)."""
    parts, depth, token = [], 0, []
    for word in (expr or "").replace("(", " ( ").replace(")", " ) ").split():
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
        if word == operator and depth == 0:
            parts.append(" ".join(token))
            token = []
        else:
            token.append(word)
    parts.append(" ".join(token))
    return [p.replace("( ", "(").replace(" )", ")").strip() for p in parts if p.strip()]


def scenes_of_key(key):
    """One USE CASE key, as the scenes it names.

    Returns (scenes, unread). A scene is {"base", "combining", "alias",
    "written"}, one per OR alternative, `alias` holding the substitution record
    where one was applied. `unread` holds alternatives this cannot place --
    callers stop on those rather than firing nothing, because a key that reads
    as no scene at all is indistinguishable from a license that asks nothing.
    """
    scenes, unread = [], []
    for alternative in split_top(name_of(key), "OR"):
        alias = SCENE_ALIASES.get(alternative)
        written = alias["read_as"] if alias else alternative
        base, _, qualifier = written.partition(" Of ")
        base = base.strip()
        if base not in SCENE_TRIGGERS:
            unread.append(alternative)
        elif qualifier and not any(q in qualifier
                                   for q in COMBINING_QUALIFIERS):
            unread.append(alternative)
        else:
            scenes.append({"base": base, "combining": bool(qualifier),
                           "alias": alias, "written": alternative})
    return scenes, unread


is_unknown = scope_usage.is_unknown


def combines(usage, couplings=COMBINING_COUPLINGS):
    """Whether this run binds the component into work of its own.

    Silence and an explicit "unknown-..." are weighed the same way -- as
    binding. The canon takes the heavier reading of anything a run has not
    settled, and scope's "unknown-" values are a person recording
    that they do not know, which is not a "no". Read in one place so
    the burden and the obligations cannot answer it differently.
    """
    coupling = scope_usage.value_of(usage, "coupling")
    if not coupling or str(coupling).startswith("unknown-"):
        return True
    return coupling in couplings


def statically_bound(usage):
    """Whether this tool's default counts the linking work's own object code as
    affected by the library's terms.

    By this default only a static link does that, so an LGPL component read as
    library-scoped still lands on the organisation's own source there. Silence and "unknown-..." are weighed
    as the static case for the same reason as `combines`: the run has not
    settled it, so the heavier reading stands.
    """
    coupling = scope_usage.value_of(usage, "coupling")
    if not coupling or str(coupling).startswith("unknown-"):
        return True
    return coupling == "static-link"


def scene_fires(scene, usage, dist_form, couplings=COMBINING_COUPLINGS):
    """Whether one scene fires under this run's declaration.

    The network scene is read from the declared ``network-service`` alone. Every
    other scene is a delivery, and a run whose declaration says no copies are
    distributed (``distribution: none``) does not fire it. Whether copies are
    distributed is what the person answered at stage 1. A field the run left undeclared is weighed as
    firing, never as absent.
    """
    usage = usage or {}
    if scene["combining"]:
        if not combines(usage, couplings):
            return False
        if scope_usage.value_of(usage, "partner") == "standalone":
            return False
    trigger = SCENE_TRIGGERS[scene["base"]]
    if trigger == "network":
        return scope_usage.value_of(usage, "network-service") is not False
    if scope_usage.value_of(usage, "distribution") == "none":
        return False
    if trigger == "source":
        return dist_form in ("source", "source-and-binary", None)
    if trigger == "binary":
        return dist_form in ("binary", "source-and-binary", None)
    return True


def alias_ground(raw_text, written):
    """The clause the fetched quoted checklist gives on a USE CASE line.

    ``raw_text`` is the license's quoted checklist copy (``raw_checklist_of``),
    ``written`` the scene as the data spells it. Returns ``{"osadl_quote",
    "osadl_condition"}``: the first quoted sentence and the rest joined, each
    None when the copy was not kept or has no such line. Read at run time so
    the ground comes from the data this run fetched (see SCENE_ALIASES).
    """
    ground = {"osadl_quote": None, "osadl_condition": None}
    if raw_text is None:
        return ground
    field = "USE CASE"
    for line in raw_text.splitlines():
        if not line.startswith(field + " "):
            continue
        value, quotes, _ = parse_clause_line(line, field)
        if any(written == alt for alt in split_top(value, "OR")) or value == written:
            if quotes:
                ground["osadl_quote"] = quotes[0]
                ground["osadl_condition"] = " | ".join(quotes[1:]) or None
            break
    return ground


def firing_scenes(body, usage, dist_form=None, couplings=COMBINING_COUPLINGS,
                  raw_text=None):
    """This license's USE CASE keys, split by whether this run fires them.

    One place reads the keys, so the burden (here) and the obligations (stage 8)
    cannot drift apart.
    `unread` is the fail-closed channel: anything in it means the data holds a
    shape this does not know, and the caller stops. ``raw_text`` is the
    license's quoted checklist copy; where it is given, each applied alias
    carries the clause quoted on its line (``alias_ground``).
    """
    fired, dormant, unread, aliases, named = [], [], [], [], set()
    for key in (body.get("USE CASE") or {}):
        scenes, bad = scenes_of_key(key)
        unread.extend({"key": name_of(key), "alternative": alt} for alt in bad)
        for scene in scenes:
            named.add(scene["base"])
            if scene["alias"]:
                record = dict(scene["alias"], written=scene["written"])
                if raw_text is not None:
                    record.update(alias_ground(raw_text, scene["written"]))
                aliases.append(record)
        target = fired if any(scene_fires(s, usage, dist_form, couplings)
                              for s in scenes) else dormant
        target.append(key)
    return {"fired": fired, "dormant": dormant, "unread": unread,
            "normalized": aliases, "scenes": sorted(named)}


def decompose(expr):
    """The individual licenses in an expression (AND and OR alike).

    Both operators matter here, unlike in assessment: an unresolved OR still has
    to be weighed, and it is weighed by its heaviest branch.
    """
    out = []
    for part in split_top(expr, "AND"):
        for piece in split_top(part, "OR"):
            while piece.startswith("(") and piece.endswith(")"):
                piece = piece[1:-1].strip()
            # A WITH group is weighed by its base license: the exception is the
            # thing that loosens it, and it has no checklist of its own.
            base = piece.split(" WITH ")[0].strip()
            if base and base not in out:
                out.append(base)
    return out


def load_categories(path):
    """The SPDX id -> category table, or {} when no table was given.

    Absent, every judgement falls back to the obligation DB alone, and the
    reaches it cannot separate collapse the safe way (file and library both
    read as work).
    """
    if not path:
        return {}
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return doc.get("licenses") or {}


def checklist_of(lic, db_dir):
    path = Path(db_dir) / f"{lic}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get(lic, {})


def atoms_under(body, keys):
    """Every obligation atom under the named structural keys, at any depth."""
    out = []

    def walk(node):
        if not isinstance(node, dict):
            return
        for raw, sub in node.items():
            if name_of(raw) in keys:
                for atom in (sub or {}):
                    out.append(name_of(atom))
                    walk(sub[atom])
                continue
            walk(sub)

    walk(body.get("USE CASE") or {})
    return out


def atoms_of(body):
    """Every obligation atom in a checklist, at any depth."""
    return atoms_under(body, MUST)


def scope_qualifiers_of(lic, db_dir):
    """The obligation atoms whose wording narrows this license's reach.

    The reach itself reads this as a yes/no (`db_scoped` in `reach_of_license`).
    The gate needs the wording, and needs the empty answer just as much: a
    license whose data narrows nothing and a license nobody looked at both leave
    the screen with no line about scope, and a reader cannot tell them apart. So
    this returns the matched atoms, verbatim and sorted, and an empty list is a
    value the block prints rather than a line it omits.

    Verbatim because it is the licenses' own wording: translating it would put a
    reading of the license into the shipped tool. Few pinned licenses carry
    one -- the LGPL family; MPL-2.0, GPL-2.0-only,
    Apache-2.0 and Zlib carry none, which is the split that makes the empty answer
    worth saying.
    """
    body = checklist_of(lic, db_dir)
    if body is None:
        return None
    found = {atom for atom in atoms_of(body)
             for qualifier in SCOPE_QUALIFIERS if qualifier in atom}
    return sorted(found)


def restriction_material(lic, db_dir):
    """The obligation-data fact that belongs beside an incompatibility verdict.

    It is placed *beside* the verdict and never joined to it. The two are
    separate facts from separate sources, and writing "A, therefore B" would make
    the inference this tool's. It does not hold in reverse either: more of the
    pinned licenses carry this than refuse Apache-2.0, so it points
    at a reason without deriving the verdict. Whether two licenses are compatible
    keeps coming from the OSADL matrix alone.
    """
    body = checklist_of(lic, db_dir)
    if body is None or RESTRICT_ATOM not in atoms_under(body, ("YOU MUST NOT",)):
        return None
    return {
        "license": lic,
        "atom": RESTRICT_ATOM,
        "says": "this license's obligation data forbids placing further limits "
                "on the rights the license grants",
        "source": "OSADL obligation checklist (YOU MUST NOT)",
    }


def raw_checklist_of(lic, db_dir):
    """The quoted raw checklist copy of one license, and where it sits.

    Two copies of every pinned license are kept: the site's own JSON,
    which every transform reads, and this one -- the same checklist with the
    sentence of license text each line came from. **The JSON drops those
    quotes**, which is the whole reason the second copy is taken, so anything
    that has to show a license's own words reads this file. Returns
    ``(text, path)`` with ``text`` None when the copy was not kept.
    """
    path = Path(db_dir) / "licenses" / f"{lic}.txt"
    if not path.is_file():
        return None, path
    return path.read_text(encoding="utf-8"), path


def parse_clause_line(line, field):
    """One top-level clause line -> ``(value, quotes, note)``.

    The data writes it as ``FIELD Value | quote | quote || Title : body``:
    ``|`` separates the license's own sentences and ``||`` introduces OSADL's
    own annotation. All three come back as they are -- not translated, not
    folded, not shortened -- because they are the primary source's words
    (the primary source's verbatim text is shown untranslated).
    """
    body = line[len(field):].strip()
    if "||" in body:
        head, note = body.split("||", 1)
    else:
        head, note = body, None
    parts = [part.strip() for part in head.split("|")]
    value = parts[0] if parts else ""
    return value, [part for part in parts[1:] if part], (note.strip() if note else None)


def clause_material(lic, db_dir):
    """What the pinned data's own words say one license does, verbatim.

    Two of the six top-level fields speak about a **consequence** rather than a
    duty: `COPYLEFT CLAUSE` says what carrying this license does to the work it
    sits in, and `PATENT HINTS` says what becomes of the grant when somebody
    asserts a patent. Everywhere else in this file they are read as flags and
    the sentences are dropped, which leaves the assessment gate with a mark and
    no words -- and words a screen does not have get recalled from somewhere
    else. So they are carried whole to the gate instead.

    Returns ``{"license", "source", "quotes_readable", "fields"}``. **Every
    field in ``CLAUSE_FIELDS`` is in ``fields`` whether or not this license has
    it**, so "this license has no such clause" and "this field was not looked
    at" stay apart on screen rather than both reading as silence.
    """
    body = checklist_of(lic, db_dir) or {}
    text, path = raw_checklist_of(lic, db_dir)
    fields = {}
    for field in CLAUSE_FIELDS:
        value = body.get(field)
        entry = {"present": value is not None, "value": value,
                 "quotes": [], "note": None}
        if text is not None and value is not None:
            for line in text.splitlines():
                # Top level only: the nested lines are indented with tabs, and
                # a field name never opens one of them.
                if line.startswith(field + " "):
                    _, entry["quotes"], entry["note"] = parse_clause_line(line, field)
                    break
        fields[field] = entry
    # Absolute: the gate prints this so the reader can open the original, and a
    # path relative to whatever directory the tool ran in opens nothing
    # (a block carries its source).
    return {"license": lic, "source": str(path.resolve()),
            "quotes_readable": text is not None, "fields": fields}


def copyleft_clause_said(clause):
    """How the copyleft field reads, for a line that reports a disagreement.

    Three answers, not two. Absent; `Yes`; and `Questionable`, which is OSADL
    saying the clause is there and its reach is not settled (MS-PL and OpenSSL,
    for example). Saying "carries no copyleft clause" for the third would report
    the wrong fact.
    """
    if clause is None:
        return "the obligation DB carries no copyleft clause"
    if clause == "Yes":
        return "the obligation DB carries a copyleft clause"
    return f"the obligation DB carries a copyleft clause it marks {clause}"


def combining_couplings_for(lic, policy):
    """Which couplings bind this component into the organisation's own work,
    and any overlay.

    Returns (set, overlay-or-None). Absent an overlay this is the one default
    table every license gets; an organisation's local policy can replace it for a
    named license, and the fact that it did is carried out with the answer so the
    screen can say who decided.
    """
    entry = ((policy or {}).get(lic) or {})
    couplings = entry.get("combining_couplings")
    if not couplings:
        return COMBINING_COUPLINGS, None
    return set(couplings), entry


def load_policy(path):
    """The per-license overlay the orchestrator projected out of local-policy."""
    if not path:
        return {}
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return doc.get("licenses") or {}


def conditions_of(body):
    """Every condition name a checklist branches on (IF / EXCEPT IF / ...)."""
    out = set()

    def walk(node):
        if not isinstance(node, dict):
            return
        for raw, sub in node.items():
            if name_of(raw).endswith("IF"):
                for cond in (sub or {}):
                    cond_name = name_of(cond)
                    # OSLOC numbers alternative branches; the condition is a level down.
                    if cond_name.isdigit():
                        out.update(name_of(inner) for inner in (sub[cond] or {}))
                    else:
                        out.add(cond_name)
            walk(sub)

    walk(body.get("USE CASE") or {})
    return out


def attributes_of(body):
    """Every ATTRIBUTE name in a checklist, at any depth.

    An attribute says *how* an act must be carried out -- for a term, at no
    charge, machine-readable -- and that is often where the real work is.
    """
    out = set()

    def walk(node):
        if not isinstance(node, dict):
            return
        for raw, sub in node.items():
            if name_of(raw) == "ATTRIBUTE":
                out.update(name_of(a) for a in (sub or {}))
            walk(sub)

    walk(body.get("USE CASE") or {})
    return out


def has_elective(body):
    """Does any obligation offer a choice of ways to satisfy it (EITHER)?"""
    found = []

    def walk(node):
        if not isinstance(node, dict) or found:
            return
        for raw, sub in node.items():
            if name_of(raw) == "EITHER":
                found.append(True)
                return
            walk(sub)

    walk(body.get("USE CASE") or {})
    return bool(found)


@functools.lru_cache(maxsize=None)
def _assessment():
    """Stage 8's transform, imported on first use.

    The network scene's duties are read by stage 8's own walk rather than by a
    second reading here: which IF branches fire under the declaration
    (`evaluate_condition`, three-valued for `modified`), and which action each
    obligation is given (the atom table in the assessment skill's references/).
    Two readings could disagree: use-case keys read by equality in one place
    and split in the other would have stage 7 put a source offer for an
    unmodified AGPL component at the top of its list while stage 8 raises no
    such duty. Imported lazily
    because only a run that offers something over a network needs it, and
    importing it reads the mapping tables. The orchestrator's run-up check of
    the atom table reaches into the assessment skill the same way.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                           / "utadoli-assessment" / "scripts"))
    import transform_assessment  # noqa: E402
    return transform_assessment


# Where stage 8 sends an action whose obligation hands over the source. Read
# from stage 8's own vocabulary table, so the three source actions
# (provide-source, provide-installation-information, disclose-on-network-use)
# are not listed a second time here.
SOURCE_MATERIALIZED_IN = "source-or-offer"


def network_duties(lic, body, usage):
    """What this license's network-service scene fires for this run.

    Every USE CASE key one of whose scenes is the network service is walked by
    stage 8's own `collect_obligations`, so a condition under the scene is
    answered the way stage 8 answers it: a declared yes fires, a declared no
    removes (and is kept in `removed`, so the no can be said), and an
    "unknown-" value reads as the condition holding. A condition with no
    declared input fires nothing here -- AFL-3.0's source duty under
    `Modified work Under Original license` is the case. Stage 8 records such an
    obligation with status conditional, and this ranking leaves those rows out:
    what weighs a license here is what the declaration makes it ask.
    The `File "NOTICE"` condition is answered from the materials at stage 8 and
    is not answerable here; no network scene in the pinned data carries it.

    Returns {"fired", "source", "removed"}: the obligations that fire, the
    ones among them whose action hands over the source, and the conditions the
    declaration answered no with what sat under them.
    """
    ta = _assessment()
    fired, notices, choices, removed = [], [], [], []
    for key, sub in (body.get("USE CASE") or {}).items():
        scenes, _ = scenes_of_key(key)
        if not any(scene["base"] == "Network service" for scene in scenes):
            continue
        uc_name = name_of(key)
        ta.collect_obligations(sub or {}, lic, uc_name, None,
                               f"osloc:{lic}#{uc_name}", usage, None,
                               fired, notices, choices, removed)
    fired = [ob for ob in fired if ob.get("status") != "conditional"]
    source = [ob for ob in fired
              if ta.ACTION_MATERIALIZED_IN.get(ob["action"]) == SOURCE_MATERIALIZED_IN]
    removed_source = [entry for entry in removed
                      if any(ta.ACTION_MATERIALIZED_IN.get(action) == SOURCE_MATERIALIZED_IN
                             for action in entry["actions"])]
    return {"fired": fired, "source": source, "removed": removed,
            "removed_source": removed_source}


def network_condition_said(condition, usage):
    """Why a condition the network scene's source duty sits under held."""
    if condition is None:
        return None
    if condition.split(" / ")[-1].startswith("Software modification"):
        declared = scope_usage.value_of(usage, "modified")
        if is_unknown(declared):
            return (f"this run declares modified as {declared} (not known), so "
                    "this tool's default takes the heavier reading: read as "
                    "modified")
        return "this run declares that it modified the source"
    return f"the duty sits under '{condition}', which this run's declaration answers yes"


def reach_of_license(lic, db_dir, categories, usage=None):
    """One license's reach, with what each source contributed.

    Returns {reach, sources, disagreement}. `disagreement` is None when the two
    sources agree (or when only one of them knows this license).
    """
    body = checklist_of(lic, db_dir)
    category = (categories.get(lic) or {}).get("category")
    sources = {"obligation_db": None, "scancode_category": category}

    if category in NON_OPEN_SOURCE_CATEGORIES:
        # Ahead of everything else, including "no checklist": whether this may
        # be distributed at all is a prior question to how far a duty reaches.
        return {"reach": "not-open-source", "sources": sources, "disagreement": None}
    if category is not None and category not in OPEN_SOURCE_CATEGORIES:
        # A category name neither list knows: treat it as unread, not as benign.
        return {"reach": "unidentified", "sources": sources,
                "disagreement": f"unknown scanner category {category!r}"}
    if body is None:
        return {"reach": "unidentified", "sources": sources, "disagreement": None}

    scenes = firing_scenes(body, usage)
    use_cases = set(scenes["scenes"])
    atoms = atoms_of(body)
    clause = body.get("COPYLEFT CLAUSE")
    # `Yes` and `Questionable` are two different answers. The second is OSADL
    # saying the clause is there and how far it reaches is not settled. Reading
    # it as "no clause" would drop both the fact and the doubt; reading it as `Yes`
    # would settle here, inside this tool, a question the source deliberately
    # left open. So the reach keeps being decided by `Yes` alone, the
    # third answer gets its own value, and the words OSADL wrote about why it is
    # questionable go to the gate.
    db_copyleft = clause == "Yes"
    db_scoped = any(q in atom for atom in atoms for q in SCOPE_QUALIFIERS)
    sources["obligation_db"] = ("copyleft-scoped" if db_copyleft and db_scoped
                                else "copyleft" if db_copyleft
                                else "copyleft-questionable" if clause
                                else "not-copyleft")

    network = None
    if "Network service" in use_cases:
        # The use case only fires when this run actually offers the software
        # over a network -- the same selection stage 8 makes. Undeclared is
        # weighed as firing (safe side); an explicit false drops through to the
        # other use cases, which is why AGPL reads as an ordinary work-level
        # copyleft in a run that provides a device rather than a service.
        if scope_usage.value_of(usage, "network-service") is not False:
            # Firing the use case is not yet a duty: what sits under it is read
            # the way stage 8 reads it, IF branches included. The reach is
            # "network" only when that reading asks for the source -- AGPL-3.0
            # section 13 attaches its offer to a modified version, so an
            # unmodified AGPL component, and OSL-3.0 and AFL-3.0 (whose
            # network scenes carry no source duty stage 8 fires), drop through
            # to the reach their other use cases give.
            network = network_duties(lic, body, usage)
            if network["source"]:
                return {"reach": "network", "sources": sources, "disagreement": None,
                        "unread": scenes["unread"],
                        "normalized": scenes["normalized"], "network": network}

    disagreement = None
    if category == "Copyleft":
        reach = "work"
        if not db_copyleft:
            disagreement = ("the scanner reads this as copyleft; "
                            f"{copyleft_clause_said(clause)} -- taken as copyleft")
    elif category == "Copyleft Limited":
        reach = "library" if db_scoped else "file"
        if not db_copyleft:
            disagreement = ("the scanner reads this as limited copyleft; "
                            f"{copyleft_clause_said(clause)} -- taken as copyleft")
    elif db_copyleft:
        # The scanner says permissive (or knows nothing) while the obligation
        # data carries a copyleft clause: no limit can be read, so take the
        # widest reading.
        reach = "library" if db_scoped else "work"
        if category is not None:
            disagreement = (f"the scanner reads this as {category.lower()}; the "
                            "obligation DB carries a copyleft clause -- taken as copyleft")
    elif clause:
        # A clause the data marks `Questionable`, and a scanner that does not
        # read this as copyleft. **Neither source settles it**, so the reach
        # stays what the atoms give and the doubt is reported instead of being
        # decided here: escalating would put this tool's answer where OSADL
        # declined to give one, and dropping it would hide that the field is
        # there at all.
        reach = "notice" if atoms else "none"
        seen = (f"; the scanner reads this as {category.lower()}"
                if category is not None else "")
        disagreement = (f"{copyleft_clause_said(clause)}{seen} -- neither source "
                        "settles how far it reaches; the reach is left at what "
                        "the obligations themselves ask for")
    elif not atoms:
        reach = "none"
    else:
        reach = "notice"
    return {"reach": reach, "sources": sources, "disagreement": disagreement,
            "unread": scenes["unread"], "normalized": scenes["normalized"],
            "network": network}


def marks_of_license(lic, db_dir, categories, usage):
    """The marks one license carries, in the default order.

    A usage-driven mark is three-valued: fires (the run declared it), quiet (the
    run declared it away), or undeclared (nobody has said). Undeclared is
    reported rather than assumed, the same way stage 8 surfaces a condition it
    cannot evaluate.
    """
    body = checklist_of(lic, db_dir)
    if body is None:
        return []
    conditions = conditions_of(body)
    attributes = attributes_of(body)
    out = []
    for name in MARK_ORDER:
        spec = MARKS[name]
        if spec.get("attributes"):
            present = any(a in attributes for a in spec["attributes"])
        elif name == "patent":
            present = body.get("PATENT HINTS") == "Yes"
        elif name == "choice":
            present = has_elective(body)
        elif name == "network":
            # Read through the same splitter as the burden: OSL-3.0 writes the
            # scene in the plural and AFL-3.0 buries it in an OR, so matching
            # the key by equality would raise this mark on the AGPL rows alone.
            present = "Network service" in firing_scenes(body, usage)["scenes"]
        else:
            present = any(c.startswith(spec["condition"]) for c in conditions)
        if not present:
            continue
        declaration = spec["declaration"]
        if declaration is None:
            state = "fires"
        else:
            declared = scope_usage.value_of(usage, declaration)
            state = ("fires" if declared is True
                     else "quiet" if declared is False else "undeclared")
        entry = {
            "mark": name,
            "state": state,
            "declaration": declaration,
            "says": spec["says"] if state == "fires" else
                    (f"the license branches on this, and this run declares "
                     f"{declaration} false" if state == "quiet" else
                     f"the license branches on this, and this run does not declare "
                     f"{declaration}"),
        }
        # A mark that needs more than one line carries the rest in its own
        # fields, so the one-line reason stays one line and the gate can read
        # the remainder out beneath it (the patent mark's three parts).
        if state == "fires":
            for extra in ("general", "takes_you_to"):
                if spec.get(extra):
                    entry[extra] = spec[extra]
        out.append(entry)
    return out


def burden_of_license(lic, db_dir, categories, usage, policy=None):
    """What this run would have to do for one license, and why.

    `decided_by` lists the inputs that actually settled it, so a gate can show
    the reasoning rather than the verdict alone, and an auditor can rebuild it.
    An undeclared usage field is weighed on the heavy side and named as
    undeclared: silence is not a "no".
    """
    usage = usage or {}
    judged = reach_of_license(lic, db_dir, categories, usage)
    reach = judged["reach"]
    out = {"reach": reach, "sources": judged["sources"],
           "disagreement": judged["disagreement"], "decided_by": [],
           "assumptions": [], "policy": []}
    if reach in ("not-open-source", "unidentified"):
        return {**out, "burden": reach,
                "decided_by": ["the license could not be read as an open-source "
                               "component with a checklist"]}

    network = judged.get("network")
    if reach == "network":
        # The network-service use case fires whether or not copies are
        # distributed (scene_fires). What sits under the use case is read the way
        # stage 8 reads it (network_duties), so section 13's condition on
        # modifying the program is answered from the declared `modified`, an "unknown-" value
        # reading as modified. The reach is "network" only when that reading
        # asks for the source.
        said = []
        for ob in network["source"]:
            line = network_condition_said(ob["condition"], usage)
            if line and line not in said:
                said.append(line)
        return {**out, "burden": "whole-product",
                "decided_by": ["this run offers the software over a network, and "
                               "the license's network-service use case asks for "
                               "the source to be offered to its users"] + said}
    result = _burden_off_network(lic, db_dir, usage, policy, reach, out)
    if network is None:
        return result
    # The network scene fired and asks for no source. Whatever it does ask for
    # still has to be done whether or not copies are distributed, so a run that
    # distributes none does not fall to `none` while the scene carries
    # notices (OSL-3.0, AFL-3.0). A source duty the declaration removed is said
    # out loud: a lighter row with no reason reads as the license asking less.
    reasons = list(result["decided_by"])
    for entry in network["removed_source"]:
        reasons.append(f"the license's network-service use case asks for the "
                       f"source under '{entry['condition']}', and this run's "
                       f"{entry['declared_from']} answers no")
    if network["fired"] and BURDEN_ORDER[result["burden"]] > BURDEN_ORDER["notices"]:
        return {**result, "burden": "notices",
                "decided_by": ["this run offers the software over a network, and "
                               "the license's network-service use case fires "
                               "obligations, none of them to provide the source"]
                              + [r for r in reasons if r.startswith("the license's")]}
    return {**result, "decided_by": reasons}


def _burden_off_network(lic, db_dir, usage, policy, reach, out):
    """The burden from everything but a network scene that asks for the source.

    Split out of `burden_of_license` so the network scene's floor is applied
    to one answer, after the ladder below has given it.
    """
    body = checklist_of(lic, db_dir) or {}
    conditions = conditions_of(body)

    if scope_usage.value_of(usage, "distribution") == "none":
        # The person answered that no copies are distributed, so no use case
        # that comes with distribution fires (scene_fires).
        return {**out, "burden": "none",
                "decided_by": ["this run's declaration says that no copies are "
                               "distributed, so the use cases that come with "
                               "distribution do not fire"]}
    if any(c.startswith("User product") for c in conditions):
        declared = scope_usage.value_of(usage, "user-product")
        if declared is not False:
            said = ("this run declares that it ships in a User Product"
                    if declared is True else
                    f"this run declares user-product as {declared} (not known), "
                    "so this tool's default takes the heavier reading: read as "
                    "provided in a User Product"
                    if is_unknown(declared) else
                    "this run has not declared whether it is provided in a User "
                    "Product, so this tool's default takes the heavier reading: "
                    "read as provided in a User Product")
            return {**out, "burden": "whole-product",
                    "decided_by": [said, "the license branches on 'IF User product'"]}

    coupling = scope_usage.value_of(usage, "coupling")
    partner = scope_usage.value_of(usage, "partner")
    couplings, overlay = combining_couplings_for(lic, policy)
    combining = combines(usage, couplings)
    if overlay and coupling and (coupling in COMBINING_COUPLINGS) != combining:
        # Said only where the overlay actually changed the answer. The reader has
        # to be able to tell an organisation's reading from the tool's default,
        # so the organisation's own sentence and the clause it read are carried
        # separately, and the entry names local-policy as what decided it.
        out["policy"].append({
            "license": lic,
            "effect": (f"this organisation's policy treats {coupling} as binding "
                       "this component into the organisation's own work"
                       if combining else
                       f"this organisation's policy does not treat {coupling} as "
                       "binding this component into the organisation's own work"),
            "decided_by": "local-policy",
            **{field: overlay[field] for field in POLICY_FIELDS if overlay.get(field)},
        })
    # Silence and "unknown-..." are weighed as proprietary, the reading under
    # which the duty reaches the organisation's own source -- the same rule as
    # `combines` and `statically_bound` for the coupling.
    proprietary = (partner == "proprietary") if partner and not is_unknown(partner) else True
    coupling_said = (f"this run binds it in ({coupling})" if coupling
                     else "this run has not declared the coupling, so binding is assumed")
    partner_said = (f"this run declares the partner as {partner} (not known), "
                    "so proprietary is assumed" if is_unknown(partner)
                    else f"the partner is {partner}" if partner
                    else "this run has not declared the partner, so proprietary is assumed")

    if reach == "work" and combining and proprietary:
        return {**out, "burden": "own-source",
                "decided_by": ["the duty reaches the combined work",
                               coupling_said, partner_said]}
    if reach == "library" and proprietary and statically_bound(usage):
        return {**out, "burden": "own-source",
                "decided_by": ["the duty is limited to the library, and this "
                               "tool's default counts a static link as bringing "
                               "the linking work's own object code in",
                               coupling_said, partner_said]}
    if reach in ("work", "library", "file"):
        why = ["the duty stops at this component"]
        assumes = []
        if reach == "work" and not combining:
            why.append(f"nothing of the organisation's own is bound into it ({coupling})")
            # Only where the shipped default is what drew the line. Once an
            # organisation's policy governs this license, the premise behind the
            # answer is that policy, not the source's "simple" and "not intimate",
            # and saying otherwise would credit the wrong source.
            basis = None if overlay else NOT_COMBINING_ASSUMES.get(coupling)
            if basis:
                assumes.append({**basis, "not_observed": NOT_OBSERVED})
        elif reach == "work" and not proprietary:
            why.append(f"nothing proprietary is bound into it ({partner})")
        elif reach == "library":
            why.append(coupling_said)
        return {**out, "burden": "oss-source", "decided_by": why,
                "assumptions": assumes}
    if reach == "notice":
        return {**out, "burden": "notices",
                "decided_by": ["no reciprocity; the obligation data lists terms "
                               "other than providing the source"]}
    return {**out, "burden": "none", "decided_by": ["the checklist fires no obligation"]}


def classify(expr, db_dir, categories=None, usage=None, policy=None):
    """Classify a whole expression: its heaviest license decides.

    An id the obligation DB does not have makes the whole expression
    unidentified, because one unreadable term leaves the total unreadable. Marks
    are the union over the expression's licenses: a duty carried by any one of
    them is a duty of the whole.
    """
    categories = categories or {}
    licenses = decompose(expr)
    if not licenses:
        return {"burden": "unidentified", "weight": BURDEN_ORDER["unidentified"],
                "burden_from": [], "reach": "unidentified", "decided_by": [],
                "assumptions": [], "policy": [], "sources": {},
                "disagreements": [], "marks": [], "firing_marks": [],
                "mark_weight": (0, 99)}
    judged = {lic: burden_of_license(lic, db_dir, categories, usage, policy)
              for lic in licenses}
    worst = min((j["burden"] for j in judged.values()),
                key=lambda b: BURDEN_ORDER[b])
    behind = [lic for lic, j in judged.items() if j["burden"] == worst]
    weight = BURDEN_ORDER[worst]
    if worst == "unidentified":
        # Two shades of unreadable, and the darker one is seen first: an id no
        # source knows at all tells the reader less than one the scanner does
        # classify but the obligation DB has no checklist for. Same band either
        # way -- the obligations still cannot be read.
        if any(judged[lic]["sources"]["scancode_category"] for lic in behind):
            weight += 1

    marks, seen = [], set()
    for lic in licenses:
        for mark in marks_of_license(lic, db_dir, categories, usage):
            key = (mark["mark"], mark["state"])
            if key in seen:
                continue
            seen.add(key)
            marks.append({"license": lic, **mark})
    marks.sort(key=lambda m: MARKS[m["mark"]]["weight"])
    firing = [m["mark"] for m in marks if m["state"] == "fires"]
    reasons = []
    for lic in behind:
        for reason in judged[lic]["decided_by"]:
            if reason not in reasons:
                reasons.append(reason)
    # Only from the licenses that set the burden: an assumption behind a lighter
    # license did not shape what this row is asking the reader to look at.
    assumptions = []
    for lic in behind:
        for assumption in judged[lic]["assumptions"]:
            if assumption not in assumptions:
                assumptions.append(assumption)
    # An overlay is reported from every license in the expression, not only the
    # ones that set the burden: an organisation's policy that moved a license is
    # a fact about how this row was judged even where another license outweighs
    # it, and hiding it would leave "who decided this" unanswerable.
    applied = []
    for lic in licenses:
        for note in judged[lic]["policy"]:
            if note not in applied:
                applied.append(note)
    return {
        "burden": worst,
        "weight": weight,
        "burden_from": behind,
        "reach": judged[behind[0]]["reach"] if behind else "unidentified",
        "decided_by": reasons,
        "assumptions": assumptions,
        "policy": applied,
        "sources": {lic: judged[lic]["sources"] for lic in behind},
        "disagreements": [f"{lic}: {judged[lic]['disagreement']}"
                          for lic in licenses if judged[lic]["disagreement"]],
        "marks": marks,
        "firing_marks": firing,
        # Within one burden, more firing marks first, heavier marks first.
        "mark_weight": (-len(firing),
                        min((MARKS[m]["weight"] for m in firing), default=99)),
    }


def says(burden, usage):
    """The sentence for one rung, given this run's usage declaration."""
    if burden == "none" and scope_usage.value_of(
            usage or {}, "distribution") == "none":
        return NOT_DISTRIBUTED_SAYS
    return BURDEN_SAYS[burden]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="license_tier.py",
                                 description=__doc__.splitlines()[0])
    ap.add_argument("expression", help="a license expression, e.g. 'GPL-3.0-only'")
    ap.add_argument("--obligation-db", required=True, help="pinned OSLOC JSON dir")
    ap.add_argument("--categories", help="categories.json from "
                    "extract_license_categories.py")
    ap.add_argument("--license-policy", help="the per-license overlay the "
                    "orchestrator projected out of local-policy (see the module "
                    "docstring for its shape); absent, the shipped default holds")
    ap.add_argument("--usage", action="append", default=[],
                    help="a usage declaration, e.g. user-product=true (repeatable)")
    args = ap.parse_args(argv)

    usage = {}
    for item in args.usage:
        key, _, value = item.partition("=")
        raw = value.strip()
        # Only the boolean fields become booleans; coupling and partner are
        # enumerated strings, and turning those into False would silently
        # cancel the very declarations they carry.
        if raw.lower() in ("true", "yes", "1"):
            usage[key.strip()] = True
        elif raw.lower() in ("false", "no", "0"):
            usage[key.strip()] = False
        else:
            usage[key.strip()] = raw
    db_dir = Path(args.obligation_db)
    if not db_dir.is_dir():
        sys.exit(f"license_tier: obligation DB dir not found: {db_dir} -- fail closed")
    result = classify(args.expression, db_dir, load_categories(args.categories),
                      usage, load_policy(args.license_policy))
    result["says"] = says(result["burden"], usage)
    result.pop("mark_weight", None)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
