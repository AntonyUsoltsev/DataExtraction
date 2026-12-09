import re
from decimal import Decimal

from ontology_population.extraction.fact_normalizer import FactNormalizer
from ontology_population.rdf.repository import LANGUAGES


class ValueCanonicalizer:
    """Правила сравнения значений; не изменяют извлечённые факты и эталон."""

    COUNT_UNITS = {'record': 'records', 'records': 'records', 'example': 'examples', 'examples': 'examples',
                   'sample': 'samples', 'samples': 'samples', 'response': 'responses', 'responses': 'responses',
                   'row': 'rows', 'rows': 'rows', 'question-answer pair': 'question-answer pairs',
                   'question-answer pairs': 'question-answer pairs', 'question answer pair': 'question-answer pairs',
                   'question answer pairs': 'question-answer pairs',
                   **{unit + suffix: unit + 's' for unit in ['document', 'image', 'book', 'word', 'token']
                      for suffix in ['', 's']}}

    def __init__(self, repository):
        self.repository = repository
        self.normalizer = FactNormalizer()

    def key(self, field, value):
        if field == 'languages' and isinstance(value, str):
            value = str(LANGUAGES.get(value, value))
        if field == 'licenses' and isinstance(value, str):
            value = self.normalizer.license(value, value)
        if field == 'tasks' and isinstance(value, str):
            target = self.repository.tasks.get(value.casefold())
            if target:
                value = str(target)
        if field == 'dataset_size' and isinstance(value, str):
            text = ' '.join(value.split()).casefold()
            scope, separator, quantity = text.rpartition(':')
            quantity = quantity.strip() if separator else text
            match = re.fullmatch(
                r'(?:(more than|over|about|approximately|around|at least)\s+)?'
                r'((?:\d{1,3}(?:[, ]\d{3})+|\d+)(?:\.\d+)?)\s*(\+)?\s+([a-z -]+)', quantity)
            if match and match[4] in self.COUNT_UNITS:
                number = Decimal(match[2].replace(',', '').replace(' ', ''))
                return ('count', scope.strip() if separator else '', match[1] or '', bool(match[3]),
                        number, self.COUNT_UNITS[match[4]])
        if isinstance(value, str):
            return ('str', ' '.join(value.split()).casefold())
        return (type(value).__name__, value)
