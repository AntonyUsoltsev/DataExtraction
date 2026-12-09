"""
Обучаемый метод: логистическая регрессия по признакам листьев DOM.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
from bs4 import BeautifulSoup
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from ..shared.dataset import PageRecord
from ..shared.evaluation import MethodResult
from ..shared.features import FEATURE_DIM, extract_leaf_features
from ..shared.labels import LABEL_BOILERPLATE, LABEL_CONTENT, label_for_text_leaf

METHOD_NAME = "LR + DOM-признаки"


def _build_xy_for_page(labeled_html: str) -> tuple[np.ndarray, np.ndarray, int, int]:
    soup = BeautifulSoup(labeled_html, "lxml")
    examples = extract_leaf_features(soup)
    x_rows: list[list[float]] = []
    y_rows: list[int] = []
    skipped = 0
    for ex in examples:
        lab = label_for_text_leaf(ex.text_node)
        if lab is None:
            skipped += 1
            continue
        x_rows.append(ex.features)
        y_rows.append(lab)
    if not x_rows:
        return np.zeros((0, FEATURE_DIM), dtype=np.float64), np.zeros(0, dtype=np.int64), 0, skipped
    return np.asarray(x_rows, dtype=np.float64), np.asarray(y_rows, dtype=np.int64), len(y_rows), skipped


def run(pages: list[PageRecord], test_ids: set[str]) -> MethodResult:
    x_train_parts: list[np.ndarray] = []
    y_train_parts: list[np.ndarray] = []
    x_test_parts: list[np.ndarray] = []
    y_test_parts: list[np.ndarray] = []
    stats = Counter()

    for pg in pages:
        x, y, n_labeled, skipped = _build_xy_for_page(pg["labeled_html"])
        stats["pages"] += 1
        stats["leaves_labeled"] += n_labeled
        stats["leaves_skipped"] += skipped
        if n_labeled == 0:
            stats["empty_pages"] += 1
            continue
        if pg["page_id"] in test_ids:
            x_test_parts.append(x)
            y_test_parts.append(y)
        else:
            x_train_parts.append(x)
            y_train_parts.append(y)

    if not x_train_parts or not x_test_parts:
        raise RuntimeError("Недостаточно данных после разбиения. Увеличьте --max-pages.")

    x_train = np.vstack(x_train_parts)
    y_train = np.concatenate(y_train_parts)
    x_test = np.vstack(x_test_parts)
    y_test = np.concatenate(y_test_parts)

    scaler = StandardScaler()
    x_train_s = scaler.fit_transform(x_train)
    x_test_s = scaler.transform(x_test)

    clf = LogisticRegression(max_iter=200, class_weight="balanced", solver="lbfgs")
    clf.fit(x_train_s, y_train)
    y_pred = clf.predict(x_test_s)

    test_pages = sum(
        1
        for pg in pages
        if pg["page_id"] in test_ids and _build_xy_for_page(pg["labeled_html"])[2] > 0
    )

    return MethodResult(
        name=METHOD_NAME,
        y_true=y_test,
        y_pred=y_pred,
        pages=test_pages,
        empty_pages=stats["empty_pages"],
        extra={
            "train_leaves": int(x_train.shape[0]),
            "test_leaves": int(x_test.shape[0]),
            "train_content": int(np.sum(y_train == LABEL_CONTENT)),
            "train_boilerplate": int(np.sum(y_train == LABEL_BOILERPLATE)),
        },
    )
