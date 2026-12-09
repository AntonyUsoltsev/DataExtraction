import base64
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


class BenchmarkDataset:
    """Загружает эталон и HTML-снимки, проверяет разбиение, хеши и подтверждающие цитаты."""

    def __init__(self, path, snapshots_path=None):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding='utf-8-sig'))
        self.cache_path = Path(snapshots_path) if snapshots_path else self.path.with_name('snapshots.json')
        self.snapshots = json.loads(self.cache_path.read_text(encoding='utf-8')) if self.cache_path.exists() else {}
        pages = self.data['pages']
        urls = [(parts.netloc.casefold(), parts.path.rstrip('/'), parts.query)
                for p in pages for parts in [urlsplit(p['url'])]]
        if len(set(urls)) != len(urls):
            raise ValueError('Один URL или его вариант встречается в benchmark несколько раз')
        groups = {}
        hashes = {}
        for page in pages:
            if page['split'] not in {'dev', 'test'} or type(page.get('reviewed')) is not bool:
                raise ValueError('Нужны split dev/test и reviewed true/false')
            group = page['group']
            if group in groups and groups[group] != page['split']:
                raise ValueError('Одна группа ресурсов попала и в dev, и в test')
            groups[group] = page['split']
            digest = page.get('sha256')
            if digest:
                if digest in hashes and hashes[digest] != page['split']:
                    raise ValueError('Одинаковый HTML попал и в dev, и в test')
                hashes[digest] = page['split']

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

    @staticmethod
    def _save_json(path, data):
        temporary = path.with_suffix(path.suffix + '.tmp')
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)

    def _link_snapshot(self, page, digest):
        protocol = self.data.get('test_protocol')
        if protocol and page['split'] == 'test':
            hashes = protocol.setdefault('snapshot_sha256', {})
            if page['url'] in hashes and hashes[page['url']] != digest:
                raise ValueError('Снимок test отличается от зафиксированного протокола')
            hashes[page['url']] = digest
        page['sha256'] = digest
        page['reviewed'] = False
        self._save_json(self.path, self.data)

    def capture(self, analyzer, split=None):
        for page in self.data['pages']:
            if split is not None and page['split'] != split:
                continue
            if page['url'] in self.snapshots:
                if not page.get('sha256') and not page['fields']:
                    entry = self.snapshots[page['url']]
                    raw = base64.b64decode(entry['html_base64'], validate=True)
                    if hashlib.sha256(raw).hexdigest() != entry['sha256']:
                        raise ValueError('Повреждён существующий снимок')
                    self._link_snapshot(page, entry['sha256'])
                continue
            print(f'HTML: {page["url"]}', flush=True)
            resolved_url, html = analyzer.load_html(page['url'])
            raw = html if isinstance(html, bytes) else html.encode('utf-8')
            digest = hashlib.sha256(raw).hexdigest()
            if page.get('sha256') and page['sha256'] != digest:
                raise ValueError('Новый HTML отличается от размеченного снимка; старая разметка не переносится автоматически')
            if not page.get('sha256') and page['fields']:
                raise ValueError('Сначала свяжите существующую разметку со снимком вручную; автоматически связываются только пустые страницы')
            self.snapshots[page['url']] = {'sha256': digest, 'html_base64': base64.b64encode(raw).decode(),
                'captured_at': datetime.now(timezone.utc).isoformat(), 'resolved_url': resolved_url}
            self._save_json(self.cache_path, self.snapshots)
            self._link_snapshot(page, digest)
        print('Снимки сохранены. Новые страницы связаны с SHA256; значения полей и ручная проверка не заполнены.')

    def extraction_schema(self, repository, kind):
        """Общая постановка benchmark; эталонные значения в запрос не попадают."""
        schema = repository.extraction_schema(kind)
        for field in schema:
            policy = self.data.get('extraction_policy', {}).get(field['field'])
            if policy:
                field['instruction'] += ' Benchmark policy: ' + policy
        return schema
