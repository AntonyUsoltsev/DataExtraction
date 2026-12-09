import re

from bs4 import BeautifulSoup

from ..domain.models import ContentBlock
from .html_block_extractor import HtmlBlockExtractor


class ContentPreprocessor:
    """Ранжирует HTML-блоки по схеме и признакам LR, соблюдая бюджет текста и числа блоков."""

    def __init__(self, max_chars=16000, max_blocks=40, max_block_chars=2000, use_lr=True):
        self.max_chars = max_chars
        self.max_blocks = max_blocks
        self.max_block_chars = max_block_chars
        self.use_lr = use_lr
        self.block_extractor = HtmlBlockExtractor(max_block_chars)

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

    def candidates(self, page):
        if len(page.title) > 500:
            raise ValueError('Заголовок длиннее 500 символов; проверьте выделение названия страницы')
        return self.block_extractor.extract(self.source_root(page))

    def prepare(self, page, schema) -> tuple[list[ContentBlock], int]:
        candidates = self.candidates(page)
        return self.select(page, schema, candidates), len(candidates)

    def select(self, page, schema, blocks) -> list[ContentBlock]:
        """Выбирает блоки из готового набора кандидатов, сохраняя порядок источника."""
        lr_selectors = {b.selector for b in page.blocks if b.selector} if self.use_lr else set()
        words = ' '.join(' '.join(f['labels']) + ' ' + f['instruction'] for f in schema).casefold()
        keywords = {w for w in re.findall(r'[\w-]+', words) if len(w) > 4}
        candidates = []
        for order, block in enumerate(blocks):
            relevant = sum(word in (block.section + ' ' + block.text).casefold() for word in keywords)
            score = self._score(block, relevant, lr_selectors)
            candidates.append((score, order, block))
        selected = []
        title_cost = len(page.title_block.text) + len(page.title_block.section) if page.title_block else 0
        if title_cost > self.max_chars:
            raise ValueError('Заголовок не помещается в max_chars; увеличьте бюджет или проверьте название страницы')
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
        return blocks

    @staticmethod
    def _score(block, relevance, lr_selectors):
        structural_bonus = 3 * block.is_metadata
        lr_bonus = 3 * (block.selector in lr_selectors)
        return min(relevance, 8) + structural_bonus + lr_bonus + (len(block.text) >= 80)
