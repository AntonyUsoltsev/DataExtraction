"""
Сопоставление hyuIndex из разметки с узлом в dom.html.
"""

from __future__ import annotations

from bs4 import BeautifulSoup, Tag


def _preorder_tags(body: Tag) -> list[Tag]:
    out: list[Tag] = []
    for el in body.descendants:
        if not isinstance(el, Tag):
            continue
        if el.name in ("script", "style", "noscript"):
            continue
        out.append(el)
    return out


def find_tag_by_hyu(soup: BeautifulSoup, hyu_index: int) -> Tag | None:
    body = soup.body
    if body is None:
        return None

    s = str(hyu_index)
    for attr in ("hyu", "data-hyu", "data-hyu-index"):
        hit = soup.find(attrs={attr: s})
        if isinstance(hit, Tag):
            return hit
        hit = soup.find(attrs={attr: hyu_index})
        if isinstance(hit, Tag):
            return hit

    tags = _preorder_tags(body)
    if 0 <= hyu_index < len(tags):
        return tags[hyu_index]
    if 1 <= hyu_index <= len(tags):
        return tags[hyu_index - 1]
    return None
