#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""trace (stage 4) outward-facing build: run the instrumented build, keep the record.

The stage's outward-facing half: copy the material into a build work
area, run the scope's build recipe under the ESSTRA-instrumented gcc, observe the
work area before and after, read the instrumentation record out of every build
output before the work area is torn down, recover the captured files, preserve the
provided binary, and write the two boundary records (``trace-diff.json`` and
``trace-records.json``). The deterministic half (``transform_trace.py``) then
assembles ``trace-result.json`` from those two and ``materials/`` alone.

The recipe itself does not run here. It is upstream's build
started by a command a person confirmed, and neither says what it will do, so it
runs in a container of its own that is handed the work area and nothing else of
the run, with no network, no capabilities and a read-only root
(``containers/run.sh --build``). This script is the two observations around it,
each its own command in the toolchain container:

  prepare   copy the material into a fresh work area, observe it, and write what
            the build container is given: the steps, one file each, the
            environment, and the compiler wrappers -- the build container mounts
            that directory read-only, so the recipe cannot change its own steps
            or the wrappers.
  observe   read the exit status ``run.sh --build`` recorded, observe the work
            area again, and do everything that needs the work area as the build
            left it.

Both read the scope, and ``observe`` stops if it changed in between: the record
would describe a build of steps that were not the ones run.

Why the raw record is copied out here, in three parts. The work area does not
survive this stage, so a record left inside a preserved binary's ELF section costs
the deterministic half twice: it would need ``esstra`` and PyYAML to read that
section, and the regression layer could only diff the whole binary rather than the
record itself. Copied out as JSON, the record gives the transform a stdlib input
and gives layer 1 something to compare byte for byte. Third, only a
*distribution* unit's binary is preserved, so for a build output that is a
distribution-unit candidate but provides nothing, this file is the only copy of its
record. That third part does not apply to zlib: its candidate that is not provided is the
static library ``libz.a``, whose record cannot be read at all -- see
``ARCHIVE_SUFFIXES`` for why an archive is skipped rather than half-recorded.

How the plugin is injected: on the compiler command line, the integration ESSTRA's
own README calls for -- but put there by a **wrapper** around ``cc``/``gcc``/``g++``
(``compiler_wrappers`` below), not by exporting ``CFLAGS``. Exporting it changes what
the recipe builds: a configure script that finds ``CFLAGS`` in the environment drops
its own defaults, so the provided binary is no longer the one the recipe describes.
The gcc spec file ESSTRA also offers is not usable here -- it is installed into the
compiler's own directory (root) while ``containers/run.sh`` runs as the invoking
user, and it carries no place for the plugin argument this stage needs
(``checksum=sha256``). The cost of going through the compiler at
all is that a recipe invoking one by an absolute path, or not through the wrapped
names, would silently produce no record, so a build asked to trace whose compiled
output carries no record at all fails closed here rather than passing an empty
result downstream, and says to call the compiler by a wrapped name. Compiled
output is an installed ELF file or archive, told by its first bytes; a file
installed as it is or rewritten from a template needs no record (below), so it
neither stops the build nor stands in for a record. The exception is output
made by a compiler ESSTRA does not instrument (Rust, Go, clang, read from the
ELF file itself): no change to the recipe gives it a record, so the build is
recorded as ``unable`` and goes on with its units untraced.

Which build outputs become records: the ones whose basename appears in the install
staging, which is what makes them distribution-unit *candidates*.
That is why the recipe has to stage its install -- ``make install
DESTDIR=$INSTALL_ROOT`` as a step (stage 1 SKILL.md) -- and why a traced build that
staged nothing stops here: without candidates there is no unit to reconcile and
nothing to preserve for stage 9. Intermediate objects (``*.o``, ``*.lo``) carry
records too and are deliberately left out: they are not candidates.

Why the install staging is hashed: a file the recipe installs as it is -- a
script, a header -- carries no instrumentation record, so without anything
more its unit has no binary and every later stage reads it as untraced (stage 7
then asks about every file of the tree). Its bytes say which source file it is,
though: the transform matches each installed file's sha256 against the
upstream material and traces the unit by that match (``installed_hashes``). The staging is gone after this stage, so the hashes are taken here,
for every outcome that ran the steps. A match is exact or nothing: naming a
source file by its name would be a guess.

Why a file the build wrote itself is captured: a unit file the build rewrote
(``zlib.pc``, which configure writes from ``zlib.pc.in``) matches no upstream
file and carries no record. What a recipient gets is that file, so it is the
file to examine, as a file of its own (``installed_as_built``): its bytes are
stored under ``captured/`` like any build-generated file, the source re-run
incorporates them and scan reads them, and the transform traces the unit by
that content. Only text is taken this way. A file with a NUL byte is the
output of a compiler or a packer, whose own bytes do not say which sources
made it, so its unit stays untraced as before.

Recovery, and why the form is observed here: an involved file the build generated
is recovered from the work area right after the build and stored under its content
hash. One that cannot be secured is named, with the form distinguished
-- outside the work area, vanished during the build, or still there with different
content. That last distinction needs the work area as it stood the moment the build
ended, which no later pass can see, so the form is observed here and the transform
copies it (the three forms belong to the script; this is which half of the script
holds them).

Two roots, not one: ``--run`` is the **read** side (``materials/`` to build from, the
work area, and what recorded paths are relative to) and ``--staging-dir`` is the
**write** side for ``captured/`` and ``instrumented-binaries/``, defaulting to
``<run>/.staging`` because those are stage outputs and stage outputs stage
(delegation.md; this skill's output list). One argument for both cannot express
that: with only one, the gap ends up bridged by a temporary symlink from
``.staging/materials`` to the real tree. ``transform_trace.py`` takes the same two
roots, because it runs before finalize too; and so that a captured file it cannot
find stops it instead of reading as a build-environment file, the records list
the hash of every captured file stored here (``captured``).

CLI: run_traced_build.py prepare --run RUN_DIR --scope distribution-scope.yaml \\
         [--staging-dir <run>/.staging] [--work-area build] [--checksum sha256] \\
         [--plugin-dir DIR]
     containers/run.sh --build <staging>/tmp/trace-build
     run_traced_build.py observe --run RUN_DIR --scope distribution-scope.yaml \\
         --out-diff DIFF.json --out-records RECORDS.json \\
         [--staging-dir <run>/.staging] [--keep-work-area]
Exit: 0 ok (including a recorded off / no-build / unable outcome); 2 usage,
environment, or build failure that leaves nothing to record; 3 a destination
exists with different content; 4 a name stopped the run (observe: nothing
written, the work area removed).

**The build's names are checked before a model can read them**
(``check_names.py``). ``containers/run.sh --build`` checks every
name in the work area in the call that ran the build, and removes the work
area on a hit; observe then refuses. observe checks again what it is about to
write -- every string of the two records, which carries the paths the
instrumentation recorded outside the work area too -- and on a hit writes
neither record, removes the work area and exits 4. The names go to
``.staging/tmp/stopped-names/trace.json`` for the person's screen.

Interpreter: needs PyYAML to read the scope and `esstra show` output, and the
`esstra` utility on PATH (in the container: /opt/helper-venv/bin/python); not
stdlib.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path, PurePosixPath

import yaml

# hash.py lives in the orchestrator skill's scripts/ (shared helper);
# from this file, parents[2] is the plugin's skills/ directory.
_ORCH_SCRIPTS = (
    Path(__file__).resolve().parents[2]
    / "utadoli" / "scripts"
)
sys.path.insert(0, str(_ORCH_SCRIPTS))
from hash import hash_file_hex  # noqa: E402
import check_names  # noqa: E402  (names checked before a model can read them)

SCHEMA_VERSION = "1"
# Where the recipe is asked to stage its install, relative to the work area.
INSTALL_DIR = "install"
# What passes between prepare, `containers/run.sh --build` and observe, under the
# staging root's tmp/ (scratch, never finalized). run.sh reads `work-area`,
# `build-dir` and `run-dir` (one absolute path each; the last is where it writes
# a stop on names), mounts `recipe/` read-only at RECIPE_MOUNT,
# and writes `status` and `build.log`; observe reads `state.json` and `status`.
TRACE_BUILD = Path("tmp") / "trace-build"
RECIPE_MOUNT = "/trace/recipe"  # the same value is in containers/run.sh
# How a symlink's target is written in a snapshot, to tell it from a file's hash.
LINK_PREFIX = "link:"
# ESSTRA installs its plugins here (containers/Dockerfile builds it with the
# default PREFIX=/usr/local; the gcc version and architecture in the path are
# the ones the image's Dockerfile installs).
DEFAULT_PLUGIN_DIR = "/usr/local/lib/gcc/x86_64-linux-gnu/13/plugin"
CORE_PLUGIN = "esstracore.so"
LINK_PLUGIN = "esstralink.so"
# Intermediate objects carry records but are not distribution-unit candidates.
INTERMEDIATE_SUFFIXES = (".o", ".lo", ".obj")
# A static library is skipped for a different reason: `ar` bundles objects without
# merging their records, so `esstra show` on an archive reads one member only (on
# zlib 1.3, libz.a reported gzwrite.c and none of the other thirteen sources).
# Recording that partial list would put a wrong file set
# downstream, which is worse than leaving the archive out -- the install record in
# trace-diff.json still shows it was a candidate. A subject that *provides* a static
# library needs the archive read properly, so that case stops instead.
ARCHIVE_SUFFIXES = (".a", ".lib")
# What a compiler or a linker writes, told by a file's first bytes (the magic
# numbers libmagic's `file` reads), never by its name.
ELF_MAGIC = b"\x7fELF"
ARCHIVE_MAGIC = b"!<arch>\n"
# The toolchains ESSTRA does not instrument (it is a gcc plugin), told by what
# they leave in an ELF file: a producer string in `.comment` (every compiler
# writes one there; gcc's starts with "GCC:"), and for Go, which writes no
# `.comment`, the sections its linker adds.
UNINSTRUMENTED_COMMENTS = ((b"rustc", "Rust"), (b"clang", "clang"))
GO_SECTIONS = (".go.buildinfo", ".note.go.buildid")


def fail(message, code=2):
    print(f"run_traced_build: {message}", file=sys.stderr)
    sys.exit(code)


def load_scope(path):
    try:
        return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        fail(f"cannot read the scope {path} ({e})")


def trace_switch(scope):
    """Whether scope asks for the recording build (True) or switches it off (False).

    The schema types `trace` as a boolean written with YAML's on/off, and
    yaml.safe_load reads a bare `off` as False. Comparing the value with the string
    "off" would let that False through as "on", so a scope that switched recording
    off would still get a recording build. The quoted spellings "on" and "off" are accepted
    too, since that is what a writer reaches for when on/off reads oddly in YAML.
    Anything else stops: guessing would either record against the scope's word or
    silently drop the record.
    """
    value = scope.get("trace", True)
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("on", "off"):
        return value.strip().lower() == "on"
    fail(f"the scope's trace is {value!r}: write on or off")


def snapshot(root):
    """{path relative to root: content key} for every file and symlink under root.

    The key is a regular file's sha256, or ``link:<target>`` for a symlink.
    Symlinks are observed because what is provided can hold them: zlib's soname
    alias ``libz.so.1`` is a symlink to the unit's real file, so a build that
    creates or retargets one has changed what is provided. (The materials' tree hash
    excludes symlinks -- that is a different question, about reproducing a tree.)
    """
    result = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                result[relative] = LINK_PREFIX + os.readlink(path)
            elif path.is_file():
                result[relative] = hash_file_hex(path)
    return result


def diff_snapshots(before, after, prefix):
    """The three lists of trace-diff.json, run-relative and sorted."""
    return {
        "added": sorted(f"{prefix}/{p}" for p in after if p not in before),
        "removed": sorted(f"{prefix}/{p}" for p in before if p not in after),
        "changed": sorted(f"{prefix}/{p}" for p in before
                          if p in after and before[p] != after[p]),
    }


def prefix_map(run_dir, work_area, build_dir):
    """The path replacement rules both ESSTRA plugins get.

    Returned as ``[{"from": run-relative, "to": spelling}]``, in the order the
    plugins try them: the source tree's top first (to ``.``), then the rest of
    the work area (to ``..``). Both ESSTRA Core and ESSTRA Link take the first
    rule whose prefix matches, so the longer prefix has to come first or the
    tree would be spelled ``../<tree>/...``. The ``from`` side is kept
    run-relative because this list is written into the run's records, which
    name run-internal places run-relatively (invariant I16); the wrappers get
    the absolute form, which is where the build container sees the work area
    (``containers/run.sh --build`` mounts it at its own path).

    Why both plugins and not one, against ESSTRA's own advice
    (``doc/reproducible_builds.md`` recommends one): with Core alone the final
    binary still names the build directory in ``BinaryFile:``, and with Link
    alone the build-id depends on the objects' absolute paths, so the same
    input built in two places gives two different binaries.
    System headers (``/usr/include/...``) match no rule
    and keep their absolute spelling: that place belongs to the pinned image,
    not to whoever ran the build.

    ESSTRA separates rules with whitespace and the two sides with ``:``, and gcc
    splits ``-Wl,`` arguments at commas, so a work area whose path holds any of
    those cannot be spelled as a rule; that stops here rather than passing the
    plugins a rule that means something else.
    """
    rules = [(build_dir, "."), (work_area, "..")]
    for source, _ in rules:
        text = str(source)
        if any(c.isspace() for c in text) or ":" in text or "," in text:
            fail(f"the work area path {work_area} holds whitespace, ':' or ',', "
                 "which ESSTRA's file-prefix-map rule cannot carry: open the run "
                 "under a path without them")
    return [{"from": Path(source).relative_to(run_dir).as_posix(), "to": to}
            for source, to in rules]


def absolute_rules(run_dir, rules):
    """``[(absolute source, spelling)]`` for rules kept run-relative."""
    return [(run_dir / rule["from"], rule["to"]) for rule in rules or []]


def read_back(recorded, rules):
    """The absolute path a recorded path stands for, undoing the rules.

    ESSTRA spells a replaced directory two ways for the same rule: Core writes
    the tree's top as ``./`` and Link as ``.``, so both are
    accepted. A path no rule produced -- a system header, or a record made
    without rules -- is returned as it was recorded.
    """
    for source, to in rules:
        if recorded in (to, to + "/"):
            return Path(source)
        if recorded.startswith(to + "/"):
            return Path(source) / recorded[len(to) + 1:].lstrip("/")
    return Path(recorded)


def compiler_wrappers(bindir, plugin_dir, checksum, rules=None):
    """Write compiler wrappers that inject the plugin into ``bindir``.

    The plugin is *not* passed through CFLAGS. A configure script that finds
    CFLAGS in the environment drops its own defaults -- zlib drops ``-O3``, and the
    build then reads a different set of system headers (12 fewer on zlib 1.3),
    so the provided binary itself changes. Wrapping the
    compiler leaves the recipe's own flags exactly as the recipe chose them.

    The wrappers sit outside the work area, so the before/after observation stays
    free of tooling, and the build container mounts them read-only. The compilers
    they name are resolved here, in the toolchain container; the build container
    runs the same pinned image, so the paths are the same there. The linker plugin
    is added only when the invocation actually links: ``-c``, ``-E`` and ``-S``
    stop before that.

    ``rules`` are ``prefix_map``'s, with absolute sources (``absolute_rules``).
    Several rules travel as one argument, space-separated, to each plugin: Core
    splits its value at spaces, and Link concatenates repeated options without a
    separator, so one option per rule would merge two rules into one.
    """
    core = Path(plugin_dir) / CORE_PLUGIN
    link = Path(plugin_dir) / LINK_PLUGIN
    for plugin in (core, link):
        if not plugin.is_file():
            fail(f"no ESSTRA plugin at {plugin} (pass --plugin-dir to name its "
                 "directory; the pinned container installs it under /usr/local)")
    core_args = [f"-fplugin={core}"]
    if checksum:
        core_args.append(f"-fplugin-arg-esstracore-checksum={checksum}")
    link_args = [f"-Wl,-plugin={link}"]
    if rules:
        spelled = " ".join(f"{source}:{to}" for source, to in rules)
        core_args.append(f"-fplugin-arg-esstracore-file-prefix-map={spelled}")
        link_args.append(f"-Wl,-plugin-opt=file-prefix-map={spelled}")
    core_flags = " ".join(shlex.quote(arg) for arg in core_args)
    link_flags = " ".join(shlex.quote(arg) for arg in link_args)
    bindir.mkdir(parents=True)
    wrapped = []
    for name in ("gcc", "cc", "g++", "c++"):
        real = shutil.which(name)
        if real is None:
            continue
        wrapper = bindir / name
        wrapper.write_text(
            "#!/bin/sh\n"
            "# ESSTRA injection wrapper written by run_traced_build.py.\n"
            'for arg in "$@"; do\n'
            "  case \"$arg\" in\n"
            f'    -c|-E|-S) exec {real} {core_flags} "$@" ;;\n'
            "  esac\n"
            "done\n"
            f'exec {real} {core_flags} {link_flags} "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        wrapped.append(name)
    if not wrapped:
        fail("no C compiler on PATH to wrap (gcc / cc / g++ / c++)")


def build_environment(scope_build, install_root, wrapper_dir):
    """The environment the recipe runs in: the scope's env, plus where to stage.

    The image's own environment reaches the build container anyway, so what is
    written here is only what differs from it: the PATH this container runs
    under (``containers/run.sh --venv`` chose it, and the recipe ran under it when
    it ran here), the scope's env, and ``INSTALL_ROOT``. Nothing else of this
    container's environment is handed on -- the settings ``run.sh`` passes in for
    the run's own records are no business of upstream's build. It is handed over
    as docker's env file, which holds one ``KEY=value`` per line with no quoting,
    so a name that is not a plain variable name, or a value with a line break,
    stops here rather than reaching the build as something else.
    """
    env = {"PATH": os.environ.get("PATH", "")}
    for key, value in (scope_build.get("env") or {}).items():
        env[str(key)] = str(value)
    # The recipe stages its install here; a step writes `make install
    # DESTDIR=$INSTALL_ROOT` so the staged tree can be observed (stage 1 SKILL.md).
    env["INSTALL_ROOT"] = str(install_root)
    if wrapper_dir is not None:
        env["PATH"] = f"{wrapper_dir}:{env.get('PATH', '')}"
    for key, value in env.items():
        if not key.isidentifier() or not key.isascii():
            fail(f"the build environment's name {key!r} is not a variable name")
        if "\n" in value or "\r" in value or "\0" in value:
            fail(f"the build environment's {key} holds a line break, which "
                 "docker's env file cannot carry")
    return env


def write_recipe(recipe, steps, env):
    """Write what the build container is handed: one file per step, and the env.

    The steps run through a shell because they are written as command lines and
    reference ``$INSTALL_ROOT``. They are what a person confirmed at the stage 1
    manual-approval gate, which says nothing about what the commands do, so they
    run in the build container, through ``containers/build-steps.sh``.
    One file per step keeps each as the person confirmed it, with no quoting to
    get wrong; the names are zero-padded so the shell's glob orders them.
    """
    (recipe / "steps").mkdir(parents=True)
    for number, step in enumerate(steps, start=1):
        (recipe / "steps" / f"{number:04d}").write_text(str(step), encoding="utf-8")
    (recipe / "env").write_text(
        "".join(f"{key}={value}\n" for key, value in sorted(env.items())),
        encoding="utf-8")


def esstra_show(binary):
    """`esstra show` output for one file, or None when it carries no record."""
    esstra = shutil.which("esstra")
    if esstra is None:
        fail("no `esstra` on PATH (run inside the pinned toolchain container)")
    proc = subprocess.run([esstra, "show", str(binary)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    try:
        return yaml.safe_load(proc.stdout)
    except yaml.YAMLError:
        return None


def flatten_source_files(metadata):
    """The record's file list, Directory and File joined, with lowercase hashes.

    The paths are as ESSTRA wrote them: replaced by the build's rules
    (``./adler32.c``) where a rule matched, absolute where none did
    (``/usr/include/stdio.h``). Core writes the tree's top as ``./``, so the join
    drops the directory's trailing slash rather than spell ``.//adler32.c``.
    """
    files = []
    for directory in metadata.get("SourceFiles") or []:
        base = directory.get("Directory", "")
        for entry in directory.get("Files") or []:
            name = entry.get("File", "")
            if not name:
                continue
            item = {"path": f"{base.rstrip('/')}/{name}" if base else name}
            if entry.get("SHA1"):
                item["sha1"] = str(entry["SHA1"]).lower()
            if entry.get("SHA256"):
                item["sha256"] = str(entry["SHA256"]).lower()
            if "sha1" not in item:
                # ESSTRA writes SHA-1 regardless of the checksum argument, so its
                # absence means the record is not the shape this stage reads.
                # The path is not named: it is one the build chose, and it
                # has not been checked yet (check_names.py).
                fail("a file in the instrumentation record carries no SHA1: "
                     "the instrumentation output is not the expected shape")
            files.append(item)
    files.sort(key=lambda item: item["path"])
    return files


def esstra_headers(metadata):
    headers = metadata.get("Headers") or {}
    block = {}
    for source, target in (("ToolName", "tool_name"),
                           ("ToolVersion", "tool_version"),
                           ("DataFormatVersion", "data_format_version")):
        if headers.get(source):
            block[target] = str(headers[source])
    return block


def shipping_unit_by_basename(scope, installs=()):
    """{basename of an installed file: unit name} for the distribution units.

    A unit is provided as a binary when its distribution-form is binary or source-and-binary
    (stage 4 SKILL.md); a source-only unit has no binary to preserve.

    ``installs`` adds the links that lead to a unit's file: a build can make
    ``libfoo.so`` and install it as ``libfoo.so.1.2`` with a link of the old name,
    and then the link is what says which unit the build's file went into. A name
    the declaration gives, or that a real staged file has, is not taken from a link.
    """
    mapping = {}
    unit_of = {}
    for unit in scope.get("distribution-units") or []:
        if unit.get("distribution-form") not in ("binary", "source-and-binary"):
            continue
        for path in unit.get("files") or []:
            mapping[Path(path).name] = unit_of[path] = unit.get("name", "")
    links = {link["path"]: link["target"]
             for entry in installs for link in entry.get("links", ())}
    real = {Path(path).name for entry in installs
            for path in entry["installed_files"] if path not in links}
    for path in sorted(links):
        seen, end = set(), path
        while end not in unit_of and end in links and end not in seen:
            seen.add(end)
            end = links[end]
        if end in unit_of and Path(path).name not in real:
            mapping.setdefault(Path(path).name, unit_of[end])
    return mapping


def link_target(install_root, relative):
    """The path a staged symlink points at, relative to the install root, or None.

    Read the way it resolves once installed: an absolute target starts at the
    install root, a relative one at the link's own directory. None when it
    leaves the root or passes through another symlink on the way: where it then
    lands cannot be read off the names.
    """
    target = PurePosixPath(os.readlink(install_root / relative))
    parts = [] if target.is_absolute() else list(PurePosixPath(relative).parent.parts)
    steps = [step for step in target.parts if step != "/"]
    for index, step in enumerate(steps):
        if step == "..":
            if not parts:
                return None
            parts.pop()
            continue
        parts.append(step)
        if index < len(steps) - 1 and install_root.joinpath(*parts).is_symlink():
            return None
    return "/".join(parts)


def installations(install_root, scope):
    """trace-diff.json's installations[], from the staged tree.

    The label is the distribution unit a staged file belongs to when scope names one,
    and the file's own basename otherwise -- a staged file that no unit claims is
    still a distribution-unit *candidate*, which is what scope confirms against.

    ``links`` says which of the entry's files are symlinks to another staged
    file, and to which one. A symlink that points anywhere else has no line
    there, so whoever reads the record sees it as a file of its own.
    """
    if not install_root.is_dir():
        return []
    by_basename = shipping_unit_by_basename(scope)
    grouped = {}
    for dirpath, dirnames, filenames in os.walk(install_root):
        dirnames.sort()
        for name in sorted(filenames):
            relative = (Path(dirpath) / name).relative_to(install_root).as_posix()
            grouped.setdefault(by_basename.get(name) or name, []).append(relative)
    staged = {path for paths in grouped.values() for path in paths}
    entries = []
    for label, paths in sorted(grouped.items()):
        entry = {"name": label, "installed_files": sorted(paths)}
        links = [{"path": path, "target": link_target(install_root, path)}
                 for path in sorted(paths) if (install_root / path).is_symlink()]
        links = [link for link in links if link["target"] in staged]
        if links:
            entry["links"] = links
        entries.append(entry)
    return entries


def installed_hashes(install_root, work_area):
    """trace-records.json's installed_hashes[], from the staged tree.

    One entry per regular file the recipe staged, its path run-relative
    (``build/install/usr/bin/tool``) and its sha256. A symlink is left out: it
    is an alias of a staged file, which has an entry of its own. The transform
    traces an installed file by content when these bytes are upstream
    material's, so they are read while the staging still stands.
    """
    if not install_root.is_dir():
        return []
    entries = []
    for dirpath, dirnames, filenames in os.walk(install_root):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(install_root).as_posix()
            entries.append({"path": f"{work_area}/{INSTALL_DIR}/{relative}",
                            "sha256": hash_file_hex(path)})
    return sorted(entries, key=lambda entry: entry["path"])


def unit_file_names(scope):
    """The basenames (or basename globs) of every distribution unit's files,
    whatever its distribution-form: stage 5 interpretation joins a line to a unit
    on the same basenames, so a file outside them belongs to no unit."""
    return sorted({PurePosixPath(path).name
                   for unit in scope.get("distribution-units") or []
                   for path in unit.get("files") or []})


def is_text(path):
    """Whether a file holds no NUL byte -- the rule git uses to tell text from
    binary, applied to the whole file. A compiler's or a packer's output has
    one; a file a build writes by substituting into a template does not. A
    text encoding that has NUL bytes (UTF-16) reads as binary, which keeps its
    unit untraced: the cautious side."""
    with open(path, "rb") as stream:
        return b"\0" not in stream.read()


def installed_as_built(run_dir, work_area, installed, after, skip_names, known,
                       scope):
    """{sha256: [run-relative paths]} for each unit file the build wrote itself.

    A staged regular file is taken when all of these hold: it is a unit's file
    (``unit_file_names``); its name is no recorded build output (the record
    traces that one); its bytes are not already material or recovered
    (``known``: the transform then traces it by content as it is); and it is
    text (``is_text``). The paths are where the same bytes sit in the work area
    outside the install root -- ``build/zlib-1.3/zlib.pc`` for ``zlib.pc`` --
    found by sha256, never by name, so the source re-run incorporates it where
    the build made it. When no such copy exists (the install step wrote the
    file), the staged path itself is the one place the build had it.
    """
    patterns = unit_file_names(scope)
    taken = {}
    for entry in installed:
        path, digest = entry["path"], entry["sha256"]
        name = PurePosixPath(path).name
        if name in skip_names or digest in known or digest in taken:
            continue
        if not any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns):
            continue
        if not is_text(run_dir / path):
            continue
        copies = sorted(f"{work_area}/{relative}" for relative, key in after.items()
                        if key == digest and relative != INSTALL_DIR
                        and not relative.startswith(INSTALL_DIR + "/"))
        taken[digest] = copies or [path]
    return taken


def compiled_outputs(run_dir, installed, upstream):
    """The run-relative paths of the staged files a compiler or a linker made:
    an ELF file or an ``ar`` archive by its first bytes, and not upstream
    material as it is (a prebuilt file the recipe copies in is traced by its
    content, not compiled here)."""
    found = []
    for entry in installed:
        if entry["sha256"] in upstream:
            continue
        with open(run_dir / entry["path"], "rb") as stream:
            head = stream.read(len(ARCHIVE_MAGIC))
        if head.startswith(ELF_MAGIC) or head == ARCHIVE_MAGIC:
            found.append(entry["path"])
    return found


def elf_sections(data):
    """{section name: bytes} of an ELF file, or {} when its section table
    cannot be read (a stripped section table, or a malformed file)."""
    try:
        endian = "<" if data[5] == 1 else ">"
        if data[4] == 2:  # ELFCLASS64
            shoff, = struct.unpack_from(endian + "Q", data, 0x28)
            entsize, count, names = struct.unpack_from(endian + "HHH", data, 0x3A)
            layout = endian + "IIQQQQ"
        else:
            shoff, = struct.unpack_from(endian + "I", data, 0x20)
            entsize, count, names = struct.unpack_from(endian + "HHH", data, 0x2E)
            layout = endian + "IIIIII"
        # name, type, flags, address, offset, size
        headers = [struct.unpack_from(layout, data, shoff + i * entsize)
                   for i in range(count)]
        table = headers[names]
        strtab = data[table[4]:table[4] + table[5]]
        sections = {}
        for header in headers:
            end = strtab.find(b"\0", header[0])
            name = strtab[header[0]:end if end >= 0 else None]
            sections[name.decode("ascii", "replace")] = \
                data[header[4]:header[4] + header[5]]
        return sections
    except (IndexError, struct.error):
        return {}


def ar_members(data):
    """The bytes of each member of an ``ar`` archive (its symbol and long-name
    tables too; they are not ELF, so the caller passes over them)."""
    members = []
    offset = len(ARCHIVE_MAGIC)
    while offset + 60 <= len(data):
        try:
            size = int(data[offset + 48:offset + 58].decode("ascii").strip())
        except ValueError:
            break
        start = offset + 60
        members.append(data[start:start + size])
        offset = start + size + size % 2
    return members


def uninstrumented_compilers(run_dir, paths):
    """The toolchains ESSTRA does not instrument that made any of ``paths``
    (``UNINSTRUMENTED_COMMENTS``, ``GO_SECTIONS``), read from each ELF file
    and each ELF member of an archive. Empty when every one reads as gcc's or
    says nothing of its producer."""
    found = set()
    for path in paths:
        data = (run_dir / path).read_bytes()
        objects = ar_members(data) if data.startswith(ARCHIVE_MAGIC) else [data]
        for obj in objects:
            if not obj.startswith(ELF_MAGIC):
                continue
            sections = elf_sections(obj)
            if any(name in sections for name in GO_SECTIONS):
                found.add("Go")
            comment = sections.get(".comment", b"").lower()
            found.update(toolchain for marker, toolchain in UNINSTRUMENTED_COMMENTS
                         if marker in comment)
    return sorted(found)


def upstream_hashes(run_dir):
    """The sha256 of every file under materials/upstream/: what an installed
    file has to equal to be traced by content (the transform's own index)."""
    upstream = run_dir / "materials" / "upstream"
    if not upstream.is_dir():
        return set()
    return {value for value in snapshot(upstream).values()
            if not value.startswith(LINK_PREFIX)}


def material_hashes(run_dir):
    """The sha256 of everything under materials/, to tell material from build output.

    Recovery only needs to know whether a recorded file is already material; which
    partition it sits in is the transform's business.
    """
    materials = run_dir / "materials"
    if not materials.is_dir():
        return set()
    return {value for value in snapshot(materials).values()
            if not value.startswith(LINK_PREFIX)}


def recorded_hash(item):
    """The instrumentation's own hash, strongest first, with its algorithm."""
    if item.get("sha256"):
        return f"sha256:{item['sha256']}"
    return f"sha1:{item['sha1']}"


def matches_record(path, digest, item):
    """Whether the file on disk is what the instrumentation recorded.

    Compared on the strongest hash both sides carry: sha256 when the
    build asked for it, sha1 otherwise -- never a bare "it exists".
    """
    if item.get("sha256"):
        return item["sha256"] == digest
    h = hashlib.sha1(usedforsecurity=False)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return item["sha1"] == h.hexdigest()


def collect_recovery(work_area, work_prefix, source_files, known_hashes, rules=()):
    """Sort one record's involved files into recoverable and unsecured.

    Returns ({sha256: [run-relative paths]}, [unsecured entries]). Nothing is
    written here: identical content can be involved in several build outputs, so
    the caller merges across records before storing.

    A recorded path is read back through the build's rules (``rules`` from
    ``absolute_rules``) before it is placed inside or outside the work area: the
    record says ``./zconf.h``, and the file is ``<work area>/<tree>/zconf.h``.
    """
    recoverable = {}
    unsecured = []
    for item in source_files:
        recorded = read_back(item["path"], rules)
        try:
            relative = recorded.relative_to(work_area)
        except ValueError:
            # Outside the work area: a build-environment file (a system header), or
            # something the build reached for elsewhere. There is nothing here to
            # secure either way, and the transform decides which of the two it is.
            continue
        if not recorded.is_file():
            unsecured.append({
                "path": item["path"],
                "form": "vanished-during-build",
                "recorded_hash": recorded_hash(item),
            })
            continue
        digest = hash_file_hex(recorded)
        if digest in known_hashes:
            continue  # already material: upstream, or incorporated by an earlier pass
        if not matches_record(recorded, digest, item):
            unsecured.append({
                "path": item["path"],
                "form": "content-changed",
                "recorded_hash": recorded_hash(item),
            })
            continue
        recoverable.setdefault(digest, []).append(
            f"{work_prefix}/{relative.as_posix()}")
    return recoverable, unsecured


def store_captured(run_dir, out_root, digest, original_paths,
                   observation_point="compiler-invocation"):
    """Store one recovered file under <out_root>/captured/<sha256>/ with its index.

    Identical content is stored once (content-addressed), so one entry can stand
    for a file the build placed at several paths; every path is recorded, because
    a path left out of the index is never walked by scan.

    ``observation_point`` says what found the file: ``compiler-invocation`` for
    one a build output's record names, ``install-staging`` for a unit file the
    build wrote itself (``installed_as_built``).

    ``run_dir`` is the read side (the recorded paths are relative to it, and the
    work area holding the bytes sits under it); ``out_root`` is the write side.
    They differ whenever the stage stages its outputs, which is the normal case --
    see ``--staging-dir``.
    """
    paths = sorted(set(original_paths))
    target_dir = out_root / "captured" / digest
    stored = target_dir / "file"
    if stored.exists():
        if hash_file_hex(stored) != digest:
            fail(f"{stored} exists with content that is not {digest} "
                 "(write-once; not overwriting)", code=3)
    else:
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(run_dir / paths[0], stored)
    metadata = {
        "schema_version": SCHEMA_VERSION,
        "content_hash": f"sha256:{digest}",
        # A single path is written as a string; several are written as a list,
        # and the schema accepts both.
        "original_path": paths[0] if len(paths) == 1 else paths,
        "observation_point": observation_point,
    }
    (target_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def recorded_path(out_root, target):
    """The value to record for a file written under ``out_root``: its FINAL
    run-relative path.

    Relative to the write root, never to the run. When the write root is
    ``<run>/.staging`` -- the default -- measuring from the run would yield
    ``.staging/instrumented-binaries/...``, and that prefix stops existing the
    moment ``finalize.py`` renames the file out of ``.staging/``. Measuring from
    the write root gives ``instrumented-binaries/<unit>/<basename>`` in both modes,
    which is the form stage 9 looks the binary up by
    (``embed_self_describing_binary.py --binary``).

    A one-line function because it is a rule, not an expression, and so a test can
    reach it apart from ``main()``, its only caller.
    """
    return str(target.relative_to(out_root))


def preserve_binary(out_root, source, unit):
    """Copy a provided build output into <out_root>/instrumented-binaries/<unit>/.

    The caller records the target with ``recorded_path`` above, so the recorded
    value is the final run-relative path whether the file was staged or written
    straight into the run.
    """
    target = out_root / "instrumented-binaries" / unit / source.name
    if target.exists():
        if hash_file_hex(target) != hash_file_hex(source):
            fail(f"{target} exists with different content (write-once; not "
                 "overwriting)", code=3)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target


def records_document(work_area, outcome, records, recoverable, rules,
                     installed=None):
    """The content of ``trace-records.json``.

    ``captured`` lists every hash this pass stored under ``captured/`` (the keys
    of ``recoverable``, which hold the unit files the build wrote itself as well),
    so ``transform_trace.py`` can tell a store it cannot find from a build that
    stored nothing; without the list, a captured file it reads from the wrong
    root comes out as a build-environment file with no error. It is written
    whenever recovery ran, which is exactly a ``built`` outcome, and in any other
    outcome that stored a file.

    ``installed`` is ``installed_hashes`` above, written whenever observe
    passes it -- as an empty array when the steps staged nothing -- so that a
    record without the field reads as one where observe did not run.
    """
    doc = {
        "schema_version": SCHEMA_VERSION,
        "work_area": work_area,
        "build_outcome": outcome,
        "records": records,
    }
    if outcome == "built" or recoverable:
        doc["captured"] = sorted(recoverable)
    if installed is not None:
        doc["installed_hashes"] = installed
    if rules:
        # What the plugins were told, so a reader can undo the spelling the
        # same way recovery did.
        doc["file_prefix_map"] = rules
    return doc


def candidate_basenames(installs):
    """The basenames the install staging holds: the distribution-unit candidates."""
    return {Path(path).name
            for entry in installs for path in entry["installed_files"]}


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="run_traced_build.py",
                                 description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--run", required=True,
                        help="the run directory: where materials/ is read from, "
                             "where the work area is built, and what recorded paths "
                             "are relative to")
    common.add_argument("--staging-dir",
                        help="where captured/, instrumented-binaries/ and the "
                             "scratch of the build (tmp/trace-build/) are written "
                             "(default: <run>/.staging, which is where a stage's "
                             "outputs belong; pass <run> itself to write them "
                             "straight into the run)")
    common.add_argument("--scope", required=True, help="distribution-scope.yaml")
    prep = sub.add_parser("prepare", parents=[common],
                          help="make the work area and what the build container "
                               "is handed")
    prep.add_argument("--work-area", default="build",
                      help="the build work area's name under the run "
                           "(default: build)")
    prep.add_argument("--checksum", default="sha256",
                      help="the ESSTRA checksum algorithm to ask for "
                           "(default: sha256, the run's canonical hash)")
    prep.add_argument("--plugin-dir", default=DEFAULT_PLUGIN_DIR,
                      help="where esstracore.so and esstralink.so live")
    obs = sub.add_parser("observe", parents=[common],
                         help="read what the build left and write the records")
    obs.add_argument("--out-diff", required=True, help="output trace-diff.json")
    obs.add_argument("--out-records", required=True,
                     help="output trace-records.json")
    obs.add_argument("--keep-work-area", action="store_true",
                     help="leave the work area in place (for a partial "
                          "verification; a normal run tears it down)")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    run_dir = Path(args.run).resolve()
    if not run_dir.is_dir():
        fail(f"not a run directory: {run_dir}")
    # The read side and the write side are separate roots. One --run could not be
    # both: materials/ is only under the run, while captured/ and
    # instrumented-binaries/ have to stage under .staging/ like every other stage
    # output (delegation.md; trace SKILL.md). With one argument for the two, the
    # gap ends up bridged by a symlink from .staging/materials to the real tree.
    out_root = Path(args.staging_dir).resolve() if args.staging_dir else run_dir / ".staging"
    out_root.mkdir(parents=True, exist_ok=True)
    scope = load_scope(args.scope)
    if args.command == "prepare":
        return prepare(args, run_dir, out_root, scope)
    return observe(args, run_dir, out_root, scope)


def prepare(args, run_dir, out_root, scope):
    scope_build = scope.get("build") or {}
    steps = scope_build.get("steps") or []
    trace_on = trace_switch(scope)

    upstream = run_dir / "materials" / "upstream"
    trees = sorted(p for p in upstream.iterdir() if p.is_dir()) if upstream.is_dir() else []
    if not trees:
        fail(f"no material tree under {upstream}: run source first")
    if len(trees) > 1:
        fail(f"{upstream} holds {len(trees)} trees; this stage builds one "
             "(one run is one build configuration)")
    source_tree = trees[0]

    work_area = run_dir / args.work_area
    if work_area.exists():
        fail(f"{work_area} already exists: the work area is made fresh, so an "
             "existing one means an earlier run was interrupted (remove it "
             "deliberately, or pass --work-area to name another)")
    # The scratch between the three commands is made fresh too. Without a work
    # area, one left over is a finished or abandoned attempt, not this one's.
    trace_build = out_root / TRACE_BUILD
    if trace_build.exists():
        shutil.rmtree(trace_build)
    recipe = trace_build / "recipe"
    recipe.mkdir(parents=True)

    build_dir = work_area / source_tree.name
    shutil.copytree(source_tree, build_dir, symlinks=True)
    install_root = work_area / INSTALL_DIR
    install_root.mkdir(parents=True, exist_ok=True)
    before = snapshot(work_area)

    wrapper_dir = None
    rules = None
    if trace_on:
        rules = prefix_map(run_dir, work_area, build_dir)
        compiler_wrappers(recipe / "wrappers", args.plugin_dir, args.checksum,
                          absolute_rules(run_dir, rules))
        wrapper_dir = f"{RECIPE_MOUNT}/wrappers"
    write_recipe(recipe, steps,
                 build_environment(scope_build, install_root, wrapper_dir))
    (trace_build / "work-area").write_text(f"{work_area}\n", encoding="utf-8")
    (trace_build / "build-dir").write_text(f"{build_dir}\n", encoding="utf-8")
    (trace_build / "run-dir").write_text(f"{run_dir}\n", encoding="utf-8")
    (trace_build / "state.json").write_text(json.dumps({
        "work_area": args.work_area,
        "scope_sha256": hash_file_hex(Path(args.scope)),
        "trace": trace_on,
        "file_prefix_map": rules,
        "steps": len(steps),
        "before": before,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "prepared": str(trace_build),
        "next": f"containers/run.sh --build {trace_build}",
        "steps": len(steps),
        "trace": trace_on,
    }, indent=2, ensure_ascii=False))
    return 0


def build_status(trace_build):
    """The exit status `containers/run.sh --build` recorded; stop when it did not."""
    status_file = trace_build / "status"
    try:
        text = status_file.read_text(encoding="utf-8").strip()
    except OSError:
        fail(f"no {status_file}: the build has not run -- run "
             f"`containers/run.sh --build {trace_build}` between prepare and observe")
    if not text.isdigit():
        fail(f"{status_file} holds {text!r}, not an exit status")
    return int(text)


def stop_on_names(run_dir, work_area, keep, names, searched):
    """Stop when a name about to reach a model reads like an instruction or
    names an agent's instruction file: write the record for the person's
    screen, remove the work area, print counts, exit 4."""
    hits, count = check_names.check(names)
    if not hits:
        return
    relative = check_names.write_record(run_dir, "trace", hits, count, searched)
    if not keep and work_area.is_dir():
        shutil.rmtree(work_area)
    print(check_names.summary("trace", hits, count, relative, run_dir),
          file=sys.stderr)
    sys.exit(check_names.STOP)


def observe(args, run_dir, out_root, scope):
    trace_build = out_root / TRACE_BUILD
    if check_names.record_path(run_dir, "trace").exists():
        fail("a name the build left stopped the run (`check_names.py status "
             f"--run {run_dir}` says how many); there is nothing to observe",
             code=check_names.STOP)
    try:
        state = json.loads((trace_build / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"cannot read {trace_build / 'state.json'} ({e}): run prepare first")
    if hash_file_hex(Path(args.scope)) != state["scope_sha256"]:
        fail(f"{args.scope} changed after prepare: the record would describe "
             "steps that were not the ones run -- run prepare again")
    status = build_status(trace_build)
    args.work_area = state["work_area"]
    work_area = run_dir / args.work_area
    if not work_area.is_dir():
        fail(f"no work area {work_area}: run prepare first")
    install_root = work_area / INSTALL_DIR
    steps = state["steps"]
    trace_on = state["trace"]
    rules = state.get("file_prefix_map")
    before = state["before"]
    # Scratch, not a stage output: it stays under .staging/tmp/ and is never
    # finalized (orchestrator references/delegation.md).
    build_log = trace_build / "build.log"
    after = snapshot(work_area)
    # Every name this observes, before a message or a record carries one:
    # run.sh checked the same tree, and this holds when it was not the one
    # that ran the build.
    stop_on_names(run_dir, work_area, args.keep_work_area,
                  check_names.tree_names(work_area, args.work_area),
                  ["work-area"])

    if not steps:
        outcome = "no-build"
    elif status != 0:
        outcome = "unable"
    elif not trace_on:
        outcome = "off"
    else:
        outcome = "built"

    installs = installations(install_root, scope)
    installed = installed_hashes(install_root, args.work_area)
    records = []
    recoverable = {}
    archive_recorded = False
    uninstrumented = []
    if outcome == "built":
        if not installs:
            fail("the build staged nothing under $INSTALL_ROOT, so there are no "
                 "distribution-unit candidates: add the install step to the scope's "
                 "build.steps (e.g. `make install DESTDIR=$INSTALL_ROOT`)")
        candidates = candidate_basenames(installs)
        known = material_hashes(run_dir)
        shipping = shipping_unit_by_basename(scope, installs)
        for relative in sorted(after):
            if relative == INSTALL_DIR or relative.startswith(INSTALL_DIR + "/"):
                continue  # the staged copy; the built artifact itself is the subject
            path = work_area / relative
            if path.is_symlink():
                # An alias such as the soname link: the record belongs to the file
                # it points at, which is a candidate in its own right.
                continue
            if path.name not in candidates or path.suffix in INTERMEDIATE_SUFFIXES:
                continue
            if path.suffix in ARCHIVE_SUFFIXES:
                if path.name in shipping:
                    fail(f"{relative} is a static library that scope provides, but "
                         "`ar` does not merge its objects' records, so only one "
                         "member's file list can be read: reading every member has "
                         "to be solved before a subject provides an archive")
                # Not recorded, but a record in its one readable member shows
                # the compiler went through the wrappers.
                metadata = esstra_show(path)
                archive_recorded = archive_recorded or bool(
                    metadata and metadata.get("SourceFiles"))
                continue
            metadata = esstra_show(path)
            if not metadata or not (metadata.get("SourceFiles") or []):
                continue
            source_files = flatten_source_files(metadata)
            found, unsecured = collect_recovery(work_area, args.work_area,
                                                source_files, known,
                                                absolute_rules(run_dir, rules))
            for digest, paths in found.items():
                recoverable.setdefault(digest, []).extend(paths)
            record = {
                "binary": f"{args.work_area}/{relative}",
                "source_files": source_files,
                "unsecured": unsecured,
            }
            headers = esstra_headers(metadata)
            if headers:
                record["esstra"] = headers
            unit = shipping.get(path.name)
            if unit:
                preserved = preserve_binary(out_root, path, unit)
                record["preserved_as"] = recorded_path(out_root, preserved)
                record["unit"] = unit
            records.append(record)
        compiled = ([] if records or archive_recorded else
                    compiled_outputs(run_dir, installed, upstream_hashes(run_dir)))
        if compiled:
            # The build compiled what it installs, and nothing it made carries
            # a record. A file installed as it is, or rewritten from a template,
            # is traced by its content and needs no record, so only compiled
            # output tells that the plugin was not passed on.
            uninstrumented = uninstrumented_compilers(run_dir, compiled)
            if not uninstrumented:
                shown = ", ".join(compiled[:3]) + (", ..." if len(compiled) > 3 else "")
                fail(f"the build was asked to trace, but none of the {len(compiled)} "
                     f"compiled file(s) it installed carries a record ({shown}): "
                     "the plugin is passed on by wrappers named cc, gcc, g++ and "
                     "c++, and the recipe called the compiler around them -- by "
                     "an absolute path (/usr/bin/gcc) or another name "
                     "(x86_64-linux-gnu-gcc). Call it by one of those names in "
                     "the scope's build.steps (e.g. `make CC=cc`)")
            # Made by a compiler ESSTRA does not instrument: the build cannot
            # be traced, which is the unable state.
            outcome = "unable"
        for digest, paths in sorted(recoverable.items()):
            store_captured(run_dir, out_root, digest, paths)
    if outcome != "no-build":
        # Whatever the state: what the build wrote is read from the staged
        # bytes, not from the instrumentation.
        recorded = {PurePosixPath(record["binary"]).name for record in records}
        written = installed_as_built(run_dir, args.work_area, installed, after,
                                     recorded,
                                     material_hashes(run_dir) | set(recoverable),
                                     scope)
        for digest, paths in sorted(written.items()):
            store_captured(run_dir, out_root, digest, paths,
                           observation_point="install-staging")
            recoverable[digest] = paths

    diff_doc = {
        "schema_version": SCHEMA_VERSION,
        "diff": diff_snapshots(before, after, args.work_area),
        "installations": installs,
    }
    records_doc = records_document(args.work_area, outcome, records, recoverable,
                                   rules, installed)
    # The instrumentation records paths outside the work area as well (a file
    # the build made under /tmp), which the tree check above cannot see.
    stop_on_names(run_dir, work_area, args.keep_work_area,
                  [(text, "recorded-path") for text in
                   check_names.strings_in([diff_doc, records_doc])],
                  ["work-area", "recorded-paths"])
    for path, doc in ((args.out_diff, diff_doc), (args.out_records, records_doc)):
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")

    if not args.keep_work_area:
        shutil.rmtree(work_area)

    # Written side, so read the count back from there too.
    captured_dir = out_root / "captured"
    print(json.dumps({
        "build_outcome": outcome,
        # containers/run.sh's limits stop a build with one of two statuses: 124
        # when it ran past the time limit, 137 when it was killed -- by the memory
        # limit, or by the time limit's second signal after it ignored the first.
        "build_status": status,
        "stopped_by_limit": status in (124, 137),
        # Set when the steps passed but the build is unable to be traced
        # because a compiler ESSTRA does not instrument made what it installs.
        "uninstrumented_compilers": uninstrumented,
        "records": len(records),
        "preserved": [r["preserved_as"] for r in records if "preserved_as" in r],
        "captured": sorted(p.parent.name for p in captured_dir.glob("*/file"))
        if captured_dir.is_dir() else [],
        "unsecured": sum(len(r["unsecured"]) for r in records),
        "installed_hashed": len(installed),
        "work_area_kept": bool(args.keep_work_area),
        "build_log": str(build_log) if steps else None,
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
