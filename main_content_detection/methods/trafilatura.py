"""
Baseline: Trafilatura — извлечение основного текста страницы.
"""

from __future__ import annotations

import numpy as np

from ..shared.dataset import PageRecord
from ..shared.evaluation import MethodResult
from ..shared.extractor_protocol import labels_from_extracted_text
from ..shared.leaves import leaf_texts_and_labels

METHOD_NAME = "Trafilatura"


def extract_main_text(html: str) -> str:
    import trafilatura

    return trafilatura.extract(html, include_comments=False, include_tables=True) or ""


def run(pages: list[PageRecord], test_ids: set[str]) -> MethodResult:
    y_true: list[int] = []
    y_pred: list[int] = []
    pages_ok = 0
    empty_pages = 0
    failed_pages = 0

    for pg in pages:
        if pg["page_id"] not in test_ids:
            continue
        texts, labels = leaf_texts_and_labels(pg["labeled_html"])
        if not texts:
            empty_pages += 1
            continue
        try:
            extracted = extract_main_text(pg["html"])
            preds = labels_from_extracted_text(extracted, texts)
        except Exception as exc:
            failed_pages += 1
            print(f"WARN {METHOD_NAME}: page {pg['page_id']}: {exc}")
            continue
        pages_ok += 1
        y_true.extend(labels)
        y_pred.extend(preds)

    return MethodResult(
        name=METHOD_NAME,
        y_true=np.asarray(y_true),
        y_pred=np.asarray(y_pred),
        pages=pages_ok,
        empty_pages=empty_pages,
        failed_pages=failed_pages,
    )
