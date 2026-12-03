#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a license name where the person gives it, inside the conclusion gate.

**Why here, and not after the gate.** A license name a person types at the
conclusion gate could be checked only once the gate is over, by running the
pinned SPDX id check over the whole of ``conclusion-result.json``, which fails
closed on anything not ``satisfied``. A person who has finished every judgement
would then meet a stop that their own answer caused, with no way back into the
gate that took it -- and a name outside the SPDX list (``LicenseRef-...``)
would stop the run however many times it was looked at. So
the name is checked the moment it is given, and the one that does not hold is
asked again inside the same gate.

**What it says.** One of seven kinds, and which numbered answers the screen
offers for it. The kinds follow the pinned SPDX id and expression check's rules
(``check_spdx_ids.py``); the answers are:

  accepted            the list spells it this way (or the bare ``NONE``), or every
                      name outside the list in it is one the person confirmed
  spelling            same license, different spelling (case, lowercase operator,
                      the ``LicenseRef-`` prefix's case) -> align-to-list | write-another-name
  deprecated          an id the list no longer uses -> align-to-list (the current
                      name) | write-another-name. The pinned SPDX list does not say
                      what replaces a deprecated id; the scanner's pinned license DB
                      does (``other_spdx_license_keys``: ``GPL-2.0+`` is
                      ``GPL-2.0-or-later``). The current name is offered only when
                      the DB names exactly one and the pinned list accepts it;
                      otherwise only write-another-name.
  not-on-list         not in the list and not ``LicenseRef-`` -> write-another-name
  outside-list        a ``LicenseRef-`` name the person made -> record-outside-list |
                      write-another-name
  unsupported-form    valid SPDX that this tool does not write (``+`` after an id,
                      ``DocumentRef-``, ``AdditionRef-``) -> write-another-name
  rewrite             the expression does not parse, an exception stands where a
                      license should, or a reserved word sits inside it -> write-another-name

When an expression has several problems, the strongest is asked first -- rewrite,
not-on-list, unsupported-form, deprecated, spelling, outside-list, in that order:
one question per screen, and the answer to it is checked again.

A ``LicenseRef-scancode-*`` name is the scanner's own and is accepted, as
check_spdx_ids.py leaves that namespace to ScanCode's pinned DB.

**A name outside the list is not an error.** ``LicenseRef-acme-internal`` is how
SPDX writes a license it does not list. The person confirms it once at the gate;
the decision spec then carries it in that cell's ``human_decision.outside_list``,
and from there on it is accepted -- by this tool and by
``apply_conclusion_overrides.py``.

Modes:

  --expression EXPR [--outside-list ID ...]
        One answer, as the person gave it. ``--outside-list`` names the
        ``LicenseRef-`` names already confirmed in this gate.
  --final conclusion-result.json
        Every cell's ``concluded`` in an assembled final, each with its own
        cell's ``outside_list``. Only the concluded values are checked: the
        evidence expressions were checked at their own stage's acceptance step and
        are not a value anyone answers at this gate.

  --run RUN (with --expression, also --cell CELL)
        Also record what was checked in the run, at
        ``<run>/.side/asked/conclusion-names.json`` (one entry per check, the
        latest last: the cell -- a file's path, a unit, or ``package`` --, the
        name as typed, the kind, the suggested name and the answers). The
        screen that asks a name again reads the name from there
        (``render_gate_screen.py --run <run> --path <cell>``), so the name on
        it is the one this tool checked, not text passed to the screen
       . Give the person's answer here exactly as they wrote it:
        the screen puts it in front of them, and their reply is what confirms it.

Output: JSON on stdout (or ``--out``). Exit 0 = accepted; 1 = at least one name
to ask again; 2 = the check could not run (the environment or a usage error),
and **the answer has not been judged** -- say that, and never that the person's
answer was wrong. The output then carries ``cause: environment`` and the fix.

Needs ``license_expression`` (the ScanCode venv), as check_spdx_ids.py does:
run it through ``containers/run.sh --venv scancode``. ``judge`` itself is pure
and stdlib-only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2] / "utadoli" / "scripts"
)

KINDS = ("accepted", "spelling", "deprecated", "not-on-list", "outside-list",
         "unsupported-form", "rewrite")

ALIGN = "align-to-list"
RECORD_OUTSIDE = "record-outside-list"
ANOTHER = "write-another-name"

# Bare values a final cell may hold that are not expressions (check_spdx_ids's
# allow_bare for conclusion-result.json).
BARE_ALLOWED = frozenset({"NONE"})

UNSUPPORTED_CODES = frozenset({"plus-suffix", "documentref", "additionref"})
REWRITE_CODES = frozenset({"syntax", "exception-position", "reserved-marker"})
# license_expression's message when two names stand side by side with no operator.
WORDS_IN_A_ROW = "Invalid symbols sequence"

ENV_FIX = ("run this check with the ScanCode venv (containers/run.sh --venv scancode) "
           "and the pinned list fetched for this run; the answer has not been judged")


def _fix_prefix(expression, token):
    """``licenseref-foo`` -> ``LicenseRef-foo``, inside the expression."""
    return expression.replace(token, "LicenseRef-" + token[len("LicenseRef-"):])


def _replace_token(expression, token, new):
    """Replace one id inside an expression, as a whole id only."""
    return re.sub(r"(?<![A-Za-z0-9.+-])" + re.escape(token) + r"(?![A-Za-z0-9.+-])",
                  new, expression)


def scancode_current_names():
    """deprecated SPDX id -> the one current id the scanner's pinned DB names for
    it. Empty when the DB cannot be read here (then no current name is offered)."""
    try:
        from licensedcode.models import load_licenses
    except ImportError:
        return {}
    seen = {}
    for lic in load_licenses().values():
        current = getattr(lic, "spdx_license_key", None)
        for old in getattr(lic, "other_spdx_license_keys", None) or ():
            seen.setdefault(old, set()).add(current)
    return {old: next(iter(cur)) for old, cur in seen.items()
            if len(cur) == 1 and None not in cur}


def judge(expression, result, confirmed=(), recheck=None, current_names=None):
    """The kind, the suggested spelling and the answers to offer.

    ``result`` is check_spdx_ids.Checker.check(expression). ``confirmed`` holds
    the ``LicenseRef-`` names the person has confirmed. ``recheck`` checks a
    suggested spelling the list's parser did not give (the ``LicenseRef-`` prefix,
    a current name), and may be None when there is nothing to recheck.
    ``current_names`` maps a deprecated id to its current one (or is None).
    """
    if expression in BARE_ALLOWED:
        return {"kind": "accepted", "suggested": None, "options": []}
    reasons = result.get("reasons") or []
    codes = {r.get("code") for r in reasons}
    tokens = {r.get("code"): r.get("token") for r in reasons}

    if codes == {"syntax"} and any(WORDS_IN_A_ROW in (r.get("detail") or "")
                                   for r in reasons):
        # Words with no operator between them ("zlib License") are a license
        # written by its title, not a broken expression: the approved table puts
        # it on the not-on-list row, whose screen says how to write a name.
        return {"kind": "not-on-list", "suggested": None, "options": [ANOTHER]}
    if codes & REWRITE_CODES:
        return {"kind": "rewrite", "suggested": None, "options": [ANOTHER]}
    if "unknown-id" in codes:
        return {"kind": "not-on-list", "suggested": None, "options": [ANOTHER]}
    if codes & UNSUPPORTED_CODES:
        return {"kind": "unsupported-form", "suggested": None, "options": [ANOTHER]}
    if codes & {"deprecated-license", "deprecated-exception"}:
        old = [r.get("token") for r in reasons
               if r.get("code") in ("deprecated-license", "deprecated-exception")]
        suggested = expression
        for token in old:
            new = (current_names or {}).get(token)
            suggested = _replace_token(suggested, token, new) if new else None
            if suggested is None:
                break
        if suggested is not None and recheck is not None:
            again = judge(suggested, recheck(suggested), confirmed)
            if again["kind"] in ("accepted", "outside-list"):
                return {"kind": "deprecated", "suggested": suggested,
                        "options": [ALIGN, ANOTHER]}
        return {"kind": "deprecated", "suggested": None, "options": [ANOTHER]}
    if "licenseref-noncanonical" in codes:
        suggested = _fix_prefix(expression, tokens["licenseref-noncanonical"])
        if recheck is not None:
            again = recheck(suggested)
            if judge(suggested, again, confirmed)["kind"] not in ("accepted", "outside-list"):
                return {"kind": "not-on-list", "suggested": None, "options": [ANOTHER]}
        return {"kind": "spelling", "suggested": suggested, "options": [ALIGN, ANOTHER]}
    if "non-canonical-form" in codes:
        canonical = next(r["canonical"] for r in reasons
                         if r.get("code") == "non-canonical-form")
        return {"kind": "spelling", "suggested": canonical, "options": [ALIGN, ANOTHER]}
    custom = {r.get("token") for r in reasons if r.get("code") == "licenseref-custom"}
    if custom - set(confirmed):
        return {"kind": "outside-list", "suggested": None,
                "outside": sorted(custom - set(confirmed)),
                "options": [RECORD_OUTSIDE, ANOTHER]}
    if codes - {"licenseref-custom"}:
        # A reason this table does not know: ask rather than let it through.
        return {"kind": "rewrite", "suggested": None, "options": [ANOTHER]}
    return {"kind": "accepted", "suggested": None, "options": []}


_CURRENT_NAMES = []


def _current_names():
    """The DB is read only when a deprecated id turns up, and once."""
    if not _CURRENT_NAMES:
        _CURRENT_NAMES.append(scancode_current_names())
    return _CURRENT_NAMES[0]


def _entry(checker, expression, confirmed):
    result = checker.check(expression)
    deprecated = any(r.get("code") in ("deprecated-license", "deprecated-exception")
                     for r in result.get("reasons") or [])
    judged = judge(expression, result, confirmed, recheck=checker.check,
                   current_names=_current_names() if deprecated else None)
    out = {"typed": expression, **judged,
           "reasons": sorted({r.get("code") for r in result.get("reasons") or []})}
    return out


def _cells(final):
    # A cell outside the gate's scope was not asked: it keeps the
    # script's value, NOASSERTION where it had none, and no name in it is one a
    # person gave or approved, so there is nothing to ask again.
    for cell in final.get("files") or []:
        if cell.get("gate_scope") != "outside":
            yield cell, {"path": cell.get("path")}
    for cell in final.get("units") or []:
        yield cell, {"unit": cell.get("unit")}
    if final.get("package") and final["package"].get("gate_scope") != "outside":
        yield final["package"], {"package": True}


def check_final(checker, final):
    items, accepted = [], 0
    for cell, where in _cells(final):
        value = cell.get("concluded")
        if not isinstance(value, str):
            continue
        hd = cell.get("human_decision") or {}
        entry = _entry(checker, value, hd.get("outside_list") or ())
        if entry["kind"] == "accepted":
            accepted += 1
            continue
        typed_by = ("person" if hd.get("action") in ("select", "resolve", "override")
                    else "tool")
        items.append({"cell": cell.get("id"), **where, "typed_by": typed_by, **entry})
    return {"accepted": accepted, "items": items}


def _environment(message, args):
    report = {"cause": "environment", "error": message, "fix": ENV_FIX}
    _write(report, args)
    print(f"check_concluded_names: {message} -- {ENV_FIX}", file=sys.stderr)
    return 2


def _write(report, args):
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


NAMES_RECORD = Path(".side") / "asked" / "conclusion-names.json"


def record(run, entries):
    """Add ``entries`` (each with ``cell``) to the run's record of name checks."""
    path = Path(run) / NAMES_RECORD
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {"checks": []}
    held.setdefault("checks", []).extend(entries)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(held, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def _recorded(entry):
    return {key: entry.get(key) for key in ("typed", "kind", "suggested", "options")}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check_concluded_names.py")
    ap.add_argument("--license-ids", required=True,
                    help="the pinned SPDX list directory this run uses")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--expression", help="one answer, as the person gave it")
    mode.add_argument("--final", help="an assembled conclusion-result.json")
    ap.add_argument("--outside-list", action="append", default=[], metavar="ID",
                    help="a LicenseRef- name already confirmed in this gate (repeatable)")
    ap.add_argument("--out", help="write the JSON here (default: stdout)")
    ap.add_argument("--run", help="also record the check in this run")
    ap.add_argument("--cell", help="with --expression and --run: the file's path, "
                    "the unit, or 'package' the answer is for")
    args = ap.parse_args(argv)
    if args.run and args.expression is not None and not args.cell:
        ap.error("--run with --expression needs --cell")

    sys.path.insert(0, str(_ORCH_SCRIPTS))
    try:
        import check_spdx_ids  # noqa: E402  (exits 2 without license_expression)
    except SystemExit:
        return _environment("license_expression is not importable here", args)
    try:
        licenses, exceptions, meta = check_spdx_ids.load_registry(args.license_ids)
    except Exception as e:  # noqa: BLE001
        return _environment(f"cannot load the pinned list: {e}", args)
    checker = check_spdx_ids.Checker(licenses, exceptions)
    listed = {"tag": meta.get("tag")} if meta else {"dir": args.license_ids}

    if args.expression is not None:
        report = {"license_list": listed,
                  **_entry(checker, args.expression, args.outside_list)}
        asking = report["kind"] != "accepted"
        if args.run:
            record(args.run, [{"cell": args.cell, **_recorded(report)}])
    else:
        try:
            final = json.loads(Path(args.final).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"check_concluded_names: cannot read {args.final}: {e}", file=sys.stderr)
            return 2
        report = {"license_list": listed, **check_final(checker, final)}
        asking = bool(report["items"])
        if args.run and report["items"]:
            record(args.run, [{"cell": item.get("path") or item.get("unit")
                               or "package", **_recorded(item)}
                              for item in report["items"]])
    _write(report, args)
    return 1 if asking else 0


if __name__ == "__main__":
    sys.exit(main())
