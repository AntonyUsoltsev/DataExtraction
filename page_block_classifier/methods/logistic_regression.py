"""
Обучаемый метод: мультиномиальная логистическая регрессия по признакам листьев DOM.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from shared.evaluation import MethodResult
from shared.fc_labels import FC_CLASS_NAMES
from shared.page_data import build_xy_for_page

METHOD_NAME = "LR + DOM-признаки (7 FC)"


def run(
    page_dirs: list[Path],
    train_ids: set[str],
    test_ids: set[str],
    *,
    annotator: str | None,
) -> MethodResult:
    x_train_parts: list[np.ndarray] = []
    y_train_parts: list[np.ndarray] = []
    x_test_parts: list[np.ndarray] = []
    y_test_parts: list[np.ndarray] = []
    stats: Counter[str] = Counter()

    for pg in page_dirs:
        pid = pg.name
        x, y, n_lab, skip, n_hyu, n_res = build_xy_for_page(pg, annotator=annotator)
        stats["pages"] += 1
        stats["leaves_labeled"] += n_lab
        stats["leaves_skipped"] += skip
        stats["hyu_entries"] += n_hyu
        stats["hyu_resolved"] += n_res
        if n_lab == 0:
            stats["empty_pages"] += 1
            continue
        if pid in test_ids:
            x_test_parts.append(x)
            y_test_parts.append(y)
        elif pid in train_ids:
            x_train_parts.append(x)
            y_train_parts.append(y)

    if not x_train_parts or not x_test_parts:
        raise RuntimeError(
            "После разбиения train/test не хватает примеров. "
            "Проверьте split.csv или параметры разбиения."
        )

    x_train = np.vstack(x_train_parts)
    y_train = np.concatenate(y_train_parts)
    x_test = np.vstack(x_test_parts)
    y_test = np.concatenate(y_test_parts)

    scaler = StandardScaler()
    x_train_s = scaler.fit_transform(x_train)
    x_test_s = scaler.transform(x_test)

    clf = LogisticRegression(
        max_iter=400,
        class_weight="balanced",
        solver="lbfgs",
    )
    clf.fit(x_train_s, y_train)
    y_pred = clf.predict(x_test_s)

    test_pages = sum(
        1
        for pg in page_dirs
        if pg.name in test_ids and build_xy_for_page(pg, annotator=annotator)[2] > 0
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
            "train_pages": len(train_ids),
            "test_pages": len(test_ids),
            "hyu_entries": stats["hyu_entries"],
            "hyu_resolved": stats["hyu_resolved"],
            "leaves_skipped": stats["leaves_skipped"],
            "num_classes": len(FC_CLASS_NAMES),
        },
    )
