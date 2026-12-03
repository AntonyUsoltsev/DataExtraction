"""Запуск сравниваемых методов на одном наборе HTML."""
import time

from ..analysis.page_analyzer import PageAnalyzer
from ..extraction.fact_extractor import FactExtractor
from ..extraction.llm_fact_extractor import LlmFactExtractor
from ..rdf.repository import OntologyRepository
from .metrics import BenchmarkScorer


class BenchmarkRunner:
    def __init__(self, dataset, config):
        self.dataset = dataset
        self.config = config
        self.analyzer = PageAnalyzer(config.model, config.profiles)

    def run(self, pages, engines):
        return {engine: self._run_engine(pages, engine) for engine in engines}

    def _run_engine(self, pages, engine):
        extractor = FactExtractor() if engine == 'rules' else LlmFactExtractor(self.config.extraction)
        if engine == 'routerai':
            extractor.client.check_credentials()
        runs = {}
        api_failed = False
        for entry in pages:
            url = entry['url']
            raw = self.dataset.html(entry)
            print(f'{engine}: {url}', flush=True)
            if api_failed:
                runs[url] = {'error': 'Не запущено после ошибки API', 'values': {}, 'rdf_values': {}}
                continue
            page = self.analyzer.analyze_html(url, raw)
            try:
                runs[url] = self._run_page(page, engine, extractor)
            except ValueError as error:
                runs[url] = {'error': str(error), 'values': {}, 'rdf_values': {}}
                api_failed = engine == 'routerai'
        scorer = BenchmarkScorer(OntologyRepository(self.config.ontology))
        return {'predictions': runs, 'extraction': scorer.score(pages, runs),
                'rdf': scorer.score(pages, runs, 'rdf_values')}

    def _run_page(self, page, engine, extractor):
        repo = OntologyRepository(self.config.ontology)
        started = time.perf_counter()
        facts = extractor.extract(page) if engine == 'rules' else extractor.extract(
            page, self.dataset.extraction_schema(repo, page.kind))
        before_size = len(repo)
        warnings = facts.warnings + repo.add_resource(facts)
        return {'values': facts.values(), 'rdf_values': repo.resource_values(page.url, page.kind),
                'warnings': warnings, 'resource_context': page.resource_context,
                'seconds': time.perf_counter() - started, 'added_triples': len(repo) - before_size,
                'evidence': {field: [{'value': e.value, 'quote': e.quote, 'section': e.block.section,
                                      'selector': e.block.selector} for e in values]
                             for field, values in facts.evidence.items()}}
