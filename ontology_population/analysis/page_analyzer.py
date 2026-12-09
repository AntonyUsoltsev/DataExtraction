from urllib.parse import urlparse

from .default_page_analyzer import DefaultPageAnalyzer, DEFAULT_MODEL
from .huggingface_page_analyzer import HuggingFacePageAnalyzer
from .kaggle_page_analyzer import KagglePageAnalyzer


class PageAnalyzer:
    """Выбирает обработчик HTML по домену страницы."""

    def __init__(self, model_path=DEFAULT_MODEL, profiles=None):
        profiles = profiles or {}
        self.default = DefaultPageAnalyzer(model_path, profiles.get('default'))
        settings = dict(profiles.get('default', {}))
        settings.update({'render_js': True, 'content_selector': 'body'})
        settings.update(profiles.get('kaggle', {}))
        self.kaggle = KagglePageAnalyzer(model_path, settings)
        self.huggingface = HuggingFacePageAnalyzer(model_path)

    def for_url(self, url):
        DefaultPageAnalyzer.parse_url(url)
        host = urlparse(url).hostname
        if host == 'huggingface.co':
            return self.huggingface
        if host in {'kaggle.com', 'www.kaggle.com'}:
            return self.kaggle
        return self.default

    @staticmethod
    def parse_url(url):
        return PageAnalyzer().for_url(url).parse_url(url)

    def analyze(self, url):
        return self.for_url(url).analyze(url)

    def load_html(self, url):
        return self.for_url(url).load_html(url)

    def analyze_html(self, url, html):
        return self.for_url(url).analyze_html(url, html)
