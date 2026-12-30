<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# The tool image

This directory builds a single container image that holds the pipeline's
toolchain — a recent GCC, [ESSTRA](https://github.com/sony/esstra) (the
instrumented-build tracer), and [ScanCode Toolkit](https://github.com/aboutcode-org/scancode-toolkit)
(the license scanner) — and nothing else.

Every input of the build is pinned, so the image on your machine carries the
same tool versions as everyone else's, and a run's results do not depend on
what else is installed on your machine.

## Prerequisite: Docker

**Docker must be on your PATH.** `build.sh`, `run.sh` and the pipeline's
`preflight.py` all invoke `docker` directly; no other container runtime is wired
up, and there is no compatibility shim. Without it, `preflight.py` stops with
exit 2 (`docker not found on PATH`), right after its first three checks: that it
runs from the workspace, that the workspace is neither the home directory nor
`/`, and that `image-pin.txt` can be read.

## Building the image

**Whoever runs the pipeline builds the image, once, on their own machine.**

```sh
$ sh containers/build.sh
```

Or let environment preparation do it: `preflight.py --build` calls the same
script when the image is absent. Call it with `sh`, as `preflight.py --build`
does, so it runs even when its execute bit is missing.

The build fetches from four places, so it needs the network:

| What | From | Fixed by |
|---|---|---|
| The Ubuntu base image | Docker Hub | digest (`arg UBUNTU_BASE` in `image-pin.txt`) |
| Every Ubuntu package (gcc, Python, ...) | `snapshot.ubuntu.com`, the archive as it stood at one moment | that moment (`arg APT_SNAPSHOT`) |
| ScanCode Toolkit and the helper libraries, with every dependency | PyPI | version and hash (`requirements-*.txt`, installed with `--require-hashes`) |
| ESSTRA | GitHub (`sony/esstra`) | release tag (`arg ESSTRA_REF`), and the commit that tag named, checked after the build (`expect esstra_commit`) |

Behind a proxy, give Docker the proxy for builds (for example
`~/.docker/config.json`, `"proxies"`; Docker passes it to the build as the
standard `HTTP_PROXY`/`HTTPS_PROXY` arguments). The first apt step of the
build fetches without checking the TLS certificate, because the base image
has no CA certificates yet. Even so, apt checks what it fetches against the
Ubuntu archive's signing key, which is what its security rests on.

### How the image is checked

Two builds of the same recipe are not the same bytes, so the image ID differs
from machine to machine. What has to be the same everywhere is the versions
that decide a result, and those are fixed by the inputs above. The image
records what it ended up with in `/opt/toolchain-versions.txt` — the tool
versions, and a SHA-256 of each full package list it keeps in
`/opt/toolchain-packages/` (Debian packages, the ScanCode venv, the helper
venv). `preflight.py` compares that record with the `expect` lines of
`image-pin.txt` and stops with exit 3, naming each value that differs, when
one does not match.

Within one working tree, the image does not change. `preflight.py` keeps the
ID of the image that passed in `.work/toolchain-image`, and `run.sh` starts
nothing on an image with another ID. A tag can be moved during a run (a
rebuild), and a container started by the tag would then run an image the run
never checked. So `run.sh` starts every container by that ID, never by the
tag. It stops with exit 69 when the tag points at another image, when docker
holds no image under the tag, or when no image has been checked for the
working tree yet.

### When the versions change

The versions change only with a new release of the plugin, never during a run.
A release pins the newest stable release of each input (no release candidates)
as it stood when the release was tested, together with the SPDX License List
in `skills/utadoli/references/reference-data-pin.txt`. Where a Python package
is held below its newest release, `requirements-*.in` says why and when the
hold is to be lifted. The versions a result came from are part of what a
release promises.

### When something the build fetches is gone

The build depends on its four sources keeping what the pin names. If one
stops serving it — a base image digest removed from Docker Hub, the snapshot
service ending, a package withdrawn from PyPI — the image can no longer be
built from that pin. The way back is a new release of the plugin whose pin
names inputs that are still served; do not work around it by hand.

## CPU architecture

An image is built for one CPU architecture. Built here with nothing set, that is
this host's own. Running an image of a *different* architecture works — the
runtime puts an emulation layer underneath (qemu, Rosetta) — but it is not the
same execution as a native host, and it is slower.

Pick one explicitly with `PLATFORM`, which both scripts accept:

```sh
$ PLATFORM=linux/amd64 sh containers/build.sh
$ PLATFORM=linux/amd64 containers/run.sh -- <command>
```

`preflight.py` reports all three — the host's platform, the image's, and whether
one is emulating the other — and the run records them. Emulation is
reported, not refused, so a machine of the other architecture can still run the
pipeline: the pin fixes the versions in the image, its architecture among them
(`expect platform`), but not that the execution was native.
Because the pin names a platform, build for that one on a host of another
architecture: `preflight.py` names the platform when it is the one that differs.

## Verify the toolchain

```sh
$ docker run --rm utadoli:dev cat /opt/toolchain-versions.txt
```

That is the record `preflight.py` compares with the pin and copies into the run
manifest.

## Running a pipeline script

Run any pipeline script inside this image with the shipped wrapper:

```sh
$ containers/run.sh [--venv helper|scancode|system] -- <command> [args...]
```

It mounts the working tree -- the directory you are standing in, which is where
`.work/` belongs -- at its host path. It mounts the shipped set read-only
on its own (over the tree's mount when the set sits inside the tree). It refuses
to run from `/`, from the home directory or from inside the set. It runs as the
invoking user with `HOME=/tmp`, no capabilities and no new privileges. The
user's own home goes in as `UTADOLI_USER_HOME`, which stage 10 verification
looks for in what goes to the recipient. It puts
the chosen interpreter on `PATH`: `helper` = `/opt/helper-venv`, the default;
`system` = the image's python3 with nothing added, only when asked;
`scancode` = `/opt/scancode-venv`. The helper venv is made from the image's
python3, so a script that needs only the standard library runs the same under
it. A script whose need for PyYAML sits in a branch it takes only for some
inputs does not stop on a missing module either. The container
has no network unless the command is `python3` running, directly, one of the
`fetch_*` scripts of this set that `run.sh` lists (`FETCHERS`); no option
widens that list. It is handed none of the host's credentials: only the
variables `run.sh` names travel. This is how the
orchestrator runs `manifest.py`, the `fetch_*` helpers, the stage transforms, and
the scanner against the pinned toolchain. `preflight.py` is the
exception: it runs on the host and drives the container itself.

Each set script goes into the container through `entry.py`, which gives an
exception the script did not catch an ending of its own and passes every other
exit through. So the exit code tells these apart:

| Exit | What it means | Who acts |
|---|---|---|
| the script's own | what the script says it means, for example 1 = a check's findings | the caller reads it as the script documents it |
| 2 from `run.sh` | the call is wrong (an unknown option, no command, a command that is not the set's own) | the caller corrects the call |
| 2 from `entry.py` | a set script fell over (an exception it did not catch) before it changed anything in the working tree, for the first or second time in a row in this way. It was most likely handed a file that is not there yet, is empty or is cut short; the message names the file when it can be told | the caller runs the step that makes the file, or corrects the path, and makes the call again |
| 69 | `run.sh` refused for a reason of the machine: where you stand, the pin, the record of the checked image, or the image itself | the run stops; the cause is the environment |
| 70 | a set script fell over in any other case. It had already written something or started another program, or a file the run keeps is gone or changed, or a part of the tool is missing. It is also the ending where there is no `.work/`, and when a script fell over the same way for the third time in a row. Another cause is that the names check of `--build` could not run | the run stops; the cause is the tool |

69 and 70 are BSD `sysexits.h`'s `EX_UNAVAILABLE` and `EX_SOFTWARE`. Call
`run.sh` on its own, not joined to another command with `;`, `&&` or a pipe:
the exit code the caller then sees is the last command's, not `run.sh`'s.

Stage 4 trace's build steps are the other exception. They are upstream's build
started by a command a person confirmed, so they run in a container of their own:

```sh
$ containers/run.sh --build <run>/.staging/tmp/trace-build
```

takes the directory `run_traced_build.py prepare` wrote. It mounts only the
build's work area (writable), and the steps and compiler wrappers prepare wrote
and `build-steps.sh` (both read-only). It starts the container with no network,
no capabilities, no new privileges, a read-only root, and an in-memory `/tmp`
and `/var/tmp`. It also sets
limits on memory, processes and time (the values are at the top of that section
of `run.sh`). What the build prints goes to `build.log` in that directory, and
its exit status to `status`, for `run_traced_build.py observe`.

## Notes

- ESSTRA is built from source against the image's own GCC (the plugin must match
  the compiler's major version), with the `WjCryptLib` submodule for its hash
  functions.
- ScanCode lives in its own virtual environment and its license index is
  pre-built at image-build time.
