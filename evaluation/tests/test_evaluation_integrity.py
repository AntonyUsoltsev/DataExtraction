"""Изоляция эталона, исходных фактов и разбиения; без вызовов LLM."""
import copy
import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ontology_population.configuration import AppConfig
from ontology_population.domain.models import AnalyzedPage, ContentBlock, ResourceFacts
from evaluation.dataset import BenchmarkDataset
from evaluation.runner import BenchmarkRunner
from evaluation.review_form import BlindReviewForm
from ontology_population.extraction.llm_fact_extractor import LlmFactExtractor
from ontology_population.rdf.repository import OntologyRepository


class EvaluationIntegrityTests(unittest.TestCase):
    root = Path(__file__).resolve().parents[2] / 'ontology_population'

    def dataset(self, folder, data):
        path = Path(folder) / 'gold.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return BenchmarkDataset(path)

    def page(self, number=731):
        title = ContentBlock('Title', 'Synthetic resource', False)
        return AnalyzedPage('https://example.org/resource', 'model', title.text, [], title,
                            f'<main><h1>{title.text}</h1><p>This model has {number} parameters.</p></main>')

    def test_blind_form_has_full_source_without_gold_notes_or_other_split(self):
        raw = b'<main><h1>Demo</h1><p>This model has 731 parameters.</p><p>&lt;/script&gt;literal</p></main>'
        digest = hashlib.sha256(raw).hexdigest()
        entry = {'url': 'https://huggingface.co/example/demo', 'group': 'demo', 'split': 'dev',
                 'reviewed': False, 'sha256': digest, 'review_notes': 'SECRET REVIEW NOTE',
                 'fields': {'parameters': {'values': [731], 'evidence': [
                     {'value': 731, 'quote': 'This model has 731 parameters.'}], 'note': 'SECRET GOLD NOTE'}}}
        other = {'url': 'https://huggingface.co/hidden/test', 'group': 'hidden', 'split': 'test',
                 'reviewed': False, 'fields': {}}
        with tempfile.TemporaryDirectory() as folder:
            dataset = self.dataset(folder, {'pages': [entry, other]})
            dataset.cache_path.write_text(json.dumps({entry['url']: {'sha256': digest,
                'html_base64': base64.b64encode(raw).decode()}}), encoding='utf-8')
            dataset = BenchmarkDataset(dataset.path)
            repo = OntologyRepository(AppConfig.load(self.root / 'config.json').ontology)
            out = Path(folder) / 'review.html'
            BlindReviewForm(dataset, repo).save(dataset.select('dev', allow_draft=True), out)
            html = out.read_text(encoding='utf-8')
            data = json.loads(html.split('const corpus = ', 1)[1].split(';\nconst labels', 1)[0])
        self.assertIn('This model has 731 parameters.', data['pages'][0]['text'])
        self.assertIn('</script>literal', data['pages'][0]['text'])
        self.assertNotIn('</script>literal', html)
        self.assertNotIn('SECRET', html)
        self.assertNotIn(other['url'], html)
        self.assertEqual([field['name'] for field in data['pages'][0]['fields']], ['parameters', 'tasks'])
        self.assertNotIn('values', data['pages'][0]['fields'][0])

    def test_lr_comparison_changes_only_ranking_flag(self):
        config = AppConfig.load(self.root / 'config.json')
        original = dict(config.extraction)
        runner = BenchmarkRunner(None, config)
        with patch.object(runner, '_run_engine', side_effect=lambda *args: {'extraction': {'complete': True}}) as run:
            results = runner.run([], ['rules', 'routerai'], compare_lr=True)
        self.assertEqual(list(results), ['rules', 'routerai_lr', 'routerai_no_lr'])
        on, off = results['routerai_lr']['settings'], results['routerai_no_lr']['settings']
        self.assertTrue(on['use_lr'])
        self.assertFalse(off['use_lr'])
        self.assertEqual({k:v for k,v in on.items() if k != 'use_lr'},
                         {k:v for k,v in off.items() if k != 'use_lr'})
        self.assertEqual(config.extraction, original)
        self.assertEqual(run.call_count, 3)

    def test_failed_api_comparison_does_not_start_second_variant(self):
        runner = BenchmarkRunner(None, AppConfig.load(self.root / 'config.json'))
        with patch.object(runner, '_run_engine', return_value={'extraction': {'complete': False}}) as run:
            results = runner.run([], ['routerai'], compare_lr=True)
        self.assertEqual(list(results), ['routerai_lr'])
        run.assert_called_once()

    def test_trace_roundtrip_and_replay_without_network_or_credentials(self):
        raw = b'<main class="model-card-content"><h1>Demo</h1><a><div>Number of rows:</div><div>916</div></a></main>'
        digest = hashlib.sha256(raw).hexdigest()
        url = 'https://huggingface.co/datasets/example/synthetic'
        entry = {'url': url, 'group': 'synthetic', 'split': 'dev', 'reviewed': True,
                 'sha256': digest, 'fields': {'dataset_size': {'values': ['916 rows'],
                 'evidence': [{'value': '916 rows', 'quote': 'Number of rows: 916'}]}}}
        with tempfile.TemporaryDirectory() as folder:
            dataset = self.dataset(folder, {'pages': [entry]})
            dataset.cache_path.write_text(json.dumps({url: {'sha256': digest,
                'html_base64': base64.b64encode(raw).decode()}}), encoding='utf-8')
            dataset = BenchmarkDataset(dataset.path)
            config = AppConfig.load(self.root / 'config.json')
            runner = BenchmarkRunner(dataset, config)
            page = runner.analyzer.analyze_html(url, raw)

            class FakeClient:
                def extract(self, payload):
                    block = next(b for b in payload['blocks'] if 'Number of rows:' in b['text'])
                    return {'facts': [{'field': 'dataset_size', 'value': '916 rows', 'quote': block['text'], 'block_id': block['id']},
                                      {'field': 'languages', 'value': 'en', 'quote': 'English', 'block_id': block['id']}]}

            prediction = runner._run_page(page, 'routerai', LlmFactExtractor(config.extraction, client=FakeClient()))
            self.assertEqual([d['status'] for d in prediction['decisions']], ['accepted', 'rejected'])
            self.assertIn('response', prediction['llm'])
            report = {'gold_sha256': hashlib.sha256(dataset.path.read_bytes()).hexdigest(),
                      'ontology_sha256': hashlib.sha256(config.ontology.read_bytes()).hexdigest(),
                      'snapshot_sha256': {url: digest},
                      'results': {'routerai': {'predictions': {url: prediction}, 'settings': config.extraction}}}
            report = json.loads(json.dumps(report))
            with patch('ontology_population.extraction.routerai_client.OpenAI', side_effect=AssertionError('API called')):
                replayed = runner.replay([entry], report)['routerai']
            self.assertEqual(replayed['predictions'][url]['values'], prediction['values'])
            self.assertEqual(replayed['predictions'][url]['decisions'], prediction['decisions'])
            self.assertEqual(replayed['extraction']['micro']['tp'], 1)
            report['gold_sha256'] = 'changed'
            with self.assertRaises(ValueError):
                runner.replay([entry], report)

    def test_duplicates_cannot_cross_splits_under_different_groups(self):
        base = [{'url': 'https://example.org/a', 'group': 'a', 'split': 'dev',
                 'reviewed': False, 'sha256': 'same', 'fields': {}},
                {'url': 'https://example.org/b', 'group': 'b', 'split': 'test',
                 'reviewed': False, 'sha256': 'other', 'fields': {}}]
        for change in [{'sha256': 'same'}, {'group': 'a'},
                       {'url': 'http://EXAMPLE.org/a/#fragment'}]:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                pages = copy.deepcopy(base)
                pages[1].update(change)
                with self.assertRaises(ValueError):
                    self.dataset(folder, {'pages': pages})

    def test_gold_and_existing_resource_answers_do_not_change_llm_payload(self):
        config = AppConfig.load(self.root / 'config.json')
        repo = OntologyRepository(config.ontology)
        extractor = LlmFactExtractor({})
        page = self.page()
        entry = {'url': page.url, 'group': 'synthetic', 'split': 'dev', 'reviewed': False,
                 'fields': {'parameters': {'values': [888888888],
                            'evidence': [{'value': 888888888, 'quote': 'SECRET GOLD ANSWER'}]}}}
        with tempfile.TemporaryDirectory() as folder:
            policy = 'Use only an explicitly stated total count.'
            data = {'pages': [entry], 'extraction_policy': {'parameters': policy}}
            before, _ = extractor.prepare(page, self.dataset(folder, data).extraction_schema(repo, page.kind))
            self.assertIn(policy, next(f['instruction'] for f in before['schema'] if f['field'] == 'parameters'))
            data['pages'][0]['fields']['parameters']['values'] = [999999999]
            data['pages'][0]['review_notes'] = 'SECRET REVIEW NOTE'
            repo.add_resource(ResourceFacts(page.url, page.kind, page.title, parameters=123456789,
                                            description='SECRET ONTOLOGY ANSWER'))
            after, _ = extractor.prepare(page, self.dataset(folder, data).extraction_schema(repo, page.kind))
        self.assertEqual(before, after)
        for secret in ['888888888', '999999999', '123456789', 'SECRET']:
            self.assertNotIn(secret, json.dumps(after))

    def test_rdf_score_cannot_reuse_preexisting_answer(self):
        page = self.page()
        config = AppConfig.load(self.root / 'config.json')
        repo = OntologyRepository(config.ontology)
        repo.add_resource(ResourceFacts(page.url, page.kind, page.title, parameters=731))
        with tempfile.TemporaryDirectory() as folder:
            config.ontology = Path(folder) / 'seeded.ttl'
            repo.save(config.ontology)
            source = config.ontology.read_bytes()
            runner = BenchmarkRunner(None, config)
            extractor = SimpleNamespace(extract=lambda p: ResourceFacts(p.url, p.kind, p.title))
            result = runner._run_page(page, 'rules', extractor)
            self.assertEqual(result['existing_values_excluded']['parameters'], [731])
            self.assertEqual(result['rdf_values']['parameters'], [])
            self.assertEqual(config.ontology.read_bytes(), source)

    def test_counterfactual_parameter_requires_number_from_current_text(self):
        config = AppConfig.load(self.root / 'config.json')
        schema = OntologyRepository(config.ontology).extraction_schema('model')
        extractor = LlmFactExtractor({})
        for number in [731, 946]:
            page = self.page(number)
            payload, blocks = extractor.prepare(page, schema)
            block = next(b for b in payload['blocks'] if 'parameters' in b['text'])
            item = {'field': 'parameters', 'value': number, 'block_id': block['id'], 'quote': block['text']}
            self.assertEqual(extractor.parse_result(page, schema, blocks, {'facts': [item]}).parameters, number)
            item['value'] = 124000000
            self.assertIsNone(extractor.parse_result(page, schema, blocks, {'facts': [item]}).parameters)
        page = self.page()
        blocks = [ContentBlock('', 'No parameter count is stated.', True)]
        item = {'field': 'parameters', 'value': 731, 'block_id': 'b0', 'quote': 'This model has 731 parameters.'}
        self.assertIsNone(extractor.parse_result(page, schema, blocks, {'facts': [item]}).parameters)
