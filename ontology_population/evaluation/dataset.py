"""Сохранённые HTML-снимки и эталонная разметка."""
import base64
import hashlib
import json
from pathlib import Path

from bs4 import BeautifulSoup


class BenchmarkDataset:
    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding='utf-8-sig'))
        self.cache_path = self.path.with_name('snapshots.json')
        self.snapshots = json.loads(self.cache_path.read_text(encoding='utf-8')) if self.cache_path.exists() else {}
        pages = self.data['pages']
        urls = [p['url'] for p in pages]
        if len(set(urls)) != len(urls):
            raise ValueError('Один URL встречается в benchmark несколько раз')
        groups = {}
        for page in pages:
            if page['split'] not in {'dev', 'test'} or type(page.get('reviewed')) is not bool:
                raise ValueError('Нужны split dev/test и reviewed true/false')
            group = page['group']
            if group in groups and groups[group] != page['split']:
                raise ValueError('Одна группа ресурсов попала и в dev, и в test')
            groups[group] = page['split']

    def select(self, split, allow_draft=False):
        pages = [p for p in self.data['pages'] if p['split'] == split]
        if not pages:
            raise ValueError('Нет страниц для выбранного split')
        if not allow_draft and any(not p['reviewed'] for p in pages):
            raise ValueError('Эталон ещё не проверен: выполните --review. Для предварительного прогона есть --allow-draft')
        return pages

    def html(self, page):
        entry = self.snapshots.get(page['url'])
        if not entry:
            raise ValueError('Нет снимка страницы; выполните --capture')
        raw = base64.b64decode(entry['html_base64'], validate=True)
        digest = hashlib.sha256(raw).hexdigest()
        if digest != entry['sha256'] or digest != page['sha256']:
            raise ValueError('HTML изменился: эталон требуется проверить заново')
        text = ' '.join(BeautifulSoup(raw, 'lxml').get_text(' ', strip=True).split())
        for field, annotation in page['fields'].items():
            if field not in {'parameters', 'languages', 'licenses', 'tasks', 'dataset_size'}:
                raise ValueError(f'Неподдержанное поле эталона: {field}')
            if not isinstance(annotation['values'], list):
                raise ValueError(f'{field}: values должен быть списком, в том числе пустым')
            for value in annotation['values']:
                if field == 'parameters':
                    valid = type(value) is int and value >= 0
                else:
                    valid = isinstance(value, str) and bool(value.strip())
                if not valid:
                    raise ValueError(f'{field}: неверный тип эталонного значения')
            for evidence in annotation.get('evidence', []):
                if not evidence.get('quote') or evidence['quote'] not in text:
                    raise ValueError(f'{page["url"]}: цитата {field} отсутствует в снимке')
            for value in annotation['values']:
                sources = [e for e in annotation.get('evidence', []) if e['value'] == value]
                if not sources or not any(e['quote'] and e['quote'] in text for e in sources):
                    raise ValueError(f'{page["url"]}: нет подтверждающей цитаты для {field}={value}')
        return raw

    def capture(self, analyzer):
        for page in self.data['pages']:
            if page['url'] in self.snapshots:
                continue
            loaded = analyzer.analyze(page['url'])
            raw = loaded.html if isinstance(loaded.html, bytes) else loaded.html.encode('utf-8')
            self.snapshots[page['url']] = {'sha256': hashlib.sha256(raw).hexdigest(),
                                           'html_base64': base64.b64encode(raw).decode()}
            self.cache_path.write_text(json.dumps(self.snapshots, ensure_ascii=False), encoding='utf-8')
        print('Снимки сохранены. Их SHA256 нужно связать с проверенной разметкой в gold.json.')

    def extraction_schema(self, repository, kind):
        """Общая постановка benchmark; эталонные значения в запрос не попадают."""
        schema = repository.extraction_schema(kind)
        for field in schema:
            policy = self.data.get('extraction_policy', {}).get(field['field'])
            if policy:
                field['instruction'] += ' Benchmark policy: ' + policy
        return schema
