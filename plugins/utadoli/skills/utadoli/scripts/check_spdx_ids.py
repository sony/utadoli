#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check SPDX expressions in stage outputs against the pinned id registry.

Every stage output that *produces or changes* SPDX expressions
(interpretation, aggregation, conclusion deterministic/final, assessment) is checked
right after the stage, at the same acceptance point as the schema validation
(validate.py). The same script also backs the verification stage's final sweep
and the material shown at the conclusion manual-approval gate. Scanner-side ids are NOT
judged here: ``LicenseRef-scancode-*`` has ScanCode's pinned DB as its source
of truth, so those are reported as a class, never as a failure.

Verdicts per expression (weakest wins: blocked > needs-review > satisfied):

- ``blocked``      -- unparsable syntax; unknown id; an exception id (or a
                      LicenseRef) in license position or vice versa; a reserved
                      marker (NONE/NOASSERTION) where the stage's three-state
                      cell design does not allow it (see EXPRESSION_FIELDS).
- ``needs-review`` -- parses and every id is resolvable, but a human should
                      look: deprecated id (e.g. ``GPL-2.0+``); non-canonical
                      spelling (case variants, lowercase operators -- the
                      canonical form is attached); ``+`` suffix, DocumentRef-,
                      AdditionRef- (valid SPDX grammar we never produce);
                      custom ``LicenseRef-`` outside the scancode namespace.
- ``satisfied``    -- canonical, fully resolvable against the pinned registry.

Parsing uses the ``license_expression`` library (the parser
shipped in the ScanCode venv), but the known-symbol sets come from the pinned
registry (``licenses.json`` + ``exceptions.json`` fetched by
fetch_spdx_license_ids.py), NOT from the library's bundled data -- the pin is
ours. LicenseRef tokens are collected from the first parse and re-parsed as
dynamic symbols; the WITH-position check stays strict throughout.

CLI: ``check_spdx_ids.py --license-ids DIR [TARGET...] [--run-dir DIR] [--out FILE]``
With no TARGET, every output of the run at ``--run-dir`` that carries SPDX
expressions is checked (``RUN_OUTPUTS``): the sweep at stage 9 report's end and
before stage 10 verification, where the caller has nothing to choose.
Target kinds are inferred from the file name (interpretation-result.json,
aggregation-result.json, conclusion-machine.json, conclusion-result.json,
assessment-result.json); the expression-field map below is 1:1 with
schemas/v1 and must be updated together with them.
Exit: 0 all satisfied; 1 needs-review present; 2 usage/environment error;
3 blocked present.

Needs the license_expression package -- run with the ScanCode venv python
(``/opt/scancode-venv/bin/python``) in the toolchain container.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # sibling scripts (run_paths)

from run_paths import final_relpath_in_run  # noqa: E402  (one spelling for a run-internal address)

try:
    from license_expression import ExpressionError, Licensing, LicenseSymbol
except ImportError:  # pragma: no cover - wrong interpreter
    print(
        "check_spdx_ids: license_expression not importable; run with the "
        "ScanCode venv python (/opt/scancode-venv/bin/python)",
        file=sys.stderr,
    )
    sys.exit(2)

# Expression fields per stage output, 1:1 with schemas/v1.
# Path syntax: dots descend into objects, [] iterates arrays; a trailing []
# means the field itself is an array of expression strings. null values and
# absent optional fields are skipped (markers/pending use null by design).
#
# "allow_bare" mirrors the three-state cell design (NONE / NOASSERTION /
# concrete id): the deterministic conclusion holds NOASSERTION as its explicit
# pending marker (humans resolve it away), the resolved conclusion and
# assessment may hold NONE as the deliberate "no license" value (and must not
# still hold NOASSERTION), and interpretation/aggregation express markers as
# null, never as these strings. A bare allowed marker is counted and skipped
# (it is not an expression); inside a larger expression both stay blocked.
EXPRESSION_FIELDS = {
    "interpretation-result.json": {
        "allow_bare": frozenset(),
        "fields": [
            "file_findings[].licenses[].expression",
            "declarations[].expression",
        ],
    },
    "aggregation-result.json": {
        "allow_bare": frozenset(),
        "fields": [
            "units[].license_set[]",
            "package.license_set[]",
            "clues[].expression",
            "declared_vs_detected[].expression",
            "declared_vs_detected[].declared_covering[]",
            "untraced_upper_bound[].upper_bound.license_set[]",
            "adapter_gaps[].expression",
        ],
    },
    "conclusion-machine.json": {
        "allow_bare": frozenset({"NOASSERTION"}),
        "fields": [
            "files[].concluded",
            "files[].evidence[].expression",
            "units[].concluded",
            "units[].evidence[].expression",
            "units[].or_expression",
            "package.concluded",
            "package.evidence[].expression",
            "package.candidates[].value",
            "package.candidates[].ref.expression",
            "package.proposal.value",
            "resolution_view[].concluded",
        ],
    },
    "conclusion-result.json": {
        "allow_bare": frozenset({"NONE"}),
        # A cell stage 7's gate did not ask about keeps the script's value,
        # NOASSERTION where it had none; only there is the marker
        # allowed in the final.
        "allow_bare_outside_gate": frozenset({"NOASSERTION"}),
        "fields": [
            "files[].concluded",
            "files[].evidence[].expression",
            "units[].concluded",
            "units[].evidence[].expression",
            "package.concluded",
            "package.evidence[].expression",
            "resolution_view[].concluded",
        ],
    },
    "assessment-result.json": {
        "allow_bare": frozenset({"NONE"}),
        "fields": [
            "units[].concluded",
            "units[].licenses[]",
            "units[].obligations_resolved[].license",
            "units[].actions[].from_licenses[]",
        ],
    },
}

IDSTRING_RE = re.compile(r"^[A-Za-z0-9.-]+$")
RESERVED_MARKERS = {"NONE", "NOASSERTION"}


# Where a finalized run keeps those outputs: the targets of a call that names none.
RUN_OUTPUTS = (
    "stages/interpretation-result.json",
    "stages/aggregation-result.json",
    "stages/conclusion-machine.json",
    "conclusion-result.json",
    "assessment-result.json",
)


def load_registry(dir_path):
    d = Path(dir_path)
    lic = json.loads((d / "licenses.json").read_text(encoding="utf-8"))
    exc = json.loads((d / "exceptions.json").read_text(encoding="utf-8"))
    licenses = {
        e["licenseId"]: bool(e.get("isDeprecatedLicenseId"))
        for e in lic["licenses"]
    }
    exceptions = {
        e["licenseExceptionId"]: bool(e.get("isDeprecatedLicenseId"))
        for e in exc["exceptions"]
    }
    meta_path = d / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    return licenses, exceptions, meta


def extract(obj, path):
    """Yield (json_pointer_like, value) for a path like 'a[].b.c[]'."""
    steps = path.split(".")

    def rec(o, i, ptr):
        if i == len(steps):
            yield ptr, o
            return
        step = steps[i]
        many = step.endswith("[]")
        key = step[:-2] if many else step
        if not isinstance(o, dict) or key not in o:
            return
        v = o[key]
        if many:
            if not isinstance(v, list):
                return
            for n, item in enumerate(v):
                yield from rec(item, i + 1, f"{ptr}{key}[{n}].")
        else:
            yield from rec(v, i + 1, f"{ptr}{key}.")

    for ptr, v in rec(obj, 0, ""):
        yield ptr.rstrip("."), v


class Checker:
    def __init__(self, licenses, exceptions):
        self.licenses = licenses      # id -> deprecated?
        self.exceptions = exceptions  # id -> deprecated?
        symbols = [LicenseSymbol(i) for i in licenses]
        symbols += [LicenseSymbol(i, is_exception=True) for i in exceptions]
        self.licensing = Licensing(symbols)
        self._cache = {}

    def classify(self, token):
        if token in self.licenses:
            return "deprecated-license" if self.licenses[token] else "spdx-license"
        if token in self.exceptions:
            return "deprecated-exception" if self.exceptions[token] else "spdx-exception"
        if token in RESERVED_MARKERS:
            return "reserved-marker"
        if token.startswith("DocumentRef-"):
            return "documentref"
        if token.startswith("AdditionRef-"):
            return "additionref"
        if token.startswith("LicenseRef-") and IDSTRING_RE.match(token[len("LicenseRef-"):]):
            if token.startswith("LicenseRef-scancode-"):
                return "licenseref-scancode"
            return "licenseref-custom"
        # Case-variant of the LicenseRef- prefix itself (id matching is
        # case-insensitive per spec, but the canonical prefix is exact).
        if token.lower().startswith("licenseref-"):
            return "licenseref-noncanonical"
        if token.endswith("+") and token[:-1] in self.licenses:
            return "plus-suffix"
        # Case-variant of a registry id: the spec requires readers to match
        # case-insensitively; the canonical spelling is the list's.
        low = token.lower()
        for known in self.licenses:
            if known.lower() == low:
                return "case-variant-license"
        for known in self.exceptions:
            if known.lower() == low:
                return "case-variant-exception"
        return "unknown"

    def check(self, expression):
        if expression in self._cache:
            return self._cache[expression]
        result = self._check(expression)
        self._cache[expression] = result
        return result

    def _check(self, expression):
        reasons = []
        ids = []

        def verdict_from(reasons):
            if any(r["severity"] == "blocked" for r in reasons):
                return "blocked"
            if reasons:
                return "needs-review"
            return "satisfied"

        # Pass 1 with the registry symbols only; collect LicenseRef tokens the
        # registry cannot know and re-parse with them as dynamic symbols.
        licensing = self.licensing
        for _attempt in (1, 2):
            try:
                parsed = licensing.parse(expression, validate=True, strict=True)
                break
            except ExpressionError as e:
                msg = str(e)
                m = re.search(r"Unknown license key\(s\): (.+)", msg)
                if m and _attempt == 1:
                    tokens = [t.strip() for t in m.group(1).split(",")]
                    classes = {t: self.classify(t) for t in tokens}
                    refs = [t for t, c in classes.items()
                            if c in ("licenseref-scancode", "licenseref-custom")]
                    hard = {t: c for t, c in classes.items()
                            if c not in ("licenseref-scancode", "licenseref-custom")}
                    if hard:
                        for t, c in hard.items():
                            sev = "needs-review" if c in (
                                "plus-suffix", "documentref", "additionref",
                                "case-variant-license", "case-variant-exception",
                                "licenseref-noncanonical",
                            ) else "blocked"
                            reasons.append({
                                "code": "unknown-id" if c == "unknown" else c,
                                "severity": sev, "token": t,
                            })
                            ids.append({"id": t, "class": c})
                        return {
                            "verdict": verdict_from(reasons),
                            "reasons": reasons, "ids": ids, "normalized": None,
                        }
                    extra = [LicenseSymbol(t) for t in refs]
                    licensing = Licensing(
                        [LicenseSymbol(i) for i in self.licenses]
                        + [LicenseSymbol(i, is_exception=True) for i in self.exceptions]
                        + extra
                    )
                    continue
                # Syntax error, or an id in the wrong WITH position.
                code = "exception-position" if "WITH" in msg or "exception" in msg.lower() else "syntax"
                reasons.append({"code": code, "severity": "blocked", "detail": msg[:200]})
                return {"verdict": "blocked", "reasons": reasons, "ids": ids,
                        "normalized": None}
        else:  # pragma: no cover - loop always breaks or returns
            raise AssertionError

        normalized = str(parsed)
        for sym in parsed.symbols:
            # LicenseWithExceptionSymbol pairs surface their parts.
            for token in (getattr(sym, "license_symbol", None),
                          getattr(sym, "exception_symbol", None)) \
                    if hasattr(sym, "license_symbol") else (sym,):
                if token is None:
                    continue
                tid = token.key
                cls = self.classify(tid)
                ids.append({"id": tid, "class": cls})
                if cls in ("deprecated-license", "deprecated-exception"):
                    reasons.append({"code": cls, "severity": "needs-review", "token": tid})
                elif cls in ("plus-suffix", "documentref", "additionref"):
                    reasons.append({"code": cls, "severity": "needs-review", "token": tid})
                elif cls == "licenseref-custom":
                    reasons.append({"code": "licenseref-custom",
                                    "severity": "needs-review", "token": tid})
                elif cls == "reserved-marker":
                    reasons.append({"code": "reserved-marker",
                                    "severity": "blocked", "token": tid})
                elif cls == "unknown":
                    reasons.append({"code": "unknown-id",
                                    "severity": "blocked", "token": tid})
        if normalized != expression:
            reasons.append({
                "code": "non-canonical-form", "severity": "needs-review",
                "canonical": normalized,
            })
        return {"verdict": verdict_from(reasons), "reasons": reasons,
                "ids": ids, "normalized": normalized}


def check_target(path, checker, run_dir=None):
    name = Path(path).name
    spec = EXPRESSION_FIELDS.get(name)
    if spec is None:
        raise ValueError(f"no expression-field map for file name: {name}")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    expressions = []
    totals = {"satisfied": 0, "needs-review": 0, "blocked": 0,
              "skipped_null": 0, "skipped_marker": 0}
    outside = set()
    if spec.get("allow_bare_outside_gate"):
        outside = {f"files[{n}].concluded"
                   for n, cell in enumerate(data.get("files") or [])
                   if isinstance(cell, dict) and cell.get("gate_scope") == "outside"}
        if (data.get("package") or {}).get("gate_scope") == "outside":
            outside.add("package.concluded")
    for field in spec["fields"]:
        for ptr, value in extract(data, field):
            if value is None:
                totals["skipped_null"] += 1
                continue
            if value in spec["allow_bare"] or (
                    ptr in outside and value in spec["allow_bare_outside_gate"]):
                totals["skipped_marker"] += 1
                continue
            if not isinstance(value, str):
                raise ValueError(f"{name}:{ptr}: expected string, got {type(value).__name__}")
            r = checker.check(value)
            totals[r["verdict"]] += 1
            entry = {"path": ptr, "expression": value, "verdict": r["verdict"]}
            if r["reasons"]:
                entry["reasons"] = r["reasons"]
            if r["verdict"] != "satisfied":
                entry["ids"] = r["ids"]
            expressions.append(entry)
    # The address a later reader opens. Without --run-dir, or for a
    # target outside the run, the spelling stays as given: this script also runs
    # over staged output at a stage's acceptance step, where the report is read
    # once and discarded rather than kept in the run.
    spelled = (run_dir and final_relpath_in_run(path, run_dir)) or str(path)
    return {"file": spelled, "kind": name, "totals": totals,
            "expressions": expressions}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check_spdx_ids.py")
    ap.add_argument("--license-ids", required=True,
                    help="directory with pinned licenses.json/exceptions.json/meta.json")
    ap.add_argument("targets", nargs="*",
                    help="stage outputs to check; with none, every output of the "
                         "run at --run-dir that carries SPDX expressions")
    ap.add_argument("--run-dir",
                    help="run directory: names the targets relative to it, by their "
                         "post-finalize names. Pass it whenever the report "
                         "is kept in the run (checks/spdx-id-report.json)")
    ap.add_argument("--out", help="write the JSON report here (default: stdout)")
    args = ap.parse_args(argv)
    if not args.targets:
        if not args.run_dir:
            ap.error("name the stage outputs to check, or pass --run-dir to check "
                     "every output of that run that carries SPDX expressions")
        args.targets = [str(Path(args.run_dir) / rel) for rel in RUN_OUTPUTS]

    try:
        licenses, exceptions, meta = load_registry(args.license_ids)
    except Exception as e:  # noqa: BLE001
        print(f"check_spdx_ids: cannot load registry: {e}", file=sys.stderr)
        return 2
    checker = Checker(licenses, exceptions)

    targets = []
    try:
        for t in args.targets:
            targets.append(check_target(t, checker, args.run_dir))
    except Exception as e:  # noqa: BLE001
        print(f"check_spdx_ids: {e}", file=sys.stderr)
        return 2

    grand = {"satisfied": 0, "needs-review": 0, "blocked": 0,
             "skipped_null": 0, "skipped_marker": 0}
    for t in targets:
        for k in grand:
            grand[k] += t["totals"][k]
    overall = ("blocked" if grand["blocked"] else
               "needs-review" if grand["needs-review"] else "satisfied")
    report = {
        "license_ids": meta or {"dir": args.license_ids},
        "targets": targets,
        "overall": {"verdict": overall, "totals": grand},
    }
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)

    print(f"check_spdx_ids: {overall} "
          f"(satisfied {grand['satisfied']}, needs-review {grand['needs-review']}, "
          f"blocked {grand['blocked']}, null skipped {grand['skipped_null']}, "
          f"markers skipped {grand['skipped_marker']})",
          file=sys.stderr)
    return {"satisfied": 0, "needs-review": 1, "blocked": 3}[overall]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
