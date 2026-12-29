#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""interpretation (stage 5) deterministic transform.

Normalizes the scan detections and the declarations into
``interpretation-result.json`` without selecting values. 1:1 with the rules in
this skill's SKILL.md: markers are told by their nature; files get roles;
binary<->license is by reference; a declaration has a scope; declared is
secondary to detected; match_type comes from the scanner's structured match
nature; the scanner's own per-match SPDX carried in layer 2 is the first source
for the SPDX expression (the key->SPDX map from raw_output is the fallback);
marker-or-detection is judged from the scanner's own facts about the matched
key -- its category and its two flags of uncertainty -- and the known-key set
below is only the fallback for scan results that carry none.

Inputs are explicit file paths (the orchestrator owns run-directory layout,
staging, finalize, ledger, and gates -- this script only transforms):

  transform_interpretation.py --scan scan-result.json \
      --dispatcher dispatcher-result.json --trace trace-result.json \
      --scope distribution-scope.yaml --run-dir RUN --out OUT.json

``--run-dir`` is required: the `author` role (a document mainly of author
entries, such as an AUTHORS of names alone) is told from the file's own lines,
which the scan result does not carry. The file's content hash is checked
against the scan's before its lines are read.

Standard library only (runs with the container python3). PyYAML is used for
distribution-scope.yaml when available; otherwise a minimal fallback reader
extracts just the distribution-units names and files.
"""
import argparse
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

# exception_id.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
import exception_id  # noqa: E402  (the one place an exception id is spelled)

#: Marker categories this stage's gate carries forward (SKILL.md, Gate).
#: `not-a-license` and `or-signal` are answers, not open questions, so they
#: are not exceptions.
MARKER_EXCEPTION_CATEGORIES = ("unknown", "unresolved-reference")

# Scanner keys that denote a non-license signal. **This set is the fallback**,
# used only for a scan result that carries none of the scanner's own facts
# about the matched key; the robust judgement is the one below it.
MARKER_KEYS = {
    "unknown",
    "unknown-license",
    "unknown-license-reference",
    "free-unknown",
    "warranty-disclaimer",
    "commercial-license",
}

# What a license category means for a key the scanner flags as
# *generic* -- a rule that names a family rather than a license. The category
# vocabulary is the scanner's own (the data of the pinned ScanCode), not a
# list of license names we keep. A category neither set below knows is held
# rather than trusted, the way license_tier.py treats an unknown category.
#
# Only these two sets are needed to decide what this stage writes: everything
# else generic is held. The categories worth a second look are therefore not
# named here -- they are named once, where they are actually read, in the
# conclusion gate's ordering (license_tier.CAUTION_FAMILY_CATEGORIES).
GENERIC_NOT_A_LICENSE_CATEGORIES = {"Unstated License", "CLA"}
GENERIC_DETECTION_CATEGORIES = {"Permissive", "Public Domain"}

FLAG_TO_MATCH_TYPE = {
    "is_license_text": "license-text",
    "is_license_notice": "license-notice",
    "is_license_reference": "license-reference",
    "is_license_tag": "license-tag",
    "is_license_intro": "license-intro",
    "is_license_clue": "license-clue",
}

# Threshold for the *role* heuristic only (a file that is predominantly
# license text is a license document) -- interim.
LICENSE_ROLE_MIN_PERCENTAGE = 50.0

# The `author` role is a document mainly of author entries: at least half of
# its non-blank lines are lines the scanner found an author on, or lines
# shaped as one entry of a list of people (below). The scanner finds an
# author only where a word such as "Author:" or "written by" introduces it
# (and in the Linux CREDITS layout), so an AUTHORS that is names alone carries
# no scanner fact; its shape is read here from the file itself. No list of
# file names and no list of personal names is kept.
AUTHOR_ROLE_MIN_SHARE = 0.5
AUTHOR_ENTRY_MAX_WORDS = 5
# One list marker at the head of a line ("* ", "- ", "+ ", "• ").
_BULLET = re.compile(r"^\s*[*+\-•]\s+")
# One label before the name ("arch: David MacKenzie", "Maintainer: ...").
_LABEL = re.compile(r"^[^\s:]+:\s+")
# One contact part a list puts after a name: <mail>, (handle), [note], a URL,
# a bare mail address; then a trailing comma or semicolon. Taken off one at a
# time from the end (a single pattern repeated would backtrack without bound).
_CONTACT = re.compile(
    r"\s*(?:<[^<>]*>|\([^()]*\)|\[[^\[\]]*\]|https?://\S+|\S+@\S+)\s*[,;]?\s*$")
_PARTICLE_MAX_LEN = 3  # "van", "de", "la", "von", "da", "bin" inside a name
# A longer line is not one entry; the cap also bounds the matching above.
AUTHOR_ENTRY_MAX_CHARS = 200


def _name_word(word, inside):
    """A word of a personal name: letters, with - ' . inside; no digits.

    A cased word starts with a capital, except a short particle inside the
    name ("Guido van Rossum"), and is not all capitals beyond one letter (a
    keyword such as EXPORT, or a heading); a word in a script without case
    (CJK) passes.
    """
    letters = word.replace("-", "").replace("'", "").replace("’", "").replace(".", "")
    if not letters or not all(c.isalpha() for c in letters):
        return False
    first = letters[0]
    if not (first.isupper() or first.islower()):
        return True  # a script without case
    if len(letters) > 1 and letters.isupper():
        return False
    return first.isupper() or (inside and len(letters) <= _PARTICLE_MAX_LEN)


def author_entry(line):
    """True if the line reads as one entry of a list of people.

    Shape only: an optional list marker, an optional one-word label, a name of
    two to five words that each read as a name word (one word is enough with a
    contact part after it, or in a script without case), then optional contact
    parts. A line that is only a mail address is an entry; a line that is only
    a bracketed part (an XML tag, a remark in parentheses) is not. Prose
    (lower-case words, a sentence's length, digits, punctuation inside) is not.
    """
    if len(line) > AUTHOR_ENTRY_MAX_CHARS:
        return False
    text = _BULLET.sub("", line).strip()
    had_contact = had_mail = False
    while True:
        match = _CONTACT.search(text)
        if not match or not match.group(0).strip():
            break
        had_contact = True
        had_mail = had_mail or "@" in match.group(0)
        text = text[:match.start()].strip()
    text = text.rstrip(",;").strip()
    labelled = _LABEL.sub("", text, count=1)
    if labelled != text and labelled:
        text = labelled.strip()
    if not text:
        return had_mail
    words = text.split()
    if len(words) > AUTHOR_ENTRY_MAX_WORDS:
        return False
    if len(words) == 1 and had_mail:
        return True  # a handle and a mail address ("madler <madler@...>")
    if len(words) == 1 and not had_contact:
        first = next((c for c in words[0] if c.isalpha()), "")
        if first.isupper() or first.islower():
            return False  # one cased word alone: a heading, a keyword, a filler
    last = len(words) - 1
    return all(_name_word(w, 0 < i < last) for i, w in enumerate(words))


def read_for_shape(run_dir, scanned):
    """The file's text for its shape alone, after checking its content hash.

    A file not in UTF-8 is read as ISO-8859-1 here, which maps every byte, so
    the shape can be told; nothing read here is written out.
    """
    path = Path(run_dir) / scanned["path"]
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise SystemExit(f"transform_interpretation: cannot read {scanned['path']} "
                         f"under --run-dir ({exc}) -- fail closed")
    want = scanned.get("content_hash") or ""
    if want.startswith("sha256:"):
        got = "sha256:" + hashlib.sha256(data).hexdigest()
        if got != want:
            raise SystemExit(f"transform_interpretation: {scanned['path']} under --run-dir "
                             f"is not the file the scan read ({got} != {want}) -- fail closed")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("iso-8859-1")


def mainly_author_entries(text, scanner_authors):
    """At least half of the non-blank lines are author entries (and one is)."""
    marked = set()
    for author in scanner_authors or []:
        if author.get("start_line"):
            marked.update(range(author["start_line"],
                                (author.get("end_line") or author["start_line"]) + 1))
    non_blank = entries = 0
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        non_blank += 1
        if number in marked or author_entry(line):
            entries += 1
    return entries > 0 and entries >= AUTHOR_ROLE_MIN_SHARE * non_blank


def is_compound(key):
    """An AND / OR / WITH expression rather than a single scanner key."""
    return any(f" {op} " in f" {key.lower()} " for op in ("and", "or", "with"))


def is_marker_key(key):
    # A compound expression is a combination of identified licenses, never a
    # marker, even when its first key starts with "generic-". Scan
    # copies no facts for a compound expression, so it always reaches this
    # fallback; a prefix test alone would drop the whole expression, the
    # identified license in it included, as not-a-license.
    if is_compound(key):
        return False
    return key in MARKER_KEYS or key.startswith("generic-")


def marker_category(key):
    """Map a marker key to its meaning category, by key (the fallback path)."""
    if key.endswith("-reference"):
        return "unresolved-reference"
    if key in ("warranty-disclaimer", "commercial-license") or key.startswith("generic-"):
        return "not-a-license"
    return "unknown"  # unknown / unknown-license / free-unknown


def classify_by_scanner_facts(block):
    """(kind, marker_category) from the scanner's own facts, or None.

    Returns None when this match carries no facts -- a compound
    expression, which scan does not annotate. The caller
    then falls back to the key set above.

    marker_category stays the four values the schema already has: a held
    generic key (Commercial, Proprietary Free, Copyleft) is ``unknown``,
    because what is unknown is *which* license it is. That it belongs to a
    family worth care is said at the human gate, from the facts carried here,
    and is deliberately not stamped into the artifact.
    """
    if block.get("category") is None:
        return None
    if block.get("is_unknown"):
        if block.get("is_license_reference"):
            return "marker", "unresolved-reference"
        return "marker", "unknown"
    if block.get("is_generic"):
        category = block["category"]
        if category in GENERIC_NOT_A_LICENSE_CATEGORIES:
            return "marker", "not-a-license"
        if category in GENERIC_DETECTION_CATEGORIES:
            return "detection", None
        # A family worth a second look (Commercial, Proprietary Free,
        # Copyleft), or a category neither set knows: hold it either way.
        return "marker", "unknown"
    return "detection", None


def build_spdx_map(raw):
    """scanner key -> scanner's own SPDX, most specific first (do not invent).

    Fallback for scan results whose layer-2 block does not carry the per-match
    ``license_expression_spdx`` yet: per-match pairs are the most
    precise (a compound detection still exposes each match's own SPDX);
    detection-level and file-level pairs are further fallbacks.
    """
    spdx = {}
    for det in raw.get("license_detections", []) or []:
        for m in det.get("matches", []) or []:
            k, v = m.get("license_expression"), m.get("license_expression_spdx")
            if k and v:
                spdx.setdefault(k, v)
    for det in raw.get("license_detections", []) or []:
        k, v = det.get("license_expression"), det.get("license_expression_spdx")
        if k and v:
            spdx.setdefault(k, v)
    for clue in raw.get("license_clues", []) or []:
        k, v = clue.get("license_expression"), clue.get("license_expression_spdx")
        if k and v:
            spdx.setdefault(k, v)
    k = raw.get("detected_license_expression")
    v = raw.get("detected_license_expression_spdx")
    if k and v:
        spdx.setdefault(k, v)
    return spdx


def index_raw_matches(raw):
    """(rule_identifier, start_line, end_line) -> raw match/clue record."""
    idx = {}
    for det in raw.get("license_detections", []) or []:
        for m in det.get("matches", []) or []:
            idx.setdefault((m.get("rule_identifier"), m.get("start_line"), m.get("end_line")), m)
    for clue in raw.get("license_clues", []) or []:
        idx.setdefault((clue.get("rule_identifier"), clue.get("start_line"), clue.get("end_line")), clue)
    return idx


def enrich_scancode_block(block, raw_match):
    """Extend the layer-2 scanner block with the match-nature fields.

    Precedence: values already in the block win; else the preserved raw match.
    """
    out = dict(block)
    if raw_match:
        if "license_expression_spdx" not in out and raw_match.get("license_expression_spdx"):
            out["license_expression_spdx"] = raw_match["license_expression_spdx"]
        if "from_file" not in out and raw_match.get("from_file"):
            out["from_file"] = raw_match["from_file"]
        if "matched_length" not in out and raw_match.get("matched_length") is not None:
            out["matched_length"] = raw_match["matched_length"]
        if "rule_relevance" not in out and raw_match.get("rule_relevance") is not None:
            out["rule_relevance"] = raw_match["rule_relevance"]
    return out


def match_type_of(block):
    """Exclusive direct mapping of the rule nature flags; no flag -> unknown."""
    for flag, mt in FLAG_TO_MATCH_TYPE.items():
        if block.get(flag):
            return mt
    return "unknown"


def normalize_file(scanned, run_dir):
    """One scanned file -> one fileFinding (licenses, copyrights, roles)."""
    raw = scanned.get("raw_output", {}) or {}
    spdx = build_spdx_map(raw)
    raw_idx = index_raw_matches(raw)

    licenses = []
    for det in scanned.get("licenses", []) or []:
        key = det["license"]
        block = det.get("scancode", {}) or {}
        raw_match = raw_idx.get(
            (block.get("rule"), det["location"]["start_line"], det["location"]["end_line"])
        )
        block = enrich_scancode_block(block, raw_match)
        # The scanner's own facts decide when it carries them; the
        # key set is the fallback for a scan result that carries none.
        judged = classify_by_scanner_facts(block)
        if judged is None:
            judged = (("marker", marker_category(key)) if is_marker_key(key)
                      else ("detection", None))
        kind, category = judged
        entry = {
            "raw": key,
            "kind": kind,
            "scanner": det.get("scanner", "scancode"),
            "location": det["location"],
        }
        if kind == "marker":
            entry["expression"] = None
            entry["marker_category"] = category
        else:
            # The scanner's own per-match SPDX carried in layer 2 comes first; the key->SPDX map from raw_output is the fallback.
            expression = block.get("license_expression_spdx") or spdx.get(key)
            if expression is None:
                # Unmappable real key: keep it verbatim rather than invent.
                expression = key
            entry["expression"] = expression
            entry["match_type"] = match_type_of(block)
            from_file = block.get("from_file")
            if from_file and from_file != scanned["path"]:
                # The scanner resolved a reference and brought in the
                # referenced file's text: not this file's own body.
                entry["resolved_from"] = from_file
        entry["scancode"] = block
        # Field order: expression first (schema-documented shape).
        ordered = {"expression": entry.get("expression"), "raw": entry["raw"], "kind": entry["kind"]}
        if "marker_category" in entry:
            ordered["marker_category"] = entry["marker_category"]
        if "match_type" in entry:
            ordered["match_type"] = entry["match_type"]
        if "resolved_from" in entry:
            ordered["resolved_from"] = entry["resolved_from"]
        ordered["scanner"] = entry["scanner"]
        ordered["location"] = entry["location"]
        ordered["scancode"] = entry["scancode"]
        licenses.append(ordered)

    copyrights = []
    for c in scanned.get("copyrights", []) or []:
        entry = {"statement": c["statement"]}
        if c.get("holder"):
            entry["holder"] = c["holder"]
        entry["scanner"] = c.get("scanner", "scancode")
        entry["location"] = c["location"]
        copyrights.append(entry)

    roles = []
    is_source = bool(raw.get("is_source"))
    pct = raw.get("percentage_of_license_text") or 0
    if not is_source and pct >= LICENSE_ROLE_MIN_PERCENTAGE:
        roles.append("license")
    if not is_source and copyrights:
        roles.append("copyright")
    if (not is_source and "license" not in roles and raw.get("is_binary") is not True
            and mainly_author_entries(read_for_shape(run_dir, scanned),
                                      raw.get("authors"))):
        roles.append("author")

    finding = {
        "path": scanned["path"],
        "content_hash": scanned["content_hash"],
        "roles": roles,
        "licenses": licenses,
        "copyrights": copyrights,
    }
    return finding


def package_top(paths):
    """materials/upstream/<topdir>/ prefix shared by the scanned files."""
    for p in paths:
        m = re.match(r"^(materials/upstream/[^/]+/)", p)
        if m:
            return m.group(1)
    raise SystemExit("cannot determine the materials/upstream/<topdir>/ prefix")


#: Detections that are a file's own licence text or notice (not a reference
#: line, a tag, an intro or a clue), which is what a declaration rests on.
OWN_TEXT_MATCH_TYPES = ("license-text", "license-notice")

#: Declaration kinds recorded for what a file says but never inherited from:
#: `other-file` is a licence text or notice in a file that is not a licence
#: document (a README, a manual page, a document). Stage 7 inherits only from
#: the other kinds; where such a text disagrees with what the files beside it
#: inherit, stage 7's gate asks about each of them.
NOT_INHERITED_KINDS = ("other-file",)


def own_text_detections(finding):
    """The detections that are this file's own licence text or notice."""
    return [l for l in finding["licenses"]
            if l["kind"] == "detection"
            and l.get("match_type") in OWN_TEXT_MATCH_TYPES
            and not l.get("resolved_from")]


def mark_conflicts(decls):
    """Mark `status: conflict` on every inherited-from declaration of a scope
    whose declarations do not all say the same expression (a conflict is
    a split within one scope; this transform records it and
    resolves nothing). Kinds never inherited from are not compared here: where
    one disagrees with what the files beside it inherit, stage 7 raises those
    files instead."""
    by_scope = {}
    for d in decls:
        if d.get("source_kind") in NOT_INHERITED_KINDS:
            continue
        scope = d.get("scope") or {}
        by_scope.setdefault((scope.get("kind"), scope.get("target")), []).append(d)
    for group in by_scope.values():
        if len({d.get("expression") for d in group}) > 1:
            for d in group:
                d["status"] = "conflict"
    return decls


def build_declarations(dispatcher, findings, prefix, source_paths=frozenset()):
    """Self-declarations: manifest statements, licence documents, and the
    licence texts in other files that are not source.

    - A file with the `license` role is a licence document: each distinct
      expression it was detected to carry is one `license-file` declaration,
      inherited by the files below its folder.
    - Any other file that is not source, whose own body carries a licence
      text or notice, gives one `other-file` declaration per distinct
      expression of those detections. It records what the file says and is
      never inherited from (`NOT_INHERITED_KINDS`); the role -- a predominance
      heuristic -- decides which kind, not whether the text is recorded.
    - Declarations of one scope that disagree are all marked `conflict`
      (`mark_conflicts`).
    """
    decls = []
    for st in dispatcher.get("statements", []) or []:
        decls.append(st)  # dispatcher already emits normalized statements
    for f in findings:
        if "license" in f["roles"]:
            kind = "license-file"
            detections = [l for l in f["licenses"] if l["kind"] == "detection"]
        elif f["path"] not in source_paths:
            kind = "other-file"
            detections = own_text_detections(f)
        else:
            continue
        if not detections:
            continue  # legal-looking name with no substance is a gate exception
        rel = f["path"][len(prefix):]
        parent = str(Path(rel).parent)
        scope = {"kind": "package"} if parent == "." else {"kind": "subtree", "target": parent}
        seen = set()
        for det in detections:
            if det["expression"] in seen:
                continue
            seen.add(det["expression"])
            decls.append(
                {
                    "expression": det["expression"],
                    "raw": det["raw"],
                    "source_kind": kind,
                    "scope": dict(scope),
                    "provenance": "upstream-author",
                    "content_sha256": f["content_hash"],
                    "status": "mapped",
                    "location": {
                        "path": f["path"],
                        "lines": [
                            det["location"]["start_line"],
                            det["location"]["end_line"],
                        ],
                    },
                }
            )
    return mark_conflicts(decls)


def read_scope_units(scope_path):
    """distribution-units [{name, files[]}] from distribution-scope.yaml."""
    text = Path(scope_path).read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        doc = yaml.safe_load(text)
        return [
            {"name": u["name"], "files": list(u.get("files", []) or [])}
            for u in (doc.get("distribution-units") or [])
        ]
    except ImportError:
        pass
    # Minimal fallback: read just distribution-units names and files.
    units, current, in_units, in_files = [], None, False, False
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].rstrip()
        if not stripped.strip():
            continue
        if re.match(r"^distribution-units:\s*$", stripped):
            in_units = True
            continue
        if in_units and re.match(r"^\S", stripped):  # next top-level key
            break
        if not in_units:
            continue
        m = re.match(r"^\s*-\s+name:\s*(\S+)", stripped)
        if m:
            current = {"name": m.group(1), "files": []}
            units.append(current)
            in_files = False
            continue
        if re.match(r"^\s+files:\s*$", stripped):
            in_files = True
            continue
        m = re.match(r"^\s+-\s+(\S+)", stripped)
        if m and in_files and current is not None:
            current["files"].append(m.group(1))
            continue
        if re.match(r"^\s+\w[\w-]*:", stripped):
            in_files = False
    return units


def carried_exceptions(findings, declarations):
    """The exceptions this stage carries forward, derived from its own output.

    Which entries are exceptions is stated by this skill's SKILL.md (Gate).
    Deriving them here, rather than leaving the orchestrator to compose ids by
    eye, is what keeps a person's disposition re-applying across re-runs: a hand-composed id can address a finding by its position
    (``file_findings[74].licenses[0]``) while the next run addresses the same
    finding by path, which gives the same exception two ids. The spelling
    itself lives in the orchestrator's ``exception_id.py`` -- one place for
    every stage.

    **Two of the Gate's four kinds are not derived here**, and both are open on
    purpose rather than forgotten.

    - A *role mismatch* -- a filename that reads as a licence document while
      the content yields no matching role -- needs a judgement about what a
      filename reads as, and nothing in this transform makes one. Deriving it
      would mean inventing the judgement, not reading it.
    - A *degraded trace* has nowhere to point: a carried exception references
      ``path`` plus ``content_hash``, and the trace record carries no hash for
      a binary (``path`` / ``traced`` / ``unsecured_involved_files`` only).

    Both stay with the person at the gate until the data supports deriving
    them.
    """
    carried = []

    def add(path, content_hash, cid):
        carried.append({"ref": {"path": path, "content_hash": content_hash, "id": cid}})

    for finding in findings:
        # One exception per (file, marker category): the category is in the id,
        # so two kinds of unanswered marker in one file are two questions.
        categories = sorted({
            lic.get("marker_category")
            for lic in finding.get("licenses") or []
            if lic.get("kind") == "marker"
            and lic.get("marker_category") in MARKER_EXCEPTION_CATEGORIES
        })
        for category in categories:
            add(finding["path"], finding["content_hash"],
                exception_id.interpretation(
                    exception_id.interpretation_file_location(finding["path"]),
                    f"marker-{category}"))

    # One exception per file in a conflict: a licence document detected to
    # carry two expressions gives two declarations but one question.
    conflicted = set()
    for declaration in declarations:
        if declaration.get("status") != "conflict":
            continue
        location = declaration.get("location") or {}
        path = location.get("path")
        if not path or path in conflicted:
            continue
        conflicted.add(path)
        add(path, declaration["content_sha256"],
            exception_id.interpretation(
                exception_id.interpretation_declaration_location(path),
                "declaration-conflict"))

    return carried


def incorporated_path(involved):
    """Where the run keeps this file, which is how the rest of the run names it.

    A captured file has two true spellings: the place the build had it
    (``build/zlib-1.3/zconf.h``) and the place the source re-run incorporated it
    into (``materials/build-generated/zlib-1.3/zconf.h``). Stage 4's record keeps
    the first -- that is what it observed, and its own rule says so -- but from
    the partition onwards the run refers to the file by where it now sits, so one
    spelling joins with everything else keyed on a materials path.

    The other way costs this: if an involved file keeps the build spelling and
    the list of distribution units carries it, both consumers that join that list to the
    per-file findings by path miss it -- the provided file is classified as not
    provided, and its copyright notice falls out of the attribution the
    recipient gets.

    The work-area root is one element: the same assumption transform_source.py
    makes when it incorporates the file, and check I2 of check_run_consistency.py
    makes when it checks that it did.
    """
    path = involved["path"]
    if involved.get("origin") != "captured":
        return path
    if path.startswith("materials/"):
        return path  # already the incorporated spelling
    parts = PurePosixPath(path).parts
    if len(parts) < 2:
        raise SystemExit(
            f"captured involved file {path!r} has nothing below the build work "
            f"area root, so where it was incorporated cannot be derived")
    return "materials/build-generated/" + PurePosixPath(*parts[1:]).as_posix()


def build_units(scope_units, trace, findings_by_hash):
    """Distribution unit -> binaries -> involved files, by reference."""
    units = []
    top_status = trace.get("trace_status", "off")
    for su in scope_units:
        # `files` are install-relative paths or glob patterns; a traced
        # binary is named by its build-tree path. The two namespaces meet only at the
        # basename, so join on it -- match the binary's basename against each scope
        # file's basename, exactly or as a glob (e.g. `usr/lib/libz.so.*`).
        # fnmatchcase keeps the match deterministic across platforms; a bare basename
        # in `files` still matches (a scope written with bare basenames stays valid).
        # Stage 4 has already named the unit of a binary it preserved, and it also
        # reads the installed links, which can hold the only name the two share.
        file_names = [Path(f).name for f in su["files"]]
        binaries = []
        for b in trace.get("binaries", []) or []:
            bname = Path(b["path"]).name
            preserved_for = (b.get("preserved_binary") or {}).get("unit")
            if preserved_for != su["name"] and not any(
                    bname == fn or fnmatch.fnmatchcase(bname, fn) for fn in file_names):
                continue
            involved = []
            for i in b.get("involved_files", []) or []:
                finding = findings_by_hash.get(i["content_hash"])
                if finding is None:
                    status = "not-scanned"
                elif any(l["kind"] == "detection" for l in finding["licenses"]):
                    status = "detected"
                else:
                    status = "no-detection"
                entry = {
                    "path": incorporated_path(i),
                    "content_hash": i["content_hash"],
                    "origin": i["origin"],
                }
                if i.get("origin") == "captured":
                    # The build-work-area spelling, kept for the deliverables:
                    # the run's own place for the file means nothing to a
                    # recipient, while "this file was generated during the
                    # build" is what that spelling says.
                    entry["build_path"] = i["path"]
                if i.get("package"):
                    entry["package"] = i["package"]
                entry["detection_status"] = status
                involved.append(entry)
            line = {"binary": b["path"]}
            if b.get("traced_by") == "content-match":
                # Which file it is was read from its bytes, not from the
                # instrumentation, so the build's own status does not lower it.
                line["trace_status"] = "traced"
                line["traced_by"] = "content-match"
            else:
                line["trace_status"] = top_status if b.get("traced") else "unable"
            line["involved_files"] = involved
            binaries.append(line)
        units.append({"unit": su["name"], "binaries": binaries})
    return units


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scan", required=True, help="scan-result.json")
    ap.add_argument("--dispatcher", required=True, help="dispatcher-result.json")
    ap.add_argument("--trace", required=True, help="trace-result.json")
    ap.add_argument("--scope", required=True, help="distribution-scope.yaml")
    ap.add_argument("--out", required=True, help="output interpretation-result.json")
    ap.add_argument(
        "--run-dir", required=True,
        help="the run directory the scanned paths are relative to; the "
        "`author` role reads a non-source document's lines from it",
    )
    args = ap.parse_args(argv)

    scan = json.loads(Path(args.scan).read_text(encoding="utf-8"))
    dispatcher = json.loads(Path(args.dispatcher).read_text(encoding="utf-8"))
    trace = json.loads(Path(args.trace).read_text(encoding="utf-8"))

    findings = [normalize_file(f, args.run_dir) for f in scan["scanned_files"]]
    prefix = package_top([f["path"] for f in findings])
    source_paths = frozenset(
        f["path"] for f in scan["scanned_files"]
        if (f.get("raw_output") or {}).get("is_source"))
    declarations = build_declarations(dispatcher, findings, prefix, source_paths)
    findings_by_hash = {f["content_hash"]: f for f in findings}
    units = build_units(read_scope_units(args.scope), trace, findings_by_hash)

    carried = carried_exceptions(findings, declarations)
    result = {
        "schema_version": "1",
        "file_findings": findings,
        "declarations": declarations,
        "units": units,
        "carried_exceptions": carried,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out} (files={len(findings)}, declarations={len(declarations)}, "
          f"units={len(units)}, carried_exceptions={len(carried)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
