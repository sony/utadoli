#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Check a screen against the wording the person confirmed.

The three gates that record what a person said take the sentences from one file
the person edits and confirms, and report what was written inside a
``wording/confirmed`` block. That report is the one moment those gates make a
claim about that file, so this checks the claim: **the block is the file**,
byte-for-byte against a fresh render.

Catches the failure this was built for: the screen shows one sentence while the
file holds another. **A person approves the screen, not the file**, so a screen
that differs from the file means they approved something they never saw.

**Only that one check.** Stage 1's second check -- every line in the block was
put in front of the person earlier in the session -- has no counterpart here,
because the person read the file themselves: the file *is* what they were shown.
What stage 1's second check guards against on this side (a sentence reaching the
run that the file does not hold) is not visible in one turn, so the closing
consistency check holds the artifacts against the file instead (invariant I15).

Which name a block reports is not taken from the block. Every wording the file
holds is rendered and the block has to equal one of them, so a block that names a
wording it did not come from fails rather than steering the check.

**The draft shown before the confirmation is checked the same way**
(``--draft``): a ``wording/draft`` block has to equal the block rebuilt from
the file the person is asked to open, which is built only while that file is
still the draft placed in the run. A screen asking them to confirm sentences it
does not show as the file holds them is asking about other sentences.

What it does not do: judge the wording, or decide whether the sentence is right.
That is the person's, at the gate. This compares text against a file.

CLI:
  check_screen_vs_wording.py --screen <path> --wording <path> --names <path>
                             [--expect-name <name>]
  check_screen_vs_wording.py --screen <path> --draft <.side/<stage>-wording.yaml>
                             --names <path>

``--screen`` is the text that reached the person; a hook passes the assistant's
turn. ``--expect-name`` is for the one case the screen cannot answer: the block is
missing entirely, and only the caller knows whether it should have been there.

Exit 0 = the screen agrees with the confirmed file (or the draft); 1 = it does
not (findings are printed); 2 = usage error, or a draft no block can be built
from (not placed, or no longer the placed draft); 3 = no block of ours on this
screen, so there was nothing to check. Needs PyYAML (through ``render_wording``); read-only.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import render_wording as renderer  # noqa: E402
import screen_block  # noqa: E402


def rendered(path, names):
    """``{name: (block, excerpt)}`` for every wording the file holds."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    out = {}
    for name in renderer.confirmed_names(lines):
        try:
            out[name] = renderer.render_confirmed(path, name, names)
        except scope_renderer.RenderError:
            continue                    # not addressable after all; not ours
    return out


def check_draft(found, path, names):
    """Exit code for the ``wording/draft`` blocks on a screen, against ``path``."""
    mine = [block for block_id, block in found if block_id == renderer.BLOCK_DRAFT]
    if not mine:
        print("this screen has no block showing the run's draft (nothing to check)")
        return 3
    try:
        known = renderer.render_draft(path, names)
    except (OSError, ValueError, scope_renderer.RenderError) as error:
        print(f"no block of the draft can be built from {path}: {error}")
        return 2
    if any(block != known for block in mine):
        print("- the block matches no draft rebuilt from the file the person is "
              f"asked to open. Paste the block render_wording.py --draft built, "
              f"unchanged (draft: {path})")
        return 1
    print(f"the block agrees with the run's draft ({path})")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--screen", required=True, type=Path)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--wording", type=Path,
                       help="the run's overrides/<stage>-wording.yaml")
    which.add_argument("--draft", type=Path,
                       help="the run's .side/<stage>-wording.yaml, for the "
                            "wording/draft block")
    ap.add_argument("--names", required=True, type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--expect-name",
                    help="the wording this screen had to report, when the caller "
                         "knows one was written")
    args = ap.parse_args(argv)

    try:
        screen = args.screen.read_text(encoding="utf-8")
        names = scope_renderer.read_names(args.names)
    except OSError as error:
        print(f"cannot read the input: {error}", file=sys.stderr)
        return 2

    found, _ = screen_block.parse(screen)
    if args.draft:
        return check_draft(found, args.draft, names)
    mine = [block for block_id, block in found
            if block_id == renderer.BLOCK_CONFIRMED]
    if not mine:
        if not args.expect_name:
            print("this screen has no block showing confirmed wording "
                  "(nothing to check)")
            return 3
        print(f"the block showing what was written is not on the screen: a "
              f"screen that wrote {args.expect_name} pastes the block "
              f"render_wording.py built, unchanged (the block starts at the "
              f"dotted line carrying [{renderer.BLOCK_CONFIRMED}])")
        return 1

    try:
        known = rendered(args.wording, names)
    except (OSError, ValueError, scope_renderer.RenderError) as error:
        print(f"cannot read the confirmed-wording file: {error}", file=sys.stderr)
        return 2

    problems, checked = [], []
    for block in mine:
        name = next((n for n, (text, _) in known.items() if text == block), None)
        if name is None:
            problems.append(
                "the block matches no sentence rebuilt from the confirmed-"
                f"wording file. Paste the block unchanged (confirmed-wording "
                f"file: {args.wording})")
            continue
        checked.append(name)

    if problems:
        print("\n".join(f"- {p}" for p in problems))
        return 1
    print(f"the block agrees with the confirmed-wording file ({' / '.join(checked)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
