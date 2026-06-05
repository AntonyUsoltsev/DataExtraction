"""
Построение обучающей выборки (X, y) для одной страницы.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from bs4 import BeautifulSoup

from .annotations import load_hyu_to_fc
from .dataset import find_annotation_file
from .features import FEATURE_DIM, extract_leaf_features
from .leaf_labels import build_segment_root_labels, label_for_text_leaf


def build_xy_for_page(
    page_dir: Path,
    *,
    annotator: str | None,
) -> tuple[np.ndarray, np.ndarray, int, int, int, int]:
    """
    Возвращает X, y, n_labeled, skipped_no_segment, n_hyu_in_json, n_hyu_resolved.
    """
    dom_path = page_dir / "dom.html"
    ann_path = find_annotation_file(page_dir)
    if ann_path is None:
        return (
            np.zeros((0, FEATURE_DIM), dtype=np.float64),
            np.zeros((0,), dtype=np.int64),
            0,
            0,
            0,
            0,
        )

    html = dom_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "lxml")
    hyu_to_fc = load_hyu_to_fc(ann_path, annotator=annotator)
    n_hyu = len(hyu_to_fc)
    id_to_fc = build_segment_root_labels(soup, hyu_to_fc)
    n_resolved = len(id_to_fc)

    x_rows: list[list[float]] = []
    y_rows: list[int] = []
    skipped = 0
    for ex in extract_leaf_features(soup):
        lab = label_for_text_leaf(ex.text_node, id_to_fc)
        if lab is None:
            skipped += 1
            continue
        x_rows.append(ex.features)
        y_rows.append(lab)

    if not x_rows:
        return (
            np.zeros((0, FEATURE_DIM), dtype=np.float64),
            np.zeros((0,), dtype=np.int64),
            0,
            skipped,
            n_hyu,
            n_resolved,
        )
    return (
        np.asarray(x_rows, dtype=np.float64),
        np.asarray(y_rows, dtype=np.int64),
        len(y_rows),
        skipped,
        n_hyu,
        n_resolved,
    )
