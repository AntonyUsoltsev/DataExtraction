"""
Извлечение текстовых листьев и их эталонных меток из размеченного HTML.
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from .labels import label_for_text_leaf


def leaf_texts_and_labels(labeled_html: str) -> tuple[list[str], list[int]]:
    soup = BeautifulSoup(labeled_html, "lxml")
    texts: list[str] = []
    labels: list[int] = []
    body = soup.body
    if not body:
        return texts, labels
    for text in body.find_all(string=True, recursive=True):
        if not str(text).strip():
            continue
        parent = text.parent
        if parent is None or parent.name in ("script", "style", "noscript"):
            continue
        lab = label_for_text_leaf(text)
        if lab is None:
            continue
        texts.append(str(text).strip())
        labels.append(lab)
    return texts, labels
