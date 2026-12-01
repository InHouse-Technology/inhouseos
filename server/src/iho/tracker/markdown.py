"""Markdown of a project's kickoff and closing (LAB-266) and of an action's or decision's context (LAB-270),
rendered on the server for the project page and the item page.

Same engine as the brain screens (markdown-it, CommonMark) with raw HTML off, so any tag in the text
comes out escaped. Links keep their href only for http(s), open in a new tab without the referrer; any
other scheme or a relative path loses the href and stays as text. Images become a text placeholder (no
outside request from the page). Headings drop two levels, under the page's own h1 and section h2.
"""
from __future__ import annotations

from functools import lru_cache
from html import escape

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore

HEADING_SHIFT = 2


def _safe_links(state: StateCore) -> None:
    for block in state.tokens:
        if block.type in ("heading_open", "heading_close"):
            level = min(int(block.tag[1]) + HEADING_SHIFT, 6)
            block.tag = f"h{level}"
        for token in block.children or ():
            if token.type != "link_open":
                continue
            href = str(token.attrs.get("href", ""))
            if href.lower().startswith(("http://", "https://")):
                token.attrs["rel"] = "noopener noreferrer"
                token.attrs["target"] = "_blank"
            else:
                token.attrs.pop("href", None)


def _render_image(self, tokens, idx, options, env) -> str:
    alt = self.renderInlineAsText(tokens[idx].children or [], options, env)
    return f'<span class="muted">[imagem{": " + escape(alt) if alt else ""}]</span>'


@lru_cache(maxsize=1)
def _md() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.core.ruler.push("tracker_safe_links", _safe_links)
    md.add_render_rule("image", _render_image)
    return md


def render(text: str | None) -> str | None:
    """HTML of the Markdown text, safe to place in the page; None when there is no text."""
    if not text or not text.strip():
        return None
    return _md().render(text)
