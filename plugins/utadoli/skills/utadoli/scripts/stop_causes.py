#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Which side of the run a stopping check blames, and which stage made what it saw.

A check that says only that it stopped leaves the person in front of the screen
unable to tell whether the fault is theirs, the tool's, the machine's, or the
declaration's -- and after they have finished every judgment, a stop at the
last stage reads as their own mistake. So each stopping check carries its cause here,
in the tool, rather than having the orchestrator guess it on screen.

**Four causes, and only four**:

  tool-output      the tool made something wrong. Nothing the person decided is at
                   fault; a fixed version, re-run from ``made_by``, repairs it.
  environment      the machine the run is made on, or a place the run fetches
                   from. The person may be able to fix it; the tool did nothing
                   wrong.
  human-judgement  a value the person entered. Asked again inside the gate that
                   took it, so a run does not stop for it after the gate closed.
  declaration      the scope declaration and the build disagree. Only the person
                   who was there knows which side is true.

**``made_by`` is the stage whose output the check looked at**, not the stage that
ran the check. It is what a fixed version re-runs from, and its skill's content
hash (``combine_inputs_hash.skill_hash``) is what tells a fixed version from the
one that stopped. Stage 10's checks look at report's
deliverables, so most of them name ``report``; the one exception is a builder's
path inside the self-describing binary, which trace's compiler wrappers put
there, so re-running report alone would reproduce it.

**An invariant's ``made_by`` may be left undecided.** ``check_run_consistency.py``'s
invariants look at records more than one stage, or a gate, writes, so only some of
their violations say which stage wrote what they found wrong
(``invariant_made_by``). A stop whose stage is not decided names none, and the
fixed version decides it: the earliest stage whose skill changed. Guessing it would promise the person decisions a re-run then opens
again.

**``unit`` is what the count counts**, as a key into the orchestrator's name
table (``unit.<unit>.one`` / ``unit.<unit>.many``); the words are there, not here.

**The sentence for "what did not hold" is a name, not prose** -- one per check, so
the set of names is the set of checks -- and it lives in the same table
under ``holds.<key>``, one row for each check in this catalog.

**A call that ended a way the run cannot go past is a stop too**: a script
that fell over, ``containers/run.sh`` refusing on the machine's account, the
preflight.py refusing the image, the signing screen's tool
refusing to build it, and the format check refusing a record a stage's tool
wrote. Which pairs of tool and ending those are is ``failed_call_key``'s one
table, and the exit hook reads the same table to tell a failed call the run
did not record. A stopping check that found something is the same: which of
its endings stop the run is ``STOPPING_CHECK_ENDINGS``, and the exit hook holds
one the run did not record from the check's report. Every other ending is the
orchestrator's to handle without a stop: a mistyped call (``run.sh`` 2), a record put in the wrong place (the
orchestrator puts it in its place), or a record the model wrote that fails its format (it writes it
again).

A check that is not in this catalog cannot be recorded as a stop: ``cause_of``
raises rather than defaulting, because a stop with a guessed cause tells the person
the wrong side is at fault, which is the failure this module exists to remove.

Stdlib only. Importable; no CLI.
"""
import re

CAUSES = ("tool-output", "environment", "human-judgement", "declaration")

# The stage names the catalog may name, in run order. A copy of the schema's
# stageName would be a second home for it; this is only the order, which the
# schema does not carry, and the set has to stay the schema's.
STAGE_ORDER = ("scope", "source", "scan", "trace", "dispatcher", "interpretation",
               "aggregation", "conclusion", "assessment", "report", "verification")

# key -> (cause, made_by, unit). ``made_by`` is a stage name, or None when it
# depends on the item found (see ``made_by_for``).
CATALOG = {
    # Stage 10 verification's blocking checks (transform_verification.py). The
    # key is the check id's family/kind, which is what stays the same across units.
    "verification/attribution/full-text": ("tool-output", "report", "licenses"),
    "verification/notices/keep-rights": ("tool-output", "report", "names"),
    # Each notice against the lines it was copied from (and, once made, the
    # attribution file): stage 9's plan and record are its own output.
    "verification/notices/as-in-source": ("tool-output", "report", "notices"),
    # A package document stage 9 put in whole: report's own output.
    "verification/attribution/package-documents": ("tool-output", "report", "files"),
    "verification/license-text/non-selected-side": ("tool-output", "report", "files"),
    "verification/self-describing-binary/consistency": ("tool-output", "report", "values"),
    "verification/encoding/deliverables": ("tool-output", "report", "files"),
    "verification/builder-paths/deliverables": ("tool-output", None, "files"),
    # A name a person typed is checked inside the conclusion gate that took it,
    # so by stage 10 a
    # name that does not resolve is report's: it failed to carry what was decided.
    "verification/spdx-ids/expressions": ("tool-output", "report", "expressions"),
    # The recipients' guide must name exactly the files that cannot be handed
    # over yet. Report writes that section; stage 10 is the last net.
    "verification/recipient-guide/not-yet-deliverable": ("tool-output", "report", "files"),
    # The declaration-versus-build comparison, as stage 10 consumes it and as
    # check_declared_vs_built.py reports it at trace's end. Both sides of it are
    # the person's, so the declaration is the cause either way.
    "verification/declared-vs-built/declaration": ("declaration", "scope", "findings"),
    "scope/undeclared-installation": ("declaration", "scope", "files"),
    "scope/declared-not-installed": ("declaration", "scope", "files"),
    "scope/patch-step-with-unmodified": ("declaration", "scope", "steps"),
    # A name upstream or its build chose that reads like an instruction or names
    # an agent's instruction file (check_names.py). Upstream chose it,
    # so the fault is the place the run fetches from, not the tool; the stage is
    # the one that read it (source reads the archive, trace the build's work
    # area), so ``made_by`` is the stage the run stopped after.
    "names/instruction-like": ("environment", None, "flagged-names"),
    # check_spdx_ids.py over a stage's own output at its acceptance step: an expression the stage wrote that the pinned list does not
    # resolve. The stage wrote it, so ``made_by`` is the stage the run stopped
    # after. A name a person answered (conclusion-result.json) is not recorded
    # here: the conclusion gate checks it as it is given and asks it again there
    # (check_concluded_names.py), so run_stop refuses it.
    "spdx-ids/stage-output": ("tool-output", None, "expressions"),
}

# check_run_consistency.py's invariants (its REGISTRY; the two sets have to stay
# equal). An invariant looks only at records the tool wrote, so the
# cause is the tool's output. Which stage made what it found wrong is decided per
# report by ``invariant_made_by``, and may be left undecided.
INVARIANT_IDS = tuple(f"I{n}" for n in range(1, 22))
CATALOG.update({f"consistency/{i}": ("tool-output", None, "violations")
                for i in INVARIANT_IDS})

# Calls that stopped the run (failed_call_key). ``made_by`` is decided per call
# (call_made_by): the stage whose skill holds the script, the record's stage, or
# the stage the run stopped after.
CATALOG.update({
    "call/tool-crashed": ("tool-output", None, "calls"),
    "call/run-sh-refused": ("environment", None, "calls"),
    "call/preflight-refused": ("environment", None, "calls"),
    "call/signing-screen-refused": ("tool-output", "verification", "calls"),
    "call/output-fails-its-format": ("tool-output", None, "calls"),
})

# The stages whose output the SPDX id check reads at their acceptance step.
SPDX_STAGES = ("interpretation", "aggregation", "conclusion", "assessment")

# Checks whose stop ends the run in this version: the run cannot go on from them
# however the machine or the tool changes. A subject whose tree carries a name
# that reads like an instruction cannot be run, because leaving the file out
# would conclude on another set than upstream's. The screen says the run is closed rather than waiting, and ``status``
# never reports it as one that may go on.
ENDS_THE_RUN = frozenset({"names/instruction-like"})

# Units the catalog uses, so the name table can be held to them.
UNITS = tuple(sorted({unit for _, _, unit in CATALOG.values()}))

# Where a builder's path found by the builder-paths check was put by trace: the
# self-describing binary under supplied/, and, at trace's own end, the binary it
# is made from (``check_run_consistency.py --stage trace``).
TRACE_MADE_PREFIXES = ("supplied/", "instrumented-binaries/")


# Invariants whose violation says which stage wrote what it found wrong. Each
# rule reads the line check_run_consistency.py writes, and each pattern has to
# match a line the checker really writes. Every other invariant
# looks at something more than one stage, or the gate, writes -- a disposition, a
# pointer between two stages' files, the index -- so its stage is not decided
# when the run stops.
#
#   I7   a ledger entry's exception count against its carried list: both are
#        the named stage's own declaration, copied verbatim.
#   I12  aggregation's carried list against its own declared_vs_detected.
#   I14  a ground stage 10 named that does not resolve: stage 10 wrote it.
#   I16  an address inside stages/<stage>-*.json: that stage wrote the file.
#   I21  a unit's conclusion that leaves out a license its files concluded:
#        stage 7 conclusion wrote both (the line names it).
_STAGE_NAMED = re.compile(r"\bstage='(?P<stage>[a-z]+)'")
_STAGE_FILE = re.compile(r"^I16 stages/(?P<stage>[a-z]+)-[^ /]+\.json ")
INVARIANT_STAGE_RULES = {
    "I7": _STAGE_NAMED,
    "I12": _STAGE_NAMED,
    "I14": "verification",
    "I16": _STAGE_FILE,
    "I21": _STAGE_NAMED,
}


class UnknownCheck(Exception):
    """A check this catalog does not hold, so its cause cannot be said."""


def entry(key):
    if key not in CATALOG:
        raise UnknownCheck(
            f"{key!r} is not a stopping check this tool knows the cause of "
            f"(stop_causes.CATALOG); a stop with a guessed cause would tell the "
            f"person the wrong side is at fault")
    return CATALOG[key]


def cause_of(key):
    return entry(key)[0]


def unit_of(key):
    return entry(key)[2]


def made_by_for(key, first_item, after=None):
    """The stage whose output the check found wrong, for this item.

    The names check is run by the stage that read the names, so for it this is
    ``after``.

    A builder's path inside the self-describing binary, or inside the binary
    trace preserved for it, was put there when trace's wrappers compiled it, so
    a fixed report would reproduce it; any file under report/ was written by
    report.
    """
    made_by = entry(key)[1]
    if made_by is not None:
        return made_by
    if key == "names/instruction-like":
        if after not in ("source", "trace"):
            raise UnknownCheck(f"the names check runs in source or trace, not {after!r}")
        return after
    if key == "spdx-ids/stage-output":
        if after not in SPDX_STAGES:
            raise UnknownCheck(f"the SPDX id check does not run at {after!r}'s end")
        return after
    if key == "verification/builder-paths/deliverables":
        if (first_item or "").startswith(TRACE_MADE_PREFIXES):
            return "trace"
        return "report"
    raise UnknownCheck(f"{key!r} has no rule for the stage that made what it saw")


def invariant_made_by(invariant, violations):
    """The stage that wrote what an invariant found wrong, or None when its
    violations do not decide it.

    One stop stands for every violation of the invariant, so a stage is named
    only when each violation names one; the earliest of them is the one to
    re-run from, since re-running it re-runs the later ones too.
    """
    rule = INVARIANT_STAGE_RULES.get(invariant)
    if rule is None or not violations:
        return None
    if isinstance(rule, str):
        return rule
    stages = []
    for line in violations:
        match = rule.search(line)
        stage = match["stage"] if match else None
        if stage not in STAGE_ORDER:
            return None
        stages.append(stage)
    return min(stages, key=STAGE_ORDER.index)


def stages_through(stage):
    """The stages up to and including ``stage``, in run order: the ones whose
    skills a fixed version may have changed when the stage that made the fault
    is not decided."""
    return upstream_of(stage) + (stage,)


def upstream_of(stage):
    """The stages that run before ``stage``, in run order."""
    if stage not in STAGE_ORDER:
        raise UnknownCheck(f"{stage!r} is not a stage name")
    return STAGE_ORDER[:STAGE_ORDER.index(stage)]


# The tools a failed call is named by, as paths inside the plugin.
RUN_SH = "containers/run.sh"
PREFLIGHT = "skills/utadoli/scripts/preflight.py"
SIGNING_SCREEN = "skills/utadoli/scripts/render_signing_screen.py"
VALIDATE = "skills/utadoli/scripts/validate.py"

# run.sh's two endings that are not the script's own (containers/run.sh):
# a script that fell over, or run.sh refusing on the machine's account.
CRASHED = 70
REFUSED = 69

# The records a stage's tool writes rather than the run's model, by their final
# path, with the stage whose tool writes them. A record the model writes
# (``stages/dispatcher-result.json``) or the person's answers go into
# (``conclusion-result.json`` and the other records at the run's root) that
# fails its format is written again, not a stop.
TOOL_WRITTEN_RECORDS = {
    "stages/source-result.json": "source",
    "stages/source-fetch.json": "source",
    "stages/scan-result.json": "scan",
    "stages/trace-result.json": "trace",
    "stages/trace-records.json": "trace",
    "stages/trace-diff.json": "trace",
    "stages/interpretation-result.json": "interpretation",
    "stages/aggregation-result.json": "aggregation",
    "stages/conclusion-machine.json": "conclusion",
}

_STAGE_SKILL = re.compile(r"^skills/utadoli-(?P<stage>[a-z]+)/")


def final_path(target):
    """A run-relative path with the leading ``.staging/`` dropped: the place the
    record lands at, which is what ``TOOL_WRITTEN_RECORDS`` names."""
    if target is None:
        return None
    target = str(target)
    return target[len(".staging/"):] if target.startswith(".staging/") else target


def failed_call_key(tool, code, target=None):
    """The catalog key of a call that stopped the run, or None when its ending
    is not a stop.

    ``tool`` is the script (or ``containers/run.sh``) by its path inside the
    plugin, ``code`` the call's exit code, ``target`` the run-relative file the
    call checked (validate.py's).
    """
    if code == CRASHED and tool != PREFLIGHT:
        return "call/tool-crashed"
    if tool == RUN_SH and code == REFUSED:
        return "call/run-sh-refused"
    # preflight.py runs on the host, not through run.sh: 3 is an image missing or
    # different, 2 an image not built or docker not found (preflight.py).
    if tool == PREFLIGHT and code in (2, 3):
        return "call/preflight-refused"
    # The signing screen's tool exits 1 when it does not build the screen
    # rather than one built from anything else: the person is not asked to
    # sign without it.
    if tool == SIGNING_SCREEN and code == 1:
        return "call/signing-screen-refused"
    if tool == VALIDATE and code == 1 and final_path(target) in TOOL_WRITTEN_RECORDS:
        return "call/output-fails-its-format"
    return None


# A stopping check that found something ends with its own code, and that ending
# is a stop too -- not of the call but of the check, so it is recorded from the
# check's report (``run_stop.py record --consistency`` and the rest), not as a
# failed call. Which endings those are is here, beside the calls', so the exit
# hook holds a found-something the run went past unrecorded the same way it
# holds a call that fell over (a run that goes past one can put up a screen of
# its own naming a cause and offering a way out of the rules).
#
# tool -> (the ending that is a stop, the record option, the catalog keys a stop
# recorded from it begins with). An ending not listed is not a stop:
# check_declared_vs_built.py and check_spdx_ids.py end with 1 for findings the
# run carries as exceptions. check_run_consistency.py's report also carries
# stage 10's stopping checks (its entry ``S``), recorded under their own keys.
# Stage 10's blocking checks themselves are not here: transform_verification.py
# ends with 0 and leaves them in its result. Nor is the names check: it runs
# inside other tools and leaves its record for ``record --names``.
STOPPING_CHECK_ENDINGS = {
    "skills/utadoli/scripts/check_run_consistency.py":
        (1, "--consistency", ("consistency/", "verification/")),
    "skills/utadoli/scripts/check_declared_vs_built.py":
        (3, "--declared-vs-built", ("scope/", "verification/declared-vs-built/")),
    "skills/utadoli/scripts/check_spdx_ids.py":
        (3, "--spdx-ids", ("spdx-ids/",)),
}


def check_ending(tool, code):
    """``(record option, key prefixes)`` when a stopping check's ending is a
    stop, or None."""
    given = STOPPING_CHECK_ENDINGS.get(tool)
    if given is None or code != given[0]:
        return None
    return given[1], given[2]


def call_made_by(key, tool, target, after):
    """The stage a failed call's stop names as the one that made the fault.

    A script inside a stage's skill is that stage's; a record's format is its
    stage's. Anything else -- the orchestrator's scripts, run.sh, the machine --
    is the stage the run stopped after, which is what a re-run starts again.
    """
    made_by = entry(key)[1]
    if made_by is not None:
        return made_by
    if key == "call/output-fails-its-format":
        return TOOL_WRITTEN_RECORDS[final_path(target)]
    if key == "call/tool-crashed":
        match = _STAGE_SKILL.match(tool or "")
        if match and match["stage"] in STAGE_ORDER:
            return match["stage"]
    if after not in STAGE_ORDER:
        raise UnknownCheck(f"{after!r} is not a stage name")
    return after
