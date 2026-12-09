"""
Запуск всех методов на одном протоколе и сводное сравнение метрик.

Датасет: williambrach/html-boilerplate-labeled
Разбиение: по page_id, доля теста задаётся аргументом --test-fraction
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in {None, ''}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main_content_detection.methods import logistic_regression, readability, trafilatura
from main_content_detection.shared.dataset import load_pages, make_test_ids
from main_content_detection.shared.evaluation import print_comparison_table, print_method_report

ALL_METHODS = {
    "lr": logistic_regression.run,
    "trafilatura": trafilatura.run,
    "readability": readability.run,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Сравнение методов content/boilerplate")
    parser.add_argument("--max-pages", type=int, default=500)
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--methods",
        nargs="+",
        default=list(ALL_METHODS),
        choices=list(ALL_METHODS),
        help="Какие методы запускать (по умолчанию все)",
    )
    args = parser.parse_args()

    pages = load_pages(args.max_pages, args.seed)
    test_ids = make_test_ids(pages, args.test_fraction)
    print(f"Документов: {len(pages)}, test page_ids: {len(test_ids)}")

    results = []
    for name in args.methods:
        result = ALL_METHODS[name](pages, test_ids)
        print_method_report(result)
        if name == "lr" and result.extra:
            print(
                "Обучение: "
                f"{result.extra['train_leaves']} листьев "
                f"(content={result.extra['train_content']}, "
                f"boilerplate={result.extra['train_boilerplate']}); "
                f"тест: {result.extra['test_leaves']} листьев"
            )
        results.append(result)

    print_comparison_table(results)


if __name__ == "__main__":
    main()
