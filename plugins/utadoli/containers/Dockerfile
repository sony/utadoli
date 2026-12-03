# check=skip=InvalidDefaultArgInFrom
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

#
# Isolated toolchain image for the utadoli pipeline.
#
# (The directive above silences one build check on purpose: UBUNTU_BASE has no
# default, so that a build without the pin's value stops instead of building on
# some other base.)
#
# It contains ONLY the public toolchain (gcc + ESSTRA + ScanCode) plus what the
# pipeline itself needs: no personal config, no in-house servers, no other
# skills, so a run depends on nothing this recipe does not install.
#
# Whoever runs the pipeline builds this image themselves. Every input
# is fixed, so two builds on two machines install the same versions of the same
# packages: the base image by digest, apt by a snapshot of the Ubuntu archive at
# one moment, the Python packages by hash, ESSTRA by release tag (and the commit
# it named is checked against the pin). What is fixed is the
# versions, not the bytes -- a build is not byte-for-byte reproducible -- so the
# image records the versions it ended up with, and preflight.py compares that
# record with the pin.
#
# The values of the three build arguments live in image-pin.txt, not here, so the
# recipe and the check cannot drift apart. build.sh reads them from the pin and
# passes them; the arguments have no defaults, and a build without them stops.
#
# Build:  containers/build.sh  (or skills/utadoli/scripts/preflight.py --build)
# Verify: skills/utadoli/scripts/preflight.py

ARG UBUNTU_BASE
FROM ${UBUNTU_BASE}
# A pipe in a RUN line fails when any command in it fails, not only the last one.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ARG UBUNTU_BASE
ARG APT_SNAPSHOT
ARG ESSTRA_REF

ENV DEBIAN_FRONTEND=noninteractive

# --- apt: every package from the archive as it stood at APT_SNAPSHOT ---
# The base image's sources are pointed at snapshot.ubuntu.com for that moment,
# for both the archive and the security pocket, and the build stops if any source
# still names the moving archive. The base image carries no CA certificates, so
# the first update and the ca-certificates install go without TLS peer checks;
# what they fetch is still checked the way apt always checks it, against the
# archive's signing key, which is what apt's security rests on (plain HTTP is the
# archive's default transport for the same reason). From then on TLS is checked
# too. ca-certificates itself comes from the snapshot, so the set does not depend
# on the day of the build.
# The base is the Ubuntu release ESSTRA is tested on, so its gcc is the one
# ESSTRA's tested environment names (ESSTRA's own documentation lists it).
RUN test -n "${UBUNTU_BASE}" && test -n "${APT_SNAPSHOT}" && test -n "${ESSTRA_REF}" \
    && sed -i -E "s#^URIs: http://(archive|security)\.ubuntu\.com/ubuntu/?\$#URIs: https://snapshot.ubuntu.com/ubuntu/${APT_SNAPSHOT}/#" \
         /etc/apt/sources.list.d/ubuntu.sources \
    && ! grep -E '^URIs:' /etc/apt/sources.list.d/ubuntu.sources | grep -vq "snapshot.ubuntu.com/ubuntu/${APT_SNAPSHOT}/" \
    && apt-get -o Acquire::https::Verify-Peer=false update \
    && apt-get -o Acquire::https::Verify-Peer=false install -y --no-install-recommends ca-certificates \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      build-essential \
      gcc-13-plugin-dev \
      git make ca-certificates curl \
      python3 python3-venv python3-pip \
      libgomp1 bzip2 xz-utils zlib1g libxml2 libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*

# --- ESSTRA: build core (GCC plugin) + link (ld plugin) + util, then install ---
# The core plugin's hash functions come from the WjCryptLib git submodule, so we
# clone recursively. Plugins install under
#   /usr/local/lib/gcc/<target triplet>/<gcc major version>/plugin/{esstracore.so,esstralink.so}
# and the `esstra` utility under /usr/local/bin/.
# ESSTRA_REF (image-pin.txt) is an ESSTRA release tag. A tag can move, so the pin also
# expects the commit it named then (expect esstra_commit), which the build
# records below. The submodule commit is the one that superproject commit names.
RUN git clone --recurse-submodules https://github.com/sony/esstra.git /opt/esstra \
    && git -C /opt/esstra checkout "${ESSTRA_REF}" \
    && git -C /opt/esstra submodule update --init --recursive \
    && make -C /opt/esstra \
    && make -C /opt/esstra install \
    && git -C /opt/esstra rev-parse HEAD > /opt/esstra-commit.txt

# --- Python packages, each venv from a lock file that pins every package by hash ---
# requirements-*.in name what is wanted (a stable ScanCode release, not a
# pre-release, and the helper libraries below); requirements-*.txt are the
# locks pip-tools compiles from them, with
# every transitive dependency and pip itself fixed by version and hash. pip
# installs with --require-hashes, so nothing outside the lock can come in.
COPY requirements-scancode.txt requirements-helper.txt /opt/toolchain-requirements/

# ScanCode Toolkit in its own venv (kept off the system python).
RUN python3 -m venv /opt/scancode-venv \
    && /opt/scancode-venv/bin/pip install --no-cache-dir --require-hashes \
         -r /opt/toolchain-requirements/requirements-scancode.txt
ENV PATH="/opt/scancode-venv/bin:${PATH}"
# Pre-build the license index so the first real scan is fast and deterministic.
# In ScanCode 32.x this is a separate console script, not a `scancode` flag.
RUN scancode-reindex-licenses

# The helper venv: jsonschema (+ referencing) for schema validation, PyYAML to
# read YAML instances (distribution-scope.yaml), spdx-tools to write the SPDX
# outputs (report stage: the embedding input and the SPDX 2.3 distribution
# SBOM), cyclonedx-python-lib to write the CycloneDX 1.6 distribution SBOM
# (utadoli writes both formats through these libraries rather than by hand;
# the [json-validation] extra brings the schema
# validator the transform runs fail-closed), requests for the source stage's
# fetch (fetch_source.py takes the archive and the
# evidence of where it ran in one process) and packageurl-python for
# PURL parsing. Kept off the system python (same
# discipline as ScanCode). The orchestrator runs validate.py and the
# SBOM-writing transforms with this interpreter:
#   /opt/helper-venv/bin/python <skill>/scripts/validate.py ...
#   /opt/helper-venv/bin/python <report skill>/scripts/transform_report_embedding.py ...
#   /opt/helper-venv/bin/python <report skill>/scripts/transform_report_sbom.py ...
RUN python3 -m venv /opt/helper-venv \
    && /opt/helper-venv/bin/pip install --no-cache-dir --require-hashes \
         -r /opt/toolchain-requirements/requirements-helper.txt

# --- record what the image ended up with (preflight.py compares it with the pin) ---
# The package lists are kept in the image, so a mismatch can be shown package by
# package (docker run --rm <image> cat /opt/toolchain-packages/debian.txt).
# Each *_packages value is the SHA-256 of its list: a version of any package in
# the set that differs changes it. The individual tool versions are recorded
# too, because the per-stage freshness keys read them by name.
RUN mkdir -p /opt/toolchain-packages \
    && dpkg-query -W -f='${Package} ${Version} ${Architecture}\n' | LC_ALL=C sort \
         > /opt/toolchain-packages/debian.txt \
    && /opt/scancode-venv/bin/pip freeze --all | LC_ALL=C sort > /opt/toolchain-packages/scancode-venv.txt \
    && /opt/helper-venv/bin/pip freeze --all | LC_ALL=C sort > /opt/toolchain-packages/helper-venv.txt \
    && v() { /opt/helper-venv/bin/python -c "from importlib.metadata import version; print(version('$1'))"; } \
    && { echo "ubuntu: 24.04"; \
      echo "platform: linux/$(dpkg --print-architecture)"; \
      echo "ubuntu_base: ${UBUNTU_BASE}"; \
      echo "apt_snapshot: ${APT_SNAPSHOT}"; \
      echo "debian_packages: sha256:$(sha256sum /opt/toolchain-packages/debian.txt | cut -d' ' -f1)"; \
      echo "scancode_packages: sha256:$(sha256sum /opt/toolchain-packages/scancode-venv.txt | cut -d' ' -f1)"; \
      echo "helper_packages: sha256:$(sha256sum /opt/toolchain-packages/helper-venv.txt | cut -d' ' -f1)"; \
      echo "gcc: $(gcc -dumpversion)"; \
      echo "esstra_commit: $(cat /opt/esstra-commit.txt)"; \
      echo "scancode: $(scancode --version 2>/dev/null | head -1)"; \
      echo "python: $(python3 --version)"; \
      echo "jsonschema: $(v jsonschema)"; \
      echo "referencing: $(v referencing)"; \
      echo "pyyaml: $(v PyYAML)"; \
      echo "spdx-tools: $(v spdx-tools)"; \
      echo "cyclonedx-python-lib: $(v cyclonedx-python-lib)"; \
      echo "requests: $(v requests)"; \
      echo "packageurl-python: $(v packageurl-python)"; \
    } > /opt/toolchain-versions.txt

WORKDIR /work
CMD ["/bin/bash"]
