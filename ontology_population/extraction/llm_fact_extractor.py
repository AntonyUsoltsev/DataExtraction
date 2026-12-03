"""LLM извлекает кандидаты; код проверяет поля, типы и цитаты."""

from ..analysis.content_preprocessor import ContentPreprocessor
from .fact_validator import FactValidator
from .routerai_client import RouterAIClient


class LlmFactExtractor:
    def __init__(self, settings, client=None, preprocessor=None, validator=None):
        self.client = client or RouterAIClient(settings.get('model', ''), settings.get('base_url', 'https://routerai.ru/api/v1'),
                                     settings.get('max_tokens', 2000))
        self.preprocessor = preprocessor or ContentPreprocessor(settings.get('max_chars', 16000), settings.get('max_blocks', 40),
                                                settings.get('max_block_chars', 2000))

        self.validator = validator or FactValidator()

    def prepare(self, page, schema):
        blocks, candidates = self.preprocessor.prepare(page, schema)
        payload = {'resource': {'url': page.url, 'name': page.title, 'kind': page.kind}, 'schema': schema,
                   'blocks': [{'id': f'b{i}', 'section': b.section, 'text': b.text} for i, b in enumerate(blocks)]}
        if page.resource_context:
            payload['resource']['context'] = page.resource_context
        print(f'LLM: подготовлено {len(blocks)} блоков из {candidates}; символов текста {sum(len(b.text) for b in blocks)}')
        return payload, blocks

    def extract(self, page, schema):
        payload, blocks = self.prepare(page, schema)
        if not schema or not any(b is not page.title_block for b in blocks):
            raise ValueError('Нет целевой схемы или текстовых блоков для LLM')
        return self.parse_result(page, schema, blocks, self.client.extract(payload))

    def parse_result(self, page, schema, blocks, result):
        return self.validator.parse_result(page, schema, blocks, result)
