"""
Протокол оценки document-level extractors на разметке листьев DOM.

Extractor возвращает агрегированный текст страницы. Чтобы сравнить его
с leaf-level разметкой, лист помечается как content, если его нормализованный
текст входит в извлечённый фрагмент; иначе — boilerplate.
"""

from __future__ import annotations

import re

from .labels import LABEL_BOILERPLATE, LABEL_CONTENT


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def labels_from_extracted_text(extracted: str, leaf_texts: list[str]) -> list[int]:
    extracted_norm = normalize_text(extracted)
    preds: list[int] = []
    for leaf in leaf_texts:
        leaf_norm = normalize_text(leaf)
        if len(leaf_norm) < 3:
            preds.append(LABEL_BOILERPLATE)
            continue
        preds.append(LABEL_CONTENT if leaf_norm in extracted_norm else LABEL_BOILERPLATE)
    return preds
