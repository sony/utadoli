#!/bin/sh
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

# Run the scope's build steps, in order, inside the build container.
#
# `containers/run.sh --build` starts the build container with this script as its
# command. The steps are the ones a person confirmed at
# stage 1 scope, written one per file by `run_traced_build.py prepare` under
# <recipe>/steps/ -- names zero-padded so the glob below orders them. Each step
# runs in a shell of its own, so a `cd` in one step does not carry into the
# next.
#
# Two outputs, kept apart. What the build prints -- its
# stdout and stderr -- goes to this script's stdout, which run.sh writes to the
# build log: the build is upstream's configure and Makefile, so that text is
# upstream's, and the one reading run.sh's own output is an LLM with tools. The
# step lines and the failing status go to this script's stderr, which run.sh
# passes on: they are the person's words, not upstream's. A step cannot write to
# that stderr, because each step's own stderr is pointed at stdout before it
# starts and nothing else holds the original.
#
# Usage: build-steps.sh <recipe-dir>
# Exit: 0 when every step exited 0; otherwise the first failing step's status.
set -u

recipe="${1:?build-steps.sh: no recipe directory}"
for step_file in "$recipe"/steps/*; do
  [ -f "$step_file" ] || continue
  step=$(cat "$step_file")
  printf 'run_traced_build: $ %s\n' "$step" >&2
  sh -c "$step" 2>&1
  status=$?
  if [ "$status" -ne 0 ]; then
    printf 'run_traced_build: step failed (exit %s): %s\n' "$status" "$step" >&2
    exit "$status"
  fi
done
exit 0
