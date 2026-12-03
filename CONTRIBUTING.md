<!-- SPDX-License-Identifier: MIT -->
<!-- SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation -->

# Contributing to utadoli

Thank you for your interest in utadoli. This document explains how to report problems and how to propose changes.

## What this project is, and what it is not

What utadoli does is described in the [README](README.md).

This project does not give legal advice, and neither do its maintainers. We are happy to discuss how the tool handles a license, a file format or an ecosystem. We cannot tell you how to interpret a license for your own use, or whether you may provide what you build with it. Please ask your legal team for that.

## Before you post anything: keep information about your own software out

A run of this tool works on the software you provide. Its outputs can contain information that is not yours to publish. These outputs are the run directory (where a run keeps its working files and results), reports, SBOMs, screenshots of the approval screens, and logs. This information can include file lists of what you provide, paths and host names inside your company, proprietary source code, or the names of the people who approved a conclusion.

Before you attach anything to an issue:

- Do not attach proprietary source code, or a whole run directory.
- Reduce the example to the smallest public OSS package that shows the problem, if you can.
- Remove or replace internal paths, host names, user names, e-mail addresses and tokens.

Issues are public. Assume that anything you post stays public.

## Asking a question, reporting a problem or giving feedback

If a run stopped, see [Troubleshooting](plugins/utadoli/README.md#troubleshooting) in the plugin's README first. Then search the existing issues. If you find one that matches, add what you know to it instead of opening a new one.

Please use one of the [issue forms](https://github.com/sony/utadoli/issues/new/choose). Each form says when to use it and asks for what we need for that kind of report. If a run marked an adapter gap, the run does not send that signal to us; posting it is your choice.

Security vulnerabilities must not be reported in public issues. See [SECURITY.md](SECURITY.md). To report a violation of the Code of Conduct, see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

When the tool is wrong about a license, tell us which file, which value the tool produced, which value you expected, and where your expected value comes from (the license text, the upstream author's statement, an open dataset). We decide whether to change the tool based on that evidence, not on who reported it.

## Pull requests are not accepted yet

At this time, utadoli does not accept pull requests. We plan to accept them once we are ready, and this document will then explain how.

To propose a change, open an issue and describe the problem it solves.

## Using AI tools

You may use AI tools to write an issue. You are responsible for what you submit: understand it, and check that it is correct and that it contains no information about your own software (see above).

## License

utadoli is released under the MIT License. See [LICENSE](LICENSE).

## Code of Conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md). It applies to everyone who takes part.
