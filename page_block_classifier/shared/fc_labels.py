"""
Семь функциональных классов (FC) датасета WebClasSeg-25.
"""

from __future__ import annotations

FC_CLASS_NAMES = (
    "Title",
    "Header",
    "Navigation",
    "Main content",
    "Footer",
    "Advertisement",
    "Image",
)

FC_NAME_TO_ID = {n.lower(): i for i, n in enumerate(FC_CLASS_NAMES)}


def normalize_fc_tag(tag: str | None) -> str | None:
    if tag is None:
        return None
    t = str(tag).strip().lower().replace("_", " ")
    t = " ".join(t.split())
    aliases = {
        "main": "main content",
        "maincontent": "main content",
        "main content": "main content",
        "nav": "navigation",
        "navigation bar": "navigation",
        "navbar": "navigation",
        "ad": "advertisement",
        "ads": "advertisement",
        "img": "image",
        "title": "title",
        "header": "header",
        "footer": "footer",
        "image": "image",
    }
    t = aliases.get(t, t)
    return t if t in FC_NAME_TO_ID else None


def fc_class_id(tag: str | None) -> int | None:
    key = normalize_fc_tag(tag)
    if key is None:
        return None
    return FC_NAME_TO_ID[key]
