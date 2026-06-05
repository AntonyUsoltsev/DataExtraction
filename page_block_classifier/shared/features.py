"""
Признаки текстовых листьев DOM для классификации функциональных классов.

Вектор совпадает по смыслу с main_content_detection: длина текста, соседи,
img/a у родителя, глубина, one-hot тега (здесь в словаре также учтён img).
"""

from __future__ import annotations

from dataclasses import dataclass

from bs4 import BeautifulSoup, NavigableString, Tag

TAG_VOCAB = [
    "div",
    "span",
    "p",
    "a",
    "li",
    "td",
    "th",
    "h1",
    "h2",
    "h3",
    "h4",
    "strong",
    "em",
    "b",
    "i",
    "u",
    "code",
    "pre",
    "blockquote",
    "label",
    "button",
    "img",
    "other",
]
TAG_INDEX = {t: i for i, t in enumerate(TAG_VOCAB)}
FEATURE_DIM = 5 + len(TAG_VOCAB)


def _tag_bucket(name: str | None) -> str:
    if not name:
        return "other"
    n = name.lower()
    return n if n in TAG_INDEX else "other"


def _count_imgs(tag: Tag) -> int:
    return len(tag.find_all("img", recursive=True))


def _count_links(tag: Tag) -> int:
    return len(tag.find_all("a", recursive=True))


def _leaf_text_nodes(soup: BeautifulSoup) -> list[NavigableString]:
    body = soup.body
    if not body:
        return []
    out: list[NavigableString] = []
    for text in body.find_all(string=True, recursive=True):
        if not isinstance(text, NavigableString):
            continue
        parent = text.parent
        if parent is None or not isinstance(parent, Tag):
            continue
        if parent.name in ("script", "style", "noscript"):
            continue
        if not str(text).strip():
            continue
        out.append(text)
    return out


def _depth(tag: Tag) -> int:
    d = 0
    cur: Tag | None = tag
    while cur and cur.parent:
        d += 1
        cur = cur.parent if isinstance(cur.parent, Tag) else None
    return d


def _sibling_count(tag: Tag) -> int:
    p = tag.parent
    if not p or not isinstance(p, Tag):
        return 0
    return len([c for c in p.children if isinstance(c, Tag)])


@dataclass
class LeafExample:
    text_node: NavigableString
    features: list[float]
    tag_name: str


def extract_leaf_features(soup: BeautifulSoup) -> list[LeafExample]:
    rows: list[LeafExample] = []
    for text in _leaf_text_nodes(soup):
        parent = text.parent
        assert isinstance(parent, Tag)
        raw = str(text)
        text_len = float(len(raw.strip()))
        n_siblings = float(_sibling_count(parent))
        n_img = float(_count_imgs(parent))
        n_a = float(_count_links(parent))
        depth = float(_depth(parent))
        tag = _tag_bucket(parent.name)
        tag_oh = [0.0] * len(TAG_VOCAB)
        tag_oh[TAG_INDEX[tag]] = 1.0
        feats = [text_len, n_siblings, n_img, n_a, depth] + tag_oh
        rows.append(LeafExample(text_node=text, features=feats, tag_name=tag))
    return rows
