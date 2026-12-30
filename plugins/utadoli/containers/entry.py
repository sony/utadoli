#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Run one of the set's scripts, and give an exception it did not catch its own ending.

run.sh hands every set script to the toolchain container as
``python3 <set>/containers/entry.py <script> [args...]``.

**Why.** A script that falls over is not a check that found something, but
Python ends an uncaught exception with exit 1 -- the same value most of the set's
checks use for "findings". A tool that falls over is a common way for a run to
stop, and under exit 1 the run cannot record it as a stop of its own kind: the
caller reads the exit code of a check that never ran. 70 is BSD ``sysexits.h``'s
``EX_SOFTWARE`` (an internal software error), a code no script of the set
chooses for itself.

**Falling over is not always the tool's fault.** A script handed a file that is
not there yet, is empty, or is cut short falls over too, and what mends that is
the caller's: run the step that makes the file, then call again. So an exception
ends with **2** (the call can be made again) when nothing says the tool is at
fault and nothing was changed:

  - the exception is one a file or an argument can cause. A module that is not
    there, a name the code does not define and memory running out are never the
    caller's;
  - the script had written, moved or removed nothing in the working tree, and
    had started no other program (a Python audit hook watches; the tree is the
    one place run.sh mounts writable, so nothing else outlives the call);
  - no file it was handed or was reading is one the run's index holds and that is
    now gone or different -- such a file was made and then lost, and making the
    call again does not bring it back;
  - it is not the third time this script falls over at this place, this way,
    over this file. A real fault of the tool falls over again whatever the caller
    mends, and then it stops the run, as it should. The falls are counted in the
    tree's record of failed calls, so in a tree without ``.work/`` nothing can be
    counted and the first one ends with 70.

Any other exception ends with **70**, and the run stops.

**One place for every script.** The scripts that run in the container end in
several different ways (``sys.exit(main(...))``, ``main()``, ...). This entry
covers whatever run.sh runs, so no script needs its own change, and a script
added later is covered as well.

**Nothing else changes.** The script runs as ``__main__`` with its own path in
``__file__``, its own arguments in ``sys.argv``, and its own directory first on
``sys.path`` (where Python puts it when the script is run directly), so its
sibling imports work as they did. Every exit the script chooses comes through
unchanged, a ``SystemExit`` with a message included, and so does Ctrl-C. Only
an exception the script did not catch becomes 2 or 70, with its traceback.

**It writes the ending down.** An ending other than 0 is appended to the working
tree's ``.work/failed-calls.jsonl`` (``failed_call_lines.py`` in the
orchestrator's scripts says what a line holds and why): the exit code the caller
sees is the tool's only when the tool was called alone, and the line holds
however the call was joined. A stopping check that ended 0 is written to
``.work/check-passes.jsonl`` instead, so a later pass can cover an earlier
finding of the same check (``failed_call_lines.py``). Writing never changes the
ending; a set without that module, or a tree without ``.work/``, gets no line.

Exit: the script's own; 2 = it ended in an exception it did not catch and the
call can be made again, or no script named, or no such file; 70 = any other
exception it did not catch. Stdlib only.
"""
import contextlib
import hashlib
import importlib.util
import json
import os
import runpy
import sys
import traceback

SOFTWARE_ERROR = 70
CALL_AGAIN = 2
FALLS_BEFORE_IT_STOPS = 3
PLUGIN = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
LINES = os.path.join(PLUGIN, "skills", "utadoli", "scripts", "failed_call_lines.py")

# What changes the tree without opening a file for writing, by the audit event
# Python raises. A program started by the script may write anything.
_CHANGES = frozenset({"os.rename", "os.remove", "os.rmdir", "os.link", "os.symlink",
                      "os.truncate", "os.chmod", "os.utime"})
_PROGRAMS = frozenset({"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn",
                       "os.fork", "os.forkpty", "sqlite3.connect"})


# Exceptions no file and no argument causes.
_NEVER_THE_CALLERS = (ImportError, NameError, SyntaxError, MemoryError)


class Watch:
    """What the script has done to the working tree so far, and what it read last."""

    def __init__(self, tree):
        self.tree = os.path.realpath(tree)
        self.changed = False
        self.reading = None
        sys.addaudithook(self._hook)

    def _in_tree(self, path, folder=-1):
        """``path`` as a real path when it is in the tree and not the set's own
        code, else None. ``folder`` is the open directory it is relative to
        (how a temporary directory is emptied), -1 for none."""
        try:
            path = os.fsdecode(path)
            if folder >= 0:
                path = os.path.join(os.readlink(f"/proc/self/fd/{folder}"), path)
            real = os.path.realpath(path)
        except (TypeError, ValueError):
            return None  # a file descriptor: its opening was seen
        if "__pycache__" in real.split(os.sep) or real.startswith(PLUGIN + os.sep):
            return None  # the set's own code, being imported
        return real if real.startswith(self.tree.rstrip(os.sep) + os.sep) else None

    def _hook(self, event, args):
        try:
            self._see(event, args)
        except Exception:  # noqa: BLE001 -- raised here, it would end the script; what
            # cannot be told (which folder a path is relative to) counts as a change
            self.changed = True

    def _see(self, event, args):
        if event == "open":
            path, _, flags = args
            path = self._in_tree(path)
            if path is None:
                return
            if os.path.isdir(path):
                return  # a folder cannot be written this way
            if isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT
                                                   | os.O_TRUNC | os.O_APPEND):
                self.changed |= can_be_made(path)
            else:
                self.reading = path
        elif event == "os.mkdir":
            path = self._in_tree(args[0], args[2])
            if path is not None and not os.path.isdir(path):
                self.changed |= can_be_made(path)
        elif event in _CHANGES:
            named = [a for a in args if isinstance(a, (str, bytes, os.PathLike))]
            folders = [a for a in args[len(named):] if isinstance(a, int)]
            if event in ("os.remove", "os.rmdir"):
                self.changed |= self._in_tree(args[0], args[1]) is not None
            elif event == "os.rename":
                self.changed |= any(self._in_tree(n, f) is not None
                                    for n, f in zip(named, folders, strict=False))
            else:
                self.changed |= any(self._in_tree(n) is not None for n in named)
        elif event in _PROGRAMS:
            self.changed = True


def can_be_made(path):
    """Whether the folder ``path`` goes into is there. When it is not, the
    event is of a write about to fail: a mistyped ``--out`` changes nothing."""
    return os.path.isdir(os.path.dirname(path))


def kept_and_lost(path):
    """Whether a run's index holds ``path`` and the file is no longer what it
    holds. An index that cannot be read counts as holding it."""
    folder = os.path.dirname(path)
    while folder != os.path.dirname(folder):
        manifest = os.path.join(folder, "manifest.json")
        if os.path.isfile(manifest):
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            try:
                with open(manifest, encoding="utf-8") as f:
                    files = json.load(f).get("files") or []
                held = [e.get("content_hash") for e in files if e.get("path") == rel]
            except (OSError, ValueError, AttributeError):
                return True
            if not held:
                return False
            try:
                with open(path, "rb") as f:
                    now = "sha256:" + hashlib.sha256(f.read()).hexdigest()
            except OSError:
                return True
            return now not in held
        folder = os.path.dirname(folder)
    return False


def handed(args, cwd):
    """Every argument read as a path: the word itself, and a ``name=value``'s value."""
    out = []
    for arg in args:
        for word in {arg, arg.partition("=")[2]}:
            if word and not word.startswith("-") and "\0" not in word:
                out.append(os.path.realpath(os.path.join(cwd, word)))
    return out


def what_it_read(error, watch, cwd):
    """The file the script fell over, as far as it can be told: the one the
    exception names, or the last one it opened to read."""
    if isinstance(error, OSError) and isinstance(error.filename, (str, bytes)):
        return os.path.realpath(os.path.join(cwd, os.fsdecode(error.filename)))
    return watch.reading


def state_of(path):
    """What is wrong with the file at a glance, in words."""
    if not can_be_made(path):
        return "is not there, nor is its folder"
    if not os.path.exists(path):
        return "is not there"
    if os.path.isfile(path) and os.path.getsize(path) == 0:
        return "is empty"
    return "is there; it may be cut short, or not the file this call needs"


def shown(path):
    """The path as it may be printed. A file's name can be upstream's own words,
    and what is printed reaches the model: a name with a space in it, or a long
    one, is named by its folder alone."""
    if len(path) <= 200 and not any(c.isspace() for c in path):
        return path
    folder = os.path.dirname(path)
    if len(folder) <= 200 and not any(c.isspace() for c in folder):
        return f"a file under {folder or '.'}/ (its name is not printed)"
    return "a file whose name is not printed"


def fault_of(error, path, cwd):
    """How the script fell over: the exception's type, the innermost place in
    the set it came through, and the file. Not the exception's words."""
    at = None
    for frame in traceback.extract_tb(error.__traceback__):
        name = os.path.realpath(frame.filename)
        if name.startswith(PLUGIN + os.sep) and name != os.path.realpath(__file__):
            at = f"{os.path.relpath(name, PLUGIN)}:{frame.lineno}"
    return {"type": type(error).__name__, "at": at,
            "reading": shown(os.path.relpath(path, cwd)) if path else None}


def lines_module():
    spec = importlib.util.spec_from_file_location("failed_call_lines", LINES)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fell_over(script, error, watch, args, cwd):
    """The ending of an exception the script did not catch: 2 or 70."""
    path = what_it_read(error, watch, cwd)
    fault = fault_of(error, path, cwd)
    code, falls = SOFTWARE_ERROR, 0
    with contextlib.suppress(Exception):  # what cannot be told stays the tool's fault
        if not watch.changed and not isinstance(error, _NEVER_THE_CALLERS) \
                and os.path.isdir(os.path.join(cwd, ".work")) and not any(
                kept_and_lost(p) for p in handed(args, cwd) + ([path] if path else [])):
            falls = 1 + lines_module().times_fallen_over(cwd, os.path.abspath(script), fault)
            if falls < FALLS_BEFORE_IT_STOPS:
                code = CALL_AGAIN
    traceback.print_exception(type(error), error, error.__traceback__)
    name = os.path.basename(script)
    if code == CALL_AGAIN:
        about = (f"The file it was at, {fault['reading']}, {state_of(path)}. "
                 if path else "")
        print(f"entry.py: {name} fell over before it wrote anything -- exit "
              f"{CALL_AGAIN}: the call can be made again, and this is not a stop. "
              f"{about}Run the step that makes what this call reads (again, if it "
              f"ran), or correct the path, then make this call again. Do not mend "
              f"by hand a file one of the set's scripts writes. If it falls over "
              f"the same way {FALLS_BEFORE_IT_STOPS} times in a row, it is the tool's fault "
              f"and ends with {SOFTWARE_ERROR}", file=sys.stderr)
    else:
        again = (f", the same way {falls} times" if falls >= FALLS_BEFORE_IT_STOPS else "")
        print(f"entry.py: {name} ended in an exception it did not catch{again} -- "
              f"exit {SOFTWARE_ERROR}: a fault in the tool, not a finding of a "
              f"check", file=sys.stderr)
    note(script, code, args, cwd, fault)
    return code


def note(script, code, args, cwd, fault=None):
    """Append the ending to the tree's record (in ``cwd``, where the script was
    started: a script may change directory); never in the script's way. A 0
    is handed on too: the module writes it only where something reads it."""
    try:
        lines_module().append(os.path.abspath(script), code, args, cwd, fault)
    except Exception:  # noqa: BLE001 -- a line not written is not the script's failure
        pass


def ending(exit_code):
    """The process ending a ``SystemExit`` gives, as Python makes it."""
    if exit_code is None:
        return 0
    if isinstance(exit_code, int):
        return exit_code
    return 1


def main(argv):
    if not argv:
        print("entry.py: usage: entry.py <script.py> [args...]", file=sys.stderr)
        return 2
    script = argv[0]
    if not os.path.isfile(script):
        print(f"entry.py: no such script: {script}", file=sys.stderr)
        return 2
    args, cwd = list(argv[1:]), os.getcwd()
    sys.argv = list(argv)
    sys.path[0] = os.path.dirname(os.path.abspath(script))
    watch = Watch(cwd)
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as done:
        note(script, ending(done.code), args, cwd)
        raise
    except KeyboardInterrupt:
        raise
    except BaseException as error:  # noqa: BLE001 -- the one thing this entry exists for
        return fell_over(script, error, watch, args, cwd)
    note(script, 0, args, cwd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
