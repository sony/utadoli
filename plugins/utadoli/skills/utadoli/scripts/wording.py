#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The wording a person confirmed, read one way.

A gate's recorded sentences live in one file the person edits. The
orchestrator drafts it at ``<run>/.side/<stage>-wording.yaml``, the person opens
it, changes what they want to change, saves, and says it is confirmed, and
``place_in_run.py`` puts it at ``<run>/overrides/<stage>-wording.yaml``, the copy
the records name (a model writes only drafts).
**Saving without a change is a confirmation too** -- choosing the draft is a
judgement. **It is not the person's sentence, though**: the run wrote it. So the
draft is placed too, before the person is asked, at
``<run>/overrides/<stage>-wording.drafted.yaml`` (``drafted_path``), and every
record of a confirmed sentence says whether it is still the run's draft
(``kept_as_drafted``). Without that, a draft saved unchanged would stand in the
records, and in the report, as wording the person wrote.

**A draft can hold the person's own words, though**: they give a sentence in
the conversation and the run types it in, or they say what a sentence is to say
and the run rewrites it. Comparing the two files cannot see that -- the bytes
are the run's either way -- and recording such a sentence as the run's draft
says something untrue in the other direction. **Only the person can say it**, so
they say it in the file they confirm, on one line beside the wordings::

    my_own_words: [gate-question-4, ack-scope-of-signature.note]

Each entry is a wording's name, or ``name.field`` for one of a mapping's two
sentences. A sentence named there and left as the run typed it is recorded as
the person's own words, typed in by the run (``given_by_person``); one they
changed is theirs anyway. **The draft never carries the line**: the run writing
it would be the run saying the words are the person's -- the claim this file
exists to keep out of the run's hands -- so a draft that carries it is refused
(``load_drafted``), and the line counts only as the person added it.

The file maps names to sentences::

    schema_version: "1"
    wordings:
      gnat-exception-ten-files: |
        Reviewed at the conclusion gate as one decision over ten files ...
      ack-scope-of-signature:
        item: The concluded licence of the unit you provide is Zlib.
        note: |
          ...

A value is either the sentence itself, or a mapping of field name to sentence.
The second form is for one confirmation carrying two sentences -- the signature's
acknowledged points hold a one-line heading (``item``) and a note -- and is the
same shape the usage items have.

**Every reader of a confirmed sentence comes through here**: with two forms in
the file, a reader that handles one of them silently mishandles the other. Here
a mapping asked for as a plain string, or a field a mapping does not carry,
raises rather than returning something plausible (fail closed).

What this module does not do: judge the wording. That is the person's, at the
gate.

Importable only; no CLI. Needs PyYAML.
"""
from pathlib import Path

SCHEMA_VERSION = "1"

# The confirmed file is ``<stage>-wording.yaml``; the run's draft of it is kept
# beside it under this ending. Named once here, so the tools that fill, render and
# check cannot look for it in two places.
DRAFTED_SUFFIX = ".drafted.yaml"


class WordingError(Exception):
    """The file, or a reference into it, is not something we can read."""


def load(path):
    """``{name: value}`` from a wordings file, where value is str or dict.

    Refuses a file whose ``wordings`` is missing or empty: an empty file at a
    gate means nothing was confirmed, and treating that as "no sentences to
    write" would let a gate close having recorded nothing the person said.
    """
    # A missing PyYAML is not a WordingError: it says nothing about the file,
    # only about the interpreter. Turned into one, it would reach the checks as
    # a finding of the run's records -- check_run_consistency.py ending 1
    # ("inconsistent") -- and the exit hook would hold that line as a stop to
    # record, which a clean re-run over the same report leaves nothing to record
    # from. Left as ImportError, it ends the call as a fault of the tool
    # (containers/entry.py: exit 70).
    import yaml
    try:
        doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        raise WordingError(f"cannot read {path}: {error}") from error
    except yaml.YAMLError as error:
        raise WordingError(
            f"{path} is not valid YAML -- the person's editor left it broken, and "
            f"nothing is written until it parses: {error}") from error
    if not isinstance(doc, dict):
        raise WordingError(f"{path} does not hold a mapping at the top level")
    version = doc.get("schema_version")
    if version != SCHEMA_VERSION:
        raise WordingError(
            f"{path} declares schema_version {version!r}; this reader knows "
            f"{SCHEMA_VERSION!r}")
    wordings = doc.get("wordings")
    if not isinstance(wordings, dict) or not wordings:
        raise WordingError(
            f"{path} carries no wordings -- a gate that confirmed nothing has "
            f"nothing to record")
    for name, value in wordings.items():
        if isinstance(value, str):
            if not value.strip():
                raise WordingError(f"{path}: wording {name!r} is empty")
            continue
        if isinstance(value, dict):
            if not value:
                raise WordingError(f"{path}: wording {name!r} carries no fields")
            for field, text in value.items():
                if not isinstance(text, str) or not text.strip():
                    raise WordingError(
                        f"{path}: wording {name!r} field {field!r} is not a "
                        f"sentence")
            continue
        raise WordingError(
            f"{path}: wording {name!r} is neither a sentence nor a mapping of "
            f"field to sentence")
    _own_words(doc, wordings, path)
    return wordings


# The line on which the person names the sentences that are their own words,
# typed in by the run. Named once here.
OWN_WORDS_KEY = "my_own_words"


def _own_words(doc, wordings, path):
    """The sentences the file names as the person's own words, as ``(name, field)``.

    ``field`` is ``None`` for an entry that names a whole wording. Refuses an entry
    that names nothing the file carries: a line the person wrote that reaches no
    sentence would be a statement of theirs thrown away without a word.
    """
    entries = doc.get(OWN_WORDS_KEY)
    if entries is None:
        return set()
    if not isinstance(entries, list):
        raise WordingError(
            f"{path}: {OWN_WORDS_KEY} is not a list of wording names (write it as "
            f"{OWN_WORDS_KEY}: [name, name.field])")
    out = set()
    for entry in entries:
        if not isinstance(entry, str) or not entry.strip():
            raise WordingError(f"{path}: {OWN_WORDS_KEY} holds {entry!r}, not a name")
        name, _, field = entry.strip().partition(".")
        if name not in wordings:
            raise WordingError(
                f"{path}: {OWN_WORDS_KEY} names {name!r}, and the file carries no "
                f"wording of that name")
        value = wordings[name]
        if field:
            if not isinstance(value, dict) or field not in value:
                raise WordingError(
                    f"{path}: {OWN_WORDS_KEY} names {entry!r}, and {name!r} carries "
                    f"no field {field!r}")
            out.add((name, field))
        else:
            out.add((name, None))
    return out


def own_words(path):
    """``{(name, field)}`` the file names as the person's own words.

    ``field`` is ``None`` when the entry names the whole wording. Reads and refuses
    the file the way ``load`` does.
    """
    import yaml
    wordings = load(path)
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return _own_words(doc, wordings, path)


def text_of(wordings, name, field):
    """The sentence a reference points at.

    ``field`` is the field the sentence is going into (``note``, ``comment``,
    ``item``). A plain-string wording answers whichever field asks for it -- it
    carries one sentence, so there is nothing to pick. A mapping answers only
    the field it holds.
    """
    if name not in wordings:
        raise WordingError(
            f"no wording named {name!r} -- the file the person confirmed does "
            f"not carry it, and a sentence nobody confirmed is not written")
    value = wordings[name]
    if isinstance(value, str):
        return value
    if field not in value:
        raise WordingError(
            f"wording {name!r} carries no {field!r} (it has "
            f"{', '.join(sorted(value))})")
    return value[field]


def references(wordings):
    """Every ``(name, field)`` a reference could point at.

    A plain-string wording answers any field, so its field is ``None``. The
    caller uses this to find sentences the person confirmed that no reference
    picked up -- a confirmation that reaches no artifact is a confirmation that
    was thrown away.
    """
    out = set()
    for name, value in wordings.items():
        if isinstance(value, str):
            out.add((name, None))
        else:
            for field in value:
                out.add((name, field))
    return out


# The file whose points the signer acknowledges, and what makes a wording one of
# them: a heading (``item``). A check's sentence, in the same file, is a plain one.
# Named once here, for the signing screen, the signature record and the closing check.
POINTS_FILE = "overrides/verification-wording.yaml"


def points(wordings):
    """The names of the points the signer acknowledges, in the file's order."""
    return [name for name, value in wordings.items()
            if isinstance(value, dict) and "item" in value]


def unused(wordings, used):
    """The references in the file that ``used`` did not cover, sorted."""
    return sorted(references(wordings) - set(used))


def drafted_path(confirmed):
    """Where the run's draft of a confirmed file is kept: beside it.

    ``overrides/conclusion-wording.yaml`` -> ``overrides/conclusion-wording.drafted.yaml``.
    Works on a ``Path`` or on a run-relative string, and returns the same kind.
    """
    text = str(confirmed)
    if not text.endswith(".yaml") or text.endswith(DRAFTED_SUFFIX):
        raise WordingError(
            f"{text} is not a confirmed wording file (<stage>-wording.yaml), so it "
            f"has no draft beside it")
    drafted = text[:-len(".yaml")] + DRAFTED_SUFFIX
    return type(confirmed)(drafted) if isinstance(confirmed, Path) else drafted


def load_drafted(confirmed):
    """The run's draft of a confirmed file, read like the file itself.

    Refuses when it is missing. The draft is placed before the person is asked;
    without it nothing can tell a sentence the person kept from one they wrote, and
    recording either would be a guess. **It cannot be made up afterwards**: the
    file under ``.side/`` is the person's by then, so placing it as the draft
    would record their sentence as the run's.
    """
    path = drafted_path(Path(confirmed))
    if not path.is_file():
        raise WordingError(
            f"the run's draft is not in the run ({path}). It is placed before the "
            f"person is asked to open the file (gates.md, Recording what a person "
            f"said, step 1), so that the record can say which sentences are still "
            f"the run's draft. Do not place the file the person edited as the "
            f"draft: draft again, place that draft, and ask again")
    drafted = load(path)
    if own_words(path):
        raise WordingError(
            f"the run's draft ({path}) carries {OWN_WORDS_KEY}. Only the person says "
            f"which sentences are their own words, by adding that line to the file "
            f"they confirm; a draft that carries it is the run saying it. Draft "
            f"again without the line, place that draft, and ask again")
    return drafted


def kept_as_drafted(wordings, drafted, name, field):
    """Whether the confirmed sentence is the run's draft, character for character.

    False when the draft has no such name or field: a sentence the person added is
    theirs. The comparison is of the sentences, not of the files, so a comment the
    person changed and a sentence they left alone still reads as kept.
    """
    if name not in drafted:
        return False
    try:
        return text_of(drafted, name, field) == text_of(wordings, name, field)
    except WordingError:
        return False


DRAFT, GIVEN, PERSON = "draft", "given", "person"


def whose(wordings, drafted, own, name, field):
    """Whose a confirmed sentence is, as the records keep it.

    ``DRAFT``: the run's draft, saved unchanged. ``GIVEN``: saved as the run typed
    it and named on the ``my_own_words`` line -- the person's own words, typed in
    by the run. ``PERSON``: the person changed or added it. ``own`` is what
    ``own_words`` gives for the confirmed file. **Every tool that says whose a
    sentence is asks here** (the fill, the block, the closing check), so the
    screen and the record cannot give two answers.
    """
    if not kept_as_drafted(wordings, drafted, name, field):
        return PERSON
    value = wordings.get(name)
    named = (name, None) in own or (isinstance(value, dict) and (name, field) in own)
    return GIVEN if named else DRAFT


def ref_fields(wordings, drafted, own, name, fields):
    """The two lists a ``wording_ref`` carries for the ``fields`` it filled.

    ``kept_as_drafted``: the sentences still the run's draft, and the run's words.
    ``given_by_person``: the sentences the run typed in that the person named as
    their own words. A sentence the person changed is in neither.
    """
    out = {"kept_as_drafted": [], "given_by_person": []}
    for field in sorted(fields):
        answer = whose(wordings, drafted, own, name, field)
        if answer == DRAFT:
            out["kept_as_drafted"].append(field)
        elif answer == GIVEN:
            out["given_by_person"].append(field)
    return out
