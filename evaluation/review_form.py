import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, NavigableString


class BlindReviewForm:
    """Создаёт автономную форму разметки снимков без эталонных ответов и предсказаний."""

    def __init__(self, dataset, repository):
        self.dataset = dataset
        self.repository = repository

    def save(self, pages, path):
        path = Path(path)
        if path.suffix.casefold() != '.html':
            raise ValueError('Для формы проверки укажите --out с расширением .html')
        data = {
            'format': 'ontology-blind-review-v1',
            'gold_sha256': hashlib.sha256(self.dataset.path.read_bytes()).hexdigest(),
            'ontology_sha256': hashlib.sha256(self.repository.path.read_bytes()).hexdigest(),
            'policy': self.dataset.data.get('annotation_policy', {}),
            'pages': [self._page(page) for page in pages],
        }
        template = Path(__file__).with_name('templates').joinpath('review.html').read_text(encoding='utf-8')
        payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(template.replace('/* REVIEW_DATA */', payload), encoding='utf-8')

    def _page(self, page):
        soup = BeautifulSoup(self.dataset.html(page), 'lxml')
        for tag in soup(['script', 'style', 'noscript', 'svg', 'template']):
            tag.decompose()
        for row in soup.find_all('tr'):
            row.replace_with(NavigableString(row.get_text(' ', strip=True) + '\n'))
        kind = 'dataset' if 'datasets' in urlsplit(page['url']).path.split('/') else 'model'
        fields = []
        for field in self.repository.extraction_schema(kind):
            if field['field'] == 'description':
                continue
            fields.append({
                'name': field['field'],
                'labels': field['labels'],
                'choices': field.get('allowed_values', []),
                'choice_labels': {choice['value']: next(
                    (label for label in choice['labels'] if re.search('[А-Яа-яЁё]', label)), choice['value'])
                    for choice in field.get('choices', [])},
            })
        return {'url': page['url'], 'sha256': page['sha256'], 'split': page['split'],
                'kind': kind, 'text': soup.get_text('\n', strip=True), 'fields': fields}
