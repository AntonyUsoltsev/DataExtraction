"""Проверки на двух сохранённых карточках конкретных вариаций Kaggle."""
import base64
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ontology_population.analysis.page_analyzer import PageAnalyzer
from ontology_population.extraction.llm_fact_extractor import LlmFactExtractor
from ontology_population.extraction.fact_extractor import FactExtractor
from ontology_population.rdf.repository import OntologyRepository, ML


class KaggleModelTests(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]

    @classmethod
    def setUpClass(cls):
        cache = json.loads((cls.root / 'evaluation/snapshots.json').read_text(encoding='utf-8'))
        cls.samples = {url: base64.b64decode(v['html_base64']) for url, v in cache.items() if '/models/' in url}

    def test_selected_variation_excludes_other_models(self):
        self.assertEqual(len(self.samples), 2)
        for url, raw in self.samples.items():
            with self.subTest(url=url):
                page = PageAnalyzer().analyze_html(url, raw)
                repo = OntologyRepository(self.root.parent / 'ontology/ml_2025-actual.ttl')
                payload, blocks = LlmFactExtractor({}).prepare(page, repo.extraction_schema('model'))
                text = ' '.join(b.text for b in blocks)
                self.assertNotIn('278.78K', text)
                self.assertNotIn('Activity Overview', text)
                self.assertEqual(page.kind, 'model')
                self.assertEqual(page.resource_context['version'], url.rsplit('/', 1)[1])
                self.assertEqual(payload['resource']['context']['level'], 'variation')
                facts = FactExtractor().extract(page)
                self.assertNotEqual(facts.description, 'Yes')
                self.assertIsNone(facts.parameters)

    def test_wrong_version_or_variation_is_not_silently_accepted(self):
        url, raw = next(iter(self.samples.items()))
        for wrong in [url.rsplit('/', 1)[0] + '/99999', url.replace('mobilenet_v3_large', 'nonexistent-variation')]:
            with self.subTest(url=wrong), self.assertRaises(ValueError):
                PageAnalyzer().analyze_html(wrong, raw)

    def test_llm_validation_and_rdf_on_selected_card(self):
        for url, raw in self.samples.items():
            with self.subTest(url=url):
                repo = OntologyRepository(self.root.parent / 'ontology/ml_2025-actual.ttl')
                page = PageAnalyzer().analyze_html(url, raw)

                class FakeClient:
                    def extract(self, payload):
                        block = next(b for b in payload['blocks'] if len(b['text']) > 80)
                        facts = [{'field': 'description', 'value': block['text'], 'quote': block['text'], 'block_id': block['id']}]
                        if 'classification' in block['text']:
                            facts.append({'field': 'tasks', 'value': 'classification', 'quote': block['text'], 'block_id': block['id']})
                        return {'facts': facts}

                facts = LlmFactExtractor({}, client=FakeClient()).extract(page, repo.extraction_schema('model'))
                self.assertTrue(facts.description)
                self.assertIsNone(facts.parameters)
                self.assertEqual(repo.add_resource(facts), [])
                self.assertGreater(len(repo), repo.initial_size)
                self.assertFalse(any(v.toPython() == 278780 for v in repo.graph.objects(None, ML['МодельОбучения_КоличествоПараметров'])))

    def test_layer_count_is_not_parameter_count(self):
        url, raw = next((u, r) for u, r in self.samples.items() if '/keras/' in u)
        page = PageAnalyzer().analyze_html(url, raw)
        repo = OntologyRepository(self.root.parent / 'ontology/ml_2025-actual.ttl')
        extractor = LlmFactExtractor({})
        _, blocks = extractor.prepare(page, repo.extraction_schema('model'))
        index, block = next((i, b) for i, b in enumerate(blocks) if '28 layers' in b.text)
        facts = extractor.parse_result(page, repo.extraction_schema('model'), blocks, {'facts': [
            {'field': 'parameters', 'value': 28, 'block_id': f'b{index}', 'quote': block.text}]})
        self.assertIsNone(facts.parameters)
        self.assertTrue(facts.warnings)
