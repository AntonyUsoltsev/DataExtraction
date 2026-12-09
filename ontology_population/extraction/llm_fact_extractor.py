from ..analysis.content_preprocessor import ContentPreprocessor
from ..domain.models import ContentBlock, ResourceFacts
from .fact_validator import FactValidator
from .routerai_client import RouterAIClient


class LlmFactExtractor:
    """Готовит запрос, получает кандидаты LLM и передаёт их валидатору.

    Сохраняет трассу для локальной повторной проверки.
    """

    def __init__(self, settings, client=None, preprocessor=None, validator=None):
        self.client = client or RouterAIClient(
            model=settings.get('model', ''), base_url=settings.get('base_url', 'https://routerai.ru/api/v1'),
            max_tokens=settings.get('max_tokens', 2000))
        self.preprocessor = preprocessor or ContentPreprocessor(
            max_chars=settings.get('max_chars', 16000), max_blocks=settings.get('max_blocks', 40),
            max_block_chars=settings.get('max_block_chars', 2000), use_lr=settings.get('use_lr', True))
        self.validator = validator or FactValidator()
        self.last_payload = None
        self.last_result = None
        self.last_blocks = []

    def prepare(self, page, schema):
        blocks, candidates = self.preprocessor.prepare(page, schema)
        payload = {'resource': {'url': page.url, 'name': page.title, 'kind': page.kind}, 'schema': schema,
                   'blocks': [{'id': f'b{i}', 'section': b.section, 'text': b.text} for i, b in enumerate(blocks)]}
        if page.resource_context:
            payload['resource']['context'] = page.resource_context
        print(f'LLM: подготовлено {len(blocks)} блоков из {candidates}; символов текста {sum(len(b.text) for b in blocks)}')
        return payload, blocks

    def extract(self, page, schema) -> ResourceFacts:
        self.last_payload, self.last_result, self.last_blocks = None, None, []
        payload, blocks = self.prepare(page, schema)
        if not schema or not any(b is not page.title_block for b in blocks):
            raise ValueError('Нет целевой схемы или текстовых блоков для LLM')
        self.last_payload, self.last_blocks = payload, blocks
        self.last_result = self.client.extract(payload)
        return self.parse_result(page, schema, blocks, self.last_result)

    def parse_result(self, page, schema, blocks, result):
        return self.validator.parse_result(page, schema, blocks, result)

    def replay(self, page, trace) -> ResourceFacts:
        """Повторяет локальную проверку сохранённого ответа, без подготовки новых блоков и API."""
        try:
            payload, response = trace['payload'], trace['response']
            blocks = [ContentBlock(**item) for item in trace['blocks']]
            if payload['resource']['url'] != page.url or payload['resource']['kind'] != page.kind:
                raise ValueError('Ресурс сохранённого запроса не совпадает со страницей')
            expected = [{'id': f'b{i}', 'section': b.section, 'text': b.text} for i, b in enumerate(blocks)]
            if payload['blocks'] != expected:
                raise ValueError('Сохранённые блоки не совпадают с запросом')
            schema = payload['schema']
        except (KeyError, TypeError):
            raise ValueError('Отчёт не содержит полного запроса, ответа и блоков для повторной проверки') from None
        self.last_payload, self.last_result, self.last_blocks = payload, response, blocks
        return self.parse_result(page, schema, blocks, response)
