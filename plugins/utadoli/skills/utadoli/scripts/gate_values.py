#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""The values a deciding screen's block carries, read from the run's records.

**Why this exists.** What sits between a block's two dotted rules was not
written by a model: it is a value of the run's records, or a word a table
holds. A deciding screen's question has places for values -- the
file it asks about, the name a person typed, the approver. Filled with whatever
text the orchestrator passes, those places would hold a model's words while
the block still read as the tool's.
So the values are read here, from the run, and what the caller gives is only
*which* entry of a record the screen is about: a path, an item, a unit, a
group, a check. A selector the record does not hold is refused, so no text of
the caller's reaches the block unless the record already holds it.

**A value a person typed is recorded first, and read back from the record.**
A name the person gave for a license reaches the screen that asks it again
only through the record the name check wrote when it checked that answer
(``.side/asked/conclusion-names.json``), and a file's answer that its unit does
not hold, only through the report the assembly wrote
(``.side/asked/conclusion-units.json``), and a file a licence's text would come
from that the gate has not asked about, only through the report the assembly
wrote of those (``.side/asked/conclusion-text-sources.json``). The screen puts the recorded text in
front of the person, and their answer to it is what confirms it.

**A screen whose choices are the plan's own.** Stage 9 report's heading
screen, the screen of a group's changes and the approval screen number the
ways the plan lets them change (``offers_for``): one choice per option a row
offers beside what the plan takes, each naming the row and the option the
approval records (``choose``), so a choice with no way on cannot reach the
screen and a way the plan offers cannot be missing from it. Adding a line and
taking a notice out are one choice each for the group: the person names the
file and the line, and ``choose`` says where that place goes
(``add-line:<id>=FILE:LINE``). Files are named from the package's top
directory (``in_package``).

**One function for the tool and the exit hook.** ``values_for`` builds a
screen's values from the run; ``check_shown`` takes the values a block on
screen carries, uses them as the selectors, builds the values again, and says
what differs. The display hook has no run in hand and goes on judging the
block's shape alone (``gate_screen.judge``).

Stdlib only; reads the run's records and the set's own tables, writes nothing.
"""
import json
import re
import sys
from pathlib import Path

from encoding_waits import encoding_waits

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent.parent
SCOPE_EXAMPLE = SKILLS / "utadoli-scope" / "references" / "distribution-scope.example.yaml"

ASKED = Path(".side") / "asked"
NAMES_RECORD = ASKED / "conclusion-names.json"
UNITS_RECORD = ASKED / "conclusion-units.json"
TEXT_RECORD = ASKED / "conclusion-text-sources.json"
MACHINE = Path("stages") / "conclusion-machine.json"
ORDERING = Path("gate-ordering") / "conclusion.json"
# The gates that keep sentences in a wording file the person confirms. Stage 9
# report keeps the reasons for the rows the person changed in
# report-wording.yaml, the same way (the report skill's SKILL.md, Gate).
WORDING_STAGES = ("conclusion", "assessment", "report", "verification")
JOIN_FILES = ", "
JOIN_LICENSES = " AND "

# The heads of stage 8 assessment's gate reasons each item screen answers
# (utadoli-assessment/SKILL.md, the go/no-go).
ASSESSMENT_REASONS = {
    "assessment-item-license-open": ("noassertion", "unresolved-or"),
    "assessment-item-no-obligations": ("missing-from-obligation-db",),
    "assessment-item-combination": ("incompatible-licenses", "license-propagation",
                                    "compatibility-uncertain"),
    "assessment-item-usage-unknown": ("usage-unknown",),
}

# Which name screen goes with which answers the name check offers.
NAME_SCREENS = {
    ("align-to-list", "write-another-name"): "conclusion-name-align",
    ("record-outside-list", "write-another-name"): "conclusion-name-outside",
    ("write-another-name",): "conclusion-name-another",
}


class ValueError_(Exception):
    """A selector the run's record does not hold, or a record that is not
    there. Said in one sentence, for the caller to print."""


# The selectors each screen takes, besides the run. A screen not named here
# takes the run alone. ``paths`` is one or more; the others are one value.
SELECTORS = {
    "scope-item-propose": ("item",),
    "scope-item-rewrite": ("item",),
    "conclusion-cell": ("paths",),
    "conclusion-name-align": ("paths",),
    "conclusion-name-outside": ("paths",),
    "conclusion-name-another": ("paths",),
    "conclusion-unit-holds": ("paths",),
    "conclusion-unit-extras": ("paths",),
    "conclusion-text-source": ("paths",),
    "wording-file": ("stage",),
    "assessment-item-license-open": ("unit",),
    "assessment-item-no-obligations": ("unit",),
    "assessment-item-combination": ("unit",),
    "assessment-item-usage-unknown": ("unit",),
    "report-group": ("group",),
    "report-group-change": ("group",),
    "verification-check": ("check",),
}

# The placeholder that names the selector, for reading it back off a block.
SELECTOR_ON_SCREEN = {"item": "item", "paths": "files", "stage": "path",
                      "unit": "item", "group": "group", "check": "check"}


def _json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError_(f"the run has no {path}") from None
    except (OSError, ValueError) as error:
        raise ValueError_(f"cannot read {path}: {error}") from None


def _staged_or_final(run, name):
    """``<run>/.staging/<name>`` while the gate is open, else ``<run>/<name>``."""
    for path in (Path(run) / ".staging" / name, Path(run) / name):
        if path.is_file():
            return _json(path)
    raise ValueError_(f"the run has neither .staging/{name} nor {name}")


def _one(selectors, name, key):
    value = selectors.get(name)
    if isinstance(value, (list, tuple)):
        value = value[0] if len(value) == 1 else None
    if not value:
        raise ValueError_(f"the screen {key!r} is about one {name}; give it")
    return value


def _paths(selectors, key):
    paths = list(selectors.get("paths") or [])
    if not paths:
        raise ValueError_(f"the screen {key!r} is about a file; give its --path")
    return paths


# --- one reader per screen -------------------------------------------------

def _startup_resume(run, selectors, key):
    manifest = Path(run) / "manifest.json"
    if not manifest.is_file():
        raise ValueError_(f"{run} is not a run directory (no manifest.json)")
    return {"run": str(Path(run).resolve())}


def _approver(run, selectors, key):
    approver = ((_json(Path(run) / "manifest.json").get("run") or {})
                .get("approver"))
    if not approver:
        raise ValueError_("the manifest's run.approver is empty")
    return {"approver": approver}


def scope_items(run):
    """Every item path a stage 1 proposal can be about: the ones the shipped
    declaration template holds. Not the run's draft: the orchestrator writes
    that file, and an item it wrote there before the person confirmed it would
    otherwise reach the block as a value of the record."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from render_scope import addressable
    return addressable(SCOPE_EXAMPLE.read_text(encoding="utf-8").splitlines())


def _scope_item(run, selectors, key):
    item = _one(selectors, "item", key)
    if item not in scope_items(run):
        raise ValueError_(f"the declaration template has no item {item!r}")
    return {"item": item}


def _cell(run, selectors, key):
    record = _json(Path(run) / MACHINE)
    known = {cell.get("path") for cell in record.get("files") or []}
    paths = _paths(selectors, key)
    for path in paths:
        if path not in known:
            raise ValueError_(f"{MACHINE} has no file {path!r}")
    return {"files": JOIN_FILES.join(paths)}


def _name(run, selectors, key):
    cell = _one(selectors, "paths", key)
    entries = [e for e in (_json(Path(run) / NAMES_RECORD).get("checks") or [])
               if e.get("cell") == cell]
    if not entries:
        raise ValueError_(f"{NAMES_RECORD} holds no name check for {cell!r}; "
                          f"check the answer with check_concluded_names.py "
                          f"--run first")
    entry = entries[-1]
    screen = NAME_SCREENS.get(tuple(entry.get("options") or ()))
    if screen != key:
        raise ValueError_(f"the last name check for {cell!r} offers "
                          f"{entry.get('options')}, which is the screen "
                          f"{screen!r}, not {key!r}")
    values = {"files": cell, "typed": entry.get("typed")}
    if key == "conclusion-name-align":
        values["suggested"] = entry.get("suggested")
    return values


def _unit_gap(run, selectors, key):
    path = _one(selectors, "paths", key)
    which = "unit_holds" if key == "conclusion-unit-holds" else "unit_extras"
    licenses = "missing" if key == "conclusion-unit-holds" else "extra"
    entries = [e for e in (_json(Path(run) / UNITS_RECORD).get(which) or [])
               if e.get("file") == path]
    if not entries:
        raise ValueError_(f"{UNITS_RECORD} holds no {which} entry for {path!r}")
    entry = entries[-1]
    shown = entry.get(licenses)
    if isinstance(shown, list):
        shown = JOIN_LICENSES.join(shown)
    return {"files": path, "typed": entry.get("answered"), "unit": entry.get("unit"),
            "unit-license": entry.get("unit_concluded"), licenses: shown}


def _text_source(run, selectors, key):
    path = _one(selectors, "paths", key)
    entries = [e for e in (_json(Path(run) / TEXT_RECORD).get("text_sources") or [])
               if e.get("file") == path]
    if not entries:
        raise ValueError_(f"{TEXT_RECORD} holds no text_sources entry for {path!r}")
    entry = entries[-1]
    brought = [b.get("path") or b.get("unit") for b in entry.get("brought_by") or []]
    return {"files": path, "license": entry.get("license"),
            "answered-by": JOIN_FILES.join(b for b in brought if b) or None}


def _settled(run, selectors, key):
    settled = _json(Path(run) / ORDERING).get("settled") or {}
    count, units = settled.get("cell_count"), settled.get("units")
    if count is None or not isinstance(units, list):
        raise ValueError_(f"{ORDERING} does not say how many files and units are "
                          "approved once; order the gate again")
    return {"count": str(count),
            "units": str(sum(1 for u in units if u.get("asked") == "approved-once"))}


def _wording(run, selectors, key):
    stage = _one(selectors, "stage", key)
    if stage not in WORDING_STAGES:
        raise ValueError_(f"no stage {stage!r} takes a wording file "
                          f"(one of {', '.join(WORDING_STAGES)})")
    path = (Path(run) / ".side" / f"{stage}-wording.yaml").resolve()
    if not path.is_file():
        raise ValueError_(f"the draft {path} is not placed yet")
    return {"path": str(path)}


def _assessment_item(run, selectors, key):
    unit = _one(selectors, "unit", key)
    record = _staged_or_final(run, "assessment-result.json")
    heads = ASSESSMENT_REASONS[key]
    for entry in record.get("units") or []:
        if entry.get("unit") != unit:
            continue
        reasons = (entry.get("gate") or {}).get("reasons") or []
        if any(r.split(":", 1)[0] in heads for r in reasons):
            return {"item": unit}
        raise ValueError_(f"the unit {unit!r} carries no reason the screen "
                          f"{key!r} answers ({', '.join(heads)})")
    raise ValueError_(f"assessment-result.json has no unit {unit!r}")


def _plan(run):
    for path in (Path(run) / ".staging" / "stages" / "report-plan.json",
                 Path(run) / "stages" / "report-plan.json"):
        if path.is_file():
            return _json(path)
    raise ValueError_("the run has no stages/report-plan.json")


def _heading(run, selectors, key):
    _heading_row(_plan(run))
    return {}


def _heading_row(plan):
    row = next((r for r in plan.get("rows") or [] if r.get("id") == "heading"), None)
    ids = [o.get("id") for o in (row or {}).get("options") or []]
    if not row or ids[:1] != [row.get("default")] or row.get("default") != "name":
        raise ValueError_("the plan's heading row does not start with the name, "
                          "the heading it takes when nothing is changed")
    return row


def _group(run, selectors, key):
    group = _one(selectors, "group", key)
    rows = [r for r in _plan(run).get("rows") or []
            if r.get("kind") == "license-text" and r.get("license_id") == group]
    if not rows:
        raise ValueError_(f"the plan has no group {group!r}")
    return {"group": group}


def _approve(run, selectors, key):
    _plan(run)
    return {}


# --- the plan's offers (stage 9 report) -------------------------------------

def _one_line(value, what):
    value = "" if value is None else str(value)
    if not value.strip() or "\n" in value or value != value.strip():
        raise ValueError_(f"the plan gives {what} no one-line value to offer")
    return value


def _offer(kind, row, option=None, **values):
    offer = {"kind": kind, "row": row["id"],
             "values": {k: _one_line(v, f"{row['id']}'s {k}") for k, v in values.items()}}
    if option is not None:
        offer["choose"] = f"{row['id']}={option}"
    return offer


def _changes(row):
    """The options of ``row`` a person may change it to: selectable, not the
    one the plan takes."""
    return [o for o in row.get("options") or []
            if o.get("selectable") and o.get("id") != row.get("default")]


PACKAGE_ROOT = re.compile(r"^materials/upstream/[^/]+/")


def in_package(path):
    """A file as the screens name it, and as the person names it back: from the
    package's top directory (``zlib.h``), not the run's."""
    return PACKAGE_ROOT.sub("", str(path or ""), count=1)


def _where(place):
    """Where a notice or a name was read, as the plan records it: the file and
    its lines. A notice's words and a name are upstream text, which no script
    prints; the excerpt block above the question quotes them to the
    person with the same file and lines."""
    path = place.get("path")
    start, _, end = str(place.get("location") or "").partition("-")
    if not path or not start:
        raise ValueError_("the plan records no file and line to name it by")
    lines = f"line {start}" if end in ("", start) else f"lines {start}-{end}"
    return f"{in_package(path)}, {lines}"


def _spelt(rows_by_id, row, option):
    """The first place the notice is written in ``option``'s spelling."""
    notice = rows_by_id.get(row.get("notice")) or {}
    for source in notice.get("sources") or []:
        if source.get("statement") == option.get("statement"):
            return source
    raise ValueError_(f"the plan records no place for {option.get('id')!r} of "
                      f"{row.get('id')!r}")


def _document_offers(row):
    out = []
    for option in _changes(row):
        kind = {"include": "document-in", "leave-out": "document-out"}.get(option["id"])
        if kind:
            out.append(_offer(kind, row, option["id"], name=row.get("name")))
    return out


def _heading_offers(run, selectors, key):
    row = _heading_row(_plan(run))
    out = []
    for option in row["options"]:
        if not option.get("selectable"):
            continue
        if option["id"] == "written":
            out.append(_offer("written", row, "written"))
        elif option["id"] == row["default"]:
            out.append(_offer("name", row, None, heading=option.get("value")))
        elif option["id"] == "name-version":
            out.append(_offer("name-version", row, option["id"],
                              heading=option.get("value")))
        else:
            raise ValueError_(f"the heading row offers {option['id']!r}, which "
                              f"the screen has no words for")
    return out


TEXT_KINDS = {"license-text": "text", "exception-text": "exception-text"}


def _group_offers(run, selectors, key):
    """The changes a group allows, in the plan's order, then adding a line,
    taking a notice out when the plan puts one in, and going back."""
    group = _group(run, selectors, key)["group"]
    rows = _plan(run).get("rows") or []
    rows_by_id = {row.get("id"): row for row in rows}
    out, take_out, add = [], False, None
    for row in rows:
        kind = row.get("kind")
        if kind == "legal-document":
            if row.get("placed_after") == f"license-text:{group}":
                out += _document_offers(row)
            continue
        if row.get("license_id") != group:
            continue
        for option in _changes(row):
            if kind in TEXT_KINDS:
                out.append(_offer(TEXT_KINDS[kind], row, option["id"],
                                  path=in_package(option.get("path")),
                                  lines=f"{option.get('start_line')}-"
                                        f"{option.get('end_line')}"))
            elif kind == "copyright-notice" and option["id"] == "include":
                out.append(_offer("notice-in", row, "include",
                                  where=_where((row.get("sources") or [{}])[0])))
            elif kind == "copyright-notice" and option["id"] == "leave-out":
                # One choice for every notice put in: the person names the
                # one to take out by the file and the line it was read at.
                take_out = True
            elif kind == "added-line" and option["id"] == "lines":
                add = row
            elif kind == "notice-spelling":
                out.append(_offer("spelling", row, option["id"],
                                  where=_where(_spelt(rows_by_id, row, option))))
            elif kind == "author-line" and option["id"] == "rights-holder":
                out.append(_offer("rights-holder", row, "rights-holder",
                                  where=_where(row)))
            elif kind == "file-encoding":
                continue  # asked on its own screen, before the groups
            else:
                raise ValueError_(f"the plan offers {row['id']!r} the option "
                                  f"{option['id']!r}, which the group's screen "
                                  f"has no words for")
    if add is not None:
        offer = _offer("add-line", add, None, group=group)
        offer["choose"] = f"add-line:{group}=FILE:LINE"
        out.append(offer)
    if take_out:
        out.append({"kind": "take-out", "row": f"take-out:{group}", "values": {},
                    "choose": f"take-out:{group}=FILE:LINE"})
    # A line the person wants is in a file stage 7 concluded otherwise: the
    # conclusion is what is wrong, so the run goes again from there.
    out.append({"kind": "back-to-conclusion", "row": "screen", "values": {}})
    out.append({"kind": "back", "row": "screen", "values": {},
                "back_to": f"report-group --group {group}"})
    return out


def _group_change(run, selectors, key):
    group = _group(run, selectors, key)["group"]
    changes = [o for o in _group_offers(run, selectors, key)
               if o["kind"] not in ("back", "back-to-conclusion")]
    together = (f"Any of 1-{len(changes)} may be chosen together." if len(changes) > 1
                else "1 is the one change it allows.")
    return {"group": group, "together": together}


def _approve_offers(run, selectors, key):
    plan = _plan(run)
    rows = plan.get("rows") or []
    out = []
    for row in rows:
        if row.get("kind") == "legal-document" and row.get("placed_after") == "heading":
            out += [dict(o, kind="top-" + o["kind"]) for o in _document_offers(row)]
    out.append({"kind": "back-to-heading", "row": "screen", "values": {},
                "back_to": "report-heading"})
    # Only the reading screens the person was shown: a row no text put in
    # waits on is never asked (encoding_waits is the rule decide checks by),
    # and a choice going back to it would go to a screen that never came up.
    # The plan as it stands is what is known here; a reading asked because
    # of a change chosen on this stop is not offered back.
    asked = {needed for *_, needed in encoding_waits(rows, {})}
    for row in rows:
        if row.get("kind") == "file-encoding" and row["id"] in asked:
            out.append({"kind": "back-to-reading", "row": "screen",
                        "values": {"path": _one_line(in_package(row.get("path")),
                                                     row["id"])},
                        "back_to": f"the screen on how {row.get('path')} reads"})
    texts = [r for r in rows if r.get("kind") == "license-text"]
    # The groups' screens come in the guide's order: a group with no full
    # text (rank 4 or 5) first.
    texts.sort(key=lambda r: 0 if (r.get("options") or [{}])[0].get("tier", 0) >= 4 else 1)
    for row in texts:
        group = _one_line(row.get("license_id"), row["id"])
        out.append({"kind": "back-to-group", "row": "screen",
                    "values": {"group": group},
                    "back_to": f"report-group --group {group}"})
    return out


OFFERS = {
    "report-heading": _heading_offers,
    "report-group-change": _group_offers,
    "report-plan-approve": _approve_offers,
}


def offers_for(run, key, selectors=None):
    """The plan's offers for screen ``key`` (``OFFERS``), each a dict with
    ``kind``, ``values``, ``row`` and ``choose`` or ``back_to``. Raises
    ValueError_ as ``values_for`` does."""
    reader = OFFERS.get(key)
    if reader is None:
        return None
    values_for(run, key, selectors)  # the same selectors, checked the same way
    return reader(run, dict(selectors or {}), key)


def _check(run, selectors, key):
    check_id = _one(selectors, "check", key)
    record = _staged_or_final(run, "verification-result.json")
    for check in record.get("checks") or []:
        if check.get("id") != check_id:
            continue
        if check.get("check_kind") != "manual":
            raise ValueError_(f"the check {check_id!r} is not one a person settles")
        if not check.get("rerun_from"):
            raise ValueError_(f"the check {check_id!r} names no stage to run "
                              f"again from (rerun_from)")
        return {"check": check_id, "stage": check["rerun_from"]}
    raise ValueError_(f"verification-result.json has no check {check_id!r}")


READERS = {
    "startup-resume": _startup_resume,
    "approver-confirm": _approver,
    "scope-item-propose": _scope_item,
    "scope-item-rewrite": _scope_item,
    "conclusion-cell": _cell,
    "conclusion-name-align": _name,
    "conclusion-name-outside": _name,
    "conclusion-name-another": _name,
    "conclusion-unit-holds": _unit_gap,
    "conclusion-unit-extras": _unit_gap,
    "conclusion-text-source": _text_source,
    "conclusion-settled-approve": _settled,
    "wording-file": _wording,
    "assessment-item-license-open": _assessment_item,
    "assessment-item-no-obligations": _assessment_item,
    "assessment-item-combination": _assessment_item,
    "assessment-item-usage-unknown": _assessment_item,
    "report-heading": _heading,
    "report-group": _group,
    "report-group-change": _group_change,
    "report-plan-approve": _approve,
    "verification-check": _check,
}


def values_for(run, key, selectors=None):
    """The values for screen ``key``'s placeholders, read from ``run``.
    ``selectors`` names the entry the screen is about (``SELECTORS``). Raises
    ValueError_ for a selector the record does not hold."""
    reader = READERS.get(key)
    if reader is None:
        return {}
    if run is None:
        raise ValueError_(f"the screen {key!r} reads its values from the run; "
                          f"give --run")
    selectors = dict(selectors or {})
    wanted = SELECTORS.get(key, ())
    extra = [name for name, value in selectors.items()
             if value and name not in wanted]
    if extra:
        raise ValueError_(f"the screen {key!r} takes no {', '.join(extra)}")
    values = reader(run, selectors, key)
    for name, value in values.items():
        if value is None or str(value).strip() == "" or "\n" in str(value):
            raise ValueError_(f"the record gives {{{name}}} no one-line value")
    return values


def selectors_on(key, shown):
    """The selectors a block on screen names, read off its values."""
    out = {}
    for name in SELECTORS.get(key, ()):
        value = shown.get(SELECTOR_ON_SCREEN[name])
        if value is None:
            continue
        if name == "paths":
            out[name] = (value.split(JOIN_FILES) if key == "conclusion-cell"
                         else [value])
        elif name == "stage":
            stem = Path(value).name
            out[name] = stem[:-len("-wording.yaml")] if stem.endswith(
                "-wording.yaml") else stem
        else:
            out[name] = value
    return out


def check_shown(run, key, shown):
    """What differs between the values a block on screen carries and the ones
    the run's record gives, as one sentence, or ``""`` when they agree."""
    if key not in READERS:
        return ""
    offers = shown.get("offers")
    shown = {k: v for k, v in shown.items() if k not in ("candidates", "offers")}
    try:
        selectors = selectors_on(key, shown)
        built = values_for(run, key, selectors)
        built_offers = offers_for(run, key, selectors)
    except ValueError_ as error:
        return f"the gate/{key} block names what the run's record does not hold: {error}"
    for name, value in built.items():
        if shown.get(name) != value:
            return (f"the gate/{key} block shows {{{name}}} as {shown.get(name)!r}, "
                    f"and the run's record gives {value!r}")
    if built_offers is not None:
        want = [(o["kind"], o["values"]) for o in built_offers]
        got = [(o["kind"], o["values"]) for o in offers or []]
        if want != got:
            return (f"the gate/{key} block's choices are not the ones the run's "
                    f"plan offers: it shows {len(got)}, the plan gives {len(want)}"
                    + ("" if len(got) != len(want) else
                       f"; the first that differs is "
                       f"{next(g for g, w in zip(got, want) if g != w)!r}"))
    return ""
