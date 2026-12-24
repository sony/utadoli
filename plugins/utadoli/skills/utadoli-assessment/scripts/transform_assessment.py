#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""assessment (stage 8) deterministic transform: obligations and gate.

From the human-confirmed conclusion, re-derives obligation applicability from
the OSADL OSLOC database this run is bound to (never invents obligations),
selects USE CASE / IF from the scope's usage declaration, normalizes atoms to
the standard actions, evaluates compatibility, and computes the fail-closed
distribution gate per distribution unit. 1:1 with the rules in this skill's
SKILL.md.

Inputs are explicit file paths (the orchestrator owns run-directory layout,
staging, finalize, ledger, and gates -- this script only transforms):

  transform_assessment.py --conclusion conclusion-result.json \
      --scope distribution-scope.yaml --obligation-db obligations/osloc/<ver> \
      --license-ranking reference/license-ranking.json \
      --materials-dir materials/upstream --out OUT.json \
      [--compatibility-matrix compatibility/osadl/<ver>]

--materials-dir is required: every run has materials/upstream, and the one
condition read from the data (File "NOTICE") is answered from it. Were it
optional, a caller building the call from this note could leave it out; the
condition would then be recorded as not evaluated and none of the NOTICE
obligations under it would reach the gate, with nothing to say why.

--obligation-db is recorded verbatim as the result's obligation_db.path, so
pass it in the notation the run should remember (root-relative). Its pin.json
supplies the version: the OSADL site's timestamp, written by
fetch_osloc_obligations.py. A pin without one fails closed.

Conditions (IF) are evaluated only from declared inputs: Software modification <- usage.modified; Service offerings
<- usage.network-service with distribution external; Network service
<- usage.network-service alone, whatever the distribution; User product <- usage.user-product,
three-valued because that field is optional; File "NOTICE" presence <- a
file anywhere under --materials-dir named NOTICE, with or without an
extension and in any case (notice_files below says why the whole tree and
not only the files in a distribution unit). An IF with no declared input is
not judged: the obligations under it are emitted with status: conditional and
the condition's name, and a notice (kind: unevaluated-condition) says so --
never dropped, never treated as holding. Dropping them would take an obligation
the license may well impose (GPLv3's installation information under "User
product", CC-BY's URI under "Pointer") off every screen and out of REPORT.md,
with nothing to say why. **A declared no is recorded too**
(selection.conditions_not_fired): the condition, which declaration
answered it, how many obligations sat under it and which actions they carried.
Without it the no would be the one outcome with no trace anywhere, and a screen
showing nothing would read as a property of the license rather than as the
result of one declared value. The field is written only when there is one.
**So are the use cases a declaration of no distribution keeps from firing**
(selection.use_cases_not_fired, written whenever usage.distribution is none):
the screen and REPORT.md say how many obligations that answer left out. An EXCEPT IF (exemption, e.g. GPLv3's
"Installation Is NOT Feasible") keeps its children alive unless the exemption
provably holds: exemption true -> children skipped + notice
(exemption-applied); false -> children fire; unevaluable -> children fire on
the safe side + notice that the exemption was not judged. Elective blocks
(EITHER/OR) become choices[] with selected: null; an open choice does not
hold the gate, since which way the provider takes is how the software is
provided and is handed over at stage 10. Branch expansion after a
selection would be the override layer's job, not this transform's. Both branch positions are read -- OSLOC puts the first branch
directly under EITHER and the rest under OR -- and each branch's obligations
are emitted with status: choice-required and depends_on_choice. A branch is
walked in full, like any other body: an IF, an EXCEPT IF or another elective
block inside it is read, not only its atoms. EITHER IF / OR IF is the same
kind of block with a condition naming each way (GPLv3's binary delivery: on a
customary medium or installed, via the internet, via peer-to-peer); the
condition names are the options, and the conditions are not judged from the
declaration, because how the copy goes out is the choice. OSLOC puts the
first way directly under EITHER IF and the rest under OR IF inside it.

Only the nine keys above are read inside a use case (YOU MUST, YOU MUST NOT,
IF, EXCEPT IF, EITHER, OR, EITHER IF, OR IF, ATTRIBUTE, besides the branch
numbers and the names). Any other key stops the transform: walking past it
would drop whatever it holds, and a license that asks for nothing would look
the same.

An atom's ATTRIBUTE subtree says how the act must be carried out (machine-
readable, for three years, at no profit) and is recorded on the obligation as
attributes[]. A few attributes name an act of their own rather than a manner
(the attribute table, e.g. MPL-2.0's source-provision duty, which lives under
an atom the atom rules send to a person and nowhere else); those raise a
second obligation with their own action. An attribute with no row changes no
action, so the run names it on the obligation (attributes_no_row) rather than
letting the obligation read lighter than it is.

A unit with two or more licenses is judged against the pinned OSADL
compatibility matrix (--compatibility-matrix, fetched by
fetch_osadl_compatibility.py): every co-existing license pair is looked up in
both directions and aggregated. Mutually or cyclically incompatible
licenses -- no license can be the outbound of the whole -- block; a one-way No
where one license can take every other in is reported as license-propagation
(a notice plus needs-decision); Unknown / Check dependency / a license absent from the matrix
(UNDEF) go to the human gate. A single-license unit is trivially YES, and a run
of only single-license units never consults the matrix.

Standard library only (runs with the container python3); PyYAML is used for
distribution-scope.yaml when available, otherwise a minimal fallback reader
extracts usage and distribution-units.
"""
import argparse
import functools
import hashlib
import json
import sys
from pathlib import Path

# scope_usage.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory. Every reader of
# a usage value goes through it, because the declaration writes an item either
# as the value alone or as a value with this run's reason.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
import scope_usage  # noqa: E402

# Atom -> action, and attribute -> action. Both tables are read from this
# skill's references/ when the transform starts -- atom-actions.md holds rules over
# OSLOC's verbs and objects, attribute-actions.md one row per attribute term --
# through obligation_rules.py, the module the orchestrator's run-up checks read
# them through too. There is no copy of either table in this file, so there is
# nothing here that can drift from them.
#
# An atom no rule covers maps to manual-review (fail toward the human, never
# invent). provide-installation-information is the dedicated anti-tivoization
# action (the installation information GPLv3, LGPLv3 and AGPLv3 ask for with a
# user product) so the embedded-product warning never drowns in the generic
# source obligations. Under the "Network service" USE CASE the provide-source
# atoms become disclose-on-network-use (the only context-dependent rule; see
# resolve_action()).
#
# Most attributes say *how* the atom's act must be carried out (Machine-readable,
# Duration 3 years, No profit) and are recorded on the obligation as attributes[]
# without changing its action. A few name a *different act*, and those raise an
# obligation of their own: MPL-2.0's only binary-delivery source duty is an
# attribute of an atom the atom rules send to a person, so reading the atoms
# alone would drop it, and the unit would pass the gate with no provide-source
# action at all. An attribute with no row never changes an action (it is
# recorded only, and named in attributes_no_row).
#
# A table that will not parse stops the transform here: running with no rules
# would send every obligation to a person while saying nobody assigned anything.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import obligation_rules  # noqa: E402

try:
    ATOM_RULES = obligation_rules.parse_rules()
    ATTRIBUTE_TABLE = obligation_rules.parse_attributes()
except (OSError, obligation_rules.RuleError) as error:
    sys.exit(f"transform_assessment: cannot read the mapping tables -- {error} "
             "-- fail closed")
FALLBACK_ACTION = obligation_rules.FALLBACK_ACTION

# Action -> materialized_in.
# same-license is context-dependent (report-notice / manual); the
# script records the safe side, manual.
ACTION_MATERIALIZED_IN = {
    "include-attribution": "report-notice",
    "provide-source": "source-or-offer",
    "provide-installation-information": "source-or-offer",
    "state-modifications": "report-notice",
    "same-license": "manual",
    "disclose-on-network-use": "source-or-offer",
    "keep-notices-and-rights": "constraint",
    "preserve-relink-and-debug": "constraint",
    "do-not-misrepresent-origin": "constraint",
    "manual-review": "manual",
}

MUST_KEYS = (("YOU MUST", "must"), ("YOU MUST NOT", "must-not"))

# Every action a table row may give has to be one this transform can place.
_UNPLACED = set(obligation_rules.ASSIGNABLE_ACTIONS) - set(ACTION_MATERIALIZED_IN)
if _UNPLACED:
    sys.exit("transform_assessment: the mapping tables may assign "
             f"{sorted(_UNPLACED)}, which has no materialized_in here -- fail closed")

# OSADL compatibility matrix. The matrix cell strings map to the
# five directional values; a license absent from the matrix is UNDEF. SEVERITY
# orders them so the unit verdict is the best achievable outbound (min cost):
# cost(L) is the worst value of taking every other license into an L-licensed
# whole. matrix[outbound][inbound] answers "can inbound be taken into an
# outbound-licensed whole".
COMPAT_VALUE = {
    "Yes": "YES",
    "Same": "YES",
    "No": "NO",
    "Unknown": "UNKNOWN",
    "Check dependency": "CHECKDEP",
}
SEVERITY = {"YES": 0, "CHECKDEP": 1, "UNKNOWN": 2, "UNDEF": 3, "NO": 4}
COST_TO_VERDICT = {1: "CHECKDEP", 2: "UNKNOWN", 3: "UNDEF"}


def name_of(key):
    """OSLOC keys may be 'Name | original quote'; the name part is the handle.

    The site's JSON form carries the name alone; the quoted raw checklists it is
    fetched alongside keep the sentence of license text. Either way
    the handle is the same, which is why the two give the same obligations.
    """
    return key.split(" | ")[0].strip()


def pinned_timestamp(pin, what, fetcher):
    """The OSADL site's timestamp a pin.json records, or fail closed.

    The site's own JSON is used as it is, so that one timestamp is the whole
    version: nothing is converted on our side.
    """
    if not isinstance(pin.get("timestamp"), str):
        sys.exit(f"transform_assessment: the {what}'s pin.json records no "
                 f"timestamp -- fetch it again with {fetcher}")
    return pin["timestamp"]


def describe_db(pin, path):
    """Describe the obligation DB for the result, from its pin.json."""
    return {"source": "OSADL OSLOC",
            "version": pinned_timestamp(pin, "obligation DB",
                                        "fetch_osloc_obligations.py"),
            "path": path}


def resolve_action_name(action, uc_name):
    """The single context-dependent rule: a provide-source action fired under
    the "Network service" USE CASE becomes disclose-on-network-use (AGPL-style
    disclosure to network users -- the atom names are the same as under Binary
    delivery, so the name alone cannot distinguish them)."""
    if uc_name == "Network service" and action == "provide-source":
        return "disclose-on-network-use"
    return action


@functools.lru_cache(maxsize=None)
def _mapped(atom):
    """(action, had a rule) for one atom, read once per spelling."""
    action, rule = obligation_rules.action_for(ATOM_RULES, atom)
    return action, rule is not None


def resolve_action(atom, uc_name):
    """Atom -> action, applying the context rule above."""
    return resolve_action_name(_mapped(atom)[0], uc_name)


def mapping_status_of(atom):
    """Did a rule of the atom table cover this atom?

    Why the run records this at all: an atom no rule covers falls to
    manual-review by the fallback, and so does an atom a rule deliberately sends
    to a person. On screen the two are the same line, and they are not the same
    situation -- the second was reviewed, the first was assigned no action by
    anyone. ``mapped`` covers both an atom with an action and an atom a
    manual-review rule sends to a person: in either case a person decided where
    it goes. ``no-row`` is the fallback firing, which means no one assigned
    anything -- the obligation is in front of a person because nothing mapped it.
    """
    return "mapped" if _mapped(atom)[1] else "no-row"


def attributes_without_row(paths):
    """The segments of these attribute paths that the attribute table lists no
    row for.

    Segments rather than whole paths, and every segment except an ``IF ...`` one
    -- the same rule ``check_attribute_actions.py --in-play`` reads, because the
    two must not give different answers to the same question. An attribute with
    no row changes no action at all, so the obligation carrying it reads lighter
    than it is and nobody is asked.
    """
    return sorted({segment for path in paths for segment in path.split(" / ")
                   if not segment.startswith("IF ")
                   and segment not in ATTRIBUTE_TABLE})


def read_scope(scope_path):
    text = Path(scope_path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text)
    except ImportError:
        return _fallback_scope(text)


def _fallback_scope(text):
    """Minimal reader: usage block scalars and distribution-units name/form."""
    scope = {"usage": {}, "distribution-units": []}
    section = None
    unit = None
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].rstrip()
        if not stripped.strip():
            continue
        if not line[0].isspace():
            section = stripped.split(":", 1)[0].strip()
            unit = None
            continue
        body = stripped.strip()
        if section == "usage" and ":" in body:
            key, value = body.split(":", 1)
            if not value.strip():
                # The value-with-reason form puts `value:` and `reason:` one
                # level under the item, which this line-at-a-time
                # reader cannot follow. Reading on would leave the item as an
                # empty string and add a bogus `value` item, and an empty
                # `modified` reads as "not modified" -- obligations would
                # quietly shrink. So it stops instead (fail closed).
                # The container has PyYAML, so this only fires outside it.
                raise ValueError(
                    f"transform_assessment: usage item {key.strip()!r} is "
                    f"written as a mapping (the value-with-reason form), which "
                    f"the fallback reader cannot read -- run where PyYAML is "
                    f"installed -- fail closed")
            scope["usage"][key.strip()] = _scalar(value.strip())
        elif section == "distribution-units":
            if body.startswith("- "):
                unit = {}
                scope["distribution-units"].append(unit)
                body = body[2:].strip()
            if unit is not None and ":" in body:
                key, value = body.split(":", 1)
                if value.strip():
                    unit[key.strip()] = _scalar(value.strip())
    return scope


def _scalar(value):
    if value in ("true", "True"):
        return True
    if value in ("false", "False"):
        return False
    return value.strip("\"'")


def split_top(expr, operator):
    """Split a license expression on a top-level operator (parens respected)."""
    parts = []
    depth = 0
    token = []
    words = expr.replace("(", " ( ").replace(")", " ) ").split()
    for word in words:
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


def decompose(expr):
    """Individual licenses from a concluded expression: split top-level AND,
    keep WITH groups, strip one paren level, dedupe keeping order."""
    out = []
    for part in split_top(expr, "AND"):
        while part.startswith("(") and part.endswith(")"):
            part = part[1:-1].strip()
        if part and part not in out:
            out.append(part)
    return out


def evaluate_condition(cond_name, usage, materials_dir, unknown_reads=True):
    """True/False when the canon table gives the condition a declared input;
    None when no declared input exists (surfaced as a notice).

    A value declared as ``unknown-...`` is a person recording that they do not
    know, which is not a "no", and it is weighed the heavier way like an
    undeclared item: ``unknown_reads`` is what such a value
    answers. Under an IF the heavier reading is that the condition holds, so
    the default is True. Under an EXCEPT IF the heavier reading is that the
    exemption does not hold, and the caller passes None so the obligations are
    emitted with the notice that the exemption was not evaluated.
    """
    if cond_name.startswith("Software modification"):
        declared = scope_usage.value_of(usage, "modified")
        return unknown_reads if scope_usage.is_unknown(declared) else declared is True
    if cond_name.startswith("User product"):
        # The one usage field that is optional, so absence and a
        # declared false are different answers: absent means nobody has decided
        # yet and the notice has to say so, while false is a decision. The other
        # fields are required, so `is True` can stand in for both there; an
        # unknown- value is neither absent nor a decision, and is read above.
        declared = scope_usage.value_of(usage, "user-product")
        if scope_usage.is_unknown(declared):
            return unknown_reads
        return declared if isinstance(declared, bool) else None
    if cond_name.startswith("Service offerings"):
        network = scope_usage.value_of(usage, "network-service")
        distribution = scope_usage.value_of(usage, "distribution")
        if network is False or distribution == "none":
            return False
        if scope_usage.is_unknown(network) or scope_usage.is_unknown(distribution):
            return unknown_reads
        return network is True and distribution == "external"
    if 'File "NOTICE"' in cond_name:
        if materials_dir is None:
            return None
        return bool(notice_files(materials_dir))
    return None


def notice_files(materials_dir):
    """The files that answer the File "NOTICE" condition, root-relative.

    A file counts when its name before the first dot is NOTICE in any case:
    NOTICE, NOTICE.txt, NOTICE.md. Apache-2.0 section 4(d) names a text file
    NOTICE and sets no extension, and projects often add one (NOTICE.txt);
    matching only the bare name would answer
    "no" for those and record the obligation as removed by the data.

    The whole tree is searched, not only the files a distribution unit is built
    from. A NOTICE is never compiled into a binary, so narrowing to the files
    a unit is made of would answer "no" for every binary delivery -- the
    direction that drops an obligation. Searching wider can only raise one: a
    NOTICE in a bundled subdirectory fires the elective NOTICE choice, which a
    person settles at the gate and stage 10 hands over.
    """
    root = Path(materials_dir)
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file() and p.name.split(".", 1)[0].upper() == "NOTICE")


# Which declared input the canon table read, for a condition that came out
# false. Same table as evaluate_condition above, in the same order, and the two
# have to stay in step: a condition that can answer no without a row here would
# be reported without saying which declaration removed it.
DECLARED_INPUT = (
    ("Software modification", "usage.modified"),
    ("User product", "usage.user-product"),
    ("Service offerings", "usage.network-service + usage.distribution"),
)
NOTICE_INPUT = "--materials-dir"
NO_ROW = "(not in the declared-input table)"


def declared_input_for(cond_name):
    """Where the no came from, named so a reader can go and look at it."""
    for prefix, where in DECLARED_INPUT:
        if cond_name.startswith(prefix):
            return where
    if 'File "NOTICE"' in cond_name:
        return NOTICE_INPUT
    return NO_ROW


def read_ranking(path):
    """The run's license ranking table (`reference/license-ranking.json`).

    Built by the orchestrator right after stage 1 is approved, from the pinned
    obligation database, the scanner's categories and the usage declaration --
    nothing this stage detected.
    """
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not (doc.get("licenses") or {}):
        sys.exit(f"transform_assessment: {path} holds no licenses -- the run's "
                 "license ranking table is unusable; fail closed")
    return doc


def fired_use_cases(ranking, lic, form, column="fires_when"):
    """The USE CASE keys this run fires for one license.

    Read from the table, not from the obligation data here. The database writes
    its keys in three shapes -- alternatives joined with OR, deliveries
    qualified with "Of ...", and wording that varies between entries -- and
    matching them by equality fires nothing at all for many of the pinned
    licenses, MIT and ISC and curl among them. A license that fires nothing is
    indistinguishable from one that asks nothing, so no run could show that it
    had happened. The keys are read in one place, which records how it read
    them; there is no second reading here to drift from it.

    Everything but the network case waits for the declaration to say that
    copies are distributed. The network case is read from ``network-service``
    alone.

    ``column`` is ``fires_when``, or ``fires_if_distributed``: the keys that
    would fire if the declaration said copies are distributed, which the table
    holds for a run that declares they are not.
    """
    entry = (ranking.get("licenses") or {}).get(lic) or {}
    fires = (entry.get("use_cases") or {}).get(column) or {}
    if form not in fires:
        sys.exit("transform_assessment: the run's license ranking table has no "
                 f"{column} use cases for {lic!r} in delivery form {form!r} -- "
                 "rebuild reference/license-ranking.json with "
                 "build_license_ranking.py; fail closed")
    return fires[form]


def flatten_attributes(node, prefix=""):
    """An atom's ATTRIBUTE subtree, as "A / B" paths.

    ATTRIBUTE nests: GPLv2's written offer carries "Delayed source code
    delivery", which itself carries "Machine-readable". An IF holding only
    attributes qualifies the same atom rather than firing anything of its own
    (for example an IF whose subtree holds only an attribute such as "On same
    server"), so it becomes a path segment too. An IF holding obligations is
    left to collect_obligations.
    """
    out = []
    for raw, sub in (node.get("ATTRIBUTE") or {}).items():
        path = prefix + name_of(raw)
        out.append(path)
        out.extend(flatten_attributes(sub or {}, prefix=path + " / "))
    for raw, sub in (node.get("IF") or {}).items():
        sub = sub or {}
        if holds_obligations(sub):
            continue
        out.extend(flatten_attributes(sub, prefix=f"{prefix}IF {name_of(raw)} / "))
    return out


def holds_obligations(node):
    """Does this subtree fire anything (an atom or an elective block)?

    Distinguishes an IF that qualifies its atom (attributes only -- recorded by
    flatten_attributes) from one that fires obligations (handled, or surfaced as
    an unevaluated condition, by collect_obligations). Without the distinction
    the qualifying IFs would each raise a spurious "cannot be evaluated" notice.
    """
    if not isinstance(node, dict):
        return False
    for key, sub in node.items():
        name = name_of(key)
        if name in ("YOU MUST", "YOU MUST NOT", "EITHER"):
            return True
        if name != "ATTRIBUTE" and holds_obligations(sub):
            return True
    return False


def branch_options(branch):
    """One EITHER branch as a human-readable option.

    A branch offers either different obligations (GPLv2: hand over the source,
    or make a written offer) or different ways to carry the same one out
    (CDDL: on a customary medium, or over the internet). Prefer the atoms;
    fall back to the attributes when the branch carries none.
    """
    atoms = [name_of(a) for kind_key, _ in MUST_KEYS for a in branch.get(kind_key, {})]
    if atoms:
        return " AND ".join(atoms)
    attrs = flatten_attributes(branch)
    return " AND ".join(attrs) if attrs else ""


def status_for(choice_id, unjudged):
    """The status of an obligation emitted at this point of the walk.

    ``unjudged`` wins over a choice: an obligation under a condition this run
    could not judge may not apply at all, and that is the first thing a reader
    of the row needs. The choice it belongs to is still on the row
    (depends_on_choice).
    """
    if unjudged:
        return "conditional"
    return "choice-required" if choice_id else "applicable"


# The keys collect_obligations reads inside a use case. OR and OR IF are read by
# the block they belong to (EITHER, EITHER IF), which hands the walk each branch
# without them, so meeting one anywhere else is a shape this walk does not know.
READ_KEYS = frozenset(("YOU MUST", "YOU MUST NOT", "IF", "EXCEPT IF", "EITHER",
                       "EITHER IF", "ATTRIBUTE"))


def without(node, key):
    """The node without one key, which its parent block reads itself."""
    return {k: v for k, v in node.items() if name_of(k) != key}


def emit_atom(atom_key, body, kind_key, kind, lic, uc_name, condition,
              ref_prefix, usage, materials_dir, obligations, notices, choices,
              not_fired, choice_id=None, unjudged=False, not_judged=None):
    """One YOU MUST / YOU MUST NOT atom.

    Emits the obligation itself, the attributes qualifying it, a separate
    obligation for any attribute that names an act of its own (the attribute
    table, references/attribute-actions.md),
    and whatever the atom's own conditional subtree fires. The subtree is
    walked with the same choice and the same unjudged state as the atom: an
    obligation below an atom of one way of a choice is part of that way.
    """
    atom = name_of(atom_key)
    body = body if isinstance(body, dict) else {}
    ref = f"{ref_prefix}/{kind_key}/{atom}"
    attrs = flatten_attributes(body)
    status = status_for(choice_id, unjudged)
    ob = {
        "license": lic,
        "use_case": uc_name,
        "condition": condition,
        "kind": kind,
        "action": resolve_action(atom, uc_name),
        "status": status,
        "obligation_ref": ref,
        "mapping_status": mapping_status_of(atom),
    }
    if attrs:
        ob["attributes"] = attrs
        # Written alongside the attributes, empty list included: absent would
        # not say whether nothing lacked a row or nothing was looked at.
        ob["attributes_no_row"] = attributes_without_row(attrs)
    if choice_id:
        ob["depends_on_choice"] = choice_id
    obligations.append(ob)
    for path in attrs:
        leaf = path.split(" / ")[-1]
        action = obligation_rules.attribute_action(ATTRIBUTE_TABLE, leaf)
        if action is None:
            continue
        action = resolve_action_name(action, uc_name)
        if action == ob["action"]:
            # The atom already carries this action (GPLv2's written offer is
            # provide-source, and so is the delayed delivery under it). Only an
            # attribute that adds an act the atom does not already name earns a
            # row of its own -- MPL-2.0's binary-delivery atom is sent to a
            # person, and the delayed source delivery under it is the whole of
            # the source duty.
            continue
        named = {
            "license": lic,
            "use_case": uc_name,
            "condition": condition,
            "kind": kind,
            "action": action,
            "status": status,
            "obligation_ref": f"{ref}/ATTRIBUTE/{path}",
            # This one's action came out of the attribute table, so a row is
            # what put it here by construction.
            "mapping_status": "mapped",
        }
        if choice_id:
            named["depends_on_choice"] = choice_id
        obligations.append(named)
    if holds_obligations(body):
        collect_obligations(body, lic, uc_name, condition, ref, usage,
                            materials_dir, obligations, notices, choices,
                            not_fired, choice_id=choice_id, unjudged=unjudged,
                            not_judged=not_judged)


def collect_obligations(node, lic, uc_name, condition, ref_prefix, usage,
                        materials_dir, obligations, notices, choices,
                        not_fired, choice_id=None, unjudged=False,
                        not_judged=None):
    """Walk one fired USE CASE body: atoms, IF branches, EITHER blocks.

    ``not_fired`` collects the conditions the declaration answered with a plain
    no, together with how many obligations sat under them. Otherwise a false
    condition would leave no trace at all: true fires the obligations and
    unevaluable emits them as conditional, so only the no would be silent -- and
    a screen that goes quiet reads as "this license asks for nothing here"
    rather than as the result of one declared value.

    ``choice_id`` is the elective block the walk is inside, and ``unjudged``
    says whether a condition above this point could not be judged. Both are
    carried down to every obligation below, whatever kind of key leads there.
    ``not_judged``, when given, collects each condition that could not be
    judged, by its full nested name. The rows under it cannot say which of
    their conditions that was: a condition that held can sit above one that
    could not be judged, and both appear in the same name.
    """
    for key in node:
        if name_of(key) not in READ_KEYS:
            sys.exit(
                f"transform_assessment: the obligation data of {lic} under "
                f"{uc_name} has a key this transform does not read "
                f"({name_of(key)!r} at {ref_prefix}). Walking past it would drop "
                "whatever obligations it holds -- fail closed")
    for kind_key, kind in MUST_KEYS:
        for atom_key, atom_body in node.get(kind_key, {}).items():
            emit_atom(atom_key, atom_body, kind_key, kind, lic, uc_name,
                      condition, ref_prefix, usage, materials_dir,
                      obligations, notices, choices, not_fired,
                      choice_id=choice_id, unjudged=unjudged, not_judged=not_judged)
    for cond_key, sub in node.get("IF", {}).items():
        if not holds_obligations(sub or {}):
            continue  # attributes only: recorded on the atom by flatten_attributes
        cond_name = name_of(cond_key)
        fires = evaluate_condition(cond_name, usage, materials_dir)
        nested = cond_name if condition is None else f"{condition} / {cond_name}"
        if fires is True:
            collect_obligations(
                sub, lic, uc_name, nested, f"{ref_prefix}/IF/{cond_name}",
                usage, materials_dir, obligations, notices, choices, not_fired,
                choice_id=choice_id, unjudged=unjudged, not_judged=not_judged)
        elif fires is False:
            # The declaration said no, so nothing under here fires. Walk it once
            # into throwaway lists to learn what that no removed -- the same walk
            # the true branch takes, so there is no second reading of the data to
            # drift from it. The throwaway choices list matters: an elective block
            # inside a branch that never fires must not reach the gate.
            dropped, sunk_notices, sunk_choices, sunk_not_fired = [], [], [], []
            collect_obligations(
                sub, lic, uc_name, nested, f"{ref_prefix}/IF/{cond_name}",
                usage, materials_dir, dropped, sunk_notices, sunk_choices,
                sunk_not_fired)
            if dropped:
                not_fired.append({
                    "license": lic,
                    "use_case": uc_name,
                    "condition": nested,
                    "declared_from": declared_input_for(cond_name),
                    "obligations": len(dropped),
                    "actions": sorted({ob["action"] for ob in dropped}),
                })
        elif fires is None:
            # Not judged, so neither fired nor dropped: the obligations go on
            # with the condition's name and status conditional, and the rows say
            # what the notice says. Dropping them took GPLv3's installation
            # information and CC-BY's URI off every screen and out of REPORT.md.
            notices.append({
                "kind": "unevaluated-condition",
                "note": (
                    f"the condition ({cond_name}) on {lic} under {uc_name} cannot be "
                    "evaluated from the usage declaration, so the obligations under "
                    "it are recorded as conditional, with the condition's name; this "
                    "run does not say whether it holds."
                ),
            })
            if not_judged is not None:
                not_judged.append({"license": lic, "use_case": uc_name,
                                   "condition": nested})
            collect_obligations(
                sub, lic, uc_name, nested, f"{ref_prefix}/IF/{cond_name}",
                usage, materials_dir, obligations, notices, choices, not_fired,
                choice_id=choice_id, unjudged=True,
                not_judged=not_judged)
    for exc_key, sub in node.get("EXCEPT IF", {}).items():
        exc_name = name_of(exc_key)
        exempt = evaluate_condition(exc_name, usage, materials_dir,
                                    unknown_reads=None)
        child_ref = f"{ref_prefix}/EXCEPT IF/{exc_name}"
        if exempt is True:
            notices.append({
                "kind": "exemption-applied",
                "note": (
                    f"the obligation on {lic} under {uc_name} does not fire because the "
                    f"exemption condition ({exc_name}) holds."
                ),
            })
        else:
            if exempt is None:
                notices.append({
                    "kind": "unevaluated-condition",
                    "note": (
                        f"the exemption condition ({exc_name}) on {lic} under {uc_name} "
                        "cannot be evaluated from the usage declaration, so the obligations "
                        "under it are emitted without assuming the exemption (remove them "
                        "by hand if the exemption does hold)."
                    ),
                })
            collect_obligations(
                sub, lic, uc_name, condition, child_ref,
                usage, materials_dir, obligations, notices, choices, not_fired,
                choice_id=choice_id, unjudged=unjudged, not_judged=not_judged)
    scope_ref = (ref_prefix[len("osloc:"):]
                 if ref_prefix.startswith("osloc:") else ref_prefix)
    for either_idx, either_body in node.get("EITHER", {}).items():
        either_body = either_body or {}
        # The first branch sits directly under EITHER and the rest under OR --
        # that is how OSLOC writes "either this or that". Reading only OR would
        # drop the first branch: Apache-2.0's four ways to pass the NOTICE file
        # on would become three, and GPLv2's "hand over the source" would
        # disappear, leaving a written offer whose alternative reads as
        # unrecorded.
        branches = [(f"{ref_prefix}/EITHER/{either_idx}", without(either_body, "OR"))]
        for branch_idx, branch in (either_body.get("OR") or {}).items():
            branches.append((f"{ref_prefix}/EITHER/{either_idx}/OR/{branch_idx}",
                             branch or {}))
        options = [branch_options(branch) or f"option {position}"
                   for position, (_, branch) in enumerate(branches, start=1)]
        elective_block(
            f"choice:{scope_ref}/EITHER/{either_idx}", "EITHER/OR", options,
            branches, lic, uc_name, condition, usage, materials_dir,
            obligations, notices, choices, not_fired, unjudged, not_judged)
    for either_idx, either_body in node.get("EITHER IF", {}).items():
        # The same kind of block, each way named by a condition: GPLv3's
        # binary delivery on a customary medium or
        # installed, or via the internet. The first way sits directly under
        # EITHER IF and the rest under OR IF inside it. The conditions are the
        # options and are not judged: how the copy goes out is the choice, and
        # no declared value says it.
        branches, options = [], []
        for cond_key, body in (either_body or {}).items():
            body = body or {}
            cond_name = name_of(cond_key)
            head = f"{ref_prefix}/EITHER IF/{either_idx}/{cond_name}"
            branches.append((head, without(body, "OR IF")))
            options.append(cond_name)
            for or_idx, or_block in (body.get("OR IF") or {}).items():
                for or_key, or_body in (or_block or {}).items():
                    or_name = name_of(or_key)
                    branches.append((f"{head}/OR IF/{or_idx}/{or_name}",
                                     or_body or {}))
                    options.append(or_name)
        elective_block(
            f"choice:{scope_ref}/EITHER IF/{either_idx}", "EITHER IF/OR IF",
            options, branches, lic, uc_name, condition, usage, materials_dir,
            obligations, notices, choices, not_fired, unjudged, not_judged)


def elective_block(choice_id, written_as, options, branches, lic, uc_name,
                   condition, usage, materials_dir, obligations, notices,
                   choices, not_fired, unjudged, not_judged):
    """One elective block: every branch walked in full, then the choice.

    A branch is a body like any other. Reading only its atoms dropped whatever
    sat under an IF, an EXCEPT IF or another elective block inside it (LGPL-2.1's
    ways to pass on a combined work hold an EXCEPT IF; LGPLv3's hold an
    EITHER IF).
    """
    for ref, branch in branches:
        collect_obligations(branch, lic, uc_name, condition, ref, usage,
                            materials_dir, obligations, notices, choices,
                            not_fired, choice_id=choice_id, unjudged=unjudged,
                            not_judged=not_judged)
    if len(options) < 2:
        options.append("(no alternative recorded in OSLOC)")
    choices.append({
        "id": choice_id,
        "obligation": (
            f"an elective obligation ({written_as}) on {lic} under {uc_name}. "
            "Not settled until one way to satisfy it is chosen."
        ),
        "options": options,
        "selected": None,
    })


def aggregate_actions(obligations):
    """Actions, deduped, in first-seen order.

    An action is marked depends_on_choice only when *every* obligation behind it
    came from an elective block: one unconditional obligation makes the action
    required whichever way the choice goes. The field holds a single id, so an
    action reachable from two different choices names the first -- both are
    still traceable through obligations_resolved[].depends_on_choice.
    """
    order = []
    by_action = {}
    for ob in obligations:
        action = ob["action"]
        if action not in by_action:
            by_action[action] = {
                "action": action,
                "materialized_in": ACTION_MATERIALIZED_IN[action],
                "from_licenses": [],
                "_choices": [],
                "_unconditional": False,
            }
            order.append(action)
        entry = by_action[action]
        if ob["license"] not in entry["from_licenses"]:
            entry["from_licenses"].append(ob["license"])
        if "depends_on_choice" in ob:
            entry["_choices"].append(ob["depends_on_choice"])
        elif ob.get("status") != "conditional":
            # An obligation under a condition this run did not judge does not
            # make the action required whichever way a choice goes: it may not
            # apply at all.
            entry["_unconditional"] = True
    out = []
    for action in order:
        entry = by_action[action]
        picks = entry.pop("_choices")
        unconditional = entry.pop("_unconditional")
        if picks and not unconditional:
            entry["depends_on_choice"] = picks[0]
        out.append(entry)
    return out


def unit_form(scope, unit_name):
    for unit in scope.get("distribution-units") or []:
        if unit.get("name") == unit_name:
            form = unit.get("distribution-form")
            if form:
                return form
    sys.exit(
        f"transform_assessment: distribution-form for unit {unit_name!r} not "
        "found in distribution-scope.yaml -- fail closed"
    )


def matrix_value(matrix, outbound, inbound):
    """matrix[outbound][inbound] as one of YES/NO/UNKNOWN/CHECKDEP, or UNDEF
    when either license is absent from the matrix (or the cell holds an
    unexpected string): "can inbound be taken into an outbound-licensed whole"."""
    row = matrix.get(outbound)
    if not isinstance(row, dict):
        return "UNDEF"
    return COMPAT_VALUE.get(row.get(inbound), "UNDEF")


def evaluate_compatibility(licenses, matrix):
    """Directional pairwise compatibility over a unit's license set (len >= 2),
    aggregated.

    Returns (compatibility, info): compatibility is the schema object
    {"verdict", "pairs"}; info carries the propagation / effective-license
    detail the gate reasons and notices use.

    pairs record every ordered pair {from: A, to: B, value: matrix[B][A]}.
    cost(L) is the worst value of taking every other license into an
    L-licensed whole; best = min cost is the best achievable outbound:
      - best 0  -> a license can be the outbound of the whole -> YES; if any
        pair is NO, one license strictly dominates the others -> propagation
        (the whole takes the dominant license).
      - best NO -> no license can be the outbound (mutually or cyclically
        incompatible) -> NO.
      - otherwise -> the best outbound is blocked only by uncertain values
        -> that uncertain verdict (UNKNOWN/CHECKDEP/UNDEF), routed to a human.
    A third license that all others are compatible into keeps the unit YES, so
    no separate "mutual NO" rule is needed -- it falls out of the min cost.
    """
    pairs = [
        {"from": a, "to": b, "value": matrix_value(matrix, b, a)}
        for a in licenses for b in licenses if a != b
    ]
    costs = {
        lic: max(SEVERITY[matrix_value(matrix, lic, other)]
                 for other in licenses if other != lic)
        for lic in licenses
    }
    best = min(costs.values())
    info = {"propagation": False, "effective": []}
    if best == 0:
        verdict = "YES"
        info["effective"] = [lic for lic, cost in costs.items() if cost == 0]
        info["propagation"] = any(p["value"] == "NO" for p in pairs)
    elif best == SEVERITY["NO"]:
        verdict = "NO"
    else:
        verdict = COST_TO_VERDICT[best]
    return {"verdict": verdict, "pairs": pairs}, info


def left_out_by_no_distribution(body, lic, fired_keys, distributed_keys, usage,
                                materials_dir):
    """What ``distribution: none`` keeps off one license's list, per USE CASE.

    Walked into throwaway lists with the walk that lists obligations, the way a
    condition answered no is counted (collect_obligations). The declaration is
    read with distribution as external and everything else as declared: a
    condition under these use cases can read distribution too (Service
    offerings), and would otherwise answer no here and be left out of the count.
    """
    distributed = {**usage, "distribution": "external"}
    rows = []
    for uc_key in distributed_keys:
        if uc_key in fired_keys:
            continue
        uc_name = name_of(uc_key)
        listed = []
        collect_obligations(
            body["USE CASE"][uc_key], lic, uc_name, None, f"osloc:{lic}#{uc_name}",
            distributed, materials_dir, listed, [], [], [])
        rows.append({
            "license": lic,
            "use_case": uc_name,
            "declared_from": "usage.distribution",
            "obligations": len(listed),
            "actions": sorted({ob["action"] for ob in listed}),
        })
    return rows


def assess_unit(cunit, scope, db_dir, db_path_label, materials_dir, matrix,
                ranking):
    usage = scope.get("usage") or {}
    concluded = cunit["concluded"]
    licenses = decompose(concluded)
    form = unit_form(scope, cunit["unit"])

    reasons = []
    notices = []
    choices = []
    obligations = []
    fired_names = []
    condition_names = []
    not_fired = []
    not_judged = []

    # The person answered that no copies are distributed. What that answer keeps
    # off the list is counted below, the use cases with the same walk that lists
    # them. Suppression lives in the ranking table's firing, which reads the
    # network case on its own; skipping the whole checklist here would take the
    # network case down with it.
    not_distributed = scope_usage.value_of(usage, "distribution") == "none"
    use_cases_not_fired = []

    for lic in licenses:
        if lic == "NOASSERTION":
            reasons.append("noassertion: NOASSERTION remains in the conclusion")
            continue
        db_file = db_dir / f"{lic}.json"
        if not db_file.is_file():
            reasons.append(
                f"missing-from-obligation-db: concluded license {lic} is not in the obligation DB")
            continue
        body = json.loads(db_file.read_text(encoding="utf-8")).get(lic, {})
        # No skip for a run that distributes no copies: the firing in the ranking
        # table already drops every case that comes with distribution, and
        # skipping here would take the network case down with them.
        fired_keys = fired_use_cases(ranking, lic, form)
        if not_distributed:
            use_cases_not_fired.extend(left_out_by_no_distribution(
                body, lic, fired_keys,
                fired_use_cases(ranking, lic, form, "fires_if_distributed"),
                usage, materials_dir))
        for uc_key in fired_keys:
            uc_name = name_of(uc_key)
            if uc_name not in fired_names:
                fired_names.append(uc_name)
            before = len(obligations)
            collect_obligations(
                body["USE CASE"][uc_key], lic, uc_name, None,
                f"osloc:{lic}#{uc_name}", usage, materials_dir,
                obligations, notices, choices, not_fired,
                not_judged=not_judged)
            for ob in obligations[before:]:
                cond = ob["condition"]
                if ob["status"] == "conditional":
                    continue  # not judged, so not a condition that fired
                if cond and cond not in condition_names:
                    condition_names.append(cond)

    if not_distributed:
        left_out = sum(row["obligations"] for row in use_cases_not_fired)
        notices.insert(0, {
            "kind": "no-distribution",
            "note": "This run's declaration says that no copies are distributed, "
                    "so the obligations that come with distribution are not "
                    f"listed: {left_out}"})

    if len(split_top(concluded, "OR")) > 1:
        reasons.insert(
            0, f"unresolved-or: an elective (OR) choice remains unresolved ({concluded})")

    # Compatibility of co-existing concluded licenses. A
    # single-license unit is trivially YES (no pair). Two or more are judged
    # against the pinned OSADL matrix; without it we fail closed rather than
    # guess. NO (no viable outbound) is a hard block; a one-way NO where one
    # license can take every other in is reported as license-propagation
    # (notice + needs-decision); UNKNOWN/CHECKDEP/UNDEF go to the human gate.
    compatibility = {"verdict": "YES", "pairs": []}
    compat_soft = []
    if len(licenses) > 1:
        if matrix is None:
            sys.exit(
                "transform_assessment: unit "
                f"{cunit['unit']!r} concluded multiple licenses ({licenses}); "
                "pairwise judgement needs the pinned OSADL compatibility matrix "
                "-- pass --compatibility-matrix (fetched by "
                "fetch_osadl_compatibility.py) -- fail closed"
            )
        compatibility, info = evaluate_compatibility(licenses, matrix)
        compat_verdict = compatibility["verdict"]
        if compat_verdict == "NO":
            no_dirs = ", ".join(
                f"{p['from']} -> {p['to']}"
                for p in compatibility["pairs"] if p["value"] == "NO")
            reasons.append(
                "incompatible-licenses: the co-existing licenses have no viable outbound "
                f"license and are incompatible (directions that cannot take it in: {no_dirs})")
        elif compat_verdict == "YES" and info["propagation"]:
            eff = " / ".join(info["effective"])
            sub = ", ".join(lic for lic in licenses if lic not in info["effective"])
            notices.append({
                "kind": "license-propagation",
                "note": (
                    "the OSADL compatibility matrix answers No for at least one "
                    f"direction in this distribution unit, and {eff} is the license "
                    f"every other license here can be taken into ({sub} is not). "
                    "Confirm the composition is as intended (move it to scope's "
                    "excludes if it is not provided; fix it if it leaked in)."),
            })
            compat_soft.append(
                "license-propagation: the matrix answers No for at least one "
                f"direction, and {eff} is the license every other one here can be "
                "taken into. Confirm the intent")
        elif compat_verdict in ("UNKNOWN", "CHECKDEP", "UNDEF"):
            nonyes = ", ".join(
                f"{p['from']} -> {p['to']} = {p['value']}"
                for p in compatibility["pairs"] if p["value"] != "YES")
            notices.append({
                "kind": "compatibility-uncertain",
                "note": (
                    "compatibility of the co-existing licenses cannot be settled: "
                    f"{compat_verdict} (do not assume a version bump or the like; "
                    "confirm with a person)."),
            })
            compat_soft.append(
                f"compatibility-uncertain: compatibility is {compat_verdict} ({nonyes}). "
                "Confirm with a person")

    if reasons:
        status = "blocked"
    else:
        for key, value in scope_usage.values(usage).items():
            if scope_usage.is_unknown(value):
                reasons.append(f"usage-unknown: {key}={value}")
        # An open choice (EITHER / OR) does not hold the gate: which way the
        # provider takes is how the software is provided, which no file in the
        # run shows, and no tool here records a pick. The ways stay in choices[]
        # and the obligations behind them go on to the provider.
        reasons.extend(compat_soft)
        status = "needs-decision" if reasons else "pass"

    out = {
        "unit": cunit["unit"],
        "concluded": concluded,
        "licenses": licenses,
        "selection": {
            "use_cases": fired_names,
            "conditions": condition_names,
            # Written only when there is one, so the field never claims an
            # empty answer the screen is the place to say.
            **({"conditions_not_fired": not_fired} if not_fired else {}),
            **({"conditions_not_judged": not_judged} if not_judged else {}),
            # Written even when empty, so a reader can tell "none was left out"
            # from "nobody counted".
            **({"use_cases_not_fired": use_cases_not_fired}
               if not_distributed else {}),
            "from": {
                "distribution-form": form,
                "coupling": scope_usage.value_of(usage, "coupling"),
                "partner": scope_usage.value_of(usage, "partner"),
                "modified": scope_usage.value_of(usage, "modified"),
                "distribution": scope_usage.value_of(usage, "distribution"),
                "network-service": scope_usage.value_of(usage, "network-service"),
            },
        },
        "gate": {"status": status, "reasons": reasons},
        "compatibility": compatibility,
        "obligations_resolved": obligations,
        "actions": aggregate_actions(obligations),
    }
    # The one optional item: written only when it was declared, so that an item
    # nobody has decided is not read as a declared no.
    user_product = scope_usage.value_of(usage, "user-product")
    if user_product is not None:
        out["selection"]["from"]["user-product"] = user_product
    if choices:
        out["choices"] = choices
    if notices:
        out["notices"] = notices
    if "id" in cunit:
        out["id"] = cunit["id"]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conclusion", required=True, help="conclusion-result.json")
    ap.add_argument("--scope", required=True, help="distribution-scope.yaml")
    ap.add_argument(
        "--obligation-db",
        required=True,
        help="pinned OSLOC JSON dir (recorded verbatim as obligation_db.path)",
    )
    ap.add_argument("--out", required=True, help="output assessment-result.json")
    ap.add_argument(
        "--materials-dir",
        required=True,
        help="the run's materials/upstream partition; the File NOTICE "
        "condition is answered from it",
    )
    ap.add_argument(
        "--compatibility-matrix",
        help="pinned OSADL compatibility matrix dir (matrix.json + pin.json, "
        "fetched by fetch_osadl_compatibility.py); required when any unit has "
        "two or more licenses; recorded as compatibility_matrix.path",
    )
    ap.add_argument(
        "--license-ranking",
        required=True,
        help="the run's reference/license-ranking.json (built by "
        "build_license_ranking.py once stage 1 was approved); the single place "
        "the obligation database's USE CASE keys are read",
    )
    args = ap.parse_args()
    if not Path(args.materials_dir).is_dir():
        # A path that is not there would search nothing and answer the NOTICE
        # condition "no" -- dropping the obligation as if the data had said so.
        sys.exit(f"transform_assessment: --materials-dir {args.materials_dir} is "
                 "not a directory -- pass the run's materials/upstream")

    conclusion_bytes = Path(args.conclusion).read_bytes()
    conclusion = json.loads(conclusion_bytes.decode("utf-8"))
    scope = read_scope(args.scope)
    try:
        scope_usage.values(scope.get("usage"))
    except scope_usage.UsageError as error:
        sys.exit(f"transform_assessment: {args.scope}: {error} -- fail closed")
    db_dir = Path(args.obligation_db)
    pin = json.loads((db_dir / "pin.json").read_text(encoding="utf-8"))

    obligation_db = describe_db(pin, args.obligation_db)

    ranking = read_ranking(args.license_ranking)

    matrix = None
    matrix_pin = None
    if args.compatibility_matrix:
        cm_dir = Path(args.compatibility_matrix)
        matrix = json.loads((cm_dir / "matrix.json").read_text(encoding="utf-8"))
        matrix_pin = json.loads((cm_dir / "pin.json").read_text(encoding="utf-8"))

    units = [
        assess_unit(u, scope, db_dir, args.obligation_db, args.materials_dir,
                    matrix, ranking)
        for u in conclusion.get("units", [])
    ]

    matrix_consulted = any(len(u["licenses"]) > 1 for u in units)
    if matrix_consulted:
        compatibility_matrix = {
            "source": "OSADL compatibility matrix",
            "version": pinned_timestamp(matrix_pin, "compatibility matrix",
                                        "fetch_osadl_compatibility.py"),
            "path": args.compatibility_matrix,
        }
    else:
        compatibility_matrix = {
            "source": "OSADL compatibility matrix",
            "version": None,
            "note": "every distribution unit in this run has a single license, so the "
                    "compatibility matrix was not consulted (no pair to judge).",
        }

    doc = {
        "schema_version": "1",
        "based_on": {
            "path": Path(args.conclusion).name,
            "content_hash": "sha256:" + hashlib.sha256(conclusion_bytes).hexdigest(),
        },
        "obligation_db": obligation_db,
        "compatibility_matrix": compatibility_matrix,
        "units": units,
    }
    Path(args.out).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
