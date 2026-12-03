#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Match a license notice against the pinned SPDX standardLicenseTemplate corpus.

Implements the mechanical check of
references/spdx-template-matching.md: when a human is about to conclude a
``LicenseRef-*`` as a standard SPDX id at the conclusion manual-approval gate, this
produces the grounds -- which standard license's template the notice matches --
as material. It never rewrites detection and never decides: it reports, the
person concludes (one file, one decision, one record).

The canonical comparison target is ``standardLicenseTemplate`` (the
variable-aware form), not the flat ``licenseText``. Templates come from the
pinned per-license details fetched by fetch_spdx_license_templates.py into
``.work/license-ids/spdx/<tag>/details/`` (same pin as the id registry).

Template semantics (SPDX License List Matching Guidelines):

- ``<<var;name=...;match=REGEX>>`` -- a varying part; ``match`` is the
  authoritative regex (e.g. the disclaimer subject).
- ``<<beginOptional>> ... <<endOptional>>`` -- a part that MAY be absent
  (nesting allowed). A conforming text that lacks it still matches.
- everything else is mandatory fixed text; whitespace between tokens is
  flexible -- including none, since templates omit whitespace around optional
  blocks so that dropping the block leaves no double space. Case and
  punctuation are NOT normalized -- add that if a real material needs it.

Vacuous-match guard and cost control (both from the reference doc's guard "a
template whose mandatory fixed text is tiny can match anything"):

1. A template with fewer than --floor (default 10) mandatory fixed words is too
   generic to trust -- it is skipped without running its regex.
2. A template runs its regex only if its mandatory fixed words are an ordered
   subsequence of the input words -- a cheap, linear necessary condition for a
   match. This both filters non-candidates and bounds cost: pathological
   var-heavy templates never run their regex against text they cannot match.

All qualifying templates are swept (the "uniquely matches X" conclusion needs
the negative side); the counts report how many were skipped and why.

**A word split at a hyphen across a line break is joined before matching.**
Text re-wrapped to a fixed width breaks after the hyphen of a compound word
(``Jean-`` / ``loup``). Whitespace normalisation alone leaves ``Jean- loup``,
which the template's fixed token ``Jean-loup`` cannot match, so one wrapped
compound fails the whole template. ScanCode's own sample texts are wrapped this
way: its ``info-zip-2009-01`` text fails SPDX's ``Info-ZIP`` on exactly this and
matches once the hyphens are joined. Only a
hyphen that ends a line between two word characters is joined; the count is
reported (``counts.line_break_hyphens_joined``).

**The scanner's own sample texts are read by key, not by path**
(``--scancode-key`` / ``--scancode-family``). The second route of
references/spdx-template-matching.md compares the sample texts of the versions
of one license that the scanner knows. Those texts sit inside the pinned
container, where a run can call this tool but cannot list a directory, so the
tool finds them itself (the same data directory extract_license_categories.py
reads), drops each file's YAML front matter, matches the body, and reports one
result per key -- the matching and the non-matching versions side by side, with
each key's ``spdx_license_key`` field, which is what the gate puts in front of
the person.

CLI: ``match_spdx_templates.py --details DIR [--text FILE|- | --scancode-key KEY
... | --scancode-family STEM] [--scancode-data DIR] [--floor N] [--out FILE]``
Output: a JSON report (matches, per-reason skip counts, compile-skipped
templates, the pin; with the scanner options, one such result per key under
``samples``). No upstream text is copied into it -- keys, counts and hashes
only. Exit: 0 ran ok (matches are in the report, this is material -- not a
pass/fail); 2 usage/environment error (including a key or stem the scanner does
not know).

Standard library only (runs with the host or container system python3; no
ScanCode venv needed -- this is text-vs-template matching, not expression
parsing). Requires Python 3.11+ for the possessive whitespace quantifier.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

WS_RE = re.compile(r"\s+")
WORD_RE = re.compile(r"[^\W_]+")  # alphanumeric word runs (for the subsequence filter)
# The match attribute is conventionally the last one in a var marker; grab it
# greedily up to the final quote before the marker end.
MATCH_ATTR_RE = re.compile(r'match\s*=\s*"(.*)"\s*$', re.DOTALL)
# Markers are ONLY the three known kinds; matching them explicitly (rather than
# a generic ``<<...>>``) leaves a stray ``<`` / ``>`` -- which templates use as
# optional angle-bracket placeholders, e.g. GPL's ``<<beginOptional>><<<endOptional>>``
# -- correctly as literal text, not as a mis-tokenized marker boundary.
MARKER_RE = re.compile(
    r"<<(beginOptional(?:;[^>]*)?|endOptional|var;.*?)>>", re.DOTALL)


def normalize_ws(text):
    return WS_RE.sub(" ", text).strip()


# A hyphen that ends a line, between two word characters, with only whitespace
# (including the next line's indent) in between. A hyphen followed by text on
# the same line is not touched.
LINE_BREAK_HYPHEN_RE = re.compile(r"(?<=[^\W_])-[ \t]*\r?\n\s*(?=[^\W_])")


def join_line_break_hyphens(text):
    """Join a compound word split across a line break (``Jean-`` / ``loup``).

    Returns ``(text, count)``. Dropping the whitespace never loses a match the
    unjoined text would have had: the compiled template glues its tokens with
    ``\\s*+``, which also accepts no whitespace at all.
    """
    return LINE_BREAK_HYPHEN_RE.subn("-", text)


# Leading comment glyphs, longest-first so a two-char marker is tried before a
# one-char one that is its prefix (``*/`` before ``*``).
_COMMENT_MARKERS = ("/*", "*/", "//", "--", "*", "#", ";")


def strip_comment_markers(text):
    """Strip line-comment glyphs so a comment-embedded notice matches a template.

    A license notice in a C/C++ header arrives as ``* ...`` lines (ScanCode's
    ``matched_text`` keeps the leading ``*``); templates carry no comment glyphs,
    so an un-stripped body matches nothing (references/spdx-template-matching.md).
    Per line: strip surrounding whitespace, drop one leading comment marker
    (``/*`` ``*/`` ``//`` ``--`` ``*`` ``#`` ``;``) and a trailing block-comment
    close ``*/``, then re-trim. A notice with no comment glyphs (a standalone
    LICENSE file) is unchanged -- nothing starts with a marker, so this is a
    no-op there.

    **A boxed header closes each line with the same glyph it opened with**, and
    that trailing copy has to go too. Ada's convention writes
    ``--  <text>  --``; leaving the closing ``--`` in place drops a two-character
    token into the middle of the running text, which is enough to fail every
    template. The closer is only removed when the same marker opened the line,
    so a notice whose text genuinely ends in ``--`` or ``#`` keeps it.
    """
    out = []
    for line in text.splitlines():
        s = line.strip()
        for marker in _COMMENT_MARKERS:
            if s.startswith(marker):
                s = s[len(marker):]
                # The boxed form: same glyph closing the line, possibly repeated
                # as a rule (`----------`). Strip it back to the text.
                stripped = s.rstrip()
                while stripped.endswith(marker):
                    stripped = stripped[:-len(marker)].rstrip()
                s = stripped
                break
        if s.endswith("*/"):
            s = s[:-2]
        out.append(s.strip())
    return "\n".join(out)


def tokenize_template(template):
    """Split into ('lit', text) and ('mark', inner) segments, in order."""
    tokens = []
    pos = 0
    for m in MARKER_RE.finditer(template):
        if m.start() > pos:
            tokens.append(("lit", template[pos:m.start()]))
        tokens.append(("mark", m.group(1)))
        pos = m.end()
    if pos < len(template):
        tokens.append(("lit", template[pos:]))
    return tokens


def compile_template(template):
    """Compile a template to (regex, mandatory_fixed_words).

    Fixed text is split into whitespace-separated tokens; all elements (fixed
    tokens, vars, optional-group boundaries) are glued with a POSSESSIVE
    whitespace matcher ``\\s*+`` so whitespace between tokens is flexible
    (including none) yet never backtracks. ``mandatory_fixed_words`` are the
    lowercased alphanumeric words of the fixed text OUTSIDE any optional block
    (the vacuous-match guard and the subsequence filter use them). Raises
    re.error / ValueError if a var's match regex does not compile.
    """
    frags = []
    depth = 0
    mand_words = []
    for kind, val in tokenize_template(template):
        if kind == "lit":
            for tok in val.split():
                frags.append(re.escape(tok))
                if depth == 0:
                    mand_words.extend(WORD_RE.findall(tok.lower()))
            continue
        m = val.strip()
        if m == "beginOptional" or m.startswith("beginOptional;"):
            frags.append("(?:")
            depth += 1
        elif m == "endOptional":
            frags.append(")?")
            depth = max(0, depth - 1)
        elif m.startswith("var;"):
            am = MATCH_ATTR_RE.search(m)
            regex = am.group(1) if am else ".*?"
            # A bare unbounded greedy var (the common ``match=".*"``) adjacent to
            # other unbounded vars is a backtracking hazard; make such bare
            # quantifiers lazy. They are anchored by the following fixed text,
            # so lazy resolves quickly and matches the same language.
            if regex.strip() == ".*":
                regex = ".*?"
            elif regex.strip() == ".+":
                regex = ".+?"
            re.compile(regex)  # fail early if the var regex is invalid
            frags.append("(?:" + regex + ")")
    return re.compile(r"\s*+".join(frags)), mand_words


def is_ordered_subsequence(needles, haystack):
    """True if the words `needles` appear, in order, within the list `haystack`."""
    it = iter(haystack)
    for n in needles:
        for h in it:
            if h == n:
                break
        else:
            return False
    return True


# The two corpora say the same things under different field names. A license
# entry names itself `licenseId` and carries `standardLicenseTemplate`; an
# exception entry names itself `licenseExceptionId` and carries
# `licenseExceptionTemplate`. The matching itself is identical -- same template
# syntax, same guard -- so the sweep reads whichever pair the corpus uses rather
# than growing a second code path (references/spdx-template-matching.md).
CORPUS_FIELDS = {
    "license": ("licenseId", "standardLicenseTemplate", "templates-meta.json"),
    "exception": ("licenseExceptionId", "licenseExceptionTemplate",
                  "exceptions-meta.json"),
}


def match_all(text, details_dir, floor, corpus="license"):
    id_field, tmpl_field, meta_name = CORPUS_FIELDS[corpus]
    text, joined = join_line_break_hyphens(text)
    norm = normalize_ws(text)
    input_words = WORD_RE.findall(norm.lower())
    meta = {}
    meta_path = details_dir / meta_name
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    files = sorted(p for p in details_dir.glob("*.json")
                   if p.name != meta_name)
    matches, skipped = [], []
    counts = {"swept": 0, "below_floor": 0, "no_subsequence": 0, "searched": 0,
              "line_break_hyphens_joined": joined}
    for f in files:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            skipped.append({"file": f.name, "reason": "invalid-json"})
            continue
        tmpl = doc.get(tmpl_field)
        lic = doc.get(id_field) or f.stem
        if not tmpl:
            continue  # no template on this entry -- nothing to match against
        counts["swept"] += 1
        try:
            rx, mand_words = compile_template(tmpl)
        except (re.error, ValueError) as e:
            skipped.append({"file": f.name, "id": lic,
                            "reason": f"template-compile: {e}"})
            continue
        if len(mand_words) < floor:
            counts["below_floor"] += 1  # too generic to trust; guard skips it
            continue
        if not is_ordered_subsequence(mand_words, input_words):
            counts["no_subsequence"] += 1  # cannot match; skip the regex
            continue
        counts["searched"] += 1
        if rx.search(norm):
            matches.append({"id": lic, "mandatory_tokens": len(mand_words)})
    matches.sort(key=lambda e: (-e["mandatory_tokens"], e["id"]))
    return norm, meta, matches, counts, skipped


# More keys than this in one call is a stem too short to name one license's
# versions (`mit` alone reaches hundreds); say so rather than sweep them all.
MAX_SAMPLES = 40


def split_front_matter(text):
    """``(fields, body)`` of one ScanCode ``.LICENSE`` file.

    The file is a YAML front matter between two ``---`` lines, then the license
    text. Only the top-level scalars are kept (no YAML parser: the container's
    system python has none, the same reason extract_license_categories.py gives).
    A file without the opening line is returned whole as the body.
    """
    lines = text.splitlines(keepends=True)
    if not lines or not lines[0].startswith("---"):
        return {}, text
    for i in range(1, len(lines)):
        if lines[i].startswith("---"):
            head, body = lines[1:i], "".join(lines[i + 1:])
            break
    else:
        raise ValueError("front matter is not closed")
    fields = {}
    for line in head:
        if line[:1].isspace() or ":" not in line:
            continue  # a block scalar or a list item, not a top-level scalar
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body


def scancode_data_dir(override):
    if override:
        path = Path(override)
        if not path.is_dir():
            raise LookupError(f"scanner license data not found: {path}")
        return path
    # The one place that knows where the image keeps the scanner's data.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import extract_license_categories  # noqa: E402
    try:
        return extract_license_categories.find_data_dir()
    except RuntimeError as e:
        raise LookupError(str(e)) from e


def select_samples(data_dir, keys, families):
    """The ``.LICENSE`` files for the requested keys and stems, in order, once each.

    A stem selects the key equal to it and every key that continues it with a
    ``-`` (``info-zip`` -> ``info-zip``, ``info-zip-1997-10``, ...
    ``info-zip-2009-01``). An unknown key or a stem that selects nothing is an
    error, not an empty result: an empty comparison would read as "no version
    matches".
    """
    known = {p.name[:-len(".LICENSE")]: p for p in data_dir.glob("*.LICENSE")}
    chosen = []
    for key in keys:
        if key not in known:
            raise LookupError(f"the scanner has no license key {key!r}")
        chosen.append(key)
    for stem in families:
        hits = sorted(k for k in known if k == stem or k.startswith(stem + "-"))
        if not hits:
            raise LookupError(f"no scanner license key is {stem!r} or starts "
                              f"with {stem + '-'!r}")
        chosen.extend(hits)
    chosen = list(dict.fromkeys(chosen))
    if len(chosen) > MAX_SAMPLES:
        raise LookupError(f"{len(chosen)} keys selected (more than {MAX_SAMPLES}); "
                          "name a longer stem or the keys themselves")
    return [(k, known[k]) for k in chosen]


def match_sample(key, path, details_dir, floor, corpus, strip):
    raw = path.read_text(encoding="utf-8")
    fields, body = split_front_matter(raw)
    text = strip_comment_markers(body) if strip else body
    _, _, matches, counts, skipped = match_all(text, details_dir, floor, corpus)
    return {
        "key": key,
        "spdx_license_key": fields.get("spdx_license_key"),
        "input": {
            "chars": len(body),
            "sha256": "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "front_matter_dropped": bool(fields),
            "comment_markers_stripped": strip,
        },
        "counts": counts,
        "matches": matches,
        "skipped": skipped,
    }


def summary_line(label, matches, counts, skipped):
    ids = ", ".join(m["id"] for m in matches) if matches else "none"
    return (f"match_spdx_templates: {label}{len(matches)} match(es) ({ids}); "
            f"swept {counts['swept']}, searched {counts['searched']}, "
            f"{counts['below_floor']} below floor, "
            f"{counts['no_subsequence']} no-subsequence, {len(skipped)} skipped")


def write_report(report, out):
    out_text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if out:
        Path(out).write_text(out_text, encoding="utf-8")
    else:
        sys.stdout.write(out_text)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="match_spdx_templates.py")
    ap.add_argument("--details", required=True,
                    help="pinned corpus dir (.work/license-ids/spdx/<tag>/details, "
                         "or .../exceptions with --corpus exception)")
    ap.add_argument("--corpus", choices=sorted(CORPUS_FIELDS), default="license",
                    help="which corpus --details points at: the licenses (default) "
                         "or the exceptions -- the right side of a `WITH`, whose "
                         "entries carry licenseExceptionTemplate")
    ap.add_argument("--text", help="file with the license notice; omit or '-' for stdin")
    ap.add_argument("--scancode-key", action="append", default=[], metavar="KEY",
                     help="match the scanner's own sample text for this license key "
                          "(repeatable); read inside the pinned container")
    ap.add_argument("--scancode-family", action="append", default=[], metavar="STEM",
                     help="match the sample text of every scanner key that is STEM "
                          "or starts with STEM- (the versions of one license, e.g. "
                          "info-zip); repeatable")
    ap.add_argument("--scancode-data", metavar="DIR",
                    help="the scanner's licenses directory (default: the one in the "
                         "pinned container, as extract_license_categories.py finds it)")
    ap.add_argument("--floor", type=int, default=10,
                    help="min mandatory fixed words for a trustworthy match (default 10)")
    ap.add_argument("--no-strip-comments", action="store_true",
                    help="do not strip line-comment markers from the input first "
                         "(default: strip, so a comment-embedded notice matches)")
    ap.add_argument("--out", help="write the JSON report here (default: stdout)")
    args = ap.parse_args(argv)
    if args.text is not None and (args.scancode_key or args.scancode_family):
        ap.error("--text cannot be combined with --scancode-key/--scancode-family")

    details_dir = Path(args.details)
    if not details_dir.is_dir():
        print(f"match_spdx_templates: corpus dir not found: {details_dir} "
              f"(run fetch_spdx_license_templates.py first)", file=sys.stderr)
        return 2
    meta_path = details_dir / CORPUS_FIELDS[args.corpus][2]
    meta = (json.loads(meta_path.read_text(encoding="utf-8"))
            if meta_path.is_file() else {})
    pin = {"tag": meta.get("tag"), "commit": meta.get("commit"),
           "details": meta.get("count")}
    # Fold the comment-marker strip into the tool (self-contained), rather than
    # relying on the orchestrator to strip first (spdx-template-matching.md).
    strip = not args.no_strip_comments

    if args.scancode_key or args.scancode_family:
        try:
            data_dir = scancode_data_dir(args.scancode_data)
            chosen = select_samples(data_dir, args.scancode_key,
                                    args.scancode_family)
            samples = [match_sample(k, p, details_dir, args.floor, args.corpus,
                                    strip) for k, p in chosen]
        except (LookupError, OSError, ValueError) as e:
            print(f"match_spdx_templates: {e}", file=sys.stderr)
            return 2
        write_report({
            "scancode": {"data_dir": str(data_dir),
                         "keys": args.scancode_key,
                         "families": args.scancode_family},
            "pin": pin,
            "floor_mandatory_tokens": args.floor,
            "samples": samples,
        }, args.out)
        for s in samples:
            print(summary_line(f"{s['key']} (spdx_license_key "
                               f"{s['spdx_license_key']}): ",
                               s["matches"], s["counts"], s["skipped"]),
                  file=sys.stderr)
        return 0

    try:
        text = sys.stdin.read() if args.text in (None, "-") \
            else Path(args.text).read_text(encoding="utf-8")
    except OSError as e:
        print(f"match_spdx_templates: cannot read input: {e}", file=sys.stderr)
        return 2
    if not text.strip():
        print("match_spdx_templates: empty input text", file=sys.stderr)
        return 2

    matched_text = strip_comment_markers(text) if strip else text
    _, _, matches, counts, skipped = match_all(
        matched_text, details_dir, args.floor, args.corpus)

    write_report({
        "input": {
            "chars": len(text),
            "sha256": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "comment_markers_stripped": strip,
        },
        "pin": pin,
        "floor_mandatory_tokens": args.floor,
        "counts": counts,
        "matches": matches,
        "skipped": skipped,
    }, args.out)
    print(summary_line("", matches, counts, skipped), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
