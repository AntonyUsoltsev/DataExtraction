"""
Разметка текстовых листьев DOM по атрибуту data-label на предках.

Датасет williambrach/html-boilerplate-labeled помечает основной текст как
data-label="content"; прочие размеченные регионы относятся к шаблону страницы.
"""

from __future__ import annotations

from bs4 import NavigableString, Tag

LABEL_CONTENT = 1
LABEL_BOILERPLATE = 0


def label_for_text_leaf(text: NavigableString) -> int | None:
    """
    Поднимается от листа к корню и берёт первый непустой data-label:
    content -> LABEL_CONTENT, иначе -> LABEL_BOILERPLATE.
    Если метки нет — None (лист не участвует в обучении и оценке).
    """
    cur: Tag | NavigableString | None = text
    while cur is not None:
        if isinstance(cur, Tag):
            raw = cur.get("data-label")
            if raw is not None and str(raw).strip() != "":
                key = str(raw).strip().lower()
                if key == "content":
                    return LABEL_CONTENT
                return LABEL_BOILERPLATE
        cur = cur.parent  # type: ignore[assignment]
    return None
