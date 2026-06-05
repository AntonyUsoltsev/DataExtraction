"""
Метки FC для текстовых листьев DOM.
"""

from __future__ import annotations

from bs4 import BeautifulSoup, NavigableString, Tag

from .hyu_resolve import find_tag_by_hyu


def build_segment_root_labels(soup: BeautifulSoup, hyu_to_fc: dict[int, int]) -> dict[int, int]:
    """id(узла DOM) -> класс FC для корней сегментов."""
    id_to_fc: dict[int, int] = {}
    for hyu, fc in hyu_to_fc.items():
        tag = find_tag_by_hyu(soup, hyu)
        if tag is None:
            continue
        id_to_fc[id(tag)] = fc
    return id_to_fc


def label_for_text_leaf(text: NavigableString, id_to_fc: dict[int, int]) -> int | None:
    """Ближайший предок-корень сегмента задаёт класс листа."""
    cur: Tag | NavigableString | None = text.parent
    while cur is not None:
        if isinstance(cur, Tag) and id(cur) in id_to_fc:
            return id_to_fc[id(cur)]
        cur = cur.parent  # type: ignore[assignment]
    return None
