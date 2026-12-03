#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the run's closing values as the block the last screen pastes.

`gates.md` (Close the gate by saying it is closed) asks the run to put up one
[For information] screen after the signature -- what was decided, where the record
landed by full absolute path and content hash, and that the run is over. A closing
written as a summary instead -- no frame, no label, a workspace-relative path and
neither record's hash -- is not recognised by the exit hook as a screen, and the run
holds no trace of it. Counting words does not find the gap either: the label
[For information] appears on many screens of a run, and "the last recorded screen
carries [For information]" passes on a run whose closing screen is missing. **A
block id is the one handle that tells this screen from the others** -- which is
also how most of the directory checks in `check_screens.py` select a screen
(the rest select one by its label).

So this module builds those values, the screen pastes the block unchanged, and
`check_screen_vs_closed.py` rebuilds it from the same files to compare.

**It fails closed on a record that moved.** The verdict record names the attestation
by path and content hash; if the bytes on disk hash to something else, the two
disagree about what was signed and the block is not built. A finalized name
overwritten with `cp` is one way this happens, and a screen that prints the disk's
hash under the signed record's name would state the disagreement as a fact.

**Nothing in a block is written here.** The words it carries come from the name
table at run time (the verification skill's ``references/screen-names.md``); this
module holds no copy. The sentences around it -- what the reader may do now, and the
closing line -- are the orchestrator's to write **outside** the block, and their
wording is in that skill's SKILL.md (Recording, step 7).

CLI:
  render_run_closed.py --run <run-dir> --names <screen-names.md> [--out <path>]

Exit 0 = block written; 1 = an input is missing or malformed, a name is missing from
the table, or a record's bytes disagree with what the verdict record says (fail
closed -- an unnamed or contradicted value must not reach a person); 2 = usage error.
Stdlib only, read-only apart from --out.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import screen_block  # noqa: E402

BLOCK_ID = "verification/closed"

# The keys this renderer takes from the name table. The table has to carry
# exactly these: a key used here without a row stops the render, and a row with
# no use here is a name no screen shows.
KEYS = ("title.closed",
        "label.subject", "label.run-address", "label.verdict", "label.decided-by",
        "label.decided-at", "label.attestation", "label.verdict-record",
        "label.state",
        "value.verdict.signed", "value.verdict.not-signed",
        "value.attestation.none", "value.state.closed")

VERDICT_RECORD = "verdict-record.json"


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise scope_renderer.RenderError(f"cannot read {path}: {error}")


def subject(manifest, run):
    """`(what was cleared, where the run is filed)`, both from the index.

    The package name and version are on screen because the reader would otherwise
    have to read them out of the path, and the coordinate with the run id is the
    address the run is filed under. **They are two rows rather than one**: joining
    them would put a display word in this module, and every word on this screen
    belongs in the name table.
    """
    package = (manifest.get("run") or {}).get("package") or {}
    name = package.get("name")
    version = package.get("version")
    coordinate = (manifest.get("run") or {}).get("coordinate")
    if not (name and version and coordinate):
        raise scope_renderer.RenderError(
            "the index does not name the package and the coordinate "
            "(run.package.name / run.package.version / run.coordinate)")
    return f"{name} {version}", f"{coordinate}/{run.name}"


def attestation_of(verdict, run):
    """`(absolute path, content hash)` of the attestation, or None when unsigned.

    Fails closed when the bytes on disk hash to something other than what the
    verdict record says: the two then disagree about what was signed.
    """
    reference = verdict.get("attestation")
    if not reference:
        return None
    relative = reference.get("path")
    recorded = reference.get("content_hash")
    if not (relative and recorded):
        raise scope_renderer.RenderError(
            "the verdict record names an attestation without a path and a hash")
    path = run / relative
    if not path.is_file():
        raise scope_renderer.RenderError(
            f"the verdict record names {relative}, which is not in the run")
    actual = scope_renderer.content_hash(path)
    if actual != recorded:
        raise scope_renderer.RenderError(
            f"{relative} hashes as {actual}, and the verdict record says "
            f"{recorded}: the two disagree about what was signed")
    return path.resolve(), actual


def render_closed(run, names):
    """The block reporting how the run closed."""
    run = Path(run)
    verdict_path = run / VERDICT_RECORD
    if not verdict_path.is_file():
        raise scope_renderer.RenderError(
            f"this run has no {VERDICT_RECORD}, so it has not been decided yet")
    verdict = read_json(verdict_path)
    manifest = read_json(run / "manifest.json")
    # A signature that left files not yet deliverable keeps the run open for a
    # fixed version: saying "closed" over it would tell the person
    # nothing more is coming. Close it first (run_stop.py resolve --how closed),
    # or put up the signed-open screen (render_signing.py).
    withheld = [e for e in manifest.get("stops") or [] if e.get("event") == "withheld"]
    settled = {e.get("stop") for e in manifest.get("stops") or []
               if e.get("event") == "resolved"}
    still_open = [e["n"] for e in withheld if e.get("n") not in settled]
    if still_open:
        raise scope_renderer.RenderError(
            f"the run still withholds files (entries {still_open}), so it is open: "
            "put up the signed-open screen, or settle them with run_stop.py "
            "resolve --how closed when the person closes the run")

    decided = verdict.get("verdict")
    if decided not in ("signed", "not-signed"):
        raise scope_renderer.RenderError(
            f"the verdict record's verdict is {decided!r}, which is neither "
            "'signed' nor 'not-signed'")
    decided_by = (verdict.get("decided_by") or {}).get("name")
    decided_at = verdict.get("decided_at")
    if not (decided_by and decided_at):
        raise scope_renderer.RenderError(
            "the verdict record does not say who decided and when")

    name = lambda key: scope_renderer.name_for(names, key)   # noqa: E731
    labels = [name(key) for key in ("label.subject", "label.run-address",
                                    "label.verdict", "label.decided-by",
                                    "label.decided-at", "label.attestation",
                                    "label.verdict-record", "label.state")]
    column = max(scope_renderer.width(label) for label in labels) + 2

    def row(key, value):
        return scope_renderer.pad(name(key), column) + value

    def continuation(value):
        return " " * column + value

    # The title sits one line above the opening rule: the check that rebuilds a
    # block compares from there (``screen_block.parse``), so the title is part of
    # what a byte comparison covers.
    cleared, address = subject(manifest, run)
    body = [name("title.closed"),
            screen_block.opening_rule(BLOCK_ID),
            row("label.subject", cleared),
            row("label.run-address", address),
            row("label.verdict", name(f"value.verdict.{decided}")),
            row("label.decided-by", decided_by),
            row("label.decided-at", decided_at)]

    attestation = attestation_of(verdict, run)
    if attestation is None:
        body.append(row("label.attestation", name("value.attestation.none")))
    else:
        path, digest = attestation
        body.append(row("label.attestation", str(path)))
        body.append(continuation(digest))

    body.append(row("label.verdict-record", str(verdict_path.resolve())))
    body.append(continuation(scope_renderer.content_hash(verdict_path)))
    body.append(row("label.state", name("value.state.closed")))
    body.append(screen_block.closing_rule())
    return "\n".join(body) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", required=True, type=Path, help="the run directory")
    ap.add_argument("--names", required=True, type=Path,
                    help="the verification skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write the block here instead of stdout")
    args = ap.parse_args(argv)

    try:
        names = scope_renderer.read_names(args.names)
        block = render_closed(args.run, names)
    except OSError as error:
        print(f"render_run_closed: cannot read an input: {error}", file=sys.stderr)
        return 1
    except scope_renderer.RenderError as error:
        print(f"render_run_closed: {error}", file=sys.stderr)
        return 1
    except screen_block.BlockError as error:
        print(f"render_run_closed: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
