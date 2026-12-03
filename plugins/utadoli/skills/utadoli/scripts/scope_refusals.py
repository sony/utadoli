#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Say what a stage 1 declaration cannot say in this version, in the table's words.

Five things cannot be declared in this version (the scope skill's SKILL.md,
Five things a declaration cannot say in this version). A person who asks for
one, or a declaration that holds one, is told three things: what this version
cannot do, why, and what it can do instead. The sentences are the scope skill's
``references/refusal-sentences.md``, read at run time; this module holds no
copy of them. It fills ``{value}`` with what the person named or the
declaration holds, and prints one paragraph per thing found, in English. The
orchestrator says each paragraph in the person's language, adding none and
dropping none.

Two ways in:

  ``--scope <distribution-scope.yaml>``  finds every value in the declaration
      that this version cannot take, and prints a paragraph for each. Run it
      before the declaration is confirmed, alongside ``validate.py``: the
      schema refuses the same values, and this says why in words a person can
      act on. Exit 1 = something found (do not confirm; say the paragraphs),
      0 = nothing found (nothing printed).

  ``--asked <kind> --value <what the person named>``  prints the paragraph for
      one kind, when the person asks for it before anything is written. The
      value is checked against the kind where the kind is defined by its form
      (a static library ends in ``.a``, a pattern holds ``*``, ``?`` or ``[``,
      a purl starts ``pkg:``), so the paragraph cannot refuse something that is
      not the thing it names. Exit 0 = printed.

``--ahead other-cpu``  prints the paragraph said on the CPU screen before the
      person answers: what happens when what they provide runs on another CPU.
      It is the one kind whose screen asks for a value this version may not
      take. Exit 0 = printed.

Kinds: ``static-library``, ``file-pattern``, ``unit-usage``,
``purl-without-download-url``, ``zip-archive``, ``other-cpu``.

Exit 2 = usage, a file that cannot be read, a value that does not fit the kind,
or a kind whose three rows are not all in the table. Nothing is printed on 2.

``--scope`` needs PyYAML (the orchestrator's helper venv); ``--asked`` is
standard library only.
"""
import argparse
import re
import sys
import urllib.parse
from pathlib import Path

SCOPE_REFERENCES = Path(__file__).resolve().parents[2] / "utadoli-scope" / "references"
SENTENCES = SCOPE_REFERENCES / "refusal-sentences.md"

# The kinds, in the order a paragraph is printed: the order the scope skill's
# SKILL.md lists the five things in.
KINDS = ("static-library", "file-pattern", "unit-usage",
         "purl-without-download-url", "zip-archive", "other-cpu")
PARTS = ("cannot", "why", "instead")
# The kinds with a row said ahead of the answer, on the screen that asks for it.
AHEAD = ("other-cpu",)
# Under the lead sentence, one line per answer, in the order the screen offers
# the answers.
AHEAD_PARTS = ("taken-only", "both", "other-only")

ROW = re.compile(r"^\|\s*`([a-z][a-z0-9.-]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|$")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")

# The schema's own rules for the same values (schemas/v1/distribution-scope.json):
# files take no `*`, `?` or `[`; a file ending in `.a` is not a distribution
# unit's; the purl carries download_url; build.platform is linux/amd64.
PATTERN_CHARS = re.compile(r"[*?\[]")
DOWNLOAD_URL = re.compile(r"[?&]download_url=([^&]+)")
TAKEN_PLATFORM = "linux/amd64"


class Refusal(Exception):
    """Exit 2: nothing is printed."""


def read_sentences(path):
    """The table, as ``{key: sentence}``. Rows without an origin are not read."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise Refusal(f"cannot read the sentence table {path}: {e}")
    sentences = {}
    for line in text.splitlines():
        match = ROW.match(line.strip())
        if not match:
            continue
        key, sentence, origin = match.groups()
        if origin.strip():
            sentences[key] = sentence.strip()
    return sentences


def missing_rows(sentences):
    """The keys a kind needs that the table does not have."""
    return ([f"{kind}.{part}" for kind in KINDS for part in PARTS
             if f"{kind}.{part}" not in sentences]
            + [key for kind in AHEAD for key in ahead_keys(kind)
               if key not in sentences])


def ahead_keys(kind):
    """The rows said ahead of the answer for ``kind``: the lead, then one per answer."""
    return [f"{kind}.ahead"] + [f"{kind}.ahead.{part}" for part in AHEAD_PARTS]


def ahead(sentences, kind):
    """The lead sentence, then each answer's row as a line of its own.

    No bullet: a screen goes up outside any code fence, and a line that starts
    the way a markdown list does is drawn as one (``gates.md``, Nothing inside
    the frame may start a line the way markdown starts a construct).
    """
    return "\n".join(sentences[key] for key in ahead_keys(kind))


def paragraph(sentences, kind, value):
    """The three sentences for one kind, filled with ``value``, as one paragraph."""
    said = []
    for part in PARTS:
        key = f"{kind}.{part}"
        if key not in sentences:
            raise Refusal(f"the sentence table has no row for {key!r}")

        def fill(match, key=key):
            if match.group(1) != "value" or not value:
                raise Refusal(f"the row {key!r} needs {{{match.group(1)}}}, "
                              f"which was not given")
            return value

        said.append(PLACEHOLDER.sub(fill, sentences[key]))
    return " ".join(said)


def download_url(purl):
    """The decoded download_url of a purl, or None."""
    match = DOWNLOAD_URL.search(purl)
    return urllib.parse.unquote(match.group(1)) if match else None


def names_zip(url):
    return urllib.parse.urlparse(url).path.lower().endswith(".zip")


def found_in(scope):
    """``[(kind, value)]`` for every value in the declaration that this version
    cannot take, in the order of KINDS and then of the file."""
    found = {kind: [] for kind in KINDS}
    units = scope.get("distribution-units") or []
    not_provided = scope.get("non-distribution-units") or []
    for unit in units:
        for path in unit.get("files") or []:
            if isinstance(path, str) and path.endswith(".a"):
                found["static-library"].append(path)
    for unit in list(units) + list(not_provided):
        for path in unit.get("files") or []:
            if isinstance(path, str) and PATTERN_CHARS.search(path):
                found["file-pattern"].append(path)
    for unit in units:
        if "usage" in unit:
            found["unit-usage"].append(str(unit.get("name") or "(a unit with no name)"))
    purl = (scope.get("package") or {}).get("purl")
    if isinstance(purl, str):
        url = download_url(purl)
        if url is None:
            found["purl-without-download-url"].append(purl)
        elif names_zip(url):
            found["zip-archive"].append(purl)
    platform = (scope.get("build") or {}).get("platform")
    if isinstance(platform, str) and platform != TAKEN_PLATFORM:
        found["other-cpu"].append(platform)
    return [(kind, value) for kind in KINDS for value in found[kind]]


def fits(kind, value):
    """Whether ``value`` is the thing ``kind`` refuses, where its form says so."""
    if not value.strip():
        return False
    if kind == "static-library":
        return value.endswith(".a")
    if kind == "file-pattern":
        return bool(PATTERN_CHARS.search(value))
    if kind == "purl-without-download-url":
        return value.startswith("pkg:") and download_url(value) is None
    if kind == "zip-archive":
        url = download_url(value) if value.startswith("pkg:") else value
        return bool(url) and names_zip(url)
    if kind == "other-cpu":
        return value != TAKEN_PLATFORM
    return True  # unit-usage: any unit's name


def load_scope(path):
    try:
        import yaml
    except ImportError:
        raise Refusal("PyYAML is needed to read the declaration "
                      "(the orchestrator's helper venv has it)")
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise Refusal(f"cannot read the declaration {path}: {e}")
    if not isinstance(data, dict):
        raise Refusal(f"the declaration {path} is not a mapping")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Say what a stage 1 declaration cannot say in this version.")
    way = parser.add_mutually_exclusive_group(required=True)
    way.add_argument("--scope", help="distribution-scope.yaml to look through")
    way.add_argument("--asked", choices=KINDS, help="the kind the person asked for")
    way.add_argument("--ahead", choices=AHEAD,
                     help="the kind whose screen is about to ask for its value")
    parser.add_argument("--value", help="with --asked: what the person named")
    parser.add_argument("--sentences", default=str(SENTENCES),
                        help="the sentence table (default: the scope skill's)")
    args = parser.parse_args(argv)
    try:
        sentences = read_sentences(args.sentences)
        missing = missing_rows(sentences)
        if missing:
            raise Refusal("the sentence table has no row for " + ", ".join(missing))
        if args.ahead:
            if args.value is not None:
                raise Refusal("--value goes with --asked only")
            print(ahead(sentences, args.ahead))
            return 0
        if args.asked:
            if args.value is None:
                raise Refusal("--asked needs --value")
            if not fits(args.asked, args.value):
                raise Refusal(f"{args.value!r} is not what {args.asked} refuses")
            print(paragraph(sentences, args.asked, args.value))
            return 0
        if args.value is not None:
            raise Refusal("--value goes with --asked only")
        found = found_in(load_scope(args.scope))
        print("\n\n".join(paragraph(sentences, kind, value) for kind, value in found)
              if found else "", end="\n" if found else "")
        return 1 if found else 0
    except Refusal as e:
        sys.stderr.write(f"scope_refusals: {e} -- nothing printed\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
