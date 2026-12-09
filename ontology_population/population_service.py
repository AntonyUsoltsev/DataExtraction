import json

from .analysis.page_analyzer import PageAnalyzer
from .console import ConsoleReporter
from .extraction.fact_extractor import FactExtractor
from .extraction.llm_fact_extractor import LlmFactExtractor
from .rdf.repository import OntologyRepository


class PopulationService:
    """Выполняет сценарий URL → HTML → факты → RDF, связывая анализатор, извлечение и репозиторий."""

    def __init__(self, config, *, analyzer=None, extractor=None, repository=None, reporter=None):
        self.config = config
        self.repository = repository if repository is not None else OntologyRepository(config.ontology)
        self.analyzer = analyzer if analyzer is not None else PageAnalyzer(config.model, config.profiles)
        self.use_llm = config.extraction.get('engine', 'rules') == 'routerai'
        self.extractor = extractor if extractor is not None else (
            LlmFactExtractor(config.extraction) if self.use_llm else FactExtractor())
        self.reporter = reporter if reporter is not None else ConsoleReporter()

    def run(self, preview_only=False):
        if preview_only and not self.use_llm:
            raise ValueError('--preview используется с extraction.engine = routerai')
        if not preview_only:
            self.repository.check_output(self.config.out)
            if self.use_llm:
                self.extractor.client.check_credentials()
        for url in self.config.urls:
            page = self.analyzer.analyze(url)
            facts = self._extract(page, preview_only)
            if facts is None:
                continue
            warnings = list(facts.warnings)
            if facts.kind in {'model', 'dataset'} and (page.blocks or self.use_llm):
                warnings += self.repository.add_resource(facts)
            else:
                warnings.append('Запись в RDF пропущена: не определён тип ресурса или отсутствует контент')
            self.reporter.show(page, facts, warnings, self.config.show_sources)
        if not preview_only:
            self.repository.save(self.config.out)
            print(f'\nДобавлено троек: {len(self.repository) - self.repository.initial_size}; результат: {self.config.out}')

    def _extract(self, page, preview_only):
        if not self.use_llm:
            return self.extractor.extract(page)
        schema = self.repository.extraction_schema(page.kind)
        if not schema:
            print(f'{page.url}: тип ресурса неизвестен; задайте profiles.default.kind, запрос к LLM пропущен')
            return None
        if preview_only:
            payload, _ = self.extractor.prepare(page, schema)
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return None
        print(f'\n{page.url}: запрос к RouterAI ({self.extractor.client.model})', flush=True)
        return self.extractor.extract(page, schema)
