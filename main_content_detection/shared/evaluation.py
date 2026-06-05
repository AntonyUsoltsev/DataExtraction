"""
Единый формат результатов и вывод метрик классификации.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.metrics import classification_report, confusion_matrix, f1_score


@dataclass
class MethodResult:
    name: str
    y_true: np.ndarray
    y_pred: np.ndarray
    pages: int = 0
    empty_pages: int = 0
    failed_pages: int = 0
    extra: dict[str, int | float] = field(default_factory=dict)


TARGET_NAMES = ["boilerplate", "content"]


def print_method_report(result: MethodResult) -> None:
    print(f"\n=== {result.name} ===")
    print(
        f"Страниц в тесте: {result.pages}, пустых: {result.empty_pages}, "
        f"ошибок извлечения: {result.failed_pages}"
    )
    if result.y_true.size == 0:
        print("Нет данных для оценки.")
        return
    print(f"Листьев: {result.y_true.size}")
    print(
        classification_report(
            result.y_true,
            result.y_pred,
            target_names=TARGET_NAMES,
            digits=4,
        )
    )
    print("Confusion matrix [[TN FP], [FN TP]]:")
    print(confusion_matrix(result.y_true, result.y_pred))


def metric_row(result: MethodResult) -> dict[str, float | str] | None:
    if result.y_true.size == 0:
        return None
    report = classification_report(
        result.y_true,
        result.y_pred,
        target_names=TARGET_NAMES,
        output_dict=True,
        digits=4,
    )
    return {
        "method": result.name,
        "accuracy": report["accuracy"],
        "p_content": report["content"]["precision"],
        "r_content": report["content"]["recall"],
        "f1_content": report["content"]["f1-score"],
        "p_boilerplate": report["boilerplate"]["precision"],
        "r_boilerplate": report["boilerplate"]["recall"],
        "f1_boilerplate": report["boilerplate"]["f1-score"],
        "macro_f1": f1_score(result.y_true, result.y_pred, average="macro"),
    }


def print_comparison_table(results: list[MethodResult]) -> None:
    rows = [metric_row(r) for r in results]
    rows = [r for r in rows if r is not None]
    if not rows:
        return
    print("\n=== Сводное сравнение ===")
    header = (
        f"{'Метод':<24} {'Acc':>7} {'F1 cnt':>8} {'F1 boil':>8} "
        f"{'P cnt':>8} {'R cnt':>8}"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row['method']:<24} "
            f"{row['accuracy']:>7.4f} "
            f"{row['f1_content']:>8.4f} "
            f"{row['f1_boilerplate']:>8.4f} "
            f"{row['p_content']:>8.4f} "
            f"{row['r_content']:>8.4f}"
        )
