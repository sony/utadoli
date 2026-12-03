#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Preflight: ensure the toolchain container matches the pin and report its versions.

The *pin* (declared, small, versioned in the plugin) is kept apart from the
*tool* (the container image in the runtime's store). The preflight gate is coarse
-- one check of the image against the pin -- while fine-grained "is this stale?"
lives per stage in the ledger. This tool checks the image is present, (optionally)
builds it, compares the versions the image recorded at
``/opt/toolchain-versions.txt`` with the pin, and returns a toolchain block for the
run manifest.

**Whoever runs the pipeline builds the image, and the pin names versions, not an
image ID**. Two builds are not the same bytes, so an ID cannot be shared
between two people. What has to be the same for everyone is the versions that
decide a result -- gcc, ESSTRA, ScanCode and its license data, every package in
the image -- and the image records those, down to a digest of each full package
list. The pin's ``expect`` lines are the values the image has to carry; one
missing or different is exit 3. ``--print-expect`` prints an image's values in that
form.

**One working tree, one image.** The ID of the image that passed is written to
``.work/toolchain-image`` in the working tree, and ``containers/run.sh`` starts
nothing on an image with another ID. A later preflight in the same tree has to
find that same image: a run does not change tools half way, so a rebuilt image
belongs in a new working tree (each clean run gets its own).

**Every container this tool starts is started by the ID it checked**, not by the
tag. A tag can be moved between the check and the start; the ID cannot.

It also records the **maker provenance** once: a content hash of
every pipeline transform script under ``skills/*/scripts/``, plus the commit the
plugin came from, as ``pipeline_provenance``. The commit comes from git where the
plugin sits in a clone, and from the copy's marker where it does not (a prepared
workspace or an installed plugin is a copy, so git has nothing to answer and the
version would otherwise go unrecorded). It is the record of
the version the run was opened with, not a freshness key: each stage's key
carries its own ``skill`` component instead (combine_inputs_hash.py), so a fixed
version installed into a stopped run re-runs only the stages whose code changed.

Three of that block's fields are there for **a person** rather than for a
comparison: ``plugin_version``, ``scripts_hash`` folding the whole set
into one value, and ``commit_source`` saying where the commit was read from. The
first two need no git, so a run started where git cannot answer still says
which release it came from; a dictionary of 64 hashes
does not. Where the commit is missing and the person can supply it next time (a
repository or a prepared workspace), the note says so and says how. An installed
plugin gets no note: nothing the person can do there supplies the commit, and the
gap is already in the record as a null ``commit`` and ``commit_source``.

It also records **what the run ran on** as ``platform``: the host's os/arch, the
image's os/arch, and whether the one emulates the other. The pin fixes the
versions in the image, its architecture among them; it does not say the execution
was native, because an image of one architecture runs on a host of another through
an emulation layer. A run that does not record the pair cannot tell a native
execution from an emulated one afterwards, and the orchestrator cannot say on
screen what it has no way to know.

CLI: ``preflight.py [--image NAME] [--pin-file PATH] [--build]``
``preflight.py --print-expect [--image NAME]``
Output: a toolchain JSON block on stdout (``container_image``, ``container_digest``,
``platform``, ``versions``, ``pipeline_provenance``). ``container_digest`` is the ID
docker reported for the image that passed. Exit: 0 ok; 2 docker missing / pin file
unreadable / image absent without --build (fail-closed) / build failed; 3 the
image does not carry the pinned versions, or it is not the image this working
tree's runs were checked against.
Emulation is **not** an exit code: it works, and stopping there would leave a user
whose only machine is of the other architecture with no way through at all.

The ``--pin-file`` default IS the declared pin (same discipline as the
fetch_* helpers: callers pass nothing, so the check always runs against the pin).
The pinned versions change only with a new release of the plugin.

Standard library only; needs a container runtime (docker) on PATH.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash import hash_entries_hex, hash_file_hex  # noqa: E402

# The pin of the toolchain image built from containers/Dockerfile. It sits beside
# the recipe, in one file that run.sh and build.sh read too. An image that does
# not carry the pinned versions stops preflight (exit 3) -- that is the
# fail-closed point of the pin, not an inconvenience to route around. Counted off this script's place, which stays inside the shipped set:
# what ships is one directory, so the path from here to the pin does not move.
PIN_FILE = Path(__file__).resolve().parents[3] / "containers" / "image-pin.txt"
_ARG_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
_EXPECT_KEY = re.compile(r"[a-z0-9][a-z0-9_.-]*")

# Where the ID of the image that passed is kept for the working tree. run.sh reads
# the same path, relative to the same working tree (where the caller stands).
IMAGE_RECORD = Path(".work") / "toolchain-image"


def read_pin(path):
    """The pin as ``{"image", "args": {...}, "expect": {...}}``, or None when it is not whole.

    One ``image`` line; ``arg NAME VALUE`` and ``expect KEY VALUE`` lines, each name
    once; at least one ``expect``. Anything else -- an unknown kind of line, a name
    given twice, an empty value -- is None rather than a partial pin: checking
    against part of a declaration would pass images nobody declared. Read the way
    ``containers/run.sh`` and ``containers/build.sh`` read it (no trimming), so the
    readers cannot disagree about the same file.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    image, args, expect = None, {}, {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        kind, _, rest = line.partition(" ")
        if kind == "image":
            if image is not None or not rest:
                return None
            image = rest
            continue
        name, _, value = rest.partition(" ")
        if not value:
            return None
        if kind == "arg" and _ARG_NAME.fullmatch(name) and name not in args:
            args[name] = value
        elif kind == "expect" and _EXPECT_KEY.fullmatch(name) and name not in expect:
            expect[name] = value
        else:
            return None
    if image is None or not expect:
        return None
    return {"image": image, "args": args, "expect": expect}


def version_mismatches(expect, versions):
    """``[(key, pinned, recorded)]`` for each pinned key the image does not carry as pinned.

    ``recorded`` is None where the image does not record the key at all. Keys the
    image records beyond the pin are not a mismatch: the pin names what decides a
    result, and the image may say more.
    """
    return [(key, value, versions.get(key))
            for key, value in expect.items() if versions.get(key) != value]


def expect_lines(versions):
    """An image's recorded versions as pin lines, in the order the image wrote them."""
    return "\n".join(f"expect {key} {value}" for key, value in versions.items())


def recorded_image(tree):
    """The image ID this working tree's runs were checked against, or None."""
    try:
        value = (Path(tree) / IMAGE_RECORD).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def record_image(tree, image_id):
    path = Path(tree) / IMAGE_RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(image_id + "\n", encoding="utf-8")


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def image_digest(image):
    r = _run(["docker", "image", "inspect", "--format", "{{json .Id}}", image])
    if r.returncode != 0:
        return None
    return json.loads(r.stdout.strip())


def _split_platform(text):
    """``linux/amd64`` -> ``{"os": "linux", "arch": "amd64"}``; anything else None."""
    os_name, sep, arch = text.strip().partition("/")
    if not sep or not os_name or not arch:
        return None
    return {"os": os_name, "arch": arch}


def host_platform():
    """The platform the container runtime runs on, or None when it cannot be read.

    From ``docker version``, not ``docker info``. The two answer in different
    vocabularies -- ``docker version`` gives the runtime's own ``amd64``/``arm64``,
    ``docker info`` gives the kernel's ``x86_64`` -- and the image side answers in
    the first one. Reading the second would make every comparison a mismatch and
    report emulation on a native host.
    """
    r = _run(["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}}"])
    return _split_platform(r.stdout) if r.returncode == 0 else None


def image_platform(image):
    """The platform the image was built for, or None when it cannot be read."""
    r = _run(["docker", "image", "inspect", "--format",
              "{{.Os}}/{{.Architecture}}", image])
    return _split_platform(r.stdout) if r.returncode == 0 else None


def platform_block(host, image):
    """What the run ran on: both platforms, and whether one is emulating the other.

    ``emulated`` is stated as a value rather than left for a reader to derive from
    the pair. It is ``null`` -- not ``false`` -- when either side is missing:
    "unknown" and "not emulated" are different answers, and a run that cannot say
    which one it is must not read as the reassuring one.
    """
    emulated = None if host is None or image is None else host != image
    return {"host": host, "image": image, "emulated": emulated}


def platform_note(platform):
    """The one line the person needs about the platform, or None when there is none.

    Split out from ``main`` so it can be exercised without a host of the other
    architecture: on any one machine only one of these branches is ever reached,
    and an unreached branch is where a name that does not exist survives.
    """
    if platform["emulated"] is True:
        img, host = platform["image"], platform["host"]
        return (f"the image is {img['os']}/{img['arch']} and this host is "
                f"{host['os']}/{host['arch']}, so the toolchain runs under "
                f"emulation. It works, but it is not the same execution as a "
                f"native host; the run records both platforms so a later reader "
                f"can tell.")
    if platform["emulated"] is None:
        missing = " and ".join(k for k in ("host", "image") if platform[k] is None)
        return (f"the {missing} platform could not be read, so this run cannot "
                f"say whether the toolchain ran under emulation.")
    return None


def parse_versions(text):
    versions = {}
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            versions[k.strip()] = v.strip()
    return versions


def image_versions(image_id):
    """What the image recorded about itself at build time, or {} when it cannot be read."""
    # The one container started outside containers/run.sh, so it carries the same
    # limits run.sh gives every tool container: no network (only the five fetch
    # scripts get one), no capabilities, and the caller's user.
    r = _run(["docker", "run", "--rm", "--network", "none",
              "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
              "-u", f"{os.getuid()}:{os.getgid()}",
              image_id, "cat", "/opt/toolchain-versions.txt"])
    return parse_versions(r.stdout) if r.returncode == 0 else {}


def report_mismatch(wrong, versions, image_id, built, pin):
    """Say which versions differ and what to do, on stderr.

    Told only that something differs, a person on another machine carries the run
    through by agreeing to ignore the check -- which, left standing, teaches that
    the pin is optional and so empties it of meaning. So this names each key with both
    values, and the way back.
    """
    lines = [f"preflight: image {image_id} does not carry the pinned versions:"]
    for key, pinned, recorded in wrong:
        lines.append(f"  {key}: pinned {pinned!r}, image "
                     f"{'does not record it' if recorded is None else repr(recorded)}")
    keys = {key for key, _, _ in wrong}
    if "platform" in keys and pin["expect"].get("platform"):
        lines.append(
            f"The image was built for another CPU architecture. Build it for the "
            f"pinned one -- it runs through emulation, which works and is slower:\n"
            f"  PLATFORM={pin['expect']['platform']} sh containers/build.sh")
    lists = sorted(k for k in keys if k.endswith("_packages"))
    if lists:
        lines.append(
            "A *_packages value is the SHA-256 of the image's full package list; to "
            "see which packages differ, compare /opt/toolchain-packages/ in the image "
            f"(docker run --rm {image_id} ls /opt/toolchain-packages) with a build "
            "of this set's recipe.")
    if built:
        lines.append(
            "This image was just built from this set's recipe, which fixes every "
            "input, so it should carry the pinned versions. That it does not means "
            "an input outside the recipe's control has changed. Report it to the "
            "tool's maintainers with the lines above; do not relax the check.")
    else:
        lines.append(
            "The image under that tag was built from another version of this set, "
            "or before the set was updated. Rebuild it from this set's recipe:\n"
            "  sh containers/build.sh\n"
            "Do not relax the check: it is the whole of what lets a run say which "
            "tools produced its result.")
    print("\n".join(lines), file=sys.stderr)


def print_expect(args):
    """``--print-expect``: an image's recorded versions as the pin's expect lines."""
    image = args.image
    if image is None:
        pin = read_pin(args.pin_file)
        image = pin["image"] if pin else _pin_image_line(args.pin_file)
    if not image:
        print(f"preflight: no image named and none in {args.pin_file}", file=sys.stderr)
        return 2
    digest = image_digest(image)
    if digest is None:
        print(f"preflight: image {image} not present", file=sys.stderr)
        return 2
    versions = image_versions(digest)
    if not versions:
        print(f"preflight: image {digest} records no versions", file=sys.stderr)
        return 2
    print(expect_lines(versions))
    return 0


def _pin_image_line(path):
    # The owner asks for expect lines when the pin has none yet, which read_pin
    # rejects as not whole; the image line alone is enough to find the image.
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.startswith("image "):
                return line[len("image "):]
    except OSError:
        pass
    return None


def default_build_script():
    # containers/ sits inside the plugin root, so it travels with an install;
    # anywhere further out, an installed plugin would have no build script at all.
    return str(plugin_root() / "containers" / "build.sh")


def plugin_root():
    # scripts/ -> orchestrator skill -> skills/ -> plugin root
    return Path(__file__).resolve().parents[3]


WORKSPACE_MARKER = ".utadoli-prepared"


def inside(directory, root):
    """Whether ``directory`` is ``root`` or below it, by real paths."""
    try:
        directory, root = Path(directory).resolve(), Path(root).resolve()
    except OSError:
        return False
    return directory == root or root in directory.parents


def where_it_runs(root=None, cwd=None):
    """Which of the three places this run is being started from.

    The leak is closed by copying the runtime-visible set into a workspace and
    running there. The copy holds, but **the isolation is undone by opening
    the session in the wrong directory**: from a home directory the repository is
    still readable and the workspace's own permissions do not apply. Where such
    a run holds, what holds it is discipline, not the mechanism.

    Two facts decide it, and the pair is what makes the answer usable:

      the tools    are they a prepared copy (marker beside the copied set) or the
                   repository's own?
      the shell    is the current directory inside that same workspace?

    Hence: ``in-workspace`` (copy, and the shell is inside it) / ``outside-workspace``
    (copy, but the shell is elsewhere -- the repository is in reach) /
    ``in-repository`` (the repository's own tools) / ``installed`` (neither marker
    nor repository, which is what an installed plugin looks like -- **not stopped**,
    because an installed plugin already sees only what ships).

    The two roots are not the same level. Beside a prepared set the marker sits one
    level above the plugin root; in the repository the plugin sits under
    ``plugins/``, so the repository's own signs are two levels above. Reading both
    from one level would call the repository an install and let it through.
    """
    root = Path(root) if root else plugin_root()
    cwd = Path(cwd) if cwd else Path.cwd()
    # The marker sits beside the plugin root, one level above it -- the same
    # place ``copied_commit`` reads it from.
    copy_root = root.parent
    if (copy_root / WORKSPACE_MARKER).exists():
        return ("in-workspace" if inside(cwd, copy_root)
                else "outside-workspace"), copy_root
    repo_root = root.parent.parent
    # The repository's sign is the workspace preparer beside it: it ships in every
    # published copy of the repository, a download without .git included, and an
    # installed plugin never has it, since an install carries only this set.
    if ((repo_root / "scripts" / "prepare_workspace.py").exists()
            or (repo_root / ".git").exists()):
        return "in-repository", repo_root
    return "installed", copy_root


def git_commit(root):
    """The plugin repo's HEAD commit, or None when git is unavailable / not a repo."""
    if shutil.which("git") is None:
        return None
    r = _run(["git", "-C", str(root), "rev-parse", "HEAD"])
    return r.stdout.strip() if r.returncode == 0 else None


def copied_commit(root):
    """The commit this copy of the plugin was taken from, per the copy's marker.

    Where the plugin is a copy rather than a clone -- a prepared workspace, and an
    installed plugin later -- ``git`` has nothing to answer, so the version of the
    makers would go unrecorded. Whoever made the copy knew it, and writes it into
    the marker beside the copied set; this reads it back. Absent marker, absent
    line or the placeholder ``unknown`` all mean the same as git's silence: None.
    """
    marker = root.parent / WORKSPACE_MARKER
    try:
        text = marker.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("source-commit:"):
            value = line.split(":", 1)[1].strip()
            return value if value and value != "unknown" else None
    return None


def plugin_version(root):
    """The plugin's declared version, or None when its manifest cannot be read.

    Read, not derived. It is the one part of the provenance a person can say out
    loud, and it needs no git -- so a copy that is not a clone, where the commit
    goes unrecorded, still records which release it came from.
    """
    path = Path(root) / ".claude-plugin" / "plugin.json"
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("version") or None
    except (OSError, ValueError):
        return None


def pipeline_provenance(root=None):
    """Record the maker provenance once: a content hash of every
    pipeline transform script under ``skills/*/scripts/`` (relative to the plugin
    root, so each path maps back to its stage), plus
    the commit when it can be established -- from git where the plugin sits in a
    clone, from the copy's marker where it does not. Not a freshness key -- each
    stage's key folds its own ``skill`` component (combine_inputs_hash.py) -- but
    the provenance of the makers the run was opened with and the run-crossing
    version key.

    Beside those, the three a person follows: the declared version, the
    folded ``scripts_hash``, and ``commit_source`` -- ``git`` or
    ``workspace-marker``, or ``None`` where neither could answer."""
    root = plugin_root() if root is None else Path(root)
    scripts = {}
    skills_dir = root / "skills"
    if skills_dir.is_dir():
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            sdir = skill_dir / "scripts"
            if not sdir.is_dir():
                continue
            for path in sorted(sdir.glob("*.py")):
                if path.is_file() and not path.is_symlink():
                    rel = path.relative_to(root).as_posix()
                    scripts[rel] = "sha256:" + hash_file_hex(path)
    commit, commit_source = git_commit(root), "git"
    if commit is None:
        commit, commit_source = copied_commit(root), "workspace-marker"
    if commit is None:
        commit_source = None
    return {
        "plugin_version": plugin_version(root),
        "commit": commit,
        "commit_source": commit_source,
        "scripts_hash": scripts_hash(scripts),
        "scripts": scripts,
    }


def scripts_hash(scripts):
    """One value for the whole set of transform scripts.

    The dictionary of per-script hashes is what a machine compares; this is what a
    person can hold. Folded by ``hash.hash_entries_hex``, the same rule a directory
    tree is folded by, so the two cannot drift apart. The ``sha256:`` prefix comes
    off each entry first: the rule takes bare hex, and a tree hash of the same
    files has to come out the same.
    """
    return "sha256:" + hash_entries_hex(
        (rel, h.split(":", 1)[-1]) for rel, h in scripts.items())


def provenance_note(prov, place=None):
    """The one line the person needs about the provenance, or None when there is none.

    Only the commit can go missing: the version is read from a file that travels
    with the plugin, and the script-set hash is computed from the scripts
    themselves. So this says which half is absent, and how to have it next time --
    a note that only reports a gap leaves the reader to find the remedy.

    An installed set gets None. It has neither a repository nor a workspace marker
    around it, and neither an install nor a handoff archive carries the commit, so
    nothing the person can do supplies it. A note there would be one they read on
    every run and can act on in none; the version and the script-set hash trace
    the run, and the record already holds the null ``commit``.
    """
    if prov["commit"] is not None or place == "installed":
        return None
    version = prov["plugin_version"] or "(unreadable)"
    head = (f"the makers' commit could not be established, so this run records "
            f"which scripts it used but not where they came from. Version {version} "
            f"and the script-set hash are recorded either way.")
    return (f"{head} To record the commit as well: commit this repository before the "
            f"run, or, in a prepared workspace, put the source commit in the workspace "
            f"marker.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="preflight.py")
    ap.add_argument("--image", help="the tag to look up (default: the pin's)")
    ap.add_argument("--pin-file", default=str(PIN_FILE))
    ap.add_argument("--build", action="store_true", help="build the image if absent")
    ap.add_argument("--print-expect", action="store_true",
                    help="print the image's recorded versions as the pin's expect "
                         "lines, and check nothing")
    args = ap.parse_args(argv)

    if args.print_expect:
        return print_expect(args)

    # Before anything else: is this being run from the right place? A run started
    # elsewhere can reach the repository, which is the leak the workspace closes.
    place, copy_root = where_it_runs()
    if place == "outside-workspace":
        print(f"preflight: these tools were assembled for the tree at {copy_root}, "
              f"but this session is outside it ({Path.cwd()}) -- stopping. "
              f"From out here whatever sits around that tree is "
              f"readable, and its own permissions do not apply, so this run would "
              f"see more than the set it is supposed to work from. Open the session "
              f"in that tree instead:\n  cd {copy_root}", file=sys.stderr)
        return 3
    if place == "in-repository":
        print(f"preflight: this is the repository that builds the tool "
              f"({copy_root}), not the set the tool ships as -- stopping. "
              f"A run here would see the rest of the repository "
              f"and every earlier run, which an installed plugin never sees, so it "
              f"could not show it worked from what ships alone. Install the "
              f"plugin and start the session in an empty directory outside this "
              f"clone. From the clone, this makes the two files to install, in "
              f"~/utadoli-handoff (the README's \"Install from files\" says the "
              f"rest):\n  python3 scripts/pack_handoff.py", file=sys.stderr)
        return 3

    # Not from the home directory or `/`. `containers/run.sh` already refuses to
    # mount either, and the record this writes is what turns the set's hooks on
    # for the tree it sits in (`upstream_places.workspace_of`): written there,
    # it would hold every session opened under it, the person's unrelated work
    # included (outside a run's tree nothing is stopped).
    here = Path.cwd().resolve()
    home = Path(os.environ.get("HOME") or "/nonexistent").resolve()
    if here == Path("/") or here == home:
        print(f"preflight: this session stands in {here}, which is "
              f"{'/' if here == Path('/') else 'the home directory'} -- stopping. "
              f"A run's data goes into the directory the "
              f"session stands in, and the set's hooks hold that whole tree while "
              f"a run is in it. Make a directory for the run, then leave this "
              f"session and start Claude Code there (a `cd` inside the session "
              f"does not move where the set's hooks hold):\n"
              f"  mkdir -p ~/utadoli-runs && cd ~/utadoli-runs && claude", file=sys.stderr)
        return 3

    pin = read_pin(args.pin_file)
    if pin is None:
        print(f"preflight: the pin in {args.pin_file} cannot be read whole (it needs "
              f"one image line, and arg and expect lines each naming its key once "
              f"with a value, at least one expect) -- stopping rather than checking "
              f"against a pin nobody declared", file=sys.stderr)
        return 2
    image = args.image or pin["image"]

    if shutil.which("docker") is None:
        print("preflight: docker not found on PATH (fail-closed)", file=sys.stderr)
        return 2

    digest = image_digest(image)
    built = False
    if digest is None:
        if not args.build:
            print(
                f"preflight: image {image} not present. Build it from this set's "
                f"recipe -- once, it takes a while and needs the network:\n"
                f"  python3 {Path(__file__).resolve()} --build\n"
                f"(containers/README.md, 'Building the image', says what it fetches "
                f"and how to build behind a proxy.)",
                file=sys.stderr,
            )
            return 2
        # Only the plugin's own recipe: this script may run on the host, and a
        # path taken from the command line would let any script run there.
        script = default_build_script()
        r = subprocess.run(["sh", script], capture_output=True, text=True,
                           env={**os.environ, "IMAGE": image})
        if r.returncode != 0:
            print(f"preflight: build failed:\n{r.stderr}", file=sys.stderr)
            return 2
        digest = image_digest(image)
        built = True

    # From here on, by the ID just read rather than the tag.
    versions = image_versions(digest)
    wrong = version_mismatches(pin["expect"], versions)
    if wrong:
        report_mismatch(wrong, versions, digest, built, pin)
        return 3

    tree = Path.cwd()
    earlier = recorded_image(tree)
    if earlier is not None and earlier != digest:
        print(
            f"preflight: this working tree's runs were checked against image {earlier}, "
            f"and {image} is now {digest} -- stopping. Both carry the "
            f"pinned versions, but a run does not change images half way: what it "
            f"recorded about its tools has to hold for every stage. Either put the "
            f"earlier image back under the tag, or start the next run in a new "
            + ("working tree (python3 scripts/prepare_workspace.py --fresh in "
               "the repository that made this one)."
               if place == "in-workspace" else "directory."),
            file=sys.stderr,
        )
        return 3
    record_image(tree, digest)

    platform = platform_block(host_platform(), image_platform(digest))

    block = {
        "container_image": image,
        "container_digest": digest,
        "platform": platform,
        "versions": versions,
        "pipeline_provenance": pipeline_provenance(),
    }
    print(json.dumps(block, indent=2, ensure_ascii=False))

    # Say the gaps on the way past. A condition the person should know about
    # (emulation) and a hole in the record (an unreadable platform, a commit that
    # could not be established) both go to stderr rather than passing for a clean
    # run -- the same discipline as a stage finalized without its start time.
    # Neither stops the run: the gate here is the pinned versions.
    for note in (platform_note(platform),
                 provenance_note(block["pipeline_provenance"], place)):
        if note is not None:
            print(f"preflight: note -- {note}", file=sys.stderr)
    return 0


def main_noting(argv=None):
    """``main``, with an ending other than 0 written to the working tree's
    record of failed calls (``failed_call_lines``): preflight runs on the host,
    not through run.sh's entry, so it writes its own. A usage error argparse
    ends with 2 is written too: it cannot be told from a refusal by its code."""
    args = list(sys.argv[1:] if argv is None else argv)
    cwd = os.getcwd()
    try:
        code = main(argv)
    except SystemExit as done:
        code = done.code if isinstance(done.code, int) else (0 if done.code is None else 1)
        _note(code, args, cwd)
        raise
    _note(code, args, cwd)
    return code


def _note(code, args, cwd):
    try:
        # By its path, not by name: under ``python3 -I`` the script's own
        # directory is not on sys.path.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "failed_call_lines", Path(__file__).resolve().parent / "failed_call_lines.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.append(__file__, code, args, cwd)
    except Exception:  # noqa: BLE001 -- a line not written is not preflight's failure
        pass


if __name__ == "__main__":
    sys.exit(main_noting())
