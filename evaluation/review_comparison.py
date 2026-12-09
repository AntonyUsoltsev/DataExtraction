import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from ontology_population.extraction.fact_normalizer import FactNormalizer
from .value_canonicalizer import ValueCanonicalizer


class ReviewComparison:
    """Сопоставляет ручные ответы с версией эталона, сохраняя спорные поля отдельно."""

    STATES = {'present', 'absent', 'uncertain', 'pending'}

    def __init__(self, dataset, repository):
        self.dataset = dataset
        self.repository = repository
        self.canonicalizer = ValueCanonicalizer(repository)
        self.normalizer = FactNormalizer()

    def compare(self, path, pages):
        path = Path(path)
        review = json.loads(path.read_text(encoding='utf-8-sig'))
        if review.get('format') != 'ontology-blind-review-v1' or not review.get('reviewer', '').strip():
            raise ValueError('Нужны файл формы ontology-blind-review-v1 и имя проверяющего')
        for key, source in [('gold_sha256', self.dataset.path), ('ontology_sha256', self.repository.path)]:
            if review.get(key) != hashlib.sha256(source.read_bytes()).hexdigest():
                raise ValueError('Версия эталона или онтологии не совпадает с формой; укажите исходную версию через --gold')
        selected = {page['url']: page for page in pages}
        seen = set()
        results = []
        for submitted in review['pages']:
            url = submitted['url']
            if url not in selected or url in seen:
                raise ValueError('Страница повторяется или не входит в выбранный split')
            page = selected[url]
            if submitted.get('sha256') != page['sha256'] or submitted.get('split') != page['split']:
                raise ValueError('Снимок или split не совпадает с формой')
            seen.add(url)
            soup = BeautifulSoup(self.dataset.html(page), 'lxml')
            for tag in soup(['script', 'style', 'noscript', 'svg', 'template']):
                tag.decompose()
            source = ' '.join(soup.get_text(' ', strip=True).split())
            kind = 'dataset' if '/datasets/' in url else 'model'
            fields = {field['field'] for field in self.repository.extraction_schema(kind)} - {'description'}
            if set(submitted['fields']) != fields:
                raise ValueError('Набор полей формы не соответствует типу ресурса')
            for field, annotation in submitted['fields'].items():
                result = self._field(field, annotation, page['fields'].get(field), source)
                results.append({'url': url, 'field': field, **result})
        if not results:
            raise ValueError('В форме нет полей для сравнения')
        counts = dict(Counter(result['comparison'] for result in results))
        return {'reviewer': review['reviewer'], 'date': review.get('date'),
                'review_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'gold_sha256': review['gold_sha256'], 'ontology_sha256': review['ontology_sha256'],
                'summary': {'pages': len(seen), 'fields': len(results), 'by_status': counts},
                'fields': results,
                'note': 'Диагностика расхождений, не метрики извлечения и не автоматическое согласование эталона.'}

    def _field(self, field, annotation, reference, source):
        state = annotation['status']
        if state not in self.STATES or not isinstance(annotation['entries'], list):
            raise ValueError('Неверный статус или список значений поля')
        result = {'status': state, 'entries': annotation['entries'], 'note': annotation.get('note', ''),
                  'reference_values': reference['values'] if reference is not None else None,
                  'normalized_values': [], 'issues': []}
        if state in {'pending', 'uncertain'}:
            return {**result, 'comparison': state}
        if state == 'absent' and not result['note'].strip():
            return {**result, 'comparison': 'incomplete', 'issues': ['Отсутствие значения требует пояснения']}
        if state == 'present':
            if not annotation['entries']:
                return {**result, 'comparison': 'incomplete', 'issues': ['Нет значений']}
            for entry in annotation['entries']:
                quote = ' '.join(entry.get('quote', '').split())
                if not quote or quote not in source:
                    result['issues'].append('Цитата отсутствует в снимке')
                    continue
                try:
                    result['normalized_values'].append(self._value(field, entry['value'], quote))
                except ValueError as error:
                    result['issues'].append(str(error))
            if result['issues']:
                return {**result, 'comparison': 'needs_check'}
        actual = {self.canonicalizer.key(field, value) for value in result['normalized_values']}
        if field in {'parameters', 'dataset_size'} and len(actual) > 1:
            return {**result, 'comparison': 'scalar_conflict', 'issues': ['У скалярного поля несколько разных значений']}
        if reference is None:
            return {**result, 'comparison': 'unannotated'}
        expected = {self.canonicalizer.key(field, value) for value in reference['values']}
        return {**result, 'comparison': 'agreed' if actual == expected else 'differs'}

    def _value(self, field, value, quote):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Нужно непустое строковое значение из формы')
        value = value.strip()
        if field == 'parameters':
            if not re.fullmatch(r'\d+', value):
                raise ValueError('Число параметров должно быть целым неотрицательным числом')
            return int(value)
        if field == 'dataset_size':
            return self.normalizer.dataset_size(value, quote)
        if field == 'licenses':
            choices = {identifier for pattern, identifier in FactNormalizer.LICENSES
                       if re.search(r'(?<![\w-])' + pattern + r'(?![\w-])', value, re.I)
                       and re.search(r'(?<![\w-])' + pattern + r'(?![\w-])', quote, re.I)}
            if len(choices) == 1:
                return choices.pop()
        return value

    @staticmethod
    def show(report):
        print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
        for result in report['fields']:
            if result['comparison'] != 'agreed':
                print(result['comparison'], result['url'], result['field'],
                      json.dumps({'human': result['normalized_values'], 'reference': result['reference_values'],
                                  'issues': result['issues']}, ensure_ascii=False))
        print(report['note'])
