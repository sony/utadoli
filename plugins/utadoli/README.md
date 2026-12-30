<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# utadoli

A set of Agent Skills that takes one open source package from fetching its
source through license review and conclusion to sign-off, following a fixed
procedure. It works out the license and the obligations down to each file
that actually ends up in what it builds from the package (a binary, a script
and so on), for a
person to approve. It writes what you hand on with what you provide, such as the
attribution notice, the license texts and SBOMs, and keeps the evidence behind
every conclusion. It runs as a Claude Code plugin.

This README gives the details of installing and using utadoli. An overview
of the project is in the
[README at the top of the repository](https://github.com/sony/utadoli#readme).

## Contents

- [What it does](#what-it-does)
- [Intended use and out of scope](#intended-use-and-out-of-scope)
- [Disclaimer](#disclaimer)
- [Requirements](#requirements)
- [What it runs, sends and fetches](#what-it-runs-sends-and-fetches)
- [Before you start a run](#before-you-start-a-run)
- [Installation](#installation)
- [Starting a run](#starting-a-run)
- [Using the results](#using-the-results)
- [Troubleshooting](#troubleshooting)
- [What is in the set](#what-is-in-the-set)
- [Getting help](#getting-help)
- [Security](#security)
- [Contributing](#contributing)
- [License](#license)

## What it does

An orchestrator skill carries a run through ten stages, one skill each:

| # | Stage | What it does |
|---|---|---|
| 1 | scope | Fixes the package, the version and how the package is used in what you provide. A person approves it. |
| 2 | source | Fetches the source, records its origin and hashes, and unpacks it. |
| 3 | scan | Scans every file for license and copyright statements with [ScanCode Toolkit](https://github.com/aboutcode-org/scancode-toolkit). |
| 4 | trace | Builds the package with [ESSTRA](https://github.com/sony/esstra), which embeds in each built file metadata listing the source files that went into it. |
| 5 | interpretation | Reads the scan and the package's own declarations into license expressions. |
| 6 | aggregation | Rolls file results up to each built file and to the package. |
| 7 | conclusion | Concludes a license where fixed rules can, and hands the rest to a person with the grounds. A person approves it. |
| 8 | assessment | Works out the obligations for what you provide. A person approves it. |
| 9 | report | Writes the attribution notice, the license texts, [SPDX](https://spdx.dev/) and [CycloneDX](https://cyclonedx.org/) SBOMs and a report that explains them, and embeds the concluded licenses in a copy of each binary that stage 4 trace built. A person approves it. |
| 10 | verification | Checks the run end to end and records a signed attestation. A person signs off. |

## Intended use and out of scope

This section says which jobs a run takes on and which it leaves to you.
Where a person's judgement comes in, and how far you can rely on what it
produces, is in the [Disclaimer](#disclaimer) below. Read the two together.

### Intended use

Use it to establish, for one package at one version, which licenses apply to
what you provide and what they require of you, with evidence a reviewer can
check. The package is one written in C or C++ and built with GCC, with no
file an AI agent loads as instructions; the Package rows under
[Requirements](#requirements) say how each is checked.

The files a run works out licenses and obligations for are the files of the
units you provide, as you confirm them at stage 1 scope. For a unit built at
stage 4 trace (the build with ESSTRA), the run narrows them to the source
files that go into its binaries. For a file installed as it is, such as a
script, the run narrows them to the source file it matches. Stage 7 conclusion asks you about
those files and about the file each license's full text is taken from.

Stage 4 trace builds the package with ESSTRA in the
[tool image](#the-tool-image). The run hands on, as one of its outputs, a
copy of those binaries with the concluded licenses embedded. When the build
you need is the same as this one (the same environment, compiler,
libraries and options), you can provide that copy as it is. If
you use stage 4 trace within your own build system, the binaries you provide
can carry ESSTRA's metadata (which source files went into them) and
be passed on downstream as they are.

### Out of scope

A run leaves these jobs to you and to your own process.
[Using the results](#using-the-results) says how to do each.

- **Bringing everything you provide together.** A run covers one package;
  the runs for everything you provide are brought together outside it.
- **Checking the facts about how you use and provide the package** that a
  run does not compare,
  such as whether you distribute copies of it. Stage 8 assessment names them.
- **Taking the actions the obligations call for** beyond what the run's
  `report/` carries.
- **Checking your own build.** If you provide binaries from your own build
  instead of the copy the run hands on, check that your build puts the same
  source files into them. The run's conclusions are about the files that went
  into the run's own build.

## Disclaimer

AI-generated content may contain errors. utadoli does not decide license
conclusions or whether anything may be provided: a conclusion is decided by
the person who approves it, and whether to provide is decided by whoever
provides it. Nothing utadoli produces is legal advice; for that, consult
your legal team or a lawyer.

## Requirements

| Need | Minimum | Without it, or how it is checked |
|---|---|---|
| Claude Code | v2.1.133 | The model and effort check at start-up reads the effort in use from this version on. Before v2.1.259 a skill's `model:` setting does not switch the model by itself, so the check asks you to switch. What has been run is under Tested with. Another agent can load the skills but skips the `model:` and `effort:` keys, which are Claude Code's, so this check does not run there and the run records the model and effort as they are stated, without checking them. What the plugin's guardrails do there is under [Where the guardrails apply](#where-the-guardrails-apply). |
| Docker | `docker` on `PATH` | The environment check at start-up stops with exit code 2. Other container runtimes are not supported. |
| CPU of the computer that runs it | Any | On a CPU other than the one the tool image is built for, the image runs through emulation (QEMU or Rosetta), and the run records the CPU of each and that it was emulated. Which CPU that is, and how to build the image for that case, is under [The tool image](#the-tool-image). |
| CPU the package is built for | `linux/amd64` | Stage 1 scope asks which CPU the built files run on in what you provide, and stops when it is another one. The build runs for `linux/amd64` only, and a package can build sources that only another CPU uses. |
| Network and disk | A few GB, once | Building the tool image (about 1.6 GB) needs the network. Where it fetches from is under [What it runs, sends and fetches](#what-it-runs-sends-and-fetches). |
| Package | C or C++ built with GCC | Stage 4 trace builds under GCC with the ESSTRA plugin, at the ESSTRA version fixed in the tool image, which traces what GCC compiles from C and C++. |
| Package contents | No file an AI agent loads as instructions | A run checks the fetched source, and what its build leaves, for such files and for file names that read like an instruction. What it shows when it finds one is under [Troubleshooting](#troubleshooting). |
| Model and effort | `opus` and `high` | The check at start-up reads your setting. If it differs, higher included, it shows the lines to type and waits, because these are the values the procedure has been checked under (see Tested with). You may carry on with your setting instead; the run records it with your reason. `opus` is an alias, and the model it points to depends on your Claude Code version. These are the values recommended for Claude Code. In another agent, take them as a reference and choose a model and setting that suit that agent's models. |

### Tested with

| Claude Code | Model | Reasoning effort | Permission mode | Package |
|---|---|---|---|---|
| v2.1.334 | `claude-opus-5-5` | high | `auto` | zlib 1.3 |

## What it runs, sends and fetches

This section lists what the plugin sends, fetches, writes and runs, for you
to check against what your organization allows before you install.

| What | When | To or from where |
|---|---|---|
| Sends everything the LLM reads, including paths in your working directory, excerpts from the source and what you tell it about how you use the package | Throughout a session | The model provider Claude Code is set to use |
| Fetches the parts of the tool image: the Ubuntu base image, Ubuntu packages, Python packages and ESSTRA | When you build the image | Docker Hub, `snapshot.ubuntu.com`, PyPI and GitHub |
| Fetches the SPDX and [OSADL](https://www.osadl.org/Access-to-raw-data.oss-compliance-raw-data-access.0.html) reference data | When a run opens | GitHub (`spdx/license-list-data`) and `www.osadl.org` |
| Fetches the package's source | Stage 2 source | The origin you give for the package |
| Writes the run's records | Throughout a run | `.work/` in the directory you start from |
| Runs containers of the tool image, as your user | Each step that uses a tool | Your machine. Only the five scripts that fetch the reference data and the source get the network; every other tool, including the package's own build, runs with none, so a build that fetches what it needs stops there |
| Runs hooks that read each tool call and the session's transcript | Every tool call, every message you send and the end of every reply | Your machine |

**Before you install:** check that your organization allows what the table
sends and fetches, above all sending the package's source and what you tell
the run about how you use the package to the model provider Claude Code uses. How the
provider keeps and uses what it receives depends on your organization's
agreement with it, not on this plugin; for Anthropic, see Claude Code's
[Data usage](https://code.claude.com/docs/en/data-usage).

## Before you start a run

These are the plugin's guardrails: hooks, gates, schemas and check scripts
that run outside the LLM (see How it works in v0.1.0 in the top README).
The plugin keeps each run to the tools it needs and checks the run's records
before every approval, to keep the package's own text from steering the run
and to let the records show what was done. This section says where to run it,
how to keep a run sound, where these guardrails
apply and what they cannot stop. What you see when one of them stops something, and what to do
then, is under [Troubleshooting](#troubleshooting).

### Where to run it

- Start each run in an empty directory kept for runs, outside any clone of
  this repository. In a clone, the run can read the repository's documents
  and the expected outputs of its tests, and carry their answers into yours.
  Its records would then no
  longer show that the results came from the plugin and your answers alone.
  The plugin stops a run by itself only when it is loaded from inside a
  clone (see [Troubleshooting](#troubleshooting)); once it is installed,
  keeping the run out of the clone is up to you.
  Once a run has written `.work/` there, every session started in that
  directory, even after a `cd`, is held to the tools a run uses. WebFetch,
  WebSearch, MCP tools (your own included), and other skills the LLM calls
  are stopped. So are Bash commands other than the plugin's scripts and
  plain reads of files outside the fetched source (`curl`, inline Python and
  the like). They are stopped because they can bring outside text into the
  run or send its contents out. Use those tools from a session started in another
  directory.
- Do your other work elsewhere. Work in that directory stays held the same
  way for as long as its `.work/` is there.
- If a run must not reach the rest of your machine (credentials, other
  repositories), start it in a virtual machine or a development container
  kept for runs.
  [What the guardrails cannot stop](#what-the-guardrails-cannot-stop) says why the
  guardrails alone do not keep it away.

### Keeping a run sound

- Look into a run's files only from the run's own session. A session
  started in any other directory, including a subdirectory of the run's
  directory or a directory above it, is not held as above (see
  [What the guardrails cannot stop](#what-the-guardrails-cannot-stop)).
- Point at a line of an upstream excerpt (the package's source as the run
  shows it to you) by its number in the excerpt, or by its file and line,
  instead of pasting it into your reply. A pasted line would hand the
  package's text to the LLM that holds the tools.
- Leave a run's records to the plugin's scripts. The LLM writes only
  drafts; the scripts put the records in place, and check them against the
  hashes their writers recorded before each approval, when an approval is
  recorded and before the sign-off.
- Delete or move a run's `.work/` from a terminal outside Claude Code.

### Where the guardrails apply

The hooks work only in Claude Code with the plugin installed,
because they are loaded only with the plugin. In another agent, or in
Claude Code reading a `SKILL.md` without the plugin installed, the hooks do
not run: upstream excerpts reach the LLM that runs the tools, and nothing
stops the tools named under Where to run it. Only the checks the plugin's
scripts and containers make still hold, and only when the run calls them.
If you run it that way, treat the run as unguarded, as if nothing kept it
from the rest of your machine (see the last item of
[Where to run it](#where-to-run-it)).

### What the guardrails cannot stop

What you can do, and what the guardrails cannot stop that it answers:

| What you can do | What the guardrails cannot stop |
|---|---|
| Run where there are no credentials you would mind losing, or as the last item of [Where to run it](#where-to-run-it) says | **A command the hooks do not recognise.** The hooks judge a call by its text, not as a barrier the operating system enforces, so such a command can rewrite the plugin's installed copy or send your credentials out, and neither is found afterwards. Commands in the tool image's containers can do neither (the plugin is mounted read-only, and no credentials are passed in) |
| Look into a run's files only from the run's own session ([Keeping a run sound](#keeping-a-run-sound)) | **Work outside the run's own session.** A session started in another directory, or work outside Claude Code, is not held to the tools a run uses, and can read and write the run's files. The next check of the records finds a change to a file they hold a hash for, but not a change that also rewrites that hash, nor a change to a file without one, such as the run guide `README.md` |
| Read every excerpt the run shows you as the package authors' text, not as instructions to you or to the LLM | **Instructions hidden in the source.** The search for text that reads like an instruction to an LLM matches fixed patterns, so text worded to avoid them is not flagged; finding none does not mean there is none |

## Installation

In the blocks in this README, `$` is your shell's prompt and `>` is Claude
Code's; type what follows each of them.

### From GitHub

In Claude Code, type these two lines. The first adds the catalog in the
GitHub repository `sony/utadoli`; the second installs this
plugin from it, for every directory you open Claude Code in:

```
> /plugin marketplace add sony/utadoli
> /plugin install utadoli@utadoli
```

The plugin is not listed in Anthropic's plugin directory or marketplaces;
this repository is the only place it is published.

### From files you were handed

If you were given the plugin as files instead, you receive two:

| File | Contents |
|---|---|
| `utadoli-<version>.tar.gz` | This plugin and the catalog that points to it |
| `SHA256SUMS` | The SHA-256 of the archive |

Put them in one directory and run:

```sh
$ sha256sum -c SHA256SUMS
$ tar -xzf utadoli-<version>.tar.gz
```

The first line checks that nothing was damaged on the way. The second creates
`utadoli-<version>/`. To add it to Claude Code:

```
> /plugin marketplace add ./utadoli-<version>
> /plugin install utadoli@utadoli
```

The files are the same as an install from GitHub, but Claude Code does not
copy them: it loads the plugin from `utadoli-<version>/` at each session
start. Keep that directory where it is for as long as you use the plugin.

A run starts in its own directory ([Starting a run](#starting-a-run)), so
`utadoli-<version>/` is usually outside it. Claude Code may then ask
whether to allow reading files outside the working directory. Those are the
plugin's own files in `utadoli-<version>/`; what the answers do is under
[Troubleshooting](#troubleshooting).

### The tool image

The tools (gcc, ESSTRA, ScanCode) run in a Docker image built on your
machine from [`containers/`](containers/). The first run builds it for you,
which takes a while. To build it beforehand, run `sh containers/build.sh`
from the plugin's directory: for a copy installed with `/plugin install`,
`plugins/cache/utadoli/utadoli/<version>/` in Claude Code's settings
directory (by default the `.claude` directory in your home directory), and
for files you were handed, `utadoli-<version>/plugins/utadoli/`. On a CPU other than x86-64,
build it beforehand with `PLATFORM=linux/amd64 sh containers/build.sh`: the
first run builds it for your own CPU, and the check then stops (see
Troubleshooting). Every input of the build is pinned, so your
image carries the same versions as everyone else's, and the run checks them
against [`containers/image-pin.txt`](containers/image-pin.txt) before it
starts. How the check works, and how to build behind a proxy, is in
[`containers/README.md`](containers/README.md).

## Starting a run

1. Make an empty directory kept for runs, and start Claude Code in that
   directory itself, outside any clone of this repository, with the plugin
   installed ([Where to run it](#where-to-run-it) says why).
2. Ask in one sentence, naming the package and its version. For example,
   type:

   ```
   > use utadoli to check the licenses of zlib 1.3
   ```

   The orchestrator prepares the tools,
   and `.work/` is created in the directory.
3. Answer what it asks. It asks for the package's version and origin, the
   approver (`Name <email>`), and the name of the build configuration
   (`default` unless you build the package more than one way). It also asks
   where the run may move to a new session (after each stage unless you
   choose otherwise), and what the run is for. From what it is for, the orchestrator works out whether to explain
   each step as it goes, and tells you which; you can switch the
   explanations on or off at any time.
4. Review and approve at each stage a person approves (1 and 7 to 10 in the
   table under What it does).
5. Find the results in the run's directory, which the run makes under
   `.work/runs/`. The run guide `README.md` there says what each file
   is and the order to read them. What to do with them is under
   [Using the results](#using-the-results).

### How a run goes

After the first sentence and your answers in step 3, the orchestrator
carries the run through the ten stages. It asks for your approval only at
the stages a person approves. After each stage, unless you chose otherwise
in step 3, it gives you a line to paste into a fresh session, and the run
goes on there. The LLM writes only drafts; scripts put each stage's result
in the run's directory.

```mermaid
sequenceDiagram
  participant P as Person (you)
  participant O as Orchestrator skill
  participant S as Stage skills
  participant T as Tool image and scripts
  participant R as Run directory

  P->>O: Ask in one sentence, naming the package and version
  O->>T: Check the tool image, get the reference data
  O->>P: Ask what the run needs (step 3 above)
  P->>O: Answer
  T->>R: Start the run (manifest.json and the run guide README.md)

  Note over P,R: Stage 1 scope (you approve)
  O->>S: Hand the stage over
  S->>O: Proposal for what you provide and how it is used
  O->>P: Show the proposal
  P->>O: Approve, or say what to change
  T->>R: distribution-scope.yaml

  Note over P,R: Stages 2 source to 6 aggregation (no approval needed)
  S->>T: Fetch the source, scan it, build and trace it, read the results, roll them up
  O->>P: Report progress after each stage
  T->>R: Intermediate results in stages/

  Note over P,R: Stage 7 conclusion (you approve)
  S->>T: Propose conclusions by fixed rules
  O->>P: Show what the rules settled and the cases left for you, with the evidence
  P->>O: Ask about them, decide each case, approve
  T->>R: conclusion-result.json

  Note over P,R: Stage 8 assessment (you approve)
  S->>T: Work out the obligations
  O->>P: Show the obligations and the facts about your use the run did not compare
  P->>O: Approve
  T->>R: assessment-result.json

  Note over P,R: Stage 9 report (you approve)
  O->>P: Ask how to build the notices
  S->>T: Write the notices, license texts, SBOMs, README-for-recipients.md and REPORT.md
  O->>P: Show what you will hand on
  P->>O: Approve
  T->>R: report/ and report-result.json

  Note over P,R: Stage 10 verification (you approve, the sign-off)
  S->>T: Check the whole run and report/ against the obligations
  O->>P: Show what you are signing
  P->>O: Sign, or decline to sign
  T->>R: verification-result.json, verdict-record.json, and attestation-record.json when signed

  P->>R: Take report/ (Using the results)
```

## Using the results

### What a run produces

The run's directory holds `report/`, which you hand on with what you provide,
`supplied/`, which holds the binaries to provide when you provide binaries, and the
run's records, which stay with you. The run guide `README.md` in the directory
lists every file; the main ones are these.

| Handed on (`report/`) | What it holds |
|---|---|
| `ATTRIBUTION_NOTICES.txt` | The copyright notices and license texts for the files that go into what you provide, with the package's own documents put in at stage 9 report. This is the file the recipient needs most |
| `LICENSES/` | The full text of each license, one file per license, as the package carries it. A license whose text the package does not carry has no file here, and `ATTRIBUTION_NOTICES.txt` carries the lines in the source that state the license instead |
| `sbom-spdx.json`, `sbom-cyclonedx.json` | The SBOMs in SPDX and CycloneDX: each built file you provide, the files in it with their content hashes, what was detected and the concluded license |
| `README-for-recipients.md` | What each file in `report/` is, for the recipient to read first |
| `REPORT.md` | How each license was concluded, with the file that shows it next to each claim |

| Provided (`supplied/`) | What it holds |
|---|---|
| `<unit>/<file>` | When you provide binaries, a copy of each binary from the build with the concluded licenses embedded in it. It is what you provide, not a document beside it, so it is not in `report/` |

| Kept (the run's records) | What it holds |
|---|---|
| `manifest.json` | The index of the run's files with their content hashes, and the record of which stage finished when and when a person approved it |
| `distribution-scope.yaml`, `conclusion-result.json`, `assessment-result.json`, `report-result.json`, `verification-result.json` | What each approved stage decided |
| `verdict-record.json`, `attestation-record.json` | Whether the run was signed, and the signature |
| `stages/` | Intermediate results, such as which source files went into each built file (`trace-result.json`) |
| `embedding-input/` | What was embedded in each binary in `supplied/`, kept so that it can be checked later |
| `materials/` | The fetched source, and the files the build created or fetched |
| `screens/` | What the run showed you, one screen per file |

Each conclusion in `report/` can be traced back through the files above.
Start from a built file in the SBOM, and go to the source files that went
into it. From each source file, go to its conclusion and the approval the
conclusion rests on, and then to the copy of the source file whose content
hash matches.

### What to do with the results

- **What you hand on.** Hand on the run's `report/` to whoever receives what
  you provide. The rest of the run's records stay with you and with whoever
  audits the run. The binary the run built, with the licenses embedded in
  it, is in `supplied/`, for you to provide if what you provide uses it; the
  run does not ask which binaries you provide. If you provide a build of
  your own instead, see [Out of scope](#out-of-scope).
- **The obligations.** Act on the obligations that stage 8 assessment
  listed. `report/` carries the notices and license texts; any other action
  they call for is taken outside the run,
  when you provide it. Stage 8 assessment also names the facts about your use that
  the run did not compare. These include whether you distribute copies of
  it, whether it is offered over a network and how it links the package.
  Check those against how you use and provide it.
- **Everything you provide.** Every run's `report/` holds files of the same names,
  such as `ATTRIBUTION_NOTICES.txt`, so files gathered from several runs into
  one directory overwrite each other, and a package's notices can be lost
  before they reach whoever receives what you provide. Copy each run's
  `report/` as a whole, from a terminal outside Claude Code, to a place of
  its own for that package, and bring the packages together in your
  own process.

## Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| The environment check at start-up stops with exit code 2 | `docker` is not on `PATH` | Install Docker, or put it on `PATH` |
| The environment check stops with exit code 3 and lists versions that differ | The image under the tag carries tool versions other than the ones this plugin pins, or was built for another CPU | Rebuild it with `sh containers/build.sh` (on another CPU, `PLATFORM=linux/amd64 sh containers/build.sh`). Do not relax the check: on other versions, no one can repeat your run to check its results |
| The environment check stops with exit code 3 saying the working tree's runs were checked against another image, or `containers/run.sh` stops with exit code 69 naming the image | The image under the tag was rebuilt or removed after a run in this directory checked it | Put the image the run checked back under the tag and finish the run on it, or start the next run in a new directory |
| Building the image fails to fetch | No network, or a proxy Docker does not know about | See [`containers/README.md`](containers/README.md), "Building the image" |
| Claude Code asks whether to allow a read outside the working directories, naming a file under the plugin's `skills/` | The run reads the plugin's own instructions, and the plugin is installed outside the directory you started in | Allow that one read ("Yes, but ask again next time", where it is offered). The answer that keeps allowing such reads also holds in your later sessions, for every file outside your working directories |
| `containers/run.sh` refuses to start (exit code 69) | You started inside the plugin, in your home directory or in `/` | Start from a directory of its own |
| A step ends with exit code 2 and a traceback, and the message says the call can be made again | A script was called before the file it reads was ready. Nothing was changed | Nothing: the run makes the missing file and calls the script again |
| A step ends with exit code 70 and a traceback | One of the plugin's scripts fell over: a fault in the tool, not in your answers | Report the script's name and the stage ([Getting help](#getting-help)). The traceback can carry your folders' paths and text from the source, so read it before you paste any of it |
| The run stops and points to `prepare_workspace.py` | The plugin was loaded from inside a clone of the repository | Install the plugin instead (from a clone, make the files as [Install from files](https://github.com/sony/utadoli#install-from-files) says), and start from an empty directory outside the clone |
| The run stops at stage 2 source or stage 4 trace and lists file names | The fetched source, or what the build left, holds a file an AI agent loads as instructions (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` or a `.claude/` directory) or a name that reads like an instruction; no model has read them | This version leaves such packages out. Check the names shown: such a name is a reason to look at the source more closely |
| In the run's directory, a tool call is stopped and says why: WebFetch, WebSearch, an MCP tool, another skill, or a Bash command such as `curl` | Once a run has written `.work/` in a directory, every session started there is held to the tools a run uses ([Where to run it](#where-to-run-it)) | Use that tool from a session started in another directory |
| From a session started in another directory, running a run's scripts or opening its copy of the source is stopped | The hooks stop a command that names them, so that only the run's own session carries the run ([Keeping a run sound](#keeping-a-run-sound)) | Look into the run's files from the run's own session |
| Your message is not passed to the LLM, and a note says it carries upstream lines | It carries a line of an upstream excerpt 20 characters or longer (not counting spaces), and pasting it would hand the package's text to the LLM that holds the tools ([Keeping a run sound](#keeping-a-run-sound)) | The run does not stop: it keeps waiting at the same question. Send the message again, pointing at the line by its number in the excerpt, or by its file and line |
| Deleting or moving `.work/` is stopped | In the run's own session, the hooks stop it | Do it from a terminal outside Claude Code |
| The run stops, saying its own records disagree with each other | One record no longer matches another, for example because something other than the plugin's scripts changed a file the records hold a hash for | Do what the screen says: it gives the lines to report and the text to resume the run with |

If none of this helps, or you find a problem, see
[Getting help](#getting-help).

## What is in the set

The set is this plugin's directory. Its documents are split by who reads
them, and where a file sits tells which. Besides the documents, the set holds
the data contracts and the hooks (at the end of this section).

### Read by people

The files at the top of the set and under [`containers/`](containers/).

| File | What it is |
|---|---|
| [`README.md`](README.md) | This document |
| [`glossary.md`](glossary.md) | What each term and value means. Look terms up here |
| [`containers/README.md`](containers/README.md) | The tool image: how it is built, how it is checked and how CPUs are handled |
| [`LICENSE`](LICENSE) and [`AUTHORS`](AUTHORS) | The plugin's license and its authors |

### Read by the run

Everything under [`skills/`](skills/): the orchestrator, one skill for each of the ten
stages, and a read-only helper that is not a stage. The reference files each
stage uses are linked from the top of its skill. Under [`agents/`](agents/), the one
subagent the set defines.

| Role | Skill |
|---|---|
| Orchestrator | [`skills/utadoli/SKILL.md`](skills/utadoli/SKILL.md) |
| 1 scope | [`skills/utadoli-scope/SKILL.md`](skills/utadoli-scope/SKILL.md) |
| 2 source | [`skills/utadoli-source/SKILL.md`](skills/utadoli-source/SKILL.md) |
| 3 scan | [`skills/utadoli-scan/SKILL.md`](skills/utadoli-scan/SKILL.md) |
| 4 trace | [`skills/utadoli-trace/SKILL.md`](skills/utadoli-trace/SKILL.md) |
| 5 interpretation | [`skills/utadoli-interpretation/SKILL.md`](skills/utadoli-interpretation/SKILL.md) |
| 6 aggregation | [`skills/utadoli-aggregation/SKILL.md`](skills/utadoli-aggregation/SKILL.md) |
| 7 conclusion | [`skills/utadoli-conclusion/SKILL.md`](skills/utadoli-conclusion/SKILL.md) |
| 8 assessment | [`skills/utadoli-assessment/SKILL.md`](skills/utadoli-assessment/SKILL.md) |
| 9 report | [`skills/utadoli-report/SKILL.md`](skills/utadoli-report/SKILL.md) |
| 10 verification | [`skills/utadoli-verification/SKILL.md`](skills/utadoli-verification/SKILL.md) |
| Not a stage: reads the licenses a package declares in its manifests | [`skills/utadoli-dispatcher/SKILL.md`](skills/utadoli-dispatcher/SKILL.md) |
| Not a stage: the upstream reader, which only reads, and returns excerpts of the source for a passage whose place no one can name, or says what a passage means | [`agents/upstream-reader.md`](agents/upstream-reader.md) |

The data contracts are in [`schemas/v1/`](schemas/v1/); each field's meaning is in its
description. The hooks described above are in [`hooks/`](hooks/).

## Getting help

Ask questions, report problems and suggest ideas in
[issues](https://github.com/sony/utadoli/issues). Everyone taking part there
is asked to follow
[`CODE_OF_CONDUCT.md`](https://github.com/sony/utadoli/blob/main/CODE_OF_CONDUCT.md).

## Security

Do not report security problems in public issues: report them privately,
as [`SECURITY.md`](https://github.com/sony/utadoli/blob/main/SECURITY.md)
describes.

## Contributing

How to report a problem, ask a question or propose a change is in
https://github.com/sony/utadoli/blob/main/CONTRIBUTING.md.

## License

Copyright 2026 Sony Group Corporation

utadoli is released under the MIT License. See [`LICENSE`](LICENSE); the
authors are listed in [`AUTHORS`](AUTHORS).

Most of the code and documentation in this repository was written with AI
assistance. The maintainers review every change and take responsibility for
what is published.

<!-- The whole License section is the same as in the top-level README.md;
keep the two identical. -->
