#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Canonical combiner for a stage's ``inputs_hash`` (the freshness key).

A stage's ``inputs_hash`` is computed from **only its inputs** -- the upstream
content hash(es) it consumes, the tool versions, and the configuration inputs
(scan options, build steps, distribution-scope, ...), each as a typed component.
Assembled inline for each stage, the key names, ordering, and delimiter would be
decided afresh every time and could not be reproduced. This tool is the one canonical
serialization every stage shares:

    inputs_hash = sha256( json.dumps({name: value},
                                     sort_keys=True,
                                     separators=(",", ":"),
                                     ensure_ascii=False) )

-- keys sorted, no whitespace, values kept verbatim (a content hash keeps its
``sha256:`` prefix). The result is ``sha256:<hex>``, the same form as hash.py so
it round-trips through the schemas' ``contentHash`` and feeds
``manifest.py freshness`` directly.

Each component is one of four **kinds**. The kind is recorded metadata, NOT
folded into the hash (name -> kind is 1:1, so it adds no discriminating power; recording it lets the record be recomputed and checked):

  --artifact NAME=PATH  NAME = sha256 of the file at PATH (a single file).
  --tree     NAME=PATH  NAME = order-independent tree hash of the dir at PATH.
  --tool     NAME=VALUE NAME = a tool version (VALUE verbatim); if VALUE is
                        ``@PATH`` the value is PATH's content hash (e.g. a
                        prompt template).
  --options  NAME=VALUE NAME = a canonicalized configuration input (VALUE
                        verbatim); if VALUE is ``@PATH`` the value is PATH's
                        content hash (scan options, the build block,
                        distribution-scope, the fetch instruction, ...).

**One component is never passed: ``skill``** (tool-version, every stage,
required). The combiner computes it itself from the installed plugin -- the
content hash of the stage's own skill directory and of the orchestrator's shared
scripts the stage reaches (``skill_files``) -- and refuses it on the command
line. It is there so that a fixed version of this tool, installed into a run
that stopped on the tool's own error, re-runs the stages whose code changed and
their downstream, and no other.

Every component goes through a typed flag, so the recorded ``inputs`` always
carries a kind.

**The per-stage component table below is the canon for the names.**
``STAGE_COMPONENTS`` fixes, for each stage, which component names it may fold,
each name's kind, and whether it is required. ``--stage`` is mandatory, and the
tool exits 2 on a name that is not in that stage's table, a kind that disagrees
with the table, or a missing required component -- so a stage cannot invent a
name, and the canon cannot drift from the value actually folded. Each stage's
"Freshness key" note carries the same rows.

This matters because names are folded into the hash. Renaming a component
silently changes ``inputs_hash``, so the same inputs read as stale and the stage
re-runs for nothing -- at a manual-approval gate that means asking a person to
approve again.

One vocabulary runs through the table. A prior stage's output uses the **bare
stage name** (``scope``, ``source``, ``scan``, ``trace``, ``dispatcher``,
``interpretation``, ``aggregation``, ``conclusion``, ``assessment``) -- not a
``-result`` suffix. Materials use the partition path (``materials/upstream``,
``materials/build-generated``) or the whole ``materials`` tree, and any other
directory of the run uses its own name (``report``, ``supplied``,
``instrumented-binaries``).
A tool version
uses the tool name (``scancode``, ``gcc``, ``esstra``, ``spdx-tools``,
``cyclonedx-python-lib``, ``container-image``). Reference data uses ``osloc`` /
``compatibility-matrix`` / ``spdx-license-list`` / ``license-db``. The org overlay uses
``local-policy`` / ``overlay``. A configuration input uses its own name
(``fetch-instruction``, ``verification-spec``, ``scan-options``, ``build-steps``,
``trace-switch``). A report the orchestrator computes uses the report's name
(``spdx-id-report``, ``self-describing-report/<unit>``).

CLI: ``combine_inputs_hash.py --stage STAGE [--artifact N=P ...] [--tree N=P ...]
        [--tool N=V ...] [--options N=V ...] [--plugin-root DIR]``
(``--plugin-root`` reads the stage's code from another plugin tree; for tests.)
Output: ``{"inputs_hash": "sha256:<hex>", "inputs": {name: {kind, value}}}`` on
stdout. Read ``.inputs_hash`` for the freshness comparison (manifest.py
freshness); keep the whole object in the stage's result-meta so the ledger
records the components. Exit: 0 ok; 2 usage / load / hash error /
a component that does not match the stage's table.

Importable: ``combine(components: dict) -> "sha256:<hex>"`` (folds {name: value},
used by the I5 recompute check), ``build(inputs: dict) -> {inputs_hash, inputs}``,
``STAGE_COMPONENTS`` (the table) and ``check_components(stage, inputs) -> [str]``
(the violations, empty when the components match the table),
``skill_files(stage)`` / ``skill_hash(stage)``
(what the ``skill`` component folds, and its value).
Standard library only (runs with the system python3 in the container).
"""
import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_entries_hex, hash_path, hash_file_hex, hash_tree_hex  # noqa: E402

KINDS = ("artifact", "tree", "tool-version", "options")

# The plugin this script belongs to: scripts/ -> the orchestrator skill ->
# skills/ -> the plugin root. The ``skill`` component is computed from these
# installed files, never passed in.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]

# The one component every stage folds and nobody passes: the content hash of the
# code that makes the stage's output. The combiner
# adds it itself, so a stage cannot leave it out -- left out, a fixed version of
# the tool would be installed and no stage would re-run.
SKILL_COMPONENT = "skill"

# The per-stage freshness-key components: stage -> {name: (kind, required)}.
# This table is the canon for the names; each stage's SKILL.md
# "Freshness key" note carries the same rows. A name ending in "/*" is a prefix pattern: it
# admits any component whose name starts with the part before the "*" (used for
# verification's per-shipping-unit self-describing-binary reports).
#
# "required" means the stage always folds it when the stage runs. Optional
# components are the ones a run may legitimately lack: the incorporation
# partition before trace has produced anything (scan's first pass), the org
# overlay in a run that has none, the compatibility matrix when no unit carries
# two or more licenses, and everything downstream of an off build trace.
STAGE_COMPONENTS = {
    "scope": {
        # The stage's own confirmed output: the configuration's identity.
        "scope": ("artifact", True),
    },
    "source": {
        "fetch-instruction": ("options", True),
        "verification-spec": ("options", True),
        # The fetch allow-list, folded only in a run that has one.
        "local-policy": ("options", False),
        # The incorporation re-run (stage 2') folds trace's output, so its key
        # differs from the first fetch's -- without it the re-run is skipped as
        # up-to-date and interpretation's precondition never clears.
        "trace": ("artifact", False),
    },
    "scan": {
        "materials/upstream": ("tree", True),
        # Absent on the first pass, before any captured file is incorporated.
        "materials/build-generated": ("tree", False),
        "scancode": ("tool-version", True),
        "license-db": ("tool-version", True),
        "scan-options": ("options", True),
    },
    "trace": {
        "materials/upstream": ("tree", True),
        "build-steps": ("options", True),
        # The on/off switch itself: with it out of the key, a run first built
        # with tracing off reads as up-to-date after the switch flips to on,
        # and the untraced result is reused.
        "trace-switch": ("options", True),
        "gcc": ("tool-version", True),
        "esstra": ("tool-version", True),
        "container-image": ("tool-version", True),
    },
    "dispatcher": {
        "materials/upstream": ("tree", True),
    },
    "interpretation": {
        "scan": ("artifact", True),
        # Absent in a run built with tracing off.
        "trace": ("artifact", False),
        "dispatcher": ("artifact", True),
        "scope": ("artifact", True),
    },
    "aggregation": {
        "interpretation": ("artifact", True),
        "dispatcher": ("artifact", True),
    },
    "conclusion": {
        "aggregation": ("artifact", True),
        "interpretation": ("artifact", True),
        # The scanner's source-or-not classification decides which file a
        # licence's text comes from, and so which files the gate asks about
        # and which it asks about after an answer (exit 7).
        "scan": ("artifact", True),
        # conclusion is the only stage that reads the SPDX registry directly
        # (check_spdx_ids.py, match_spdx_templates.py); verification goes
        # through spdx-id-report instead.
        "spdx-license-list": ("tool-version", True),
        "local-policy": ("options", False),
        "overlay": ("artifact", False),
    },
    "assessment": {
        "conclusion": ("artifact", True),
        "scope": ("artifact", True),
        # The File "NOTICE" condition is answered from the tree, so a tree
        # with a NOTICE added or removed has to make the stage again.
        "materials/upstream": ("tree", True),
        "osloc": ("tool-version", True),
        # Consulted only when a unit carries two or more licenses.
        "compatibility-matrix": ("tool-version", False),
        "local-policy": ("options", False),
    },
    "report": {
        "conclusion": ("artifact", True),
        "assessment": ("artifact", True),
        "source": ("artifact", True),
        # An attribution group pairs a licence with the authors who published
        # under it, and neither the per-file copyright findings nor the author
        # lines are in the conclusion.
        "interpretation": ("artifact", True),
        "scan": ("artifact", True),
        "materials/upstream": ("tree", True),
        "materials/build-generated": ("tree", False),
        # trace-result's preserved_binary; absent in a run built without tracing.
        "instrumented-binaries": ("tree", False),
        # The plan reads the heading (the OSS name and version) from the
        # declaration itself, so a changed name has to make the stage again.
        "scope": ("artifact", True),
        # The person's approval of the plan and their choices. A choice made
        # again has to build again; absent before the plan is first approved.
        "overrides/report": ("artifact", False),
        "spdx-tools": ("tool-version", True),
        "cyclonedx-python-lib": ("tool-version", True),
    },
    "verification": {
        "conclusion": ("artifact", True),
        "assessment": ("artifact", True),
        "report": ("tree", True),
        # The self-describing binaries, outside report/: stage 10 reads their
        # bytes (the builder-paths check) and grounds the embedded check on them,
        # so a replaced binary has to move the key. Absent when nothing was
        # embedded.
        "supplied": ("tree", False),
        "materials": ("tree", True),
        # Stage 9's record: the notices it left out and the notice each equals,
        # which the left-out check confirms. A report
        # rebuilt with the same deliverables but other judgments has to move
        # the key.
        "report-result": ("artifact", True),
        "spdx-id-report": ("artifact", True),
        # The stage 1 declaration against this run's build record. Required, and
        # produced by every run: a run with no installation record to compare
        # against reports the comparison as skipped rather than not producing one.
        "declared-vs-built-report": ("artifact", True),
        # One per embedded distribution unit; transform_verification consumes their
        # verdicts, so a swapped report has to move the key.
        "self-describing-report/*": ("artifact", False),
    },
}

# Every stage folds the code that makes its output. Added here rather
# than to each row above so that no stage can be written without it.
for _table in STAGE_COMPONENTS.values():
    _table[SKILL_COMPONENT] = ("tool-version", True)
del _table

STAGES = tuple(STAGE_COMPONENTS)

# A file name of a script, as an import would not show it: a string constant that
# is nothing but a path ending in .py (``"finalize.py"``, ``SCRIPTS / "x.py"``'s
# literal). A docstring that mentions a script in a sentence does not match.
_SCRIPT_LITERAL = re.compile(r"^[\w./-]*?([A-Za-z_]\w*)\.py$")
# A script named in a stage's Markdown (its SKILL.md and references/).
_SCRIPT_IN_PROSE = re.compile(r"\b([A-Za-z_]\w*)\.py\b")


def _is_maker_file(path):
    """A regular file that belongs to the code: no link, no bytecode cache."""
    return (path.is_file() and not path.is_symlink()
            and "__pycache__" not in path.parts and path.suffix != ".pyc")


def _names_a_python_file_uses(path):
    """Module names a script imports, and script names it calls by file name."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            m = _SCRIPT_LITERAL.match(node.value)
            if m:
                names.add(m.group(1))
    return names


def skill_files(stage, root=None):
    """The files whose content makes ``stage``'s output: ``{plugin-relative path: Path}``.

    Two parts. **The stage's own skill directory, whole** (``SKILL.md``,
    ``references/``, ``scripts/``). **And the orchestrator's shared scripts the
    stage reaches**: a script its Markdown names, a module one of the collected
    scripts imports, a script one of them calls by file name -- followed until
    nothing new is reached. A fix in a shared script therefore re-runs the stages
    that use it and no other.

    Not folded: this script (it computes the key and makes no output), the
    schemas, ``glossary.md`` and the orchestrator's ``references/``. A fix there
    does not, by itself, re-run a stage.
    """
    root = PLUGIN_ROOT if root is None else Path(root)
    skills = root / "skills"
    stage_dir = skills / f"utadoli-{stage}"
    shared = skills / "utadoli" / "scripts"
    if not stage_dir.is_dir():
        raise FileNotFoundError(f"no skill directory for stage {stage!r}: {stage_dir}")
    files = {}
    queue = []

    def take(path):
        rel = path.relative_to(root).as_posix()
        if rel not in files:
            files[rel] = path
            queue.append(path)

    for path in sorted(stage_dir.rglob("*")):
        if _is_maker_file(path):
            take(path)
    while queue:
        path = queue.pop()
        if path.suffix == ".py":
            names = _names_a_python_file_uses(path)
        elif path.suffix == ".md":
            names = set(_SCRIPT_IN_PROSE.findall(
                path.read_text(encoding="utf-8", errors="replace")))
        else:
            continue
        for name in sorted(names):
            candidate = shared / f"{name}.py"
            # This script computes the key and makes no output. Every stage's
            # SKILL.md names it, so folding it would re-run all eleven stages
            # whenever the key's rules were touched.
            if candidate.name == Path(__file__).name:
                continue
            if _is_maker_file(candidate):
                take(candidate)
    return files


def skill_hash(stage, root=None):
    """``sha256:<hex>`` over :func:`skill_files` -- the ``skill`` component's value.

    Folded by ``hash.hash_entries_hex`` (plugin-relative path : file hash), the
    same rule a directory tree and preflight.py's ``scripts_hash`` use, so the paths
    say which stage and which shared script each entry came from.
    """
    files = skill_files(stage, root)
    return "sha256:" + hash_entries_hex(
        (rel, hash_file_hex(path)) for rel, path in files.items())


def _table_entry(table, name):
    """Return the (kind, required) row for ``name``, honoring ``prefix/*`` rows."""
    if name in table:
        return table[name]
    for pattern, entry in table.items():
        if pattern.endswith("/*") and name.startswith(pattern[:-1]):
            return entry
    return None


def check_components(stage, inputs):
    """Return the list of violations of ``stage``'s component table (empty = ok).

    ``inputs`` is ``{name: {"kind": ..., "value": ...}}`` (or ``{name: kind}``).
    Three things are violations: a name the stage's table does not admit, a kind
    that disagrees with the table, and a required component that is absent.
    """
    table = STAGE_COMPONENTS.get(stage)
    if table is None:
        return [f"unknown stage {stage!r} (known: {', '.join(STAGES)})"]
    violations = []
    for name in sorted(inputs):
        comp = inputs[name]
        kind = comp["kind"] if isinstance(comp, dict) else comp
        entry = _table_entry(table, name)
        if entry is None:
            violations.append(
                f"component {name!r} is not in {stage}'s table "
                f"(it admits: {', '.join(sorted(table))})")
        elif kind != entry[0]:
            violations.append(
                f"component {name!r} is kind {kind!r}, the table says {entry[0]!r}")
    for name, (_, required) in sorted(table.items()):
        if not required:
            continue
        present = (any(n.startswith(name[:-1]) for n in inputs)
                   if name.endswith("/*") else name in inputs)
        if not present:
            violations.append(f"required component {name!r} is missing")
    return violations


def combine(components):
    """Return ``sha256:<hex>`` for the canonical serialization of components.

    ``components`` is a mapping of name -> string value (the ``value`` of each
    input part, kind dropped). Keys are sorted and the JSON is emitted with no
    whitespace, so the result depends only on the set of (name, value) pairs,
    never on insertion order. This is the fold the recorded ``inputs`` must
    reproduce (invariant I5).
    """
    if not isinstance(components, dict):
        raise TypeError("components must be a dict of {name: value}")
    for k, v in components.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise TypeError(f"component {k!r}: name and value must both be strings")
    blob = json.dumps(components, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def build(inputs):
    """Return ``{"inputs_hash": ..., "inputs": inputs}`` for a kind-tagged map.

    ``inputs`` is ``{name: {"kind": ..., "value": ...}}``; the hash folds only
    the values, so ``inputs_hash == combine({n: c["value"] for n, c ...})``.
    """
    values = {name: comp["value"] for name, comp in inputs.items()}
    return {"inputs_hash": combine(values), "inputs": inputs}


def _split_pair(s, flag):
    if "=" not in s:
        raise SystemExit(f"combine_inputs_hash: {flag} needs NAME=VALUE, got {s!r}")
    name, value = s.split("=", 1)
    if not name:
        raise SystemExit(f"combine_inputs_hash: empty component name in {s!r}")
    return name, value


def _hash_file(path):
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"combine_inputs_hash: --artifact expects a file: {path!r}")
    return "sha256:" + hash_file_hex(p)


def _hash_tree(path):
    p = Path(path)
    if not p.is_dir():
        raise SystemExit(f"combine_inputs_hash: --tree expects a directory: {path!r}")
    return "sha256:" + hash_tree_hex(p)


def _hashish(value):
    """A ``--tool`` / ``--options`` value: verbatim, or ``@PATH`` -> content hash."""
    if value.startswith("@"):
        return hash_path(value[1:])
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(prog="combine_inputs_hash.py")
    ap.add_argument("--stage", required=True, choices=STAGES,
                    help="the stage whose key this is; its component table is enforced")
    ap.add_argument("--artifact", action="append", default=[], metavar="NAME=PATH",
                    help="component NAME = sha256 of the file at PATH (repeatable)")
    ap.add_argument("--tree", action="append", default=[], metavar="NAME=PATH",
                    help="component NAME = tree hash of the directory at PATH (repeatable)")
    ap.add_argument("--tool", action="append", default=[], metavar="NAME=VALUE",
                    help="component NAME = tool version VALUE (@PATH = content hash; repeatable)")
    ap.add_argument("--options", action="append", default=[], metavar="NAME=VALUE",
                    help="component NAME = config input VALUE (@PATH = content hash; repeatable)")
    ap.add_argument("--plugin-root", default=None, metavar="DIR",
                    help="read the stage's code from this plugin tree instead of the "
                         "one this script belongs to (for tests)")
    args = ap.parse_args(argv)

    inputs = {}
    try:
        for s in args.artifact:
            name, path = _split_pair(s, "--artifact")
            inputs[name] = {"kind": "artifact", "value": _hash_file(path)}
        for s in args.tree:
            name, path = _split_pair(s, "--tree")
            inputs[name] = {"kind": "tree", "value": _hash_tree(path)}
        for s in args.tool:
            name, value = _split_pair(s, "--tool")
            inputs[name] = {"kind": "tool-version", "value": _hashish(value)}
        for s in args.options:
            name, value = _split_pair(s, "--options")
            inputs[name] = {"kind": "options", "value": _hashish(value)}
    except FileNotFoundError as e:
        print(f"combine_inputs_hash: {e}", file=sys.stderr)
        return 2

    if not inputs:
        print("combine_inputs_hash: no components given", file=sys.stderr)
        return 2

    if SKILL_COMPONENT in inputs:
        print(f"combine_inputs_hash: {args.stage}: {SKILL_COMPONENT!r} is computed "
              "from the installed plugin; do not pass it", file=sys.stderr)
        return 2
    try:
        inputs[SKILL_COMPONENT] = {"kind": "tool-version",
                                   "value": skill_hash(args.stage, args.plugin_root)}
    except (OSError, FileNotFoundError) as e:
        print(f"combine_inputs_hash: {e}", file=sys.stderr)
        return 2

    violations = check_components(args.stage, inputs)
    if violations:
        for v in violations:
            print(f"combine_inputs_hash: {args.stage}: {v}", file=sys.stderr)
        print("combine_inputs_hash: nothing folded (the components must match "
              "the stage's table in STAGE_COMPONENTS / the stage's "
              "\"Freshness key\" note)", file=sys.stderr)
        return 2

    print(json.dumps(build(inputs), sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
