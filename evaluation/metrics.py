"""Счётчики фактов, precision, recall и F1."""
from dataclasses import dataclass

from .value_canonicalizer import ValueCanonicalizer


@dataclass
class Counts:
    """Счётчики TP/FP/FN и производные метрики для множеств значений."""

    tp: int = 0
    fp: int = 0
    fn: int = 0

    def add(self, expected: set, actual: set):
        self.tp += len(expected & actual)
        self.fp += len(actual - expected)
        self.fn += len(expected - actual)

    def metrics(self):
        return {'tp': self.tp, 'fp': self.fp, 'fn': self.fn,
                'precision': self.tp / (self.tp + self.fp) if self.tp + self.fp else None,
                'recall': self.tp / (self.tp + self.fn) if self.tp + self.fn else None,
                'f1': 2 * self.tp / (2 * self.tp + self.fp + self.fn) if self.tp + self.fp + self.fn else None}


class BenchmarkScorer:
    """Сравнивает факты по страницам и полям, отдельно учитывая пропуски разметки и ошибки выполнения."""

    def __init__(self, repository):
        self.canonicalizer = ValueCanonicalizer(repository)

    def key(self, field, value):
        return self.canonicalizer.key(field, value)

    def score(self, pages, runs, value_key='values'):
        fields = {}
        coverage = {}
        errors = []
        for page in pages:
            run = runs[page['url']]
            if run.get('error'):
                errors.append({'url': page['url'], 'error': run['error']})
            for field, annotation in page['fields'].items():
                if field in {'description', 'name', 'url'}:
                    raise ValueError('Описания проверяются вручную, name/url исключены из основного F1')
                expected = {self.key(field, v) for v in annotation['values']}
                covered = coverage.setdefault(field, {'annotated_pages': 0, 'positive_pages': 0,
                                                      'negative_pages': 0, 'gold_facts': 0})
                covered['annotated_pages'] += 1
                covered['positive_pages' if expected else 'negative_pages'] += 1
                covered['gold_facts'] += len(expected)
                actual = run.get(value_key, {}).get(field, [])
                actual = actual if isinstance(actual, list) else [actual]
                fields.setdefault(field, Counts()).add(expected, {self.key(field, v) for v in actual})
        total = Counts(sum(c.tp for c in fields.values()), sum(c.fp for c in fields.values()), sum(c.fn for c in fields.values()))
        metrics = {field: count.metrics() for field, count in fields.items()}
        defined = [m['f1'] for m in metrics.values() if m['f1'] is not None]
        micro = total.metrics()
        if errors:
            # Сбой провайдера не является оценкой способности модели извлекать факты.
            # Счётчики потерь остаются видны, но качество не публикуется как нулевой F1.
            for item in [micro, *metrics.values()]:
                for key in ('precision', 'recall', 'f1'):
                    item[key] = None
        return {'pages': len(pages), 'errors': errors, 'by_field': metrics, 'micro': micro,
                'annotation_coverage': coverage,
                'macro_field_f1': sum(defined) / len(defined) if defined and not errors else None,
                'provisional': any(not p['reviewed'] for p in pages), 'complete': not errors}
