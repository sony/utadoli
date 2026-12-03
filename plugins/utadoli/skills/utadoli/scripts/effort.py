#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The settings a run is carried under: read them, and judge the start-up gate.

Two settings decide the conditions of a run: the model, and the reasoning effort.
Both are specified in the orchestrator's own frontmatter -- ``model:`` and
``effort:``, the conditions a run is measured under -- and the start-up gate
checks the model first. The order is not a preference: the effort levels are
calibrated per model, so the same ``effort:`` does not mean the same amount of
thinking on a different model, and confirming the level before the model
confirms nothing.

**Only the effort can be read from the environment.** There is no variable that
carries the model, so this file reads the effort itself and takes the model from
the caller, which reads it out of its own context (``--model-id``). Leaving the
flag off is not a way past the gate: an unnamed model is treated as unconfirmable
and stops, the way an unreadable effort does.

**Both are compared only in Claude Code.** ``model:`` and ``effort:`` are keys
Claude Code reads and other agents skip, and the values in them are Claude Code's
names. In another agent they are a reference: the gate passes once the model is
named, and section 2 records the model and the setting as stated. Which runtime
it is comes from ``observed_runtime``.

Three places check that a run's effort is actually as specified, and they do not
all run in the same place:

  the start-up gate (section 0)    on the host, before anything else
  ``manifest.py set-operator``     in the pinned container, end of section 2
  ``manifest.py preconditions``    in the pinned container, before every stage

So the reading lives here, in the one file all three import, instead of being
written out again in each of them -- ``run_paths.py`` holds the address rules for
the same reason. The two in the container can read it at all only
because ``containers/run.sh`` names ``CLAUDE_EFFORT`` among docker's arguments:
docker hands nothing through unless it is named, and without the name both of
those readings fall back to what the person said -- the very answer the reading
exists to check.

**The gate's reading is certain on one side only.** A frontmatter ``effort:``
holds for the turn a person invokes the skill by name and no longer, so a value
read in that turn may be the pin rather than the session. But the pin's value
*is* the specified value, so a pin can only ever make a setting look as
specified -- it cannot invent a disagreement. Hence:

  a value that disagrees      no pin is in play; this is the session (certain)
  the specified value         genuine, or a pin reflected back (cannot be told apart)

The gate stops on the first and passes on the second. What catches a pin
reflected back is ``set-operator``, which cannot run in the same turn: section 2
opens with the interview and does not open the run until the person has replied,
so the pin has lapsed by then and the reading is the session's own.

**One more thing is read here, and it is not judged: where the operator's own
settings live**. A run carried in someone's configured environment and
a run carried in a bare one are not the same run, and nothing in the record said
which it was. The reading sits beside the effort's because it is the same kind of
thing -- a fact about the environment that only the environment can answer -- and
because both travel into the container through the same line of ``run.sh``. It is
read and recorded, never compared against a specified value: a person using this
pipeline for their own work runs it in their own environment, and refusing that
would refuse the ordinary case.

Interpreter: standard library only. The same file runs on the host (the gate) and
inside the container (the manifest's own calls), unchanged.

CLI: ``effort.py gate [--model-id ID] [--skill-md PATH]``
     ``effort.py claude-md-excludes [--config-dir DIR]`` (host; ``containers/run.sh``)
Exit: 0 pass (say one line and carry on) / 3 ask (stop, say the screen printed
      between ``screen:`` and ``screen: end``, wait) / 2 usage.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


EFFORT_ENV = "CLAUDE_EFFORT"

# Whether the run is carried in Claude Code at all. The frontmatter's ``model:``
# and ``effort:`` are keys Claude Code reads and other agents skip, and the
# levels and the model family they name are Claude Code's: in another agent they
# are a reference, not a condition, so they are compared only here. Claude Code
# documents this variable, in its list of environment variables, as set to 1 in
# every subprocess it spawns.
RUNTIME_ENV = "CLAUDECODE"
RUNTIME_CLAUDE_CODE = "claude-code"
RUNTIME_OTHER = "other"

# Where the runtime keeps the operator's own configuration -- their hooks, notes,
# memories, skills and permissions. Named here for the same reason
# EFFORT_ENV is: the reading happens in more than one place, and a variable name
# written twice is one that can be changed once.
CONFIG_DIR_ENV = "CLAUDE_CONFIG_DIR"

# Whether the runtime was told not to read the operator's instruction documents
# (their `CLAUDE.md` and everything it imports). Named alongside CONFIG_DIR_ENV
# because it covers the one thing that one does not: pointing the configuration
# elsewhere moves the hooks, the memories, the skills and the permissions, and
# leaves the instruction documents in force (the runtime's own code shows it:
# the three functions that load them short-circuit on this variable). The run
# records which of the two it had, so its record says whether the operator's own
# settings were read. The variable also stops the runtime's automatic memory
# (CLAUDE_MD_EXCLUDES_ENV below is the setting that keeps only the documents out);
# it is read whenever it is set, so a run opened with it says so.
INSTRUCTION_DOCS_ENV = "CLAUDE_CODE_DISABLE_CLAUDE_MDS"

# Values that mean "off" when the variable is set at all. Kept here rather than
# in the caller because the reading happens in more than one place, and because
# the rule itself is a guess at another program's coercion -- which is exactly why
# the value read is recorded next to the judgement, never instead of it.
INSTRUCTION_DOCS_OFF_VALUES = ("", "0", "false", "no")

# Which instruction documents the operator's settings tell the runtime to skip --
# the `claudeMdExcludes` setting, read from the settings file in the settings
# directory. This keeps the operator's documents out while leaving the runtime's
# automatic memory on, which the variable above would also stop; a person using
# this pipeline has that memory switched on, so a run without it does not run
# under their conditions.
#
# The setting lives in a file, not in a variable, and the pinned container is not
# handed the settings directory, so the file is read on the host -- by
# `containers/run.sh`, through `claude-md-excludes` below -- and the value travels
# in as the variable named here. The variable is this pipeline's own: run.sh sets
# it afresh on every call (or clears it), so a value inherited from the caller's
# environment never reaches the container in its place.
CLAUDE_MD_EXCLUDES_ENV = "UTADOLI_CLAUDE_MD_EXCLUDES"
CLAUDE_MD_EXCLUDES_KEY = "claudeMdExcludes"

# The prefix the runtime puts in front of a model identifier
# (``claude-<family>-<generation>``).
# Like LEVELS below, this is the runtime's own shape and not this pipeline's to
# define: it is here so that a name given either as an identifier or as the
# display name it is shown under breaks down the same way. It is not a
# copy of the specified value -- that is read from the frontmatter.
VENDOR = "claude"

# Shallowest first. This order is the only thing that gives "above" and "below"
# their meaning. The names are the runtime's own setting values, not this
# pipeline's to define, so a name that is absent here is not an error -- it is a
# level this file has not been told about, and the gate says so rather than
# guessing which side of the band it fell on.
LEVELS = ("low", "medium", "high", "xhigh", "max")


def observed_effort():
    """The setting actually in force, as the runtime exposes it.

    Readable from the orchestrator's own shell and from a delegated subagent,
    both returning the session's value, and from inside the pinned container,
    where it is readable only because ``run.sh`` passes it through. Returns None where the runtime does not
    expose it -- a run there records what the person said instead, and is not
    stopped.
    """
    return os.environ.get(EFFORT_ENV) or None


def observed_runtime_env():
    """The value the runtime was given for RUNTIME_ENV, as read, or None."""
    return os.environ.get(RUNTIME_ENV)


def observed_runtime():
    """Which runtime this is: RUNTIME_CLAUDE_CODE or RUNTIME_OTHER.

    Claude Code when RUNTIME_ENV is set, **or** when the effort is readable: only
    Claude Code hands EFFORT_ENV to a subprocess, so either one is enough. The two
    ways of being wrong are not equal, and taking either signal leans to the safe
    one. Called Claude Code in another agent, the gate compares and stops, and the
    person can still carry on off-spec with a reason -- a round trip lost. Called
    another agent in Claude Code, nothing is compared, and a run on the wrong model
    goes through recorded only as "other" -- a condition changed without a stop.

    Reachable in the container only because ``containers/run.sh`` names the
    variable among docker's arguments, as it does for the effort.
    """
    if observed_runtime_env() or observed_effort():
        return RUNTIME_CLAUDE_CODE
    return RUNTIME_OTHER


def observed_config_dir():
    """Where the operator's own settings live, if a place was named.

    Returns the directory the runtime was pointed at, or None when nothing was
    named -- which is what "the default" means here. It is not a path comparison:
    inside the pinned container ``HOME`` is ``/tmp``, so the runtime's own default
    location cannot be resolved from in there, and a reading that pretended to
    resolve it would be inventing the answer.

    Reachable in the container only because ``containers/run.sh`` names the
    variable among docker's arguments, exactly as it does for the effort. Were
    that line to go, this would read None everywhere and every run would look as
    though it had been carried under the default -- the same shape of silence the
    effort's reading falls into without its name there, so that line in
    run.sh's argument list has to stay.
    """
    return os.environ.get(CONFIG_DIR_ENV) or None


def observed_instruction_docs_env():
    """The value the runtime was given for INSTRUCTION_DOCS_ENV, as read.

    Returns the string exactly as it stands, or None when the variable names
    nothing -- which is the ordinary case, and the case a person running this
    pipeline for their own work is in.

    The raw value is returned rather than a verdict because whether the runtime
    treats a given string as "on" is that program's business, not this one's:
    `instruction_docs_disabled` below states this file's rule for reading it, and
    the manifest keeps both, so a reader who disagrees with the rule can still
    see what was there.

    Travels into the pinned container only because ``containers/run.sh`` names it
    among docker's arguments, for the same reason the effort and the settings
    directory do -- and that argument has to stay in the list, because a
    variable that stopped travelling would read as absent here and every run
    would look like one carried with the documents in force.
    """
    return os.environ.get(INSTRUCTION_DOCS_ENV)


def instruction_docs_disabled(value=None):
    """Whether the instruction documents were kept out of the run's session.

    `value` is what `observed_instruction_docs_env` returned; passing nothing
    reads it. None (the variable names nothing) and the values in
    INSTRUCTION_DOCS_OFF_VALUES are false -- everything else is true.

    This is a judgement about another program's behaviour, so it is recorded
    beside the value it was made from and never on its own.
    """
    if value is None:
        value = observed_instruction_docs_env()
    if value is None:
        return False
    return value.strip().lower() not in INSTRUCTION_DOCS_OFF_VALUES


def read_claude_md_excludes(config_dir=None):
    """The `claudeMdExcludes` value in the settings directory's settings file.

    Runs on the host only (`containers/run.sh` calls it through
    `claude-md-excludes`). `config_dir` is where the runtime keeps its settings;
    passing nothing takes it from CONFIG_DIR_ENV, and from the runtime's own
    default (`~/.claude`) when that names nothing -- on the host that default is a
    real place, unlike inside the container (see `observed_config_dir`).

    Returns the value exactly as written (a list, normally of path patterns), or
    None when the file, or the key in it, is absent or the file cannot be read as
    JSON. Only this one file is read: the setting can also sit in a project's own
    settings, and those are not read here -- the field says what the settings
    directory told the runtime, which is what a clean re-run sets.
    """
    if config_dir is None:
        config_dir = os.environ.get(CONFIG_DIR_ENV) or str(Path.home() / ".claude")
    try:
        doc = json.loads((Path(config_dir) / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    return doc.get(CLAUDE_MD_EXCLUDES_KEY)


def observed_claude_md_excludes():
    """The `claudeMdExcludes` value run.sh read on the host, as it arrived.

    Returns the decoded value, or None when the variable names nothing -- the file
    had no such setting, or run.sh was not the way in. The two look the same here;
    that is the same hole the other readings have, and it stays closed only
    while run.sh's arguments name the variable.
    """
    raw = os.environ.get(CLAUDE_MD_EXCLUDES_ENV)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        # Not something run.sh writes. Kept as the string it was, so a reader sees
        # what arrived rather than a null that would read as "no setting".
        return raw


def cmd_claude_md_excludes(args):
    """Print the host's `claudeMdExcludes` as one line of JSON, or nothing."""
    value = read_claude_md_excludes(args.config_dir)
    if value is not None:
        print(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
    return 0


def specified_effort(skill_md=None):
    """The setting this run is specified to run under, read from the orchestrator's
    own frontmatter -- not held here.

    Several places move together when the band changes (the orchestrator's
    frontmatter and ``compatibility:``, and the pipeline's frontmatters). A copy
    in this file would be one more place to forget, so the value is read from
    one that is already canon, the way ``preflight.py`` reads the plugin version
    out of ``plugin.json`` instead of restating it. Returns None when it cannot
    be read -- then nothing is compared and nothing is stopped, except at the
    gate, which has nothing to judge and so asks.
    """
    return _frontmatter_value("effort", skill_md)


def skill_md_path(skill_md=None):
    """Where the specified values are read from: the orchestrator's own SKILL.md
    unless the caller names another one (tests, and a non-standard layout)."""
    if skill_md:
        return Path(skill_md)
    return Path(__file__).resolve().parent.parent / "SKILL.md"


def _frontmatter_value(key, skill_md=None):
    """One top-level frontmatter value of the orchestrator's SKILL.md, or None.

    Both specified values are read the same way, from the same file, so the
    reading is written once here rather than twice.
    """
    try:
        text = skill_md_path(skill_md).read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 3)
    if end < 0:
        return None
    for line in text[4:end].splitlines():
        # Top-level keys only: an indented key belongs to something else.
        if line.startswith(key + ":"):
            return line.split(":", 1)[1].strip() or None
    return None


def specified_model(skill_md=None):
    """The model this run is specified to run on, read from the orchestrator's own
    frontmatter -- not held here, for the same reason the band is not.

    Returns None when it cannot be read; the gate then has nothing to judge and
    so stops, saying that the tool failed to reach its own canon rather than
    anything about the person's setting.
    """
    return _frontmatter_value("model", skill_md)


def model_tokens(name):
    """A model name broken into its comparable pieces, vendor prefix dropped.

    The same name arrives in two shapes -- the identifier
    (``claude-<family>-<generation>``) and the display name it is shown under
    ("<Family> <generation>") -- and the caller reads whichever its own context
    gives it. Both come apart into the same pieces, so neither shape has to be the
    one that is written down.
    """
    if not name:
        return ()
    pieces = [p for p in re.split(r"[^0-9a-z]+", name.lower()) if p]
    if pieces and pieces[0] == VENDOR:
        pieces = pieces[1:]
    return tuple(pieces)


def model_family(name):
    """The family a model belongs to: the first piece of its name that is not a
    number. The identifier and the display name of one model both give the same
    answer, and a name that has no such piece gives None -- a shape this file
    cannot judge.
    """
    for piece in model_tokens(name):
        if not piece.isdigit():
            return piece
    return None


def classify_model(observed, specified):
    """The relation between the model in force and the one specified, in one word.

    unreadable     the caller did not say which model it is running on
    unspecified    the frontmatter's ``model:`` could not be read, or not parsed
    unknown-shape  the name given has no family in it, so there is nothing to
                   compare -- stop rather than guess
    as-specified   they agree
    off-spec       they do not

    **How they are compared depends on how the specified value is written.** An
    alias -- one piece, no generation -- names a family, so the family is what is
    compared and a new generation inside that family keeps passing without this
    file being edited. A full identifier names one model, so all of it is
    compared. Writing the alias therefore says "this family, whichever generation
    is current", which is what the frontmatter means by it.
    """
    if not observed:
        return "unreadable"
    spec_pieces = model_tokens(specified)
    if not spec_pieces:
        return "unspecified"
    if model_family(observed) is None:
        return "unknown-shape"
    if len(spec_pieces) == 1:
        return "as-specified" if model_family(observed) == spec_pieces[0] else "off-spec"
    return "as-specified" if model_tokens(observed) == spec_pieces else "off-spec"


def classify(observed, specified):
    """The relation between what is in force and what is specified, in one word.

    unreadable     the runtime does not expose the setting here
    unspecified    the frontmatter's ``effort:`` could not be read
    unknown-level  one of the two is not in LEVELS, so there is no above or below
    as-specified   they agree
    below-spec     what is in force is shallower than what is specified
    above-spec     deeper. Not a lesser fault: the band is the condition the run
                   is measured under, not a floor, and a development
                   session reaching for a run is exactly how this happens
    """
    if not observed:
        return "unreadable"
    if not specified:
        return "unspecified"
    if observed == specified:
        return "as-specified"
    if observed not in LEVELS or specified not in LEVELS:
        return "unknown-level"
    return "below-spec" if LEVELS.index(observed) < LEVELS.index(specified) else "above-spec"


# The only state the gate lets through. Every other one -- shallower, deeper, or
# not confirmable -- stops and asks. Asking is the safe side: it costs a round
# trip, never a wrong pass.
GATE_PASS = frozenset({"as-specified"})

# What the caller should do. These lines are for the caller, not the person: what
# the person reads when the gate stops is the screen below (STOP_SCREEN), whose
# sentences this tool holds.
GUIDANCE = {
    "as-specified":
        "pass; say the reading in one line and carry on into section 1. Saying it "
        "even when nothing is wrong is what keeps a gate that has quietly stopped "
        "working distinguishable from one that found nothing to say",
    "below-spec":
        "certain reading (a pin can only make a setting look as specified, never "
        "unlike it), so stop, ask the person to paste the line below, and wait",
    "above-spec":
        "certain reading, and a departure in its own right -- the band is the "
        "condition the run is measured under, not a floor. Stop, say "
        "which way it is off, and ask for the line below",
    "unreadable":
        "nothing can be confirmed here. Stop and ask for the line below",
    "unspecified":
        "nothing to compare against. The band lives in the frontmatter, so this is "
        "the tool failing to reach its own canon rather than anything about the "
        "person's setting: stop and say so plainly",
    "unknown-level":
        "one of the two values is not a level this file knows, so above and below "
        "cannot be decided. Stop and ask; if the runtime has a level this file "
        "does not list, say that this version of the plugin does not know it",
}

# The same, for the model. There is no "shallower" or "deeper" here: a model
# either is the specified one or is not, so one word covers every departure.
MODEL_GUIDANCE = {
    "as-specified":
        "pass; say the model in the same line as the effort and carry on. It is "
        "said even when nothing is wrong for the same reason the effort is",
    "off-spec":
        "certain reading in the direction that matters (a frontmatter pin carries "
        "the specified value, so it can only make a model look as specified). "
        "Stop, name both models, ask for the line below, and wait",
    "unreadable":
        "the caller did not say which model it is running on, so nothing can be "
        "confirmed. Stop and ask -- leaving the flag off is not a way through",
    "unspecified":
        "nothing to compare against. The model lives in the frontmatter, so this "
        "is the tool failing to reach its own canon rather than anything about "
        "the person's setting: stop and say so plainly",
    "unknown-shape":
        "the name given has no family in it, so there is nothing to compare. Stop "
        "and ask; if the runtime names models in a shape this file does not know, "
        "say that this version of the plugin does not know it",
}

# The screen the person reads when the gate stops. The sentences are the tool's,
# for the reason the stop screens' are (stop-sentences.md, Why the tool holds
# them rather than the orchestrator): a screen written fresh each run drifts. A
# run whose gate had stopped added a paragraph of its own, which offered to
# answer the request directly and named the package's licence before anything
# had been fetched or scanned. The caller says these paragraphs in the person's
# language, in the order printed, and adds none.
#
# One sentence per state that stops, saying what was read and which way it is
# off; the slots are the reading, the specified value, and the file the values
# are read from.
STOP_MODEL = {
    "off-spec":
        "This session is on the model `{observed}`. This run needs the model "
        "`{spec}`.",
    "unreadable":
        "It could not be checked which model this session is on. This run needs "
        "the model `{spec}`.",
    "unknown-shape":
        "This session is on the model `{observed}`, a name this version of utadoli "
        "cannot compare. This run needs the model `{spec}`.",
    "unspecified":
        "This version of utadoli could not read which model it needs from its own "
        "file ({where}). This is a fault in utadoli, not in your settings.",
}
STOP_EFFORT = {
    "below-spec":
        "The reasoning effort of this session is `{observed}`, below the `{spec}` "
        "this run needs.",
    "above-spec":
        "The reasoning effort of this session is `{observed}`, above the `{spec}` "
        "this run needs. A higher setting is not better here: this run is "
        "measured at `{spec}`.",
    "unreadable":
        "This session does not show its reasoning effort, so it could not be "
        "checked. This run needs `{spec}`.",
    "unknown-level":
        "The reasoning effort of this session is `{observed}`, a level this "
        "version of utadoli does not know. This run needs `{spec}`.",
    "unspecified":
        "This version of utadoli could not read which reasoning effort it needs "
        "from its own file ({where}). This is a fault in utadoli, not in your "
        "settings.",
}
STOP_SCREEN = {
    "not-started":
        "The run has not started. Nothing has been fetched, scanned or written.",
    "ask.one": "Please run the line below, then send a word saying you did.",
    "ask.more": "Please run the lines below, then send a word saying you did.",
    "wake":
        "Typing the lines alone does not reach me, so the run starts on your word.",
    # What the person needs to choose here is the cost of going on as they are:
    # one more stop, in section 2, where set-operator asks for the reason. Where
    # the reason is kept and how the draft works, that stop's own screens say
    # (gates.md, When the setting is not the specified one), so they are not
    # said twice. Nothing in the set writes the departure into a report, so the
    # screen does not promise one.
    "as-is":
        "If you would rather run at the current settings, say so. Before the run "
        "starts on the package, it stops once more and asks you why.",
    "no-way-on":
        "Nothing you can type fixes this. This version of utadoli cannot go on "
        "here; a fixed version is what lets it.",
}
# The states no setting the person types can fix (gates.md, Two more shapes stop
# here): no line to paste, and no offer to run as they are, since section 2 stops
# on them too.
NO_WAY_ON_MODEL = frozenset({"unknown-shape", "unspecified"})
NO_WAY_ON_EFFORT = frozenset({"unspecified"})
SCREEN_OPEN = ("screen: say the paragraphs below, up to \"screen: end\", in the "
               "person's language, in this order, adding none and dropping none; "
               "put the command lines up exactly as printed, flush left. Nothing "
               "else goes in this reply")
SCREEN_CLOSE = "screen: end"


def stop_screen(model_state, effort_state, model_id, effort_observed,
                model_spec, effort_spec, where, lines):
    """The paragraphs of the screen the gate puts up when it stops, in order.

    First that the run has not started, then what is off -- the model before the
    effort, for the reason the gate judges them in that order -- then the lines
    to paste with the request around them. A setting that is as specified gets no
    sentence, as it gets no line.
    """
    # A value that could not be read out of the frontmatter is said as such,
    # whatever the reading: a sentence naming what the run needs has nothing to
    # name.
    if not model_spec and model_state not in GATE_PASS:
        model_state = "unspecified"
    if not effort_spec and effort_state not in GATE_PASS:
        effort_state = "unspecified"
    off = []
    if model_state not in GATE_PASS:
        off.append(STOP_MODEL[model_state].format(
            observed=model_id, spec=model_spec, where=where))
    if effort_state not in GATE_PASS:
        off.append(STOP_EFFORT[effort_state].format(
            observed=effort_observed, spec=effort_spec, where=where))
    paragraphs = [STOP_SCREEN["not-started"], "\n".join(off)]
    if model_state in NO_WAY_ON_MODEL or effort_state in NO_WAY_ON_EFFORT:
        paragraphs.append(STOP_SCREEN["no-way-on"])
        return paragraphs
    if lines:
        paragraphs.append(STOP_SCREEN["ask.one" if len(lines) == 1 else "ask.more"])
        paragraphs.append("\n".join(lines))
        paragraphs.append(STOP_SCREEN["wake"] + "\n" + STOP_SCREEN["as-is"])
    else:
        paragraphs.append(STOP_SCREEN["as-is"])
    return paragraphs


def cmd_gate(args):
    """What the start-up gate should do, before the first output of the run.

    Reading before asking is the whole point: asking every time would cost a
    round trip even from someone whose setting is already right, and would
    confirm only that a reply came back rather than that the setting is in.

    **The model is judged first.** Effort levels are calibrated per model, so the
    specified band means one amount of thinking on the specified model and another
    somewhere else; confirming the band before the model confirms nothing. Both
    have to agree for the gate to open, and the lines the person is asked to paste
    come out in the same order.
    """
    model_spec = specified_model(args.skill_md)
    effort_spec = specified_effort(args.skill_md)
    runtime = observed_runtime()
    print(f"runtime: {runtime} -- {RUNTIME_ENV}="
          f"{observed_runtime_env()!r}, {EFFORT_ENV}={observed_effort()!r}")
    if runtime != RUNTIME_CLAUDE_CODE:
        return _gate_other_runtime(args.model_id, model_spec, effort_spec)
    model_state = classify_model(args.model_id, model_spec)
    effort_observed = observed_effort()
    effort_state = classify(effort_observed, effort_spec)

    where = skill_md_path(args.skill_md)
    if model_state == "unreadable":
        model_detail = f"not stated by the caller, specified {model_spec or 'unknown'}"
    elif model_state == "unspecified":
        model_detail = f"in force {args.model_id}, no model: read from {where}"
    else:
        model_detail = f"in force {args.model_id}, specified {model_spec}"
    print(f"model: {model_state} -- {model_detail}")
    print(f"model: {MODEL_GUIDANCE[model_state]}")

    if effort_state == "unreadable":
        effort_detail = (f"{EFFORT_ENV} is not exposed here, "
                         f"specified {effort_spec or 'unknown'}")
    elif effort_state == "unspecified":
        effort_detail = f"in force {effort_observed}, no effort: read from {where}"
    else:
        effort_detail = f"in force {effort_observed}, specified {effort_spec}"
    print(f"effort: {effort_state} -- {effort_detail}")
    print(f"effort: {GUIDANCE[effort_state]}")

    # Only the values that are actually off get a line: a person handed a line for
    # a setting that was already right cannot tell which one the gate stopped on.
    lines = []
    if model_state not in GATE_PASS and model_state not in NO_WAY_ON_MODEL and model_spec:
        lines.append(f"/model {model_spec}")
    if effort_state not in GATE_PASS and effort_spec:
        lines.append(f"/effort {effort_spec}")
    passes = model_state in GATE_PASS and effort_state in GATE_PASS
    if not passes:
        # The command lines are printed inside the screen, flush left, so the
        # caller can hand them over as they stand. A line the caller types itself
        # picks up the indentation of whatever frame it is sitting in, and a slash
        # command with a space in front of it is not a command -- it arrives as
        # prose, the setting does not change, and the person who pasted it cannot
        # tell.
        print(SCREEN_OPEN)
        print("\n\n".join(stop_screen(model_state, effort_state, args.model_id,
                                      effort_observed, model_spec, effort_spec,
                                      where, lines)))
        print(SCREEN_CLOSE)
    return 0 if passes else 3


def _gate_other_runtime(model_id, model_spec, effort_spec):
    """The gate outside Claude Code: nothing is compared, and the model is named.

    The frontmatter's values are Claude Code's recommendation:
    another agent names its models and its reasoning settings in its own words, so
    comparing them against the frontmatter's values would stop every run there and
    leave only the off-spec reason as a way through. What still holds is that the
    run says what it was carried under, so the model has to be named here as it
    does in Claude Code, and section 2 records both.
    """
    print(f"runtime: {RUNTIME_GUIDANCE}")
    print(f"runtime: the recommended values for Claude Code are model "
          f"{model_spec or 'unknown'}, effort {effort_spec or 'unknown'}")
    if not model_id:
        print(f"model: {MODEL_GUIDANCE['unreadable']}")
        return 3
    print(f"model: named -- in force {model_id}, recorded in section 2, not compared")
    print("effort: not compared -- this runtime's reasoning setting, if it has "
          "one, is stated in section 2 and recorded as stated")
    return 0


# What the caller should do outside Claude Code, in one line.
RUNTIME_GUIDANCE = (
    "not Claude Code, so the frontmatter's model: and effort: are a reference "
    "here, not a condition. Pass; say in one line that this is not Claude Code, "
    "that the model and the reasoning setting are yours to choose for this agent, "
    "and that section 2 records the ones in use")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gate", help="what the start-up gate should do (section 0)")
    g.add_argument("--model-id",
                   help="the model the caller is running on, as its own context "
                        "names it -- either the identifier or the display name; no "
                        "variable carries it, so the caller has to say. Left off, "
                        "the model cannot be confirmed and the gate stops")
    g.add_argument("--skill-md",
                   help="read the specified value from this SKILL.md rather than "
                        "the orchestrator's own (tests, and a non-standard layout)")
    g.set_defaults(func=cmd_gate)
    x = sub.add_parser("claude-md-excludes",
                       help="print the settings directory's claudeMdExcludes as "
                            "JSON, or nothing (host only; containers/run.sh)")
    x.add_argument("--config-dir",
                   help="read this settings directory rather than the one the "
                        "environment names (tests)")
    x.set_defaults(func=cmd_claude_md_excludes)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
