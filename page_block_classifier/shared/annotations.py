"""
Загрузка FC-разметки из annotations_FC.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .fc_labels import fc_class_id


def _pick_annotator(nodes_obj: dict[str, Any], annotator: str | None) -> str:
    keys = sorted(nodes_obj.keys())
    if not keys:
        raise ValueError("В JSON нет ключа 'nodes' с аннотаторами")
    if annotator is not None:
        if annotator not in nodes_obj:
            raise KeyError(f"Нет аннотатора {annotator!r}, доступны: {keys}")
        return annotator
    return keys[0]


def load_hyu_to_fc(
    json_path: Path,
    *,
    annotator: str | None = None,
) -> dict[int, int]:
    """
    Возвращает словарь hyuIndex -> id класса FC (0..6).
    При дубликате hyuIndex сохраняется первое встретившееся значение.
    """
    data = json.loads(json_path.read_text(encoding="utf-8"))
    nodes_obj = data.get("nodes")
    if not isinstance(nodes_obj, dict):
        raise ValueError(f"Ожидался объект 'nodes' в {json_path}")

    ann = _pick_annotator(nodes_obj, annotator)
    entries = nodes_obj[ann]
    if not isinstance(entries, list):
        raise ValueError(f"nodes[{ann!r}] должен быть списком")

    out: dict[int, int] = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        hyu = item.get("hyuIndex")
        tag = item.get("tagType")
        if hyu is None:
            continue
        cid = fc_class_id(tag)
        if cid is None:
            continue
        hi = int(hyu)
        if hi not in out:
            out[hi] = cid
    return out
