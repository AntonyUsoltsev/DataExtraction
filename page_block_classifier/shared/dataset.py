"""
Обход подготовленного корпуса WebClasSeg-25 и разбиение train/test.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path


def find_annotation_file(page_dir: Path) -> Path | None:
    for name in ("annotations_FC.json", "annotations_fc.json"):
        p = page_dir / name
        if p.is_file():
            return p
    return None


def list_page_dirs(data_root: Path) -> list[Path]:
    """Подкаталоги `<page_id>/dom.html`; при отсутствии — рекурсивный поиск."""
    dirs = [p for p in data_root.iterdir() if p.is_dir() and (p / "dom.html").is_file()]
    if dirs:
        dirs.sort(key=lambda p: p.name)
        return dirs
    nested = sorted({p.parent for p in data_root.rglob("dom.html")}, key=lambda p: str(p))
    return nested


def load_split_map(split_csv: Path) -> dict[str, str]:
    """page_id -> 'train' | 'test'"""
    mapping: dict[str, str] = {}
    with split_csv.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return mapping
        fields = {h.strip().lower(): h for h in reader.fieldnames}
        pid_key = fields.get("page_id") or fields.get("id") or "page_id"
        set_key = fields.get("set") or fields.get("split") or "set"
        for row in reader:
            pid = str(row.get(pid_key, "")).strip()
            split = str(row.get(set_key, "")).strip().lower()
            if pid and split in ("train", "test"):
                mapping[pid] = split
    return mapping


def assign_train_test(
    page_dirs: list[Path],
    *,
    split_csv: Path | None,
    test_fraction: float,
    seed: int,
) -> tuple[set[str], set[str]]:
    """Возвращает (train_page_ids, test_page_ids)."""
    if split_csv and split_csv.is_file():
        smap = load_split_map(split_csv)
        train_ids = {pid for pid, s in smap.items() if s == "train"}
        test_ids = {pid for pid, s in smap.items() if s == "test"}
        present = {p.name for p in page_dirs}
        train_ids &= present
        test_ids &= present
        if train_ids and test_ids:
            for pid in present:
                if pid not in train_ids and pid not in test_ids:
                    train_ids.add(pid)
            return train_ids, test_ids

    rng = random.Random(seed)
    names = [p.name for p in page_dirs]
    rng.shuffle(names)
    n_test = max(1, int(len(names) * test_fraction))
    test_set = set(names[:n_test])
    train_set = set(names[n_test:])
    return train_set, test_set


def resolve_split_csv(data_root: Path, split_csv: Path | None) -> Path | None:
    if split_csv is not None:
        return split_csv
    candidate = data_root / "split.csv"
    return candidate if candidate.is_file() else None
