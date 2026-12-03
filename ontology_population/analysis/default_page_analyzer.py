"""Анализ HTML: общая загрузка и отдельные классы правил сайтов."""
from pathlib import Path
import hashlib
import sys
from urllib.parse import urlparse

import requests

from ..domain.models import AnalyzedPage, ContentBlock

# Подключение существующего анализатора с его абсолютными импортами.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'main_content_detection'))
from analyzer import analyze, DEFAULT_MODEL
from shared.labels import LABEL_CONTENT


class DefaultPageAnalyzer:
    def __init__(self, model_path=DEFAULT_MODEL, profile=None):
        self.model_path = Path(model_path)
        self.profile = dict(profile or {})

    @staticmethod
    def parse_url(url):
        parsed = urlparse(url)
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('Нужен HTTP(S) URL страницы без логина и пароля')
        return parsed._replace(fragment='').geturl(), 'unknown'

    def analyze(self, url):
        url, _ = self.parse_url(url)
        profile = self.profile
        if not profile.get('render_js', False):
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            return self.analyze_html(url, response.content)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise ValueError('Для render_js установите playwright и выполните python -m playwright install chromium') from error
        with sync_playwright() as browser_api:
            browser = browser_api.chromium.launch(headless=True)
            try:
                tab = browser.new_page()
                response = tab.goto(url, wait_until='domcontentloaded', timeout=60000)
                if response is not None and response.status >= 400:
                    raise ValueError(f'Сайт вернул HTTP {response.status}')
                tab.locator(profile.get('content_selector', 'main, article')).first.wait_for(timeout=30000)
                tab.locator(profile.get('title_selector', 'h1')).first.wait_for(timeout=30000)
                # Даём приложению закончить загрузку карточки после появления каркаса.
                tab.wait_for_timeout(2000)
                html = tab.content()
                final_url = tab.url
            finally:
                browser.close()
        return self.analyze_html(final_url, html)

    @staticmethod
    def _selector(tag) -> str:
        parts = []
        while tag is not None and tag.name != '[document]':
            position = len(tag.find_previous_siblings(tag.name)) + 1
            parts.append(f'{tag.name}:nth-of-type({position})')
            tag = tag.parent
        return ' > '.join(reversed(parts))

    def analyze_html(self, url, html):
        url, kind = self.parse_url(url)
        profile = self.profile
        if kind == 'unknown':
            kind = profile.get('kind', 'unknown')
        soup, leaves = analyze(html, self.model_path)
        root = soup.select_one(profile.get('content_selector', 'main, article')) or soup.body or soup
        title = root.select_one(profile.get('title_selector', 'h1')) or soup.find('h1') or soup.title
        if title is None or not title.get_text(' ', strip=True):
            raise ValueError('В HTML нет названия страницы')
        labels = {id(node): label for node, label in leaves}
        # Родители листьев позволяют обработать и страницы с текстом только в div.
        candidates = set()
        for node, label in leaves:
            if label == LABEL_CONTENT:
                parent = node.find_parent(['p', 'li']) or node.parent
                candidates.add(id(parent))
        blocks, section = [], ''
        for tag in root.find_all(True):
            if tag.name in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
                section = tag.get_text(' ', strip=True).casefold()
                continue
            if id(tag) not in candidates or tag.name in {'script', 'style', 'nav', 'button'}:
                continue
            if tag.find_parent(['nav', 'header', 'footer', 'pre', 'code']):
                continue
            # Абзацы сохраняют текст inline-элементов; div берёт только свой текст.
            nodes = [node for node in tag.find_all(string=True, recursive=tag.name in {'p', 'li'})
                     if id(node) in labels]
            total = sum(len(str(node).strip()) for node in nodes)
            selected = sum(len(str(node).strip()) for node in nodes if labels[id(node)] == LABEL_CONTENT)
            if total and selected / total >= 0.5:
                text = ' '.join(' '.join(str(node) for node in nodes).split())
                blocks.append(ContentBlock(section, text, tag.name in {'p', 'div'}, self._selector(tag)))
        title_text = title.get_text(' ', strip=True)
        blocks = self.filter_blocks(blocks, title_text)
        raw = html if isinstance(html, bytes) else html.encode('utf-8')
        return AnalyzedPage(url, kind, title_text, blocks,
                            ContentBlock('Title', title_text, False, self._selector(title)),
                            html, hashlib.sha256(raw).hexdigest())

    def filter_blocks(self, blocks, title):
        return blocks
