"""Извлечение предметных сведений из текстовых блоков."""
import re
from decimal import Decimal

from ..domain.models import AnalyzedPage, ContentBlock, ResourceFacts
from .fact_normalizer import FactNormalizer

LANGUAGES = {'en': r'\bEnglish\b|\bанглийск\w*', 'ru': r'\bRussian\b|\bрусск\w*'}
USE_TASKS = ('text generation', 'text classification')
LICENSES = FactNormalizer.LICENSES


class DefaultFactExtractor:
    def _extract_fields(self, page: AnalyzedPage) -> ResourceFacts:
        dataset = page.kind == 'dataset'
        name = self.resource_name(page)
        if not name:
            raise ValueError('Пустое название')
        facts = ResourceFacts(page.url, page.kind, name)
        facts.source_sha256 = page.html_sha256
        title_block = page.title_block or ContentBlock('Title', page.title, False)
        name_start = page.title.rfind(name)
        facts.add_evidence('name', name, title_block, name_start, name_start + len(name),
                           origin='html' if page.title_block else 'text')
        facts.add_evidence('url', page.url, ContentBlock('URL', page.url, False), origin='url')
        counts, languages, licenses, tasks = set(), set(), set(), set()
        description_sections = {'dataset summary'} if dataset else {'model description', page.title.casefold()}
        for block in page.blocks:
            section, text = block.section, block.text
            if block.is_paragraph and section in description_sections and facts.description is None:
                facts.description = text
                facts.add_evidence('description', text, block)
            if dataset and section in {'languages', 'language', 'языки', 'язык'}:
                for code, pattern in LANGUAGES.items():
                    match = re.search(pattern, text, re.I) or re.search(r'\(\s*' + code + r'\s*\)', text, re.I)
                    if match:
                        languages.add(code)
                        facts.add_evidence('languages', code, block, match.start(), match.end())
            if dataset and section in {'licensing information', 'license', 'licenses', 'лицензия'}:
                for pattern, license_id in LICENSES:
                    match = re.search(r'(?<![\w-])' + pattern + r'(?![\w-])', text, re.I)
                    if match:
                        licenses.add(license_id)
                        facts.add_evidence('licenses', license_id, block, match.start(), match.end())
                        break
            if section in {'supported tasks and leaderboards', 'tasks', 'task', 'задачи'}:
                if len(text) < 100 and 'more information needed' not in text.casefold():
                    task = text.rstrip('.').casefold()
                    if task:
                        tasks.add(task)
                        facts.add_evidence('tasks', task, block, 0, len(text.rstrip('.')))
            if not dataset and section in {'intended uses & limitations', 'intended uses', 'uses'}:
                for task in USE_TASKS:
                    match = re.search(r'\bYou can use\b[^.!?]*\bfor ' + re.escape(task) + r'\b', text, re.I)
                    if match:
                        tasks.add(task)
                        facts.add_evidence('tasks', task, block, match.end() - len(task), match.end())
            if not dataset and section in {'model description', page.title.casefold()}:
                match = re.search(r'Num Parameters:\s*([\d.]+)\s*([KMB]?)\b', text, re.I)
                if not match:
                    match = re.search(r'^This is the (?:smallest|base) version of [^,]+, with ([\d.]+)\s*([KMB]?) parameters\b', text, re.I)
                if match:
                    count = Decimal(match[1]) * {'': 1, 'K': 1000, 'M': 1000000, 'B': 1000000000}[match[2].upper()]
                    if count == count.to_integral_value():
                        counts.add(int(count))
                        end = match.end(2) if match[2] else match.end(1)
                        facts.add_evidence('parameters', int(count), block, match.start(1), end)
                    else:
                        facts.warnings.append('Число параметров не является целым, поле пропущено')
        if len(counts) == 1:
            facts.parameters = counts.pop()
        elif len(counts) > 1:
            facts.warnings.append('В контенте несколько разных чисел параметров, поле пропущено')
        facts.languages = sorted(languages)
        facts.licenses = sorted(licenses)
        facts.tasks = sorted(tasks)
        return facts

    def resource_name(self, page):
        return page.title

    def section_aliases(self, page):
        description = 'dataset summary' if page.kind == 'dataset' else 'model description'
        return {'description': description, 'overview': description, 'описание': description}

    def extract(self, page: AnalyzedPage) -> ResourceFacts:
        # Общие названия разделов приводим к уже поддерживаемым правилам.
        aliases = self.section_aliases(page)
        blocks = [ContentBlock(aliases.get(b.section, b.section), b.text, b.is_paragraph, b.selector)
                  for b in page.blocks]
        normalized = AnalyzedPage(page.url, page.kind, page.title, blocks, page.title_block,
                                  page.html, page.html_sha256)
        facts = self._extract_fields(normalized)
        if facts.description is None:
            block = next((b for b in page.blocks if b.is_paragraph and len(b.text) >= 80), None)
            if block:
                facts.description = block.text
                facts.add_evidence('description', block.text, block)
                facts.warnings.append('Описание выбрано из первого содержательного абзаца; проверьте его')
        if not page.blocks:
            facts.warnings.append('LR не выделил текстовые блоки. Возможно, страница требует JavaScript или доступа')
        return facts
