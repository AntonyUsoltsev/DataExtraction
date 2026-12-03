"""Контракты конфигурации и сценария наполнения; без сети и API."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ontology_population.configuration import AppConfig
from ontology_population.population_service import PopulationService
from ontology_population.analysis.page_analyzer import PageAnalyzer
from ontology_population.evaluation.dataset import BenchmarkDataset
from rdflib import Graph


class WorkflowTests(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]

    def test_config_paths_overrides_and_validation(self):
        data = {'urls': ['https://example.org'], 'ontology': 'source.ttl', 'out': 'out.ttl',
                'model': 'lr.joblib', 'show_sources': True}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'config.json'
            path.write_text(json.dumps(data), encoding='utf-8-sig')
            config = AppConfig.load(path)
            self.assertEqual(config.ontology, path.parent / 'source.ttl')
            override = AppConfig.load(path, out=Path('relative.ttl'), show_sources=False)
            self.assertEqual(override.out, Path('relative.ttl'))
            self.assertFalse(override.show_sources)
            data['extraction'] = {'engine': 'routerai', 'max_chars': True}
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(ValueError):
                AppConfig.load(path)

    def page(self):
        dataset = BenchmarkDataset(self.root / 'evaluation/gold.json')
        entry = dataset.data['pages'][0]
        return PageAnalyzer().analyze_html(entry['url'], dataset.html(entry))

    def test_population_saves_graph_and_preserves_input(self):
        page = self.page()
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'result.ttl'
            config = AppConfig.load(self.root / 'config.json', urls=[page.url], out=out)
            config.extraction = {'engine': 'rules'}
            original = config.ontology.read_bytes()
            service = PopulationService(config, analyzer=SimpleNamespace(analyze=lambda url: page))
            with redirect_stdout(io.StringIO()):
                service.run()
            graph = Graph().parse(data=out.read_bytes(), format='turtle')
            self.assertGreater(len(graph), service.repository.initial_size)
            self.assertEqual(config.ontology.read_bytes(), original)

    def test_preview_does_not_call_api_or_overwrite_output(self):
        page = self.page()
        client = SimpleNamespace(check_credentials=Mock(side_effect=AssertionError('preview checked credentials')))
        extractor = SimpleNamespace(client=client, prepare=Mock(return_value=({'blocks': []}, [])),
                                    extract=Mock(side_effect=AssertionError('preview called extraction API')))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'keep.ttl'
            out.write_text('existing output', encoding='utf-8')
            config = AppConfig.load(self.root / 'config.json', urls=[page.url], out=out)
            config.extraction = {'engine': 'routerai'}
            service = PopulationService(config, analyzer=SimpleNamespace(analyze=lambda url: page), extractor=extractor)
            with redirect_stdout(io.StringIO()):
                service.run(preview_only=True)
            extractor.prepare.assert_called_once()
            extractor.extract.assert_not_called()
            client.check_credentials.assert_not_called()
            self.assertEqual(out.read_text(encoding='utf-8'), 'existing output')
