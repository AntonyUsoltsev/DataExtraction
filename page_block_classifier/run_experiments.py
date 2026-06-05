"""
Запуск эксперимента FC-сегментации на подготовленном корпусе WebClasSeg-25.

Перед первым запуском подготовьте данные:
  python prepare_data.py --zenodo-dir .\\data_zenodo --out .\\data_prepared
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from methods import logistic_regression
from shared.dataset import assign_train_test, list_page_dirs, resolve_split_csv
from shared.evaluation import print_method_report, print_per_class_table
from shared.fc_labels import FC_CLASS_NAMES
from shared.page_data import build_xy_for_page

ALL_METHODS = {
    "lr": logistic_regression.run,
}


def print_dataset_summary(
    page_dirs: list[Path],
    train_ids: set[str],
    test_ids: set[str],
    *,
    annotator: str | None,
) -> None:
    stats: Counter[str] = Counter()
    for pg in page_dirs:
        _, _, n_lab, skip, n_hyu, n_res = build_xy_for_page(pg, annotator=annotator)
        stats["pages"] += 1
        stats["leaves_labeled"] += n_lab
        stats["leaves_skipped"] += skip
        stats["hyu_entries"] += n_hyu
        stats["hyu_resolved"] += n_res
        if n_lab == 0:
            stats["empty_pages"] += 1

    print("--- Сводка по корпусу ---")
    print(f"Страниц: {stats['pages']}, без размеченных листьев: {stats['empty_pages']}")
    print(f"Узлов в JSON (hyu->FC): {stats['hyu_entries']}, сопоставлено с DOM: {stats['hyu_resolved']}")
    print(f"Листьев с меткой FC: {stats['leaves_labeled']}, без предка-сегмента: {stats['leaves_skipped']}")
    print(f"Train page_ids: {len(train_ids)}, Test page_ids: {len(test_ids)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="WebClasSeg-25 FC: эксперименты")
    parser.add_argument(
        "--data-root",
        type=Path,
        required=True,
        help="Корень с подкаталогами page_id/dom.html",
    )
    parser.add_argument("--split-csv", type=Path, default=None)
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-pages", type=int, default=0, help="0 = все страницы")
    parser.add_argument("--annotator", type=str, default=None)
    parser.add_argument(
        "--methods",
        nargs="+",
        default=["lr"],
        choices=list(ALL_METHODS),
    )
    args = parser.parse_args()

    data_root = args.data_root.expanduser().resolve()
    if not data_root.is_dir():
        raise SystemExit(f"Нет каталога данных: {data_root}")

    page_dirs = list_page_dirs(data_root)
    if args.max_pages and args.max_pages > 0:
        page_dirs = page_dirs[: args.max_pages]
    if not page_dirs:
        raise SystemExit(
            f"Не найдено страниц с dom.html под {data_root}. "
            "Сначала выполните prepare_data.py."
        )

    split_csv = resolve_split_csv(data_root, args.split_csv)
    train_ids, test_ids = assign_train_test(
        page_dirs,
        split_csv=split_csv,
        test_fraction=args.test_fraction,
        seed=args.seed,
    )

    print(f"Каталог данных: {data_root}")
    print_dataset_summary(page_dirs, train_ids, test_ids, annotator=args.annotator)

    for name in args.methods:
        result = ALL_METHODS[name](
            page_dirs,
            train_ids,
            test_ids,
            annotator=args.annotator,
        )
        print_method_report(result, FC_CLASS_NAMES)
        print_per_class_table(result, FC_CLASS_NAMES)


if __name__ == "__main__":
    main()
