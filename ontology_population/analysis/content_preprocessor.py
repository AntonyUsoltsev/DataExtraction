"""Подготовка компактных блоков для LLM без жёсткого отсечения по LR."""
import re

from bs4 import BeautifulSoup

from ..domain.models import ContentBlock
from .default_page_analyzer import DefaultPageAnalyzer


class ContentPreprocessor:
    def __init__(self, max_chars=16000, max_blocks=40, max_block_chars=2000):
        self.max_chars = max_chars
        self.max_blocks = max_blocks
        self.max_block_chars = max_block_chars

    @staticmethod
    def source_root(page):
        soup = BeautifulSoup(page.html, 'lxml')
        if page.content_selector:
            root = soup.select_one(page.content_selector)
            if root is None:
                raise ValueError('Указанная область контента отсутствует в HTML-снимке')
        else:
            root = soup.select_one('.model-card-content, main .prose, main, article') or soup.body or soup
        return root

    def prepare(self, page, schema):
        if len(page.title) > 500:
            raise ValueError('Заголовок длиннее 500 символов; проверьте выделение названия страницы')
        root = self.source_root(page)
        lr_selectors = {b.selector for b in page.blocks if b.selector}
        words = ' '.join(' '.join(f['labels']) + ' ' + f['instruction'] for f in schema).casefold()
        keywords = {w for w in re.findall(r'[\w-]+', words) if len(w) > 4}
        candidates, seen, section = [], set(), ''
        for tag in root.find_all(True):
            if tag.name in {'script', 'style', 'noscript', 'svg', 'button', 'input'}:
                continue
            if tag.find_parent(['script', 'style', 'nav', 'header', 'footer', 'button', 'pre', 'code', 'svg']):
                continue
            if re.fullmatch(r'h[1-6]', tag.name):
                section = ' '.join(tag.get_text(' ', strip=True).split())[:200]
                continue
            if tag.name not in {'p', 'li', 'dt', 'dd', 'tr'}:
                # Подписи метаданных часто лежат в div/span/a, а не в абзацах.
                if tag.name not in {'div', 'span', 'a', 'label'}:
                    continue
                children = tag.find_all(True)
                if children and (len(children) > 4 or any(c.name not in {'span', 'a', 'b', 'strong'} for c in children)
                                 or len(tag.get_text(' ', strip=True)) > 300):
                    continue
                if tag.find_parent(['p', 'li', 'dt', 'dd', 'tr']):
                    continue
            elif tag.find_parent(['p', 'li', 'tr']):
                continue
            text = ' '.join(tag.get_text(' ', strip=True).split())
            if tag.name == 'dt':
                value = tag.find_next_sibling('dd')
                if value:
                    text += ': ' + ' '.join(value.get_text(' ', strip=True).split())
            if not text or not any(c.isalpha() for c in text) or (section, text) in seen:
                continue
            seen.add((section, text))
            selector = DefaultPageAnalyzer._selector(tag)
            relevant = sum(word in (section + ' ' + text).casefold() for word in keywords)
            score = min(relevant, 8) + 3 * (selector in lr_selectors) + (len(text) >= 80)
            # Длинные блоки режем по словам, не обрезая их хвост молча.
            remaining = text
            while remaining:
                end = min(len(remaining), self.max_block_chars)
                if end < len(remaining):
                    end = remaining.rfind(' ', 0, end) or end
                chunk = remaining[:end]
                candidates.append((score, len(candidates), ContentBlock(section, chunk, tag.name == 'p', selector)))
                remaining = remaining[end:].lstrip()
        selected = []
        title_cost = len(page.title_block.text) + len(page.title_block.section) if page.title_block else 0
        used = title_cost
        block_limit = self.max_blocks - bool(page.title_block)
        for score, order, block in sorted(candidates, key=lambda item: (-item[0], item[1])):
            cost = len(block.text) + len(block.section)
            if len(selected) < block_limit and used + cost <= self.max_chars:
                selected.append((order, block))
                used += cost
        blocks = [b for _, b in sorted(selected, key=lambda item: item[0])]
        if page.title_block:
            blocks.insert(0, page.title_block)
        return blocks, len(candidates)
