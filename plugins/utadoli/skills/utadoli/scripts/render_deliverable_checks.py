#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Print what the tool checks in each file stage 9 report makes, and which of
them the signature at stage 10 verification covers.

A person shown the deliverables asks what will catch a mistake in them, and a
run answering in its own words said that stage 10 holds every deliverable
against the approved conclusion. It does not: the SBOMs are checked for their
encoding and for paths of the machine the run was made on, and nothing holds
the licenses they give against the conclusion. A person who believes the
opposite accepts the SBOMs unread, and they go out with no one having read
them. So a screen that says what a later check covers pastes this block,
unchanged, instead of a sentence of the run's own
(``references/gates.md``, Answering what the person asks; the exit hook's
``check_reply_vs_calls.py`` holds such a sentence on a screen without it).

The rows say what the stopping checks of stage 10 verification look at, file by
file. They run over what report made at the end of report, and again at stage
10 (stage 10 verification's SKILL.md, Checks, items 2 to 8 and 12; the
orchestrator's SKILL.md, step 5a). The SBOMs are also validated against their
formats when report writes them (``transform_report_sbom.py``), which says
nothing about whether the licenses they give are the approved ones. Which files the signature covers is
``in_signed_substance`` in stage 10's ``transform_verification.py``. The
layer-2 test ``deliverable_checks_block.py`` holds the rows to both, so a check
or a file that changes there fails it until this table follows.

CLI:
  render_deliverable_checks.py

Exit 0 = printed; 2 = usage error. Stdlib only, reads nothing.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_block  # noqa: E402

BLOCK_ID = "report/deliverable-checks"
TITLE = ("What the tool checks in each file report makes, and what your "
         "signature covers")

NO_PATH = "no path of the machine the run was made on"
ENCODING = "the text encoding"

# (what, files, compared with the approved conclusion, what is checked,
#  covered by the signature at stage 10)
ROWS = (
    ("Attribution file and license texts",
     ("report/ATTRIBUTION_NOTICES.txt", "report/LICENSES/"),
     True,
     ("the full text of each concluded license is there",
      "each rights holder's notice is there as the source file has it",
      "a notice you took out stands on your reason",
      "a package document put in is there as read",
      "no text of a license that was not chosen",
      ENCODING, NO_PATH),
     True),
    ("Records embedded in the binary",
     ("supplied/<unit>/<binary>",),
     True,
     ("each file's license in the records is the one you approved",
      NO_PATH),
     False),
    ("SBOMs",
     ("report/sbom-spdx.json", "report/sbom-cyclonedx.json"),
     False,
     ("the rules of SPDX 2.3 and CycloneDX 1.6, how each license is written "
      "included (when report writes them)",
      ENCODING, NO_PATH),
     False),
    ("Recipients' guide and report",
     ("report/README-for-recipients.md", "report/REPORT.md"),
     False,
     (ENCODING, NO_PATH,
      "the guide names each file not handed over yet (at stage 10 only)"),
     False),
)

# What no check covers in the SBOMs. The signing screen says it too, read from
# here (``render_signing_screen.py``, the placeholder ``{sbom_check}``), so the
# two screens cannot say different things of the SBOMs.
SBOM_UNCHECKED = (
    "No check holds the licenses the SBOMs give against the conclusion you "
    "approved. To check them, ask to see either SBOM whole.")

CLOSING = (
    "These checks run at the end of stage 9 report and again at stage 10 "
    "verification, except where a line says otherwise.",
    SBOM_UNCHECKED,
)


def yes_no(value):
    return "yes" if value else "no"


def render():
    """The block, as a string ending in a newline."""
    lines = [TITLE, screen_block.opening_rule(BLOCK_ID)]
    for index, (what, files, compared, checked, signed) in enumerate(ROWS):
        if index:
            lines.append("")
        lines.append(f"{what}: {', '.join(files)}")
        lines.append(f"Compared with the conclusion you approved: "
                     f"{yes_no(compared)}")
        lines.append(f"Checked: {'; '.join(checked)}")
        lines.append(f"Covered by your signature at stage 10: "
                     f"{yes_no(signed)}")
    lines.append("")
    lines += CLOSING
    lines += [screen_block.closing_rule(), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.parse_args(argv)
    sys.stdout.write(render())
    return 0


if __name__ == "__main__":
    sys.exit(main())
