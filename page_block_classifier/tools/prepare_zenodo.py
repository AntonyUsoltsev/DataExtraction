"""
Сборка каталога для run_experiments.py из выгрузки Zenodo WebClasSeg-25.

Вход:
  data_zenodo/annotations.json
  data_zenodo/train_test_split.csv
  data_zenodo/mhtml.zip

Выход:
  <out>/split.csv
  <out>/<page_id>/dom.html
  <out>/<page_id>/annotations_FC.json
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

from tools.mhtml_to_html import decode_qp_soft_breaks, extract_html_from_mhtml_bytes

_ID_RE = re.compile(r"^(?P<base>[0-9a-f]+)_annotator(?P<n>\d+)$", re.I)


def base_page_id(record_id: str) -> str | None:
    match = _ID_RE.match(record_id.strip())
    return match.group("base") if match else None


def pick_annotator_records(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    best: tuple[int, dict[str, Any]] | None = None
    for rec in records:
        match = _ID_RE.match(rec.get("id", ""))
        if not match:
            continue
        n = int(match.group("n"))
        if best is None or n < best[0]:
            best = (n, rec)
    return best[1] if best else None


def to_extended_fc_json(annotation_fc: list[dict[str, Any]], annotator_key: str) -> dict[str, Any]:
    nodes_list: list[dict[str, Any]] = []
    for seg in annotation_fc:
        if not isinstance(seg, dict):
            continue
        hyu = seg.get("hyuIndex")
        tag = seg.get("tagType")
        if hyu is None:
            continue
        nodes_list.append({"hyuIndex": int(hyu), "tagType": str(tag)})
    return {
        "id": "zenodo",
        "nodes": {annotator_key: nodes_list},
    }


def extract_mhtml_from_zip(zf: zipfile.ZipFile, page_id: str, dest_path: Path) -> bool:
    inner = f"mhtml/{page_id}.mhtml"
    if inner not in zf.namelist():
        return False
    dest_path.write_bytes(zf.read(inner))
    return True


def prepare(
    zenodo_dir: Path,
    out: Path,
    *,
    max_pages: int = 0,
    annotator_key: str = "annotator1",
) -> tuple[int, int]:
    ann_path = zenodo_dir / "annotations.json"
    split_src = zenodo_dir / "train_test_split.csv"
    if not split_src.is_file():
        split_src = zenodo_dir / "split.csv"
    mhtml_zip = zenodo_dir / "mhtml.zip"

    if not ann_path.is_file():
        raise FileNotFoundError(f"Нет файла {ann_path}")
    if not mhtml_zip.is_file():
        raise FileNotFoundError(f"Нет {mhtml_zip}")

    out.mkdir(parents=True, exist_ok=True)
    if split_src.is_file():
        shutil.copy(split_src, out / "split.csv")

    data = json.loads(ann_path.read_text(encoding="utf-8"))
    by_base: dict[str, list[dict[str, Any]]] = {}
    for rec in data:
        if not isinstance(rec, dict):
            continue
        bid = base_page_id(str(rec.get("id", "")))
        if not bid:
            continue
        by_base.setdefault(bid, []).append(rec)

    page_ids = sorted(by_base.keys())
    if max_pages and max_pages > 0:
        page_ids = page_ids[:max_pages]

    ok = 0
    skipped = 0
    with zipfile.ZipFile(mhtml_zip, "r") as zf:
        for page_id in page_ids:
            rec = pick_annotator_records(by_base[page_id])
            if rec is None:
                skipped += 1
                continue
            fc = rec.get("annotation_fc")
            if not isinstance(fc, list) or not fc:
                skipped += 1
                continue
            page_out = out / page_id
            page_out.mkdir(parents=True, exist_ok=True)
            mhtml_tmp = page_out / "_tmp.mhtml"
            if not extract_mhtml_from_zip(zf, page_id, mhtml_tmp):
                if mhtml_tmp.exists():
                    mhtml_tmp.unlink()
                skipped += 1
                continue
            raw = mhtml_tmp.read_bytes()
            mhtml_tmp.unlink()
            html = extract_html_from_mhtml_bytes(raw)
            html = decode_qp_soft_breaks(html)
            if not html.strip():
                skipped += 1
                continue
            (page_out / "dom.html").write_text(html, encoding="utf-8")
            ext = to_extended_fc_json(fc, annotator_key)
            (page_out / "annotations_FC.json").write_text(
                json.dumps(ext, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            ok += 1
            if ok % 50 == 0:
                print(f"  подготовлено страниц: {ok}")

    return ok, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Подготовка WebClasSeg-25 из Zenodo")
    parser.add_argument("--zenodo-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-pages", type=int, default=0, help="0 = все page_id")
    parser.add_argument("--annotator-key", type=str, default="annotator1")
    args = parser.parse_args()

    zdir = args.zenodo_dir.expanduser().resolve()
    out = args.out.expanduser().resolve()

    print("Загрузка annotations.json …")
    ok, skipped = prepare(
        zdir,
        out,
        max_pages=args.max_pages,
        annotator_key=args.annotator_key,
    )
    print(f"Готово: {ok} страниц в {out}, пропущено: {skipped}")


if __name__ == "__main__":
    main()
