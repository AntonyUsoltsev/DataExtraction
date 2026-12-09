"""
Baseline: Mozilla Readability — извлечение «статьи» со страницы.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from ..shared.dataset import PageRecord
from ..shared.evaluation import MethodResult
from ..shared.extractor_protocol import labels_from_extracted_text
from ..shared.leaves import leaf_texts_and_labels

METHOD_NAME = "Mozilla Readability"
READABILITY_SCRIPT = Path(__file__).resolve().parents[1] / "node" / "readability_extract.mjs"


def extract_main_text(html: str) -> str:
    proc = subprocess.run(
        ["node", str(READABILITY_SCRIPT)],
        input=html.encode("utf-8", errors="replace"),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or f"node exit code {proc.returncode}")
    return proc.stdout.decode("utf-8", errors="replace")


def run(pages: list[PageRecord], test_ids: set[str]) -> MethodResult:
    if not READABILITY_SCRIPT.is_file():
        raise FileNotFoundError(
            f"Не найден скрипт Readability: {READABILITY_SCRIPT}. Выполните npm install."
        )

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
