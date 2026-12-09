from urllib.parse import urlparse
import re
from bs4 import BeautifulSoup

from .default_page_analyzer import DefaultPageAnalyzer, DEFAULT_MODEL
from .html_utils import css_selector


class KagglePageAnalyzer(DefaultPageAnalyzer):
    """Загружает Kaggle с JavaScript и ограничивает источник выбранной вариацией модели."""

    def __init__(self, model_path=DEFAULT_MODEL, profile=None):
        settings = {'render_js': True, 'content_selector': 'body', 'title_selector': 'h1'}
        settings.update(profile or {})
        super().__init__(model_path, settings)

    @staticmethod
    def parse_url(url):
        url, _ = DefaultPageAnalyzer.parse_url(url)
        parsed = urlparse(url)
        if parsed.hostname not in {'kaggle.com', 'www.kaggle.com'}:
            raise ValueError('Expected a Kaggle URL')
        parts = parsed.path.strip('/').split('/')
        kind = 'unknown'
        if len(parts) >= 3 and parts[0] in {'datasets', 'models'}:
            kind = 'dataset' if parts[0] == 'datasets' else 'model'
        return url, kind

    def filter_blocks(self, blocks, title):
        sections = {title.casefold(), 'about dataset', 'about this dataset',
                    'model description', 'description', 'overview', 'license', 'licenses',
                    'language', 'languages', 'task', 'tasks', 'intended uses', 'about variation', 'model details'}
        return [block for block in blocks if block.section in sections]

    def analyze_html(self, url, html):
        canonical, kind = self.parse_url(url)
        parts = urlparse(canonical).path.strip('/').split('/')
        if kind != 'model' or len(parts) == 3:
            return super().analyze_html(url, html)
        if len(parts) in {5, 6}:
            framework, variation = parts[3:5]
            version = parts[5] if len(parts) == 6 else 'latest'
        elif len(parts) == 9 and parts[3] == 'frameworks' and parts[5] == 'variations' and parts[7] == 'versions':
            framework, variation, version = parts[4], parts[6], parts[8]
        else:
            raise ValueError('Ожидался URL вариации Kaggle: /models/owner/model/framework/variation/version')
        soup = BeautifulSoup(html, 'lxml')
        text = ' '.join(soup.get_text(' ', strip=True).split())
        selection = text.partition('Model Variations')[2].partition('About Variation')[0]
        if (not re.search(r'(?<!\w)' + re.escape(variation) + r'(?!\w)', selection)
                or (version != 'latest' and not re.search(r'\bVersion\s+' + re.escape(version) + r'\b', selection))):
            raise ValueError('Выбранная вариация или версия Kaggle не совпадает с URL')
        heading = next((h for h in soup.find_all(['h2', 'h3', 'h4'])
                        if h.get_text(' ', strip=True).casefold() == 'about variation'), None)
        if heading is None:
            raise ValueError('Нет раздела About Variation: выбранная вариация Kaggle не загружена')
        container = heading.parent
        while container and len(container.get_text(' ', strip=True)) <= len('About Variation') + 40:
            container = container.parent
        if container is None or container.name in {'body', 'html', '[document]'}:
            raise ValueError('Не удалось отделить описание вариации от общей карточки Kaggle')
        selector = css_selector(container)
        analyzer = DefaultPageAnalyzer(self.model_path, {**self.profile, 'content_selector': selector})
        page = analyzer.analyze_html(canonical, html)
        page.kind = 'model'
        page.content_selector = selector
        page.resource_context = {'level': 'variation', 'framework': framework,
                                 'variation': variation, 'version': version}
        return page
