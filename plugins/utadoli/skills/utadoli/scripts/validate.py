#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Validate a JSON instance against a ``schemas/v1`` contract (Draft 2020-12).

Stage subagents return a result-meta and write stage outputs; the orchestrator
validates them at the boundary before trusting them. This
tool is that boundary check. ``$ref`` is resolved against the local
``schemas/v1`` directory, so cross-file references (e.g. ``common-defs.json``)
resolve.

**A validation inside a run leaves a record, and finalize refuses without
it**. ``--run <run-dir>`` appends one line per validation to
``<run>/.staging/.schema-validations.jsonl``; ``finalize.py`` looks there before
it moves anything, and fails closed when an artifact that has a schema has no
passing line. That is what makes the check unskippable: skipping it costs the
stage. The record is written by **this** tool, not by
the model, and it is keyed by the artifact's content hash, so a line about some
other file does not stand in for the missing one.

CLI: ``validate.py --schema <name> [--run <run-dir>] <instance>``
     ``<name>`` is the schema file basename without ``.json``
     (e.g. ``verification-result``). The instance may be JSON or YAML: a
     ``.yaml``/``.yml`` path is read with ``yaml.safe_load`` (for
     ``distribution-scope.yaml``), anything else with ``json.loads``. Schemas
     are always JSON. ``--schema-dir`` overrides the location (defaults to the
     plugin's ``schemas/v1``; also honors ``$OSSLC_SCHEMA_DIR``).
     ``--run`` records the outcome as above; without it nothing is recorded,
     which keeps one-off validation outside a run working as it always did.
Exit: 0 valid; 1 invalid (errors on stdout); 2 usage / load / missing dependency.

Requires ``jsonschema`` + ``referencing`` (and ``PyYAML`` for YAML instances) --
the orchestrator's helper venv (in the container: ``/opt/helper-venv/bin/python``).
**Importing this module needs none of them**: the table below, the record reader
and the record writer are standard library only, so ``finalize.py`` (which is
standard-library-only by contract) can read a record without being able to
produce one.

Importable: ``schema_for_final_path(rel) -> name | None``,
``passing_record(run, content_hash, schema) -> dict | None``,
``append_record(run, entry)``, ``records_path(run)``.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_path  # noqa: E402


# --- Which run artifacts have a schema ---------------------------------------
#
# Keyed by the artifact's **final** path inside the run, never by its file name
# alone: a name would match whatever happens to be called ``scan-result.json``
# wherever it sits, and the point of the table is to say what a given location
# is contracted to hold. ``finalize.py`` reads it to decide which staged files it
# must see a passing validation for before it moves any of them.
#
# A path that is absent has no contract in this repository, and that is a
# decision rather than an oversight in three places: ``report/`` deliverables are
# Markdown, plain text, and SPDX/CycloneDX documents governed by their own
# external specifications; ``checks/`` and ``overrides/`` are orchestrator output,
# whose shape is fixed by the one tool that writes each of them; ``materials/``
# and ``instrumented-binaries/`` are copied bytes.
SCHEMA_BY_FINAL_PATH = {
    "distribution-scope.yaml": "distribution-scope",
    "stages/source-result.json": "source-result",
    "stages/source-fetch.json": "source-fetch",
    "stages/scan-result.json": "scan-result",
    "stages/trace-result.json": "trace-result",
    "stages/trace-records.json": "trace-records",
    "stages/trace-diff.json": "trace-diff",
    "stages/dispatcher-result.json": "dispatcher-result",
    "stages/interpretation-result.json": "interpretation-result",
    "stages/aggregation-result.json": "aggregation-result",
    "stages/conclusion-machine.json": "conclusion-machine",
    "stages/report-plan.json": "report-plan",
    "conclusion-result.json": "conclusion-result",
    "assessment-result.json": "assessment-result",
    "report-result.json": "report-result",
    "verification-result.json": "verification-result",
    "verdict-record.json": "verdict-record",
    "attestation-record.json": "attestation-record",
}

# The one artifact whose path carries a value in it: captured build files are
# keyed by the content hash of the file they describe, so the location cannot be
# spelled out in the table above.
_CAPTURED_METADATA = re.compile(r"^captured/[^/]+/metadata\.json$")

# Where a run's validation records live. Under ``.staging/`` because that is the
# run's own place for what has not been finalized yet, and these records are
# exactly that: statements about staged files, spent once the stage is finalized.
# Keeping them inside the run (rather than beside it under
# ``<run>/.side/stage-meta/``, where the orchestrator's other working
# files sit) is what lets ``finalize.py`` find them from the run directory it
# already has, with no walk up to the workspace and no second failure mode when a
# run does not sit under one.
RECORDS_RELPATH = ".staging/.schema-validations.jsonl"


# --- Where a contracted record belongs ----------------------------------------
#
# Each file name in the table above appears once, so the same table also says
# where a record of that name belongs. A human-confirmed conclusion staged
# under ``.staging/stages/`` lands at ``stages/conclusion-result.json``, a
# location the table above has no contract for, so no validation is asked for
# and the ``stages/`` prefix gives it an index role. Nothing objects until stage
# 8's ``based_on`` is checked (invariant I3), hours of the person's answers
# later. A record carrying a contracted name
# anywhere but its own place is therefore refused at the doors a file enters the
# run's record through -- finalize's first pass and the index role
# (``manifest.role_for_path``) -- and at the ledger's (``produced``), before
# anything moves. ``.history/`` keeps superseded versions under a ``seq<N>-``
# prefix, so its names never collide with these.
_PLACE_BY_NAME = {Path(p).name: p for p in SCHEMA_BY_FINAL_PATH}
if len(_PLACE_BY_NAME) != len(SCHEMA_BY_FINAL_PATH):  # pragma: no cover - a table edit
    raise RuntimeError("SCHEMA_BY_FINAL_PATH names one file name at two places")


def misplaced_record(rel):
    """The place a record belongs when ``rel`` carries its name elsewhere; else None.

    ``rel`` is a final, run-relative path. None means either that the name is
    not one of the contracted records or that ``rel`` is its place.
    """
    rel = Path(str(rel)).as_posix()
    want = _PLACE_BY_NAME.get(Path(rel).name)
    if want is None or want == rel:
        return None
    return want


def misplaced_message(rel, want):
    """The one sentence every door refusing a misplaced record prints."""
    staged = f".staging/{want}"
    return (f"{rel} is not where a {Path(want).name} belongs: the run layout puts it "
            f"at {want} (run-and-manifest.md), and later stages and the checks read "
            f"it there. Nothing has been moved or recorded. Write it to "
            f"<run>/{staged} and finalize again -- a wrong place is not a stop")


def schema_for_final_path(rel):
    """The schema basename a run artifact is contracted to satisfy, or None.

    ``rel`` is the path relative to the run directory, in its **final** form --
    ``finalize.py`` strips the leading ``.staging/`` before asking. None means
    the location has no schema here, which is a positive answer (see the table's
    comment), not a "do not know".
    """
    rel = str(rel)
    if rel in SCHEMA_BY_FINAL_PATH:
        return SCHEMA_BY_FINAL_PATH[rel]
    if _CAPTURED_METADATA.match(rel):
        return "captured-metadata"
    return None


def records_path(run):
    """The validation-record file for a run."""
    return Path(run) / RECORDS_RELPATH


def append_record(run, entry):
    """Append one validation record. Append-only, like the ledger: a second
    validation of the same bytes adds a line rather than replacing one, so the
    file shows every attempt including the ones that failed."""
    p = records_path(run)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return p


def read_records(run):
    """Every validation record for a run, oldest first. A missing file is an
    empty list; a line that will not parse is skipped rather than raising, so a
    truncated write cannot make a whole stage unfinalizable."""
    p = records_path(run)
    if not p.is_file():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def passing_record(run, content_hash, schema):
    """The newest record saying these exact bytes passed that exact schema.

    Matched on the content hash rather than the path, so a file that was
    validated in ``.staging/`` still counts once it is about to be renamed, and a
    record about a *different* file cannot stand in for a missing one. Returns
    None when there is no such record -- including when the only records for
    these bytes are failures.
    """
    match = None
    for rec in read_records(run):
        if (rec.get("content_hash") == content_hash
                and rec.get("schema") == schema
                and rec.get("verdict") == "valid"):
            match = rec
    return match


def record_outcome(run, instance_path, schema, schema_path, verdict, error_count):
    """Record one validation of one artifact.

    ``instance`` is shown relative to the run when it sits inside it (staged
    paths normally do) and absolute otherwise, but nothing is matched on it --
    the content hash is what ties the record to the bytes, so a staged file
    recorded under ``.staging/stages/scan-result.json`` still answers for
    ``stages/scan-result.json`` after the rename.

    ``schema_hash`` is kept because the contract can move: a record made against
    an older schema is still a true statement about what happened, and the hash
    is what lets a reader tell the two apart instead of assuming.
    """
    p = Path(instance_path).resolve()
    run_dir = Path(run).resolve()
    try:
        shown = p.relative_to(run_dir).as_posix()
    except ValueError:
        shown = p.as_posix()
    entry = {
        "instance": shown,
        "content_hash": hash_path(p),
        "schema": schema,
        "schema_hash": hash_path(schema_path),
        "verdict": verdict,
        "validated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if verdict != "valid":
        entry["error_count"] = error_count
    return append_record(run_dir, entry)


def default_schema_dir():
    env = os.environ.get("OSSLC_SCHEMA_DIR")
    if env:
        return Path(env)
    # scripts/ -> <skill> -> skills/ -> <plugin>; schemas at <plugin>/schemas/v1
    here = Path(__file__).resolve()
    return here.parents[3] / "schemas" / "v1"


def build_validator(schema_doc, schema_dir):
    """A Draft 2020-12 validator that resolves this schema set's cross-references.

    Two ways to resolve them, because the interpreter is not always the helper
    venv's. `referencing` (jsonschema >= 4.18) is the one this was written
    against; where it is absent, jsonschema's own older `RefResolver` does the
    same job from a store built out of the schema directory. Without the
    fallback, an environment with an older jsonschema could not validate at all,
    and "could not validate" and "validated clean" must not look alike -- which
    is the whole reason the ledger's write path validates.
    """
    from jsonschema import Draft202012Validator
    try:
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT202012
        import referencing.exceptions
    except ModuleNotFoundError:
        from jsonschema import RefResolver
        store = {}
        for path in sorted(Path(schema_dir).glob("*.json")):
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(doc, dict) and "$id" in doc:
                store[doc["$id"]] = doc
        resolver = RefResolver(base_uri=schema_doc.get("$id", ""),
                               referrer=schema_doc, store=store)
        return Draft202012Validator(schema_doc, resolver=resolver)

    def retrieve(uri):
        name = uri.rstrip("/").split("/")[-1]
        if "#" in name:
            name = name.split("#", 1)[0]
        path = schema_dir / name
        if not path.exists():
            raise referencing.exceptions.NoSuchResource(ref=uri)
        doc = json.loads(path.read_text(encoding="utf-8"))
        return Resource.from_contents(doc, default_specification=DRAFT202012)

    registry = Registry(retrieve=retrieve)
    # Register the root by its $id so both internal (#/$defs/..) and external
    # ($id-relative) references resolve through the same registry.
    if isinstance(schema_doc, dict) and "$id" in schema_doc:
        root = Resource.from_contents(schema_doc, default_specification=DRAFT202012)
        registry = registry.with_resource(schema_doc["$id"], root)
    return Draft202012Validator(schema_doc, registry=registry)


def load_instance(path):
    """Read the instance to validate. YAML for ``.yaml``/``.yml`` (via
    ``yaml.safe_load``), JSON otherwise. Only instances may be YAML
    (distribution-scope.yaml); schemas are always JSON. PyYAML is imported
    lazily so JSON-only validation never needs it."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        import yaml
        return yaml.safe_load(text)
    return json.loads(text)


def _rule_detail(err):
    """The schema's side of a failed rule, plus the key names a field-shape
    rule is about. Never an instance value (see the caller)."""
    if err.validator == "required" and isinstance(err.instance, dict):
        missing = [k for k in err.validator_value if k not in err.instance]
        return f", missing {json.dumps(missing, ensure_ascii=False)}"
    if (err.validator == "additionalProperties" and err.validator_value is False
            and isinstance(err.instance, dict)):
        known = err.schema.get("properties", {})
        patterns = list(err.schema.get("patternProperties", {}))
        extra = sorted(k for k in err.instance if k not in known
                       and not any(re.search(p, k) for p in patterns))
        return f", unexpected {json.dumps(extra, ensure_ascii=False)}"
    wanted = err.validator_value
    if isinstance(wanted, dict) or (
            isinstance(wanted, list) and any(isinstance(v, (dict, list)) for v in wanted)):
        return ""
    shown = json.dumps(wanted, ensure_ascii=False)
    return f", wants {shown}" if len(shown) <= 120 else ""


def main(argv=None):
    ap = argparse.ArgumentParser(prog="validate.py")
    ap.add_argument("--schema", required=True, help="schema basename without .json")
    ap.add_argument("--schema-dir", help="override schemas/v1 location")
    ap.add_argument(
        "--run",
        help="the run directory this validation belongs to. Records the outcome in "
             "<run>/.staging/.schema-validations.jsonl, which finalize.py requires "
             "before it will finalize an artifact that has a schema. "
             "Omit it for one-off validation outside a run",
    )
    ap.add_argument("instance", help="path to the instance to validate (JSON, or YAML for .yaml/.yml)")
    args = ap.parse_args(argv)

    # A record of the run has one schema, so naming another is a slip of the
    # call, not a fault of the record: refused as usage, where the mismatch
    # would otherwise read as a tool's output failing its own format -- a stop.
    contracted = SCHEMA_BY_FINAL_PATH.get(_PLACE_BY_NAME.get(Path(args.instance).name))
    if contracted is not None and args.schema != contracted:
        print(f"validate: {Path(args.instance).name} is checked against --schema "
              f"{contracted}, not {args.schema}. Nothing was checked; call again "
              f"with that name", file=sys.stderr)
        return 2

    schema_dir = Path(args.schema_dir) if args.schema_dir else default_schema_dir()
    schema_path = schema_dir / f"{args.schema}.json"
    if not schema_path.exists():
        print(f"validate: schema not found: {schema_path}", file=sys.stderr)
        return 2
    try:
        schema_doc = json.loads(schema_path.read_text(encoding="utf-8"))
        instance = load_instance(args.instance)
    except ModuleNotFoundError as e:
        print(
            f"validate: missing dependency ({e.name}); run with the helper venv "
            f"(container: /opt/helper-venv/bin/python)",
            file=sys.stderr,
        )
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"validate: load error: {e}", file=sys.stderr)
        return 2

    try:
        validator = build_validator(schema_doc, schema_dir)
    except ModuleNotFoundError as e:
        print(
            f"validate: missing dependency ({e.name}); run with the helper venv "
            f"(container: /opt/helper-venv/bin/python)",
            file=sys.stderr,
        )
        return 2

    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
    if args.run:
        try:
            record_outcome(args.run, args.instance, args.schema, schema_path,
                           "valid" if not errors else "invalid", len(errors))
        except OSError as e:  # noqa: BLE001
            # The record is what makes this check unskippable, so a failure to
            # write it must not read as a pass. Exit non-zero even when the
            # instance itself was fine: finalize would refuse anyway, and saying
            # why here beats letting it surface one step later.
            print(f"validate: could not record the outcome: {e}", file=sys.stderr)
            return 2
    if not errors:
        print("valid")
        return 0
    # Say where and which schema rule, never the offending value: jsonschema's
    # own message quotes the instance, and a result's fields can hold text
    # copied from upstream (a copyright statement, a matched license text) that
    # must not reach the LLM reading this output. The schema is the set's own
    # file, so its side of the rule can be shown. The
    # one piece of the instance that is shown is a key name, for a missing or
    # an unexpected field: keys are field names the scripts write (or paths,
    # which are not upstream text), and without them the message cannot say
    # which field to fix.
    for err in errors[:20]:
        loc = "/".join(str(p) for p in err.path) or "(root)"
        rule = "/".join(str(p) for p in err.schema_path) or "(root)"
        print(f"INVALID at {loc}: fails '{err.validator}' (schema {rule}"
              + _rule_detail(err) + ")")
    if len(errors) > 20:
        print(f"... and {len(errors) - 20} more")
    return 1


if __name__ == "__main__":
    sys.exit(main())
