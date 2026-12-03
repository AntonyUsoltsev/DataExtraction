"""Validate candidate facts independently of the LLM transport."""
import re
from decimal import Decimal
from urllib.parse import urlparse

from ..domain.models import ResourceFacts, ContentBlock
from .huggingface_fact_extractor import HuggingFaceFactExtractor
from .default_fact_extractor import LANGUAGES
from .fact_normalizer import FactNormalizer


class FactValidator:
    def __init__(self):
        self.normalizer = FactNormalizer()

    def parse_result(self, page, schema, blocks, result):
        # Название и URL уже известны из страницы, их не нужно угадывать через LLM.
        name = HuggingFaceFactExtractor().resource_name(page) if urlparse(page.url).hostname == 'huggingface.co' else page.title
        facts = ResourceFacts(page.url, page.kind, name, source_sha256=page.html_sha256)
        if page.title_block:
            start = page.title_block.text.find(name)
            facts.add_evidence('name', name, page.title_block, start, start + len(name))
        facts.add_evidence('url', page.url, ContentBlock('URL', page.url, False), origin='url')
        if not isinstance(result, dict) or not isinstance(result.get('facts'), list):
            raise ValueError('Ожидался JSON-объект со списком facts')
        allowed = {f['field']: f for f in schema}
        accepted = {}
        for item in result['facts']:
            reason = None
            if not isinstance(item, dict):
                reason = 'факт не является объектом'
            else:
                field, value = item.get('field'), item.get('value')
                block_id, quote = item.get('block_id'), item.get('quote')
                if not isinstance(field, str) or field not in allowed:
                    reason = 'поле отсутствует в целевой схеме'
                elif not isinstance(block_id, str) or not re.fullmatch(r'b\d+', block_id) or int(block_id[1:]) >= len(blocks):
                    reason = 'неизвестный блок'
                elif not isinstance(quote, str) or not quote.strip() or quote not in blocks[int(block_id[1:])].text:
                    reason = 'цитата отсутствует в указанном блоке'
                elif allowed[field]['value_type'] == 'integer' and (type(value) is not int or value < 0):
                    reason = 'ожидалось неотрицательное целое число'
                elif allowed[field]['value_type'] == 'string' and (not isinstance(value, str) or not value.strip()):
                    reason = 'ожидалась непустая строка'
                elif field in {'description', 'dataset_size'} and value not in quote:
                    reason = 'значение не является фрагментом цитаты'
                elif field == 'languages' and value not in allowed[field]['allowed_values']:
                    reason = 'язык не поддержан справочником'
                elif field == 'languages' and not (re.search(LANGUAGES[value], quote, re.I) or re.search(r'\b' + value + r'\b', quote, re.I)):
                    reason = 'язык не подтверждён цитатой'
                elif field == 'parameters' and not self._number_in_quote(value, quote):
                    reason = 'число не подтверждено цитатой'
                elif field == 'parameters' and not re.search(
                        r'\b(?:parameters?|params?)\b|параметр\w*',
                        blocks[int(block_id[1:])].section + ' ' + blocks[int(block_id[1:])].text, re.I):
                    reason = 'источник числа не обозначает параметры модели (это могут быть слои или классы)'
            if reason:
                facts.warnings.append('LLM: кандидат пропущен — ' + reason)
                continue
            try:
                if field == 'licenses':
                    value = self.normalizer.license(value, quote)
                elif field == 'tasks':
                    value = self.normalizer.task(value, quote, allowed[field].get('choices', []))
                elif field == 'dataset_size':
                    value = self.normalizer.dataset_size(value, quote, item.get('scope'))
            except ValueError as error:
                facts.warnings.append(f'LLM: {field} пропущено — {error}')
                continue
            block = blocks[int(block_id[1:])]
            accepted.setdefault(field, []).append((value, block, quote))
        for field, entries in accepted.items():
            values = list(dict.fromkeys(value for value, _, _ in entries))
            if field in {'languages', 'licenses', 'tasks'}:
                setattr(facts, field, values)
            elif len(values) == 1:
                setattr(facts, field, values[0])
            else:
                facts.warnings.append(f'LLM: конфликт значений {field}, поле пропущено')
                continue
            for value, block, quote in entries:
                start = block.text.index(quote)
                facts.add_evidence(field, value, block, start, start + len(quote))
        return facts

    @staticmethod
    def _number_in_quote(value, quote):
        for match in re.finditer(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([KMBT]?)(?![\w])', quote, re.I):
            number = Decimal(match[1].replace(',', '')) * {'': 1, 'K': 10**3, 'M': 10**6, 'B': 10**9, 'T': 10**12}[match[2].upper()]
            if number == value:
                return True
        return False
