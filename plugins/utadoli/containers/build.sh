#!/bin/sh
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

# Build the toolchain image (gcc + ESSTRA + ScanCode) from containers/Dockerfile.
# Fetches only from public sources (containers/README.md, 'Building the image').
#
# Whoever runs the pipeline builds the image with this, once:
#   sh containers/build.sh
# or lets environment preparation do it:
#   python3 skills/utadoli/scripts/preflight.py --build
# preflight.py then compares the versions the image recorded with the pin. A
# build needs the network (Docker Hub, snapshot.ubuntu.com, PyPI, GitHub); behind
# a proxy, configure it for docker build (containers/README.md).
#
# PLATFORM picks the CPU architecture to build for (e.g. PLATFORM=linux/amd64).
# Unset means this host's own. The pin names the platform the versions were
# recorded on, so on a host of another architecture set PLATFORM to that one: the
# build then goes through an emulation layer, which works and is slower.
# preflight.py records the host's platform, the image's, and whether one emulates
# the other, so the run can say afterwards what it ran on.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
PIN="$HERE/image-pin.txt"
# The tag comes from the pin, so the image is built under the name
# preflight.py and run.sh look up.
IMAGE="${IMAGE:-$(sed -n 's/^image //p' "$PIN")}"
[ -n "$IMAGE" ] || { echo "build.sh: no image line in $PIN" >&2; exit 2; }
PLATFORM="${PLATFORM:-}"

# The build arguments come from the pin too (its `arg NAME VALUE` lines), so the
# recipe and the check read one declaration. The Dockerfile gives them no
# defaults, so a missing one stops the build rather than building something else.
set --
for name in UBUNTU_BASE APT_SNAPSHOT ESSTRA_REF; do
  value=$(sed -n "s/^arg $name //p" "$PIN")
  [ -n "$value" ] || { echo "build.sh: no 'arg $name' line in $PIN" >&2; exit 2; }
  set -- "$@" --build-arg "$name=$value"
done

if [ -n "$PLATFORM" ]; then
  echo "Building ${IMAGE} for ${PLATFORM} from ${HERE} ..."
  docker build --platform "$PLATFORM" "$@" -t "${IMAGE}" "${HERE}"
else
  echo "Building ${IMAGE} from ${HERE} (this host's platform) ..."
  docker build "$@" -t "${IMAGE}" "${HERE}"
fi

BUILT=$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "${IMAGE}")
echo
echo "Built ${IMAGE} for ${BUILT}. Environment preparation (preflight.py, run from"
echo "the workspace) compares the versions it recorded with the pin."
