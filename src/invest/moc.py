"""Managed-section parse/replace for MOC markdown files.

A "managed section" is an H2 heading whose body is owned by the CLI.
Sync regenerates the body from folder reality. Anything outside managed
sections (frontmatter, H1, intro prose, custom H2 sections) is preserved.
"""

from dataclasses import dataclass


@dataclass
class Section:
    heading: str
    start_line: int  # line index of "## heading" line
    end_line: int  # exclusive; index of next "## " line or len(lines)


def find_section(lines: list[str], heading: str) -> Section | None:
    """Find the H2 section with the given heading. Returns None if not found."""
    target = f"## {heading}"
    start = None
    for i, line in enumerate(lines):
        if line.strip() == target:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break
    return Section(heading=heading, start_line=start, end_line=end)


def format_section_body(items: list[str], placeholder: str = "_(none yet)_") -> list[str]:
    """Lines that should appear AFTER the heading (heading itself excluded).

    Format: blank line, bulleted wiki-link items, blank line.
    If items is empty: blank, placeholder, blank.
    """
    if not items:
        return ["", placeholder, ""]
    bullets = [f"- [[{it}]]" for it in items]
    return ["", *bullets, ""]


def replace_managed_sections(text: str, updates: dict[str, list[str]]) -> str:
    """For each (heading, items) in updates, replace section body in text.

    Headings missing from text are appended at the end.
    Other content is preserved verbatim.
    Items are bare names; wiki-link wrapping is added.
    """
    lines = text.split("\n")
    appends: list[tuple[str, list[str]]] = []

    # Process headings that exist; collect missing ones to append at end.
    # We must reprocess sections each iteration because line numbers shift
    # as we mutate. So: do them one at a time.
    pending = list(updates.items())
    while pending:
        heading, items = pending.pop(0)
        sec = find_section(lines, heading)
        body = format_section_body(items)
        if sec is None:
            appends.append((heading, items))
            continue
        new_body = body[:]
        # Ensure a trailing blank if next heading follows
        if sec.end_line < len(lines):
            if new_body and new_body[-1] != "":
                new_body.append("")
        lines[sec.start_line + 1 : sec.end_line] = new_body

    for heading, items in appends:
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(f"## {heading}")
        lines.extend(format_section_body(items))

    return "\n".join(lines)


def format_grouped_section_body(
    groups: list[tuple[str, list[str]]],
    placeholder: str = "_(none yet)_",
) -> list[str]:
    """Lines that should appear AFTER the H2 heading for a grouped section.

    Each group is (subsection_heading, items). Renders as a sequence of
    H3 sub-sections, each with bulleted wiki-link items. Empty groups
    (items=[]) are skipped — their heading is not rendered.

    If ALL groups are empty (or the groups list itself is empty), emits
    a single placeholder line (matching the flat-section convention).
    """
    non_empty = [(h, items) for h, items in groups if items]
    if not non_empty:
        return ["", placeholder, ""]
    out: list[str] = []
    for heading, items in non_empty:
        out.append("")
        out.append(f"### {heading}")
        out.append("")
        for it in items:
            out.append(f"- [[{it}]]")
    out.append("")
    return out


def replace_grouped_section(
    text: str,
    heading: str,
    groups: list[tuple[str, list[str]]],
) -> str:
    """Replace the body of an H2 section with a grouped (H3) layout.

    The H2 heading itself is preserved (or appended if missing). Body becomes
    a series of H3 sub-sections with bulleted items. Empty sub-sections are
    skipped. Other content in the file is preserved verbatim.
    """
    lines = text.split("\n")
    body = format_grouped_section_body(groups)
    sec = find_section(lines, heading)
    if sec is None:
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(f"## {heading}")
        lines.extend(body)
    else:
        new_body = body[:]
        if sec.end_line < len(lines):
            if new_body and new_body[-1] != "":
                new_body.append("")
        lines[sec.start_line + 1 : sec.end_line] = new_body
    return "\n".join(lines)
