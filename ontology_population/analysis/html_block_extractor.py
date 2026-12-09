import re

from bs4 import Comment

from ..domain.models import ContentBlock
from .html_utils import css_selector


class HtmlBlockExtractor:
    """Собирает видимые абзацы, метаданные и таблицы, сохраняя исходные CSS-пути.

    Не ранжирует блоки и не извлекает предметные факты.
    """

    IGNORED_TAGS = {'script', 'style', 'noscript', 'svg', 'nav', 'footer',
                    'button', 'input', 'select', 'textarea', 'pre'}
    IGNORED_ROLES = {'navigation', 'banner', 'contentinfo', 'dialog', 'alertdialog',
                     'button', 'tablist', 'tooltip'}
    INLINE_TAGS = {'span', 'a', 'b', 'strong', 'em', 'code'}
    TEXT_TAGS = {'p', 'li', 'dt', 'dd', 'tr'}
    CONTAINER_TAGS = {'div', 'span', 'a', 'label'}

    def __init__(self, max_block_chars=2000):
        if type(max_block_chars) is not int or max_block_chars < 1:
            raise ValueError('max_block_chars должен быть положительным целым числом')
        self.max_block_chars = max_block_chars

    def extract(self, root) -> list[ContentBlock]:
        tags = [root, *root.find_all(True)]
        ignored = set()
        for tag in tags:
            if id(tag.parent) in ignored or self._ignored(tag):
                ignored.add(id(tag))
        blocks, covered, seen, section = [], set(), set(), ''
        for tag in tags:
            if id(tag) in ignored or id(tag) in covered:
                continue
            if re.fullmatch(r'h[1-6]', tag.name or ''):
                section = self._text(tag, ignored)[:200]
                continue
            if not self._is_candidate(tag, ignored):
                continue
            text = self._text(tag, ignored)
            if tag.name == 'dt':
                value = tag.find_next_sibling('dd')
                if value is not None and id(value) not in ignored:
                    text += ': ' + self._text(value, ignored)
                    covered.update(id(child) for child in [value, *value.find_all(True)])
            if not text or not any(c.isalpha() for c in text) or (section, text) in seen:
                continue
            seen.add((section, text))
            covered.update(id(child) for child in tag.find_all(True))
            selector = css_selector(tag)
            block_section = self._table_context(tag, section, ignored)
            is_metadata = self._is_metadata(tag, text, ignored)
            for chunk in self._chunks(text):
                blocks.append(ContentBlock(block_section, chunk, tag.name == 'p', selector, is_metadata))
        return blocks

    def _is_candidate(self, tag, ignored):
        if tag.name == 'table':
            return tag.find('th') is not None and len(self._text(tag, ignored)) <= self.max_block_chars
        if tag.name in self.TEXT_TAGS:
            return tag.find_parent(['p', 'li', 'tr']) is None
        if tag.name not in self.CONTAINER_TAGS or tag.find_parent(['p', 'li', 'dt', 'dd', 'tr']):
            return False
        children = [child for child in tag.find_all(True) if id(child) not in ignored]
        return not children or (len(children) <= 6
                                and all(child.name in self.INLINE_TAGS | {'div'} for child in children)
                                and len(tag.get_text(' ', strip=True)) <= 300)

    def _is_metadata(self, tag, text, ignored):
        if tag.name in {'dt', 'table'}:
            return True
        if tag.name == 'tr':
            return tag.find('th') is not None and tag.find('td') is not None
        if tag.name not in self.CONTAINER_TAGS or len(text) > 300:
            return False
        parts = [self._text(child, ignored) for child in tag.find_all(recursive=False)
                 if id(child) not in ignored]
        return ':' in text or sum(bool(part) for part in parts) >= 2

    def _table_context(self, tag, section, ignored):
        if tag.name != 'tr' or tag.find('td') is None:
            return section
        table = tag.find_parent('table')
        if table is None:
            return section
        headers = [self._text(header, ignored) for header in table.find_all('th') if id(header) not in ignored]
        return section + ' | ' + ' | '.join(headers) if headers else section

    @classmethod
    def _ignored(cls, tag):
        classes = set(tag.get('class', []))
        return (tag.name in cls.IGNORED_TAGS or tag.get('role', '').casefold() in cls.IGNORED_ROLES
                or (tag.name == 'header' and tag.find_parent(['main', 'article']) is None)
                or tag.has_attr('hidden') or tag.get('aria-hidden', '').casefold() == 'true'
                or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)\b', tag.get('style', ''), re.I))
                or bool(classes & {'material-icons', 'material-symbols-outlined', 'google-symbols', 'MuiIcon-root'}))

    @staticmethod
    def _text(tag, ignored):
        return ' '.join(' '.join(str(node) for node in tag.find_all(string=True)
                                if not isinstance(node, Comment) and id(node.parent) not in ignored).split())

    def _chunks(self, text):
        while text:
            end = min(len(text), self.max_block_chars)
            if end < len(text):
                sentences = list(re.finditer(r'[.!?](?=\s)', text[:end]))
                if sentences and sentences[-1].end() >= end // 2:
                    end = sentences[-1].end()
                else:
                    end = text.rfind(' ', 0, end) or end
            yield text[:end]
            text = text[end:].lstrip()
