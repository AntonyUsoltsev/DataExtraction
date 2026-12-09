import json

from ontology_population.analysis.content_preprocessor import ContentPreprocessor


class BenchmarkReviewer:
    """Показывает эталон и текст сохранённого источника для ручной проверки."""

    def __init__(self, dataset, analyzer):
        self.dataset = dataset
        self.analyzer = analyzer

    def show(self, pages, url=None, include_source=False):
        if url:
            pages = [p for p in pages if p['url'] == url]
            if not pages:
                raise ValueError('URL не найден в выбранном split')
        print(json.dumps(self.dataset.data.get('annotation_policy', {}), ensure_ascii=False, indent=2))
        for page in pages:
            raw = self.dataset.html(page)
            print(json.dumps(page, ensure_ascii=False, indent=2))
            if include_source:
                self._show_source(page['url'], raw)
        print('После ручной проверки отметьте reviewed: true. Test не используйте для настройки правил.')

    def _show_source(self, url, raw):
        analyzed = self.analyzer.analyze_html(url, raw)
        scope = ContentPreprocessor.source_root(analyzed)
        for tag in scope.find_all(['script', 'style', 'noscript', 'svg', 'nav', 'footer']):
            tag.decompose()
        print('ТЕКСТ СОХРАНЁННОГО ИСТОЧНИКА (до отбора по лимиту LLM):')
        print(json.dumps(analyzed.resource_context, ensure_ascii=False))
        print(scope.get_text('\n', strip=True))
