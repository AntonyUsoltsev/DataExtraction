import re
from decimal import Decimal
from urllib.parse import urlparse

from ..domain.models import ResourceFacts, ContentBlock, CandidateDecision
from .huggingface_fact_extractor import HuggingFaceFactExtractor
from .default_fact_extractor import LANGUAGES
from .fact_normalizer import FactNormalizer


class FactValidator:
    """Проверяет поля, типы и цитаты, разрешает скалярные конфликты и записывает решения.

    Не обращается к LLM и не изменяет RDF-граф.
    """

    def __init__(self):
        self.normalizer = FactNormalizer()

    def parse_result(self, page, schema, blocks, result) -> ResourceFacts:
        if not isinstance(result, dict) or not isinstance(result.get('facts'), list):
            raise ValueError('Ожидался JSON-объект со списком facts')
        facts = self._resource_facts(page)
        allowed = {f['field']: f for f in schema}
        accepted = {}
        for item in result['facts']:
            decision = CandidateDecision(item)
            facts.decisions.append(decision)
            reason = self._candidate_error(item, allowed, blocks)
            if reason:
                decision.reason = reason
                facts.warnings.append('LLM: кандидат пропущен — ' + reason)
                continue
            field = item['field']
            decision.block = blocks[int(item['block_id'][1:])]
            try:
                decision.normalized_value = self._normalize(item, allowed[field])
            except ValueError as error:
                decision.reason = str(error)
                facts.warnings.append(f'LLM: {field} пропущено — {error}')
                continue
            accepted.setdefault(field, []).append(decision)
        for field, decisions in accepted.items():
            self._apply_field(facts, field, decisions)
        return facts

    @staticmethod
    def _resource_facts(page):
        name = HuggingFaceFactExtractor().resource_name(page) if urlparse(page.url).hostname == 'huggingface.co' else page.title
        facts = ResourceFacts(page.url, page.kind, name, source_sha256=page.html_sha256)
        if page.title_block:
            start = page.title_block.text.find(name)
            facts.add_evidence('name', name, page.title_block, start, start + len(name))
        facts.add_evidence('url', page.url, ContentBlock('URL', page.url, False), origin='url')
        return facts

    def _candidate_error(self, item, allowed, blocks):
        if not isinstance(item, dict):
            return 'факт не является объектом'
        field, value = item.get('field'), item.get('value')
        block_id, quote = item.get('block_id'), item.get('quote')
        if not isinstance(field, str) or field not in allowed:
            return 'поле отсутствует в целевой схеме'
        if not isinstance(block_id, str) or not re.fullmatch(r'b\d+', block_id) or int(block_id[1:]) >= len(blocks):
            return 'неизвестный блок'
        block = blocks[int(block_id[1:])]
        if not isinstance(quote, str) or not quote.strip() or quote not in block.text:
            return 'цитата отсутствует в указанном блоке'
        if allowed[field]['value_type'] == 'integer' and (type(value) is not int or value < 0):
            return 'ожидалось неотрицательное целое число'
        if allowed[field]['value_type'] == 'string' and (not isinstance(value, str) or not value.strip()):
            return 'ожидалась непустая строка'
        if field == 'description' and value not in quote:
            return 'значение не является фрагментом цитаты'
        if field == 'languages':
            if value not in allowed[field]['allowed_values']:
                return 'язык не поддержан справочником'
            if not (re.search(LANGUAGES[value], quote, re.I) or re.search(r'\b' + value + r'\b', quote, re.I)):
                return 'язык не подтверждён цитатой'
        if field == 'parameters':
            if not self._number_in_quote(value, quote):
                return 'число не подтверждено цитатой'
            if not re.search(r'\b(?:parameters?|params?)\b|параметр\w*', block.section + ' ' + block.text, re.I):
                return 'источник числа не обозначает параметры модели (это могут быть слои или классы)'
        return None

    def _normalize(self, item, field_schema):
        field, value, quote = item['field'], item['value'], item['quote']
        if field == 'licenses':
            return self.normalizer.license(value, quote)
        if field == 'tasks':
            return self.normalizer.task(value, quote, field_schema.get('choices', []))
        if field == 'dataset_size':
            return self.normalizer.dataset_size(value, quote, item.get('scope'))
        return value

    @staticmethod
    def _apply_field(facts, field, decisions):
        values = list(dict.fromkeys(d.normalized_value for d in decisions))
        if field in {'languages', 'licenses', 'tasks'}:
            setattr(facts, field, values)
        elif len(values) == 1:
            setattr(facts, field, values[0])
        else:
            for decision in decisions:
                decision.reason = f'конфликт значений {field}'
            facts.warnings.append(f'LLM: конфликт значений {field}, поле пропущено')
            return
        for decision in decisions:
            decision.status = 'accepted'
            block, quote = decision.block, decision.candidate['quote']
            start = block.text.index(quote)
            facts.add_evidence(field, decision.normalized_value, block, start, start + len(quote))

    @staticmethod
    def _number_in_quote(value, quote):
        for match in re.finditer(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([KMBT]?)(?![\w])', quote, re.I):
            number = Decimal(match[1].replace(',', '')) * {'': 1, 'K': 10**3, 'M': 10**6, 'B': 10**9, 'T': 10**12}[match[2].upper()]
            if number == value:
                return True
        return False
