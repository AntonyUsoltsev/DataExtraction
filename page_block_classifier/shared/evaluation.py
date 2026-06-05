"""
Формат результатов и вывод метрик FC-сегментации.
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
    extra: dict[str, int | float] = field(default_factory=dict)


def print_method_report(result: MethodResult, class_names: tuple[str, ...]) -> None:
    print(f"\n=== {result.name} ===")
    if result.extra:
        print(
            f"Страниц: {result.pages}, без размеченных листьев: {result.empty_pages}; "
            f"train листьев: {result.extra.get('train_leaves', '—')}, "
            f"test листьев: {result.extra.get('test_leaves', '—')}"
        )
    if result.y_true.size == 0:
        print("Нет данных для оценки.")
        return
    labels = list(range(len(class_names)))
    print(f"Листьев в тесте: {result.y_true.size}")
    print(
        classification_report(
            result.y_true,
            result.y_pred,
            labels=labels,
            target_names=list(class_names),
            digits=4,
            zero_division=0,
        )
    )
    acc = float(np.mean(result.y_true == result.y_pred))
    macro_f1 = f1_score(result.y_true, result.y_pred, average="macro", zero_division=0)
    weighted_f1 = f1_score(result.y_true, result.y_pred, average="weighted", zero_division=0)
    print(f"Accuracy: {acc:.4f}, macro F1: {macro_f1:.4f}, weighted F1: {weighted_f1:.4f}")
    print("Confusion matrix (строки = истина, столбцы = предсказание):")
    print(confusion_matrix(result.y_true, result.y_pred, labels=labels))


def print_per_class_table(result: MethodResult, class_names: tuple[str, ...]) -> None:
    if result.y_true.size == 0:
        return
    labels = list(range(len(class_names)))
    report = classification_report(
        result.y_true,
        result.y_pred,
        labels=labels,
        target_names=list(class_names),
        output_dict=True,
        digits=4,
        zero_division=0,
    )
    print("\n=== Метрики по классам FC ===")
    print(f"{'Класс':<16} {'Precision':>10} {'Recall':>10} {'F1':>10} {'Support':>10}")
    print("-" * 58)
    for name in class_names:
        row = report[name]
        print(
            f"{name:<16} "
            f"{row['precision']:>10.4f} "
            f"{row['recall']:>10.4f} "
            f"{row['f1-score']:>10.4f} "
            f"{int(row['support']):>10}"
        )
