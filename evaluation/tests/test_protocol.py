import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from evaluation.dataset import BenchmarkDataset
from evaluation.protocol import TestProtocol
from evaluation.runner import BenchmarkRunner
from ontology_population.configuration import AppConfig


class TestProtocolTests(unittest.TestCase):
    def setUp(self):
        self.config = AppConfig.load(Path(__file__).resolve().parents[2] / 'ontology_population/config.json')
        self.page = {'url': 'https://example.org/holdout', 'group': 'synthetic', 'split': 'test',
                     'reviewed': True, 'sha256': 'fixed-html', 'fields': {}}
        self.dataset = SimpleNamespace(data={'pages': [self.page]})

    def test_unreviewed_test_is_rejected_before_llm_client(self):
        self.page['reviewed'] = False
        with patch('ontology_population.extraction.routerai_client.OpenAI', side_effect=AssertionError('API constructed')):
            with self.assertRaisesRegex(ValueError, 'ручная разметка'):
                BenchmarkRunner(self.dataset, self.config).run([self.page], ['routerai'])
            with self.assertRaisesRegex(ValueError, 'ручная разметка'):
                BenchmarkRunner(self.dataset, self.config).replay([self.page], {})

    def test_method_and_selection_are_fixed_but_annotation_values_can_be_added(self):
        protocol = TestProtocol(self.dataset, self.config)
        self.dataset.data['test_protocol'] = protocol.freeze('2026-12-09')
        self.page['fields'] = {'parameters': {'values': [731]}}
        protocol.verify([self.page])
        self.config.extraction['max_chars'] += 1
        with self.assertRaisesRegex(ValueError, 'Метод изменился'):
            protocol.verify([self.page])
        self.config.extraction['max_chars'] -= 1
        self.page['group'] = 'another-family'
        with self.assertRaisesRegex(ValueError, 'Состав test'):
            protocol.verify([self.page])

    def test_snapshot_changes_are_rejected(self):
        protocol = TestProtocol(self.dataset, self.config)
        self.dataset.data['test_protocol'] = protocol.freeze('2026-12-09')
        self.page['sha256'] = 'another-html'
        with self.assertRaisesRegex(ValueError, 'Снимки test'):
            protocol.verify([self.page])

    def test_capture_loads_only_requested_split_without_analysis_or_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'gold.json'
            dev = {'url': 'https://example.org/dev', 'group': 'dev', 'split': 'dev', 'reviewed': True, 'fields': {}}
            self.page.update({'reviewed': False, 'sha256': None})
            path.write_text(json.dumps({'pages': [dev, self.page]}), encoding='utf-8')
            dataset = BenchmarkDataset(path)
            raw = b'<main><h1>Frozen source</h1></main>'
            loader = SimpleNamespace(load_html=Mock(return_value=(self.page['url'], raw)),
                                     analyze=Mock(side_effect=AssertionError('Analysis called')))
            dataset.capture(loader, 'test')
            loader.load_html.assert_called_once_with(self.page['url'])
            loader.analyze.assert_not_called()
            stored = BenchmarkDataset(path)
            self.assertEqual(stored.data['pages'][0], dev)
            self.assertEqual(stored.data['pages'][1]['fields'], {})
            self.assertFalse(stored.data['pages'][1]['reviewed'])
            self.assertEqual(stored.data['pages'][1]['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(stored.html(stored.data['pages'][1]), raw)
