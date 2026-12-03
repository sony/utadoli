#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation

"""Render the wording a person confirmed as the block a gate pastes.

The three gates that record what a person said -- conclusion, assessment,
verification (with the signature) -- take the sentences from one file the person
edits and confirms. **The report after the write is the one moment those gates
make a claim about that file**, so it goes on screen as a block: built here from
the file itself, pasted unchanged, and checkable line by line against
what the file holds.

This is the same shape stage 1's ``scope/confirmed`` has, with the
material changed: there the file is the declaration, here it is the confirmed
wording. One block id serves all three gates (``wording/confirmed``), because all
three are checked the same way -- there is no second thing to tell apart, which is
what a block id is for.

**The block says whose sentence it is** (``Written by``): the run's draft saved
unchanged, the person's own words that the run typed in (named on the file's
``my_own_words`` line), or the person's, from comparing the file with the run's
draft placed beside it (``<stage>-wording.drafted.yaml``). A draft saved unchanged
is a confirmation, and the records still keep it as the run's sentence; the
screen says the same, so the person sees it where they confirmed it.

**The draft goes on the screen that asks for the confirmation** (``wording/draft``).
A screen that only names the file leaves the person to open it before they can
read what they are asked to confirm, and the sentences reach them only if they
ask. So the block of the draft carries the ``wordings:`` part of the file they
are asked to open (``.side/<stage>-wording.yaml``), line for line, with that
file's path and hash. It is built only while that file is still the draft
placed in the run (``overrides/<stage>-wording.drafted.yaml``): once the two
differ, the file is the person's, and a block of it would show their edit as
the run's draft.

**Nothing in a block is written here.** The words it carries come from the
name table at run time (the scope skill's ``references/screen-names.md``); this
module holds no copy. Sentences -- why this wording, what it means, what to do
next -- are the orchestrator's to write **outside** the block.

CLI:
  render_wording.py --wording <overrides/<stage>-wording.yaml> --name <name>
                    --names <screen-names.md> [--out <path>]
  render_wording.py --draft <.side/<stage>-wording.yaml>
                    --names <screen-names.md> [--out <path>]

Exit 0 = block written; 1 = the file does not carry that name, the draft is not
placed or is no longer the placed draft, or a name is missing from the table
(fail closed -- an unnamed value must not reach a person); 2 = usage error.
Needs PyYAML (through ``wording``, to compare the file with the run's draft);
read-only apart from --out.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_scope as scope_renderer  # noqa: E402
import screen_block  # noqa: E402
import wording  # noqa: E402

BLOCK_CONFIRMED = "wording/confirmed"
BLOCK_DRAFT = "wording/draft"

# The keys this renderer takes from the name table; the table has one row for
# each, and no row without a use here.
KEYS = ("title.wording-confirmed", "title.wording-draft", "label.source", "label.lines",
        "label.written-by", "value.written-by.draft", "value.written-by.given",
        "value.written-by.person")


def written_by(path, name, names):
    """The block's lines saying whose sentence it is, as the records keep it.

    One line for a wording that is one sentence; one line per field for a
    wording that carries two (the signature's points: ``item`` and ``note``). The
    answer comes from comparing the confirmed file with the run's draft placed
    beside it -- the same comparison the fill makes, so the screen says what the
    record says.
    """
    try:
        wordings = wording.load(path)
        drafted = wording.load_drafted(path)
        own = wording.own_words(path)
    except wording.WordingError as error:
        raise scope_renderer.RenderError(str(error)) from error
    if name not in wordings:
        raise scope_renderer.RenderError(f"the file does not carry {name!r}")
    value = wordings[name]
    fields = [None] if isinstance(value, str) else list(value)

    def who(field):
        answer = wording.whose(wordings, drafted, own, name, field or "note")
        return scope_renderer.name_for(names, f"value.written-by.{answer}")

    label = scope_renderer.name_for(names, "label.written-by")
    if fields == [None]:
        return [f"{label}: {who(None)}"]
    pad = " " * (scope_renderer.width(label) + 2)
    width = max(len(field) for field in fields)
    return [(f"{label}: " if index == 0 else pad) + f"{field.ljust(width)}  {who(field)}"
            for index, field in enumerate(fields)]


def confirmed_names(lines):
    """Every wording name the file carries, in the order it carries them."""
    return [item.split(".", 1)[1]
            for item in scope_renderer.addressable(lines)
            if item.startswith("wordings.")]


def render_confirmed(path, name, names):
    """The block reporting one confirmed wording, and the file's own lines it carries.

    Returns ``(block, excerpt)``. The caller needs the excerpt separately to hold
    the artifact against it: the sentence that reached the run has to be the
    sentence in these lines.
    """
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    start, end = scope_renderer.find_item(lines, f"wordings.{name}")
    excerpt = lines[start - 1:end]
    label = scope_renderer.name_for(names, "label.source")
    body = [scope_renderer.name_for(names, "title.wording-confirmed"),
            screen_block.opening_rule(BLOCK_CONFIRMED)]
    body += excerpt
    body += [""] + written_by(path, name, names)
    body += [f"{label}: {Path(path).resolve()}",
             " " * (scope_renderer.width(label) + 2) + scope_renderer.content_hash(path),
             f"{scope_renderer.name_for(names, 'label.lines')}: {start}-{end}",
             screen_block.closing_rule(), ""]
    return "\n".join(body), excerpt


def render_draft(path, names):
    """The block showing the run's draft in the file the person is asked to open.

    ``path`` is ``<run>/.side/<stage>-wording.yaml``. Refuses when the draft is
    not placed in the run beside the file it will be confirmed as, when the
    file is no longer byte for byte that placed draft (it is the person's by
    then), and when the draft is not one the fill would take (a broken format,
    or a ``my_own_words`` line the run wrote) -- the same refusals the fill
    makes, given before the person is asked rather than after they answered.
    """
    path = Path(path)
    if path.parent.name != ".side" or not path.name.endswith("-wording.yaml"):
        raise scope_renderer.RenderError(
            f"{path} is not a draft the person is asked to open "
            f"(<run>/.side/<stage>-wording.yaml)")
    confirmed = path.parent.parent / "overrides" / path.name
    placed = wording.drafted_path(confirmed)
    if not path.is_file():
        raise scope_renderer.RenderError(f"the draft {path} is not written yet")
    try:
        wording.load_drafted(confirmed)
    except wording.WordingError as error:
        raise scope_renderer.RenderError(str(error)) from error
    if path.read_bytes() != placed.read_bytes():
        raise scope_renderer.RenderError(
            f"{path} is no longer the draft placed in the run ({placed}): the "
            f"file is the person's now, and a block of it would show their "
            f"change as the run's draft. Once they have confirmed it, report "
            f"the write with --wording")
    lines = path.read_text(encoding="utf-8").splitlines()
    start, end = scope_renderer.find_item(lines, "wordings")
    label = scope_renderer.name_for(names, "label.source")
    body = [scope_renderer.name_for(names, "title.wording-draft"),
            screen_block.opening_rule(BLOCK_DRAFT)]
    body += lines[start - 1:end]
    body += ["", f"{label}: {path.resolve()}",
             " " * (scope_renderer.width(label) + 2) + scope_renderer.content_hash(path),
             f"{scope_renderer.name_for(names, 'label.lines')}: {start}-{end}",
             screen_block.closing_rule(), ""]
    return "\n".join(body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--wording", type=Path,
                       help="the file the person confirmed")
    which.add_argument("--draft", type=Path,
                       help="the run's draft the person is asked to open "
                            "(<run>/.side/<stage>-wording.yaml)")
    ap.add_argument("--name", help="with --wording: the wording to report")
    ap.add_argument("--names", required=True, type=Path,
                    help="the scope skill's references/screen-names.md")
    ap.add_argument("--out", type=Path, help="write the block here instead of stdout")
    args = ap.parse_args(argv)
    if args.wording and not args.name:
        ap.error("--wording needs --name")
    if args.draft and args.name:
        ap.error("--draft shows every wording of the draft; it takes no --name")

    try:
        names = scope_renderer.read_names(args.names)
        if args.draft:
            block = render_draft(args.draft, names)
        else:
            block, _ = render_confirmed(args.wording, args.name, names)
    except (OSError, ValueError) as error:
        print(f"render_wording: cannot read an input: {error}", file=sys.stderr)
        return 1
    except scope_renderer.RenderError as error:
        print(f"render_wording: {error}", file=sys.stderr)
        return 1
    except screen_block.BlockError as error:
        print(f"render_wording: {error}", file=sys.stderr)
        return 1

    if args.out:
        args.out.write_text(block, encoding="utf-8")
    else:
        sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
