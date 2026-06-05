"""
Загрузка датасета html-boilerplate-labeled и разбиение по page_id.
"""

from __future__ import annotations

import random
from typing import TypedDict


class PageRecord(TypedDict):
    page_id: str
    source: str
    labeled_html: str
    html: str


def load_pages(max_pages: int, seed: int) -> list[PageRecord]:
    from datasets import load_dataset

    ds = load_dataset("williambrach/html-boilerplate-labeled", split="train", streaming=True)
    pages: list[PageRecord] = []
    for i, row in enumerate(ds):
        if i >= max_pages:
            break
        pages.append(
            {
                "page_id": row["page_id"],
                "source": row.get("source", ""),
                "labeled_html": row["labeled_html"],
                "html": row.get("html") or row["labeled_html"],
            }
        )
    rng = random.Random(seed)
    rng.shuffle(pages)
    return pages


def make_test_ids(pages: list[PageRecord], test_fraction: float) -> set[str]:
    n_test = max(1, int(len(pages) * test_fraction))
    return {pg["page_id"] for pg in pages[:n_test]}
