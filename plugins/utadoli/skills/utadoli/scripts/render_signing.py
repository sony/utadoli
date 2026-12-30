#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render what the signing screen names as the blocks it pastes.

The screen that asks for the signature (stage 10 verification's gate) names two
sets of files, and both are values the run holds:

  ``verification/signed-substance``   the files that carry what the person
                                      judged -- the attribution file and the
                                      license texts -- by absolute path and
                                      content hash. These are what the
                                      attestation record's ``deliverables`` will
                                      name.
  ``verification/not-yet-deliverable`` the files a stopping check refused that
                                      lie outside that substance, each with the
                                      side at fault, what did not hold and what
                                      was found, from the verification result's
                                      ``not_yet_deliverable``.
  ``verification/signed-open``        the screen after a signature that left
                                      files not yet deliverable: the verdict,
                                      who decided and when, both records by
                                      path and hash, the files withheld, and that
                                      the run stays open for a fixed version --
                                      from the verdict record and the manifest's
                                      open ``withheld`` entries.
  ``verification/since-last-signature`` when a run a signature left open is
                                      signed again: the last signature record
                                      by path and hash, when and with which
                                      version it was signed, the version that
                                      made the files again, whether each file
                                      of the signed substance has the same
                                      content hash as the one that record
                                      names, which files withheld then are
                                      deliverable now, and which are not yet --
                                      from the open ``withheld`` entries, the
                                      record they name and the verification
                                      result.

Written by the orchestrator out of ``verification-result.json``, those values
would be retyped by a model, and a retyped path or hash is what a byte
comparison exists to catch; a cause written in prose leads a person who has
finished every judgment to read a fault of the tool as
their own. So this module builds the values, the screen pastes
the blocks unchanged, and ``check_screen_vs_signing.py`` rebuilds them from the
same files to compare.

**It fails closed on a file that moved.** Every file named here must still hold
the bytes stage 10 read: a substance file is held against the hashes the
verification result's grounds recorded for it, and a withheld file against the
hash ``not_yet_deliverable`` recorded. A block showing the disk's hash under the
name of what was checked would state a disagreement as a fact -- and the
attestation builder refuses the same disagreement (``build_attestation.py``).

**It renders only what the gate can sign.** The substance block is built when
the gate is ``approvable`` or ``approvable-not-yet-deliverable``; the
not-yet-deliverable block only in the second case. Before that there is nothing
to sign, and the screen is a stop screen instead (``render_run_stopped.py``).
The signed-open block is built only after a signature that the run recorded as
leaving files withheld (``run_stop.py withhold``); a run with none open is
closed, and its screen is the closing one (``render_run_closed.py``).

**Nothing in a block is written here.** Every word comes from the orchestrator's
``references/screen-names.md``, which already holds the names a stop shares with
this screen (the cause and what did not hold); the module holds no copy. The
one exception is what was found in a withheld file: that is the check's own
reason as stage 10 recorded it, a value of the run. The sentences around the
blocks are in ``references/signing-sentences.md``, and
``render_signing_screen.py`` puts them around these blocks.

CLI:
  render_signing.py --run <run-dir> --names <screen-names.md>
      --block verification/signed-substance|verification/not-yet-deliverable|
              verification/signed-open|verification/since-last-signature
      [--out <path>]

Exit 0 = block written; 1 = an input missing or malformed, the gate not one
this block is built for, a name missing from the table, or a file whose bytes
moved (fail closed); 2 = usage error. Stdlib only, read-only apart from --out.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import run_stop  # noqa: E402
import screen_block  # noqa: E402
import stop_causes  # noqa: E402
from render_run_stopped import holds_key  # noqa: E402  (one spelling for the row)

BLOCK_SUBSTANCE = "verification/signed-substance"
BLOCK_NOT_YET = "verification/not-yet-deliverable"
BLOCK_SIGNED_OPEN = "verification/signed-open"
BLOCK_SINCE = "verification/since-last-signature"
BLOCKS = (BLOCK_SUBSTANCE, BLOCK_NOT_YET, BLOCK_SIGNED_OPEN, BLOCK_SINCE)

VERDICT_RECORD = "verdict-record.json"

# Where the gate reads the verification result: the finalized name, because a
# staged path stops existing (the verification skill's Recording, step 1). It is
# a human-gate output, so it sits at the run root, not under stages/
# (run-and-manifest.md, the run directory's layout).
VERIFICATION_RESULT = "verification-result.json"

SIGNABLE = ("approvable", "approvable-not-yet-deliverable")
WITHHOLDING = "approvable-not-yet-deliverable"

# The signed substance by run-relative path. The same two spellings
# stage 10's transform holds (``in_signed_substance``), copied rather than
# imported: this module cannot import a stage skill's script without loading it
# by path, and a by-path load for two constants costs more than it keeps. The
# two copies must stay equal.
NOTICES = "report/ATTRIBUTION_NOTICES.txt"
LICENSES = "report/LICENSES/"

# The keys this renderer takes from the name table, which it shares with
# render_run_stopped.py (the two share the cause and the check names, so they
# read one table).
SIGNED_OPEN_LABELS = ("label.subject", "label.run-address", "label.verdict",
                      "label.decided-by", "label.decided-at", "label.attestation",
                      "label.verdict-record", "label.not-yet-deliverable",
                      "label.state")
KEYS = (("title.signed-substance", "title.not-yet-deliverable",
         "title.signed-open",
         "label.attribution-file", "label.license-text",
         "label.file", "label.cause", "label.holds", "label.found-reason",
         "value.verdict.signed", "value.state.waiting-fix",
         "title.since-last-signature", "label.last-attestation",
         "label.signed-at", "label.signed-with", "label.made-again-with",
         "label.now-deliverable", "value.since.same", "value.since.changed",
         "value.since.new", "value.since.gone", "value.since.before",
         "value.since.now", "value.since.none", "value.since.still",
         "value.since.newly")
        + SIGNED_OPEN_LABELS
        + tuple(f"value.cause.{c}" for c in stop_causes.CAUSES)
        + tuple(holds_key(key) for key in stop_causes.CATALOG))


class NotReady(scope_renderer.RenderError):
    """A step that comes before this block has not been taken yet, or the run is
    at another screen: nothing is wrong with a tool's output. The message names
    the step."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise scope_renderer.RenderError(f"cannot read {path}: {error}")


def verification_of(run):
    """The finalized verification result, refusing a gate nothing is signed at.

    A result the ledger records and the run does not hold is a fault; one the
    ledger does not record either is a stage that has not run."""
    path = Path(run) / VERIFICATION_RESULT
    if not path.is_file():
        ledger = read_json(Path(run) / "manifest.json").get("ledger") or []
        if any(entry.get("stage") == "verification" for entry in ledger):
            raise scope_renderer.RenderError(
                f"the ledger records stage 10 verification, and this run has no "
                f"{VERIFICATION_RESULT}")
        raise NotReady(
            f"this run has no {VERIFICATION_RESULT}: stage 10 verification has not "
            "run yet. Run it, then draw this again")
    doc = read_json(path)
    gate = (doc.get("summary") or {}).get("gate")
    if gate == "needs-review":
        raise NotReady(
            f"{VERIFICATION_RESULT} still waits for a person's answer (its gate is "
            "'needs-review'). Once every check that waits is answered, put the "
            "result that holds the answers in the run (the verification skill's "
            "SKILL.md, Gate), then draw this again")
    if gate not in SIGNABLE:
        raise scope_renderer.RenderError(
            f"the verification gate is {gate!r}: nothing can be signed, so the "
            "screen is the stop screen (render_run_stopped.py)")
    withheld = doc.get("not_yet_deliverable") or []
    if (gate == WITHHOLDING) != bool(withheld):
        raise scope_renderer.RenderError(
            f"the verification gate is {gate!r} but the result lists "
            f"{len(withheld)} file(s) not yet deliverable: the two disagree")
    return doc


def held_hash(run, rel, recorded, what):
    """The absolute path of ``rel`` and its hash, failing closed unless the
    bytes on disk are the ones ``recorded`` (a set of hashes stage 10 wrote)."""
    path = Path(run) / rel
    if not path.is_file():
        raise scope_renderer.RenderError(f"{rel} is not in the run")
    actual = scope_renderer.content_hash(path)
    if not recorded:
        raise scope_renderer.RenderError(
            f"{rel} is in the run, and the verification result {what}: stage 10 "
            "did not read it, so it cannot be shown as checked")
    if recorded != {actual}:
        if made_again(run, rel, actual):
            raise NotReady(
                f"{rel} was made again and no longer holds what stage 10 read: verify "
                "again (stage 10 verification), then draw this again")
        raise scope_renderer.RenderError(
            f"{rel} hashes as {actual}, and the verification result recorded "
            f"{', '.join(sorted(recorded))}: the file no longer holds what stage "
            "10 read -- verify again before signing")
    return path.resolve(), actual


def made_again(run, rel, actual):
    """Whether the run's index names these bytes: one of the set's writers put
    them there, so the file was not changed by something else."""
    files = read_json(Path(run) / "manifest.json").get("files") or []
    return any(f.get("path") == rel and f.get("content_hash") == actual for f in files)


def substance_files(run):
    """The run-relative files that carry the signed substance, notices first."""
    report = Path(run) / "report"
    found = sorted(p.relative_to(run).as_posix() for p in report.rglob("*") if p.is_file())
    notices = [rel for rel in found if rel == NOTICES]
    texts = [rel for rel in found if rel.startswith(LICENSES)]
    if not notices:
        raise scope_renderer.RenderError(
            f"the run has no {NOTICES}: nothing carries the signed substance")
    return notices + texts


def grounds_hashes(doc):
    """Every hash stage 10's grounds recorded, by run-relative path."""
    hashes = {}
    for check in doc.get("checks") or []:
        for ground in check.get("grounds") or []:
            if ground.get("path") and ground.get("content_hash"):
                hashes.setdefault(ground["path"], set()).add(ground["content_hash"])
    return hashes


def lines_for(names, label_keys):
    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    column = max(scope_renderer.width(name(k)) for k in label_keys) + 2

    def row(key, value):
        return scope_renderer.pad(name(key), column) + value

    def continuation(value):
        return " " * column + value

    return name, row, continuation


def render_substance(run, names):
    """The block naming the files the signature will vouch for."""
    run = Path(run)
    doc = verification_of(run)
    recorded = grounds_hashes(doc)
    name, row, continuation = lines_for(
        names, ("label.attribution-file", "label.license-text"))
    body = [name("title.signed-substance"), screen_block.opening_rule(BLOCK_SUBSTANCE)]
    for rel in substance_files(run):
        path, digest = held_hash(run, rel, recorded.get(rel, set()),
                                 "names no hash for it")
        body.append(row("label.attribution-file" if rel == NOTICES
                        else "label.license-text", str(path)))
        body.append(continuation(digest))
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


def check_key(check_id):
    match = run_stop._CHECK_ID.match(check_id or "")
    if not match:
        raise scope_renderer.RenderError(
            f"a withheld file names a check this tool cannot read: {check_id!r}")
    return f"{match['stage']}/{match['kind']}"


def found_reason(doc, row):
    """What the check found in the withheld file, as stage 10 recorded it: the
    uncovered item's reason, or -- for a check whose finding is the whole file
    (the self-describing binary's values) -- the check's own detail."""
    check = next((c for c in doc.get("checks") or [] if c.get("id") == row["check_id"]),
                 None)
    if check is None:
        raise scope_renderer.RenderError(
            f"{row['path']} is withheld by {row['check_id']}, which the "
            "verification result does not hold")
    reasons = [u.get("reason") for u in (check.get("coverage") or {}).get("uncovered") or []
               if u.get("item") == row["path"] and u.get("reason")]
    if reasons:
        return reasons
    if check.get("detail"):
        return [check["detail"]]
    raise scope_renderer.RenderError(
        f"{row['check_id']} records nothing it found in {row['path']}")


def render_not_yet(run, names):
    """The block naming the files that cannot be handed over yet."""
    run = Path(run)
    doc = verification_of(run)
    withheld = doc.get("not_yet_deliverable") or []
    if not withheld:
        raise scope_renderer.RenderError(
            "the verification result lists no file not yet deliverable, so "
            "this block has nothing to name")
    name, row, continuation = lines_for(
        names, ("label.file", "label.cause", "label.holds", "label.found-reason"))
    body = [name("title.not-yet-deliverable"), screen_block.opening_rule(BLOCK_NOT_YET)]
    for entry in withheld:
        key = check_key(entry["check_id"])
        path, digest = held_hash(run, entry["path"], {entry["content_hash"]},
                                 "names no hash for it")
        body.append(row("label.file", str(path)))
        body.append(continuation(digest))
        body.append(row("label.cause", name(f"value.cause.{stop_causes.cause_of(key)}")))
        body.append(row("label.holds", name(holds_key(key))))
        reasons = found_reason(doc, entry)
        body.append(row("label.found-reason", reasons[0]))
        body.extend(continuation(reason) for reason in reasons[1:])
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


def on_disk(run, rel, recorded, whose):
    """The absolute path of ``rel``, failing closed unless it hashes as
    ``recorded`` -- what ``whose`` says it holds."""
    path = Path(run) / rel
    if not path.is_file():
        raise scope_renderer.RenderError(f"{whose} names {rel}, which is not in the run")
    actual = scope_renderer.content_hash(path)
    if actual != recorded:
        raise scope_renderer.RenderError(
            f"{rel} hashes as {actual}, and {whose} says {recorded}: the two "
            "disagree about what was signed")
    return path.resolve(), actual


def render_signed_open(run, names):
    """The block for the screen after a signature that left the run open."""
    run = Path(run)
    verdict_path = run / VERDICT_RECORD
    if not verdict_path.is_file():
        raise NotReady(
            f"this run has no {VERDICT_RECORD}, so nothing has been signed yet")
    verdict = read_json(verdict_path)
    if verdict.get("verdict") != "signed":
        raise NotReady(
            f"the verdict is {verdict.get('verdict')!r}: only a signed run is left "
            "open for a fixed version")
    decided_by = (verdict.get("decided_by") or {}).get("name")
    decided_at = verdict.get("decided_at")
    if not (decided_by and decided_at):
        raise scope_renderer.RenderError(
            "the verdict record does not say who decided and when")
    reference = verdict.get("attestation") or {}
    if not (reference.get("path") and reference.get("content_hash")):
        raise scope_renderer.RenderError(
            "the verdict record names no signature record by path and hash")
    attestation, attestation_hash = on_disk(run, reference["path"],
                                            reference["content_hash"],
                                            "the verdict record")
    manifest_doc = read_json(run / "manifest.json")
    withheld = run_stop.open_withheld(manifest_doc)
    if not withheld:
        raise NotReady(
            "the run holds no open withheld file: run run_stop.py withhold after the "
            "verdict if it has not run yet; when it exits 0 the run is closed, and "
            "the screen is the closing one (render_run_closed.py)")
    stale = [e["n"] for e in withheld
             if e["attestation"]["content_hash"] != attestation_hash]
    if stale:
        raise NotReady(
            f"withheld entries {stale} were read from another signature record than "
            "the one the verdict names: run run_stop.py withhold after this verdict")
    package = (manifest_doc.get("run") or {}).get("package") or {}
    if not (package.get("name") and package.get("version")):
        raise scope_renderer.RenderError(
            "the index does not name the package (run.package.name / version)")

    name, row, continuation = lines_for(names, SIGNED_OPEN_LABELS)
    body = [name("title.signed-open"), screen_block.opening_rule(BLOCK_SIGNED_OPEN),
            row("label.subject", f"{package['name']} {package['version']}"),
            row("label.run-address", str(run.resolve())),
            row("label.verdict", name("value.verdict.signed")),
            row("label.decided-by", decided_by),
            row("label.decided-at", decided_at),
            row("label.attestation", str(attestation)),
            continuation(attestation_hash),
            row("label.verdict-record", str(verdict_path.resolve())),
            continuation(scope_renderer.content_hash(verdict_path))]
    for index, entry in enumerate(withheld):
        path, digest = on_disk(run, entry["file"]["path"],
                               entry["file"]["content_hash"], "the withheld entry")
        body.append(row("label.not-yet-deliverable", str(path)) if index == 0
                    else continuation(str(path)))
        body.append(continuation(digest))
    body.append(row("label.state", name("value.state.waiting-fix")))
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


def last_attestation(run, withheld):
    """The signature record the run's open ``withheld`` entries were read from:
    its absolute path, hash and contents. All of them name one record -- one
    signature left them open. It is where they say until the next signature
    sets it aside under ``.history/`` (``finalize.py``), so it is looked for
    there by content hash too; a record found in neither place fails closed."""
    named = {(e["attestation"]["path"], e["attestation"]["content_hash"])
             for e in withheld}
    if len(named) != 1:
        raise scope_renderer.RenderError(
            f"the open withheld entries name {len(named)} signature records, and "
            "one signature leaves them open: run run_stop.py withhold after the "
            "last verdict")
    rel, digest = next(iter(named))
    candidates = [Path(run) / rel]
    history = Path(run) / ".history"
    if history.is_dir():
        candidates += sorted(history.glob(f"*{Path(rel).name}"))
    for path in candidates:
        if path.is_file() and scope_renderer.content_hash(path) == digest:
            return path.resolve(), digest, read_json(path)
    raise scope_renderer.RenderError(
        f"no file in the run hashes as {digest}, the signature record the open "
        f"withheld entries name ({rel}, or under .history/): the screen cannot "
        "say what changed since that signature")


def ledger_tool(manifest_doc, stage):
    """``<name> <version>`` the ledger recorded for the latest entry of
    ``stage``: the version that made that stage's files."""
    for entry in reversed(manifest_doc.get("ledger") or []):
        if entry.get("stage") != stage:
            continue
        tool = entry.get("tool") or {}
        if tool.get("name") and tool.get("version"):
            return f"{tool['name']} {tool['version']}"
        raise scope_renderer.RenderError(
            f"the ledger's latest {stage} entry records no tool version, so the "
            "screen cannot say which version made the file")
    raise scope_renderer.RenderError(f"the ledger has no {stage} entry")


def since_last(run):
    """What changed since the run's last signature, or None when no signature
    left the run open (the signing screen is then the first one).

    Read only from records: the open ``withheld`` entries (which files the last
    signature left out, by which check, made by which stage, with which
    version installed), the signature record they name (what it signed, by path
    and hash, and when), the finalized verification result (what is withheld
    now) and the files on disk, held against the hashes stage 10 recorded.
    "The same" is decided by content hash alone: each file the last record's
    ``deliverables`` names against the file at that path now, one by one."""
    run = Path(run)
    manifest_doc = read_json(run / "manifest.json")
    withheld = run_stop.open_withheld(manifest_doc)
    if not withheld:
        return None
    doc = verification_of(run)
    path, digest, last = last_attestation(run, withheld)
    signed_at = last.get("signed_at")
    if not signed_at:
        raise scope_renderer.RenderError(
            f"the last signature record {path} says no signed_at")
    before = {}
    for row in last.get("deliverables") or []:
        if row.get("path") and row.get("content_hash"):
            before[row["path"]] = row["content_hash"]
    if not before:
        raise scope_renderer.RenderError(
            f"the last signature record {path} names no file it signed")
    recorded = grounds_hashes(doc)
    now = {}
    for rel in substance_files(run):
        _, now[rel] = held_hash(run, rel, recorded.get(rel, set()),
                                "names no hash for it")
    files = []
    for rel in sorted(set(before) | set(now), key=lambda r: (r != NOTICES, r)):
        if rel not in now:
            state = "gone"
        elif rel not in before:
            state = "new"
        else:
            state = "same" if before[rel] == now[rel] else "changed"
        files.append({"path": rel, "state": state,
                      "before": before.get(rel), "now": now.get(rel)})

    tools = {f"{e['tool']['name']} {e['tool']['version']}"
             if (e.get("tool") or {}).get("name") and e["tool"].get("version") else None
             for e in withheld}
    if len(tools) != 1 or None in tools:
        raise scope_renderer.RenderError(
            "the open withheld entries do not name one plugin version installed "
            "at the last signature")
    earliest = min((e["made_by"] for e in withheld), key=stop_causes.STAGE_ORDER.index)

    still_paths = {row["path"] for row in doc.get("not_yet_deliverable") or []}
    previous = {}
    for entry in withheld:
        previous.setdefault(entry["file"]["path"], entry)
    return {
        "attestation": path, "attestation_hash": digest, "signed_at": signed_at,
        "signed_with": next(iter(tools)), "made_again_from": earliest,
        "made_again_with": ledger_tool(manifest_doc, earliest),
        "files": files,
        "same": all(f["state"] == "same" for f in files),
        "now_deliverable": [e for p, e in previous.items() if p not in still_paths],
        "still": [e for p, e in previous.items() if p in still_paths],
        "not_yet": list(doc.get("not_yet_deliverable") or []),
    }


def render_since(run, names):
    """The block saying what changed since the run's last signature.

    Its rows: a
    signed file's row is labelled by what it is -- a license text with its
    file name -- and holds whether it is the same as last time and its hash
    now; a file withheld last time is on *Fixed* or, still withheld, on *Not
    yet deliverable* with "still:" before what did not hold. A file the last
    signature could hand over and that is withheld now gets "now fails:"
    instead: the name of a check alone, on that row, reads as if it held."""
    run = Path(run)
    since = since_last(run)
    if since is None:
        raise scope_renderer.RenderError(
            "no signature left this run open, so there is no last signature to "
            "compare with: the signing screen is the first one")
    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    gap = "   "
    rows = [(name("label.last-attestation"), [str(since["attestation"]),
                                              since["attestation_hash"]]),
            (name("label.signed-at"), [since["signed_at"]]),
            (name("label.signed-with"), [since["signed_with"]]),
            (name("label.made-again-with"), [since["made_again_with"]])]
    for f in since["files"]:
        label = (name("label.attribution-file") if f["path"] == NOTICES
                 else f"{name('label.license-text')} {f['path'][len(LICENSES):]}")
        state = name(f"value.since.{f['state']}")
        if f["state"] == "changed":
            before, now = name("value.since.before"), name("value.since.now")
            column = max(scope_renderer.width(before), scope_renderer.width(now)) + 1
            rows.append((label, [state,
                                 scope_renderer.pad(before, column) + f["before"],
                                 scope_renderer.pad(now, column) + f["now"]]))
        else:
            digest = f["now"] or f["before"]
            rows.append((label, [state + gap + digest]))
    still = {e["file"]["path"] for e in since["still"]}

    def listed(entries, prefix_for):
        if not entries:
            return [name("value.since.none")]
        values = []
        for entry in entries:
            rel = entry["file"]["path"] if "file" in entry else entry["path"]
            key = entry["check"] if "check" in entry else check_key(entry["check_id"])
            values.append(rel + gap + prefix_for(rel) + name(holds_key(key)))
        return values

    rows.append((name("label.now-deliverable"),
                 listed(since["now_deliverable"], lambda rel: "")))
    rows.append((name("label.not-yet-deliverable"),
                 listed(since["not_yet"], lambda rel: name(
                     "value.since.still" if rel in still else "value.since.newly") + " ")))
    column = max(scope_renderer.width(label) for label, _ in rows) + 2
    body = [name("title.since-last-signature"), screen_block.opening_rule(BLOCK_SINCE)]
    for label, values in rows:
        body.append(scope_renderer.pad(label, column) + values[0])
        body.extend(" " * column + value for value in values[1:])
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


RENDERERS = {BLOCK_SUBSTANCE: render_substance, BLOCK_NOT_YET: render_not_yet,
             BLOCK_SIGNED_OPEN: render_signed_open, BLOCK_SINCE: render_since}


def render(run, names, block):
    return RENDERERS[block](run, names)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--names", required=True, type=Path,
                    help="the orchestrator skill's references/screen-names.md")
    ap.add_argument("--block", required=True, choices=BLOCKS)
    ap.add_argument("--out", type=Path, help="write the block here instead of stdout")
    args = ap.parse_args(argv)

    try:
        names = scope_renderer.read_names(args.names)
        block = render(args.run, names, args.block)
    except OSError as error:
        print(f"render_signing: cannot read an input: {error}", file=sys.stderr)
        return 1
    except (scope_renderer.RenderError, screen_block.BlockError,
            stop_causes.UnknownCheck) as error:
        print(f"render_signing: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
