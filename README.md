<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# utadoli

utadoli helps you meet the license obligations of the open
source software in what you provide. For one package at one version, it
works out the license and the obligations of each file that actually goes
into what it builds from that package, keeps the evidence behind every
conclusion, and has a person approve every conclusion.

utadoli stands for Upstream TADOri for FOSS LIcenses. Tadori is Japanese
for "tracing a path back": utadoli traces each file you provide back
upstream, against the flow of the build, to the source files it was built
from and on to their licenses.

This README gives an overview of the project. The details of installing
and using utadoli are in
[`plugins/utadoli/README.md`](plugins/utadoli/README.md).

![Three panels: (1) identifying the files inside a supplied item by tracing the build, (2) the LLM following the procedure, running open source tools under guardrails and preparing drafts and evidence, (3) a person deciding what tools and rules could not settle and signing. Below them, the artifacts and the record of conclusions and evidence, and the key point: following the procedure, the LLM and tools gather the evidence, and the person decides and signs](assets/what-it-does.svg)

## What it does

For one package at one version, the work follows a fixed procedure in ten
stages, from fixing the package and its use to the sign-off. The stages marked
*approved* wait for a person to approve them before the run goes on:

1. fixes the package, the version and how the package is used in what you
   provide (*approved*),
2. fetches the source and records where it came from and its hashes,
3. scans every file for license and copyright statements, so that each
   conclusion rests on what the files say,
4. builds the package while recording the source files that go into each
   binary or other built file, so that each conclusion is about what you
   provide, not the whole source tree,
5. reads the scan and the package's own declarations into license
   expressions,
6. rolls the file results up to each built file and to the package,
7. concludes a license for each of them (*approved*),
8. works out the obligations those licenses place on what you provide
   (*approved*),
9. writes the attribution notice, the license texts, SBOMs and an
   explanatory report, and embeds the concluded licenses in a copy of each
   binary from that build (*approved*), and
10. checks the whole run and records a signed attestation (*approved*; this
    last approval is the sign-off).

## How it works in v0.1.0

A run takes one package through the ten stages as a pipeline. The figure
below shows what takes part in it: what goes in, what comes out, and four
parts that each have their own role in the pipeline, namely deterministic
tools, a large language model (LLM), guardrails and a person. The
procedure the LLM follows, the tools and the guardrails make up the
plugin's harness: the part outside the LLM that carries the steps and the
checks. It runs on top of the harness built into Claude Code, with its
conversation loop, permissions and sandbox.

![The ten stages as a pipeline, with stages 1 and 7 to 10 marked as manual-approval gates, and what takes part in it: the person (choosing the target, deciding the supplied items and their use, confirming conclusions and obligations, signing), the package under analysis, the open data (SPDX, OSADL, ScanCode), the artifacts, the LLM with an orchestrator skill and per-stage skills, the container environment (ScanCode Toolkit, ESSTRA, gcc), the deterministic tools, and the guardrails (hooks, gates, schemas, check scripts)](assets/how-it-works.svg)

- **Deterministic tools** do what fixed rules can settle. Among them are
  [ScanCode Toolkit](https://github.com/aboutcode-org/scancode-toolkit),
  which scans the files, and [ESSTRA](https://github.com/sony/esstra),
  which traces the build; both run in a container image built on your
  machine, the tool image. The license identifiers, license texts and
  obligations the run works with come from open data, such as the SPDX
  License List and the OSADL obligation checklists (see
  [Built on](#built-on)). The SBOMs are written in
  [SPDX](https://spdx.dev/) and [CycloneDX](https://cyclonedx.org/).
- **The LLM** is used where fixed rules cannot settle a case. It
  follows the procedure, written as [Agent Skills](https://agentskills.io/),
  so every run goes through the same steps. It runs the tools, carries the
  run from stage to stage, reads what the tools report, and prepares the
  cases they could not settle, with their evidence, for a person to decide.
  It also answers your questions about them.
- **Guardrails** keep what the LLM writes from becoming a result on its
  own. They are hooks, gates, schemas and check scripts that run outside the
  LLM. They check each step and stop the run when a check fails. They do
  not let a stage start until the approval of the stage before it is
  recorded. They stop and wait for the approval; giving it is the
  person's part, not theirs. What the LLM writes is a draft; whether it
  becomes final is decided by the person who approves it. The guardrails
  work in full only in Claude Code with the plugin installed (see
  [Where the guardrails apply](plugins/utadoli/README.md#where-the-guardrails-apply)),
  and what they cannot check is in
  [What the guardrails cannot stop](plugins/utadoli/README.md#what-the-guardrails-cannot-stop).
- **A person** decides what only a person can decide, at the stages marked
  *approved* in [What it does](#what-it-does), and signs at the end.

All of this is delivered as a Claude Code plugin, and a run is a
conversation in Claude Code. You start it with one sentence. The LLM
shows the results of each stage and answers your questions about
them, and you give each approval as a reply. This version takes packages
built with GCC from C or C++ (the full conditions are under
[Intended use](plugins/utadoli/README.md#intended-use) in the plugin's
README). Which packages it takes, and how it does the work, are expected
to grow from version to version (see [Direction](#direction)).

## Built on

The results rest on these open source tools, open data and open standards.
Thanks to the people who make them.

| | What the run uses it for |
|---|---|
| [ScanCode Toolkit](https://github.com/aboutcode-org/scancode-toolkit) | Detecting license and copyright statements in every file |
| [ESSTRA](https://github.com/sony/esstra) | Recording which source files go into each built file |
| [SPDX License List](https://spdx.org/licenses/) | License identifiers and license texts |
| [OSADL license obligation checklists and compatibility matrix](https://www.osadl.org/Access-to-raw-data.oss-compliance-raw-data-access.0.html) | The obligations each license places on what you provide, and which licenses can be combined |
| [ScanCode LicenseDB](https://scancode-licensedb.aboutcode.org/) | The category of each license (such as Permissive or Copyleft Limited), read beside the obligation checklists |
| [Package URL (PURL)](https://github.com/package-url/purl-spec) | Naming the package to fetch, and the package in the two SBOMs |
| [SPDX](https://spdx.dev/) and [CycloneDX](https://cyclonedx.org/) | The formats of the two SBOMs |

The rest of the tool image, such as GCC and the Python libraries, is
described in
[`containers/README.md`](plugins/utadoli/containers/README.md).

## Before you use it

Before you install, check in
[What it runs, sends and fetches](plugins/utadoli/README.md#what-it-runs-sends-and-fetches)
in the plugin's README that what the plugin sends out, above all what you
tell the run about how you use the package, is allowed by your organization.

Two more sections of the plugin's README say how to put it to work.
[Intended use and out of scope](plugins/utadoli/README.md#intended-use-and-out-of-scope)
covers the jobs it takes on.
[Disclaimer](plugins/utadoli/README.md#disclaimer) covers where a
person's judgement comes in and how far you can rely on what it produces.

## Status

While the version is 0.x, anything may change between releases, including the format of the files it writes and the shape of the recorded data,
which are not yet fixed.

## Direction

v0.1.0 is a first step. Over the next releases, how the project does its
work ([How it works in v0.1.0](#how-it-works-in-v010)) is meant to move in
these directions:

- **Less left to the LLM.** Move more of the run into the harness,
  including carrying it from stage to stage, so that deterministic tools
  and fixed rules do the work and the LLM is called only for what they
  cannot settle.
- **Not tied to one agent or one model.** Make the harness work with other
  agents that support Agent Skills, and with a wider range of models,
  including lighter ones.
- **More kinds of open source software.** Tried so far only on small
  packages with simple licensing. Extend it to larger, more complex ones.
- **Focused human review.** Reduce the number of results
  a person has to look at, for example by cross-checking them against open
  license data. A person still approves every conclusion.
- **A choice of how closely people take part.** Besides running it as a
  conversation, offer ways to run it without one, and ways in which a
  person looks only at the cases the rules could not settle.
- **Many ways to adopt it.** Make it usable as a whole, as a few stages
  built into another system, or as a written procedure alone.

## Getting started

You need [Claude Code](https://code.claude.com/docs/en/quickstart),
[Docker](https://docs.docker.com/get-started/get-docker/) and network
access. The versions and the rest are under
[Requirements](plugins/utadoli/README.md#requirements) in the plugin's
README.

In the blocks below, `$` is your shell's prompt and `>` is Claude Code's;
type what follows each of them.

### Install from GitHub

Start Claude Code in any directory and type these two lines. The first
adds this repository as a plugin catalog, and the second installs the
plugin from it:

```
$ claude
> /plugin marketplace add sony/utadoli
> /plugin install utadoli@utadoli
```

### Install from files

If you were given the plugin as two files, `utadoli-<version>.tar.gz` and
`SHA256SUMS`, check, unpack and install them in the directory that holds
them:

```
$ sha256sum -c SHA256SUMS
$ tar -xzf utadoli-<version>.tar.gz
$ claude
> /plugin marketplace add ./utadoli-<version>
> /plugin install utadoli@utadoli
```

Keep `utadoli-<version>/` afterwards: Claude Code loads the plugin from it
instead of a copy.

To try a change in a clone of this repository, make the two files from the
clone first; they land in `~/utadoli-handoff`:

```
$ python3 scripts/pack_handoff.py
```

### Start a run

Make an empty directory kept for runs, outside any clone of this
repository
([Where to run it](plugins/utadoli/README.md#where-to-run-it) in the
plugin's README says why). Start Claude Code in it, and ask for a run in
one sentence, naming the package and its version. For example:

```
$ mkdir utadoli-runs
$ cd utadoli-runs
$ claude
> use utadoli to check the licenses of zlib 1.3
```

When Claude Code starts in a directory for the first time, it asks whether
you trust the folder, and the answer already selected is "No, exit".
Choose "Yes, I trust this folder" to go on; the other answer closes
Claude Code.

The first run builds the tool image on your machine, which takes a while.

The plugin's [README](plugins/utadoli/README.md) covers the
requirements, what the plugin runs and sends, what to know before you start
a run, how a run goes and what you do with its results, and what to do when a run
stops.

## What is in this repository

| Path | What it is |
|---|---|
| [`plugins/utadoli/`](plugins/utadoli/) | The plugin that `/plugin install` installs: skills, hooks, container definition, schemas and glossary |
| [`.claude-plugin/`](.claude-plugin/) | The catalog that `/plugin marketplace add` reads |
| [`scripts/`](scripts/) | Tools for working from a clone: packing the plugin into files to install or hand to someone (see Install from files), setting up a place to run, and checking that the plugin points at nothing outside itself |
| [`assets/`](assets/) | The figures in this README |
| [`LICENSE`](LICENSE), [`AUTHORS`](AUTHORS) | The license of this project, and its authors |
| [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), [`SECURITY.md`](SECURITY.md) | How to take part, and how to report a security problem |

## Getting help

Ask questions, report problems and suggest ideas in
[issues](https://github.com/sony/utadoli/issues). Everyone
taking part there is asked to follow
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

## Security

Do not report security problems in public issues. See
[`SECURITY.md`](SECURITY.md).

## Contributing

Issues are welcome now: questions, bug reports and suggestions.
Pull requests are not accepted yet.
[`CONTRIBUTING.md`](CONTRIBUTING.md) says what to put in an issue.

## License

Copyright 2026 Sony Group Corporation

utadoli is released under the MIT License. See [`LICENSE`](LICENSE); the
authors are listed in [`AUTHORS`](AUTHORS).

Most of the code and documentation in this repository was written with AI
assistance. The maintainers review every change and take responsibility for
what is published.
