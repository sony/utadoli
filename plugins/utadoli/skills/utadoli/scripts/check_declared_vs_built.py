#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check the scope declaration against what the build actually produced.

Stage 1 scope has no deterministic transform of its own: the LLM proposes the scope
decisions and a person confirms them at the gate. The stage's own canon states the
gap this script closes -- a wrong value "produces a clean-looking run with the
wrong obligation set, and no later stage can catch it".

**What can be compared, and what cannot.** Four of the six `usage` values state
facts about *what you provide*, not about this run: whether copies are distributed, what it is
combined with, whether the function is offered over a network, whether it is provided
built into a User Product as GPLv3 section 6 defines it (broadly, a product
for consumers or for the home). No file in the
run holds them, so they are reported as
unchecked rather than passed in silence -- checking two of six and presenting
it as "checked" would make the declaration look lighter than it is. What the run
does hold is the build: which files were installed, in what form, and whether the
recipe patches the sources.

**`usage.coupling` is not verifiable either, and for the same reason.** Which form
the provided software links against is a fact about that software; a run that builds both a shared
and a static library (zlib does) proves nothing about it. What is comparable is
whether the declared coupling and the *provided* units sit together at all.

Five comparisons (weakest wins: blocked > needs-review > satisfied):

- ``undeclared-installation``   blocked. The build installed a file that no
  declaration accounts for -- not provided, not decided against providing, not
  excluded. Something is produced that nobody decided about. A symlink is
  accounted for when the file it points at is: it is another name for a file
  somebody did decide about, and holds nothing of its own.
- ``declared-not-installed``    blocked. The declaration names a file the build
  never installed, so the declaration does not describe this build.
- ``patch-step-with-unmodified`` blocked. The recipe applies a patch while
  ``usage.modified`` says the sources are untouched. A patch is the de facto
  signal of modification; both cannot hold at once.
- ``coupling-vs-shipped-form``  needs-review. The declared coupling and the form of
  the distribution units do not sit together (dynamic-link with no shared library among
  them, and so on). Legitimate cases exist, so this is carried to the next
  manual-approval gate instead of stopping the run.
- ``untraced-shipped-unit``     needs-review. A distribution unit the build could not be
  traced through.

A finding carries an exception id spelled the way `references/gates.md` requires,
``<stage>:<location>:<kind>``, so the gate carries it and a disposition re-applies
across re-runs. The stage part is ``scope``: every finding is about the
declaration, whichever file it was compared against.

**Nothing here is skipped in silence.** A run built with tracing off, or one with
no build at all, has no installation record to compare against; those comparisons
report ``skipped`` with the reason, and the report says so.

CLI: ``check_declared_vs_built.py --run-dir DIR [--out FILE]``
Exit: 0 nothing found; 1 needs-review present; 2 usage/environment error;
3 blocked present.

Needs PyYAML to read the declaration; stdlib otherwise. Read-only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scope_usage  # noqa: E402
import exception_id  # noqa: E402  (the one place an exception id is spelled)

# Recipe steps that apply a patch. `git am` and `quilt push` are included because
# both land the same way -- edited sources -- and what counts is the result, not
# the tool. Matched on a word boundary so `patchelf` is not a patch.
PATCH_STEP = re.compile(
    r"(?:^|[;&|]\s*)(?:patch\b|git\s+apply\b|git\s+am\b|quilt\s+push\b|"
    r"applypatch\b)")

# Which provided forms are consistent with each declared coupling. A coupling is
# reported only when the provided units contain none of its forms -- what is
# provided may be several units in several forms, so the rule is "at least one fits".
COUPLING_FORMS = {
    "dynamic-link": {"shared-library"},
    "static-link": {"static-library", "executable"},
    "source-integration": set(),   # judged on distribution-form instead
    "process-call": {"executable", "shared-library"},
    "mere-aggregation": set(),     # any form may be merely provided alongside
}

# Which declared item each comparison looked at, or None when it looked at the
# declaration's file list rather than at one of the six `usage` values. **This
# belongs here rather than in whatever reads the report**: the side
# that builds a comparison is the side that knows what it compared, and a copy
# of this mapping in a renderer would be a second place to keep current when a
# comparison is added.
COMPARES = {
    "undeclared-installation": None,
    "declared-not-installed": None,
    "patch-step-with-unmodified": "modified",
    "coupling-vs-shipped-form": "coupling",
    "untraced-shipped-unit": "coupling",
}

# The values the run cannot see, with the reason the report carries verbatim.
NOT_CHECKABLE = {
    "distribution": "whether you distribute copies is a fact about how you provide it, "
                    "which no file in this run records",
    "partner": "what the component is combined with is a fact about what you provide, "
               "which no file in this run records",
    "network-service": "whether the function is offered over a network is a fact "
                       "about how what you provide is operated",
    "user-product": "whether it is provided built into a User Product (as GPLv3 section 6 "
                    "defines it: broadly, a product for consumers or for the "
                    "home) is a fact about what you provide",
    "coupling": "which form what you provide links against is your fact; this "
                "run may build several forms and provides what the declaration says",
}


def content_hash(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def pattern_matches(path, pattern):
    """`**` spans path segments, `*` stays inside one -- the excludes vocabulary."""
    regex = re.escape(pattern).replace(r"\*\*", "\x00").replace(r"\*", "[^/]*")
    return re.fullmatch(regex.replace("\x00", ".*"), path) is not None


def declared_paths(scope):
    """Every path the declaration accounts for, with where it was accounted for."""
    accounted = {}
    for unit in scope.get("distribution-units") or []:
        for path in unit.get("files") or []:
            accounted[path] = ("distribution-units", unit.get("name"))
    for unit in scope.get("non-distribution-units") or []:
        for path in unit.get("files") or []:
            accounted[path] = ("non-distribution-units", unit.get("name"))
    return accounted


def installed_paths(trace_diff):
    """Every path the build installed, with the installation entry it came from."""
    installed = {}
    for entry in trace_diff.get("installations") or []:
        for path in entry.get("installed_files") or []:
            installed[path] = entry.get("name")
    return installed


def installed_links(trace_diff):
    """{symlink the build installed: the installed file it points at}."""
    return {link["path"]: link["target"]
            for entry in trace_diff.get("installations") or []
            for link in entry.get("links") or []}


def finding(kind, location, detail, verdict):
    return {"id": exception_id.scope(location, kind), "kind": kind, "location": location,
            "detail": detail, "verdict": verdict}


def compare_installations(scope, trace_diff):
    """The two directions between the declaration and the installation record."""
    accounted = declared_paths(scope)
    installed = installed_paths(trace_diff)
    excludes = [e.get("pattern") for e in (scope.get("excludes") or [])
                if e.get("pattern")]
    links = installed_links(trace_diff)
    found = []

    def decided(path):
        """Somebody decided about this file, or about the one it is a link to."""
        names = []
        while path is not None and path not in names:
            names.append(path)
            path = links.get(path)
        return any(name in accounted or any(pattern_matches(name, pattern)
                                            for pattern in excludes)
                   for name in names)

    for path, entry in sorted(installed.items()):
        if decided(path):
            continue
        found.append(finding(
            "undeclared-installation", f"installations[{entry}][{path}]",
            f"the build installed {path} (installation entry {entry}), and no "
            f"declaration accounts for it: it is not among the units you provide, not "
            f"among the units decided against providing, and not excluded",
            "blocked"))

    for path, (field, name) in sorted(accounted.items()):
        if path in installed:
            continue
        found.append(finding(
            "declared-not-installed", f"{field}[{name}].files[{path}]",
            f"the declaration lists {path} under {field} ({name}), and the build "
            f"installed no such file",
            "blocked"))
    return found, len(installed) + len(accounted)


def compare_patch_step(scope):
    """A recipe that patches while the declaration says the sources are untouched."""
    usage = scope.get("usage") or {}
    if scope_usage.value_of(usage, "modified") is not False:
        return [], 0
    steps = (scope.get("build") or {}).get("steps") or []
    found = []
    for index, step in enumerate(steps):
        if not isinstance(step, str) or not PATCH_STEP.search(step):
            continue
        found.append(finding(
            "patch-step-with-unmodified", f"build.steps[{index}]",
            f"the recipe applies a patch ({step.strip()}) while usage.modified is "
            f"false; a patch is the de facto signal that the sources were changed, "
            f"so the two cannot both hold",
            "blocked"))
    return found, len(steps)


def compare_coupling(scope):
    """Whether the declared coupling and the distribution units sit together at all."""
    coupling = scope_usage.value_of(scope.get("usage"), "coupling")
    units = scope.get("distribution-units") or []
    if not coupling or coupling.startswith("unknown-") or not units:
        return [], 0
    expected = COUPLING_FORMS.get(coupling)
    if expected is None or not expected:
        return [], len(units)
    forms = {unit.get("type") for unit in units}
    if forms & expected:
        return [], len(units)
    shipped = ", ".join(sorted(f"{unit.get('name')} ({unit.get('type')})"
                               for unit in units))
    return [finding(
        "coupling-vs-shipped-form", "usage.coupling",
        f"the declared coupling is {coupling}, and none of the units you provide is "
        f"in a form that goes with it (provided: {shipped}); expected at least one "
        f"of {', '.join(sorted(expected))}",
        "needs-review")], len(units)


def compare_traced(scope, trace_result):
    """Distribution units the build could not be traced through."""
    if not trace_result:
        return [], 0
    shipped_files = set()
    for unit in scope.get("distribution-units") or []:
        shipped_files.update(unit.get("files") or [])
    shipped_bases = {Path(p).name for p in shipped_files}
    found = []
    checked = 0
    for binary in trace_result.get("binaries") or []:
        base = Path(binary.get("path", "")).name
        if base not in shipped_bases:
            continue
        checked += 1
        if binary.get("traced"):
            continue
        found.append(finding(
            "untraced-shipped-unit", f"binaries[{binary.get('path')}]",
            f"the provided binary {binary.get('path')} could not be traced through "
            f"the build, so which sources went into it is not recorded",
            "needs-review"))
    return found, checked


def load_yaml(path):
    try:
        import yaml  # type: ignore
    except ImportError:
        print("error: PyYAML is needed to read the declaration; run this with the "
              "python that has it ($PLUGIN/containers/run.sh --venv helper)", file=sys.stderr)
        raise SystemExit(2)
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", required=True, help="run directory")
    ap.add_argument("--out", help="write the JSON report here (default: none)")
    args = ap.parse_args(argv)

    run = Path(args.run_dir)
    scope_path = run / "distribution-scope.yaml"
    diff_path = run / "stages" / "trace-diff.json"
    trace_path = run / "stages" / "trace-result.json"
    if not scope_path.exists():
        print(f"error: no declaration at {scope_path}", file=sys.stderr)
        return 2

    scope = load_yaml(scope_path)
    try:
        scope_usage.values(scope.get("usage"))
    except scope_usage.UsageError as error:
        print(f"error: {scope_path}: {error}", file=sys.stderr)
        return 2
    sources = [{"path": str(scope_path.relative_to(run)),
                "content_hash": content_hash(scope_path)}]

    trace_diff = trace_result = None
    for path, holder in ((diff_path, "diff"), (trace_path, "result")):
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            sources.append({"path": str(path.relative_to(run)),
                            "content_hash": content_hash(path)})
            if holder == "diff":
                trace_diff = data
            else:
                trace_result = data

    comparisons = []
    findings = []

    if trace_diff is None:
        for kind in ("undeclared-installation", "declared-not-installed"):
            comparisons.append({"kind": kind, "item": COMPARES[kind],
                                "verdict": "skipped",
                                "why": "no installation record in this run "
                                       "(stages/trace-diff.json is absent)"})
    else:
        found, checked = compare_installations(scope, trace_diff)
        findings += found
        for kind in ("undeclared-installation", "declared-not-installed"):
            here = [f for f in found if f["kind"] == kind]
            comparisons.append({"kind": kind, "item": COMPARES[kind],
                                "checked": checked,
                                "verdict": "blocked" if here else "satisfied",
                                "findings": [f["id"] for f in here]})

    for kind, (found, checked) in (
            ("patch-step-with-unmodified", compare_patch_step(scope)),
            ("coupling-vs-shipped-form", compare_coupling(scope)),
            ("untraced-shipped-unit", compare_traced(scope, trace_result))):
        findings += found
        verdict = found[0]["verdict"] if found else "satisfied"
        comparisons.append({"kind": kind, "item": COMPARES[kind],
                            "checked": checked, "verdict": verdict,
                            "findings": [f["id"] for f in found]})

    usage = scope.get("usage") or {}
    not_checkable = [{"value": f"usage.{name}",
                      "declared": ("(not declared)" if name not in usage
                                   else scope_usage.value_of(usage, name)),
                      "why": why}
                     for name, why in NOT_CHECKABLE.items()]

    totals = {"satisfied": 0, "needs-review": 0, "blocked": 0, "skipped": 0}
    for comparison in comparisons:
        totals[comparison["verdict"]] += 1
    overall = ("blocked" if totals["blocked"] else
               "needs-review" if totals["needs-review"] else "satisfied")

    report = {"schema_version": "1", "sources": sources,
              "comparisons": comparisons, "findings": findings,
              "not_checkable": not_checkable,
              "overall": {"verdict": overall, "totals": totals}}

    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text, end="")

    for f in findings:
        print(f"- [{f['verdict']}] {f['id']}\n    {f['detail']}", file=sys.stderr)
    print(f"{overall}: {totals['satisfied']} satisfied, "
          f"{totals['needs-review']} needs-review, {totals['blocked']} blocked, "
          f"{totals['skipped']} skipped; {len(not_checkable)} values this run "
          f"cannot check", file=sys.stderr)

    return 3 if totals["blocked"] else 1 if totals["needs-review"] else 0


if __name__ == "__main__":
    sys.exit(main())
