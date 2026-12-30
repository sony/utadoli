#!/bin/sh
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

# Run a pipeline command inside the pinned toolchain image.
#
# The skill's scripts run against the container (not the host), so a run
# depends on the pinned image, not on what the host has installed. This thin wrapper is
# the one shipped way to do that: it mounts the working tree at its host path and
# the shipped set read-only, runs as the invoking user with a writable HOME and no
# capabilities, gives the network only to the scripts that fetch, selects the
# interpreter, and passes through the settings a run has to be able to say it ran
# under. CONFINE below says what the containers are denied.
#
# PLUGIN below is the plugin root -- the directory holding containers/, skills/
# and hooks/. In a prepared workspace it sits one level below the
# working tree; an installed plugin lives elsewhere entirely and names its own
# path. Either way, the working tree is where you stand when you call this --
# never something counted off this script's own location. When the
# set sits outside the tree, both are mounted.
#
# Usage:
#   $PLUGIN/containers/run.sh [--venv helper|scancode|system] -- <command> [args...]
#   $PLUGIN/containers/run.sh --build <staging>/tmp/trace-build
#
# Examples:
#   ORCH=$PLUGIN/skills/utadoli
#   $PLUGIN/containers/run.sh -- python3 $ORCH/scripts/manifest.py status --run <run-dir>
#   $PLUGIN/containers/run.sh --venv scancode -- scancode --version
#   $PLUGIN/containers/run.sh --venv helper  -- python3 \
#     $ORCH/scripts/validate.py --schema <name> <file>
#
# --venv selects which interpreter is on PATH:
#   helper   (default) /opt/helper-venv (jsonschema, spdx-tools, cyclonedx,
#            PyYAML, esstra). It is made from the image's python3, so a script
#            that needs only the standard library runs the same under it
#   system   the image's system python3, with nothing added; only when asked
#   scancode /opt/scancode-venv (ScanCode + license_expression)
#
# Why helper is the default: a script's need for PyYAML can sit in a branch
# it takes only for some inputs (a wording file, a scope declaration), so a
# label "stdlib only" on a script is not something a caller can choose an
# interpreter by. Under a system default, a bare `esstra`,
# check_run_consistency.py and order_gate_items.py each stop on "No module
# named 'yaml'".
#
# --build runs stage 4 trace's build steps in a container of their own, apart
# from every other script of the run. It takes the directory
# `run_traced_build.py prepare` wrote and no command; see the section at --build
# below for what that container is handed and what it is not.
#
# preflight.py is NOT run through this wrapper: it runs on the host and calls the
# container itself (it only needs docker on PATH).
#
# Override the image with IMAGE=... (default: the tag in containers/image-pin.txt).
# Whatever the tag, the image it points at has to be the one preflight.py checked
# for this working tree, whose ID it left in .work/toolchain-image: this wrapper
# reads the tag's ID, compares it with that record and starts the container by
# that ID, never by the tag.
# PLATFORM=... passes docker the same platform the image was built for, so an
# image of another architecture is named rather than silently emulated. Unset
# means whatever the image itself carries, which is right for a locally built
# image (it holds one architecture only). Set it where several are available.
#
# Exit codes. What runs in the container exits with its own code, which this
# wrapper passes through, and three are this wrapper's own:
#
#   2   the call is wrong -- an unknown option, no command, a command that is not
#       the set's own, or --build on a directory prepare did not write. Or a
#       set script fell over before it changed anything (containers/entry.py).
#       The caller corrects the call; nothing about the run has stopped.
#   69  this wrapper refused for a reason of the machine it runs on -- where the
#       shell stands, the pin, the record of the checked image, or the image
#       itself (missing, or not the one checked). BSD sysexits.h EX_UNAVAILABLE.
#       The run stops, and the cause is the environment.
#   70  a set script ended in an exception it did not catch and the call cannot
#       simply be made again (containers/entry.py says when), or the names check of --build could not run.
#       sysexits.h EX_SOFTWARE. The run stops, and the cause is the tool's
#       output.
#
# 69 and 70 are apart from every code a set script chooses, so the
# caller never reads a tool that fell over, or a wrapper that refused, as a
# check's findings (1) or refusal (3).
set -eu

ENVIRONMENT=69
SOFTWARE=70

PLATFORM="${PLATFORM:-}"
VENV=helper
BUILD=""

while [ $# -gt 0 ]; do
  case "$1" in
    --venv) VENV="${2:?--venv needs a value}"; shift 2 ;;
    --build) BUILD="${2:?--build needs the directory prepare wrote}"; shift 2 ;;
    --) shift; break ;;
    -*) echo "run.sh: unknown option: $1" >&2; exit 2 ;;
    *) break ;;
  esac
done
if [ -n "$BUILD" ]; then
  [ $# -eq 0 ] || { echo "run.sh: --build takes no command -- the steps are"\
                         "the ones prepare wrote" >&2; exit 2; }
else
  [ $# -gt 0 ] || { echo "run.sh: no command (use: run.sh [--venv V] -- cmd...)" >&2; exit 2; }
fi

case "$VENV" in
  system)   VENV_BIN="" ;;
  helper)   VENV_BIN="/opt/helper-venv/bin" ;;
  scancode) VENV_BIN="/opt/scancode-venv/bin" ;;
  *) echo "run.sh: --venv must be helper|scancode|system" >&2; exit 2 ;;
esac

# Mount the working tree at its host path so paths in the run match host and
# container. The working tree is where the caller stands: the run
# data (.work/) belongs to it, and every path in section 1 of the orchestrator
# is relative to it. It is not counted off this script's location, because the
# shipped set sits at different depths in a repository and in a prepared
# workspace, and an installed plugin sits outside the tree entirely.
TREE=$(pwd -P)

# The shipped set's own root, one level up from containers/. Counting levels is
# safe here: this one stays inside the set, whose layout is the same wherever
# the set sits.
PLUGIN=$(cd "$(dirname "$0")/.." && pwd -P)

# End with one of this wrapper's own codes (69, 70), writing it first to the
# working tree's record of failed calls, .work/failed-calls.jsonl: the exit code
# the caller reads is run.sh's only when run.sh was called alone, and the line
# holds however the call was joined (skills/utadoli/scripts/failed_call_lines.py
# says what a line holds). On the host, like the hooks. Without python3 here, or
# in a place with no .work/, no line is written and the ending is the same. The
# three refusals of where the shell stands below do not write: the place they
# stand in is not the run's tree.
end_with() {
  python3 -I "$PLUGIN/skills/utadoli/scripts/failed_call_lines.py" append \
    --tool "$PLUGIN/containers/run.sh" --exit "$1" >/dev/null 2>&1 || :
  exit "$1"
}

# Three places the working tree must not be. Mounting them would hand the run
# the whole filesystem, the whole home directory (and with it every repository
# the person keeps there), or the shipped set itself -- and run data written
# inside the set would break the one directory that ships.
case "$TREE" in
  /) echo "run.sh: refusing to mount / -- stand in the working tree" >&2
     exit $ENVIRONMENT ;;
  "${HOME:-/nonexistent}")
     echo "run.sh: refusing to mount the home directory -- stand in the working"\
          "tree that holds .work/" >&2
     exit $ENVIRONMENT ;;
  "$PLUGIN"|"$PLUGIN"/*)
     echo "run.sh: standing inside the shipped set ($PLUGIN) -- stand in the"\
          "working tree that holds it" >&2
     exit $ENVIRONMENT ;;
esac

# What the toolchain container runs. The working tree is
# mounted writable, so whatever runs in here can write what the run keeps -- the
# manifest, the stage results, checks/, overrides/. That is safe only while what
# runs is the set's own code: one of the set's scripts (`python3 <script>`, the
# script found at its real path under skills/*/scripts/ of this set), the
# scanner, or `esstra show`. Anything else -- a script written into the run, an
# inline program, a shell, `rm` -- is refused here, before a container starts.
# The entry hook judges the same in Claude Code; this holds where no hook runs.
# Writing a record into a binary is the embedding script's, which calls esstra
# itself inside the container, on a copy.
if [ -z "$BUILD" ]; then
  not_ours() {
    echo "run.sh: refusing to run \`$*\` in the toolchain container -- it runs"\
         "the set's own scripts (python3 <set>/skills/*/scripts/*.py), scancode"\
         "and \`esstra show\`" >&2
    exit 2
  }
  case "$(basename "$1")" in
    python|python3|python3.[0-9]*)
      [ $# -ge 2 ] && [ -f "$2" ] || not_ours "$@"
      case "$2" in *.py) ;; *) not_ours "$@" ;; esac
      SDIR=$(cd "$(dirname "$2")" && pwd -P) || not_ours "$@"
      [ "$(basename "$SDIR")" = scripts ] \
        && [ "$(dirname "$(dirname "$SDIR")")" = "$PLUGIN/skills" ] \
        && [ ! -L "$2" ] || not_ours "$@"
      # Hand the container the path just checked. Only the set's real path is
      # mounted, so a path that reaches the set through a symlink outside it
      # would not be found inside (a development tree that links the set in).
      RUNNER=$1 SCRIPT=$SDIR/$(basename "$2")
      shift 2
      set -- "$RUNNER" "$SCRIPT" "$@" ;;
    scancode) ;;
    esstra)
      case "${2:-}" in
        show|--version|--help|-h) ;;
        *) not_ours "$@" ;;
      esac ;;
    *) not_ours "$@" ;;
  esac
fi

# The tag, from the one file that declares the image: exactly one
# image line, the way preflight.py and build.sh read it.
PIN_FILE="$PLUGIN/containers/image-pin.txt"
if [ ! -r "$PIN_FILE" ] || [ "$(grep -c '^image ' "$PIN_FILE")" != 1 ] \
   || ! PIN_IMAGE=$(sed -n 's/^image //p' "$PIN_FILE") || [ -z "$PIN_IMAGE" ]; then
  echo "run.sh: the pin in $PIN_FILE has no single image line -- stopping" >&2
  end_with $ENVIRONMENT
fi

# The image preflight.py checked against the pinned versions for this working
# tree. Every image built from the recipe carries those versions, but
# a run does not change images half way, so what counts here is that one ID.
# Read the ID the tag points at now, and start the container by that ID: a tag
# can be moved after preflight.py (a rebuild), and a container started by the tag
# would then run an image no record mentions.
RECORD="$TREE/.work/toolchain-image"
CHECKED=$(sed -n 1p "$RECORD" 2>/dev/null) || CHECKED=""
if ! printf '%s\n' "$CHECKED" | grep -Eqx 'sha256:[0-9a-f]{64}'; then
  echo "run.sh: no image has been checked for this working tree ($RECORD is"\
       "missing or unreadable) -- run preflight.py first" >&2
  end_with $ENVIRONMENT
fi
IMAGE="${IMAGE:-$PIN_IMAGE}"
IMAGE_ID=$(docker image inspect --format '{{.Id}}' "$IMAGE" 2>/dev/null) || IMAGE_ID=""
case "$IMAGE_ID" in
  "$CHECKED") ;;
  "") echo "run.sh: docker holds no image $IMAGE -- preflight.py says how to build"\
           "it" >&2
      end_with $ENVIRONMENT ;;
  *)  echo "run.sh: $IMAGE is $IMAGE_ID, not $CHECKED, the image preflight.py"\
           "checked for this working tree -- stopping before anything runs on an"\
           "image the run did not check. Put that image back"\
           "under the tag, or start a new run in a new working tree." >&2
      end_with $ENVIRONMENT ;;
esac

# What both containers are denied (OWASP Docker Security Cheat Sheet RULE #3 and
# #4): every capability, and gaining privileges through the image's setuid
# programs (such as su, mount and passwd). Kept in one place:
# the build container below and the toolchain container at the end both take
# these words.
CONFINE="--cap-drop ALL --security-opt no-new-privileges"

# --build: stage 4 trace's build steps, in a container of their own.
# The steps are what a person confirmed and the build is upstream's own scripts;
# neither says what it will do, so the container is handed the work area and
# nothing else of the run:
#
#   the work area <run>/build/, at its own path   writable -- the build's
#                                                  place (Debian Policy §4.9)
#   <trace-build>/recipe/ at /trace/recipe          read-only -- the steps, the
#                                                  env file, the ESSTRA wrappers
#   this directory's build-steps.sh               read-only -- what runs them
#   /tmp and /var/tmp, in memory                  writable, gone afterwards --
#                                                  the temporary places §4.9
#                                                  lets a build write (TMPDIR
#                                                  is not set, so it is /tmp)
#   /dev/shm, docker's own (64 MB, in memory)     writable, gone afterwards
#
# and, past CONFINE: no network, a read-only root, and limits on memory, on the
# number of processes and on time. A build that needs to fetch therefore fails.
# The limits are these, and only here:
BUILD_TIMEOUT=7200     # seconds; past it, timeout stops the steps (exit 124,
                       # or 137 when they ignore the stop for 30 seconds)
BUILD_MEMORY=8g
BUILD_PIDS=4096
BUILD_TMP_SIZE=2g      # each of /tmp and /var/tmp
RECIPE_MOUNT=/trace/recipe   # the same value is in run_traced_build.py
#
# What the build prints goes to <trace-build>/build.log, not to this script's
# output: it is upstream's text. The step lines and a
# failing step come through. The exit status goes to <trace-build>/status for
# `run_traced_build.py observe`, and this exits 0 once it has recorded one --
# a failed build is a result to record, not a reason to skip the observation --
# unless a name the build left stops the run (exit 4, below).
if [ -n "$BUILD" ]; then
  refuse() { echo "run.sh: --build $BUILD: $1" >&2; exit 2; }
  TRACE_BUILD=$(cd "$BUILD" 2>/dev/null && pwd -P) || refuse "no such directory"
  case "$TRACE_BUILD" in
    "$TREE"/*) ;;
    *) refuse "not inside the working tree $TREE" ;;
  esac
  [ -d "$TRACE_BUILD/recipe" ] && [ -r "$TRACE_BUILD/work-area" ] \
    && [ -r "$TRACE_BUILD/build-dir" ] && [ -r "$TRACE_BUILD/run-dir" ] \
    || refuse "not what run_traced_build.py prepare writes -- run prepare first"
  [ ! -e "$TRACE_BUILD/status" ] \
    || refuse "the build already ran here -- run prepare again for a fresh one"
  WORK=$(sed -n 1p "$TRACE_BUILD/work-area")
  BUILD_DIR=$(sed -n 1p "$TRACE_BUILD/build-dir")
  # The paths are mounted as written, so each has to be the real one: a symlink
  # anywhere along it would hand docker some other place.
  [ -d "$WORK" ] && [ "$(cd "$WORK" && pwd -P)" = "$WORK" ] \
    || refuse "the work area $WORK is not a directory at its real path"
  [ -d "$BUILD_DIR" ] && [ "$(cd "$BUILD_DIR" && pwd -P)" = "$BUILD_DIR" ] \
    || refuse "the build directory $BUILD_DIR is not a directory at its real path"
  case "$WORK" in
    "$TREE"/*) ;;
    *) refuse "the work area $WORK is not inside the working tree" ;;
  esac
  case "$BUILD_DIR" in
    "$WORK"/*) ;;
    *) refuse "the build directory $BUILD_DIR is not inside the work area" ;;
  esac
  # Nothing the run keeps may sit below the work area, or the build could write it.
  case "$PLUGIN/" in "$WORK"/*) refuse "the shipped set is inside the work area" ;; esac
  case "$TRACE_BUILD/" in "$WORK"/*) refuse "the recipe is inside the work area" ;; esac

  # From here until the names are checked, the work area holds names nobody
  # has checked. This call can be moved to the background while it runs --
  # past Bash's time limit, by the person, or after a time Claude Code sets
  # when it is set to move tasks on its own -- and then returns while the build
  # goes on, so an `ls` of the work area in the meantime would print them.
  # A marker says so: one file under the tree's .work/unchecked-names/,
  # named by this shell's process number and holding the work area's path
  # (upstream_places.UNCHECKED_NAMES holds the same place). The entry hook
  # stops listing the work area while it is there, and takes a marker whose
  # process is gone for one left behind, the way a daemon's pid file is
  # read. It is taken away on every way out of this script, the stop on a
  # name included, after the work area is removed.
  UNCHECKED="$TREE/.work/unchecked-names"
  MARK="$UNCHECKED/$$"
  mkdir -p "$UNCHECKED" && printf '%s\n' "$WORK" > "$MARK" \
    || { echo "run.sh: cannot mark the build in $UNCHECKED -- stopping"\
              "before it starts" >&2; end_with $ENVIRONMENT; }
  trap 'rm -f "$MARK"' EXIT
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM

  status=0
  # shellcheck disable=SC2086  # CONFINE is words, on purpose
  docker run --rm --init $CONFINE \
    ${PLATFORM:+--platform "$PLATFORM"} \
    --network none \
    --read-only \
    --tmpfs "/tmp:rw,exec,nosuid,nodev,size=$BUILD_TMP_SIZE" \
    --tmpfs "/var/tmp:rw,exec,nosuid,nodev,size=$BUILD_TMP_SIZE" \
    --memory "$BUILD_MEMORY" \
    --pids-limit "$BUILD_PIDS" \
    -u "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    --env-file "$TRACE_BUILD/recipe/env" \
    -v "$WORK:$WORK" \
    -v "$TRACE_BUILD/recipe:$RECIPE_MOUNT:ro" \
    -v "$PLUGIN/containers/build-steps.sh:/trace/build-steps.sh:ro" \
    -w "$BUILD_DIR" \
    "$IMAGE_ID" \
    timeout --kill-after=30 "$BUILD_TIMEOUT" sh /trace/build-steps.sh "$RECIPE_MOUNT" \
    > "$TRACE_BUILD/build.log" || status=$?
  echo "$status" > "$TRACE_BUILD/status"
  case "$status" in
    124) echo "run.sh: the build ran past $BUILD_TIMEOUT seconds and was stopped" >&2 ;;
    137) echo "run.sh: the build was killed -- past the memory limit"\
              "($BUILD_MEMORY), or past the time limit after ignoring the stop" >&2 ;;
  esac
  # The names the build chose are checked here, in the call that ran it: once
  # this returns, every name in the work area is one `ls` away from a model. A name that reads like an instruction, or an
  # agent's instruction file such as CLAUDE.md, stops the run, and the work area
  # goes with it; check_names.py keeps the names for the person's screen in a
  # place no role reads, and prints counts. On the host, like the hooks.
  RUN_DIR=$(sed -n 1p "$TRACE_BUILD/run-dir")
  names=0
  python3 -I "$PLUGIN/skills/utadoli/scripts/check_names.py" \
    tree --run "$RUN_DIR" --root "$WORK" --stage trace || names=$?
  case "$names" in
    0) ;;
    4) rm -rf "$WORK"
       echo "run.sh: the work area is removed; the run stops here" >&2
       exit 4 ;;
    *) rm -rf "$WORK"
       echo "run.sh: the build's names could not be checked, so the work area"\
            "is removed -- fail closed" >&2
       end_with $SOFTWARE ;;
  esac
  echo "run.sh: the build exited $status -- its own output is in"\
       "$TRACE_BUILD/build.log; next: run_traced_build.py observe"
  exit 0
fi

# The settings directory's claudeMdExcludes, read here on the host because the
# container is not handed the settings directory: it says
# which instruction documents the session was set to skip, and the tools that
# record it run in the container. It is read afresh on every call and the
# variable is cleared first, so a value inherited from the caller never stands in
# for the reading. Without python3 on the host, or without the setting, nothing is
# passed and the run records none.
unset UTADOLI_CLAUDE_MD_EXCLUDES
EXCLUDES=$(python3 "$PLUGIN/skills/utadoli/scripts/effort.py" \
  claude-md-excludes 2>/dev/null) || EXCLUDES=""
if [ -n "$EXCLUDES" ]; then
  UTADOLI_CLAUDE_MD_EXCLUDES=$EXCLUDES
  export UTADOLI_CLAUDE_MD_EXCLUDES
fi

# Base PATH inside the image; prepend the chosen venv bin when set.
BASE_PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
RUN_PATH="${VENV_BIN:+$VENV_BIN:}$BASE_PATH"

# The toolchain container is confined too, in three ways:
#
#   the shipped set     mounted read-only, so nothing running in here -- a
#                       script misled by upstream text, or upstream's own -- can
#                       rewrite the checks, gates and hooks the run relies on
#   the network         given only to the five scripts that fetch, named below;
#                       every other command runs with none
#   credentials         none: docker hands the container only the variables
#                       named at `set --` below, and neither the home directory,
#                       the settings directory nor the docker socket is mounted
#
# The network is decided here, from the command, and never by an option the
# caller passes: what may fetch is a property of the shipped set, not something
# a run can ask for. A fetcher counts only when the interpreter runs it directly
# (`python3 <script>`, no options before it) from this set's own copy. The
# script's directory is resolved to its real path first, so a script elsewhere
# with the same name, or a link to a fetcher placed elsewhere, runs without the
# network. A fetcher inside the set replaced by a link is not looked for: whoever
# can do that can as well rewrite the script itself, from the host.
FETCHERS="skills/utadoli/scripts/fetch_osloc_obligations.py
skills/utadoli/scripts/fetch_osadl_compatibility.py
skills/utadoli/scripts/fetch_spdx_license_ids.py
skills/utadoli/scripts/fetch_spdx_license_templates.py
skills/utadoli-source/scripts/fetch_source.py"
NETWORK=none
case "$(basename "$1")" in
  python|python3|python3.[0-9]*)
    if [ $# -ge 2 ] && [ -f "$2" ]; then
      SCRIPT="$(cd "$(dirname "$2")" && pwd -P)/$(basename "$2")"
      for f in $FETCHERS; do
        [ "$SCRIPT" = "$PLUGIN/$f" ] && NETWORK=fetch
      done
    fi
    # Every set script goes in through one entry, which turns an exception the
    # script did not catch into exit 2 or 70 and passes every other exit through
    # (containers/entry.py says why). Put in front of the script here, after
    # the network was decided from the script itself.
    RUNNER=$1
    shift
    set -- "$RUNNER" "$PLUGIN/containers/entry.py" "$@" ;;
esac

# Assemble docker's arguments before exec, so an unset PLATFORM contributes no
# argument at all -- a quoted empty string would be one, and docker would refuse.
#
# CLAUDECODE, CLAUDE_EFFORT, CLAUDE_CONFIG_DIR, CLAUDE_CODE_DISABLE_CLAUDE_MDS and the
# claudeMdExcludes reading above are named with no value, which passes the host's setting through when it is set and passes
# nothing at all when it is not -- so a runtime that does not expose one stays
# exactly as it was. They have to
# travel because the tools that record what a run was carried under
# (`manifest.py set-operator`, and `preconditions` before every stage) run in here
# rather than on the host, and docker hands nothing through
# unless it is named: without these lines the setting falls back to what the
# person said -- the one thing the reading exists to check -- a run in Claude Code
# whose effort is not exposed reads as one carried in another agent, and every run looks
# as though it had been carried under the runtime's default settings. It does not
# widen what the container reproduces -- the image pin fixes the toolchain's
# versions and behaviour, and neither of those moves because a run can name its own
# conditions.
#
# UTADOLI_USER_HOME carries the invoking user's home directory, resolved, because
# HOME inside is /tmp. Stage 10 verification's builder-paths check looks for that home in
# what goes to the recipient (it carries the user's name); reading HOME in here
# it would look for /tmp/ instead, pass a file that names the real home and stop
# one that merely names /tmp/. Empty when the host's HOME is unset or not a
# directory, which the check reads as "the home is not known".
USER_HOME=""
if [ -n "${HOME:-}" ] && [ -d "$HOME" ]; then
  USER_HOME=$(cd "$HOME" && pwd -P)
fi
set -- \
  -u "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -e "UTADOLI_USER_HOME=$USER_HOME" \
  -e "PATH=$RUN_PATH" \
  -e CLAUDECODE \
  -e CLAUDE_EFFORT \
  -e CLAUDE_CONFIG_DIR \
  -e CLAUDE_CODE_DISABLE_CLAUDE_MDS \
  -e UTADOLI_CLAUDE_MD_EXCLUDES \
  -v "$TREE:$TREE" \
  -v "$PLUGIN:$PLUGIN:ro" \
  -v "$RECORD:$RECORD:ro" \
  -w "$TREE" \
  "$IMAGE_ID" \
  "$@"
# The record of the checked image (.work/toolchain-image) is laid over the
# tree's mount read-only as well: this script trusts it to say which image the
# run checked, so nothing running in the container may rewrite it. preflight.py
# writes it, on the host.
#
# The set is mounted on its own, read-only, wherever it lives. Outside the tree
# (an installed plugin) that is the only way the container sees it. Inside the
# tree (a prepared workspace) the tree's mount already covers it, writable, and
# this second mount lays a read-only one over that part; docker mounts the
# shorter path first, so the order of the two -v does not matter.
if [ "$NETWORK" = none ]; then
  set -- --network none "$@"
fi
if [ -n "$PLATFORM" ]; then
  set -- --platform "$PLATFORM" "$@"
fi

# shellcheck disable=SC2086  # CONFINE is words, on purpose
exec docker run --rm $CONFINE "$@"
