import hashlib
import time
from dataclasses import asdict

from ontology_population.analysis.page_analyzer import PageAnalyzer
from ontology_population.extraction.fact_extractor import FactExtractor
from ontology_population.extraction.llm_fact_extractor import LlmFactExtractor
from ontology_population.rdf.repository import OntologyRepository
from .metrics import BenchmarkScorer
from .protocol import TestProtocol


class BenchmarkRunner:
    """Запускает методы на фиксированных HTML и оценивает извлечение и запись RDF.

    Повторная проверка использует сохранённые ответы LLM без сетевых вызовов.
    """

    def __init__(self, dataset, config):
        self.dataset = dataset
        self.config = config
        self.analyzer = PageAnalyzer(config.model, config.profiles)

    def run(self, pages, engines, compare_lr=False):
        TestProtocol(self.dataset, self.config).verify(pages)
        results = {}
        for engine in engines:
            variants = [(engine, dict(self.config.extraction))]
            if engine == 'routerai' and compare_lr:
                variants = [('routerai_lr', {**self.config.extraction, 'use_lr': True}),
                            ('routerai_no_lr', {**self.config.extraction, 'use_lr': False})]
            for name, settings in variants:
                result = self._run_engine(pages, engine, settings, name)
                result['settings'] = {**settings, 'engine': engine}
                results[name] = result
                if engine == 'routerai' and not result['extraction']['complete']:
                    return results
        return results

    def _run_engine(self, pages, engine, settings=None, label=None):
        settings = self.config.extraction if settings is None else settings
        extractor = FactExtractor() if engine == 'rules' else LlmFactExtractor(settings)
        if engine == 'routerai':
            extractor.client.check_credentials()
        runs = {}
        api_failed = False
        for entry in pages:
            url = entry['url']
            raw = self.dataset.html(entry)
            print(f'{label or engine}: {url}', flush=True)
            if api_failed:
                runs[url] = {'error': 'Не запущено после ошибки API', 'values': {}, 'rdf_values': {}}
                continue
            page = self.analyzer.analyze_html(url, raw)
            try:
                runs[url] = self._run_page(page, engine, extractor)
            except ValueError as error:
                runs[url] = {'error': str(error), 'values': {}, 'rdf_values': {}}
                if engine == 'routerai':
                    runs[url]['llm'] = self._llm_trace(extractor)
                api_failed = engine == 'routerai'
        return self._score(pages, runs)

    def _score(self, pages, runs):
        scorer = BenchmarkScorer(OntologyRepository(self.config.ontology))
        return {'predictions': runs, 'extraction': scorer.score(pages, runs),
                'rdf': scorer.score(pages, runs, 'rdf_values')}

    def _run_page(self, page, engine, extractor, trace=None):
        repo = OntologyRepository(self.config.ontology)
        existing = {field: values for field, values in repo.resource_values(page.url, page.kind).items()
                    if field not in {'name', 'url'} and values}
        repo.clear_resource_facts(page.url, page.kind)
        started = time.perf_counter()
        if trace is not None:
            facts = extractor.replay(page, trace)
        else:
            facts = extractor.extract(page) if engine == 'rules' else extractor.extract(
                page, self.dataset.extraction_schema(repo, page.kind))
        before_size = len(repo)
        warnings = facts.warnings + repo.add_resource(facts)
        result = {'values': facts.values(), 'rdf_values': repo.resource_values(page.url, page.kind),
                'existing_values_excluded': existing,
                'warnings': warnings, 'resource_context': page.resource_context,
                'seconds': time.perf_counter() - started, 'added_triples': len(repo) - before_size,
                'evidence': {field: [{'value': e.value, 'quote': e.quote, 'section': e.block.section,
                                      'selector': e.block.selector} for e in values]
                             for field, values in facts.evidence.items()}}
        if engine == 'routerai':
            result['llm'] = self._llm_trace(extractor)
            result['decisions'] = [asdict(d) for d in facts.decisions]
        return result

    @staticmethod
    def _llm_trace(extractor):
        return {'payload': extractor.last_payload, 'response': extractor.last_result,
                'blocks': [asdict(block) for block in extractor.last_blocks]}

    def replay(self, pages, report):
        TestProtocol(self.dataset, self.config).verify(pages)
        methods = self._replay_inputs(pages, report)
        results = {}
        for name, previous in methods.items():
            extractor = LlmFactExtractor(previous.get('settings', self.config.extraction))
            runs = {}
            for entry in pages:
                page = self.analyzer.analyze_html(entry['url'], self.dataset.html(entry))
                trace = previous['predictions'][entry['url']]['llm']
                runs[entry['url']] = self._run_page(page, 'routerai', extractor, trace)
            results[name] = {**self._score(pages, runs), 'settings': previous.get('settings', {}), 'replayed': True}
        return results

    def _replay_inputs(self, pages, report):
        for key, path in [('gold_sha256', self.dataset.path), ('ontology_sha256', self.config.ontology)]:
            if report.get(key) != hashlib.sha256(path.read_bytes()).hexdigest():
                raise ValueError('Эталон или онтология отличаются от сохранённого прогона')
        if any(report.get('snapshot_sha256', {}).get(p['url']) != p['sha256'] for p in pages):
            raise ValueError('HTML-снимки отличаются от сохранённого прогона')
        methods = {name: result for name, result in report['results'].items() if name.startswith('routerai')}
        if not methods:
            raise ValueError('Нет сохранённых LLM-прогонов для повторной проверки')
        for result in methods.values():
            for entry in pages:
                if not result.get('predictions', {}).get(entry['url'], {}).get('llm', {}).get('response'):
                    raise ValueError('Нет сохранённого ответа для каждой страницы; нужен отчёт с LLM-трассами')
        return methods
