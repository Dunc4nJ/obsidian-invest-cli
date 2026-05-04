"""Tests for YAML frontmatter parse/render."""

from invest.frontmatter import parse, render


def test_parse_with_frontmatter() -> None:
    import datetime
    text = "---\ncreated: 2026-05-04\ntype: moc\n---\n# Title\n\nbody\n"
    fm, body = parse(text)
    # PyYAML parses bare YYYY-MM-DD as a datetime.date object (correct YAML behavior).
    assert fm == {"created": datetime.date(2026, 5, 4), "type": "moc"}
    assert body == "# Title\n\nbody\n"


def test_parse_no_frontmatter() -> None:
    text = "# Title\n\nbody\n"
    fm, body = parse(text)
    assert fm == {}
    assert body == text


def test_parse_empty_frontmatter() -> None:
    text = "---\n\n---\nbody\n"
    fm, body = parse(text)
    assert fm == {}
    assert body == "body\n"


def test_render_with_frontmatter() -> None:
    import datetime
    fm = {"created": datetime.date(2026, 5, 4), "type": "moc"}
    body = "# Title\n"
    out = render(fm, body)
    assert out.startswith("---\n")
    # Date object renders as unquoted YAML date literal — matches vault convention.
    assert "created: 2026-05-04" in out
    assert "type: moc" in out
    assert out.endswith("---\n# Title\n")


def test_render_empty_fm_returns_body() -> None:
    assert render({}, "body\n") == "body\n"


def test_roundtrip() -> None:
    import datetime
    fm = {"created": datetime.date(2026, 5, 4), "description": "A note", "type": "moc"}
    body = "\n# Heading\n\nProse.\n"
    fm2, body2 = parse(render(fm, body))
    assert fm2 == fm
    assert body2 == body


def test_render_preserves_key_order() -> None:
    fm = {"z_last": 1, "a_first": 2}
    out = render(fm, "")
    z_pos = out.index("z_last")
    a_pos = out.index("a_first")
    assert z_pos < a_pos


def test_render_long_description_stays_single_line() -> None:
    """YAML's default ~80-char wrap would break long description fields onto
    multiple lines. Vault convention is single-line descriptions; we override
    yaml's width to preserve that."""
    long_desc = (
        "Navigation hub for photonics — optical components, lasers, transceivers, "
        "silicon photonics, and the AI-datacenter optical supply chain."
    )
    fm = {"description": long_desc, "type": "moc"}
    out = render(fm, "")
    # The description must be on a single line
    assert f"description: {long_desc}" in out
    assert "\n  " not in out  # no continuation indent


def test_roundtrip_long_description() -> None:
    long_desc = (
        "Companies and research covering optical modules and engines, "
        "lasers (CW, EML, VCSEL), passive optical components."
    )
    fm = {"description": long_desc, "type": "moc"}
    body = "# Photonics\n"
    fm2, _ = parse(render(fm, body))
    assert fm2 == fm
