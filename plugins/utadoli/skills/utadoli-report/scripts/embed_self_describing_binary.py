#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""report (stage 9): embed the embedding input into an instrumented binary.

Produces the self-describing binary: copies the ESSTRA-instrumented binary
that trace preserved for this unit (`instrumented-binaries/<unit>/<basename>`,
trace-result's `preserved_binary`) into `supplied/`, the place for the bytes
that are provided, and runs
`esstra update <copy> -i <embedding-input>` on it, so the copy carries the
per-file *concluded* licenses (elected side) next to the scanner detections
inside its `.esstra` section. The report and trace skills' SKILL.md say
what to embed and what was preserved. The embedded field is chosen by whether the value is concluded or
detected, and a file is matched on the strongest hash both sides carry.

  embed_self_describing_binary.py --embedding-input embedding-input/<unit>.spdx \
      --binary instrumented-binaries/<unit>/<basename> \
      --expected-content-hash sha256:<hex> --unit <unit> --out-dir OUT_DIR

Writes OUT_DIR/supplied/<unit>/<binary basename>. OUT_DIR is the run's staging
root (`<run>/.staging`), not `report/`: the self-describing binary is the
provided bytes themselves, not a document that accompanies them, so it lands at
`<run>/supplied/` beside `report/` (run-and-manifest.md, Run directory layout).
The original
binary is never touched; the copy is embedded in place. report does not decide
values: whether to embed at all (an instrumented binary was preserved, the
scope provides binaries, no policy switch stops it) and which
preserved binary pairs with which unit are the orchestrator's inputs, passed as
values (from trace-result's `preserved_binary`). report never builds; if the
preserved binary is absent, the orchestrator re-runs trace to reproduce it
(stage 9 stays no-build).

Before embedding, the preserved binary is re-hashed and checked against
`--expected-content-hash` (trace-result's `preserved_binary.content_hash`) --
the same "re-hash the input, mismatch = fail closed" discipline every stage
applies to its inputs, here proving the preserved binary is the one trace
recorded.

The embedding itself is ESSTRA's: this script shells out to the `esstra` utility
on PATH (the pinned toolchain container). Everything fails closed: a missing
input, a preserved binary whose hash does not match, an existing target
(write-once; never overwrite), a non-zero `esstra update` exit (the partial copy
is removed), or a copy that did not change (an update that silently wrote
nothing would otherwise pass as a deliverable).

Determinism: `esstra update` rewrites only the `.esstra` section content
(YAML, no timestamps), so the same binary + the same embedding input give the
same bytes. Standard library only (runs with the container python3).
"""
import argparse
import filecmp
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path


def fail(message):
    sys.exit(f"embed_self_describing_binary: {message} -- fail closed")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--embedding-input", required=True,
                    help="embedding-input/<unit>.spdx (transform_report_embedding.py output)")
    ap.add_argument("--binary", required=True,
                    help="the preserved instrumented binary "
                         "(instrumented-binaries/<unit>/<basename>, trace-result's preserved_binary)")
    ap.add_argument("--expected-content-hash", required=True,
                    help="sha256:<hex> the preserved binary must hash to "
                         "(trace-result's preserved_binary.content_hash); mismatch fails closed")
    ap.add_argument("--unit", required=True, help="distribution unit name (directory key)")
    ap.add_argument("--out-dir", required=True,
                    help="the run's staging root (gets supplied/<unit>/<basename>; "
                         "not report/, since the binary is the provided bytes, "
                         "not a document beside them)")
    args = ap.parse_args()

    spdx = Path(args.embedding_input)
    binary = Path(args.binary)
    if not spdx.is_file():
        fail(f"embedding input {spdx} is not a file")
    if not binary.is_file():
        fail(f"instrumented binary {binary} is not a file")
    if not args.unit or "/" in args.unit or args.unit in (".", ".."):
        fail(f"unit name {args.unit!r} will not do as a directory name")

    # Re-hash the preserved binary and confirm it is the one trace recorded
    # (the input-verification discipline every stage applies; fail closed).
    algorithm, _, want = args.expected_content_hash.partition(":")
    if algorithm != "sha256" or not want:
        fail(f"--expected-content-hash {args.expected_content_hash!r} is not a sha256:<hex>")
    actual = hashlib.sha256(binary.read_bytes()).hexdigest()
    if actual != want:
        fail(f"preserved binary {binary} hashes sha256:{actual}, expected "
             f"{args.expected_content_hash} (not the binary trace recorded)")
    esstra = shutil.which("esstra")
    if esstra is None:
        fail("no `esstra` on PATH (run inside the pinned toolchain container)")

    target_dir = Path(args.out_dir) / "supplied" / args.unit
    target = target_dir / binary.name
    if target.exists():
        fail(f"target {target} already exists (write-once; never overwrite)")
    target_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(binary, target)
    proc = subprocess.run(
        [esstra, "update", str(target), "-i", str(spdx)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    if proc.returncode != 0:
        target.unlink(missing_ok=True)
        fail(f"esstra update exited {proc.returncode}:\n{proc.stdout}")
    if filecmp.cmp(binary, target, shallow=False):
        target.unlink(missing_ok=True)
        fail("esstra update left the copy byte-identical to the input "
             "(nothing was embedded)")
    print(target)


if __name__ == "__main__":
    main()
