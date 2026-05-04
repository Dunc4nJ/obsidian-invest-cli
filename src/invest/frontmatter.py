"""YAML frontmatter parse/render for markdown notes."""

import re

import yaml

_FM_RE = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)


def parse(text: str) -> tuple[dict, str]:
    """Parse frontmatter from a markdown string.

    Returns (frontmatter_dict, body_text). Empty dict if no frontmatter.
    """
    m = _FM_RE.match(text)
    if not m:
        return {}, text
    fm = yaml.safe_load(m.group(1)) or {}
    return fm, m.group(2)


def render(fm: dict, body: str) -> str:
    """Render frontmatter + body as a single markdown string.

    If `fm` is empty, returns just `body`.
    `width` is set very high so long description fields stay on one line —
    the existing vault convention is single-line descriptions, and YAML's
    default ~80 char wrap would corrupt that style across rewrites.
    """
    if not fm:
        return body
    fm_text = yaml.safe_dump(
        fm,
        sort_keys=False,
        allow_unicode=True,
        width=10**9,
    ).strip()
    return f"---\n{fm_text}\n---\n{body}"
