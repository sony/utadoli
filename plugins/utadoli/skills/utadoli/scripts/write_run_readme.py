#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Write the run's README.md: the verdict, what each file is, the order to read
them, and which ones a person reviews.

The run-wide counterpart of report/README-for-recipients.md
(run-and-manifest.md "run README"). A run root holds the manifest, the
human-gate records, report/, materials/, and a stages/ directory of the
automatic stages' intermediate results; without a guide, which file is which
(and which to review) is not obvious. This emits that guide. The layout is
fixed by the pipeline, so the content is static except the run's coordinate and
package and the verdict, all read from the run.

**The verdict comes first**: whether the final gate was signed, closed
unsigned, or not reached yet. Without it, the only mark of a run that stopped
at the final gate would be a missing attestation-record.json -- something a
reader has to notice to read.
`verdict-record.json` is the canon for it; the line here is a regenerated copy.

CLI: ``write_run_readme.py --run <run-dir> [--out <path>]``
(default out: ``<run-dir>/README.md``). Reads ``<run-dir>/manifest.json`` for
the coordinate, the package and the ledger, and ``<run-dir>/verdict-record.json``
when it exists. Exit: 0 ok; 2 usage / no manifest.

Standard library only (runs with the system python3 in the container).
"""
import argparse
import json
import sys
from pathlib import Path

# The files a person confirms at a gate (manual-approval); the rest are produced
# automatically and carried to those gates.
REVIEWED = [
    "distribution-scope.yaml",
    "conclusion-result.json",
    "assessment-result.json",
    "stages/report-plan.json",
    "report-result.json",
    "verification-result.json",
]


def verdict_section(verdict_doc, ledger):
    """The verdict, at the top where someone opening the run sees it first.

    Listing `attestation-record.json` among the files without saying whether it
    exists would leave the one mark of a run that stopped at the final gate a
    missing file -- and a
    missing file cannot say whether the answer was no, whether the run never got
    there, or whether it was lost. The three states are read off
    `verdict-record.json`, which is the canon; this section is a regenerated copy
    of one line of it, not a second record.
    """
    if verdict_doc is None:
        last = ledger[-1] if ledger else None
        where = (
            f"the last recorded stage is `{last.get('stage')}` (ledger seq {last.get('seq')})"
            if isinstance(last, dict) else "no stage has been recorded yet"
        )
        return [
            "## Verdict",
            "",
            "**The final gate has not been decided.** This run holds no",
            "`verdict-record.json`, so nothing here has been cleared for",
            f"distribution; {where}.",
            "",
        ]
    who = (verdict_doc.get("decided_by") or {}).get("name") or "(unnamed)"
    when = verdict_doc.get("decided_at") or "(undated)"
    if verdict_doc.get("verdict") == "signed":
        return [
            "## Verdict",
            "",
            f"**Signed off** by {who}",
            f"at {when}. The signature is `attestation-record.json`, and",
            "`verdict-record.json` records the decision and points at it.",
            "",
        ]
    held = len(verdict_doc.get("open_items") or [])
    if held:
        checks = "1 check was" if held == 1 else f"{held} checks were"
        return [
            "## Verdict",
            "",
            f"**Closed without a signature** by {who}",
            f"at {when}: {checks} still holding the final gate.",
            "`verdict-record.json` lists them with their grounds; read it before",
            "treating anything under `report/` as cleared for distribution.",
            "",
        ]
    # Nothing held the gate, so the reason is one of the two that close a run
    # a signature could otherwise be built for; the record says which.
    if verdict_doc.get("declined_by_person"):
        why = ["the person chose not to sign."]
    else:
        why = ["the run's own records disagreed with each other",
               "(`checks/run-consistency.json`)."]
    return [
        "## Verdict",
        "",
        f"**Closed without a signature** by {who}",
        f"at {when}: " + why[0],
        *why[1:],
        "`verdict-record.json` records the reason; read it before",
        "treating anything under `report/` as cleared for distribution.",
        "",
    ]


def render(coordinate, name, version, verdict_doc=None, ledger=()):
    pkg = f"{name} {version}".strip() or coordinate
    lines = [
        f"# Compliance run: {coordinate}",
        "",
        f"An utadoli run for {pkg}. Every file is indexed with",
        "its content hash in `manifest.json`, except this guide, `manifest.json`",
        "itself, and the superseded versions under `.history/`; the run is",
        "write-once (a superseded file moves to `.history/seq<N>-<name>`, named",
        "with the ledger entry it belongs to, never deleted).",
        "",
        *verdict_section(verdict_doc, list(ledger)),
        "## Read in this order",
        "",
        "1. `manifest.json` -- the file index and the append-only ledger (one",
        "   entry per stage run: outcome, completeness, freshness key, gate).",
        "2. `distribution-scope.yaml` -- the scope a person confirmed: what you provide,",
        "   the build configuration, the usage. **A person reviews this.**",
        "3. `stages/` -- the automatic stages' intermediate results, in pipeline",
        "   order: `source-result.json` (+ `source-fetch.json`),",
        "   `scan-result.json`, `trace-result.json`",
        "   (+ `trace-diff.json`, `trace-records.json`),",
        "   `dispatcher-result.json`, `interpretation-result.json`,",
        "   `aggregation-result.json`,",
        "   `conclusion-machine.json` (the script's proposed conclusion).",
        "4. `conclusion-result.json` -- the human-confirmed license conclusion",
        "   (the deterministic view plus the person's decisions). **A person reviews this.**",
        "5. `assessment-result.json` -- the obligations and license compatibility.",
        "   **A person reviews this.**",
        "6. `report/` -- the distribution deliverables (attribution notices,",
        "   `LICENSES/`, SBOMs, and the recipient guide), built from the plan",
        "   a person approved first: `stages/report-plan.json` (where each piece",
        "   of the attribution comes from; **a person reviews this**), with",
        "   their choices in `overrides/report.json`. Start with",
        "   `report/README-for-recipients.md`. When you provide binaries, the",
        "   self-describing binary is in `supplied/` and what was embedded in",
        "   it in `embedding-input/`; neither is under `report/`. The file",
        "   names inside are the same in every run's `report/`, whatever the",
        "   OSS: to hand this OSS's deliverables over together with other",
        "   OSS's, copy `report/` whole into a separate directory for each OSS.",
        "7. `verification-result.json` -- the final end-to-end checks. **A person",
        "   reviews this at the final sign-off.**",
        "8. `verdict-record.json` -- what the final gate decided, written",
        "   whether or not it was signed: the verdict, who decided, when, and",
        "   (when unsigned) the checks that held it, with their grounds.",
        "9. `attestation-record.json` -- the signed sign-off (who, when). Present",
        "   only when the verdict is `signed`, which the verdict record points at.",
        "",
        "## Which files a person reviews",
        "",
        "The gate records a person confirms are "
        + ", ".join(f"`{r}`" for r in REVIEWED)
        + ". The rest are produced automatically and carried to those gates.",
        "",
        "## Provenance",
        "",
        "`materials/` holds the actual source: `upstream/` (the author's source),",
        "`build-generated/` (produced during the build), `build-fetched/` (fetched",
        "during the build). `captured/` holds build files recovered after the",
        "build, keyed by content hash. `downloads/` holds the fetched transport",
        "archive, kept out of the scan tree and recorded in the source acquisition",
        "record.",
        "",
        "## What the orchestrator placed",
        "",
        "`checks/` holds the comparison reports the final gate rests on (the SPDX",
        "ids, the self-describing binary). `overrides/` holds the human decisions",
        "a stage re-applies on a re-run. Both are indexed like everything else,",
        "with `role: orchestrator-output` -- the orchestrator wrote them, so",
        "unlike a stage output they did not pass a stage's declared hash and",
        "`finalize.py`.",
        "",
        "## What was shown to the person",
        "",
        "`screens/` holds what actually reached the screen: the approval gates,",
        "the narration when the run was explained, the obligation lists, and the",
        "screens that stopped the run. One file per screen (`role: hook-output`).",
        "In Claude Code with the plugin installed, the exit hook writes each one",
        "from what the harness handed it, not the model; work outside the run's",
        "own session can still change them (the plugin README, \"What the",
        "guardrails cannot stop\"). They are the LLM's own words, not a",
        "deterministic transform's output -- read them as what was said, and read",
        "`checks/` for what was checked about them.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="write_run_readme.py")
    ap.add_argument("--run", required=True, help="the run directory")
    ap.add_argument("--out", help="output path (default: <run-dir>/README.md)")
    args = ap.parse_args(argv)

    run = Path(args.run)
    manifest = run / "manifest.json"
    if not manifest.is_file():
        print(f"write_run_readme: no manifest at {manifest}", file=sys.stderr)
        return 2
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    r = doc.get("run", {})
    pkg = r.get("package", {})
    # The verdict record is absent until the final gate is decided, and that
    # absence is one of the three states this guide reports.
    record = run / "verdict-record.json"
    verdict_doc = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else None
    text = render(r.get("coordinate", "(unknown)"),
                  pkg.get("name", ""), pkg.get("version", ""),
                  verdict_doc, doc.get("ledger", []))

    out = Path(args.out) if args.out else run / "README.md"
    out.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
