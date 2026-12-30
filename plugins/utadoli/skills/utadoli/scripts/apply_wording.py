#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Fill an artifact's recorded sentences from the file the person confirmed.

Sentences that stand in the run as *what a person said* are the person's, not the
orchestrator's. They arrive in one file the person edits
(``<run>/overrides/<stage>-wording.yaml``); this tool copies them into the
artifact, byte for byte, and records where each came from. **The orchestrator
never types the sentence into the artifact**, so there is no path along which it
could be reworded on the way in -- the failure a hook would otherwise have to be
the only guard against.

Input artifacts name the wording they want instead of carrying the text::

    "human_decision": { "action": "approve", "note_wording": "gnat-exception-ten-files" }

and come out carrying it, with the reference the schemas define::

    "human_decision": { "action": "approve", "note": "Reviewed at the ...",
                        "wording_ref": { "path": "overrides/conclusion-wording.yaml",
                                         "content_hash": "sha256:...",
                                         "name": "gnat-exception-ten-files",
                                         "kept_as_drafted": ["note"],
                                         "given_by_person": [] } }

**``kept_as_drafted`` says whose sentence it is.** It lists the fields whose
sentence is still the run's draft (``overrides/<stage>-wording.drafted.yaml``,
placed before the person was asked), and is empty when the person changed every
one. Saving a draft unchanged is a confirmation, but the sentence is the run's,
and a record that called it the person's would say something untrue. Without the
draft in the run the tool refuses: nothing could tell the two apart.
**``given_by_person`` is the other way round**: a sentence the run typed in that
the person named, on the file's ``my_own_words`` line, as their own words (they
gave it in the conversation). Comparing the files cannot see that; only the
person's line in the file they confirmed can. Whose each sentence is comes from
one place (``wording.whose``), the same one the block and the closing check ask.

**An object filled earlier from the same file is filled again.** The person may
change the file, or a point may be added to it, after a sentence was taken; the
file is then placed again and every sentence taken from it has to be taken again.
Its ``wording_ref`` names the wording, so the artifact is passed as it is: nobody
turns the sentence back into a name by hand.

Three rules, each fail-closed:

1. **All the ``*_wording`` keys in one object point at one name.** The
   signature's acknowledged points carry two sentences (``item`` and ``note``)
   and are one confirmation, so one ``wording_ref`` describes them. Two names in
   one object would need two references, and the schemas define one.
2. **A field that already holds text, with no ``wording_ref`` beside it, is
   refused.** Text already there means the orchestrator wrote the sentence itself.
3. **A sentence the person confirmed that no reference picks up is reported, not
   refused.** One file can serve two artifacts -- stage 10's carries both the
   checks the person settled and the points they acknowledge in signing, and those
   land in different files -- so whether a sentence reached *something* is a
   question about the whole run, not about one artifact. **Invariant I15 asks it
   when the run closes**; this prints what it did not use, so the orchestrator can
   see the count as it goes.

CLI:
  apply_wording.py --wording <overrides/<stage>-wording.yaml> --run <run-dir>
                   --in <artifact.json> --out <artifact.json>

Exit 0 = every reference filled; 1 = fail closed (what is wrong is printed);
2 = usage error. Needs PyYAML (through ``wording``); stdlib otherwise.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hash as hashing  # noqa: E402
import wording  # noqa: E402
from manifest import register_files  # noqa: E402  (the run's one index)

# ``note_wording`` -> the sentence goes into ``note``. The suffix is the marker,
# so a field added later needs no change here.
REF_KEY = re.compile(r"^(?P<field>[a-z][a-z0-9_]*)_wording$")


# The fields a person's sentence is kept in, in the schemas and in stage 9 report's
# decisions file. A wording of one sentence
# does not say which of them it filled; the object does.
SENTENCE_FIELDS = ("note", "comment", "item", "reason", "value")


class ApplyError(Exception):
    """The artifact and the confirmed file do not fit together."""


def where(path):
    """A readable position in the artifact, for a message."""
    return "/".join(str(p) for p in path) or "(top level)"


def fill(node, wordings, ref, used, path=(), drafted=None, own=frozenset()):
    """Fill every wording reference in ``node``, in place. Returns the count.

    ``drafted`` is the run's draft of the same file, and ``own`` the sentences the
    confirmed file names as the person's own words. Each reference says which of
    the sentences it filled are still the run's draft (``kept_as_drafted``) and
    which the run typed in from the person's own words (``given_by_person``).
    """
    if drafted is None:
        raise ApplyError("the run's draft is needed to say whose sentences these are")
    filled = 0
    if isinstance(node, dict):
        wanted = {}
        for key in list(node):
            match = REF_KEY.match(key)
            if match:
                wanted[match.group("field")] = node[key]
        if not wanted:
            wanted = take_out_filled(node, wordings, ref, path)
        if wanted:
            names = set(wanted.values())
            if len(names) > 1:
                raise ApplyError(
                    f"{where(path)}: the wording references point at "
                    f"{len(names)} names ({', '.join(sorted(names))}); one "
                    f"object records one confirmation, so they have to name one")
            name = names.pop()
            if not isinstance(name, str) or not name:
                raise ApplyError(f"{where(path)}: the wording reference is not a name")
            if "wording_ref" in node:
                raise ApplyError(
                    f"{where(path)}: already carries a wording_ref, so this "
                    f"artifact has been filled once already")
            for field in sorted(wanted):
                if field in node:
                    raise ApplyError(
                        f"{where(path)}: {field!r} already holds text. The "
                        f"sentence comes from the file the person confirmed, not "
                        f"from the orchestrator")
                node[field] = wording.text_of(wordings, name, field)
                value = wordings[name]
                used.append((name, field if isinstance(value, dict) else None))
                node.pop(f"{field}_wording", None)
                filled += 1
            node["wording_ref"] = dict(
                ref, name=name,
                **wording.ref_fields(wordings, drafted, own, name, wanted))
        for key, value in list(node.items()):
            filled += fill(value, wordings, ref, used, path + (key,), drafted, own)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            filled += fill(value, wordings, ref, used, path + (f"[{index}]",), drafted, own)
    return filled


def take_out_filled(node, wordings, ref, path):
    """The names an object filled earlier from this same file asks for again, with
    those sentences and the reference taken out of it; ``{}`` when it was not.

    A point the signer acknowledges (``item``) takes every sentence its wording
    holds now. Any other object asks for the fields it holds, and one that does not
    show which field the sentence went into is refused, never left without its
    reference.
    """
    earlier = node.get("wording_ref")
    if not isinstance(earlier, dict) or earlier.get("path") != ref["path"]:
        return {}
    name = earlier.get("name")
    asked = [field for field in SENTENCE_FIELDS if field in node]
    entry = wordings.get(name) if isinstance(name, str) else None
    if isinstance(entry, dict):
        asked = list(entry) if "item" in entry and "item" in asked else \
            [field for field in asked if field in entry]
    elif len(asked) > 1:
        said = [*(earlier.get("kept_as_drafted") or []),
                *(earlier.get("given_by_person") or [])]
        asked = [field for field in asked if field in said]
    if not asked:
        raise ApplyError(
            f"{where(path)}: was filled from {name!r}, and which field holds that "
            f"sentence cannot be told; name the wording there again (``note_wording`` "
            f"and the like) in place of the sentence and its wording_ref")
    for field in (*asked, "wording_ref"):
        node.pop(field, None)
    return {field: name for field in asked}


def relative_to_run(wording_path, run):
    """The confirmed file's path as the schemas record it: relative to the run."""
    try:
        return wording_path.resolve().relative_to(run.resolve()).as_posix()
    except ValueError as error:
        raise ApplyError(
            f"{wording_path} is not inside the run {run} -- the file the person "
            f"confirmed is part of the run's record, so the reference has to "
            f"resolve inside it") from error


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wording", required=True, type=Path,
                    help="the file the person confirmed")
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--in", dest="source", required=True, type=Path,
                    help="the artifact naming the wordings it wants")
    ap.add_argument("--out", required=True, type=Path, help="where to write it")
    args = ap.parse_args(argv)

    try:
        wordings = wording.load(args.wording)
        drafted = wording.load_drafted(args.wording)
        own = wording.own_words(args.wording)
        ref = {"path": relative_to_run(args.wording, args.run),
               "content_hash": hashing.hash_path(args.wording)}
        document = json.loads(args.source.read_text(encoding="utf-8"))
        # Put the confirmed file in the run's index. The run's records name it by
        # path and content hash from here on, so an index that does not carry it
        # says the run holds something it does not. The `.json` files beside
        # them under `overrides/` are placed by place_in_run.py, which registers
        # them. The `-wording.yaml` files are placed the same way (the
        # person edits a draft under `.side/`), and registering again
        # with the same bytes changes nothing; this registers too so that a file
        # that reached `overrides/` some other way is not missing from the index.
        # Registered
        # here because this is where the confirmed bytes are read: the hash the
        # index gets is the same one that goes into every `wording_ref`.
        register_files(args.run, [ref["path"]])
    except (OSError, ValueError, wording.WordingError, ApplyError) as error:
        print(f"apply_wording: {error}", file=sys.stderr)
        return 1

    used = []
    try:
        filled = fill(document, wordings, ref, used, drafted=drafted, own=own)
    except (ApplyError, wording.WordingError) as error:
        print(f"apply_wording: {error}", file=sys.stderr)
        return 1

    if not filled:
        print("apply_wording: the artifact names no wording, so nothing the "
              "person confirmed would reach it", file=sys.stderr)
        return 1

    args.out.write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"apply_wording: filled {filled} sentence(s) from "
          f"{ref['path']} ({ref['content_hash']}) -> {args.out}")

    # Not a failure here: another artifact of the same run may ask for these
    # (stage 10's file serves both the checks and the signature's acknowledged
    # points). Whether a confirmed sentence reached anything at all is I15's
    # question, at the close of the run, and for those points build_attestation.py's.
    left = wording.unused(wordings, used)
    if left:
        listed = ", ".join(f"{name}" + (f".{field}" if field else "")
                           for name, field in left)
        print(f"apply_wording: {len(left)} confirmed sentence(s) not asked for by "
              f"this artifact ({listed}). Another artifact of this run has to ask "
              f"for them, or the closing check (I15) or, for a point the signer "
              f"acknowledges, build_attestation.py refuses the signature")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
