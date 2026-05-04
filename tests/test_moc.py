"""Tests for MOC managed-section parsing and rewriting."""

from invest.moc import (
    find_section,
    format_grouped_section_body,
    format_section_body,
    replace_grouped_section,
    replace_managed_sections,
)


def test_find_existing_section() -> None:
    lines = [
        "# Title",
        "",
        "## Companies",
        "",
        "- [[A]]",
        "- [[B]]",
        "",
        "## Research",
        "",
        "- [[X]]",
    ]
    sec = find_section(lines, "Companies")
    assert sec is not None
    assert sec.heading == "Companies"
    assert sec.start_line == 2
    assert sec.end_line == 7  # exclusive; the blank line before next ##


def test_find_missing_section_returns_none() -> None:
    lines = ["# Title", "", "## Other", ""]
    assert find_section(lines, "Companies") is None


def test_find_section_at_eof() -> None:
    lines = ["# Title", "", "## Notes", "", "- [[X]]"]
    sec = find_section(lines, "Notes")
    assert sec is not None
    assert sec.start_line == 2
    assert sec.end_line == 5  # full length


def test_format_section_body_with_items() -> None:
    body = format_section_body(["A", "B"])
    assert body == ["", "- [[A]]", "- [[B]]", ""]


def test_format_section_body_empty_uses_placeholder() -> None:
    body = format_section_body([])
    assert body == ["", "_(none yet)_", ""]


def test_replace_existing_section_preserves_intro() -> None:
    text = (
        "# Title\n\n"
        "Intro paragraph.\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## Research\n\n_(none yet)_\n"
    )
    out = replace_managed_sections(text, {"Companies": ["Lumentum (LITE)"]})
    assert "Intro paragraph." in out
    assert "- [[Lumentum (LITE)]]" in out
    assert "## Research" in out  # untouched
    assert "_(none yet)_" in out  # research placeholder still there


def test_replace_missing_section_appends() -> None:
    text = "# Title\n\nintro\n"
    out = replace_managed_sections(text, {"Notes": ["A", "B"]})
    assert out.startswith("# Title")
    assert "## Notes" in out
    assert "- [[A]]" in out
    assert "- [[B]]" in out


def test_replace_preserves_unmanaged_h2() -> None:
    text = (
        "# Title\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## My Custom Section\n\nThis is mine.\n"
    )
    out = replace_managed_sections(text, {"Companies": ["X"]})
    assert "## My Custom Section" in out
    assert "This is mine." in out
    assert "- [[X]]" in out


def test_replace_empty_items_uses_placeholder() -> None:
    text = "# Title\n\n## Notes\n\n- [[old]]\n"
    out = replace_managed_sections(text, {"Notes": []})
    assert "- [[old]]" not in out
    assert "_(none yet)_" in out


def test_replace_multiple_sections_at_once() -> None:
    text = (
        "# Title\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## Research\n\n_(none yet)_\n"
    )
    out = replace_managed_sections(
        text, {"Companies": ["A"], "Research": ["R1", "R2"]}
    )
    assert "- [[A]]" in out
    assert "- [[R1]]" in out
    assert "- [[R2]]" in out


def test_replace_idempotent() -> None:
    text = "# Title\n\n## Notes\n\n- [[A]]\n- [[B]]\n"
    once = replace_managed_sections(text, {"Notes": ["A", "B"]})
    twice = replace_managed_sections(once, {"Notes": ["A", "B"]})
    assert once == twice


def test_replace_preserves_frontmatter_unaware() -> None:
    """moc.replace_managed_sections operates on body text only.

    Frontmatter is split off by frontmatter.parse before this is called.
    Verify that if a fake frontmatter-looking thing appears in the body,
    it's preserved.
    """
    text = "# Title\n\n```\n---\nfake: yaml\n---\n```\n\n## Notes\n\n_(none yet)_\n"
    out = replace_managed_sections(text, {"Notes": ["X"]})
    assert "fake: yaml" in out
    assert "- [[X]]" in out


# --- Grouped (H3 sub-section) rendering ----------------------------------


def test_replace_grouped_section_renders_h3_subheadings() -> None:
    text = (
        "# Title\n\n"
        "Intro.\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## Research\n\n_(none yet)_\n"
    )
    groups = [
        ("Lasers", ["Lumentum (LITE)"]),
        ("Foundries", ["Tower Semiconductor (TSEM)"]),
    ]
    out = replace_grouped_section(text, "Companies", groups)
    assert "### Lasers" in out
    assert "### Foundries" in out
    assert "- [[Lumentum (LITE)]]" in out
    assert "- [[Tower Semiconductor (TSEM)]]" in out
    # H2 heading retained
    assert "## Companies" in out


def test_replace_grouped_section_skips_empty_groups() -> None:
    text = "# Title\n\n## Companies\n\n_(none yet)_\n"
    groups = [
        ("Lasers", ["Lumentum (LITE)"]),
        ("Foundries", []),  # empty — must be skipped
        ("Equipment & test", ["Aehr Test Systems (AEHR)"]),
    ]
    out = replace_grouped_section(text, "Companies", groups)
    assert "### Lasers" in out
    assert "### Equipment & test" in out
    assert "### Foundries" not in out


def test_replace_grouped_section_appends_when_h2_missing() -> None:
    text = "# Title\n\nintro\n"
    groups = [("Lasers", ["Lumentum (LITE)"])]
    out = replace_grouped_section(text, "Companies", groups)
    assert out.startswith("# Title")
    assert "## Companies" in out
    assert "### Lasers" in out
    assert "- [[Lumentum (LITE)]]" in out


def test_replace_grouped_section_preserves_other_content() -> None:
    text = (
        "# Title\n\n"
        "Intro paragraph.\n\n"
        "## Companies\n\n_(none yet)_\n\n"
        "## Research\n\n- [[Goldman 2026 cheat sheet]]\n\n"
        "## My Watch List\n\nNVDA, AVGO when cheap.\n"
    )
    groups = [("Lasers", ["Lumentum (LITE)"])]
    out = replace_grouped_section(text, "Companies", groups)
    assert "Intro paragraph." in out
    assert "## Research" in out
    assert "[[Goldman 2026 cheat sheet]]" in out
    assert "## My Watch List" in out
    assert "NVDA, AVGO when cheap." in out
    assert "### Lasers" in out


def test_format_grouped_section_body_with_groups() -> None:
    body = format_grouped_section_body(
        [
            ("Lasers", ["Lumentum (LITE)", "Coherent (COHR)"]),
            ("Foundries", ["Tower Semiconductor (TSEM)"]),
        ]
    )
    text = "\n".join(body)
    assert "### Lasers" in text
    assert "- [[Lumentum (LITE)]]" in text
    assert "- [[Coherent (COHR)]]" in text
    assert "### Foundries" in text
    assert "- [[Tower Semiconductor (TSEM)]]" in text


def test_format_grouped_section_body_all_empty_uses_placeholder() -> None:
    # All groups empty
    body = format_grouped_section_body([("Lasers", []), ("Foundries", [])])
    assert body == ["", "_(none yet)_", ""]
    # Or no groups at all
    assert format_grouped_section_body([]) == ["", "_(none yet)_", ""]
