"""Hugging Face HTML analysis."""
import hashlib
from urllib.parse import urlparse

from ..domain.models import AnalyzedPage, ContentBlock
from .default_page_analyzer import DefaultPageAnalyzer, analyze, LABEL_CONTENT


class HuggingFacePageAnalyzer(DefaultPageAnalyzer):
    @staticmethod
    def parse_url(url: str) -> tuple[str, str]:
        parsed = urlparse(url)
        parts = parsed.path.strip('/').split('/')
        dataset = parts[0] == 'datasets'
        if (parsed.scheme != 'https' or parsed.hostname != 'huggingface.co'
                or len(parts) != (3 if dataset else 2) or not all(parts)):
            raise ValueError('Нужен HTTPS URL главной страницы модели или датасета Hugging Face')
        return 'https://huggingface.co/' + '/'.join(parts), 'dataset' if dataset else 'model'

    def analyze_html(self, url: str, html: str | bytes) -> AnalyzedPage:
        canonical_url, kind = self.parse_url(url)
        soup, leaves = analyze(html, self.model_path)
        card = soup.select_one('.model-card-content') or soup.select_one('main .prose')
        if card is None:
            raise ValueError('В HTML нет карточки: возможно, нужен рендеринг JavaScript')
        title = card.find('h1')
        if title is None or not title.get_text(' ', strip=True):
            raise ValueError('В карточке нет заголовка с названием')
        labels = {id(node): label for node, label in leaves}
        blocks = []
        section = ''
        for tag in card.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li']):
            if tag.name.startswith('h'):
                section = tag.get_text(' ', strip=True).casefold()
                continue
            if tag.find_parent(['pre', 'code', 'blockquote']):
                continue
            nodes = [node for node in tag.find_all(string=True) if id(node) in labels]
            total = sum(len(str(node).strip()) for node in nodes)
            selected = sum(len(str(node).strip()) for node in nodes if labels[id(node)] == LABEL_CONTENT)
            if total and selected / total >= 0.5:
                text = ' '.join(tag.get_text(' ', strip=True).split())
                blocks.append(ContentBlock(section, text, tag.name == 'p', self._selector(tag)))
        title_text = title.get_text(' ', strip=True)
        title_block = ContentBlock('Title', title_text, False, self._selector(title))
        raw = html if isinstance(html, bytes) else html.encode('utf-8')
        return AnalyzedPage(canonical_url, kind, title_text, blocks, title_block, html,
                            hashlib.sha256(raw).hexdigest())
