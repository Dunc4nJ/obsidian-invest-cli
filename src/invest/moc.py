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
