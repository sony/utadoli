#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Entry hook: keep upstream text away from the orchestrator and the stage
subagents, by stopping a tool call that would read it.

The orchestrator and the stage subagents do not read text that came from
upstream except through a script that quotes it from a place the run recorded,
and **that is held by this hook, not by the instructions** -- an instruction
alone is not relied on to hold it, because an orchestrator can open upstream
files at steps no skill told it to. The hook is called by the
harness before every tool call, the subagents' included, so it holds whether
or not the model remembered.

**Who is calling.** The harness puts `agent_type` in the input of a call made
inside a subagent (`<plugin>:<agent>` for one the set defines, the agent type
otherwise) and leaves the field out for the main session, which is the
orchestrator (checked by hand on Claude Code 2.1.312). So: no `agent_type` ->
the orchestrator; the upstream reader's type (`agents/upstream-reader.md`) ->
the reader; any other `agent_type` -> a subagent, held to the stage subagent's
rules.

**The reader reads upstream text and does nothing else.** Its definition gives
it Read, Grep and Glob, and nothing that runs or writes (the `tools` field
is where that is laid down); this hook lets those through
wherever a run reads (below) and stops every other tool the reader calls, so a
definition that came to list one more tool would still hold nothing that acts.
What the reader returns is checked by its exit hook (`excerpt_check.py`).
A call to the reader is not stopped but rewritten to run in the foreground
(`foreground` below), so that its result passes the result hook that replaces
it (`reader_result.py`).

**Which tools.** The hook is called for every tool (`hooks.json` matches
`*`), and inside a workspace it lets through only the tools named in
ALLOWED_TOOLS below and stops the rest -- the same rule, applied to the kind
of tool. A tool the list does not name can bring outside text into the run (WebFetch, WebSearch, an MCP
tool), carry the workspace's contents out, or run a command past the Bash rule
below (Monitor). The list holds four kinds: the tools a run calls (Bash,
Read, Agent, Write, Skill), the tools this hook judges the
content of, the harness's own bookkeeping, which reads no file and reaches
nothing outside, and SubagentHandback, the tool Claude Code gives a subagent
in auto mode to hand its report back. A stage subagent's report is its
result-meta, written by a role this hook keeps from reading upstream text;
stopped, it never arrives and the subagent ends without a report. The upstream
reader is not given it: its report is upstream text, and only its final
message passes through its exit hook before anything of it moves on.
Skill is let through only for the set's own skills (`utadoli:`),
so that a skill loaded from an upstream tree's `.claude/skills` cannot
be called. The kind of subagent is not named: the calls inside a subagent come
to this hook too (checked on Claude Code 2.1.318: the `web-fetch` subagent's
WebFetch call arrived with `agent_type: web-fetch`), so naming kinds would add a
step and no protection.

**What is stopped**, inside a run's working tree and nowhere else -- the
directory the session was opened in, when the set has written a run's data
there (``upstream_places.session_workspace``). The same answer
the set's other hooks use, and it needs no marker, so an installed set holds
exactly as a prepared workspace does; a session with no run below it is left
alone:

  any tool      not in ALLOWED_TOOLS, and Skill for a skill outside the set.
  Read          a file in an upstream place of a run, or one of the four mixed
                records (`upstream_places.py`); the records are read with
                `show_record.py`, which leaves the upstream fields out.
  Grep          the same files, and any directory with them below it, when it
                would print lines (`output_mode: content`); listing the files
                that match and counting are left, since neither prints a line.
  Write, Edit   anything outside the places a model may write (below).
  Bash          every command that is not one of the allowed shapes, a write
                (a redirection, `tee`, `rm`, `mkdir`, `touch`) outside the
                places a model may write, and `containers/run.sh --build` in
                the background: the names the build leaves are checked as that
                call ends (`check_names.py`).
  any read      of a place outside the ones a run reads (below), whatever the
                tool -- Read, Grep, Glob, a command that prints a file or lists
                names -- and a command that prints a value the string does not
                settle (`echo $TOKEN`, a bare `export` or `set`); and, while
                stage 4 trace's build runs, of its work area or any directory
                above it. `containers/run.sh --build` marks the build under
                `.work/unchecked-names/` until it has checked the names, so a
                call moved to the background while it runs -- which returns
                before the check -- leaves nothing to list
                (`unchecked_refused`).

**Where a run reads**: the working tree, the set's own directory and the
temporary directory, and nothing else -- the same shape as the writing rule.
The person's other files are not upstream text, but their names and contents
would enter the run's context and the conversation record: their home, other
work, Claude Code's own records of this and earlier conversations, the
credentials a run is opened with. Listing names counts as reading: `find /`
prints the names of everything the account can see. The run's steps need none
of it; a file the person wants used is copied into the working tree first.
This holds for every role, the upstream reader included.

**Where a model may write**: a run's draft places -- its `.staging/` and
`.side/`, and before the run's directory exists the run-up's `.work/stage-meta/_runup/` -- and the temporary
directory, and nothing else. The places a run keeps (the manifest, the stage
results, `checks/`, `overrides/`, `report/`, `screens/` ...) are written by the
set's writer scripts, which run inside the toolchain container
(`containers/run.sh`); so are the stopped-names records under
`.staging/tmp/stopped-names/`, which this hook trusts. The rule names the
places that are allowed and stops every other one, so a place the run adds
later is kept until someone allows it. It is judged on the real place, links
resolved, so a link in `.side/` pointing at the manifest is the manifest. A
write whose place the string does not settle stops.

**Bash is judged by allowed shapes, not by a list of dangerous ones** (the same
decision: decide what is allowed and stop the rest). A command string is split
into its simple commands -- through `;`, `&&`, `|`, newlines, `$( )` and
backticks, with quotes and here-documents read as the shell reads them -- and
each must be one of:

  - `containers/run.sh` with one of the set's own scripts (`python3
    <script>`), the scripts being read-only towards upstream text,
    except the one that quotes it to the person (`render_excerpt.py`), which
    no role runs -- the display hook builds its block from a marker, on the
    person's screen only; `scancode` writing its result to a draft place;
    `esstra show` and a `--version`; and `containers/run.sh --build <dir>`,
    which runs stage 4 trace's build steps and writes what they print to a log;
  - on the host, only the two scripts that cannot run in the container,
    `effort.py` (section 0, before there is an image) and `preflight.py` (it
    drives docker itself). Every other script of the set writes or may write
    what the run keeps, and runs where the container's limits hold (none of
    them needs the host);
  - a command that prints no file's content: `ls`, `echo`, `sha256sum`, `wc`,
    `mkdir`, `find` without `-exec` ... (on the host only: in the container
    the work tree is writable and nothing judges where), on places a run
    reads -- for `find` its starting points, for the others every operand,
    a wildcard judged by the directory it lists, no operand meaning where
    the shell stands;
  - a filter -- `cat`, `head`, `grep`, `sort` ... -- reading what an allowed
    command piped to it, or a file the string names outright that is neither
    in an upstream place nor a mixed record (the Read tool's own rule, on the
    same path; see FILTERS below);
  - `sed` printing a range of lines (`sed -n '10,20p' <file>`), under the same
    rule for the file.

Anything else stops: `cat` of an upstream file, of a place a run does not
read, or of a path the string does not settle (a variable, a wildcard), a
listing whose place the string does not settle, `echo` or `printf` of a
variable the string does not set (the exit status `$?` and a `for` loop's
variable are settled), a bare `export`, `set` or `declare`, any other `sed`, `awk`, an inline or heredoc
Python, `sh -c`, `cp`, `docker` (docker runs only through
`containers/run.sh`), and a command whose script path cannot be told from the
string (a variable set outside it). A redirection reading from an upstream place
stops too, and one writing outside the places a model may write.

**What this does not hold**: it judges the string the model typed, so a script that printed upstream text would carry it past -- which is
why the set's scripts do not print it. The text in a subagent's final message
reaches the orchestrator without a tool call this hook sees; for the upstream
reader the result hook replaces it, and the stage subagents do not read
upstream text in the first place.

Contract (Claude Code ``PreToolUse``): read the event JSON on stdin; to stop a
call, print ``hookSpecificOutput`` with ``permissionDecision: "deny"`` and the
reason, which the model reads; print nothing to let it through. **Inside a
workspace this fails closed**: an input it cannot judge is stopped, with the
reason. Outside one it judges only what `where_a_run_opens` and
`upstream_named_outside` say, and lets the rest through, so the person's other
work is not stopped.
"""
import glob
import json
import os
import re
import sys
import tempfile
from pathlib import Path

# The installed copy stays byte for byte what was installed, so it can be
# compared with the archive it came from:
# no bytecode is written into it, by this process or the scripts it starts.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
SCRIPTS = PLUGIN / "skills" / "utadoli" / "scripts"
RUN_SH = PLUGIN / "containers" / "run.sh"
sys.path.insert(0, str(SCRIPTS))
from upstream_places import (RUNS, IMAGE_RECORD, UNCHECKED_NAMES,  # noqa: E402
                             classify, holds_a_run, session_workspace, _run_dir)
from check_names import STOPPED_DIR  # noqa: E402

# Where a model may write (see "Where a model may write" above): a run's draft
# places, the temporary directory, and the devices a shell writes to.
DRAFT_PLACES = frozenset({".staging", ".side"})
# The run-up's working directory, before the run's own directory exists
# (the orchestrator's SKILL.md, the working files): a draft place too.
RUNUP = (".work", "stage-meta", "_runup")
DEVICES = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"})
# The set's scripts a model may run on the host; every other one runs through
# containers/run.sh. Both sit in the orchestrator's scripts/.
HOST_SCRIPTS = frozenset({"effort.py", "preflight.py"})
# scancode's options that name a file it writes.
SCANCODE_OUTPUTS = frozenset({
    "--json", "--json-pp", "--json-lines", "--yaml", "--csv", "--html",
    "--html-app", "--spdx-rdf", "--spdx-tv", "--cyclonedx", "--cyclonedx-xml",
    "--debian", "--custom-output", "--output-json", "--output-json-pp",
    "--output-csv", "--output-html", "--output-spdx-rdf", "--output-spdx-tv",
})
# esstra's subcommands a model may run itself: the ones that only read. Writing
# a record into a binary (`esstra update`) is the embedding script's.
ESSTRA_READS = frozenset({"show", "--version", "--help", "-h"})

# Scripts of the set that print upstream text on purpose. The block goes to the
# person's screen through the display hook, which builds it from a marker;
# run by a model, its output would be the block in that model's context. So no role runs them.
HOOK_ONLY_SCRIPTS = frozenset({"render_excerpt.py"})
# The one subagent that reads upstream text, and the tools it reads with.
READER = "utadoli:upstream-reader"
READER_TOOLS = frozenset({"Read", "Grep", "Glob"})
# The tools the orchestrator and the stage subagents may call inside a
# workspace; every other tool is stopped (see "Which tools" above). When Claude
# Code renames a tool, the new name stops until it is added here, and the run
# shows why.
ALLOWED_TOOLS = frozenset({
    # what the runs called
    "Bash", "Read", "Write", "Agent", "Skill",
    # what this hook judges the content of (Glob returns names only, as `ls`
    # and `find` do under the Bash rule)
    "Grep", "Glob", "Edit", "MultiEdit", "NotebookRead", "NotebookEdit",
    # the harness's own bookkeeping: reads no file, reaches nothing outside
    "TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch",
    # how a stage subagent hands its report back in auto mode; never the
    # reader's (see "Which tools" above)
    "SubagentHandback",
})
SET_SKILL_PREFIX = "utadoli:"
# A call that runs stage 4 trace's build container.
BUILD_CALL = re.compile(r"run\.sh['\"]?\s+--build\b")

# Commands that print no file's content. `find` is here without the options
# that run another command or write a file; `rm`, `mkdir`, `touch` are here with
# their targets kept out of the shipped set.
HARMLESS = frozenset({
    "cd", "echo", "printf", "ls", "pwd", "date", "sleep", "true", "false", ":",
    "test", "[", "mkdir", "touch", "rm", "rmdir", "sha256sum", "sha1sum",
    "md5sum", "wc", "stat", "du", "df", "basename", "dirname", "realpath",
    "readlink", "which", "nproc", "uname", "id", "whoami", "export", "unset",
    "set", "exit", "return", "wait", "seq", "find",
})
FIND_STOPPED = frozenset({"-exec", "-execdir", "-ok", "-okdir", "-fprint",
                          "-fprint0", "-fprintf", "-fls", "-delete"})
# Commands among HARMLESS that print what is at the places they are given --
# names, sizes, hashes, counts, where a link points. Their operands are judged
# as reads (see "Where a run reads" above). An option's value read as a place
# is relative and lands where the shell stands, so it is not told apart.
LISTERS = frozenset({"ls", "stat", "du", "realpath", "readlink", "sha256sum",
                     "sha1sum", "md5sum", "wc", "find"})
# Of those, the ones that, given no place, list where the shell stands.
LIST_HERE = frozenset({"ls", "du", "find"})
# find's options that come before its starting points.
FIND_LEADING = re.compile(r"^-(?:[HLP]|D|O\d*)$")
# Commands that, with no name after them, print every variable of the shell
# -- the credentials a run is opened with among them.
PRINT_ALL_VARS = frozenset({"export", "declare", "typeset", "readonly", "local",
                            "set"})
# Variables whose value the shell settles itself: the exit status, a pipeline's
# statuses and the like.
SHELL_SPECIALS = frozenset({"?", "#", "$", "!", "-", "0", "PIPESTATUS", "PWD",
                            "LINENO", "RANDOM", "SECONDS"})
# Filters: each prints what it reads, from its standard input or from the files
# it is given. **A file is allowed when the string names it outright and it is
# not upstream's** -- no variable set elsewhere, no wildcard, and neither an
# upstream place nor a mixed record. That is the Read tool's own rule, applied to
# the same path; stopping `cat SKILL.md` while Read opens it would add a step to
# a run and no protection. The value is how many operands are not files (grep's
# pattern, tr's two sets, jq's program), and the options that take a value.
FILTERS = {
    "head": (0, {"-n", "-c"}),
    "tail": (0, {"-n", "-c"}),
    "cat": (0, set()),
    "sort": (0, {"-k", "-t", "-S", "-T"}),
    "uniq": (0, {"-f", "-s", "-w"}),
    "cut": (0, {"-d", "-f", "-c", "-b"}),
    "tr": (2, set()),
    "nl": (0, {"-w", "-s", "-b", "-v", "-i"}),
    "column": (0, {"-s", "-c", "-t"}),
    "diff": (0, {"-U", "-C", "--label"}),
    "cmp": (0, {"-i", "-n"}),
    "grep": (1, {"-e", "-m", "-A", "-B", "-C", "--max-count", "--regexp",
                 "--include", "--exclude", "--exclude-dir"}),
    "egrep": (1, {"-e", "-m", "-A", "-B", "-C"}),
    "fgrep": (1, {"-e", "-m", "-A", "-B", "-C"}),
    "jq": (1, {"--indent"}),
    "tee": (0, {"-p"}),             # its files are written, not read
}
# Options that make a filter read a file the string does not name as an
# operand, or write one.
FILTER_STOPPED = {
    "grep": {"-f", "--file", "--dereference-recursive", "-d", "--directories"},
    "sort": {"-o", "--output", "--files0-from"},
    "jq": {"-f", "--from-file", "--rawfile", "--slurpfile", "--argfile"},
}
RECURSIVE = frozenset({"-r", "-R", "--recursive"})
WILDCARD = re.compile(r"[*?\[{]")
# `sed` is a filter only in one shape: `sed -n` with a script of line ranges and
# `p` (`'20,40p'`). Any other script can read a file (`r`), write one (`w`) or
# run a command (`e`), so it is not judged; it stops.
SED_RANGE = re.compile(r"^\s*(\d+|\$)(\s*,\s*(\d+|\$))?\s*p\s*"
                       r"(;\s*(\d+|\$)(\s*,\s*(\d+|\$))?\s*p\s*)*;?\s*$")
# Words that open a compound command; the command proper follows them.
LEADING_KEYWORDS = frozenset({"if", "then", "else", "elif", "do", "while",
                              "until", "!", "time", "{"})
CLOSING_KEYWORDS = frozenset({"fi", "done", "}", "esac"})
PYTHONS = re.compile(r"^python3?(\.\d+)?$")
ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


class Stop(Exception):
    pass


# ---------------------------------------------------------------------------
# Reading a Bash command string


SEPARATORS = (";;", "&&", "||", "|&", ";", "|", "&", "(", ")")
REDIRECTIONS = ("&>>", "<<<", "<<-", ">>", "<<", ">&", "<&", "&>", ">|", "<>",
                ">", "<")


class Word:
    """One shell word, as parts: ("lit", text), ("var", name), ("sub", text).
    Single-quoted text is literal; a `$` outside single quotes names a
    variable; `$( )` and backticks are a command substitution."""

    def __init__(self):
        self.parts = []

    def lit(self, text):
        if self.parts and self.parts[-1][0] == "lit":
            self.parts[-1] = ("lit", self.parts[-1][1] + text)
        else:
            self.parts.append(("lit", text))

    def literal(self):
        if all(kind == "lit" for kind, _ in self.parts):
            return "".join(text for _, text in self.parts)
        return None


def _closing(text, i, opening, closing):
    """Index just past the `closing` that matches the `opening` at text[i-1],
    honouring quotes inside."""
    depth = 1
    quote = None
    while i < len(text):
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif c == "\\":
            i += 1
        elif quote == '"':
            if c == '"':
                quote = None
        elif c in "'\"":
            quote = c
        elif text.startswith(opening, i):
            depth += 1
            i += len(opening) - 1
        elif c == closing:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise Stop("an unclosed `$(` or `${`")


def _dollar(text, i, word):
    """Read what follows a `$` at text[i]; return the index after it."""
    nxt = text[i + 1] if i + 1 < len(text) else ""
    if text.startswith("$((", i):
        end = _closing(text, i + 3, "((", ")")
        if not text.startswith(")", end):
            raise Stop("an unclosed `$((`")
        word.lit("0")                         # arithmetic: a number
        return end + 1
    if nxt == "(":
        end = _closing(text, i + 2, "(", ")")
        word.parts.append(("sub", text[i + 2:end - 1]))
        return end
    if nxt == "{":
        end = _closing(text, i + 2, "{", "}")
        inner = text[i + 2:end - 1]
        name = re.match(r"[A-Za-z_][A-Za-z0-9_]*", inner)
        if name and name.group(0) == inner:
            word.parts.append(("var", inner))
        else:
            word.parts.append(("var", "\0" + inner))   # an expansion with an operator
        return end
    name = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[0-9#?$!@*-]", text[i + 1:])
    if name:
        word.parts.append(("var", name.group(0)))
        return i + 1 + len(name.group(0))
    word.lit("$")
    return i + 1


def tokens(text):
    """Split a command string into words and operators, the way the shell
    does. Here-document bodies are dropped (they are data, given as the
    standard input of an allowed command or not at all)."""
    out = []
    word = None
    pending_heredocs = []
    i = 0
    n = len(text)

    def end_word():
        nonlocal word
        if word is not None:
            out.append(("word", word))
            word = None

    while i < n:
        c = text[i]
        if c == "\n":
            end_word()
            out.append(("op", ";"))
            i += 1
            for delimiter, strip_tabs, quoted in pending_heredocs:
                while i < n:
                    end = text.find("\n", i)
                    line = text[i:] if end < 0 else text[i:end]
                    i = n if end < 0 else end + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    # With the delimiter unquoted, the shell runs what the
                    # body substitutes, so a body is data only when it has none.
                    if not quoted and ("$(" in line or "`" in line):
                        raise Stop("a here-document whose body runs a command "
                                   "(quote the delimiter, <<'EOF', to keep it data)")
            pending_heredocs = []
            continue
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "#" and word is None:
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        if c == "\\":
            if text.startswith("\\\n", i):
                i += 2
                continue
            word = word or Word()
            word.lit(text[i + 1:i + 2])
            i += 2
            continue
        if c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise Stop("an unclosed single quote")
            word = word or Word()
            word.lit(text[i + 1:end])
            i = end + 1
            continue
        if c == '"':
            word = word or Word()
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    word.lit(text[i + 1])
                    i += 2
                elif text[i] == "$":
                    i = _dollar(text, i, word)
                elif text[i] == "`":
                    end = text.find("`", i + 1)
                    if end < 0:
                        raise Stop("an unclosed backtick")
                    word.parts.append(("sub", text[i + 1:end]))
                    i = end + 1
                else:
                    word.lit(text[i])
                    i += 1
            if i >= n:
                raise Stop("an unclosed double quote")
            i += 1
            continue
        if c == "$":
            word = word or Word()
            i = _dollar(text, i, word)
            continue
        if c == "`":
            end = text.find("`", i + 1)
            if end < 0:
                raise Stop("an unclosed backtick")
            word = word or Word()
            word.parts.append(("sub", text[i + 1:end]))
            i = end + 1
            continue
        if c in "<>" and text.startswith("(", i + 1):
            raise Stop("a process substitution (`<(` or `>(`)")
        op = next((o for o in REDIRECTIONS if text.startswith(o, i)), None)
        if op is not None:
            # A file descriptor number written against the operator (`2>`).
            if word is not None and word.literal() is not None and word.literal().isdigit():
                word = None
            end_word()
            out.append(("redir", op))
            i += len(op)
            if op in ("<<", "<<-"):
                m = re.match(r"\s*(['\"]?)([A-Za-z0-9_.-]+)\1", text[i:])
                if not m:
                    raise Stop("a here-document without a delimiter")
                pending_heredocs.append((m.group(2), op == "<<-", bool(m.group(1))))
                out.append(("word", _literal_word(m.group(2))))
                i += m.end()
            continue
        op = next((o for o in SEPARATORS if text.startswith(o, i)), None)
        if op is not None:
            end_word()
            out.append(("op", op))
            i += len(op)
            continue
        word = word or Word()
        word.lit(c)
        i += 1
    end_word()
    return out


def _literal_word(text):
    w = Word()
    w.lit(text)
    return w


# ---------------------------------------------------------------------------
# Judging


def braces(word):
    """A word with `{a,b}` expanded the way the shell does, outermost first."""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not m:
        return [word]
    out = []
    for part in m.group(1).split(","):
        out += braces(word[:m.start()] + part + word[m.end():])
    return out


class Judge:
    def __init__(self, role, cwd, workspace):
        self.role = role
        self.workspace = workspace
        self.cwd = Path(cwd) if cwd else None
        self.vars = {"HOME": os.environ.get("HOME", "")}
        # Variables the string itself sets -- a `for` loop's, and an
        # assignment's even when its value is a command's output (that command
        # is judged on its own): printing them prints nothing from the
        # environment.
        self.loopvars = set()
        if os.environ.get("CLAUDE_PLUGIN_ROOT"):
            self.vars["CLAUDE_PLUGIN_ROOT"] = os.environ["CLAUDE_PLUGIN_ROOT"]

    # Values

    def expand(self, word):
        """The word's value, or None when it depends on something the string
        does not settle (a variable set elsewhere, a command's output)."""
        out = []
        for kind, text in word.parts:
            if kind == "lit":
                out.append(text)
            elif kind == "var":
                value = self.vars.get(text)
                if value is None:
                    return None
                out.append(value)
            else:
                return None
        return "".join(out)

    def path(self, value):
        if value is None:
            return None
        if value == "~" or value.startswith("~/"):
            value = self.vars["HOME"] + value[1:]
        elif value.startswith("~"):
            return None                      # another account's home
        p = Path(value)
        if not p.is_absolute():
            if self.cwd is None:
                return None
            p = self.cwd / p
        return Path(os.path.normpath(p))

    def in_set(self, p):
        try:
            return p.resolve() == PLUGIN or PLUGIN in p.resolve().parents
        except OSError:
            return True

    def write_refused(self, p):
        """Why a model may not write `p` (a reason), or None when it may."""
        return write_refused(p, self.workspace)

    def read_refused(self, p):
        """Why a model may not read or list `p` (a reason), or None."""
        return read_refused(p, self.workspace)

    def listed(self, value):
        """The places an operand lists: braces opened, and for a wildcard
        the directory it lists (the part before the first wildcard)."""
        if value is None:
            return [None]
        return [self.path(listed_dir(w)) for w in braces(value)]

    # Command lists

    def judge(self, text):
        saved = []
        command = []
        for kind, item in tokens(text):
            # `[[ ... ]]` holds `&&`, `||` and parentheses of its own.
            in_test = (command and command[0][0] == "word"
                       and command[0][1].literal() == "[["
                       and not (command[-1][0] == "word"
                                and command[-1][1].literal() == "]]"))
            if kind == "op" and not in_test:
                if command:
                    self.command(command)
                command = []
                if item == "(":
                    saved.append((self.cwd, dict(self.vars)))
                elif item == ")" and saved:
                    self.cwd, self.vars = saved.pop()
                continue
            if kind == "op":
                item = _literal_word(item)
                kind = "word"
            command.append((kind, item))
        if command:
            self.command(command)

    def substitutions(self, word):
        """Judge each command substitution in a word as a command list of its
        own, with what the string has settled so far."""
        if word is None:
            return
        for kind, inner in word.parts:
            if kind == "sub":
                Judge(self.role, self.cwd, self.workspace).judge_inner(inner, self)

    def judge_inner(self, text, outer):
        self.vars = dict(outer.vars)
        self.loopvars = set(outer.loopvars)
        self.cwd = outer.cwd
        stream = tokens(text)
        words = [w for k, w in stream if k == "word"]
        redirs = [w for k, w in stream if k == "redir"]
        if not words and "<" in redirs:
            raise Stop("`$(< file)` prints the file")
        self.judge(text)

    def command(self, items):
        words = []
        redirs = []
        it = iter(items)
        for kind, item in it:
            if kind == "redir":
                target = next(it, (None, None))[1]
                redirs.append((item, target))
            else:
                words.append(item)
        for word in words:
            self.substitutions(word)
        for op, target in redirs:
            self.substitutions(target)
            self.redirection(op, target)

        values = [self.expand(w) for w in words]
        # Leading keywords and assignments.
        while values and values[0] in LEADING_KEYWORDS:
            values.pop(0)
            words.pop(0)
        if values and values[0] in CLOSING_KEYWORDS:
            if len(values) > 1:
                raise Stop(f"`{values[1] or '...'}` after `{values[0]}`")
            return
        if values and values[0] == "for":
            if len(values) > 1 and values[1]:
                self.vars.pop(values[1], None)
                # `for t in $TOKEN` carries the environment's value on.
                if all(self.var_settled(t) for w in words[2:]
                       for k, t in w.parts if k == "var"):
                    self.loopvars.add(values[1])
                else:
                    self.loopvars.discard(values[1])
            return
        if values and values[0] in PRINT_ALL_VARS - {"set"}:
            if all(v is not None and v.startswith("-") for v in values[1:]):
                raise Stop(f"`{' '.join(values)}` with no name prints every "
                           "variable of the shell, the credentials the run is "
                           "opened with among them")
            values.pop(0)
            words.pop(0)
        while words and ASSIGNMENT.match(words[0].parts[0][1] if words[0].parts and words[0].parts[0][0] == "lit" else ""):
            name = ASSIGNMENT.match(words[0].parts[0][1]).group(1)
            rest = Word()
            rest.parts = [("lit", words[0].parts[0][1][len(name) + 1:])] + words[0].parts[1:]
            value = self.expand(rest)
            if value is None:
                self.vars.pop(name, None)
            else:
                self.vars[name] = value
            # `X=$TOKEN` carries the environment's value on; `X=$(cmd)` does
            # not (the command is judged on its own).
            if all(self.var_settled(t) for k, t in rest.parts if k == "var"):
                self.loopvars.add(name)
            else:
                self.loopvars.discard(name)
            words.pop(0)
            values.pop(0)
        if not values:
            return
        if values[0] in ("[[",):
            return
        self.simple(values, words)

    def redirection(self, op, target):
        if target is None:
            raise Stop(f"a redirection `{op}` with nothing after it")
        if op in ("<<", "<<-", "<<<", ">&", "<&"):
            return                         # the model's own text, or a descriptor
        value = self.expand(target)
        if op == "<" or op == "<>":
            p = self.path(value)
            if p is None:
                raise Stop("reading from a file whose name the command does not settle "
                           f"(`{op}` with a variable set elsewhere)")
            if classify(p, self.workspace):
                raise Stop(f"reading {p} with `{op}`: that file holds upstream text")
            why = self.read_refused(p)
            if why:
                raise Stop(f"`{op}` {why}")
            return
        why = self.write_refused(self.path(value))
        if why:
            raise Stop(f"`{op}` {why}")

    def simple(self, values, words):
        name = values[0]
        if name is None:
            raise Stop("a command whose name the string does not settle")
        base = os.path.basename(name)
        args = values[1:]

        if PYTHONS.match(base):
            return self.python(args)
        p = self.path(name) if "/" in name else None
        if p is not None and p.suffix == ".py":
            return self.script(p)
        if p is not None and self.same(p, RUN_SH):
            return self.run_sh(args)
        if base in ("bash", "sh") and args and args[0] and not args[0].startswith("-"):
            q = self.path(args[0])
            if q is not None and self.same(q, RUN_SH):
                return self.run_sh(args[1:])
        if "/" in name:
            raise Stop(f"`{name}` is not one of the set's own scripts")
        if base == "cd":
            self.cd(args)
            return
        if base in ("echo", "printf"):
            self.prints_settled(base, words[1:])
        if base in HARMLESS:
            return self.harmless(base, args)
        if base in FILTERS:
            return self.filter(base, args)
        if base == "sed":
            return self.sed(args)
        raise Stop(f"`{base}` is not a command this stage may run")

    def sed(self, args):
        if not args or args[0] != "-n" or len(args) < 2 or args[1] is None \
                or not SED_RANGE.match(args[1]):
            raise Stop("`sed` other than `sed -n '<from>,<to>p'`: its script can read "
                       "or write a file")
        self.filter("cat", args[2:], shown="sed")

    def same(self, p, target):
        try:
            return p.resolve() == target.resolve()
        except OSError:
            return False

    def cd(self, args):
        if not args:
            self.cwd = Path(self.vars["HOME"]) if self.vars["HOME"] else None
        else:
            self.cwd = self.path(args[-1])

    def matches(self, p):
        """The paths a word names: itself, or what its wildcard matches now,
        as the shell would expand it."""
        words = braces(str(p))
        out = []
        for w in words:
            if any(c in w for c in "*?["):
                out += [Path(q) for q in glob.glob(w)] or [Path(w)]
            else:
                out.append(Path(w))
        return out

    def holds_the_run(self, p):
        """Whether removing `p` takes away what turns the hooks on: the
        working tree or a directory above it, its `.work/`, the runs root or
        the image record (`upstream_places.workspace_of`)."""
        try:
            target = p.resolve()
            root = Path(self.workspace).resolve()
        except OSError:
            return True
        keep = {root.joinpath(*RUNS[:1]), root.joinpath(*RUNS),
                root.joinpath(*IMAGE_RECORD)}
        return target == root or target in root.parents or target in keep

    def var_settled(self, text):
        """Whether a variable part (`Word.parts`) has a value the string
        settles: set in it, a loop's, or one the shell settles itself.
        `${!name}` names another variable and is not settled."""
        name = text[1:] if text.startswith("\0") else text
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[0-9?#$!*@-]", name)
        name = m.group(0) if m and not name.startswith("!") else None
        return (name in self.vars or name in self.loopvars
                or name in SHELL_SPECIALS)

    def prints_settled(self, base, words):
        """`echo` and `printf` print only what the string settles: a variable
        set elsewhere is a value from the environment -- the credentials the
        run is opened with among them."""
        for word in words:
            for kind, text in word.parts:
                if kind != "var" or self.var_settled(text):
                    continue
                raise Stop(f"`{base}` of `${text.lstrip(chr(0))}`, a value the "
                           "command does not set: it comes from the environment, "
                           "which holds the credentials the run is opened with. "
                           "Print only what the command itself sets")

    def lists(self, base, args):
        """The places a command that prints names, sizes or hashes is given --
        for `find` its starting points -- each judged as a read."""
        if base == "find":
            operands = []
            rest = list(args)
            while rest and rest[0] is not None and FIND_LEADING.match(rest[0]):
                flag = rest.pop(0)
                if flag == "-D" and rest:
                    rest.pop(0)
            for a in rest:
                if a is not None and (a.startswith("-") or a in ("(", "!", ",")):
                    break
                operands.append(a)
        else:
            operands = []
            options_done = False
            for a in args:
                if not options_done and a == "--":
                    options_done = True
                    continue
                if not options_done and a is not None and a.startswith("-") and a != "-":
                    continue
                operands.append(a)
        if not operands and base in LIST_HERE:
            operands = ["."]
        for a in operands:
            if a == "-":
                continue
            for p in self.listed(a):
                why = self.read_refused(p)
                if why:
                    raise Stop(f"`{base}` {why}")

    def harmless(self, base, args):
        if base == "set" and not args:
            raise Stop("a bare `set` prints every variable of the shell, the "
                       "credentials the run is opened with among them")
        if base in LISTERS:
            self.lists(base, args)
        if base == "find":
            for a in args:
                if a in FIND_STOPPED:
                    raise Stop(f"`find {a}` runs a command or writes a file")
        if base in ("rm", "rmdir", "mkdir", "touch"):
            for a in args:
                if a and not a.startswith("-"):
                    p = self.path(a)
                    # rm is judged by what holds the run first, for its
                    # message; every target then goes through the write rule,
                    # each match of a wildcard on its own.
                    if base in ("rm", "rmdir") and p is not None and any(
                            self.holds_the_run(q) for q in self.matches(p)):
                        raise Stop(f"`{base}` on {a}, which holds this run's "
                                   "record: the hooks of the set hold wherever a "
                                   "run's data is, so removing it would take them "
                                   "off. A run's own working files are removed "
                                   "inside its directory; the tree, `.work/`, the "
                                   "runs root and the image record stay.")
                    targets = [None] if p is None else self.matches(p)
                    for q in targets:
                        why = self.write_refused(q)
                        if why:
                            raise Stop(f"`{base}` {why}")

    def filter(self, base, args, shown=None):
        """A filter's operands past its own (a pattern, a program) are files;
        each must be named outright and hold none of upstream's text."""
        allowed_operands, takes_value = FILTERS[base]
        name = shown or base
        stopped = FILTER_STOPPED.get(base, set())
        operands = []
        pattern_given = False
        recursive = False
        skip = 0
        for a in args:
            if skip:
                skip -= 1
                continue
            if a is None:
                raise Stop(f"`{base}` with an argument the string does not settle")
            if a.startswith("-") and a != "-":
                flag = a.split("=", 1)[0]
                if flag in stopped:
                    raise Stop(f"`{base} {flag}` reads a file the command does not "
                               "name, or writes one")
                if base == "jq" and flag in ("--arg", "--argjson"):
                    skip = 2             # NAME and VALUE
                    continue
                if flag in ("-e", "--regexp"):
                    pattern_given = True
                if base in ("grep", "egrep", "fgrep") and (
                        flag in RECURSIVE or (re.match(r"^-[a-zA-Z]+$", a)
                                              and set(a[1:]) & {"r", "R"})):
                    recursive = True
                if flag in takes_value and "=" not in a and not re.match(r"^-[a-zA-Z]\d+$", a):
                    skip = 1
                continue
            operands.append(a)
        if base in ("grep", "egrep", "fgrep") and pattern_given:
            allowed_operands = 0
        files = operands[allowed_operands:]
        if recursive and not files:
            files = ["."]                 # grep -r with no file searches here
        for f in files:
            if f == "-":
                continue
            if WILDCARD.search(f):
                raise Stop(f"`{name}` given `{f}`: a wildcard names files the string "
                           "does not settle")
            p = self.path(f)
            if p is None:
                raise Stop(f"`{name}` given a file whose name the command does not settle")
            if base == "tee":
                why = self.write_refused(p)
                if why:
                    raise Stop(f"`tee` {why}")
                continue
            found = classify(p, self.workspace)
            if found:
                raise Stop(f"`{name}` reading {f}: {why_upstream(found)}")
            why = self.read_refused(p)
            if why:
                raise Stop(f"`{name}` {why}")

    def python(self, args, inside=False):
        while args and args[0] and args[0].startswith("-"):
            flag = args.pop(0)
            if flag in ("-c", "-m", "-"):
                raise Stop(f"`python3 {flag}`: only the set's own scripts run")
            if flag in ("-W", "-X"):
                args.pop(0) if args else None
        if not args:
            raise Stop("`python3` with no script: it reads its program from the input")
        p = self.path(args[0])
        if p is None:
            raise Stop("a script whose path the command does not settle (a variable "
                       "set outside this command); write the path out, or set the "
                       "variable in the same command")
        self.script(p, inside)

    def script(self, p, inside=False):
        """A set's script: `inside` is through containers/run.sh."""
        try:
            resolved = p.resolve()
        except OSError:
            raise Stop(f"{p} cannot be resolved")
        skills = PLUGIN / "skills"
        if not (resolved.is_file() and resolved.suffix == ".py"
                and resolved.parent.name == "scripts"
                and resolved.parent.parent.parent == skills):
            raise Stop(f"{p} is not one of the set's own scripts")
        if resolved.name in HOOK_ONLY_SCRIPTS:
            raise Stop(f"{resolved.name} prints upstream text, which would land "
                       "in your context; to show those lines to the person, "
                       "write the marker line `{{upstream/excerpt --run <run> "
                       "...}}` (the same options) alone inside the screen, and "
                       "the display hook puts the block on their screen only")
        if not inside and not (resolved.name in HOST_SCRIPTS
                               and resolved.parent == SCRIPTS):
            raise Stop(f"{resolved.name} runs through containers/run.sh, not on "
                       "the host: the set's scripts write what the run keeps, and "
                       "only the container is where they may. Run "
                       f"`$PLUGIN/containers/run.sh [--venv V] -- python3 {p}` "
                       "with the same arguments. On the host run only effort.py "
                       "and preflight.py")

    def run_sh(self, args):
        args = list(args)
        if args[:1] == ["--build"]:
            # Stage 4 trace's build container: it takes the directory
            # `run_traced_build.py prepare` wrote and no command, and what the
            # build prints goes to a log, not to the caller.
            if len(args) != 2 or args[1] is None or args[1].startswith("-"):
                raise Stop("`containers/run.sh --build` takes one directory, the "
                           "one `run_traced_build.py prepare` named, and nothing "
                           "else")
            return
        while args and args[0] != "--":
            flag = args.pop(0)
            if flag == "--venv":
                args.pop(0) if args else None
            elif flag is None or flag.startswith("-"):
                raise Stop(f"`containers/run.sh {flag}` is not an option it takes")
            else:
                args.insert(0, flag)
                break
        if args and args[0] == "--":
            args.pop(0)
        if not args or args[0] is None:
            raise Stop("`containers/run.sh` with no command, or one the string does "
                       "not settle")
        base = os.path.basename(args[0])
        rest = args[1:]
        if PYTHONS.match(base):
            return self.python(rest, inside=True)
        if base == "scancode":
            if "-" in rest:
                raise Stop("`scancode` writing its result to the output: write it "
                           "to a file under .staging/tmp/")
            # Its result files are written inside the container, where the
            # work tree is writable: each has to be a draft place.
            for i, a in enumerate(rest):
                if a is None:
                    continue
                flag, _, value = a.partition("=")
                if flag in SCANCODE_OUTPUTS:
                    target = value if value else (rest[i + 1] if i + 1 < len(rest) else None)
                    why = self.write_refused(self.path(target))
                    if why:
                        raise Stop(f"`scancode {flag}` {why}")
            return
        if base == "esstra":
            if not rest or rest[0] not in ESSTRA_READS:
                raise Stop("`esstra` other than `esstra show`: writing a record into "
                           "a binary is the embedding script's "
                           "(`embed_self_describing_binary.py`), which works on a "
                           "copy")
            return
        if "--version" in rest and len(rest) == 1:
            return
        # Not the shell's file commands: in the container the work tree is
        # writable and no rule says where.
        raise Stop(f"`containers/run.sh -- {base}` is not a command this stage may "
                   "run in the container: it runs the set's scripts, scancode and "
                   "`esstra show`")


# ---------------------------------------------------------------------------
# Where a model may write


def _temporary_dirs():
    out = []
    for d in (os.environ.get("TMPDIR"), tempfile.gettempdir(), "/tmp"):
        if d:
            try:
                out.append(Path(d).resolve())
            except OSError:
                pass
    return out


def write_refused(p, workspace):
    """Why a model may not write the file or directory `p`, or None when it may.

    Allowed: a run's `.staging/` and `.side/` (but not the stopped-names
    records), the temporary directory, and the devices a shell writes to.
    Judged on the real place, links resolved -- for a name not there yet, as
    far as its directories are -- so a link in a draft place that points at a
    kept file is the kept file. `p` None is a place the string does not
    settle, and stops. The working tree is judged before the temporary
    directory, so a run kept under /tmp is held all the same."""
    if p is None:
        return ("writes to a file whose name the command does not settle (a "
                "variable set elsewhere); write the path out")
    if str(p) in DEVICES or str(p).startswith("/dev/fd/"):
        return None
    try:
        resolved = Path(p).resolve()
        root = Path(workspace).resolve()
        runs_root = root.joinpath(*RUNS).resolve()
    except OSError:
        return f"writes {p}, whose place cannot be resolved"
    if resolved != Path(os.path.normpath(p)):
        p = f"{p} (a link to {resolved})"
    if resolved == PLUGIN or PLUGIN in resolved.parents:
        return f"writes into the shipped set ({p}), which a run reads and does not change"
    if resolved == root or root in resolved.parents or (
            resolved == runs_root or runs_root in resolved.parents):
        runup = root.joinpath(*RUNUP)
        if resolved == runup or runup in resolved.parents:
            return None
        if runs_root in resolved.parents:
            run = _run_dir(resolved, runs_root)
            if run is not None and resolved != run:
                rel = resolved.relative_to(run)
                stopped = Path(*STOPPED_DIR.parts)
                if rel == stopped or stopped in rel.parents:
                    return (f"writes {p}: the stopped-names records are kept by "
                            "the set's scripts, and the hooks trust them")
                if rel.parts[0] in DRAFT_PLACES:
                    return None
        return (f"writes {p}: in a run's working tree a model writes only into a "
                "run's draft places (.staging/ and .side/) and the temporary "
                "directory. What the run keeps -- the manifest, the stage results, "
                "checks/, overrides/, report/, screens/ -- is written by the set's "
                "scripts through containers/run.sh: draft the file "
                "under .staging/ or .side/, and have the script that owns the "
                "place put it there (place_in_run.py for checks/ and overrides/, "
                "finalize.py for a stage's output)")
    for t in _temporary_dirs():
        if resolved == t or t in resolved.parents:
            return None
    return (f"writes {p}, outside the run's working tree: a run writes nothing "
            "outside it but the temporary directory")


def listed_dir(text):
    """The part of a path before its first wildcard: the directory a
    wildcard lists. A path with no wildcard is itself."""
    if not WILDCARD.search(text):
        return text
    kept = []
    for part in text.split("/"):
        if WILDCARD.search(part):
            break
        kept.append(part)
    joined = "/".join(kept)
    if not joined:
        return "/" if text.startswith("/") else "."
    return joined


def read_refused(p, workspace):
    """Why a model may not read or list the file or directory `p`, or None
    when it may (see "Where a run reads" above).

    Allowed: the working tree (and its `.work/`, the run's data, should that
    be a link out of it), the set's own directory, the temporary directory,
    and the devices a shell reads from. Judged on the real place, links resolved, so a link in
    the working tree that points at the home is the home. `p` None is a place
    the string does not settle, and stops."""
    if p is None:
        return ("reads or lists a place the command does not settle (a "
                "variable set elsewhere, another account's `~name`); write "
                "the path out")
    if str(p) in DEVICES or str(p) == "/dev/stdin" or str(p).startswith("/dev/fd/"):
        return None
    try:
        resolved = Path(p).resolve()
        root = Path(workspace).resolve()
        data = root.joinpath(RUNS[0]).resolve()
    except OSError:
        return f"reads {p}, whose place cannot be resolved"
    for place in (root, data, PLUGIN, *_temporary_dirs()):
        if resolved == place or place in resolved.parents:
            return unchecked_refused(p, resolved, workspace)
    shown = p if resolved == Path(os.path.normpath(p)) else f"{p} (a link to {resolved})"
    return (f"reads or lists {shown}, outside the places a run reads -- its "
            "working tree, the set's own directory and the temporary "
            "directory. The names and contents of the person's other files "
            "(their home, other work, Claude Code's records of conversations, "
            "credentials) are kept out of the run's context and records. Do "
            "not look for it elsewhere; if a step needs a file from outside, "
            "ask the person to copy it into the working tree")


def _alive(pid):
    """Whether a process with this number is running. One that exists but
    belongs to another account counts as running (the safe direction)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError, ValueError):
        return True
    return True


_UNCHECKED_CACHE = {}


def unchecked_work_areas(workspace):
    """The work areas of the builds running in this tree whose names nobody
    has checked yet: the markers `containers/run.sh --build` keeps under
    `.work/unchecked-names/` (`upstream_places.UNCHECKED_NAMES`).

    A marker is named by run.sh's process number. One whose process is gone
    was left behind by a run.sh that could not take it away (killed outright)
    and is passed over, the way a daemon's pid file is read; it is not removed
    here, since this hook writes nothing. A marker that does not say where its
    work area is stands for the whole runs root (the safe direction). Read
    once per call of the hook."""
    key = str(workspace)
    if key in _UNCHECKED_CACHE:
        return _UNCHECKED_CACHE[key]
    areas = []
    try:
        root = Path(workspace).resolve()
        marks = sorted(root.joinpath(*UNCHECKED_NAMES).iterdir())
    except OSError:
        marks = []
    for mark in marks:
        if not mark.name.isdigit() or not _alive(int(mark.name)):
            continue
        try:
            line = mark.read_text(encoding="utf-8").splitlines()[0].strip()
            area = Path(line).resolve() if line and os.path.isabs(line) else None
        except (OSError, IndexError, UnicodeDecodeError):
            area = None
        areas.append((mark, area or root.joinpath(*RUNS).resolve()))
    _UNCHECKED_CACHE[key] = areas
    return areas


def unchecked_refused(p, resolved, workspace):
    """Why a model may not list `p` now, or None: while stage 4 trace's build
    runs, the work area and every directory above it -- a listing from there
    walks into it -- hold names nobody has checked. The names are checked when
    the build ends, in the same `containers/run.sh --build` call; a call moved
    to the background returns before that, and the build's marker holds the
    gap."""
    for mark, area in unchecked_work_areas(workspace):
        if resolved == area or area in resolved.parents or resolved in area.parents:
            return (f"lists or reads {p} while stage 4 trace's build is running in "
                    f"{area}: the names the build leaves there are checked when the "
                    "`containers/run.sh --build` call ends, and until then nobody "
                    "has checked them. Wait for that call's end notice -- it ends "
                    "after the check -- and then go on; do not look at the work "
                    "area another way meanwhile. Places away from it (the trace "
                    "build's status file, the manifest) can be read now. The "
                    "marker is named by the process number of the "
                    f"`containers/run.sh` call that made it: if `ps -p {mark.name}` "
                    "shows another program, that call was killed and another "
                    f"program now holds the number, so {mark} was left behind: ask "
                    "the person to delete that one file")
    return None


def tool_read_refused(tool, tool_input, cwd, workspace):
    """The place rule for the Read, NotebookRead, Grep and Glob tools: the
    file or directory they read or list, and for Glob a pattern that names
    a place of its own (an absolute path, `~`, `..`)."""
    if tool in ("Read", "NotebookRead"):
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        places = [target] if target else []
    elif tool in ("Grep", "Glob"):
        base = tool_input.get("path") or cwd
        places = [base]
        pattern = tool_input.get("pattern") if tool == "Glob" else None
        if pattern:
            pattern = os.path.expanduser(pattern)
            if os.path.isabs(pattern) or ".." in Path(pattern).parts:
                # Each `..` climbs from what the part before it matched, as
                # normpath reads it; then the part before the first wildcard.
                joined = os.path.normpath(os.path.join(
                    str(Path(cwd, os.path.expanduser(base))), pattern))
                places.append(listed_dir(joined))
    else:
        return None
    for place in places:
        p = Path(os.path.normpath(Path(cwd, os.path.expanduser(place))))
        why = read_refused(p, workspace)
        if why:
            return f"This {tool} is stopped: it {why}."
    return None


# ---------------------------------------------------------------------------
# The other tools


READ_HINT = ("Read the run's other files with the Read tool; a mixed record "
             "(scan-result, dispatcher-result, interpretation-result, "
             "report-result) with `<set>/containers/run.sh -- python3 <set>/"
             "skills/utadoli/scripts/show_record.py <file>`, which "
             "leaves the upstream fields "
             "out. At a gate, the marker line `{{upstream/excerpt --run <run> "
             "...}}` puts the lines a record points at on the person's screen "
             "only, and `render_search.py` says where a pattern occurs without "
             "the lines.")


def why_upstream(found):
    if found.startswith("place:"):
        return f"it is in {found[6:]}/, which holds upstream text"
    if found.startswith("record:"):
        return f"{found[7:]} holds upstream text in some of its fields"
    if found.startswith("unlisted:"):
        return (f"{found[9:]} is not one of the files a run lists as its own "
                "(upstream_places.py: OWN_AT_ROOT, OWN_STAGE_RESULTS, OWN_DIRS), "
                "so it is held as if it carried upstream text")
    return "a run is below it, and its upstream places and records with it"


# The set's scripts, as a command names them: through the variables the skills
# use (`$ORCH`, `$PLUGIN`, `${CLAUDE_PLUGIN_ROOT}`), or by a path that resolves
# into this set's own directory. A path that only has the set's name in it --
# another project, another skill -- is not the set's (matching on the name
# alone would stop unrelated tools whose path happens to contain it).
SET_VARIABLE = re.compile(r"^\$\{?(?:ORCH|PLUGIN|CLAUDE_PLUGIN_ROOT)\}?/")
SCRIPT_NAME = re.compile(r"/(?:scripts|containers)/([\w.-]+\.(?:py|sh))$")
# What a session whose directory holds no run may run of the set: the start-up
# gate (section 0), the run's first write, and building the tool image, which
# writes nothing into any tree.
OPENING_SCRIPTS = frozenset({"effort.py", "preflight.py", "build.sh"})
# Ways a command can stand somewhere other than the session's directory.
ELSEWHERE = re.compile(
    r"(?:^|[;&|(\s\"'])(?:cd|pushd|popd)(?:\s|$|;)"
    r"|\benv\b[^;&|]*\s(?:-C|--chdir)\b"
    r"|\b(?:ba|da|z|k)?sh\s+-\w*c\b"
    r"|\beval\b")


def set_scripts(command, cwd):
    """The names of the set's scripts a command runs."""
    names = set()
    for word in re.split(r"[\s;&|()<>'\"`=]+", command):
        m = SCRIPT_NAME.search(word)
        if not m:
            continue
        if SET_VARIABLE.match(word):
            names.add(m.group(1))
            continue
        if "$" in word:
            continue
        try:
            p = Path(cwd, os.path.expanduser(word)).resolve()
            if p == PLUGIN or PLUGIN in p.parents:
                names.add(m.group(1))
        except (OSError, ValueError):
            continue
    return names


def where_a_run_opens(tool, tool_input, cwd):
    """In a session whose directory holds no run: the reason to stop a call of
    the set's scripts that would carry a run somewhere else, or None.

    **Where a run is opened.** The hooks hold the tree the session was opened
    in (`upstream_places.session_workspace`), and a run's scripts write where
    the shell stands (`preflight.py` and `containers/run.sh` take the current
    directory). A `cd` inside the session moves the second and not
    the first, so a run made in a directory the session moved into would be
    held by nothing: a session opened in a parent directory can read the
    material and fetch the web once it steps back out with `cd ..`. So here, before the run's first write, the two are made
    one: the set's scripts run only from the session's own directory, without
    a `cd` in the command, and only the two that come before a run has data
    (the start-up gate and preflight.py). Anything else of the set waits for a
    session opened in the run's tree. Outside Claude Code (no
    `CLAUDE_PROJECT_DIR`) there is no session directory to hold to, and this
    does nothing.
    """
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if not session or tool != "Bash":
        return None
    command = tool_input.get("command") or ""
    named = set_scripts(command, cwd)
    if not named and ELSEWHERE.search(command):
        # After a `cd` a relative path resolves from somewhere the string does
        # not settle, so a script is taken by its name: one of the set's names
        # behind a change of directory is held as the set's.
        own = {q.name for q in (SCRIPTS.glob("*.py"))} | {
            q.name for q in (PLUGIN / "containers").glob("*.sh")}
        named = {m.group(1) for w in re.split(r"[\s;&|()<>'\"`=]+", command)
                 if (m := SCRIPT_NAME.search(w)) and m.group(1) in own}
    if not named:
        return None
    reopen = (f"Open Claude Code in the directory the run is to live in -- leave "
              f"this session, `cd` there in your terminal and start `claude` "
              f"again: a `cd` inside the session does not move where the set's "
              f"hooks hold (they hold {session}, where this session was opened).")
    later = sorted(named - OPENING_SCRIPTS)
    if later:
        return (f"{', '.join(later)} is stopped: this session was opened in "
                f"{session}, which holds no run, so a run's steps here would be "
                f"held by none of the set's hooks. " + reopen)
    try:
        here = Path(cwd).resolve() == Path(session).resolve()
    except OSError:
        here = False
    if not here or ELSEWHERE.search(command):
        return (f"The set's start-up scripts run from the session's own directory "
                f"({session}) and without a `cd` in the command: the run's data "
                f"goes where the shell stands, and the hooks hold where the "
                f"session was opened. " + reopen)
    return None


def is_run_data(p):
    """Whether `p` is a run's working tree or what turns the hooks on there:
    its `.work/`, the runs root or the image record."""
    try:
        p = Path(os.path.normpath(p))
        if holds_a_run(p):
            return True
        if p.name == RUNS[0]:
            return holds_a_run(p.parent)
        if p.name in (RUNS[1], IMAGE_RECORD[1]) and p.parent.name == RUNS[0]:
            return holds_a_run(p.parent.parent)
    except OSError:
        return True
    return False


def upstream_named_outside(tool, tool_input, cwd):
    """In a session that is not a run's: the reason to stop a call that names a
    file holding a run's upstream text, or None.

    **Judged by where the file is, not by where the session stands.** A session
    opened beside or above a run's tree is not held by the rules above, so a
    model there could still open a run's material -- by Read, by a search
    printing lines, or by naming the file in a command -- and have upstream's
    text in a context with every tool. The file decides (`classify` judges a
    path against every run's tree above it), which is cheap and stops nothing a
    session needs outside a run. A command is judged by the words it names
    outright (a variable or a substitution is not followed): the full shape rule
    belongs to a run's session, and holding every session to it would stop
    the person's other work.
    """
    if tool in ("Read", "NotebookRead"):
        targets = [tool_input.get("file_path") or tool_input.get("notebook_path")]
    elif tool == "Grep":
        if (tool_input.get("output_mode") or "files_with_matches") != "content":
            return None
        targets = [tool_input.get("path") or cwd]
    elif tool == "Bash":
        command = tool_input.get("command") or ""
        targets = re.split(r"[\s;&|()<>'\"`=]+", command)
        if re.search(r"(?:^|[;&|(\s])(?:rm|rmdir|mv)\s", command):
            for target in targets:
                if not target or target.startswith("-") or "$" in target:
                    continue
                for word in braces(target):
                    if is_run_data(Path(cwd, os.path.expanduser(word))):
                        return (f"Removing or moving {target} is stopped: it holds "
                                "a run's record, and the upstream text in it would "
                                "be left where the set's hooks no longer see it. "
                                "If the run is finished and the person no longer "
                                "needs its record, they delete the run's directory "
                                "themselves from a terminal outside Claude Code "
                                "(for example `rm -r` on it); the record goes "
                                "with it.")
    else:
        return None
    for target in targets:
        if not target or target.startswith("-") or "$" in target:
            continue
        if target.startswith("~/"):
            target = os.environ.get("HOME", "") + target[1:]
        try:
            found = classify(Path(cwd, target), cwd)
        except (OSError, ValueError):
            continue
        if found and found != "runs":
            return (f"{target} is stopped: {why_upstream(found)}, and a run's "
                    f"upstream text is read in that run's own session only "
                    f"(opened in its working tree), through the set's scripts "
                    f"and its reader.")
    return None


def judge(data):
    """The reason to stop this call, or None to let it through."""
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    root = session_workspace(data)
    if root is None:
        return (where_a_run_opens(tool, tool_input, cwd)
                or upstream_named_outside(tool, tool_input, cwd))
    agent_type = data.get("agent_type")
    if agent_type == READER:
        if tool in READER_TOOLS:
            return tool_read_refused(tool, tool_input, cwd, root)
        if tool == "SubagentHandback":
            return ("The upstream reader does not hand back through "
                    "SubagentHandback: what it returns is checked by its exit "
                    "hook, which reads its final message. End with the JSON "
                    "object as your final message and nothing else, and do not "
                    "try this tool again.")
        return (f"The upstream reader reads and returns excerpts; it does not "
                f"use {tool or 'this tool'}. Read, Grep and Glob are its tools.")
    role = "subagent" if agent_type else "orchestrator"

    if tool == "AskUserQuestion":
        # Its question and options are the caller's own words, so it would put
        # a choice in front of the person that no table holds -- the screen the
        # display hook keeps off the terminal. A run asks on a screen
        # (references/gates.md, "The question and the choices are printed").
        return ("AskUserQuestion is stopped: a run asks the person on a screen, "
                "never with this tool, because its options are words the set's "
                "table does not hold. Put the question up in its frame with the "
                "block render_gate_screen.py --screen <key> prints. If no "
                "screen of the table fits, the guide has no way here: say so in "
                "a [For information] frame, write it to the run's notes file, "
                "and wait for the person.")

    if tool not in ALLOWED_TOOLS:
        return (f"{tool or 'This tool'} is stopped: a run does not use it. Inside "
                "a run's workspace only the set's list of tools is let through, "
                "because another tool can bring outside text into the run "
                "(WebFetch, WebSearch, an MCP tool), carry the workspace's "
                "contents out, or run a command past the Bash rule (Monitor). "
                "The list: " + ", ".join(sorted(ALLOWED_TOOLS)) + ". Do not try "
                "another tool for the same step; if the step needs something "
                "from outside the run, ask the person.")

    if tool == "Skill":
        name = tool_input.get("skill") or tool_input.get("command") or ""
        if not name.startswith(SET_SKILL_PREFIX):
            return (f"The skill `{name}` is stopped: in a run only the set's own "
                    f"skills (`{SET_SKILL_PREFIX}...`) are called, so that a skill "
                    "that came with upstream's tree cannot be.")
        return None

    if tool == "Agent":
        # A reader call is not stopped here: `foreground` below rewrites it.
        return None

    if tool == "Read" or tool == "NotebookRead":
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not target:
            return None
        found = classify(Path(cwd, target), root)
        if found and found != "runs":
            return f"Reading {target} is stopped: {why_upstream(found)}. {READ_HINT}"
        return tool_read_refused(tool, tool_input, cwd, root)

    if tool == "Glob":
        return tool_read_refused(tool, tool_input, cwd, root)

    if tool == "Grep":
        why = tool_read_refused(tool, tool_input, cwd, root)
        if why:
            return why
        if (tool_input.get("output_mode") or "files_with_matches") != "content":
            return None
        target = tool_input.get("path") or cwd
        found = classify(Path(cwd, target), root)
        if found:
            return (f"Searching {target} for lines is stopped: {why_upstream(found)}. "
                    "Search a narrower directory, list the matching files "
                    "(output_mode files_with_matches), or count them. "
                    + READ_HINT)
        return None

    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        target = tool_input.get("file_path") or tool_input.get("notebook_path")
        if not target:
            return f"{tool} with no file to write is stopped: it cannot be judged."
        why = write_refused(Path(os.path.normpath(Path(cwd, target))), root)
        if why:
            return f"This {tool} is stopped: it {why}."
        return None

    if tool == "Bash":
        command = tool_input.get("command") or ""
        # Stage 4 trace's build: its call checks the names the build left and
        # removes the work area when one stops the run (`containers/run.sh`). In the background the call returns at once,
        # and an `ls` of the work area while the build runs would print names
        # nobody has checked. A call that starts in the foreground and is
        # moved to the background later is held by the build's marker
        # instead (`unchecked_refused`); this one is stopped outright, so
        # that the build is not started where it is sure to return early.
        if tool_input.get("run_in_background") and BUILD_CALL.search(command):
            return ("`containers/run.sh --build` runs in the foreground only: "
                    "the names the build leaves are checked when it ends, in "
                    "the same call, and until then nobody has checked them. "
                    "Call it again without run_in_background.")
        try:
            Judge(role, cwd, root).judge(command)
        except Stop as stop:
            return (f"This command is stopped: {stop}. In a run, the "
                    f"{role} runs the set's own scripts through containers/run.sh "
                    "(<set>/containers/run.sh [--venv V] -- python3 <set>/skills/*/"
                    "scripts/*.py; on the host only effort.py and preflight.py), "
                    "commands that print no file's content (ls, echo, sha256sum, "
                    "wc, mkdir ...), filters fed by a pipe, and writes into a run's "
                    ".staging/ or .side/ or the temporary directory. " + READ_HINT)
        return None

    return None


def foreground(data):
    """The reader call's input set to run in the foreground, or None.

    The reader's reply reaches the caller through the Agent tool's result,
    which the result hook (`reader_result.py`) replaces. Claude Code runs an
    Agent call in the background unless it says otherwise (a reader call that
    carries no flag starts there, `launchedWithDefaults: true`), and a
    background call delivers the reply later in a notification,
    past that hook. So every reader call inside a workspace is rewritten to
    `run_in_background: false` rather than stopped: no call to make again, and
    nothing left to the orchestrator's choice. `updatedInput` without a
    permission decision leaves the person's permission rules as they are
    (checked on Claude Code 2.1.330, in and out of auto mode). A reader moved to
    the background while it runs is the exit hook's to cover
    (`excerpt_check.py`, the closing line)."""
    if data.get("tool_name") != "Agent":
        return None
    tool_input = data.get("tool_input") or {}
    if tool_input.get("subagent_type") != READER:
        return None
    if tool_input.get("run_in_background") is False:
        return None
    if session_workspace(data) is None:
        return None
    return dict(tool_input, run_in_background=False)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return                               # nothing to judge
    try:
        reason = judge(data)
    except Exception as e:                   # fail closed inside a workspace
        reason = (f"The upstream-text guard could not judge this call "
                  f"({type(e).__name__}), so it is stopped.")
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))
        return
    try:
        rewritten = foreground(data)
    except Exception:
        rewritten = None
    if rewritten is not None:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "updatedInput": rewritten,
        }}))


if __name__ == "__main__":
    main()
